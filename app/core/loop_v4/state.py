"""V4 状态机：五阶段 + 内联 STEP 声明 + 分级门禁（提示词 + 代码双层）。

设计取舍
--------
声明不占用单独一轮工具调用：模型在回答文本里写一行 `[阶段] 目标 → 完成标准`，
状态机从文本解析，零额外轮次。这符合"说一次话 + 执行一轮工具 = 一个 STEP"的定义。

代码层规则（确定性，不依赖模型自觉）
------------------------------------
1. 阶段：think / plan / build / review / deliver，由文本声明驱动切换。
2. 分级门禁（只在高风险点打断，低风险零开销）：
   - 免声明：只读命令、计划文档、单文件普通写入；
   - 必须声明：删除文件、git 写入/回滚、修改第 3 个及以上新文件；
   - 必须计划文档：已修改 ≥2 个文件后继续改新文件。
3. 验证：只要发生过写操作，最终回答前必须至少有一次验证类命令
   （pytest/unittest/npm test/cargo test/go test/执行脚本/diff 等）；
   否则主循环把回答打回一次，要求先验证。
4. 零改动交付：有工具调用却没有任何写操作就交付时打回一次。

提示词层由 prompt_suffix() 提供同一套规则的精简说明。
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

PHASES = ("think", "plan", "build", "review", "deliver")
MUTATION_PHASES = ("build", "deliver")

MUTATING_TOOLS = frozenset({
    "fs_write", "fs_edit", "fs_delete",
    "docx_write", "xlsx_write", "pptx_write", "html_to_pptx", "office_edit",
    "shell_exec", "shell_run",
})
SHELL_TOOLS = frozenset({"shell_exec", "shell_run"})

PLAN_AFTER_FILES = 2

# plan 阶段通过 shell 改文件的特征
_WRITE_CMD = re.compile(
    r"(^|[;&|]\s*)(sed\s+-i|tee\b|cp\b|mv\b|rm\b|rmdir\b|mkdir\b|touch\b|dd\b|"
    r"patch\b|git\s+(apply|commit|checkout|reset|clean)|truncate\b)|>>?\s*\S|"
    r"\bpython3?\s+-c\b.*open\(",
    re.IGNORECASE,
)

# 视为"验证"的命令特征
_VERIFY_CMD = re.compile(
    r"\b(pytest|unittest|tox|nox|npm\s+(test|run)|yarn\s+(test|run)|pnpm\s+test|"
    r"cargo\s+(test|run)|go\s+(test|run)|make\s+(test|check)|mvn\s+test|"
    r"gradle\s+test|rspec|jest|vitest|ctest|diff\b|bats)\b|"
    r"\b(python3?|py)\s+(-m\s+)?[\w./\\-]+\.(py|sh)\b",
    re.IGNORECASE,
)

# 文本内联声明。模型实际会写出多种形式，全部要能识别：
#   [build] 目标 → 完成标准
#   【build】目标
#   [阶段] think：只读排查
#   阶段：build 开始改
#   阶段=build
_DECL_RE = re.compile(
    r"(?:"
    r"[\[【(]\s*(?:阶段|phase)?\s*[\]】)]?\s*"   # [build] / 【build】 / [阶段] think
    r"|(?:阶段|phase)\s*[：:=]\s*"              # 阶段：build / phase=build
    r")"
    r"(think|plan|build|review|deliver)\s*[\]】)]?[：:、\s]*(.*)",
    re.IGNORECASE,
)
_ARROW_RE = re.compile(r"\s*(?:→|->|=>|—>|：|:)\s*")


def enabled(config) -> bool:
    """默认开启；loop.version=v3 可显式退回，便于 A/B 赛马。"""
    value = str(config.get("loop.version") or "v4").strip().lower()
    return value != "v3"


# 五阶段完整流程只用于复杂/大型项目；少量文件创建/修改、小工具、小脚本、普通问答等
# 默认走轻量流程。复杂度按需求场景判断，不按请求字数或改动文件数量判断。
_COMPLEX_MARKERS = (
    "复杂项目", "大型项目", "大项目", "完整项目", "完整应用", "完整系统", "完整产品",
    "完整网站", "完整后台", "后台管理系统", "管理系统", "管理后台", "全栈",
    "架构设计", "系统架构", "整体架构", "模块划分", "数据库设计",
    "从零搭建", "从零开发", "从零规划",
    "重构", "迁移", "跨模块", "跨文件", "多模块", "整个项目", "整个仓库", "全仓",
    "批量修改", "批量重构", "批量迁移", "上线发布", "生产环境", "部署上线",
    "发布打包", "工程化", "monorepo", "complex project", "large project",
    "complete application", "full application", "full system", "entire project",
    "entire repo", "architecture", "refactor", "migration", "full-stack",
    "full stack", "multi-module", "multi-file", "deploy", "release pipeline",
)
# 用户明确要求完整流程/规划文档/团队协作时，按复杂项目处理。
_EXPLICIT_FLOW_MARKERS = (
    "五步", "五阶段", "完整流程", "三份文档", "项目设计文档", "开发规划文档",
    "进度文档", "agent team", "多代理", "子代理", "团队协作",
)


def is_complex_task(text: str) -> bool:
    """判定是否属于需要完整五阶段流程的复杂/大型项目。"""
    body = " ".join(str(text or "").split()).lower()
    if not body:
        return False
    return (any(word in body for word in _COMPLEX_MARKERS)
            or any(word in body for word in _EXPLICIT_FLOW_MARKERS))


def classify_task_scope(text: str) -> str:
    return "complex" if is_complex_task(text) else "simple"


def is_simple_task(text: str) -> bool:
    """轻量任务判定：除复杂/大型项目外，默认走轻量流程。

    轻量流程不声明阶段、不写三份规划文档、不强制需求审查提问、不强制独立审查，
    也不因改动文件数量增加而升级为完整流程；删除、覆盖与版本库回滚仍需一句话说明。
    """
    return not is_complex_task(text)


def _is_plan_path(path: str) -> bool:
    suffix = PurePosixPath(str(path).replace("\\", "/")).suffix.lower()
    return suffix in (".md", ".markdown", ".txt")


def _path_of(args: dict) -> str:
    for key in ("path", "file", "dir"):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list) and value:
            return str(value[0])
    command = args.get("command")
    if isinstance(command, str):
        return command[:300]
    return ""


class V4State:
    def __init__(self, config=None):
        self.config = config
        self.phase = "think"
        self.intent: dict | None = None
        self.phase_log: list[dict] = []
        self.mutated: dict[str, int] = {}
        self.plan_written = False
        self.steps = 0
        self.mutations_since_intent = 0
        self.mutations_total = 0
        self.verified = False
        self.verify_forced = False
        # 所有工具调用计数（含只读）：用来识别"读了一堆文件却一行没改就交付"。
        self.observations = 0
        self.zero_write_nudged = False
        # 文本内联声明计数：用于确认模型确实在按 STEP 声明推进。
        self.declared = 0
        # 子代理产出的改动：只用于「零改动交付」与「独立审查」两个判断，
        # 不计入主代理的写操作，避免把子代理的工作算到主循环账上。
        self.agent_writes: dict[str, int] = {}
        self.review_pending = False
        self.review_nudged = False
        self.review_done = False
        # 简单任务豁免：由 run 入口按用户请求文本设置；改动变多会自动关闭。
        self.simple = False

    # ---------------- 文本内联声明 ----------------
    def note_text(self, text: str) -> str | None:
        """从模型本轮回答里解析 STEP 声明，返回解析到的阶段（无声明返回 None）。

        声明写在回答文本里，不占用工具调用轮次。格式：
            [build] 把 fetch 改成新签名 → 全部调用点显式传参
        """
        if not text:
            return None
        match = _DECL_RE.search(text)
        if not match:
            return None
        phase = match.group(1).lower()
        body = (match.group(2) or "").strip()
        parts = _ARROW_RE.split(body, maxsplit=1)
        goal = parts[0].strip() if parts else ""
        done_when = parts[1].strip() if len(parts) > 1 else ""
        self.intent = {"goal": goal[:500], "phase": phase,
                       "done_when": done_when[:500], "source": "text"}
        self.phase = phase
        self.mutations_since_intent = 0
        self.declared += 1
        self.steps += 1
        self.phase_log.append({"phase": phase, "reason": "text_declaration",
                               "goal": goal[:200], "done_when": done_when[:200]})
        return phase

    # ---------------- 门禁 ----------------
    def gate(self, name: str, args: dict) -> dict | None:
        """代码层不再拒绝工具调用。

        V4 早期用 gate 直接拦下高风险写入与多文件改动，副作用是模型容易
        卡在"什么都不执行"。现在流程改由提示词约束，代码只在交付时做提醒
        （验证、独立审查、零改动）。保留该方法作为调用钩子。
        """
        return None

    # ---------------- 状态更新 ----------------
    def observe(self, name: str, args: dict, result: dict) -> None:
        self.observations += 1
        if name == "declare_intent":
            self.steps += 1
            if result.get("ok"):
                phase = str(args.get("phase") or "think").lower()
                if phase in PHASES:
                    self.phase = phase
                self.intent = {
                    "goal": str(args.get("goal") or "")[:500],
                    "phase": self.phase,
                    "done_when": str(args.get("done_when") or "")[:500],
                    "tools_planned": args.get("tools_planned") or [],
                }
                self.mutations_since_intent = 0
                self.phase_log.append({"phase": self.phase, "reason": "declare_intent"})
            return
        if name == "phase_advance":
            if result.get("ok"):
                phase = str(args.get("phase") or "").lower()
                if phase in PHASES:
                    self.phase = phase
                    self.phase_log.append({
                        "phase": phase,
                        "reason": str(args.get("reason") or "")[:200],
                        "evidence": str(args.get("evidence") or "")[:300],
                    })
            return
        if name in MUTATING_TOOLS:
            self.steps += 1
            if not result.get("ok"):
                return
            command = str(args.get("command") or "")
            if name in SHELL_TOOLS:
                if _VERIFY_CMD.search(command):
                    if self.mutations_total:
                        self.verified = True
                    return
                if not _WRITE_CMD.search(command):
                    # 只读命令（ls/cat/grep/find 等）不计为写操作。
                    return
                self.mutations_since_intent += 1
                self.mutations_total += 1
                self.verified = False
                return
            path = _path_of(args)
            if path and len(path) < 400:
                self.mutated[path] = self.mutated.get(path, 0) + 1
                self.mutations_since_intent += 1
                self.mutations_total += 1
                self.verified = False
                if _is_plan_path(path):
                    self.plan_written = True

    # ---------------- 交付前验证 ----------------
    def verification_required(self) -> bool:
        return not self.simple and self.mutations_total > 0 and not self.verified

    # ---------------- 子代理 ----------------
    def note_subagent(self, result: dict) -> None:
        """登记子代理产出：build 改过文件就要求独立审查，review 完成后解除。

        review 若通过 `after` 依赖排在 build 之后，说明它看到的是改后产物，
        同一批次即可视为已审查，不再重复打回。
        """
        if not isinstance(result, dict) or not result.get("ok"):
            return
        entries = result.get("agents")
        if not isinstance(entries, list):
            entries = [result]
        kinds: set[str] = set()
        build_indexes: set[int] = set()
        review_after: set[int] = set()
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            kind = str(entry.get("agent") or "")
            if kind:
                kinds.add(kind)
            after = entry.get("after")
            if kind == "review" and isinstance(after, int):
                review_after.add(after)
            paths = [str(item.get("path")) for item in (entry.get("changes") or [])
                     if isinstance(item, dict) and item.get("path")]
            paths += [str(item.get("path")) for item in (entry.get("files") or [])
                      if isinstance(item, dict) and item.get("path")]
            if not paths:
                continue
            if kind == "build":
                build_indexes.add(index)
            for path in paths:
                self.agent_writes[path] = self.agent_writes.get(path, 0) + 1
        covered = review_after & build_indexes
        separate_review = not build_indexes and "review" in kinds
        if covered or separate_review:
            self.review_pending = False
            self.review_done = True
        if build_indexes and not covered:
            # 同一波次里的 review 看不到 build 的产出，必须另有依赖它的审查。
            self.review_pending = True

    def review_required(self) -> bool:
        """复杂任务改过产物就必须经过独立审查；简单任务豁免。"""
        if self.simple or self.review_done or self.review_nudged:
            return False
        return self.review_pending or self.mutations_total > 0


def register_tools(registry, state: V4State, emit=None) -> None:
    """向注册表加入 V4 专属工具。

    每次 `Agent.run` 都会新建 V4State；工具闭包必须重新绑定到新状态，
    否则第二轮对话的 declare_intent 仍会写第一轮的状态对象。
    """
    from ..tools.registry import Tool

    registry.remove("declare_intent")
    registry.remove("phase_advance")

    if registry.get("declare_intent") is None:
        def declare_intent(args: dict) -> dict:
            phase = str(args.get("phase") or "think").lower()
            if phase not in PHASES:
                return {"ok": False, "error": f"phase 必须是 {', '.join(PHASES)} 之一"}
            goal = str(args.get("goal") or "").strip()
            if not goal:
                return {"ok": False, "error": "缺少 goal"}
            state.intent = {"goal": goal[:500], "phase": phase,
                            "done_when": str(args.get("done_when") or "")[:500],
                            "tools_planned": args.get("tools_planned") or []}
            state.phase = phase
            state.mutations_since_intent = 0
            state.phase_log.append({"phase": phase, "reason": "declare_intent"})
            if emit:
                emit({"type": "step", "phase": phase, "goal": goal[:500],
                      "done_when": str(args.get("done_when") or "")[:500]})
            return {"ok": True, "phase": phase,
                    "output": f"已记录 STEP：阶段={phase}，目标={goal[:120]}",
                    "next": "按声明执行；写文件或跑命令前保持 build/deliver 阶段。"}

        registry.add(Tool(
            name="declare_intent",
            description=("STEP 声明：每次动手前说明这一大轮要做什么。"
                         "goal=目标，phase=think/plan/build/review/deliver，"
                         "done_when=可验证的完成标准；未声明就写文件会直接被拒绝。"),
            parameters={
                "type": "object",
                "properties": {
                    "goal": {"type": "string"},
                    "phase": {"type": "string", "enum": list(PHASES)},
                    "done_when": {"type": "string"},
                    "tools_planned": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["goal", "phase", "done_when"],
            },
            handler=declare_intent,
            tag="planning",
        ))

    if registry.get("phase_advance") is None:
        def phase_advance(args: dict) -> dict:
            phase = str(args.get("phase") or "").lower()
            if phase not in PHASES:
                return {"ok": False, "error": f"phase 必须是 {', '.join(PHASES)} 之一"}
            evidence = str(args.get("evidence") or "").strip()
            if phase in ("review", "deliver") and not evidence:
                return {"ok": False,
                        "error": "进入 review/deliver 需要 evidence（验证命令与结果、产物路径）"}
            state.phase = phase
            state.phase_log.append({"phase": phase,
                                    "reason": str(args.get("reason") or "")[:200],
                                    "evidence": evidence[:300]})
            if emit:
                emit({"type": "phase", "phase": phase, "evidence": evidence[:300]})
            return {"ok": True, "phase": phase, "output": f"已切换到 {phase} 阶段"}

        registry.add(Tool(
            name="phase_advance",
            description=("阶段推进：think → plan → build → review → deliver。"
                         "进入 review/deliver 必须给 evidence（命令与输出、产物路径）。"),
            parameters={
                "type": "object",
                "properties": {
                    "phase": {"type": "string", "enum": list(PHASES)},
                    "reason": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["phase"],
            },
            handler=phase_advance,
            tag="planning",
        ))


def prompt_suffix(simple: bool = False) -> str:
    if simple:
        return (
            "\n\n## V4 执行协议（轻量任务，默认流程）\n"
            "这次是简单/普通任务（例如创建或修改几个文件、写脚本、小工具、小网页/小游戏、"
            "样式或文案调整、单个问题排查）：直接动手完成，不要使用五阶段完整流程。\n"
            "- 不声明阶段、不写三份规划文档、不需要在动手前让用户逐条审查需求，"
            "也不要询问是否启动 Agent Team；只在真的缺少会改变结果的关键信息时才问一句。\n"
            "- 不需要派子代理或创建 Agent Team，直接自己完成即可。\n"
            "- 不调用独立审查子代理，也不要每改一个文件就审查一次；"
            "完成后自己回读改动或运行一次必要检查即可。\n"
            "- 仍然先看真实现状再改；\n"
            "- 删除文件、覆盖或回滚版本库之前，先用一句话说明。\n"
        )
    return (
        "\n\n## V4 执行协议（仅复杂/大型项目使用完整流程）\n"
        "五阶段完整流程只用于复杂/大型项目（完整应用/系统、跨模块重构、架构设计、批量迁移、"
        "需要多代理协作或完整规划文档的项目）。如果动手前发现当前只是简单/普通任务"
        "（例如创建或修改几个文件、小脚本、小改动），不要硬套五阶段：直接完成并做必要检查，"
        "不写三份文档、不派独立审查、不重复让用户确认。\n"
        "确认属于复杂/大型项目后，按下面五个阶段推进，不要跳步。每个 STEP 在回答开头写一行声明："
        "`[阶段] 目标 → 完成标准`（阶段：think / plan / build / review / deliver）。\n"
        "### 1. 理解（think）\n"
        "- 【强制：需求重申 + 用户审查】适用于复杂/大型项目（多文件、重构、跨模块、完整应用/系统、"
        "需要规划或分工的项目）。**无论用户的需求写得多详细、多完整，都必须先完整重申用户要求，"
        "再发起提问让用户审查是否正确**，不能只写一句概括，也不能因为需求看起来清楚就跳过。\n"
        "  1) 完整重申：逐条列出用户的目标、范围、功能点、约束条件、交付物与验收标准，"
        "保留用户原意，不遗漏也不擅自增删；\n"
        "  2) 发起审查（必须同时问 Agent Team）：接着必须调用 ask_user 提问（allow_text=true），"
        "例如 question=\"请审查以上对需求的理解是否正确、是否有遗漏或需要调整？另外，要不要启动 Agent Team 来并行推进这个项目？\"，"
        "options 可给「理解正确，启动 Agent Team」「理解正确，不用 Agent Team」「需要修改（请填写）」「有遗漏需要补充」；"
        "**每次大项目提问都必须带上「要不要启动 Agent Team」这一句**，不能省略；\n"
        "  3) 等待确认：收到用户回答前不要进入 plan/build，不要写文件或执行改动；"
        "用户指出偏差时，先复述修正后的理解，再确认后继续；\n"
        "  4) 按回答执行：用户选择启动 Agent Team 时，按公司式团队用 agent_team 工具创建"
        "（主 Agent + 群组/成员与任务），规划完成后运行并汇总主 Agent 的报告；"
        "用户选择不用时，不创建团队，按普通流程推进。\n"
        "- 用户确认后，再核对真实现状（fs_* 看现状，web_search / web_fetch 查外部事实），"
        "把\"用户确认过的要求\"和\"实际的代码与数据\"对齐；若仍有歧义或不同方案会明显改变结果，"
        "再用 ask_user 问关键的一两个问题。\n"
        "- 小任务豁免：一个测试、趣味小网页/小游戏、单文件小工具、示例 demo 等小项目不需要这套"
        "重申+审查提问，直接动手完成。\n"
        "### 2. 规划（plan）\n"
        "- 依据用户确认过的需求定方案：改哪些文件、每步做什么、怎么验证、风险在哪。\n"
        "- 【强制：Plan 阶段结束前三份文档】复杂/大型项目在 plan 阶段必须实际写入三份文档"
        "（放在工作区 docs/ 下，项目已有规范时按项目规范命名；文档语言与用户语言一致，"
        "必须真实落盘，不能只在聊天里口头描述）：\n"
        "  1) 项目设计文档（如 docs/项目设计文档.md）：目标与范围、整体架构与模块划分、"
        "数据结构/接口约定、界面/交互或流程设计、技术选型、风险与取舍；\n"
        "  2) 项目进度文档（如 docs/项目进度文档.md）：任务拆分与步骤清单、里程碑、"
        "每项状态（待办/进行中/完成）、负责人（含 Agent Team 群组与成员）、"
        "验证方式与验收标准；\n"
        "  3) 开发日志（如 docs/开发日志.md）：按时间记录本轮/本阶段做了什么、关键决策、"
        "遇到的问题与解决方式、验证结果；后续 build/review 阶段继续追加。\n"
        "- 【强制：Plan 结束后的二次对齐提问】三份文档全部生成后，必须再次调用 ask_user"
        "（allow_text=true）与用户对齐，明确告知三份文档均已生成，question 例如："
        "\"三份文档（项目设计文档、项目进度文档、开发日志）均已生成，是否根据三份文档来执行？"
        "或者还需要微调？\"，options 可给「按三份文档执行」「需要微调（请填写）」「重新规划」；"
        "收到用户确认前不要进入 build，也不要开始改业务文件；用户要求微调时，先按意见修改文档并再次确认。\n"
        "- 小任务（一个测试、趣味小网页/小游戏等）不需要三份文档与二次对齐；"
        "普通非大型任务只需简短计划并随进度更新即可。\n"
        "### 3. 构建（build）\n"
        "- 按确认后的三份文档动手；改前先读，改后回读或运行检查。在时间与范围允许内做到完整，"
        "不留半成品；每完成一项就更新项目进度文档的状态，并在开发日志追加一条记录。\n"
        "- 复杂或长任务拆给子代理：subagent 的 tasks 一次派发多个，after 指定依赖，"
        "各代理写入范围不要重叠。\n"
        "- 用户确认启动 Agent Team 时：用 agent_team 创建团队（写清群组与成员任务，可 run=true 直接运行），"
        "运行后核对主 Agent 的汇总报告；不要只口头答应却不创建。\n"
        "- 选型：query 联网查资料；explore 只读调研；plan 出方案；build 改代码与产物。\n"
        "### 4. 审查（review）\n"
        "- 先自己初审一遍：对照用户需求与项目设计文档逐条核对，跑测试或检查，确认没有遗漏。\n"
        "- 复杂/大型项目在交付前把项目进度文档更新为最终状态，并在开发日志写入本轮审查与修复记录。\n"
        "- 需要独立审查时，在全部构建改动完成后统一派一次 agent=review 子代理审核全部改动；"
        "整个任务只做一次独立审查，不要每改一个文件就审查一次，也不要重复派多个 review 子代理。"
        "把它当独立审查者，不要替它下结论，blocker/major 必须先修复并重新验证。\n"
        "- 安全审查：凭据是否硬编码、路径是否越界、命令是否危险、依赖是否合规、"
        "报错是否泄露敏感信息。\n"
        "### 5. 交付（deliver）\n"
        "- 按用户原始需求逐条确认是否全部达成；没达成的说明原因，不要假称完成。\n"
        "- 复杂/大型项目交付前确认三份文档均已更新到最终状态（进度文档各项状态、开发日志最新记录）。\n"
        "- 只读了一堆东西、一行没改、也没有实际产出就结束，视为未完成；"
        "要么继续做，要么给出明确依据。\n"
        "- 需求仍不明确时，用 ask_user 问清楚再动手，不要空转结束对话。\n"
        "### 流程要求（不遵守会被提醒或打回）\n"
        "- 删除、覆盖或回滚版本库之前，先用一句话说明影响；\n"
        "- 复杂/大型项目在 plan 阶段必须生成项目设计文档、项目进度文档、开发日志三份文档，"
        "并在生成后再次用 ask_user 请用户确认「是否根据三份文档来执行？或者还需要微调？」；\n"
        f"- 复杂任务修改到 {PLAN_AFTER_FILES} 个文件后，同步更新进度文档与开发日志；\n"
        "- 改过产物必须实际验证，并有独立审查，然后交付；\n"
        "- 工具调用约 30 次时，先总结已完成、未完成与下一步，再继续；\n"
        "- 单个工具结果超过 4000 字会被分页：用 result_ref 分段读，不要假设已看全文。\n"
    )

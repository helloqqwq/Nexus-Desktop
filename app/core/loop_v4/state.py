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


# 除了「复杂/大型」字样外，明确的开发/构建类工作（动词 + 交付物名词）同样需要完整流程；
# 否则用户从闲聊突然切入工作、或只说一句很短的需求时会被默认判成简单任务而丢掉五步规划。
# 明确的轻量任务提示：单点小改动、单文件小脚本、文案/样式/问答，不走五阶段。
_SMALL_TASK_HINTS = (
    "改标题", "改个名", "改成红色", "改成蓝色", "换个颜色", "调整颜色", "改字体", "字号",
    "翻译", "润色", "总结一下", "解释一下", "什么意思", "怎么读", "单文件", "一次性",
    "小脚本", "小工具脚本", "几个文件", "三个文件", "两三个文件", "示例 demo", "示例demo",
)
_WORK_VERBS = (
    "开发", "实现", "编写", "做一个", "做个", "做一套", "做一款", "写一个", "写个", "写一套",
    "搭建", "创建", "设计一个", "设计一款", "设计并", "重构", "改造", "迁移", "升级",
    "集成", "接入", "移植", "复刻", "新增", "添加一个", "加一个", "完成一个", "构建",
    "develop", "implement", "build", "create", "refactor", "migrate", "integrate",
)
_WORK_NOUNS = (
    "项目", "应用", "系统", "平台", "网站", "网页", "页面", "游戏", "小程序", "app",
    "软件", "程序", "插件", "模块", "功能", "组件", "接口", "服务", "后台", "前端", "后端",
    "客户端", "机器人", "自动化", "框架", "数据库", "工具", "app应用", "管理系统",
    "website", "webapp", "application", "platform", "system", "project", "module",
    "feature", "component", "service", "plugin", "game", "backend", "frontend",
)
# 「在当前项目里/这个项目里」只是位置描述，不代表交付物是项目
_PROJECT_LOCATION_RE = re.compile(r"(?:当前|这个|已有|现有|整个|我的)?项目(?:里|中|下|内)")
_CONTINUATION_WORDS = (
    "开始", "开始吧", "继续", "动手", "开干", "开工", "做吧", "实现吧", "执行吧",
    "按这个", "按刚才", "照这个", "就按这个", "就这样做", "开始做", "开始写", "开始开发",
)
# 只有用户明确、坚定地针对流程本身提出跳过要求，才视为覆盖五步法；
# 普通口语、催促或随口偏好不算（避免模型跟着用户风格随意降级）。
_PROCESS_OVERRIDE_RE = re.compile(
    r"(?:不要|不用|不必|不需要|别|跳过|省掉|取消|不做|免掉|少来|少搞).{0,8}"
    r"(?:五步|五阶段|流程|规划|计划|三份文档|设计文档|进度文档|开发日志|文档|提问|询问|审查|对齐|八股|形式)"
    r"|(?:按我的|照我的)(?:方式|节奏|办法)(?:来|做|执行)?"
    r"|(?:听我的|我说了算|我来指挥|照我说的做|按我说(?:的)?(?:来|做|执行))"
    r"|(?:不用|别|不要|不必)(?:再)?(?:问|提问)(?:我|了|啦)?"
    r"|(?:skip|without|no|don't|dont|do not)\s*(?:the\s+)?"
    r"(?:five[- ]?(?:step|stage)s?|plan(?:ning)?(?:\s+docs?)?|review|docs?|questions?|asking)"
    r"|(?:just do it|do it my way|follow my (?:way|lead|plan))",
    re.IGNORECASE,
)


def user_override(text: str) -> bool:
    """用户是否明确要求跳过/改变五步流程（强主见覆盖，普通语气不算）。"""
    body = " ".join(str(text or "").split())
    return bool(body and _PROCESS_OVERRIDE_RE.search(body))


def _context_is_work(ctx: str) -> bool:
    """最近对话是否在聊工作/项目/方案：用于识别从闲聊切入工作时的简短指令。"""
    if not ctx:
        return False
    if (any(word in ctx for word in _COMPLEX_MARKERS)
            or any(word in ctx for word in _EXPLICIT_FLOW_MARKERS)):
        return True
    core = _PROJECT_LOCATION_RE.sub(" ", ctx)
    if any(noun in core for noun in _WORK_NOUNS):
        return True
    if any(verb in ctx for verb in _WORK_VERBS):
        return True
    return any(key in ctx for key in (
        "需求", "方案", "设计", "架构", "规划", "接口", "页面", "功能", "模块",
        "技术选型", "开发计划", "项目", "工作模式", "开始做",
    ))


def is_complex_task(text: str, context: str = "") -> bool:
    """判定是否属于需要完整五阶段流程的复杂/大型项目或开发构建类工作。

    context 是最近对话内容：用户聊着聊着突然切入工作（常说「开始吧 / 继续 / 按这个做」）
    时，只看当前一句会误判成简单任务，必须结合上下文判断。
    """
    body = " ".join(str(text or "").split()).lower()
    if not body:
        return False
    if (any(word in body for word in _COMPLEX_MARKERS)
            or any(word in body for word in _EXPLICIT_FLOW_MARKERS)):
        return True
    if any(hint in body for hint in _SMALL_TASK_HINTS):
        return False
    core = _PROJECT_LOCATION_RE.sub(" ", body)
    if (any(noun in core for noun in _WORK_NOUNS)
            and any(verb in body for verb in _WORK_VERBS)):
        return True
    if "项目" in core and any(k in body for k in ("做", "写", "开发", "搭建", "实现", "完成", "搞", "弄")):
        return True
    ctx = " ".join(str(context or "").split()).lower()
    if ctx and len(body) <= 60 and any(w in body for w in _CONTINUATION_WORDS):
        return _context_is_work(ctx)
    return False


def classify_task_scope(text: str, context: str = "") -> str:
    return "complex" if is_complex_task(text, context) else "simple"


def is_simple_task(text: str, context: str = "") -> bool:
    """轻量任务判定：仅明确的问答/单点小改动/少量文件读写/单文件小工具走轻量流程。

    开发构建类工作与从上下文切入的工作指令按完整五阶段流程处理；轻量流程不声明阶段、
    不写三份规划文档、不强制需求审查提问、不强制独立审查，也不因改动文件数量增加而升级。
    """
    return not is_complex_task(text, context)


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
        # 用户明确要求跳过流程时的强主见覆盖（由 run 入口按用户原文设置）。
        self.override = False
        # 五阶段到达记录与阶段门禁提醒计数，用于阻止模型跳过阶段或自行降级。
        self.phases_seen: list[str] = []
        self.asked = 0
        self.stage_nudged = 0

    def _mark_phase(self, phase: str) -> None:
        if phase in PHASES and phase not in self.phases_seen:
            self.phases_seen.append(phase)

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
        self._mark_phase(phase)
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
        if name == "ask_user":
            self.asked += 1
            return
        if name == "declare_intent":
            self.steps += 1
            if result.get("ok"):
                phase = str(args.get("phase") or "think").lower()
                if phase in PHASES:
                    self.phase = phase
                    self._mark_phase(phase)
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
                    self._mark_phase(phase)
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
    def flow_exempt(self) -> bool:
        """轻量任务或用户明确要求跳过流程时，豁免五阶段交付门禁。"""
        return bool(self.simple or self.override)

    def missing_stages(self) -> list[str]:
        """完整五阶段流程在交付前还缺哪些阶段（deliver 由最终答复本身承担）。

        既认阶段声明，也认实际动作（ask_user / 计划文档 / 写操作 / 独立审查），
        不强迫模型背模板，但缺少阶段时不能直接交付。
        """
        if self.flow_exempt():
            return []
        seen = set(self.phases_seen)
        if self.asked > 0:
            seen.add("think")
        if self.plan_written:
            seen.add("plan")
        if self.mutations_total > 0 or self.agent_writes:
            seen.add("build")
        if self.review_done:
            seen.add("review")
        return [phase for phase in ("think", "plan", "build", "review") if phase not in seen]

    def verification_required(self) -> bool:
        return (not self.flow_exempt() and self.mutations_total > 0
                and not self.verified)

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
        """复杂任务改过产物就必须经过独立审查；简单任务与用户覆盖豁免。"""
        if self.flow_exempt() or self.review_done or self.review_nudged:
            return False
        return self.review_pending or self.mutations_total > 0


_DECLARE_INTENT_DESC = (
    "STEP 声明：每次动手前说明这一大轮要做什么。"
    "goal=目标，phase=think/plan/build/review/deliver，"
    "done_when=可验证的完成标准；未声明就写文件会直接被拒绝。"
)
_DECLARE_INTENT_PARAMS = {
    "type": "object",
    "properties": {
        "goal": {"type": "string"},
        "phase": {"type": "string", "enum": list(PHASES)},
        "done_when": {"type": "string"},
        "tools_planned": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["goal", "phase", "done_when"],
}
_PHASE_ADVANCE_DESC = (
    "阶段推进：think → plan → build → review → deliver。"
    "进入 review/deliver 必须给 evidence（命令与输出、产物路径）。"
)
_PHASE_ADVANCE_PARAMS = {
    "type": "object",
    "properties": {
        "phase": {"type": "string", "enum": list(PHASES)},
        "reason": {"type": "string"},
        "evidence": {"type": "string"},
    },
    "required": ["phase"],
}


def tool_schemas() -> list[dict]:
    """V4 专属工具的 OpenAI 函数 schema，供上下文计量复用而不触碰注册表。"""
    return [
        {"type": "function", "function": {
            "name": "declare_intent", "description": _DECLARE_INTENT_DESC,
            "parameters": _DECLARE_INTENT_PARAMS}},
        {"type": "function", "function": {
            "name": "phase_advance", "description": _PHASE_ADVANCE_DESC,
            "parameters": _PHASE_ADVANCE_PARAMS}},
    ]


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
            description=_DECLARE_INTENT_DESC,
            parameters=_DECLARE_INTENT_PARAMS,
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
            description=_PHASE_ADVANCE_DESC,
            parameters=_PHASE_ADVANCE_PARAMS,
            handler=phase_advance,
            tag="planning",
        ))


def prompt_suffix(simple: bool = False, override: bool = False) -> str:
    if override:
        return (
            "\n\n## 用户明确指定\n"
            "用户已明确要求按他的方式直接执行、不必走完整五步流程。遵从用户指令并说明跳过的环节，"
            "直接高效完成目标，不要机械套流程或反复提问；但仍要保证产物正确并做必要检查。\n"
        )
    if simple:
        return (
            "\n\n## V4 执行协议（轻量任务）\n"
            "当前请求经判定属于轻量任务（仅限：问答/解释/翻译、文案或样式等单点小改动、"
            "少量文件读写、明确的单文件小脚本或示例）：直接动手完成即可。\n"
            "- 不声明阶段、不写三份规划文档、不需要在动手前让用户逐条审查需求，"
            "只在真的缺少会改变结果的关键信息时才问一句。\n"
            "- 不需要派子代理，直接自己完成即可。\n"
            "- 不调用独立审查子代理；完成后自己回读改动或运行一次必要检查即可。\n"
            "- 但如果你在动手前发现当前请求实际是开发/构建类工作（例如完整功能、应用/系统/网站/"
            "小游戏、网页、模块、多文件工程改动、重构/迁移或需要多步推进的项目），"
            "不得按轻量任务处理，也不要因为前面在闲聊、用户语气随意或请求很短就跳过规划："
            "必须立即按五阶段完整流程"
            "（think 理解并重申需求+ask_user 审查；plan 写项目设计文档、项目进度文档、开发日志"
            "三份文档并二次对齐；build 构建；review 独立审查；deliver 交付）执行。\n"
            "- 仍然先看真实现状再改；\n"
            "- 删除文件、覆盖或回滚版本库之前，先用一句话说明。\n"
        )
    return (
        "\n\n## V4 执行协议（完整五阶段流程）\n"
        "本次请求已判定为开发/构建类工作，五阶段是默认执行纪律，不是可选项：\n"
        "- 必须严格按 think → plan → build → review → deliver 完整走完，才能交付，"
        "才能转去处理用户附带的其他指令（用户明确要求中止或切换当前任务除外）。\n"
        "- 不能因为请求短、前后夹杂闲聊、用户语气随意或催促、或模型觉得任务简单，"
        "就自行跳过、合并或降级阶段；也不要把用户的随口偏好当成流程指令。\n"
        "- 只有用户明确、坚定地要求跳过流程/不要规划/不用写文档/不用审查/按他的方式来时，"
        "才遵从用户并说明会跳过哪些环节；用户没有特别主见时，默认遵守五步法。\n"
        "- 不要八股：阶段声明一行即可，需求重申、文档与提问用自然简洁的语言，"
        "抓住目标、范围、关键约束、交付物与验收标准；不机械复读整段需求、不套固定套话，"
        "已确认的信息不重复问，不为了形式空转。\n"
        "每个 STEP 在回答开头写一行声明：`[阶段] 目标 → 完成标准`"
        "（阶段：think / plan / build / review / deliver）。\n"
        "### 1. 理解（think）\n"
        "- 完整但简洁地重申用户要求（目标、范围、关键约束、交付物、验收标准），保留原意，"
        "不擅自增删；然后调用 ask_user（allow_text=true）请用户审查理解是否正确"
        "（options 如「理解正确」「需要修改（请填写）」「有遗漏需要补充」）。\n"
        "- 收到确认前不要进入 plan/build，不要写文件或执行改动；用户指出偏差时，"
        "先复述修正后的理解并再次确认。\n"
        "- 确认后核对真实现状（fs_* 看现状，web_search / web_fetch 查外部事实），"
        "把用户确认过的要求与实际代码/数据对齐；仍有影响结果的歧义时再问关键的一两个问题。\n"
        "### 2. 规划（plan）\n"
        "- 依据确认过的需求定方案：改哪些文件、每步做什么、怎么验证、风险在哪。\n"
        "- 复杂/大型项目在 plan 阶段必须真实落盘三份文档（工作区 docs/ 下，"
        "项目已有规范时按项目规范命名；文档语言与用户语言一致，不能只在聊天里口头描述）：\n"
        "  1) 项目设计文档（如 docs/项目设计文档.md）：目标与范围、架构与模块划分、"
        "数据结构/接口约定、界面/交互或流程、技术选型、风险与取舍；\n"
        "  2) 项目进度文档（如 docs/项目进度文档.md）：任务拆分、里程碑、每项状态、"
        "负责人（含团队群组与成员）、验证方式与验收标准；\n"
        "  3) 开发日志（如 docs/开发日志.md）：按时间记录做了什么、关键决策、"
        "问题与解决方式、验证结果；build/review 阶段继续追加。\n"
        "- 三份文档生成后调用 ask_user（allow_text=true）请用户确认是否按三份文档执行或需要微调"
        "（options 如「按三份文档执行」「需要微调（请填写）」「重新规划」）；"
        "确认前不要进入 build 或修改业务文件；用户要求微调时先改文档并再次确认。\n"
        "### 3. 构建（build）\n"
        "- 按确认后的方案与文档动手；改前先读，改后回读或运行检查；每完成一项更新进度文档状态"
        "并在开发日志追加记录，时间与范围允许内做到完整，不留半成品。\n"
        "- 复杂或长任务可拆给子代理：subagent 的 tasks 一次派发多个，after 指定依赖，"
        "各代理写入范围不要重叠。\n"
        "- 选型：query 联网查资料；explore 只读调研；plan 出方案；build 改代码与产物。\n"
        "### 4. 审查（review）\n"
        "- 先自己初审：对照用户需求与项目设计文档逐条核对并跑测试或检查；"
        "把项目进度文档更新为最终状态，在开发日志写入本轮审查与修复记录。\n"
        "- 需要独立审查时，在全部构建改动完成后统一派一次 agent=review 子代理审核全部改动；"
        "整个任务只做一次独立审查，不要每改一个文件就审查一次；把它当独立审查者，"
        "blocker/major 必须先修复并重新验证。\n"
        "- 安全审查：凭据硬编码、路径越界、危险命令、依赖合规、报错泄露敏感信息。\n"
        "### 5. 交付（deliver）\n"
        "- 按用户原始需求逐条确认是否全部达成；没达成的说明原因，不要假称完成。\n"
        "- 交付前确认三份文档均已更新到最终状态（进度文档各项状态、开发日志最新记录）。\n"
        "- 只读了一堆东西、一行没改、也没有实际产出就结束，视为未完成；要么继续做，要么给出明确依据。\n"
        "### 过程纪律\n"
        "- 删除、覆盖或回滚版本库之前，先用一句话说明影响；\n"
        f"- 修改到 {PLAN_AFTER_FILES} 个文件后，同步更新进度文档与开发日志；\n"
        "- 改过产物必须实际验证，并有独立审查，然后交付；\n"
        "- 工具调用约 30 次时，先总结已完成、未完成与下一步，再继续；\n"
        "- 单个工具结果超过 4000 字会被分页：用 result_ref 分段读，不要假设已看全文。\n"
    )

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
DELETE_TOOLS = frozenset({"fs_delete"})

PLAN_AFTER_FILES = 2
RENEW_AFTER_MUTATIONS = 8

# plan 阶段通过 shell 改文件的特征
_WRITE_CMD = re.compile(
    r"(^|[;&|]\s*)(sed\s+-i|tee\b|cp\b|mv\b|rm\b|rmdir\b|mkdir\b|touch\b|dd\b|"
    r"patch\b|git\s+(apply|commit|checkout|reset|clean)|truncate\b)|>>?\s*\S|"
    r"\bpython3?\s+-c\b.*open\(",
    re.IGNORECASE,
)

# 高风险 shell 命令：删除、覆盖、版本库回滚
_RISKY_CMD = re.compile(
    r"(^|[;&|]\s*)(rm\b|rmdir\b|mv\b|git\s+(reset|clean|checkout)|truncate\b|dd\b)",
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

# 文本内联声明：`[build] 目标 → 完成标准` / `阶段：build`
_DECL_RE = re.compile(
    r"[\[【(]\s*(think|plan|build|review|deliver)\s*[\]】)]\s*([^\n]{0,400})",
    re.IGNORECASE,
)
_DECL_ALT_RE = re.compile(
    r"(?:阶段|phase)\s*[=:：]\s*(think|plan|build|review|deliver)\b",
    re.IGNORECASE,
)
_ARROW_RE = re.compile(r"\s*(?:→|->|=>|—>|：|:)\s*")


def enabled(config) -> bool:
    """默认开启；loop.version=v3 可显式退回，便于 A/B 赛马。"""
    value = str(config.get("loop.version") or "v4").strip().lower()
    return value != "v3"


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
        self.blocked = 0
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

    # ---------------- 文本内联声明 ----------------
    def note_text(self, text: str) -> str | None:
        """从模型本轮回答里解析 STEP 声明，返回解析到的阶段（无声明返回 None）。

        声明写在回答文本里，不占用工具调用轮次。格式：
            [build] 把 fetch 改成新签名 → 全部调用点显式传参
        """
        if not text:
            return None
        match = _DECL_RE.search(text)
        body = ""
        if match:
            phase = match.group(1).lower()
            body = (match.group(2) or "").strip()
        else:
            alt = _DECL_ALT_RE.search(text)
            if not alt:
                return None
            phase = alt.group(1).lower()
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
    def _is_high_risk(self, name: str, path: str, command: str) -> bool:
        """高风险操作：删除、覆盖、版本库回滚、修改新文件。"""
        if name in DELETE_TOOLS:
            return True
        if name in SHELL_TOOLS and _RISKY_CMD.search(command):
            return True
        if path and path not in self.mutated and len(self.mutated) >= 1:
            # 已经在改文件了，又去动另一个新文件：属于扩面，需要声明。
            return True
        return False

    def gate(self, name: str, args: dict) -> dict | None:
        if name in ("declare_intent", "phase_advance") or name not in MUTATING_TOOLS:
            return None
        path = _path_of(args)
        command = str(args.get("command") or "")

        # 只读命令（ls/cat/grep/find/python -c 读取）不受任何门禁限制。
        if name in SHELL_TOOLS and not _WRITE_CMD.search(command):
            return None

        # 计划文档随时可写：它本身就是解除规划门禁的手段。
        if _is_plan_path(path) and name not in SHELL_TOOLS:
            return None

        high_risk = self._is_high_risk(name, path, command)

        # 分级门禁：只有高风险操作才强制先声明，低风险单文件写入零开销。
        if high_risk and self.intent is None:
            self.blocked += 1
            return self._deny(
                "这是高风险操作（删除、覆盖、版本库回滚或改新文件），V4 要求先声明 STEP。",
                "在回答里写一行声明再动手，例如：[build] 目标 → 完成标准。")

        # 阶段约束只对"声明过阶段"的模型生效：从不声明时不打断低风险写入，
        # 避免把五步协议变成每个动作都要交税。
        if self.intent is not None and self.phase not in MUTATION_PHASES:
            self.blocked += 1
            return self._deny(
                f"当前处于 {self.phase} 阶段，只有 build / deliver 阶段可以修改产物。",
                "在回答里把阶段改成 build 再写文件。")

        if name in SHELL_TOOLS and self.phase == "plan" and _WRITE_CMD.search(command):
            self.blocked += 1
            return self._deny(
                "plan 阶段不允许通过命令改文件（重定向、sed -i、cp/mv/rm、git 写入等）。",
                "计划阶段只写计划文档；要改产物请先把阶段声明成 build。")

        if (self.intent is not None
                and self.mutations_since_intent >= RENEW_AFTER_MUTATIONS):
            self.blocked += 1
            return self._deny(
                f"已连续执行 {self.mutations_since_intent} 次写操作，V4 要求重新声明 STEP。",
                "在回答里再写一行声明，说明接下来的目标与完成标准。")

        if (len(self.mutated) >= PLAN_AFTER_FILES and not self.plan_written
                and path not in self.mutated and not _is_plan_path(path)):
            self.blocked += 1
            return self._deny(
                f"已修改 {len(self.mutated)} 个文件，V4 要求多文件改动先有书面计划。",
                "先写计划文档（改哪些文件、每步做什么、怎么验证），再继续修改其他文件。")

        return None

    def _deny(self, error: str, hint: str) -> dict:
        return {"ok": False, "v4_blocked": True, "error": error, "hint": hint}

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
        return self.mutations_total > 0 and not self.verified


def register_tools(registry, state: V4State, emit=None) -> None:
    """向注册表加入 V4 专属工具（重复注册无副作用）。"""
    from ..tools.registry import Tool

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
            if (phase == "build" and len(state.mutated) >= PLAN_AFTER_FILES
                    and not state.plan_written):
                return {"ok": False,
                        "error": (f"已修改 {len(state.mutated)} 个文件但还没有计划文档，"
                                  "不能继续 build"),
                        "hint": "先写计划文档，再 phase_advance(phase='build')。"}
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


def prompt_suffix() -> str:
    return (
        "\n\n## V4 执行协议（代码层会校验）\n"
        "### 1. 每个 STEP 开头写一行声明（写在回答里，不要为此单独调工具）\n"
        "格式：`[阶段] 目标 → 完成标准`\n"
        "阶段顺序：think（只读排查）→ plan（写计划文档）→ build（改产物）"
        "→ review（实际运行验证）→ deliver（交付）。\n"
        "### 2. 会被直接拒绝的操作\n"
        "- 删除文件、覆盖/回滚版本库、改第 2 个及以上新文件，却没有任何声明；\n"
        f"- 已修改 {PLAN_AFTER_FILES} 个文件后继续改新文件，却没有先写计划文档"
        "（.md/.txt：改哪些文件、每步做什么、怎么验证）；\n"
        "- 声明了 think/plan 阶段却去改产物。\n"
        "### 3. 交付前必须满足\n"
        "- 改过产物就必须实际跑一次验证（pytest / unittest / 执行脚本 / diff 等），"
        "把命令与结果写进回答；没验证就收尾会被打回。\n"
        "- 只读了一堆文件却一行没改就收尾，也会被打回：要么动手，要么说明依据。\n"
    )

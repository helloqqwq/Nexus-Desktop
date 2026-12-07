"""V4 状态机：阶段、STEP 声明、规划门禁与验证门禁（提示词 + 代码双层）。

代码层规则（确定性，不依赖模型自觉）
------------------------------------
1. 阶段：think / plan / build / review / deliver。非计划文档的写操作只允许在
   build / deliver 阶段发生。
2. STEP：任何写操作或命令执行前必须有 declare_intent；每累计 8 次写操作后
   必须重新声明，避免一次声明覆盖整轮长任务。
3. 规划：修改到第 2 个文件后，必须先写计划文档（.md/.txt），才能继续改新文件。
4. plan 阶段禁止通过 shell 写文件（>、>>、sed -i、tee、cp、mv、rm 等）。
5. 验证：只要发生过写操作，最终回答前必须至少有一次验证类命令
   （pytest/unittest/npm test/cargo test/go test/python 脚本/diff 等）；
   否则主循环会把回答打回，要求先验证。

提示词层由 prompt_suffix() 提供同一套规则的说明与拒绝条件。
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
RENEW_AFTER_MUTATIONS = 8

# plan 阶段通过 shell 改文件的特征
_WRITE_CMD = re.compile(
    r"(^|[;&|]\s*)(sed\s+-i|tee\b|cp\b|mv\b|rm\b|mkdir\b|touch\b|dd\b|"
    r"patch\b|git\s+(apply|commit|checkout|reset)|truncate\b)|>>?\s*\S|"
    r"\bpython3?\s+-c\b.*open\(",
    re.IGNORECASE,
)

# 视为"验证"的命令特征
_VERIFY_CMD = re.compile(
    r"\b(pytest|unittest|tox|nox|npm\s+(test|run)|yarn\s+(test|run)|pnpm\s+test|"
    r"cargo\s+(test|run)|go\s+(test|run)|make\s+(test|check)|mvn\s+test|"
    r"gradle\s+test|rspec|jest|vitest|ctest|diff\b|bats)\b",
    re.IGNORECASE,
)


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

    # ---------------- 门禁 ----------------
    def gate(self, name: str, args: dict) -> dict | None:
        if name in ("declare_intent", "phase_advance") or name not in MUTATING_TOOLS:
            return None
        path = _path_of(args)
        command = str(args.get("command") or "")

        # 只读命令（ls/cat/grep/find/python -c 读取）不受阶段门禁限制。
        if name in SHELL_TOOLS and not _WRITE_CMD.search(command):
            return None

        # 计划文档随时可写：它本身就是解除规划门禁的手段。
        if _is_plan_path(path) and name not in SHELL_TOOLS:
            return None

        if self.intent is None:
            self.blocked += 1
            return self._deny(
                "V4 要求先声明 STEP：调用 write_file / run_command 之前，先调用 "
                "declare_intent(goal, phase, done_when)。",
                "先声明本轮目标、所处阶段与完成标准，再动手。")

        if self.phase not in MUTATION_PHASES:
            self.blocked += 1
            return self._deny(
                f"当前处于 {self.phase} 阶段，只有 build / deliver 阶段可以修改产物。",
                "读取与排查放在 think；计划写在 plan；改代码前调用 "
                "phase_advance(phase='build', reason=..., evidence=...)。")

        if name in SHELL_TOOLS and self.phase == "plan" and _WRITE_CMD.search(command):
            self.blocked += 1
            return self._deny(
                "plan 阶段不允许通过命令改文件（重定向、sed -i、cp/mv/rm、git 写入等）。",
                "计划阶段只写计划文档；要改产物请先 phase_advance 到 build。")

        if self.mutations_since_intent >= RENEW_AFTER_MUTATIONS:
            self.blocked += 1
            return self._deny(
                f"已连续执行 {self.mutations_since_intent} 次写操作，V4 要求重新声明 STEP。",
                "再次调用 declare_intent 说明接下来的目标与完成标准，再继续。")

        if (len(self.mutated) >= PLAN_AFTER_FILES and not self.plan_written
                and path not in self.mutated and not _is_plan_path(path)):
            self.blocked += 1
            return self._deny(
                f"已修改 {len(self.mutated)} 个文件，V4 要求多文件改动先有书面计划。",
                "先写计划文档（说明改哪些文件、每步做什么、怎么验证），再继续修改其他文件。")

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
        "\n\n## V4 执行协议（提示词层，代码层会强制校验）\n"
        "### 1. STEP 声明\n"
        "每次开始一大轮工具操作前，必须先调用 declare_intent(goal, phase, done_when)：\n"
        "- goal：这一轮要达成什么；done_when：用什么可验证的结果判断做完。\n"
        "- 未声明就写文件或执行命令，会被代码层直接拒绝并返回下一步提示。\n"
        "- 每累计 8 次写操作后需要重新声明，避免目标漂移。\n"
        "### 2. 阶段\n"
        "think（只读排查）→ plan（写计划文档）→ build（改产物）→ review（实际运行验证）"
        "→ deliver（交付）。\n"
        "- 只有 build / deliver 阶段可以修改产物；在 think 阶段写代码会被拒绝。\n"
        "- 进入 review / deliver 必须通过 phase_advance 提供 evidence。\n"
        "### 3. 规划\n"
        f"- 修改到第 {PLAN_AFTER_FILES} 个文件后，必须先写计划文档（.md/.txt："
        "要改哪些文件、每步做什么、怎么验证），否则无法继续改新文件。\n"
        "- plan 阶段不允许用重定向、sed -i、cp/mv/rm、git 写入等方式改代码。\n"
        "### 4. 验证\n"
        "- 只要改过产物，最终回答前必须至少运行一次验证（pytest / unittest / "
        "npm test / cargo test / go test / 实际执行脚本 / diff 等）；\n"
        "  没有验证就给出最终答案时，代码层会把回答打回，要求先验证。\n"
        "### 5. 拒绝条件速查\n"
        "- 未声明 STEP 就写文件 → 拒绝。\n"
        "- think/plan 阶段改产物 → 拒绝。\n"
        "- 多文件改动却没有计划文档 → 拒绝。\n"
        "- 改过产物却没验证就交付 → 打回一次，要求验证。\n"
        "- 只读了一堆文件、一行没改就交付 → 打回一次，要求动手或说明依据。\n"
    )

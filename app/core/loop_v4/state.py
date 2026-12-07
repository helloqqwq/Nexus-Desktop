"""V4 状态机：阶段、STEP 声明、多文件规划门禁。"""
from __future__ import annotations

from pathlib import PurePosixPath, PureWindowsPath

PHASES = ("think", "plan", "build", "review", "deliver")

# 会改变任务产物的工具：调用前必须有 STEP 声明，且受多文件规划门禁约束。
MUTATING_TOOLS = frozenset({
    "fs_write", "fs_edit", "fs_delete",
    "docx_write", "xlsx_write", "pptx_write", "html_to_pptx", "office_edit",
    "shell_exec", "shell_run",
})

# 修改到第 N 个文件后，必须存在计划文件才能继续改新文件。
PLAN_AFTER_FILES = 2


def enabled(config) -> bool:
    """默认开启；可用 loop.version=v3 显式退回，便于 A/B 赛马。"""
    value = str(config.get("loop.version") or "v4").strip().lower()
    return value != "v3"


def _is_plan_path(path: str) -> bool:
    suffix = PurePosixPath(str(path).replace("\\", "/")).suffix.lower()
    return suffix in (".md", ".markdown", ".txt")


def _path_of(args: dict) -> str:
    for key in ("path", "file", "dir", "dirs"):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list) and value:
            return str(value[0])
    command = args.get("command")
    if isinstance(command, str):
        return command[:200]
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

    # ---------------- 门禁 ----------------
    def gate(self, name: str, args: dict) -> dict | None:
        """返回 None 表示放行；返回 dict 表示以工具错误形式阻断本次调用。"""
        if name in ("declare_intent", "phase_advance"):
            return None
        if name not in MUTATING_TOOLS:
            return None
        path = _path_of(args)

        if self.intent is None:
            self.blocked += 1
            return self._deny(
                "V4 要求先声明 STEP：在调用写文件/执行命令之前，先调用 "
                "declare_intent(goal, phase, tools_planned, done_when)。",
                "先声明这一大轮要做什么、进入哪个阶段、完成标准是什么，再动手。")

        if self.phase == "plan" and not _is_plan_path(path):
            self.blocked += 1
            return self._deny(
                "当前处于 plan 阶段，只能读写计划文档（.md/.txt）。",
                "先用 fs_write 写出计划文件（要改哪些文件、每步做什么、怎么验证），"
                "然后 phase_advance(phase='build', evidence='计划文件路径') 再改代码。")

        if (len(self.mutated) >= PLAN_AFTER_FILES and not self.plan_written
                and path not in self.mutated and not _is_plan_path(path)):
            self.blocked += 1
            return self._deny(
                f"已修改 {len(self.mutated)} 个文件，V4 规则要求多文件改动先有书面计划。",
                "先 fs_write 写一个计划文件（例如 docs/plan.md），再继续修改其他文件。")

        return None

    def _deny(self, error: str, hint: str) -> dict:
        return {"ok": False, "v4_blocked": True, "error": error, "hint": hint}

    # ---------------- 状态更新 ----------------
    def observe(self, name: str, args: dict, result: dict) -> None:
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
            path = _path_of(args)
            if path and not path.startswith("bash ") and len(path) < 400:
                self.mutated[path] = self.mutated.get(path, 0) + 1
                if _is_plan_path(path):
                    self.plan_written = True


def register_tools(registry, state: V4State, emit=None) -> None:
    """向注册表加入 V4 专属工具（重复注册无副作用）。"""
    from ..tools.registry import Tool

    if registry.get("declare_intent") is None:
        def declare_intent(args: dict) -> dict:
            phase = str(args.get("phase") or "think").lower()
            if phase not in PHASES:
                return {"ok": False,
                        "error": f"phase 必须是 {', '.join(PHASES)} 之一"}
            goal = str(args.get("goal") or "").strip()
            if not goal:
                return {"ok": False, "error": "缺少 goal"}
            state.intent = {"goal": goal[:500], "phase": phase,
                            "done_when": str(args.get("done_when") or "")[:500],
                            "tools_planned": args.get("tools_planned") or []}
            state.phase = phase
            state.phase_log.append({"phase": phase, "reason": "declare_intent"})
            if emit:
                emit({"type": "step", "phase": phase, "goal": goal[:500],
                      "done_when": str(args.get("done_when") or "")[:500]})
            return {"ok": True, "phase": phase,
                    "output": f"已记录 STEP：阶段={phase}，目标={goal[:120]}",
                    "next": "按声明执行；写文件/跑命令前保持当前阶段。"}

        registry.add(Tool(
            name="declare_intent",
            description=("STEP 声明：在每一大轮工具操作前说明要做什么。"
                         "参数 goal=本轮目标，phase=think/plan/build/review/deliver，"
                         "done_when=完成标准；未声明就写文件或执行命令会被拒绝。"),
            parameters={
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "description": "这一大轮要达成的目标"},
                    "phase": {"type": "string", "enum": list(PHASES)},
                    "done_when": {"type": "string", "description": "可验证的完成标准"},
                    "tools_planned": {"type": "array", "items": {"type": "string"},
                                      "description": "计划使用的工具"},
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
                return {"ok": False,
                        "error": f"phase 必须是 {', '.join(PHASES)} 之一"}
            evidence = str(args.get("evidence") or "").strip()
            if phase in ("review", "deliver") and not evidence:
                return {"ok": False,
                        "error": "进入 review/deliver 需要 evidence（验证命令与结果、产物路径）"}
            if (phase == "build" and len(state.mutated) >= PLAN_AFTER_FILES
                    and not state.plan_written):
                return {"ok": False,
                        "error": (f"已修改 {len(state.mutated)} 个文件但还没有计划文件，"
                                  "不能继续 build"),
                        "hint": "先写计划文件，再 phase_advance(phase='build')。"}
            state.phase = phase
            state.phase_log.append({"phase": phase,
                                    "reason": str(args.get("reason") or "")[:200],
                                    "evidence": evidence[:300]})
            if emit:
                emit({"type": "phase", "phase": phase, "evidence": evidence[:300]})
            return {"ok": True, "phase": phase,
                    "output": f"已切换到 {phase} 阶段"}

        registry.add(Tool(
            name="phase_advance",
            description=("阶段推进：think → plan → build → review → deliver。"
                         "进入 review/deliver 必须给出 evidence（验证命令与结果、产物路径）。"),
            parameters={
                "type": "object",
                "properties": {
                    "phase": {"type": "string", "enum": list(PHASES)},
                    "reason": {"type": "string"},
                    "evidence": {"type": "string",
                                 "description": "验证证据：命令与输出摘要、产物路径"},
                },
                "required": ["phase"],
            },
            handler=phase_advance,
            tag="planning",
        ))


def prompt_suffix() -> str:
    return (
        "\n\n## V4 执行协议（强制）\n"
        "1. 每一大轮工具操作前，先调用 declare_intent(goal, phase, done_when) 声明："
        "这一轮要做什么、处于哪个阶段、完成标准是什么。未声明就写文件或执行命令会被拒绝。\n"
        "2. 阶段顺序：think（读资料、定位问题）→ plan（写计划文档）→ build（改代码/写文件）"
        "→ review（实际运行验证）→ deliver（交付结论）。用 phase_advance 推进，"
        "进入 review/deliver 时必须提供 evidence。\n"
        f"3. 多文件改动：修改到第 {PLAN_AFTER_FILES} 个文件后，必须先写出计划文档"
        "（.md/.txt，说明改哪些文件、每步做什么、怎么验证），否则后续文件写入会被拒绝。\n"
        "4. plan 阶段只允许读写计划文档；不要在 plan 阶段改代码。\n"
        "5. 交付前必须实际运行验证（review），把命令与结果作为 evidence；"
        "不要只读代码就宣称完成。\n"
    )

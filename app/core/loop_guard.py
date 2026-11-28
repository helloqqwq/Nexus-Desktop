"""Agent 循环守卫：重复调用、连续失败、只读空转与步数预算。

参考 OpenHands StuckDetector（重复 action/observation、action/error、交替模式）
与 Cline 的 consecutive mistake limit：不设硬性轮次上限，先提醒模型换策略，
仍然重复或超过预算时再强制收尾，避免一句话任务无限堆工具调用。
"""
from __future__ import annotations

import hashlib
import json

READ_TOOLS = {
    "fs_read", "fs_list", "fs_search", "fs_glob",
    "web_search", "web_fetch", "ui_tree", "ui_windows", "ui_find",
    "proc_list", "service_list", "sys_info",
}

MAX_STEPS = 80          # 单轮用户请求最多工具步数（超过后强制收尾）
SOFT_STEPS = 30         # 提醒模型先小结
NUDGE_REPEAT = 3        # 连续相同调用达到该次数时提醒
MAX_REPEAT = 5          # 连续相同调用达到该次数时强制收尾
NUDGE_SAME_ERROR = 2    # 同一调用连续报同样的错，提醒
MAX_SAME_ERROR = 4      # 同一调用连续报同样的错，强制收尾
MAX_READ_STREAK = 10    # 连续只读调用，提醒动手
MAX_FAILURES = 6        # 单轮失败总数，提醒检查


def tool_signature(name: str, args) -> str:
    try:
        text = json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = str(args)
    # 长参数（比如整段文件内容）只取前缀 + 摘要，避免每次微小差异被当成新调用
    if len(text) > 600:
        digest = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:16]
        text = text[:280] + "#" + digest
    return str(name or "") + "|" + text


def _error_of(result) -> str:
    if not isinstance(result, dict) or result.get("ok"):
        return ""
    return str(result.get("error") or result.get("message") or "")[:300]


class LoopGuard:
    """记录一轮对话里的工具调用，给出提醒或收尾建议。"""

    def __init__(self, max_steps: int = MAX_STEPS, soft_steps: int = SOFT_STEPS):
        self.max_steps = max(4, int(max_steps))
        self.soft_steps = max(2, int(soft_steps))
        self.calls: list[dict] = []
        self.nudged: set[str] = set()
        self.failures = 0

    @property
    def steps(self) -> int:
        return len(self.calls)

    def record(self, name: str, args, result) -> dict:
        """记录一次调用，返回 {action: continue|nudge|stop, ...}。"""
        sig = tool_signature(name, args)
        error = _error_of(result)
        ok = not error
        self.calls.append({"name": name, "sig": sig, "ok": ok, "error": error})
        if not ok:
            self.failures += 1

        repeat, same_error = self._streaks(sig, error)

        if self.steps >= self.max_steps:
            return {"action": "stop", "reason": "step_budget", "count": self.steps}
        if repeat >= MAX_REPEAT:
            return {"action": "stop", "reason": "repeat", "name": name, "count": repeat}
        if same_error and same_error[1] >= MAX_SAME_ERROR:
            return {"action": "stop", "reason": "same_error", "name": name,
                    "count": same_error[1], "error": same_error[0]}

        if repeat == NUDGE_REPEAT and "repeat" not in self.nudged:
            self.nudged.add("repeat")
            return {"action": "nudge", "reason": "repeat", "name": name, "count": repeat}
        if same_error and same_error[1] == NUDGE_SAME_ERROR and "same_error" not in self.nudged:
            self.nudged.add("same_error")
            return {"action": "nudge", "reason": "same_error", "name": name,
                    "count": same_error[1], "error": same_error[0]}
        if self.steps == self.soft_steps and "soft_budget" not in self.nudged:
            self.nudged.add("soft_budget")
            return {"action": "nudge", "reason": "soft_budget", "count": self.steps}
        if self._read_streak() >= MAX_READ_STREAK and "read_streak" not in self.nudged:
            self.nudged.add("read_streak")
            return {"action": "nudge", "reason": "read_streak",
                    "count": self._read_streak()}
        if self.failures >= MAX_FAILURES and "failures" not in self.nudged:
            self.nudged.add("failures")
            return {"action": "nudge", "reason": "failures", "count": self.failures}
        return {"action": "continue"}

    def _streaks(self, sig: str, error: str) -> tuple[int, tuple[str, int] | None]:
        repeat = 0
        for item in reversed(self.calls):
            if item["sig"] != sig:
                break
            repeat += 1
        same_error = None
        if error:
            count = 0
            for item in reversed(self.calls):
                if item["sig"] != sig or item["error"] != error:
                    break
                count += 1
            if count:
                same_error = (error, count)
        return repeat, same_error

    def _read_streak(self) -> int:
        count = 0
        for item in reversed(self.calls):
            if item["name"] not in READ_TOOLS:
                break
            count += 1
        return count

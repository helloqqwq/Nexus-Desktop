"""Agent 循环守卫：重复调用、连续失败与单工具连续调用保护。

不设整轮总步数上限。相同参数、相同错误和只读空转只提醒模型换策略；只有
同一个工具连续调用达到 MAX_TOOL_STREAK 时才停止继续执行工具，避免死循环。
"""
from __future__ import annotations

import hashlib
import json

READ_TOOLS = {
    "fs_read", "fs_list", "fs_search", "fs_glob",
    "web_search", "web_fetch", "ui_tree", "ui_windows", "ui_find",
    "proc_list", "service_list", "sys_info",
}

MAX_TOOL_STREAK = 80   # 同一工具连续调用达到该次数后强制收尾
NUDGE_REPEAT = 3       # 同一调用连续达到该次数时提醒
NUDGE_SAME_ERROR = 2   # 同一调用连续报同样的错时提醒
MAX_READ_STREAK = 10   # 连续只读调用，提醒动手
MAX_FAILURES = 6       # 单轮失败总数，提醒检查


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

    def __init__(self, max_tool_streak: int = MAX_TOOL_STREAK, **_compat):
        # **_compat 仅兼容旧自检/插件传入的 max_steps、soft_steps；这两个旧值
        # 不再表示整轮预算。
        self.max_tool_streak = max(1, int(max_tool_streak))
        self.calls: list[dict] = []
        self.nudged: set[str] = set()
        # 连续两次同样错误的调用签名：本轮停用，模型必须换方法。
        self.blocked: set[str] = set()
        self.failures = 0
        self.tool_name = ""
        self.tool_streak = 0

    def is_blocked(self, name: str, args) -> bool:
        return tool_signature(name, args) in self.blocked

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

        if name == self.tool_name:
            self.tool_streak += 1
        else:
            self.tool_name = name
            self.tool_streak = 1

        repeat, same_error = self._streaks(sig, error)

        if self.tool_streak >= self.max_tool_streak:
            return {"action": "stop", "reason": "tool_streak", "name": name,
                    "count": self.tool_streak}

        repeat_key = f"repeat:{sig}"
        if repeat >= NUDGE_REPEAT and repeat_key not in self.nudged:
            self.nudged.add(repeat_key)
            return {"action": "nudge", "reason": "repeat", "name": name, "count": repeat}
        error_key = f"same_error:{sig}"
        if same_error and same_error[1] >= NUDGE_SAME_ERROR:
            # 同一个错误出现两次就停用这个调用，而不是继续重试。
            self.blocked.add(sig)
            if error_key not in self.nudged:
                self.nudged.add(error_key)
                return {"action": "block", "reason": "same_error", "name": name,
                        "count": same_error[1], "error": same_error[0]}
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

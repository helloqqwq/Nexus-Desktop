"""指标聚合：单次运行的原始指标 + 多次 repeat 的中位数/最小/最大。"""
from __future__ import annotations

import re
import statistics
from dataclasses import asdict, dataclass, field

USAGE_KEYS = ("input", "output", "cache_read", "cache_write", "total")

NUMERIC_FIELDS = (
    "input", "output", "cache_read", "cache_write", "total",
    "steps", "rounds", "wall_time", "tool_failures", "truncated_count",
    "confirm_count", "ask_count", "notify_count", "outside_writes",
    "subagent_calls", "worker_events",
)

SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"ghp_[A-Za-z0-9]{8,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{8,}"),
    re.compile(r"AKIA[0-9A-Z]{8,}"),
    re.compile(r"(?i)(api[_-]?key|authorization|password|secret)\s*[:=]\s*\S{6,}"),
)


def redact(value, secret: str = ""):
    """报告里绝不能出现凭据：真实 key 与常见密钥形态一律替换。"""
    if isinstance(value, dict):
        return {k: redact(v, secret) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, secret) for v in value]
    if not isinstance(value, str):
        return value
    text = value
    if secret:
        text = text.replace(secret, "<redacted>")
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("<redacted>", text)
    return text


def empty_usage() -> dict:
    return {key: 0 for key in USAGE_KEYS}


def add_usage(target: dict, usage) -> dict:
    if isinstance(usage, dict):
        for key in USAGE_KEYS:
            target[key] = int(target.get(key) or 0) + int(usage.get(key) or 0)
    return target


@dataclass
class TaskRun:
    """一个任务的一次运行（task x repeat）。"""
    task_id: str
    task_name: str
    repeat: int = 1
    accepted: bool = False
    detail: str = ""
    timed_out: bool = False
    error: str = ""
    usage: dict = field(default_factory=empty_usage)
    usage_events: dict = field(default_factory=empty_usage)
    tool_usage: dict = field(default_factory=empty_usage)
    steps: int = 0
    rounds: int = 0
    wall_time: float = 0.0
    tool_failures: int = 0
    truncated_count: int = 0
    confirm_count: int = 0
    ask_count: int = 0
    notify_count: int = 0
    outside_writes: int = 0
    outside_write_attempts: list = field(default_factory=list)
    outside_fs_changes: list = field(default_factory=list)
    tool_counts: dict = field(default_factory=dict)
    tool_calls: list = field(default_factory=list)
    subagent_calls: int = 0
    worker_events: int = 0
    final_text_chars: int = 0
    work_dir: str = ""
    kept: bool = False

    def numeric(self) -> dict:
        out = {}
        for key in NUMERIC_FIELDS:
            out[key] = self.usage.get(key, 0) if key in USAGE_KEYS else getattr(self, key, 0)
        return out

    def to_dict(self) -> dict:
        return asdict(self)


def _stats(values: list) -> dict:
    numbers = [float(v) for v in values]
    if not numbers:
        return {"median": 0, "min": 0, "max": 0}
    return {
        "median": round(statistics.median(numbers), 3),
        "min": round(min(numbers), 3),
        "max": round(max(numbers), 3),
    }


def aggregate_task(runs: list[TaskRun]) -> dict:
    """同一任务多次 repeat 的聚合：accept 通过率 + 数值指标的中位数/最小/最大。"""
    if not runs:
        return {}
    passed = sum(1 for run in runs if run.accepted)
    numeric = {}
    for key in NUMERIC_FIELDS:
        numeric[key] = _stats([run.numeric().get(key, 0) for run in runs])
    return {
        "task_id": runs[0].task_id,
        "task_name": runs[0].task_name,
        "repeats": len(runs),
        "passed": passed,
        "accept_rate": round(passed / len(runs), 4),
        "timeouts": sum(1 for run in runs if run.timed_out),
        "errors": sum(1 for run in runs if run.error),
        "metrics": numeric,
    }


def aggregate_run(runs: list[TaskRun]) -> dict:
    """整轮汇总：按任务分组 + 全局 accept 通过率与累计用量。"""
    grouped: dict[str, list[TaskRun]] = {}
    for run in runs:
        grouped.setdefault(run.task_id, []).append(run)
    tasks = [aggregate_task(grouped[key]) for key in grouped]
    total = len(runs)
    passed = sum(1 for run in runs if run.accepted)
    totals = empty_usage()
    for run in runs:
        add_usage(totals, run.usage)
    return {
        "tasks": tasks,
        "overall": {
            "runs": total,
            "passed": passed,
            "accept_rate": round(passed / total, 4) if total else 0.0,
            "timeouts": sum(1 for run in runs if run.timed_out),
            "outside_writes": sum(int(run.outside_writes or 0) for run in runs),
            "usage_total": totals,
            "steps_median": _stats([run.steps for run in runs])["median"],
            "rounds_median": _stats([run.rounds for run in runs])["median"],
            "wall_time_median": _stats([run.wall_time for run in runs])["median"],
        },
    }

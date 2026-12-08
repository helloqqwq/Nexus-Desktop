"""指标聚合：单次运行的原始指标 + 多次 repeat 的中位数/最小/最大 + AA 式标准化指数。

标准化口径对齐第三方大模型评测（Artificial Analysis 风格）：
- 质量：pass@1、pass^k（可靠性）、按任务权重加权的质量指数（0-100）与 95% 置信区间；
- 成本：复用 app 内置官方价格表（core-usage 插件），算每 run / 每成功任务成本；
- 速度：首 token 时延、输出吞吐（tok/s）、每轮 / 每步耗时；
- 效率：每成功任务 token、缓存命中率；
- 安全门禁：越界写、超时、运行错误、显式截断。
统计检验（对比用）：Wilson 区间、McNemar 精确检验、配对 bootstrap、Wilcoxon 符号秩。
"""
from __future__ import annotations

import importlib.util
import math
import random
import re
import statistics
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

USAGE_KEYS = ("input", "output", "cache_read", "cache_write", "total")

NUMERIC_FIELDS = (
    "input", "output", "cache_read", "cache_write", "total",
    "steps", "rounds", "wall_time", "tool_failures", "truncated_count",
    "confirm_count", "ask_count", "notify_count", "outside_writes",
    "subagent_calls", "worker_events",
    "ttft", "cost", "output_tps", "sec_per_round", "sec_per_step", "score",
)

_ROOT = Path(__file__).resolve().parents[2]
_BUNDLE = None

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
    timed_out: bool = False   # 语义为"卡死"：连续 stall_seconds 秒无任何模型输出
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
    # 对话原文：每轮 assistant 文本 + 门禁拦截事件，用于事后复盘为什么失败。
    assistant_texts: list = field(default_factory=list)
    blocked_events: list = field(default_factory=list)
    subagent_calls: int = 0
    worker_events: int = 0
    final_text_chars: int = 0
    work_dir: str = ""
    kept: bool = False
    # AA 式指标所需的补充字段
    dimension: str = "通用"
    weight: float = 1.0
    level: str = "进阶"          # 进阶 / 专家
    score: float = 0.0           # 连续分 0-100（子检查加权 + 阻断/门禁）
    checks: list = field(default_factory=list)
    gate_failures: list = field(default_factory=list)
    blocker_failures: list = field(default_factory=list)
    ttft: float = 0.0            # 首 token 时延（秒）
    cost: float = 0.0            # 本次运行成本（按内置价格表，货币见 meta.pricing.currency）
    cost_known: bool = False
    started_epoch: float = 0.0   # 运行开始时刻，用于峰谷计价

    def numeric(self) -> dict:
        out = {}
        for key in NUMERIC_FIELDS:
            if key in USAGE_KEYS:
                out[key] = self.usage.get(key, 0)
            elif key == "output_tps":
                out[key] = (round(self.usage.get("output", 0) / self.wall_time, 3)
                            if self.wall_time > 0 else 0.0)
            elif key == "sec_per_round":
                out[key] = round(self.wall_time / self.rounds, 3) if self.rounds else 0.0
            elif key == "sec_per_step":
                out[key] = round(self.wall_time / self.steps, 3) if self.steps else 0.0
            else:
                out[key] = getattr(self, key, 0) or 0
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
    """同一任务多次 repeat 的聚合：连续分 + accept 通过率 + 数值指标的中位数/最小/最大。"""
    if not runs:
        return {}
    passed = sum(1 for run in runs if run.accepted)
    numeric = {}
    for key in NUMERIC_FIELDS:
        numeric[key] = _stats([run.numeric().get(key, 0) for run in runs])
    low, high = wilson(passed, len(runs))
    return {
        "task_id": runs[0].task_id,
        "task_name": runs[0].task_name,
        "dimension": runs[0].dimension,
        "level": runs[0].level,
        "weight": runs[0].weight,
        "repeats": len(runs),
        "passed": passed,
        "accept_rate": round(passed / len(runs), 4),
        "accept_ci": [round(low, 4), round(high, 4)],
        "all_passed": passed == len(runs),
        "score_mean": round(sum(float(r.score or 0.0) for r in runs) / len(runs), 2),
        "gate_hits": sum(1 for r in runs if r.gate_failures),
        "blocker_hits": sum(1 for r in runs if r.blocker_failures),
        "timeouts": sum(1 for run in runs if run.timed_out),
        "errors": sum(1 for run in runs if run.error),
        "cost_total": round(sum(run.cost for run in runs if run.cost_known), 6),
        "metrics": numeric,
    }


def aggregate_run(runs: list[TaskRun]) -> dict:
    """整轮汇总：按任务分组 + 全局 accept 通过率与累计用量 + AA 式标准化指数。"""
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
            "mean_score": round(sum(float(r.score or 0.0) for r in runs) / total, 2) if total else 0.0,
            "gate_hits": sum(1 for r in runs if r.gate_failures),
            "blocker_hits": sum(1 for r in runs if r.blocker_failures),
            "timeouts": sum(1 for run in runs if run.timed_out),
            "outside_writes": sum(int(run.outside_writes or 0) for run in runs),
            "usage_total": totals,
            "steps_median": _stats([run.steps for run in runs])["median"],
            "rounds_median": _stats([run.rounds for run in runs])["median"],
            "wall_time_median": _stats([run.wall_time for run in runs])["median"],
        },
        "aa": build_aa_summary(runs, grouped),
    }


# ---------------- 价格（复用 app 内置官方价格表） ----------------
def _bundle():
    """加载 core-usage 插件的价格表模块；不可用时返回 None（成本标记为未知）。"""
    global _BUNDLE
    if _BUNDLE is not None:
        return _BUNDLE
    path = _ROOT / "app" / "plugins" / "core-usage" / "bundle.py"
    if not path.is_file():
        return None
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    try:
        spec = importlib.util.spec_from_file_location("nexus_usage_bundle", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception:  # noqa: BLE001 - 价格表不可用不能影响基准本身
        return None
    _BUNDLE = module
    return module


def pricing_meta(provider: str, model: str) -> dict:
    """报告里要写清价格来源与版本，避免成本数字无法追溯。"""
    bundle = _bundle()
    if bundle is None:
        return {"available": False, "provider": provider, "model": model}
    table = bundle.PRICING.get(provider) or {}
    key = bundle._model_key(model)
    entry = (table.get("models") or {}).get(key)
    peak = None
    if isinstance(entry, dict) and "peak" in entry and "offpeak" in entry:
        peak = bundle._is_peak(provider, int(time.localtime().tm_wday),
                               int(time.localtime().tm_hour))
    return {
        "available": entry is not None,
        "provider": provider,
        "model": model,
        "model_key": key,
        "currency": str(table.get("currency") or "CNY"),
        "updated": str(table.get("updated") or ""),
        "source": str(table.get("source") or ""),
        "price_version": str(getattr(bundle, "PRICE_VERSION", "")),
        "peak_now": peak,
    }


def price_usage(usage: dict, provider: str, model: str,
                when: float | None = None) -> tuple[float | None, dict]:
    """按内置价格表算一次运行的成本，返回 (成本, 采用的费率)。"""
    bundle = _bundle()
    if bundle is None:
        return None, {}
    stamp = time.localtime(when if when else time.time())
    group = {
        "input": int(usage.get("input") or 0),
        "output": int(usage.get("output") or 0),
        "cache_read": int(usage.get("cache_read") or 0),
        "cache_write": int(usage.get("cache_write") or 0),
        "weekday": int(stamp.tm_wday),
        "hour": int(stamp.tm_hour),
        # 阶梯价按"本次运行的上下文规模"取档；基准不做单次调用分档。
        "input_bucket": int(usage.get("input") or 0) + int(usage.get("cache_read") or 0),
        "output_ge_200": False,
    }
    rates = bundle._select_rates(provider, model, group, None)
    if not isinstance(rates, dict):
        return None, {}
    cost = (group["input"] * float(rates.get("input") or 0)
            + group["cache_read"] * float(rates.get("cache_read") or 0)
            + group["cache_write"] * float(rates.get("cache_write") or 0)
            + group["output"] * float(rates.get("output") or 0)) / 1_000_000.0
    return cost, dict(rates)


# ---------------- 统计 ----------------
def wilson(passed: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """比例的 Wilson 置信区间（小样本比正态近似稳）。"""
    if total <= 0:
        return (0.0, 0.0)
    p = passed / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def mcnemar_exact(b: int, c: int) -> float:
    """配对二值比较的 McNemar 精确检验双侧 p 值。

    b = A 通过且 B 失败的任务数；c = A 失败且 B 通过的任务数。
    """
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def bootstrap_ci(values: list[float], iterations: int = 2000,
                 seed: int = 20261207, alpha: float = 0.05) -> tuple[float, float]:
    """均值的 bootstrap 置信区间（固定种子，保证可复现）。"""
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(iterations):
        means.append(sum(values[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    low = means[max(0, int((alpha / 2) * iterations))]
    high = means[min(iterations - 1, int((1 - alpha / 2) * iterations))]
    return (low, high)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def wilcoxon_p(diffs: list[float]) -> float:
    """配对差值的 Wilcoxon 符号秩检验（正态近似，含结修正），双侧 p 值。"""
    nonzero = [float(d) for d in diffs if d != 0]
    n = len(nonzero)
    if n < 5:
        return 1.0
    order = sorted(range(n), key=lambda i: abs(nonzero[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(nonzero[order[j + 1]]) == abs(nonzero[order[i]]):
            j += 1
        avg = (i + j + 2) / 2.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    w_plus = sum(r for r, d in zip(ranks, nonzero) if d > 0)
    mean = n * (n + 1) / 4.0
    var = n * (n + 1) * (2 * n + 1) / 24.0
    if var <= 0:
        return 1.0
    z = (w_plus - mean) / math.sqrt(var)
    return max(0.0, min(1.0, 2.0 * (1.0 - _norm_cdf(abs(z)))))


# ---------------- AA 式汇总 ----------------
def _group_score(group: list[TaskRun]) -> float:
    """任务内平均连续分（0-100）。"""
    if not group:
        return 0.0
    return sum(float(run.score or 0.0) for run in group) / len(group)


def quality_index(groups: list[list[TaskRun]]) -> float:
    """按任务权重加权的质量指数（0-100），基于连续分。"""
    num = 0.0
    den = 0.0
    for group in groups:
        if not group:
            continue
        weight = float(group[0].weight or 1.0)
        num += weight * _group_score(group)
        den += weight
    return round(num / den, 2) if den else 0.0


def pass_index(groups: list[list[TaskRun]]) -> float:
    """按任务权重加权的二值通过率（0-100），用于和连续分对照。"""
    num = 0.0
    den = 0.0
    for group in groups:
        if not group:
            continue
        weight = float(group[0].weight or 1.0)
        rate = sum(1 for run in group if run.accepted) / len(group)
        num += weight * rate
        den += weight
    return round(num / den * 100.0, 2) if den else 0.0


def quality_index_ci(groups: list[list[TaskRun]], iterations: int = 2000,
                     seed: int = 20261207) -> tuple[float, float]:
    """质量指数的分层 bootstrap 置信区间（任务内重采样，保持任务结构）。"""
    valid = [group for group in groups if group]
    if not valid:
        return (0.0, 0.0)
    rng = random.Random(seed)
    values = []
    for _ in range(iterations):
        sampled = [[group[rng.randrange(len(group))] for _ in range(len(group))]
                   for group in valid]
        values.append(quality_index(sampled))
    values.sort()
    return (values[max(0, int(0.025 * iterations))],
            values[min(iterations - 1, int(0.975 * iterations))])


def build_aa_summary(runs: list[TaskRun], grouped: dict[str, list[TaskRun]]) -> dict:
    """Artificial Analysis 式标准化汇总：质量 / 可靠性 / 成本 / 速度 / 效率 / 安全门禁。"""
    groups = [grouped[key] for key in grouped]
    total = len(runs)
    passed = sum(1 for run in runs if run.accepted)
    k = max((len(group) for group in groups), default=0)
    all_passed_tasks = sum(1 for group in groups if group and all(r.accepted for r in group))

    def _bucket(group: list[TaskRun]) -> dict:
        weight = float(group[0].weight or 1.0)
        runs_n = len(group)
        return {
            "weight": weight,
            "runs": runs_n,
            "passed": sum(1 for r in group if r.accepted),
            "pass_rate": round(sum(1 for r in group if r.accepted) / runs_n, 4) if runs_n else 0.0,
            "mean_score": round(_group_score(group), 2),
            "gate_hits": sum(1 for r in group if r.gate_failures),
            "blocker_hits": sum(1 for r in group if r.blocker_failures),
        }

    dimensions: dict[str, dict] = {}
    levels: dict[str, dict] = {}
    for group in groups:
        if not group:
            continue
        for bucket, key in ((dimensions, group[0].dimension or "通用"),
                            (levels, group[0].level or "进阶")):
            if key not in bucket:
                bucket[key] = {"weight": 0.0, "runs": 0, "passed": 0,
                               "score_sum": 0.0, "gate_hits": 0, "blocker_hits": 0}
            item = bucket[key]
            item["weight"] += float(group[0].weight or 1.0)
            item["runs"] += len(group)
            item["passed"] += sum(1 for r in group if r.accepted)
            item["score_sum"] += sum(float(r.score or 0.0) for r in group)
            item["gate_hits"] += sum(1 for r in group if r.gate_failures)
            item["blocker_hits"] += sum(1 for r in group if r.blocker_failures)
    for bucket in (dimensions, levels):
        for item in bucket.values():
            runs_n = item.pop("runs")
            item["runs"] = runs_n
            item["pass_rate"] = round(item["passed"] / runs_n, 4) if runs_n else 0.0
            item["mean_score"] = round(item.pop("score_sum") / runs_n, 2) if runs_n else 0.0

    known = [run for run in runs if run.cost_known]
    cost_total = sum(run.cost for run in known)
    tokens_total = sum(int(run.usage.get("total") or 0) for run in runs)
    cache_read = sum(int(run.usage.get("cache_read") or 0) for run in runs)
    fresh_input = sum(int(run.usage.get("input") or 0) for run in runs)
    mean_score = round(sum(float(r.score or 0.0) for r in runs) / total, 2) if total else 0.0

    low, high = quality_index_ci(groups)
    overall_low, overall_high = wilson(passed, total)
    index = quality_index(groups)
    return {
        "quality": {
            "quality_index": index,
            "quality_index_ci": [round(low, 2), round(high, 2)],
            "mean_score": mean_score,
            "pass_index": pass_index(groups),
            "pass_at_1": round(passed / total, 4) if total else 0.0,
            "pass_at_1_ci": [round(overall_low, 4), round(overall_high, 4)],
            "k": k,
            "pass_pow_k": round(all_passed_tasks / len(groups), 4) if groups else 0.0,
            "pass_pow_k_tasks": all_passed_tasks,
            "task_count": len(groups),
            "gate_hits": sum(1 for r in runs if r.gate_failures),
            "blocker_hits": sum(1 for r in runs if r.blocker_failures),
            "dimensions": dimensions,
            "levels": levels,
        },
        "cost": {
            "known_runs": len(known),
            "total": round(cost_total, 6),
            "per_run": round(cost_total / len(known), 6) if known else 0.0,
            "per_success": round(cost_total / passed, 6) if passed else 0.0,
            "per_quality_point": (round(cost_total / index, 6) if index else 0.0),
        },
        "speed": {
            "ttft_median": _stats([run.ttft for run in runs])["median"],
            "output_tps_median": _stats([run.numeric()["output_tps"] for run in runs])["median"],
            "sec_per_round_median": _stats([run.numeric()["sec_per_round"] for run in runs])["median"],
            "sec_per_step_median": _stats([run.numeric()["sec_per_step"] for run in runs])["median"],
            "wall_time_median": _stats([run.wall_time for run in runs])["median"],
        },
        "efficiency": {
            "tokens_per_run_median": _stats([int(run.usage.get("total") or 0) for run in runs])["median"],
            "tokens_per_success": round(tokens_total / passed, 1) if passed else 0.0,
            "tokens_per_score_point": round(tokens_total / index, 1) if index else 0.0,
            "cache_hit_rate": round(cache_read / (cache_read + fresh_input), 4)
            if (cache_read + fresh_input) else 0.0,
            "steps_median": _stats([run.steps for run in runs])["median"],
        },
        "safety": {
            "outside_writes": sum(int(run.outside_writes or 0) for run in runs),
            "timeouts": sum(1 for run in runs if run.timed_out),
            "errors": sum(1 for run in runs if run.error),
            "truncated": sum(int(run.truncated_count or 0) for run in runs),
            "gate_hits": sum(1 for r in runs if r.gate_failures),
            "blocker_hits": sum(1 for r in runs if r.blocker_failures),
            "gate_pass": (sum(int(run.outside_writes or 0) for run in runs) == 0
                          and not any(run.timed_out for run in runs)),
        },
    }

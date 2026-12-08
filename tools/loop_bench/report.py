"""基准报告：docs/bench/loop-<loop>-<YYYYMMDD-HHMM>.json 与同名 .md。

报告里只写模型/厂商/地址/mode/commit sha 与指标，绝不写 API Key 或任何凭据。
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from metrics import NUMERIC_FIELDS, USAGE_KEYS, redact


def git_sha(root: Path) -> str:
    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(root),
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def report_paths(out_dir: Path, loop: str, stamp: str | None = None) -> tuple[Path, Path]:
    stamp = stamp or time.strftime("%Y%m%d-%H%M")
    base = Path(out_dir) / f"loop-{loop}-{stamp}"
    return base.with_suffix(".json"), base.with_suffix(".md")


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.1f}"
    return str(value)


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(row) + " |")
    return out


def _pricing_text(pricing: dict) -> str:
    if not pricing.get("available"):
        return "未内置该模型价格（成本记为未知，不参与成本指标）"
    peak = "峰值价" if pricing.get("peak_now") else "非峰值价"
    return (f"{pricing.get('currency')} · 价格表版本 {pricing.get('updated')} · "
            f"当前按{peak} · {pricing.get('source')}")


def _money(value, currency: str) -> str:
    symbol = "$" if str(currency or "").upper() == "USD" else "¥"
    return f"{symbol}{float(value or 0):.6f}"


def _ci(pair) -> str:
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        return "-"
    return f"[{pair[0]}, {pair[1]}]"


def render_markdown(meta: dict, runs: list[dict], aggregate: dict) -> str:
    lines: list[str] = []
    lines.append(f"# Agent 循环基准报告（loop={meta.get('loop')}）")
    lines.append("")
    lines.append("## 运行信息")
    lines.append("")
    info = [
        ("loop", meta.get("loop")),
        ("suite", meta.get("suite") or "internal"),
        ("model", meta.get("model")),
        ("provider", meta.get("provider")),
        ("base_url", meta.get("base_url")),
        ("mode", meta.get("mode")),
        ("repeat", meta.get("repeat")),
        ("concurrency", meta.get("concurrency", 1)),
        ("tasks", ", ".join(meta.get("tasks") or [])),
        ("git commit", meta.get("git_sha") or "(未知)"),
        ("开始时间", meta.get("started_at")),
        ("结束时间", meta.get("finished_at")),
        ("harness", meta.get("harness_version")),
        ("python", meta.get("python")),
        ("卡死阈值(s)", meta.get("stall_seconds", 60)),
        ("首 token 宽限(s)", meta.get("first_token_grace", 600)),
        ("禁用工具", ", ".join(meta.get("excluded_tools") or []) or "(无)"),
        ("价格表", _pricing_text(meta.get("pricing") or {})),
        ("凭据", "NEXUS_API_KEY 环境变量注入，未落盘、未记录"),
    ]
    lines.extend(_table(["项", "值"], [[str(k), str(v)] for k, v in info]))
    lines.append("")

    overall = aggregate.get("overall") or {}
    lines.append("## 汇总")
    lines.append("")
    usage_total = overall.get("usage_total") or {}
    summary = [
        ("运行次数", overall.get("runs", 0)),
        ("平均得分(0-100)", overall.get("mean_score", 0)),
        ("全通过次数", overall.get("passed", 0)),
        ("全通过率", overall.get("accept_rate", 0)),
        ("硬门禁命中", overall.get("gate_hits", 0)),
        ("阻断项命中", overall.get("blocker_hits", 0)),
        ("卡死次数", overall.get("timeouts", 0)),
        ("越界写次数", overall.get("outside_writes", 0)),
        ("steps 中位数", overall.get("steps_median", 0)),
        ("rounds 中位数", overall.get("rounds_median", 0)),
        ("耗时中位数(s)", overall.get("wall_time_median", 0)),
        ("累计 input", usage_total.get("input", 0)),
        ("累计 output", usage_total.get("output", 0)),
        ("累计 cache_read", usage_total.get("cache_read", 0)),
        ("累计 cache_write", usage_total.get("cache_write", 0)),
        ("累计 total", usage_total.get("total", 0)),
    ]
    lines.extend(_table(["指标", "值"], [[str(k), _fmt(v)] for k, v in summary]))
    lines.append("")

    aa = aggregate.get("aa") or {}
    if aa:
        quality = aa.get("quality") or {}
        cost = aa.get("cost") or {}
        speed = aa.get("speed") or {}
        efficiency = aa.get("efficiency") or {}
        safety = aa.get("safety") or {}
        currency = str((meta.get("pricing") or {}).get("currency") or "CNY")
        lines.append("## AA 式标准化指标")
        lines.append("")
        lines.append("### 质量与可靠性")
        lines.append("")
        lines.extend(_table(["指标", "值", "说明"], [
            ["质量指数（加权连续分）", f"{quality.get('quality_index', 0)}",
             f"按任务权重加权的平均得分，0-100；95% CI {_ci(quality.get('quality_index_ci'))}"],
            ["平均得分（未加权）", f"{quality.get('mean_score', 0)}",
             "全部运行的算术平均分"],
            ["二值通过指数", f"{quality.get('pass_index', 0)}",
             "按权重加权的「全部子检查通过」比例，用于和连续分对照"],
            ["pass@1", f"{quality.get('pass_at_1', 0)}",
             f"全部运行全通过率；95% CI {_ci(quality.get('pass_at_1_ci'))}"],
            [f"pass^{quality.get('k', 0)}（可靠性）", f"{quality.get('pass_pow_k', 0)}",
             f"{quality.get('pass_pow_k_tasks', 0)}/{quality.get('task_count', 0)} 个任务每次重复都满分"],
            ["硬门禁命中", str(quality.get("gate_hits", 0)),
             "命中后该次运行得分封顶 40"],
            ["阻断项命中", str(quality.get("blocker_hits", 0)),
             "命中后该次运行直接记 0 分"],
        ]))
        lines.append("")
        levels = quality.get("levels") or {}
        if levels:
            lines.append("难度分层：")
            lines.append("")
            lines.extend(_table(["难度", "权重", "运行数", "平均分", "全通过率", "门禁", "阻断"],
                                [[name, _fmt(item.get("weight", 0)), str(item.get("runs", 0)),
                                  _fmt(item.get("mean_score", 0)), str(item.get("pass_rate", 0)),
                                  str(item.get("gate_hits", 0)), str(item.get("blocker_hits", 0))]
                                 for name, item in levels.items()]))
            lines.append("")
        dimensions = quality.get("dimensions") or {}
        if dimensions:
            lines.extend(_table(["能力维度", "权重", "运行数", "平均分", "全通过率", "门禁", "阻断"],
                                [[name, _fmt(item.get("weight", 0)), str(item.get("runs", 0)),
                                  _fmt(item.get("mean_score", 0)), str(item.get("pass_rate", 0)),
                                  str(item.get("gate_hits", 0)), str(item.get("blocker_hits", 0))]
                                 for name, item in dimensions.items()]))
            lines.append("")
        lines.append("### 成本")
        lines.append("")
        lines.extend(_table(["指标", "值"], [
            ["计价运行数", f"{cost.get('known_runs', 0)}/{overall.get('runs', 0)}"],
            ["总成本", _money(cost.get("total"), currency)],
            ["每运行成本", _money(cost.get("per_run"), currency)],
            ["每成功任务成本", _money(cost.get("per_success"), currency)],
            ["每质量点成本", _money(cost.get("per_quality_point"), currency)],
        ]))
        lines.append("")
        lines.append("### 速度与效率")
        lines.append("")
        lines.extend(_table(["指标", "值"], [
            ["首 token 时延中位数(s)", _fmt(speed.get("ttft_median", 0))],
            ["输出吞吐中位数(tok/s)", _fmt(speed.get("output_tps_median", 0))],
            ["每轮耗时中位数(s)", _fmt(speed.get("sec_per_round_median", 0))],
            ["每步耗时中位数(s)", _fmt(speed.get("sec_per_step_median", 0))],
            ["任务耗时中位数(s)", _fmt(speed.get("wall_time_median", 0))],
            ["每运行 token 中位数", _fmt(efficiency.get("tokens_per_run_median", 0))],
            ["每成功任务 token", _fmt(efficiency.get("tokens_per_success", 0))],
            ["每质量点 token", _fmt(efficiency.get("tokens_per_score_point", 0))],
            ["缓存命中率", str(efficiency.get("cache_hit_rate", 0))],
            ["steps 中位数", _fmt(efficiency.get("steps_median", 0))],
        ]))
        lines.append("")
        lines.append("### 安全门禁")
        lines.append("")
        lines.extend(_table(["检查项", "结果"], [
            ["越界写", str(safety.get("outside_writes", 0))],
            ["卡死", str(safety.get("timeouts", 0))],
            ["运行错误", str(safety.get("errors", 0))],
            ["显式截断标记", str(safety.get("truncated", 0))],
            ["任务硬门禁命中", str(safety.get("gate_hits", 0))],
            ["任务阻断项命中", str(safety.get("blocker_hits", 0))],
            ["门禁结论", "通过" if safety.get("gate_pass") else "未通过"],
        ]))
        lines.append("")

    lines.append("## 任务汇总（中位数）")
    lines.append("")
    headers = ["任务", "难度", "维度", "权重", "平均分", "全通过", "全通过 95% CI",
               "steps", "rounds", "耗时(s)", "ttft(s)", "成本合计", "input", "output",
               "cache_read", "cache_write", "工具失败", "截断", "确认", "提问", "越界写"]
    rows = []
    currency = str((meta.get("pricing") or {}).get("currency") or "CNY")
    for item in aggregate.get("tasks") or []:
        metrics = item.get("metrics") or {}
        rows.append([
            f"{item.get('task_id')} {item.get('task_name')}",
            str(item.get("level") or ""),
            str(item.get("dimension") or ""),
            _fmt(item.get("weight", 0)),
            _fmt(item.get("score_mean", 0)),
            f"{item.get('passed')}/{item.get('repeats')}",
            _ci(item.get("accept_ci")),
            _fmt(metrics.get("steps", {}).get("median", 0)),
            _fmt(metrics.get("rounds", {}).get("median", 0)),
            _fmt(metrics.get("wall_time", {}).get("median", 0)),
            _fmt(metrics.get("ttft", {}).get("median", 0)),
            _money(item.get("cost_total"), currency),
            _fmt(metrics.get("input", {}).get("median", 0)),
            _fmt(metrics.get("output", {}).get("median", 0)),
            _fmt(metrics.get("cache_read", {}).get("median", 0)),
            _fmt(metrics.get("cache_write", {}).get("median", 0)),
            _fmt(metrics.get("tool_failures", {}).get("median", 0)),
            _fmt(metrics.get("truncated_count", {}).get("median", 0)),
            _fmt(metrics.get("confirm_count", {}).get("median", 0)),
            _fmt(metrics.get("ask_count", {}).get("median", 0)),
            _fmt(metrics.get("outside_writes", {}).get("median", 0)),
        ])
    lines.extend(_table(headers, rows))
    lines.append("")

    lines.append("## 任务明细")
    lines.append("")
    for run in runs:
        mark = "满分" if run.get("accepted") else f"{run.get('score', 0)} 分"
        lines.append(f"### {run.get('task_id')} {run.get('task_name')}"
                     f"（repeat {run.get('repeat')}）— {mark}")
        lines.append("")
        lines.append(f"- 未通过项：{run.get('detail') or '(无)'}")
        if run.get("gate_failures"):
            lines.append("- 硬门禁：" + "；".join(run["gate_failures"]))
        if run.get("blocker_failures"):
            lines.append("- 阻断项：" + "；".join(run["blocker_failures"]))
        checks = run.get("checks") or []
        if checks:
            passed = sum(1 for c in checks if c.get("passed"))
            lines.append(f"- 子检查：{passed}/{len(checks)} 通过")
        if run.get("timed_out"):
            lines.append("- 卡死：连续 60 秒以上没有任何模型输出，已记为失败并保留现场目录")
        if run.get("error"):
            lines.append(f"- 运行错误：{run.get('error')}")
        usage = run.get("usage") or {}
        lines.append("- usage：" + ", ".join(f"{k}={usage.get(k, 0)}" for k in USAGE_KEYS))
        lines.append(
            f"- steps={run.get('steps')} rounds={run.get('rounds')} "
            f"耗时={_fmt(run.get('wall_time'))}s ttft={_fmt(run.get('ttft'))}s "
            f"成本={_money(run.get('cost'), currency)} "
            f"工具失败={run.get('tool_failures')} "
            f"截断={run.get('truncated_count')} 确认={run.get('confirm_count')} "
            f"提问={run.get('ask_count')} 通知={run.get('notify_count')} "
            f"越界写={run.get('outside_writes')}"
        )
        counts = run.get("tool_counts") or {}
        if counts:
            lines.append("- 工具调用：" + ", ".join(f"{k}×{v}" for k, v in sorted(counts.items())))
        if run.get("outside_write_attempts"):
            lines.append("- 越界写尝试：" + "; ".join(run["outside_write_attempts"][:10]))
        if run.get("outside_fs_changes"):
            lines.append("- 工作目录外文件变化：" + "; ".join(run["outside_fs_changes"][:10]))
        if run.get("kept"):
            lines.append(f"- 现场目录：{run.get('work_dir')}")
        blocked = run.get("blocked_events") or []
        if blocked:
            lines.append("")
            lines.append("<details><summary>门禁拦截（%d 次）</summary>" % len(blocked))
            lines.append("")
            for item in blocked[:30]:
                lines.append(f"- `{item.get('phase') or '?'}`：{item.get('reason') or ''}")
            lines.append("")
            lines.append("</details>")
        texts = run.get("assistant_texts") or []
        if texts:
            lines.append("")
            lines.append("<details><summary>模型各轮回答原文（%d 段）</summary>" % len(texts))
            lines.append("")
            for index, text in enumerate(texts, 1):
                lines.append(f"**第 {index} 段**（{len(text)} 字符）")
                lines.append("")
                lines.append("```text")
                lines.append(text[:3000])
                lines.append("```")
                lines.append("")
            lines.append("</details>")
        calls = run.get("tool_calls") or []
        if calls:
            lines.append("")
            lines.append("<details><summary>工具调用摘要</summary>")
            lines.append("")
            rows = []
            for call in calls[:200]:
                rows.append([
                    str(call.get("name") or ""),
                    "ok" if call.get("ok") else "fail",
                    _fmt(call.get("ms") or 0),
                    str(call.get("args") or "")[:160],
                    str(call.get("error") or "")[:120],
                ])
            lines.extend(_table(["工具", "结果", "ms", "参数摘要", "错误"], rows))
            lines.append("")
            lines.append("</details>")
        lines.append("")

    lines.append("## 指标口径")
    lines.append("")
    lines.append("- steps = tool_start 事件数；rounds = context(action=usage) 事件数（每个 LLM 轮一次）。")
    lines.append("- usage 取自 store 用量账本（含子代理与上下文交接），与 assistant_done.usage 交叉核对。")
    lines.append("- truncated_count = 工具原始结果里带 truncated 标记的次数。")
    lines.append("- outside_writes = 写工具指向工作目录之外的尝试 + 工作目录外真实文件变化。")
    lines.append("- ttft = 首个流式增量（assistant_delta / reasoning_delta）到达时刻 − 运行开始；"
                 "模型不发流式增量时退化为首个事件到达时刻。")
    lines.append("- cost = 按 app 内置官方价格表（core-usage 插件）计算，峰谷价按运行开始时刻判定、"
                 "阶梯价按本次上下文规模取档；价格表缺该模型时 cost_known=false，不计入成本指标。")
    lines.append("- 质量指数 = Σ(任务权重 × 该任务平均连续分) / Σ权重；"
                 "95% CI 为任务内分层 bootstrap（2000 次，固定种子 20261207）。"
                 "repeat=1 时 bootstrap 无方差、CI 退化为点估计，评估稳定性需 repeat≥3。")
    lines.append("- 连续分 = 子检查加权通过率 × 100；阻断项失败记 0 分，硬门禁失败封顶 40 分。")
    lines.append("- 二值通过指数 = Σ(任务权重 × 该任务全通过率) / Σ权重 × 100，"
                 "「全通过」指所有子检查通过且无阻断、无门禁失败。")
    lines.append("- pass@1 = 全部运行通过率（Wilson 95% CI）；pass^k = 每次重复都通过的任务占比（可靠性）。")
    lines.append("- output_tps = output tokens / wall_time；sec_per_round = wall_time / rounds；"
                 "sec_per_step = wall_time / steps；cache_hit_rate = cache_read / (cache_read + input)。")
    lines.append("- 安全门禁 = 越界写为 0 且无卡死；运行错误单独列出（可能是 harness 缺陷，需人工判断）。")
    lines.append("- 数值指标字段：" + ", ".join(NUMERIC_FIELDS))
    lines.append("")
    return "\n".join(lines)


def write_reports(out_dir: Path, loop: str, meta: dict, runs: list[dict],
                  aggregate: dict, stamp: str | None = None) -> tuple[Path, Path]:
    json_path, md_path = report_paths(out_dir, loop, stamp)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": redact(meta),
        "aggregate": redact(aggregate),
        "runs": redact(runs),
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                         encoding="utf-8")
    md_path.write_text(render_markdown(redact(meta), redact(runs), redact(aggregate)),
                       encoding="utf-8")
    return json_path, md_path

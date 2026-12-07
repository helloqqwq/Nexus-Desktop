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


def render_markdown(meta: dict, runs: list[dict], aggregate: dict) -> str:
    lines: list[str] = []
    lines.append(f"# Agent 循环基准报告（loop={meta.get('loop')}）")
    lines.append("")
    lines.append("## 运行信息")
    lines.append("")
    info = [
        ("loop", meta.get("loop")),
        ("model", meta.get("model")),
        ("provider", meta.get("provider")),
        ("base_url", meta.get("base_url")),
        ("mode", meta.get("mode")),
        ("repeat", meta.get("repeat")),
        ("tasks", ", ".join(meta.get("tasks") or [])),
        ("git commit", meta.get("git_sha") or "(未知)"),
        ("开始时间", meta.get("started_at")),
        ("结束时间", meta.get("finished_at")),
        ("harness", meta.get("harness_version")),
        ("python", meta.get("python")),
        ("单任务超时(s)", meta.get("task_timeout")),
        ("禁用工具", ", ".join(meta.get("excluded_tools") or []) or "(无)"),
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
        ("通过次数", overall.get("passed", 0)),
        ("accept 通过率", overall.get("accept_rate", 0)),
        ("超时次数", overall.get("timeouts", 0)),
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

    lines.append("## 任务汇总（中位数）")
    lines.append("")
    headers = ["任务", "通过率", "steps", "rounds", "耗时(s)", "input", "output",
               "cache_read", "cache_write", "工具失败", "截断", "确认", "提问", "越界写"]
    rows = []
    for item in aggregate.get("tasks") or []:
        metrics = item.get("metrics") or {}
        rows.append([
            f"{item.get('task_id')} {item.get('task_name')}",
            f"{item.get('passed')}/{item.get('repeats')}",
            _fmt(metrics.get("steps", {}).get("median", 0)),
            _fmt(metrics.get("rounds", {}).get("median", 0)),
            _fmt(metrics.get("wall_time", {}).get("median", 0)),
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
        mark = "通过" if run.get("accepted") else "失败"
        lines.append(f"### {run.get('task_id')} {run.get('task_name')}（repeat {run.get('repeat')}）— {mark}")
        lines.append("")
        lines.append(f"- 断言：{run.get('detail') or '(无)'}")
        if run.get("timed_out"):
            lines.append("- 超时：已记为失败并保留现场目录")
        if run.get("error"):
            lines.append(f"- 运行错误：{run.get('error')}")
        usage = run.get("usage") or {}
        lines.append("- usage：" + ", ".join(f"{k}={usage.get(k, 0)}" for k in USAGE_KEYS))
        lines.append(
            f"- steps={run.get('steps')} rounds={run.get('rounds')} "
            f"耗时={_fmt(run.get('wall_time'))}s 工具失败={run.get('tool_failures')} "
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

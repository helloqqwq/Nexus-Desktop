"""把 Harbor job 目录汇总成可对比的指标（V3 / V4 同一数据集）。

用法：
    python tools/harbor_agent/summarize.py ~/jobs_tb/<job>
    python tools/harbor_agent/summarize.py --compare A.json B.json

读取每个 trial 的 result.json（含 agent_result / verifier_result / 时间戳），
输出 solve rate、平均 reward、步数、token、耗时与预算命中率。
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _reward(trial: dict) -> float | None:
    rewards = ((trial.get("verifier_result") or {}).get("rewards") or {})
    value = rewards.get("reward")
    return float(value) if isinstance(value, (int, float)) else None


def _seconds(a: str | None, b: str | None) -> float:
    from datetime import datetime
    if not a or not b:
        return 0.0
    try:
        fmt = "%Y-%m-%dT%H:%M:%S.%fZ"
        return (datetime.strptime(b, fmt) - datetime.strptime(a, fmt)).total_seconds()
    except ValueError:
        return 0.0


def collect(job_dir: Path) -> list[dict]:
    rows = []
    for trial_file in sorted(job_dir.glob("*/result.json")):
        try:
            trial = json.loads(trial_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        name = str(trial.get("task_name") or trial_file.parent.name)
        name = name.split("/")[-1]
        agent = trial.get("agent_result") or {}
        meta = agent.get("metadata") or {}
        reward = _reward(trial)
        total_input = int(agent.get("n_input_tokens") or 0)   # Harbor 口径：含缓存命中
        cache = int(agent.get("n_cache_tokens") or 0)
        rows.append({
            "task": name,
            "reward": reward,
            "solved": bool(reward and reward > 0),
            "valid": bool(trial.get("reward_valid", True)),
            "exception": bool(trial.get("exception_info")),
            "steps": int(meta.get("steps") or 0),
            "tool_failures": int(meta.get("tool_failures") or 0),
            "budget_hit": bool(meta.get("budget_hit")),
            "input": total_input,
            "input_fresh": max(0, total_input - cache),
            "cache": cache,
            "output": int(agent.get("n_output_tokens") or 0),
            "wall": round(_seconds((trial.get("agent_execution") or {}).get("started_at"),
                                   (trial.get("agent_execution") or {}).get("finished_at")), 1),
            "loop": str(meta.get("loop") or ""),
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    valid = [r for r in rows if r["valid"] and not r["exception"]]
    rewards = [r["reward"] for r in valid if r["reward"] is not None]
    tokens = sum(r["input"] + r["output"] for r in valid)   # input 已含缓存
    return {
        "tasks": len(rows),
        "valid": len(valid),
        "exceptions": sum(1 for r in rows if r["exception"]),
        "solved": sum(1 for r in valid if r["solved"]),
        "solve_rate": round(sum(1 for r in valid if r["solved"]) / len(valid), 4) if valid else 0.0,
        "mean_reward": round(statistics.fmean(rewards), 4) if rewards else 0.0,
        "steps_median": statistics.median([r["steps"] for r in valid]) if valid else 0,
        "steps_total": sum(r["steps"] for r in valid),
        "wall_median": statistics.median([r["wall"] for r in valid]) if valid else 0,
        "wall_total_h": round(sum(r["wall"] for r in valid) / 3600.0, 2),
        "budget_hit": sum(1 for r in valid if r["budget_hit"]),
        "tokens_total": tokens,
        "tokens_per_task": round(tokens / len(valid), 1) if valid else 0.0,
        "tool_failures": sum(r["tool_failures"] for r in valid),
        "cost_cny": round(_cost(valid), 4),
    }


def _cost(rows: list[dict]) -> float:
    """按内置官方价格表估算成本（CNY）。价格表不可用时返回 0。"""
    try:
        import importlib.util
        path = _ROOT / "app" / "plugins" / "core-usage" / "bundle.py"
        spec = importlib.util.spec_from_file_location("usage_bundle", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        rates = mod.PRICING["deepseek"]["models"]["deepseek-flash"]["offpeak"]
    except Exception:  # noqa: BLE001
        return 0.0
    total = 0.0
    for r in rows:
        total += (r.get("input_fresh", r["input"]) * rates["input"]
                  + r["cache"] * rates["cache_read"]
                  + r["output"] * rates["output"]) / 1_000_000.0
    return total


def write(job_dir: Path, rows: list[dict], summary: dict) -> tuple[Path, Path]:
    job_dir = Path(job_dir)
    md = ["# Harbor 运行汇总", "", f"目录：`{job_dir}`", ""]
    md.append("| 指标 | 值 |")
    md.append("|---|---|")
    for key, label in (("tasks", "任务数"), ("valid", "有效"), ("exceptions", "异常"),
                       ("solved", "解出"), ("solve_rate", "解出率"),
                       ("mean_reward", "平均 reward"), ("steps_median", "步数中位数"),
                       ("steps_total", "步数合计"), ("wall_median", "单任务耗时中位数(s)"),
                       ("wall_total_h", "智能体总耗时(h)"), ("budget_hit", "预算命中"),
                       ("tokens_total", "token 合计"), ("tokens_per_task", "每任务 token"),
                       ("tool_failures", "工具失败"), ("cost_cny", "成本估算(CNY)")):
        md.append(f"| {label} | {summary.get(key)} |")
    md.append("")
    md.append("| 任务 | reward | steps | 预算命中 | token | 耗时(s) |")
    md.append("|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda x: (x["reward"] is not None, x["reward"] or 0)):
        tokens = r["input"] + r["output"]
        md.append(f"| {r['task']} | {r['reward']} | {r['steps']} | "
                  f"{'是' if r['budget_hit'] else ''} | {tokens} | {r['wall']} |")
    md_path = job_dir / "summary.md"
    json_path = job_dir / "summary.json"
    md_path.write_text("\n".join(md), encoding="utf-8")
    json_path.write_text(json.dumps({"summary": summary, "tasks": rows},
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    return md_path, json_path


def compare(a_path: Path, b_path: Path) -> int:
    a = json.loads(Path(a_path).read_text(encoding="utf-8"))
    b = json.loads(Path(b_path).read_text(encoding="utf-8"))
    sa, sb = a["summary"], b["summary"]
    ta = {t["task"]: t for t in a["tasks"]}
    tb = {t["task"]: t for t in b["tasks"]}
    common = sorted(set(ta) & set(tb))
    print("| 指标 | A | B | 差值 |")
    print("|---|---|---|---|")
    for key, label in (("solved", "解出数"), ("solve_rate", "解出率"),
                       ("mean_reward", "平均 reward"), ("steps_total", "步数合计"),
                       ("tokens_total", "token 合计"), ("tokens_per_task", "每任务 token"),
                       ("wall_total_h", "总耗时(h)"), ("budget_hit", "预算命中"),
                       ("exceptions", "异常"), ("cost_cny", "成本估算(CNY)")):
        va, vb = sa.get(key, 0), sb.get(key, 0)
        try:
            diff = f"{float(vb) - float(va):+.4f}"
        except (TypeError, ValueError):
            diff = "-"
        print(f"| {label} | {va} | {vb} | {diff} |")
    wins_b = [t for t in common if (tb[t]["reward"] or 0) > (ta[t]["reward"] or 0)]
    wins_a = [t for t in common if (tb[t]["reward"] or 0) < (ta[t]["reward"] or 0)]
    print()
    print(f"可比任务 {len(common)}；B 更好 {len(wins_b)}；A 更好 {len(wins_a)}；持平 "
          f"{len(common) - len(wins_b) - len(wins_a)}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="harbor_summary")
    parser.add_argument("job", nargs="?", help="Harbor job 目录")
    parser.add_argument("--compare", nargs=2, metavar=("A", "B"),
                        help="对比两份 summary.json")
    args = parser.parse_args(argv)
    if args.compare:
        return compare(Path(args.compare[0]), Path(args.compare[1]))
    if not args.job:
        parser.error("需要 job 目录或 --compare")
    job_dir = Path(args.job).expanduser()
    rows = collect(job_dir)
    if not rows:
        print("没有完成任何 trial", file=sys.stderr)
        return 2
    summary = summarize(rows)
    md_path, json_path = write(job_dir, rows, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"报告：{md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

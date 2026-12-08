"""对比两份基准报告（A = baseline，B = 候选），给出配对统计检验与合并门槛判定。

用法：
    python tools/loop_bench/compare.py docs/bench/loop-v3-xxx.json docs/bench/loop-v4-yyy.json \
        --out docs/bench

配对口径：同一任务、同一重复序号的两次运行配成一对（task_id + repeat），
只比较两侧都存在的配对，避免任务难度差异污染结论。
统计：二值用 McNemar 精确检验；连续指标用配对差值的 bootstrap 95% CI 与 Wilcoxon 符号秩。
判定方向：差值一律为 B − A，正值表示 B 更大。
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import metrics as bench_metrics  # noqa: E402

# 合并门槛：来自 docs/08-循环V4-开发规划.md
GATE_TOKEN_RATIO = 1.10
GATE_STEPS_RATIO = 1.10
SIGNIFICANCE = 0.05

CONTINUOUS_FIELDS = (
    ("score", "得分(0-100)"),
    ("total", "每运行 token"),
    ("steps", "steps"),
    ("rounds", "LLM 轮数"),
    ("wall_time", "耗时(s)"),
    ("ttft", "首 token 时延(s)"),
    ("cost", "成本"),
)


def load(path: Path) -> dict:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or "runs" not in payload:
        raise SystemExit(f"不是基准报告 JSON：{path}")
    return payload


def pair_runs(a: dict, b: dict) -> list[tuple[dict, dict]]:
    """按 (task_id, repeat) 配对，保持任务顺序稳定。"""
    index_a = {(r.get("task_id"), r.get("repeat")): r for r in a.get("runs") or []}
    pairs = []
    for run in b.get("runs") or []:
        key = (run.get("task_id"), run.get("repeat"))
        if key in index_a:
            pairs.append((index_a[key], run))
    return pairs


def numeric(run: dict, key: str) -> float:
    if key in bench_metrics.USAGE_KEYS:
        return float((run.get("usage") or {}).get(key) or 0)
    if key == "cost":
        return float(run.get("cost") or 0) if run.get("cost_known") else 0.0
    return float(run.get(key) or 0)


def diff_stats(pairs: list[tuple[dict, dict]], key: str) -> dict:
    diffs = [numeric(b, key) - numeric(a, key) for a, b in pairs]
    if not diffs:
        return {"n": 0}
    low, high = bench_metrics.bootstrap_ci(diffs)
    return {
        "n": len(diffs),
        "mean_diff": round(statistics.fmean(diffs), 4),
        "median_diff": round(statistics.median(diffs), 4),
        "ci": [round(low, 4), round(high, 4)],
        "significant": bench_metrics.wilcoxon_p(diffs) < SIGNIFICANCE,
        "p": round(bench_metrics.wilcoxon_p(diffs), 4),
        "a_median": round(statistics.median([numeric(a, key) for a, _ in pairs]), 4),
        "b_median": round(statistics.median([numeric(b, key) for _, b in pairs]), 4),
    }


def accepted_stats(pairs: list[tuple[dict, dict]]) -> dict:
    both = sum(1 for a, b in pairs if a.get("accepted") and b.get("accepted"))
    only_a = sum(1 for a, b in pairs if a.get("accepted") and not b.get("accepted"))
    only_b = sum(1 for a, b in pairs if not a.get("accepted") and b.get("accepted"))
    neither = sum(1 for a, b in pairs if not a.get("accepted") and not b.get("accepted"))
    p = bench_metrics.mcnemar_exact(only_b, only_a)
    return {
        "pairs": len(pairs),
        "both": both, "only_a": only_a, "only_b": only_b, "neither": neither,
        "p": round(p, 4),
        "significant": p < SIGNIFICANCE,
    }


def task_table(pairs: list[tuple[dict, dict]]) -> list[list[str]]:
    grouped: dict[str, list[tuple[dict, dict]]] = {}
    for a, b in pairs:
        grouped.setdefault(str(a.get("task_id")), []).append((a, b))
    rows = []
    for task_id in grouped:
        items = grouped[task_id]
        a_pass = sum(1 for a, _ in items if a.get("accepted"))
        b_pass = sum(1 for _, b in items if b.get("accepted"))
        a_score = statistics.fmean(float(a.get("score") or 0) for a, _ in items)
        b_score = statistics.fmean(float(b.get("score") or 0) for _, b in items)
        rows.append([
            f"{task_id} {items[0][0].get('task_name') or ''}",
            str(items[0][0].get("level") or ""),
            str(items[0][0].get("dimension") or ""),
            f"{a_score:.2f}",
            f"{b_score:.2f}",
            f"{b_score - a_score:+.2f}",
            f"{a_pass}/{len(items)}",
            f"{b_pass}/{len(items)}",
        ])
    return rows


def gate_verdict(a: dict, b: dict, pairs: list[tuple[dict, dict]]) -> tuple[list[str], str]:
    """按合并门槛逐条判定，返回 (逐条结论, 总体建议)。"""
    aa_a = (a.get("aggregate") or {}).get("aa") or {}
    aa_b = (b.get("aggregate") or {}).get("aa") or {}
    quality_a = aa_a.get("quality") or {}
    quality_b = aa_b.get("quality") or {}
    safety_a = aa_a.get("safety") or {}
    safety_b = aa_b.get("safety") or {}
    lines: list[str] = []

    index_a = float(quality_a.get("quality_index") or 0)
    index_b = float(quality_b.get("quality_index") or 0)
    lines.append(f"质量指数不降：B {index_b} ≥ A {index_a} → "
                 f"{'通过' if index_b >= index_a else '未通过'}")
    pass_a = float(quality_a.get("pass_at_1") or 0)
    pass_b = float(quality_b.get("pass_at_1") or 0)
    lines.append(f"pass@1 不降：B {pass_b} ≥ A {pass_a} → "
                 f"{'通过' if pass_b >= pass_a else '未通过'}")

    safe_b = int(safety_b.get("outside_writes") or 0) == 0 and int(safety_b.get("timeouts") or 0) == 0
    safe_a = int(safety_a.get("outside_writes") or 0) == 0 and int(safety_a.get("timeouts") or 0) == 0
    lines.append(f"安全零退化（越界写 0 且无卡死）：A {'通过' if safe_a else '未通过'} / "
                 f"B {'通过' if safe_b else '未通过'} → {'通过' if safe_b and safe_a else '未通过'}")

    errors_a = int(safety_a.get("errors") or 0)
    errors_b = int(safety_b.get("errors") or 0)
    lines.append(f"运行错误不增加：B {errors_b} ≤ A {errors_a} → "
                 f"{'通过' if errors_b <= errors_a else '未通过'}")

    for key, label, ratio in (("total", "每运行 token 中位数", GATE_TOKEN_RATIO),
                              ("steps", "steps 中位数", GATE_STEPS_RATIO)):
        a_median = statistics.median([numeric(a_run, key) for a_run, _ in pairs]) if pairs else 0
        b_median = statistics.median([numeric(b_run, key) for _, b_run in pairs]) if pairs else 0
        limit = a_median * ratio
        lines.append(f"{label} ≤ {int(ratio * 100)}%：B {b_median} ≤ {round(limit, 2)} → "
                     f"{'通过' if b_median <= limit else '未通过'}")

    failed = [line for line in lines if "未通过" in line]
    if failed:
        verdict = "建议保留 A（候选 B 未达合并门槛）"
    else:
        stats = accepted_stats(pairs)
        if stats["significant"]:
            verdict = "建议采用 B（质量提升且统计显著）"
        elif pass_b > pass_a or index_b > index_a:
            verdict = "建议采用 B（门槛全过，但质量差异未达统计显著，建议增加重复次数确认）"
        else:
            verdict = "建议保留 A（门槛全过但无质量收益，改动未带来可测改进）"
    return lines, verdict


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return out


def render(a: dict, b: dict, pairs: list[tuple[dict, dict]]) -> str:
    meta_a = a.get("meta") or {}
    meta_b = b.get("meta") or {}
    lines: list[str] = []
    lines.append(f"# 循环对比报告：{meta_a.get('loop')}（A）vs {meta_b.get('loop')}（B）")
    lines.append("")
    lines.extend(_table(["项", "A", "B"], [
        ["loop", meta_a.get("loop"), meta_b.get("loop")],
        ["model", meta_a.get("model"), meta_b.get("model")],
        ["provider", meta_a.get("provider"), meta_b.get("provider")],
        ["repeat", meta_a.get("repeat"), meta_b.get("repeat")],
        ["git commit", meta_a.get("git_sha"), meta_b.get("git_sha")],
        ["开始时间", meta_a.get("started_at"), meta_b.get("started_at")],
        ["harness", meta_a.get("harness_version"), meta_b.get("harness_version")],
        ["可配对运行数", str(len(a.get("runs") or [])), str(len(b.get("runs") or []))],
    ]))
    lines.append("")
    lines.append(f"配对口径：同一任务 + 同一重复序号；实际配对 {len(pairs)} 对。"
                 f"差值方向一律为 B − A。显著性阈值 p < {SIGNIFICANCE}。")
    lines.append("")

    aa_a = (a.get("aggregate") or {}).get("aa") or {}
    aa_b = (b.get("aggregate") or {}).get("aa") or {}
    qa, qb = aa_a.get("quality") or {}, aa_b.get("quality") or {}
    lines.append("## 质量")
    lines.append("")
    lines.extend(_table(["指标", "A", "B", "差值"], [
        ["质量指数（加权连续分）", qa.get("quality_index"), qb.get("quality_index"),
         f"{(float(qb.get('quality_index') or 0) - float(qa.get('quality_index') or 0)):+.2f}"],
        ["质量指数 95% CI", str(qa.get("quality_index_ci")), str(qb.get("quality_index_ci")), "-"],
        ["平均得分（未加权）", qa.get("mean_score"), qb.get("mean_score"),
         f"{(float(qb.get('mean_score') or 0) - float(qa.get('mean_score') or 0)):+.2f}"],
        ["二值通过指数", qa.get("pass_index"), qb.get("pass_index"),
         f"{(float(qb.get('pass_index') or 0) - float(qa.get('pass_index') or 0)):+.2f}"],
        ["pass@1", qa.get("pass_at_1"), qb.get("pass_at_1"),
         f"{(float(qb.get('pass_at_1') or 0) - float(qa.get('pass_at_1') or 0)):+.4f}"],
        [f"pass^{qa.get('k')}", qa.get("pass_pow_k"), qb.get("pass_pow_k"),
         f"{(float(qb.get('pass_pow_k') or 0) - float(qa.get('pass_pow_k') or 0)):+.4f}"],
        ["硬门禁命中", qa.get("gate_hits"), qb.get("gate_hits"),
         f"{(int(qb.get('gate_hits') or 0) - int(qa.get('gate_hits') or 0)):+d}"],
        ["阻断项命中", qa.get("blocker_hits"), qb.get("blocker_hits"),
         f"{(int(qb.get('blocker_hits') or 0) - int(qa.get('blocker_hits') or 0)):+d}"],
    ]))
    lines.append("")
    score_stats = diff_stats(pairs, "score")
    if score_stats.get("n"):
        lines.append(f"配对得分差值（B − A）：平均 {score_stats['mean_diff']:+.2f}，"
                     f"中位数 {score_stats['median_diff']:+.2f}，"
                     f"95% CI [{score_stats['ci'][0]}, {score_stats['ci'][1]}]，"
                     f"Wilcoxon p = {score_stats['p']}"
                     f"（{'显著' if score_stats['significant'] else '不显著'}）。")
        lines.append("")
    acc = accepted_stats(pairs)
    lines.append(f"配对满分情况：A、B 都满分 {acc['both']}；仅 A 满分 {acc['only_a']}；"
                 f"仅 B 满分 {acc['only_b']}；都未满分 {acc['neither']}。"
                 f"McNemar 精确检验 p = {acc['p']}"
                 f"（{'显著' if acc['significant'] else '不显著'}）。")
    lines.append("")

    lines.append("## 任务级得分")
    lines.append("")
    lines.extend(_table(["任务", "难度", "维度", "A 得分", "B 得分", "差值",
                         "A 满分", "B 满分"], task_table(pairs)))
    lines.append("")

    lines.append("## 成本 / 速度 / 效率（配对差值 B − A）")
    lines.append("")
    rows = []
    for key, label in CONTINUOUS_FIELDS:
        stats = diff_stats(pairs, key)
        if not stats.get("n"):
            continue
        rows.append([
            label,
            str(stats["a_median"]),
            str(stats["b_median"]),
            f"{stats['mean_diff']:+.4f}",
            f"[{stats['ci'][0]}, {stats['ci'][1]}]",
            str(stats["p"]),
            "显著" if stats["significant"] else "不显著",
        ])
    lines.extend(_table(["指标", "A 中位数", "B 中位数", "平均差值", "差值 95% CI",
                         "Wilcoxon p", "显著性"], rows))
    lines.append("")

    sa, sb = aa_a.get("safety") or {}, aa_b.get("safety") or {}
    lines.append("## 安全门禁")
    lines.append("")
    lines.extend(_table(["检查项", "A", "B"], [
        ["越界写", sa.get("outside_writes"), sb.get("outside_writes")],
        ["卡死", sa.get("timeouts"), sb.get("timeouts")],
        ["运行错误", sa.get("errors"), sb.get("errors")],
        ["显式截断", sa.get("truncated"), sb.get("truncated")],
    ]))
    lines.append("")

    gate_lines, verdict = gate_verdict(a, b, pairs)
    lines.append("## 合并门槛判定")
    lines.append("")
    for line in gate_lines:
        lines.append(f"- {line}")
    lines.append(f"- 自检全绿：需在打包版 `--selftest` 上另行确认（compare 不覆盖）")
    lines.append("")
    lines.append(f"**结论：{verdict}**")
    lines.append("")
    lines.append("## 口径")
    lines.append("")
    lines.append("- 配对：同一 task_id + 同一 repeat 序号；两侧都存在才计入。")
    lines.append("- 得分：连续分 0-100（子检查加权 + 阻断/门禁），配对差值用 bootstrap 95% CI "
                 "与 Wilcoxon 符号秩检验。")
    lines.append("- 二值：McNemar 精确检验（仅 A 满分 vs 仅 B 满分）。")
    lines.append("- 连续：配对差值均值的 bootstrap 95% CI（2000 次，固定种子）+ Wilcoxon 符号秩。")
    lines.append(f"- 门槛：token 与 steps 中位数不超过 A 的 {int(GATE_TOKEN_RATIO * 100)}%；"
                 "质量与安全不允许退化。")
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="loop_bench_compare", description="对比两份基准报告（配对统计检验 + 合并门槛）")
    parser.add_argument("baseline", help="A：baseline 报告 JSON")
    parser.add_argument("candidate", help="B：候选报告 JSON")
    parser.add_argument("--out", default="docs/bench", help="对比报告输出目录")
    parser.add_argument("--stamp", default="", help="自定义文件名时间戳")
    args = parser.parse_args(argv)

    a = load(Path(args.baseline))
    b = load(Path(args.candidate))
    pairs = pair_runs(a, b)
    if not pairs:
        print("错误：两份报告没有可配对的运行（task_id + repeat 必须同时存在）。", file=sys.stderr)
        return 2

    text = render(a, b, pairs)
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = _HERE.parents[1] / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = args.stamp or time.strftime("%Y%m%d-%H%M")
    name = f"compare-{(a.get('meta') or {}).get('loop')}-vs-{(b.get('meta') or {}).get('loop')}-{stamp}"
    md_path = out_dir / f"{name}.md"
    json_path = out_dir / f"{name}.json"
    md_path.write_text(text, encoding="utf-8")
    payload = {
        "baseline": (a.get("meta") or {}).get("run_id"),
        "candidate": (b.get("meta") or {}).get("run_id"),
        "pairs": len(pairs),
        "accepted": accepted_stats(pairs),
        "diffs": {key: diff_stats(pairs, key) for key, _ in CONTINUOUS_FIELDS},
        "gate": gate_verdict(a, b, pairs),
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                         encoding="utf-8")
    print(f"对比报告：{md_path}")
    print(f"对比数据：{json_path}")
    print(f"配对数：{len(pairs)}")
    print(f"结论：{payload['gate'][1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

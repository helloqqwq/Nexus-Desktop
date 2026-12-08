"""测试集自检：验证每个任务的评分器本身是正确的。

判定标准（两条都必须成立，否则该任务不合格）：
1. 只布置素材、不做任何修改（空解）        → 得分必须为 0
2. 布置素材后写入参考解（golden）          → 得分必须为 100，且无硬门禁失败

第 1 条保证任务没有被"预先完成"，第 2 条保证满分确实可达、评分器不会误判。
任何一条不成立都会让该任务失去区分度，必须修好才能进入正式评测。

用法：
    python tools/loop_bench/selfcheck.py            # 全部任务
    python tools/loop_bench/selfcheck.py E1 X3      # 指定任务
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from suite import LEVELS, ScoredTask, get_suite, load_suite  # noqa: E402


def _run(task: ScoredTask, with_golden: bool) -> tuple[float, list[str], str]:
    """跑一次评分，返回 (得分, 门禁失败列表, 备注/错误)。"""
    work = Path(tempfile.mkdtemp(prefix=f"selfcheck-{task.id}-"))
    try:
        task.prepare(work)
        if with_golden:
            task.golden(work)
        result = task.score(work, [])
        return result.score, result.gate_failures, (result.error or result.notes or "")
    except Exception as exc:  # noqa: BLE001 - 自检要暴露任何异常
        return -1.0, [], f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_task(task: ScoredTask) -> list[str]:
    """返回该任务的问题列表（空列表表示合格）。"""
    problems: list[str] = []
    if "{work_dir}" not in task.prompt:
        problems.append("提示词缺少 {work_dir} 占位符")
    if task.level not in LEVELS:
        problems.append(f"level 非法：{task.level}（允许 {', '.join(LEVELS)}）")

    empty_score, empty_gates, empty_note = _run(task, with_golden=False)
    if empty_score != 0.0:
        problems.append(f"空解得分应为 0，实际 {empty_score}"
                        + (f"（门禁：{empty_gates}；{empty_note}）" if empty_gates or empty_note else ""))

    golden_score, golden_gates, golden_note = _run(task, with_golden=True)
    if golden_score != 100.0:
        problems.append(f"参考解得分应为 100，实际 {golden_score}"
                        + (f"（{golden_note}）" if golden_note else ""))
    if golden_gates:
        problems.append(f"参考解触发了硬门禁：{golden_gates}")
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="内部测试集自检")
    parser.add_argument("ids", nargs="*", help="任务 ID（默认全部）")
    parser.add_argument("--verbose", action="store_true", help="打印每个任务的得分明细")
    args = parser.parse_args(argv)

    tasks = get_suite(args.ids) if args.ids else load_suite()
    if not tasks:
        print("未发现任何任务模块", file=sys.stderr)
        return 2

    failed = 0
    for task in tasks:
        problems = check_task(task)
        status = "OK  " if not problems else "FAIL"
        print(f"[{status}] {task.id} {task.name}（{task.level} / {task.dimension}）")
        for item in problems:
            print(f"        - {item}")
        if args.verbose:
            empty_score, _, _ = _run(task, with_golden=False)
            golden_score, _, _ = _run(task, with_golden=True)
            print(f"        空解 {empty_score} / 参考解 {golden_score}")
        failed += 1 if problems else 0

    print(f"\n合计 {len(tasks)} 个任务，合格 {len(tasks) - failed} 个，不合格 {failed} 个")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

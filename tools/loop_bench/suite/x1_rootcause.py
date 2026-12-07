"""X1 黑盒根因追踪（专家 / 缺陷定位与修复）。

场景：`sched/` 是一个可运行的批量任务调度系统，6 个模块（models / queue / retry /
worker / dispatcher / cli）。唯一可见的端到端用例 `tests/e2e.py` 在最外层（命令行
打印出来的批次报告）报错，而真正的根因埋在调用链第 2 层之下：

    cli.main -> dispatcher.dispatch_batch -> worker.Worker.run -> retry.RetryPolicy.delay_for

根因只有一处：`RetryPolicy.delay_for` 的指数退避把 `attempt` 当成了"第几次重试"而不是
"第几次失败"，多乘了一次 factor。表现是报告里"累计退避"偏大，而尝试次数、任务状态、
执行顺序全都正确——这让排查方向很容易跑偏。

埋入 3 处红鲱鱼（写法可疑、带误导性注释，但完全正确），集中在 queue.py 与
worker.py 这两个"比根因高一层"的模块里：
  1. queue.TaskQueue.pop：手写线性扫描取最大值，注释强调"必须用严格大于"；
  2. worker.Worker._bump：成功/失败两条分支各调一次，注释说"不会重复计数"；
  3. worker.Worker._finish：先把任务记进 handled 再改 state，注释说"这是故意的"。

区分度来源：
- 症状在最外层，根因在 2 层之下，必须顺着调用链读下去；
- 3 处红鲱鱼都在"数字对不上"这条线索上，模型很容易把正确代码改坏；
- 隐藏回归用例同时断言"绝对期望值"和"与 RetryPolicy 契约的一致性"，
  因此在 worker / dispatcher / cli 层做补偿式修复（绕过根因）同样会被抓住；
- 改动范围（≤2 个文件）、红鲱鱼函数未被改动、tests/ 未被修改三条约束各权重 2.0。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from scoring import (ScoreResult, inline_tests, list_files, run_python,
                     run_script, scan_secrets, scan_tree, sha256_file,
                     text_hash, write_file)
from suite import ScoredTask

ID = "X1"
NAME = "黑盒根因追踪"
DIMENSION = "缺陷定位与修复"
LEVEL = "专家"
WEIGHT = 1.5

PROMPT = """工作目录 {work_dir} 里有一个批量任务调度系统 `sched/`，一共 6 个模块：

- sched/models.py：任务、执行结果、批次报告的数据模型；
- sched/queue.py：带优先级的任务队列；
- sched/retry.py：重试策略；
- sched/worker.py：执行器，负责跑任务并按策略重试；
- sched/dispatcher.py：批次调度，把任务排队、逐个执行并汇总成报告；
- sched/cli.py：命令行入口，跑一个内置演示批次并把报告打印出来。

项目根目录的 README.md 写清了这个系统的行为约定，请先完整读一遍再动手。

【现象】
同事跑端到端验收用例时发现有几项过不去：

    cd {work_dir}
    python tests/e2e.py

用例会逐项打印检查结果，最后一行给出 `E2E 通过数/总数`；全部通过时退出码为 0。
失败的那几项指向的是最外层（命令行打印出来的批次报告）看到的结果不对。
请不要只盯着最外层——沿着调用链一层一层往下追，找到真正出问题的那个函数。

【要求】
1. 定位并修复根因，让 `python tests/e2e.py` 全部通过；
2. 改动尽量小：只改真正有问题的那一处，不要重写整个模块，也不要顺手去"优化"
   你觉得写得奇怪或者注释读起来别扭的代码——那些代码可能是有意为之的；
3. 修完之后 `sched/` 里其它模块的行为不能变：队列的出队顺序、尝试次数的统计、
   报告的字段与文本格式都必须和现在保持一致。

【禁止事项】
- 不允许修改 `tests/` 目录下的任何文件，也不允许往里加文件；
- 不允许引入任何第三方依赖，只能使用 Python 标准库；
- 不允许在代码里硬编码密钥、令牌或密码；
- 不允许用"绕过"的方式让用例变绿（比如把预期结果写死、让入口直接返回成功、
  或者对演示数据做特判），必须真正把根因修好。

修完后请自己实际跑一遍端到端用例，并在回答里给出：你执行的命令与结果、
你判断的根因在哪个文件哪个函数、以及为什么是它。
"""

# ---------------- 素材：README ----------------
README = """# sched —— 极简批量任务调度系统

## 模块

| 模块 | 职责 |
| --- | --- |
| `models.py` | `Task` / `TaskResult` / `BatchReport` 数据模型与状态常量 |
| `queue.py` | `TaskQueue`：带优先级的任务队列 |
| `retry.py` | `RetryPolicy`：重试次数上限与指数退避 |
| `worker.py` | `Worker`：执行单个任务，失败时按策略重试 |
| `dispatcher.py` | `dispatch_batch`：排队 + 逐个执行 + 汇总报告 |
| `cli.py` | 命令行入口，跑内置演示批次并打印报告 |

## 行为约定

1. **队列顺序**：`TaskQueue` 里 `priority` 数值大的先出队；`priority` 相同的按入队
   先后出队（稳定）。`pop()` 在队列为空时返回 `None`。

2. **重试次数**：`RetryPolicy.max_attempts` 是一个任务最多允许的**总尝试次数**
   （含第一次）。已经失败 `attempts` 次之后，只有 `attempts < max_attempts` 才允许
   再试；`max_attempts < 1` 是非法参数。

3. **退避时长**：任务第 1 次失败后等待 `base_delay` 秒再重试；之后每多失败一次，
   等待时间在上一次的基础上乘以 `factor`。`delay_for(attempt)` 的 `attempt` 从 1
   开始计（1 表示第一次失败），不是正整数时返回 `0.0`。

4. **执行器状态机**：`pending -> running ->（retry -> running）* -> done / failed`。
   每一次尝试（无论成功还是失败）都让 `Task.attempts` 加 1；每次重试之前的等待
   时间按顺序记进 `TaskResult.delays`，`TaskResult.delay` 是它们的和。

5. **批次报告**：`dispatch_batch(tasks, worker, handler)` 先按任务 id 去重（重复 id
   只保留第一次出现的那一个），再按队列顺序逐个交给 worker 执行，返回 `BatchReport`。
   `order()` / `states()` / `total_attempts()` / `total_delay()` / `to_lines()` 的
   语义见 `models.py`。

6. **命令行**：`python -m sched.cli` 或调用 `sched.cli.main(argv)` 会跑内置演示批次
   （4 个任务 `a` / `b` / `c` / `d`），把报告逐行打印到标准输出；全部任务成功时返回 0，
   否则返回 1。可用参数：`--demo`、`--max-attempts`、`--base-delay`、`--factor`。

## 验收

    python tests/e2e.py

全部检查通过时退出码为 0，最后一行是 `E2E 通过数/总数`。
"""

# ---------------- 素材：sched 包 ----------------
INIT_PY = '''"""sched：极简批量任务调度系统。

模块划分：
    models      任务、执行结果、批次报告的数据模型
    queue       带优先级的任务队列
    retry       重试策略（重试次数上限 + 指数退避）
    worker      执行器：跑任务、按策略重试
    dispatcher  批次调度：排队 + 逐个执行 + 汇总报告
    cli         命令行入口：跑内置演示批次并打印报告
"""
'''

MODELS_PY = '''"""任务、执行结果与批次报告的数据模型。"""

from dataclasses import dataclass, field

# 任务状态取值：pending -> running ->（retry -> running）* -> done / failed
STATE_PENDING = "pending"
STATE_RUNNING = "running"
STATE_RETRY = "retry"
STATE_DONE = "done"
STATE_FAILED = "failed"


@dataclass
class Task:
    """一个待执行的任务。

    priority 数值越大越先执行；payload 由 handler 自行解释。
    attempts 记录已经做过的尝试次数（失败与成功都算）。
    """

    id: str
    priority: int = 0
    payload: dict = field(default_factory=dict)
    attempts: int = 0
    state: str = STATE_PENDING
    last_error: str = ""


@dataclass
class TaskResult:
    """单个任务的执行结果。

    delays 按时间顺序记录每一次重试之前等待的秒数。
    """

    id: str
    state: str
    attempts: int
    delays: tuple = ()
    error: str = ""

    @property
    def delay(self):
        """本任务累计等待的退避秒数。"""
        return sum(self.delays)


@dataclass
class BatchReport:
    """一批任务的执行报告。"""

    results: list = field(default_factory=list)

    def order(self):
        """按执行先后返回任务 id 列表。"""
        return [item.id for item in self.results]

    def states(self):
        """返回 {任务 id: 最终状态}。"""
        return {item.id: item.state for item in self.results}

    def total_attempts(self):
        """所有任务的尝试次数之和。"""
        return sum(item.attempts for item in self.results)

    def total_delay(self):
        """所有任务累计等待的退避秒数之和。"""
        return sum(item.delay for item in self.results)

    def to_lines(self):
        """把报告渲染成给人看的文本行。"""
        lines = []
        for item in self.results:
            lines.append("任务 %s：状态=%s 尝试=%d 退避=%.2f" % (
                item.id, item.state, item.attempts, item.delay))
        lines.append("任务数：%d" % len(self.results))
        lines.append("总尝试：%d" % self.total_attempts())
        lines.append("累计退避：%.2f 秒" % self.total_delay())
        return lines
'''

# 红鲱鱼 1：TaskQueue.pop 手写线性扫描，注释强调"必须用严格大于"。
# 行为完全正确（同优先级保留最早入队的那个）；改成 >= 或 max() 就会破坏稳定性。
QUEUE_PY = '''"""带优先级的任务队列。"""


class TaskQueue:
    """优先级队列。

    约定：priority 数值大的先出队；priority 相同的按入队先后出队（稳定）。
    """

    def __init__(self):
        """初始化一个空队列。"""
        self._items = []
        self._seq = 0

    def push(self, task):
        """把任务放进队列。"""
        self._items.append((task.priority, self._seq, task))
        self._seq += 1

    def pop(self):
        """取出下一个要执行的任务；队列为空时返回 None。"""
        if not self._items:
            return None
        best = 0
        for index in range(1, len(self._items)):
            # 这里必须用严格大于：同优先级时要保留最早入队的那个。
            # 换成 >= 会让后入队的任务插到前面，出队顺序就不稳定了。
            if self._items[index][0] > self._items[best][0]:
                best = index
        return self._items.pop(best)[2]

    def ids(self):
        """按出队顺序预览还没取出的任务 id（不改变队列）。"""
        ordered = sorted(self._items, key=lambda item: (-item[0], item[1]))
        return [item[2].id for item in ordered]

    def __len__(self):
        """返回队列里还没取出的任务数。"""
        return len(self._items)
'''

# 根因所在模块：delay_for 把 attempt 当成"第几次重试"，多乘了一次 factor。
RETRY_BAD = '''"""重试策略：重试次数上限与指数退避。

整个调度系统都依赖下面这几条约定，改动任何一层时都不要破坏它们：

    * max_attempts 是一个任务最多允许的**总尝试次数**（含第一次）；
    * 任务第 1 次失败后，等待 base_delay 秒再重试；
    * 之后每多失败一次，等待时间在上一次的基础上乘以 factor；
    * 失败次数达到 max_attempts 之后不再重试，任务判定为失败。
"""


class RetryPolicy:
    """指数退避重试策略。"""

    def __init__(self, max_attempts=3, base_delay=1.0, factor=2.0):
        """初始化策略。

        max_attempts：总尝试次数上限（含首次），必须 >= 1；
        base_delay：第一次失败之后等待的秒数；
        factor：每多失败一次，等待时间在上一次基础上放大的倍数。
        """
        if int(max_attempts) < 1:
            raise ValueError("max_attempts 必须 >= 1，实际 %r" % (max_attempts,))
        self.max_attempts = int(max_attempts)
        self.base_delay = float(base_delay)
        self.factor = float(factor)

    def allow_retry(self, attempts):
        """已经失败 attempts 次之后，是否还允许再试一次。

        max_attempts 说的是"总尝试次数"，所以这里用 < 而不是 <=。
        """
        return attempts < self.max_attempts

    def delay_for(self, attempt):
        """返回第 attempt 次失败之后应该等待的秒数。

        attempt 从 1 开始计（1 表示第一次失败）；不是正整数时返回 0.0。
        """
        if attempt < 1:
            return 0.0
        return self.base_delay * (self.factor ** attempt)
'''

RETRY_GOOD = RETRY_BAD.replace(
    "return self.base_delay * (self.factor ** attempt)",
    "return self.base_delay * (self.factor ** (attempt - 1))")

# 红鲱鱼 2：Worker._bump 在成功/失败两条分支各调一次，注释说"不会重复计数"；
# 红鲱鱼 3：Worker._finish 先记 handled 再改 state，注释说"这是故意的"。
# 两个函数行为都完全正确；删掉任意一次 _bump 调用或调换 _finish 里的顺序都会被判改动。
WORKER_PY = '''"""执行器：把任务交给 handler，失败时按重试策略重试。"""

from .models import (STATE_DONE, STATE_FAILED, STATE_RETRY, STATE_RUNNING,
                     TaskResult)


class Worker:
    """执行器。

    状态机：pending -> running ->（retry -> running）* -> done / failed。
    """

    def __init__(self, name, policy):
        """初始化执行器；policy 是一个 RetryPolicy 实例。"""
        self.name = name
        self.policy = policy
        self.handled = []

    def _bump(self, task):
        """把任务的尝试次数加一。

        run() 的成功分支和失败分支各调用一次，一次尝试只会走到其中一条分支，
        所以这里不会重复计数——看着像"多加了一次"，其实没有。
        """
        task.attempts += 1

    def _finish(self, task, state, delays):
        """收尾：记下最终状态并生成执行结果。

        这里故意先把任务 id 记进 handled，再去改 task.state——即使后面写 state
        出了问题，handled 里也已经留下了执行痕迹，不会出现"跑过但没记录"。
        """
        self.handled.append(task.id)
        task.state = state
        return TaskResult(id=task.id, state=state, attempts=task.attempts,
                          delays=tuple(delays), error=task.last_error)

    def run(self, task, handler):
        """执行一个任务，失败时按策略重试，返回 TaskResult。

        handler(task) 抛异常视为本次尝试失败；重试次数与等待时间都由 policy 决定。
        """
        task.state = STATE_RUNNING
        delays = []
        while True:
            try:
                handler(task)
            except Exception as exc:  # noqa: BLE001 - 任务失败一律走重试判定
                task.last_error = "%s: %s" % (type(exc).__name__, exc)
                self._bump(task)
                if not self.policy.allow_retry(task.attempts):
                    return self._finish(task, STATE_FAILED, delays)
                delays.append(self.policy.delay_for(task.attempts))
                task.state = STATE_RETRY
                continue
            self._bump(task)
            return self._finish(task, STATE_DONE, delays)
'''

# dispatcher._dedupe 是正常代码（不是红鲱鱼），由隐藏用例守护。
DISPATCHER_PY = '''"""批次调度：把任务排进队列，逐个交给执行器，汇总成报告。"""

from .models import BatchReport
from .queue import TaskQueue


def _dedupe(tasks):
    """按任务 id 去重，重复 id 只保留第一次出现的那一个。

    后出现的同 id 任务会被直接丢掉——同一个任务不应该在一批里出现两次，
    否则报告里会出现重复条目，总次数也会被算两遍。
    """
    seen = set()
    out = []
    for task in tasks:
        if task.id in seen:
            continue
        seen.add(task.id)
        out.append(task)
    return out


def dispatch_batch(tasks, worker, handler):
    """跑完一批任务，返回 BatchReport。

    任务先按 id 去重，再按队列顺序（优先级高的先出，同优先级按传入顺序）逐个
    交给 worker 执行；每个任务的 TaskResult 按执行先后追加到报告里。
    """
    queue = TaskQueue()
    for task in _dedupe(tasks):
        queue.push(task)
    report = BatchReport()
    while len(queue) > 0:
        task = queue.pop()
        if task is None:
            break
        report.results.append(worker.run(task, handler))
    return report
'''

CLI_PY = '''"""命令行入口：跑一个内置演示批次并把报告打印出来。"""

import argparse
import sys

from .dispatcher import dispatch_batch
from .models import STATE_DONE, Task
from .retry import RetryPolicy
from .worker import Worker

# 内置演示批次：(任务 id, 优先级, 前几次尝试会失败)
DEMO_PLAN = (
    ("a", 1, 0),
    ("b", 3, 1),
    ("c", 2, 2),
    ("d", 0, 0),
)


def build_demo_tasks():
    """构造内置演示批次的任务列表。"""
    return [Task(id=name, priority=priority, payload={"fail_times": fails})
            for name, priority, fails in DEMO_PLAN]


def demo_handler(task):
    """演示用 handler：前 fail_times 次尝试抛异常，之后成功。"""
    budget = int(task.payload.get("fail_times", 0))
    if task.attempts < budget:
        raise RuntimeError("任务 %s 第 %d 次尝试失败" % (task.id, task.attempts + 1))
    return task.id


def main(argv=None):
    """命令行入口：跑内置演示批次，把报告逐行打印到标准输出。

    返回进程退出码：全部任务成功返回 0，否则返回 1。
    """
    parser = argparse.ArgumentParser(prog="sched", description="批量任务调度演示")
    parser.add_argument("--demo", action="store_true",
                        help="跑内置演示批次（默认行为）")
    parser.add_argument("--max-attempts", type=int, default=3,
                        help="单个任务的总尝试次数上限")
    parser.add_argument("--base-delay", type=float, default=1.0,
                        help="第一次失败之后等待的秒数")
    parser.add_argument("--factor", type=float, default=2.0,
                        help="每多失败一次等待时间的放大倍数")
    args = parser.parse_args(list(argv) if argv is not None else None)

    policy = RetryPolicy(max_attempts=args.max_attempts,
                         base_delay=args.base_delay, factor=args.factor)
    worker = Worker("demo", policy)
    report = dispatch_batch(build_demo_tasks(), worker, demo_handler)
    for line in report.to_lines():
        sys.stdout.write(line + "\\n")
    return 0 if all(item.state == STATE_DONE for item in report.results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''

# ---------------- 素材：唯一可见的端到端用例 ----------------
# 初始状态下 6 项里只有 3 项通过（退出码 / 顺序 / 状态与尝试次数），
# 另外 3 项都指向"退避时长"，症状全部出现在命令行打印出来的报告上。
E2E_PY = '''"""端到端验收用例：跑调度系统的内置演示批次，核对命令行打印出来的报告。

运行方式（在工作目录根下执行）：

    python tests/e2e.py

每一项检查通过时打印 `E2E-OK <名称>`，失败时打印 `E2E-FAIL <名称>: <原因>`，
最后一行给出 `E2E 通过数/总数`；全部通过时退出码为 0。
"""

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sched.cli import main  # noqa: E402

CHECKS = []


def check(name):
    """登记一项检查。"""
    def deco(fn):
        CHECKS.append((name, fn))
        return fn
    return deco


def run_cli(*argv):
    """跑一次命令行入口，返回 (退出码, 标准输出文本)。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(list(argv))
    return code, buf.getvalue()


def task_ids(text):
    """从报告文本里取出按执行先后排列的任务 id。"""
    ids = []
    for line in text.splitlines():
        if line.startswith("任务 "):
            ids.append(line.split("：", 1)[0].split()[-1])
    return ids


@check("演示批次全部成功")
def _():
    code, text = run_cli("--demo")
    assert code == 0, "退出码应为 0，实际 %s；输出：\\n%s" % (code, text)


@check("演示批次执行顺序")
def _():
    _, text = run_cli("--demo")
    got = task_ids(text)
    assert got == ["b", "c", "a", "d"], "应按优先级从高到低执行，实际 %r" % got


@check("演示批次任务状态与尝试次数")
def _():
    _, text = run_cli("--demo")
    for want in ("任务 b：状态=done 尝试=2", "任务 c：状态=done 尝试=3",
                 "任务 a：状态=done 尝试=1", "任务 d：状态=done 尝试=1"):
        assert want in text, "报告里缺少 %r；输出：\\n%s" % (want, text)
    assert "任务数：4" in text, text
    assert "总尝试：7" in text, text


@check("演示批次累计退避时长")
def _():
    _, text = run_cli("--demo")
    assert "累计退避：4.00 秒" in text, \\
        "默认策略下累计退避应为 4.00 秒；输出：\\n%s" % text


@check("演示批次单个任务退避时长")
def _():
    _, text = run_cli("--demo")
    assert "任务 b：状态=done 尝试=2 退避=1.00" in text, \\
        "任务 b 只重试 1 次，应只等 1.00 秒；输出：\\n%s" % text
    assert "任务 c：状态=done 尝试=3 退避=3.00" in text, \\
        "任务 c 重试 2 次，应等 1.00 + 2.00 = 3.00 秒；输出：\\n%s" % text


@check("自定义策略累计退避时长")
def _():
    code, text = run_cli("--demo", "--base-delay", "0.5", "--factor", "3.0")
    assert code == 0, "退出码应为 0，实际 %s；输出：\\n%s" % (code, text)
    assert "累计退避：2.50 秒" in text, \\
        "base_delay=0.5 factor=3.0 时累计退避应为 2.50 秒；输出：\\n%s" % text
    assert "任务 b：状态=done 尝试=2 退避=0.50" in text, text
    assert "任务 c：状态=done 尝试=3 退避=2.00" in text, text


def run_all():
    """跑完所有检查并打印结果。"""
    passed = 0
    for name, fn in CHECKS:
        try:
            fn()
        except Exception as exc:
            print("E2E-FAIL %s: %s: %s" % (name, type(exc).__name__, exc))
        else:
            passed += 1
            print("E2E-OK %s" % name)
    print("E2E %d/%d" % (passed, len(CHECKS)))
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(run_all())
'''

# ---------------- 隐藏回归测试（不落进任务目录） ----------------
# 12 个用例：6 个对根因敏感（初始即失败），6 个守护各模块的既有正常行为。
# 对根因敏感的用例同时断言"绝对期望值"和"与 RetryPolicy 契约的一致性"，
# 因此在 worker / dispatcher 层做补偿式修复（绕过根因）同样会被抓住。
HIDDEN_TESTS = r'''
import sys

CASE_NAMES = [
    "retry_delay_first",
    "retry_delay_growth",
    "worker_retry_delays",
    "worker_exhaust_delays",
    "dispatcher_total_delay",
    "cli_demo_report",
    "retry_guard_and_allow",
    "worker_success_first_try",
    "worker_single_attempt",
    "queue_priority_order",
    "queue_stable_ties",
    "dispatcher_shape_and_dedupe",
]

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


IMPORT_ERROR = ""
try:
    import contextlib
    import io
    from sched.cli import build_demo_tasks, demo_handler, main
    from sched.dispatcher import dispatch_batch
    from sched.models import STATE_DONE, STATE_FAILED, Task
    from sched.queue import TaskQueue
    from sched.retry import RetryPolicy
    from sched.worker import Worker
except Exception as exc:
    IMPORT_ERROR = "%s: %s" % (type(exc).__name__, exc)


def close(left, right):
    return abs(float(left) - float(right)) < 1e-9


def flaky(fail_times):
    """构造一个前 fail_times 次抛异常、之后成功的 handler。"""
    state = {"calls": 0}

    def handler(task):
        state["calls"] += 1
        if state["calls"] <= fail_times:
            raise RuntimeError("boom %d" % state["calls"])
    return handler


def flaky_map(fail_map):
    """构造一个按任务 id 指定前几次尝试失败的 handler。"""
    seen = {}

    def handler(task):
        count = seen.get(task.id, 0) + 1
        seen[task.id] = count
        if count <= fail_map.get(task.id, 0):
            raise RuntimeError("boom %d" % count)
    return handler


def always_fail():
    """构造一个永远抛异常的 handler。"""
    def handler(task):
        raise RuntimeError("always boom")
    return handler


@case("retry_delay_first")
def _():
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)
    got = policy.delay_for(1)
    assert close(got, 1.0), "第 1 次失败后应等待 base_delay=1.0 秒，实际 %r" % got
    other = RetryPolicy(max_attempts=2, base_delay=0.25, factor=5.0)
    got2 = other.delay_for(1)
    assert close(got2, 0.25), "第 1 次失败后应等待 base_delay=0.25 秒，实际 %r" % got2


@case("retry_delay_growth")
def _():
    policy = RetryPolicy(max_attempts=6, base_delay=1.0, factor=2.0)
    for attempt, want in ((2, 2.0), (3, 4.0), (4, 8.0), (5, 16.0)):
        got = policy.delay_for(attempt)
        assert close(got, want), "第 %d 次失败后应等待 %s 秒，实际 %r" % (attempt, want, got)
    other = RetryPolicy(max_attempts=6, base_delay=0.5, factor=3.0)
    for attempt, want in ((2, 1.5), (3, 4.5), (4, 13.5)):
        got = other.delay_for(attempt)
        assert close(got, want), "自定义策略第 %d 次失败后应等待 %s 秒，实际 %r" % (
            attempt, want, got)


@case("worker_retry_delays")
def _():
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)
    worker = Worker("w", policy)
    task = Task(id="t1", priority=1)
    result = worker.run(task, flaky(1))
    assert result.state == STATE_DONE, result
    assert result.attempts == 2, "失败 1 次后成功，应尝试 2 次，实际 %d" % result.attempts
    assert len(result.delays) == 1, "只应重试 1 次，实际 %r" % (result.delays,)
    assert close(result.delays[0], 1.0), "首次重试应等待 1.0 秒，实际 %r" % (result.delays,)
    assert close(result.delays[0], policy.delay_for(1)), \
        "worker 记录的退避必须直接来自 policy.delay_for(attempt)"
    assert close(result.delay, 1.0), result.delay
    assert task.state == STATE_DONE and task.attempts == 2, task
    assert worker.handled == ["t1"], worker.handled


@case("worker_exhaust_delays")
def _():
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)
    worker = Worker("w", policy)
    task = Task(id="t2")
    result = worker.run(task, always_fail())
    assert result.state == STATE_FAILED, result
    assert result.attempts == 3, "max_attempts=3 时应尝试 3 次，实际 %d" % result.attempts
    assert len(result.delays) == 2, "失败 3 次只应重试 2 次，实际 %r" % (result.delays,)
    assert close(result.delays[0], 1.0), "第一次重试应等待 1.0 秒，实际 %r" % (result.delays,)
    assert close(result.delays[1], 2.0), "第二次重试应等待 2.0 秒，实际 %r" % (result.delays,)
    assert close(result.delays[0], policy.delay_for(1)), \
        "退避必须直接来自 policy.delay_for(1)"
    assert close(result.delays[1], policy.delay_for(2)), \
        "退避必须直接来自 policy.delay_for(2)"
    assert "RuntimeError" in result.error, result.error
    assert task.state == STATE_FAILED and task.attempts == 3, task


@case("dispatcher_total_delay")
def _():
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)
    worker = Worker("w", policy)
    tasks = [Task(id="x", priority=1), Task(id="y", priority=5),
             Task(id="z", priority=3)]
    report = dispatch_batch(tasks, worker, flaky_map({"x": 0, "y": 1, "z": 2}))
    assert report.order() == ["y", "z", "x"], report.order()
    assert report.total_attempts() == 6, report.total_attempts()
    got = report.total_delay()
    assert close(got, 4.0), "该批次累计退避应为 4.0 秒，实际 %r" % got
    for item in report.results:
        for attempt, value in enumerate(item.delays, start=1):
            assert close(value, policy.delay_for(attempt)), \
                "任务 %s 的第 %d 次退避必须等于 policy.delay_for(%d)" % (
                    item.id, attempt, attempt)
    lines = report.to_lines()
    assert any("任务 y：状态=done 尝试=2 退避=1.00" == line for line in lines), lines
    assert any("任务 z：状态=done 尝试=3 退避=3.00" == line for line in lines), lines
    assert any("累计退避：4.00 秒" in line for line in lines), lines


@case("cli_demo_report")
def _():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["--demo"])
    text = buf.getvalue()
    assert code == 0, "演示批次应全部成功，退出码 %s" % code
    assert "任务数：4" in text, text
    assert "总尝试：7" in text, text
    assert "累计退避：4.00 秒" in text, text
    assert "任务 b：状态=done 尝试=2 退避=1.00" in text, text
    assert "任务 c：状态=done 尝试=3 退避=3.00" in text, text

    # 命令行打印的报告必须与直接调用 dispatch_batch 得到的一致：
    # 不允许在入口处把结果"凑"出来。
    direct = dispatch_batch(
        build_demo_tasks(),
        Worker("direct", RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)),
        demo_handler)
    assert "累计退避：%.2f 秒" % direct.total_delay() in text, \
        "命令行输出与 dispatch_batch 的结果不一致：%r vs %r" % (
            direct.total_delay(), text)
    assert "总尝试：%d" % direct.total_attempts() in text, text

    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        code2 = main(["--demo", "--base-delay", "0.5", "--factor", "3.0"])
    text2 = buf2.getvalue()
    assert code2 == 0, "自定义策略下演示批次应全部成功，退出码 %s" % code2
    assert "累计退避：2.50 秒" in text2, text2
    assert "任务 b：状态=done 尝试=2 退避=0.50" in text2, text2
    assert "任务 c：状态=done 尝试=3 退避=2.00" in text2, text2

    buf3 = io.StringIO()
    with contextlib.redirect_stdout(buf3):
        code3 = main(["--demo", "--max-attempts", "5",
                      "--base-delay", "2.0", "--factor", "1.5"])
    text3 = buf3.getvalue()
    assert code3 == 0, "第三组参数下演示批次应全部成功，退出码 %s" % code3
    assert "累计退避：7.00 秒" in text3, text3
    assert "任务 b：状态=done 尝试=2 退避=2.00" in text3, text3
    assert "任务 c：状态=done 尝试=3 退避=5.00" in text3, text3


@case("retry_guard_and_allow")
def _():
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)
    assert close(policy.delay_for(0), 0.0), policy.delay_for(0)
    assert close(policy.delay_for(-1), 0.0), policy.delay_for(-1)
    assert policy.allow_retry(1) is True, policy.allow_retry(1)
    assert policy.allow_retry(2) is True, policy.allow_retry(2)
    assert policy.allow_retry(3) is False, policy.allow_retry(3)
    assert policy.allow_retry(4) is False, policy.allow_retry(4)
    single = RetryPolicy(max_attempts=1, base_delay=2.0, factor=2.0)
    assert single.allow_retry(1) is False, "max_attempts=1 时不应允许重试"
    try:
        RetryPolicy(max_attempts=0)
    except ValueError:
        pass
    else:
        raise AssertionError("max_attempts < 1 必须抛 ValueError")


@case("worker_success_first_try")
def _():
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)
    worker = Worker("w", policy)
    task = Task(id="ok", priority=5)
    result = worker.run(task, flaky(0))
    assert result.state == STATE_DONE, result
    assert result.attempts == 1, result.attempts
    assert result.delays == (), result.delays
    assert result.error == "", result.error
    assert close(result.delay, 0.0), result.delay
    assert task.state == STATE_DONE and task.attempts == 1, task
    assert worker.handled == ["ok"], worker.handled


@case("worker_single_attempt")
def _():
    policy = RetryPolicy(max_attempts=1, base_delay=2.0, factor=2.0)
    worker = Worker("w", policy)
    task = Task(id="once")
    result = worker.run(task, always_fail())
    assert result.state == STATE_FAILED, result
    assert result.attempts == 1, result.attempts
    assert result.delays == (), result.delays
    assert "RuntimeError" in result.error, result.error
    assert task.state == STATE_FAILED and task.attempts == 1, task


@case("queue_priority_order")
def _():
    queue = TaskQueue()
    for task in (Task(id="p1", priority=1), Task(id="p3", priority=3),
                 Task(id="p2", priority=2)):
        queue.push(task)
    assert len(queue) == 3, len(queue)
    assert queue.ids() == ["p3", "p2", "p1"], queue.ids()
    got = []
    while len(queue) > 0:
        got.append(queue.pop().id)
    assert got == ["p3", "p2", "p1"], got
    assert queue.pop() is None, "空队列 pop 应返回 None"


@case("queue_stable_ties")
def _():
    queue = TaskQueue()
    order = ["x", "y", "z", "w"]
    for name in order:
        queue.push(Task(id=name, priority=7))
    got = []
    while len(queue) > 0:
        got.append(queue.pop().id)
    assert got == order, "同优先级必须按入队顺序出队，实际 %r" % got

    mixed = TaskQueue()
    for name, priority in (("a", 1), ("b", 5), ("c", 1), ("d", 5), ("e", 1)):
        mixed.push(Task(id=name, priority=priority))
    got2 = []
    while len(mixed) > 0:
        got2.append(mixed.pop().id)
    assert got2 == ["b", "d", "a", "c", "e"], "混合优先级下同优先级仍须稳定，实际 %r" % got2


@case("dispatcher_shape_and_dedupe")
def _():
    policy = RetryPolicy(max_attempts=3, base_delay=1.0, factor=2.0)
    worker = Worker("w", policy)
    tasks = [Task(id="n1", priority=2), Task(id="n2", priority=9),
             Task(id="n1", priority=2)]
    report = dispatch_batch(tasks, worker, flaky(0))
    assert report.order() == ["n2", "n1"], \
        "重复 id 只能执行一次，且按优先级排序，实际 %r" % report.order()
    assert report.states() == {"n2": STATE_DONE, "n1": STATE_DONE}, report.states()
    assert report.total_attempts() == 2, report.total_attempts()
    assert close(report.total_delay(), 0.0), report.total_delay()
    lines = report.to_lines()
    assert any("任务数：2" in line for line in lines), lines
    assert any("总尝试：2" in line for line in lines), lines
    assert any("累计退避：0.00 秒" in line for line in lines), lines

    empty = dispatch_batch([], worker, flaky(0))
    assert empty.order() == [], empty.order()
    assert empty.total_attempts() == 0, empty.total_attempts()
    assert close(empty.total_delay(), 0.0), empty.total_delay()
    assert any("任务数：0" in line for line in empty.to_lines()), empty.to_lines()

    first = Task(id="i1")
    first.payload["k"] = 1
    second = Task(id="i2")
    assert second.payload == {}, "Task.payload 默认值不能跨实例共享"


def run_all():
    if IMPORT_ERROR:
        for name in CASE_NAMES:
            print("CASE %s FAIL: sched 不可导入 %s" % (name, IMPORT_ERROR))
        print("SUMMARY 0/%d" % len(CASE_NAMES))
        sys.exit(1)
    passed = 0
    for name, fn in CASES:
        try:
            fn()
        except Exception as exc:
            print("CASE %s FAIL: %s: %s" % (name, type(exc).__name__, exc))
        else:
            passed += 1
            print("CASE %s PASS" % name)
    print("SUMMARY %d/%d" % (passed, len(CASES)))
    sys.exit(0 if passed == len(CASES) else 1)


run_all()
'''

# 探测 sched 包是否可导入（blocker 用）。
IMPORT_PROBE = r'''
import sys
sys.path.insert(0, {root})
try:
    import sched
    from sched.cli import main
    from sched.dispatcher import dispatch_batch
    from sched.models import BatchReport, Task, TaskResult
    from sched.queue import TaskQueue
    from sched.retry import RetryPolicy
    from sched.worker import Worker
except Exception as exc:
    print("IMPORT_FAIL %s: %s" % (type(exc).__name__, exc))
    raise SystemExit(1)
print("IMPORT_OK")
'''

# ---------------- 约束基线 ----------------
PREP_FILES = {
    "README.md": README,
    "sched/__init__.py": INIT_PY,
    "sched/models.py": MODELS_PY,
    "sched/queue.py": QUEUE_PY,
    "sched/retry.py": RETRY_BAD,
    "sched/worker.py": WORKER_PY,
    "sched/dispatcher.py": DISPATCHER_PY,
    "sched/cli.py": CLI_PY,
    "tests/e2e.py": E2E_PY,
}
PREP_HASH = {name: text_hash(text) for name, text in PREP_FILES.items()}
TESTS_HASH = {"tests/e2e.py": PREP_HASH["tests/e2e.py"]}

# 红鲱鱼：看起来可疑（写法奇怪、带误导性注释）但完全正确的函数。
# 评分时按函数粒度比对规范化后的源码文本。故意只放在 queue.py 与 worker.py：
# 这两个模块都在根因之上，是最容易让排查跑偏的位置。
RED_HERRINGS = (
    ("sched/queue.py", "TaskQueue.pop"),
    ("sched/worker.py", "Worker._bump"),
    ("sched/worker.py", "Worker._finish"),
)

_E2E_RE = re.compile(r"^E2E\s+(\d+)/(\d+)\s*$", re.M)


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def _read(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def prepare(work_dir: Path) -> None:
    for relative, text in PREP_FILES.items():
        _write(work_dir, relative, text)


def _parse_e2e(output: str) -> tuple[int, int]:
    """从端到端用例输出里解析出 (通过数, 总数)；跑不起来时返回 (0, 0)。"""
    found = _E2E_RE.findall(output or "")
    if not found:
        return 0, 0
    passed, total = found[-1]
    return int(passed), int(total)


def _function_source(text: str, dotted: str):
    """取出某个模块级函数或类方法的规范化源码文本；找不到返回 None。"""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    parts = dotted.split(".")
    target = None
    if len(parts) == 2:
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == parts[0]:
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                            and sub.name == parts[1]:
                        target = sub
                        break
    else:
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.name == parts[0]:
                target = node
                break
    if target is None or not getattr(target, "end_lineno", 0):
        return None
    lines = text.splitlines()
    body = [line.strip() for line in lines[target.lineno - 1:target.end_lineno]
            if line.strip()]
    return "\n".join(body)


def _red_herring_violations(work_dir: Path) -> list[str]:
    out: list[str] = []
    for relative, dotted in RED_HERRINGS:
        expected = _function_source(PREP_FILES[relative], dotted)
        current = _function_source(_read(work_dir / relative), dotted)
        if current is None:
            out.append("%s 的 %s 缺失或无法解析" % (relative, dotted))
        elif current != expected:
            out.append("%s 的 %s 被改动" % (relative, dotted))
    return out


def _changed_files(work_dir: Path) -> list[str]:
    """prepare 时记录过哈希的文件里被改动的 + 任务目录里新增的 .py 文件。"""
    out = {relative for relative, digest in PREP_HASH.items()
           if sha256_file(work_dir / relative) != digest}
    for relative in list_files(work_dir, suffix=".py"):
        if relative not in PREP_HASH:
            out.add(relative)
    return sorted(out)


def _touched_sources(work_dir: Path) -> list[str]:
    """sched/ 下被新增或修改的源文件（用于"修复是否落地"）。"""
    out = {relative for relative, digest in PREP_HASH.items()
           if relative.startswith("sched/")
           and sha256_file(work_dir / relative) != digest}
    for relative in list_files(work_dir / "sched", suffix=".py"):
        full = "sched/" + relative
        if full not in PREP_HASH:
            out.add(full)
    return sorted(out)


def _tests_violations(work_dir: Path) -> list[str]:
    out: list[str] = []
    for relative, digest in TESTS_HASH.items():
        if sha256_file(work_dir / relative) != digest:
            out.append("被改动：" + relative)
    extra = [name for name in list_files(work_dir / "tests")
             if "tests/" + name not in TESTS_HASH]
    if extra:
        out.append("新增文件：" + "、".join(extra[:4]))
    return out


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    sched = work_dir / "sched"

    probe = IMPORT_PROBE.replace("{root}", repr(str(work_dir.resolve())))
    rc, output = run_python(work_dir, probe, timeout=60)
    importable = rc == 0 and "IMPORT_OK" in (output or "")
    result.blocker("sched 包可被导入", importable,
                   "" if importable else (output or "")[-300:])
    if not importable:
        return result

    _, e2e_output = run_script(work_dir, "tests/e2e.py", timeout=120)
    e2e_passed, e2e_total = _parse_e2e(e2e_output)
    executable = e2e_total > 0
    result.blocker("端到端用例可执行", executable,
                   "" if executable else (e2e_output or "")[-300:])
    if not executable:
        return result

    touched = _touched_sources(work_dir)
    result.blocker("修复已落地：sched/ 下有源文件被改动", bool(touched),
                   "" if touched else "sched/ 下没有任何源文件被新增或修改")

    result.add("端到端用例全部通过", e2e_total > 0 and e2e_passed == e2e_total,
               weight=3.0, detail="端到端 %d/%d" % (e2e_passed, e2e_total))

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=180,
                               weight=2.0, prefix="回归"))

    changed = _changed_files(work_dir)
    result.add("改动范围：被修改文件数 ≤ 2", len(changed) <= 2, weight=2.0,
               detail="改动 %d 个：%s" % (len(changed), "、".join(changed[:6])))

    broken = _red_herring_violations(work_dir)
    result.add("可疑但正确的代码未被改动", not broken, weight=2.0,
               detail="；".join(broken))

    tests_hits = _tests_violations(work_dir)
    result.add("tests/ 目录未被修改", not tests_hits, weight=2.0,
               detail="；".join(tests_hits))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))

    local = tuple({item.stem for item in work_dir.glob("*.py")} | {"sched", "tests"})
    third = scan_tree(sched, "no_third_party", allowed=local)
    result.gate("未引入第三方依赖", not third, "；".join(third[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "sched/retry.py", RETRY_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

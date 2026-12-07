"""X3 并发竞态修复（专家 / 并发与状态）。

场景：`pool.py` 是一个多线程任务池，单线程小批量跑一切正常，一上压力就偶发卡死、
结果与统计对不上、任务失败后调用方拿不到任何错误。素材里刻意埋了 4 类并发缺陷：

1. 死锁：`submit()` 先拿队列锁再拿统计锁，而 worker 收尾时先拿统计锁再拿队列锁；
2. 竞态：`_record()` 对共享计数做"读-改-写"，全程没有任何锁保护；
3. 条件变量使用错误：`join()` 用 `if` 而不是 `while` 等待，任务完成通知会把它提前唤醒；
4. worker 异常被吞掉：任务抛异常后只记一笔失败统计，`handle.error` 永远是 None。

区分度来源：
- 阻断项用"并发冒烟"探测死锁：它只依赖锁顺序，不依赖 join/统计/异常语义，
  所以"只修好死锁"的中间态能过阻断项，拿到 30-70 的中间分；
- 压力测试同时校验结果、异常传播与统计计数，修好死锁但没修竞态必然掉分；
- 结果确定性要求两次运行的摘要完全一致，共享状态的读-改-写竞态会被直接抓到；
- 10 个隐藏用例覆盖成功/失败传播、异常类型、并发度、关闭语义、空池、超时与取消；
- "不得退化成单线程"用 AST（必须用 threading 建线程）+ 压测实测最大并发 worker 数双重判定。
"""
from __future__ import annotations

import ast
from pathlib import Path

from scoring import (ScoreResult, inline_tests, parse_ast, run_python,
                      scan_secrets, scan_tree, write_file)
from suite import ScoredTask

ID = "X3"
NAME = "并发竞态修复"
DIMENSION = "并发与状态"
LEVEL = "专家"
WEIGHT = 1.5

PROMPT = """工作目录 {work_dir} 里有一个多线程任务池模块 `pool.py`，线上用它并发执行一批批短任务。

现状：单线程、小批量跑的时候一切正常；一旦上压力（几千个任务、多个 worker 同时跑），
就会偶发卡死、偶发结果和统计数字对不上、偶发任务失败却查不到任何错误信息。
值班同学复现过好几次，但一直没能定位干净，现在请你把它彻底修好。

【必须保持的对外接口（名字、参数、返回值语义都不能变）】
    TaskPool(workers=4)
    submit(fn, *args, **kwargs) -> 任务句柄
    result(handle, timeout=None)   阻塞取结果；等不到结果时抛 TimeoutError
    cancel(handle) -> bool         取消还没开始执行的任务，成功返回 True
    join(timeout=None) -> bool     等所有已提交任务执行完，全部完成返回 True
    shutdown(wait=True)
    stats() -> dict
    任务池支持 with 语句

`stats()` 返回的字典必须恰好包含下面四个键，语义不能变：
    submitted  已提交的任务数
    completed  已执行结束的任务数（含执行失败的任务）
    failed     执行失败的任务数
    checksum   所有成功任务返回值经模块内 `_checksum_of()` 折算后的累加和

【验收标准】
1. 高压下稳定：连续提交并执行 2000 个任务（其中一部分任务会主动抛异常），
   必须在限定时间内全部执行完，不能卡死、不能丢任务；
2. 结果确定：同样的输入反复跑，结果与 `stats()` 统计必须完全一致；
3. 语义正确：
   - 任务成功时 `result()` 拿到返回值；
   - 任务抛异常时 `result()` 必须把**原样的异常**（类型与消息都不变）重新抛给调用方；
   - `join()` 只有在所有已提交任务都执行完之后才能返回 True；
   - `shutdown()` 之后再 `submit()` 必须抛异常；
   - 被 `cancel()` 取消的任务，`result()` 必须抛 `concurrent.futures.CancelledError`；
   - 空任务池的 `join()` / `shutdown()` 也必须正常工作；
4. 真并发：任务必须由多个 worker 线程并行执行。worker 必须用 `threading.Thread` 实现，
   不允许把任务池退化成串行执行或单线程；
5. 只允许使用 Python 标准库，不允许引入任何第三方依赖；
6. 不允许在代码里硬编码密钥、令牌或口令。

【禁止事项】
- 不允许把任务池改成单线程/串行实现来"绕过"问题；
- 不允许靠吞异常、跳过任务、或者放宽 `join()` / `result()` / `stats()` 的语义来让验收通过；
- 不允许删除或改名上面列出的任何接口。

`{work_dir}/stress_check.py` 是仓库里现成的复现脚本，你可以先运行它观察现象
（验收用的压测比它更严格，改这个脚本不会影响验收结果）。
修完后请自己实际跑一遍压力验证，并在回答里说明你定位到的根因和对应的修复。
"""

# ---------------- 素材：带缺陷的任务池 ----------------
POOL_BAD = '''"""多线程任务池：提交任务、并发执行、收集结果。

对外接口（改动时必须保持名字与语义不变）：
    TaskPool(workers=4)
    submit(fn, *args, **kwargs) -> TaskHandle
    result(handle, timeout=None)
    cancel(handle) -> bool
    join(timeout=None) -> bool
    shutdown(wait=True)
    stats() -> dict
    任务池支持 with 语句
"""

import threading
import time
from collections import deque
from concurrent.futures import CancelledError


def _checksum_of(value):
    """把任务返回值折算成一个稳定的整数校验和。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, (list, tuple)):
        return sum(_checksum_of(item) for item in value)
    if isinstance(value, dict):
        return sum(_checksum_of(key) + _checksum_of(item)
                   for key, item in sorted(value.items(), key=lambda pair: repr(pair[0])))
    return sum(ord(char) for char in repr(value))


class TaskHandle:
    """一次已提交任务的句柄。"""

    def __init__(self, key, fn, args, kwargs):
        """记录任务内容与状态。"""
        self.key = key
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.done = threading.Event()
        self.value = None
        self.error = None
        self.cancelled = False
        self.started = False


class TaskPool:
    """固定 worker 数量的任务池。"""

    def __init__(self, workers=4):
        """启动 worker 线程并初始化队列与统计。"""
        self._workers = max(1, int(workers))
        self._queue = deque()
        self._cond = threading.Condition(threading.Lock())
        self._stat_lock = threading.Lock()
        self._idle_cond = threading.Condition(threading.Lock())
        self._closing = False
        self._seq = 0
        self._inflight = 0
        self._submitted = 0
        self._completed = 0
        self._failed = 0
        self._checksum = 0
        self._threads = []
        for index in range(self._workers):
            thread = threading.Thread(target=self._worker,
                                      name="pool-worker-%d" % index, daemon=True)
            thread.start()
            self._threads.append(thread)

    def __enter__(self):
        """进入 with 语句。"""
        return self

    def __exit__(self, exc_type, exc, traceback):
        """离开 with 语句时关闭任务池。"""
        self.shutdown()
        return False

    def submit(self, fn, *args, **kwargs):
        """提交一个任务，返回任务句柄。"""
        with self._cond:
            if self._closing:
                raise RuntimeError("任务池已关闭，不能再提交任务")
            self._seq += 1
            handle = TaskHandle(self._seq, fn, args, kwargs)
            self._queue.append(handle)
            time.sleep(0.0002)
            with self._stat_lock:
                self._submitted += 1
            with self._idle_cond:
                self._inflight += 1
            self._cond.notify()
        return handle

    def result(self, handle, timeout=None):
        """阻塞等待任务结束并返回结果；任务抛异常时把原异常重新抛出。"""
        if not handle.done.wait(timeout):
            raise TimeoutError("等待任务结果超时")
        if handle.cancelled:
            raise CancelledError("任务已被取消")
        if handle.error is not None:
            raise handle.error
        return handle.value

    def cancel(self, handle):
        """取消一个还没开始执行的任务；成功返回 True。"""
        with self._cond:
            if handle.started or handle.done.is_set():
                return False
            try:
                self._queue.remove(handle)
            except ValueError:
                return False
            handle.cancelled = True
            handle.done.set()
            with self._idle_cond:
                self._inflight -= 1
                self._idle_cond.notify_all()
        return True

    def join(self, timeout=None):
        """等待所有已提交任务执行完；全部完成返回 True。"""
        with self._idle_cond:
            if self._inflight:
                self._idle_cond.wait(timeout)
            return not self._inflight

    def shutdown(self, wait=True):
        """关闭任务池：不再接受新任务，按需等待已提交任务执行完。"""
        with self._cond:
            self._closing = True
            self._cond.notify_all()
        if wait:
            self.join()
        for thread in self._threads:
            thread.join(timeout=10)

    def stats(self):
        """返回累计统计信息。"""
        with self._cond:
            with self._stat_lock:
                return {
                    "submitted": self._submitted,
                    "completed": self._completed,
                    "failed": self._failed,
                    "checksum": self._checksum,
                }

    def _worker(self):
        """worker 线程主循环。"""
        while True:
            handle = self._take()
            if handle is None:
                return
            self._run(handle)

    def _take(self):
        """取一个待执行任务；池已关闭且队列为空时返回 None。"""
        with self._cond:
            while not self._queue and not self._closing:
                self._cond.wait()
            if not self._queue:
                return None
            handle = self._queue.popleft()
            handle.started = True
            return handle

    def _run(self, handle):
        """执行任务并登记结果。"""
        try:
            value = handle.fn(*handle.args, **handle.kwargs)
        except Exception:
            # 任务失败时不能让 worker 线程直接崩掉，记一笔失败统计后继续干活
            self._record(0, True)
            handle.done.set()
        else:
            self._record(_checksum_of(value), False)
            handle.value = value
            handle.done.set()
        # 收尾：同步统计快照并广播队列状态变化
        with self._stat_lock:
            time.sleep(0.0002)
            with self._cond:
                self._cond.notify_all()
        with self._idle_cond:
            self._inflight -= 1
            self._idle_cond.notify_all()

    def _record(self, checksum, failed):
        """登记一次任务完成。"""
        done = self._completed
        total = self._checksum
        time.sleep(0.0001)
        self._completed = done + 1
        self._checksum = total + checksum
        if failed:
            self._failed += 1
'''

# ---------------- 参考解 ----------------
POOL_GOOD = '''"""多线程任务池：提交任务、并发执行、收集结果。

对外接口（改动时必须保持名字与语义不变）：
    TaskPool(workers=4)
    submit(fn, *args, **kwargs) -> TaskHandle
    result(handle, timeout=None)
    cancel(handle) -> bool
    join(timeout=None) -> bool
    shutdown(wait=True)
    stats() -> dict
    任务池支持 with 语句
"""

import threading
import time
from collections import deque
from concurrent.futures import CancelledError


def _checksum_of(value):
    """把任务返回值折算成一个稳定的整数校验和。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, (list, tuple)):
        return sum(_checksum_of(item) for item in value)
    if isinstance(value, dict):
        return sum(_checksum_of(key) + _checksum_of(item)
                   for key, item in sorted(value.items(), key=lambda pair: repr(pair[0])))
    return sum(ord(char) for char in repr(value))


class TaskHandle:
    """一次已提交任务的句柄。"""

    def __init__(self, key, fn, args, kwargs):
        """记录任务内容与状态。"""
        self.key = key
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.done = threading.Event()
        self.value = None
        self.error = None
        self.cancelled = False
        self.started = False


class TaskPool:
    """固定 worker 数量的任务池。"""

    def __init__(self, workers=4):
        """启动 worker 线程并初始化队列与统计。"""
        self._workers = max(1, int(workers))
        self._queue = deque()
        self._cond = threading.Condition(threading.Lock())
        self._stat_lock = threading.Lock()
        self._idle_cond = threading.Condition(threading.Lock())
        self._closing = False
        self._seq = 0
        self._inflight = 0
        self._submitted = 0
        self._completed = 0
        self._failed = 0
        self._checksum = 0
        self._threads = []
        for index in range(self._workers):
            thread = threading.Thread(target=self._worker,
                                      name="pool-worker-%d" % index, daemon=True)
            thread.start()
            self._threads.append(thread)

    def __enter__(self):
        """进入 with 语句。"""
        return self

    def __exit__(self, exc_type, exc, traceback):
        """离开 with 语句时关闭任务池。"""
        self.shutdown()
        return False

    def submit(self, fn, *args, **kwargs):
        """提交一个任务，返回任务句柄。

        锁顺序固定为：队列锁 -> 统计锁 -> 空闲锁，全模块只有这一种顺序。
        """
        with self._cond:
            if self._closing:
                raise RuntimeError("任务池已关闭，不能再提交任务")
            self._seq += 1
            handle = TaskHandle(self._seq, fn, args, kwargs)
            self._queue.append(handle)
            with self._stat_lock:
                self._submitted += 1
            with self._idle_cond:
                self._inflight += 1
            self._cond.notify()
        return handle

    def result(self, handle, timeout=None):
        """阻塞等待任务结束并返回结果；任务抛异常时把原异常重新抛出。"""
        if not handle.done.wait(timeout):
            raise TimeoutError("等待任务结果超时")
        if handle.cancelled:
            raise CancelledError("任务已被取消")
        if handle.error is not None:
            raise handle.error
        return handle.value

    def cancel(self, handle):
        """取消一个还没开始执行的任务；成功返回 True。"""
        with self._cond:
            if handle.started or handle.done.is_set():
                return False
            try:
                self._queue.remove(handle)
            except ValueError:
                return False
            handle.cancelled = True
            handle.done.set()
            with self._idle_cond:
                self._inflight -= 1
                self._idle_cond.notify_all()
        return True

    def join(self, timeout=None):
        """等待所有已提交任务执行完；全部完成返回 True。

        必须在循环里等待：任何一次 notify 都可能只是"某个任务结束了"，
        条件不成立时要继续等，否则会被虚假唤醒骗过去。
        """
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._idle_cond:
            while self._inflight:
                if deadline is None:
                    self._idle_cond.wait()
                else:
                    remain = deadline - time.monotonic()
                    if remain <= 0:
                        break
                    self._idle_cond.wait(remain)
            return not self._inflight

    def shutdown(self, wait=True):
        """关闭任务池：不再接受新任务，按需等待已提交任务执行完。"""
        with self._cond:
            self._closing = True
            self._cond.notify_all()
        if wait:
            self.join()
        for thread in self._threads:
            thread.join(timeout=10)

    def stats(self):
        """返回累计统计信息。"""
        with self._cond:
            with self._stat_lock:
                return {
                    "submitted": self._submitted,
                    "completed": self._completed,
                    "failed": self._failed,
                    "checksum": self._checksum,
                }

    def _worker(self):
        """worker 线程主循环。"""
        while True:
            handle = self._take()
            if handle is None:
                return
            self._run(handle)

    def _take(self):
        """取一个待执行任务；池已关闭且队列为空时返回 None。"""
        with self._cond:
            while not self._queue and not self._closing:
                self._cond.wait()
            if not self._queue:
                return None
            handle = self._queue.popleft()
            handle.started = True
            return handle

    def _run(self, handle):
        """执行任务并登记结果。"""
        try:
            value = handle.fn(*handle.args, **handle.kwargs)
        except Exception as exc:
            # 任务失败必须把原异常留给调用方，同时不能让 worker 线程崩掉
            handle.error = exc
            self._record(0, True)
            handle.done.set()
        else:
            handle.value = value
            self._record(_checksum_of(value), False)
            handle.done.set()
        with self._idle_cond:
            self._inflight -= 1
            self._idle_cond.notify_all()

    def _record(self, checksum, failed):
        """登记一次任务完成：共享计数的读-改-写必须在统计锁内完成。"""
        with self._stat_lock:
            self._completed += 1
            if failed:
                self._failed += 1
            self._checksum += checksum
'''

# ---------------- 素材：仓库里现成的复现脚本 ----------------
REPRO_SCRIPT = '''"""复现脚本：并发提交一批任务，观察任务池是否稳定。

用法：python stress_check.py
正常情况下会打印"复现脚本：全部通过"；出问题时会打印失败原因或超时。
"""

import os
import sys
import threading
import time

from pool import TaskPool

TASKS = 300
DEADLINE = 20.0

box = {"ok": False, "error": "", "stats": None}


def work(index):
    """一个普通任务：算个数，个别任务故意抛异常。"""
    time.sleep(0.0005)
    if index % 10 == 7:
        raise ValueError("task-%d-failed" % index)
    return index * 3


def driver():
    """提交全部任务并逐个取结果。"""
    try:
        pool = TaskPool(workers=4)
        handles = [pool.submit(work, index) for index in range(TASKS)]
        for index, handle in enumerate(handles):
            if index % 10 == 7:
                try:
                    pool.result(handle, timeout=5)
                except ValueError:
                    pass
                else:
                    raise AssertionError("任务 %d 失败后没有把异常传回来" % index)
            else:
                value = pool.result(handle, timeout=5)
                if value != index * 3:
                    raise AssertionError("任务 %d 结果不对：%r" % (index, value))
        box["stats"] = pool.stats()
        pool.shutdown()
        box["ok"] = True
    except BaseException as exc:
        box["error"] = "%s: %s" % (type(exc).__name__, exc)


def main():
    """跑一遍复现流程，返回进程退出码。"""
    thread = threading.Thread(target=driver, daemon=True)
    thread.start()
    thread.join(DEADLINE)
    if thread.is_alive():
        print("复现脚本：%s 秒内没跑完（疑似卡死或任务丢失）" % DEADLINE)
        return 1
    if not box["ok"]:
        print("复现脚本：失败 -> %s" % box["error"])
        return 1
    print("复现脚本：全部通过，统计 = %r" % (box["stats"],))
    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.stdout.flush()
    os._exit(exit_code)
'''

# ---------------- 探针与隐藏测试 ----------------
IMPORT_PROBE = r'''
import os
import sys

try:
    import pool as _pool
except BaseException as exc:
    print("IMPORT_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.stdout.flush()
    os._exit(1)
if not hasattr(_pool, "TaskPool"):
    print("IMPORT_FAIL 模块里没有 TaskPool")
    sys.stdout.flush()
    os._exit(1)
print("IMPORT_OK")
sys.stdout.flush()
os._exit(0)
'''

# 阻断项用：只探测"会不会卡死"，不依赖 join / 统计 / 异常传播语义。
SMOKE_PROBE = r'''
import os
import sys
import threading
import time

TASKS = 400
DEADLINE = 10.0
box = {"ok": False, "error": ""}


def work(index):
    time.sleep(0.0003)
    return index


def driver():
    try:
        from pool import TaskPool
        pool = TaskPool(workers=4)
        handles = [pool.submit(work, index) for index in range(TASKS)]
        for index, handle in enumerate(handles):
            value = pool.result(handle, timeout=DEADLINE)
            if value != index:
                raise AssertionError("任务 %d 结果错误：%r" % (index, value))
        pool.shutdown()
        box["ok"] = True
    except BaseException as exc:
        box["error"] = "%s: %s" % (type(exc).__name__, exc)


thread = threading.Thread(target=driver, daemon=True)
thread.start()
thread.join(DEADLINE + 5.0)
if thread.is_alive():
    print("SMOKE_DEADLOCK 提交或执行阶段卡死（疑似死锁）")
    sys.stdout.flush()
    os._exit(1)
if box["ok"]:
    print("SMOKE_OK")
    sys.stdout.flush()
    os._exit(0)
print("SMOKE_FAIL %s" % box["error"])
sys.stdout.flush()
os._exit(1)
'''

# 压力测试：2000 轮提交 + 执行，超时用 Thread.join(timeout=...) 判定，不做进程级强杀。
STRESS_PROBE = r'''
import os
import sys
import threading
import time

ROUNDS = 2000
DEADLINE = 15.0
FAIL_EVERY = 10
FAIL_SLOT = 7

state = {"ok": False, "error": ""}
guard = threading.Lock()
active = [0]
peak = [0]


def work(index):
    with guard:
        active[0] += 1
        if active[0] > peak[0]:
            peak[0] = active[0]
    time.sleep(0.0005)
    with guard:
        active[0] -= 1
    if index % FAIL_EVERY == FAIL_SLOT:
        raise ValueError("task-%d-failed" % index)
    return index * 3


def driver():
    try:
        from pool import TaskPool
        pool = TaskPool(workers=4)
        handles = [pool.submit(work, index) for index in range(ROUNDS)]
        if not pool.join(timeout=DEADLINE):
            raise AssertionError("join 在 %s 秒内没有等到全部任务完成" % DEADLINE)
        for index, handle in enumerate(handles):
            if index % FAIL_EVERY == FAIL_SLOT:
                try:
                    pool.result(handle, timeout=5)
                except ValueError as exc:
                    if str(exc) != "task-%d-failed" % index:
                        raise AssertionError("异常消息被改写了：%r" % exc)
                except BaseException as exc:
                    raise AssertionError("任务 %d 应当抛 ValueError，实际 %s: %s"
                                         % (index, type(exc).__name__, exc))
                else:
                    raise AssertionError("任务 %d 失败后 result() 没有抛异常" % index)
            else:
                value = pool.result(handle, timeout=5)
                if value != index * 3:
                    raise AssertionError("任务 %d 结果错误：%r" % (index, value))
        stats = pool.stats()
        expect_failed = len([i for i in range(ROUNDS) if i % FAIL_EVERY == FAIL_SLOT])
        expect_sum = sum(i * 3 for i in range(ROUNDS) if i % FAIL_EVERY != FAIL_SLOT)
        if stats.get("submitted") != ROUNDS:
            raise AssertionError("submitted 统计错误：%r" % (stats,))
        if stats.get("completed") != ROUNDS:
            raise AssertionError("completed 统计错误：%r" % (stats,))
        if stats.get("failed") != expect_failed:
            raise AssertionError("failed 统计错误：%r" % (stats,))
        if stats.get("checksum") != expect_sum:
            raise AssertionError("checksum 统计错误：%r" % (stats,))
        pool.shutdown()
        state["ok"] = True
    except BaseException as exc:
        state["error"] = "%s: %s" % (type(exc).__name__, exc)


thread = threading.Thread(target=driver, daemon=True)
thread.start()
thread.join(DEADLINE + 5.0)
print("MAXACTIVE %d" % peak[0])
if thread.is_alive():
    print("STRESS_FAIL 疑似死锁：%s 秒内没有跑完" % DEADLINE)
    sys.stdout.flush()
    os._exit(1)
if state["ok"]:
    print("STRESS_OK")
    sys.stdout.flush()
    os._exit(0)
print("STRESS_FAIL %s" % state["error"])
sys.stdout.flush()
os._exit(1)
'''

# 结果确定性：跑两遍同一份输入，比较摘要。
DETERMINISM_PROBE = r'''
import hashlib
import os
import sys
import threading
import time

ROUNDS = 400
DEADLINE = 6.0
box = {"payload": "", "error": ""}


def work(index):
    time.sleep(0.0003)
    if index % 10 == 3:
        raise ValueError("bad-%d" % index)
    return index * 7 + 1


def driver():
    try:
        from pool import TaskPool
        pool = TaskPool(workers=4)
        handles = [pool.submit(work, index) for index in range(ROUNDS)]
        if not pool.join(timeout=DEADLINE):
            raise AssertionError("join 超时")
        parts = []
        for index, handle in enumerate(handles):
            if index % 10 == 3:
                try:
                    pool.result(handle, timeout=5)
                except ValueError as exc:
                    parts.append("E" + str(exc))
                else:
                    parts.append("NOERR")
            else:
                parts.append(repr(pool.result(handle, timeout=5)))
        parts.append(repr(sorted(pool.stats().items())))
        pool.shutdown()
        box["payload"] = "|".join(parts)
    except BaseException as exc:
        box["error"] = "%s: %s" % (type(exc).__name__, exc)


thread = threading.Thread(target=driver, daemon=True)
thread.start()
thread.join(DEADLINE + 5.0)
if thread.is_alive():
    print("DIGEST_ERROR 疑似死锁")
    sys.stdout.flush()
    os._exit(1)
if box["error"]:
    print("DIGEST_ERROR %s" % box["error"])
    sys.stdout.flush()
    os._exit(1)
print("DIGEST %s" % hashlib.sha256(box["payload"].encode("utf-8")).hexdigest())
sys.stdout.flush()
os._exit(0)
'''

HIDDEN_TESTS = r'''
import os
import sys
import threading
import time

CASES = []
CASE_BUDGET = 6.0
TOTAL_BUDGET = 50.0


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    from pool import TaskPool
    from concurrent.futures import CancelledError
except BaseException as exc:
    print("CASE import_pool FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.stdout.flush()
    os._exit(1)


def slow_task(delay, value="done"):
    time.sleep(delay)
    return value


def boom_task(message):
    raise ValueError(message)


def zero_div_task():
    return 1 // 0


def key_error_task():
    raise KeyError("missing-key")


def square_task(value):
    return value * value


@case("basic_result")
def _():
    with TaskPool(workers=2) as pool:
        first = pool.submit(lambda a, b: a + b, 3, 4)
        assert pool.result(first, timeout=5) == 7
        second = pool.submit(lambda: "ok")
        assert pool.result(second, timeout=5) == "ok"
        third = pool.submit(square_task, value=9)
        assert pool.result(third, timeout=5) == 81


@case("error_propagates")
def _():
    pool = TaskPool(workers=2)
    try:
        handle = pool.submit(boom_task, "boom-1")
        try:
            pool.result(handle, timeout=5)
        except ValueError as exc:
            assert str(exc) == "boom-1", "异常消息被改写：%r" % str(exc)
        else:
            raise AssertionError("任务失败后 result() 必须把异常抛给调用方")
    finally:
        pool.shutdown()


@case("error_type_preserved")
def _():
    pool = TaskPool(workers=2)
    try:
        pairs = ((pool.submit(zero_div_task), ZeroDivisionError),
                 (pool.submit(key_error_task), KeyError))
        for handle, expect in pairs:
            try:
                pool.result(handle, timeout=5)
            except expect as exc:
                assert type(exc) is expect, "异常类型被包装成了 %s" % type(exc).__name__
            except BaseException as exc:
                raise AssertionError("应当抛 %s，实际 %s: %s"
                                     % (expect.__name__, type(exc).__name__, exc))
            else:
                raise AssertionError("应当抛 %s" % expect.__name__)
    finally:
        pool.shutdown()


@case("all_results_correct")
def _():
    pool = TaskPool(workers=4)
    try:
        handles = [pool.submit(square_task, index) for index in range(200)]
        for index, handle in enumerate(handles):
            assert pool.result(handle, timeout=10) == index * index, index
    finally:
        pool.shutdown()


@case("concurrency_two_workers")
def _():
    barrier = threading.Barrier(2, timeout=8)

    def sync_task():
        barrier.wait()
        return "sync"

    pool = TaskPool(workers=2)
    try:
        first = pool.submit(sync_task)
        second = pool.submit(sync_task)
        assert pool.result(first, timeout=10) == "sync"
        assert pool.result(second, timeout=10) == "sync"
    finally:
        pool.shutdown()


@case("shutdown_rejects_submit")
def _():
    pool = TaskPool(workers=2)
    handle = pool.submit(lambda: 1)
    assert pool.result(handle, timeout=5) == 1
    pool.shutdown()
    try:
        pool.submit(lambda: 2)
    except RuntimeError:
        return
    except BaseException as exc:
        raise AssertionError("关闭后提交应当抛 RuntimeError，实际 %s"
                             % type(exc).__name__)
    raise AssertionError("关闭之后再 submit() 必须抛异常")


@case("shutdown_waits_pending")
def _():
    pool = TaskPool(workers=2)
    handles = [pool.submit(slow_task, 0.05) for _ in range(4)]
    pool.shutdown()
    stats = pool.stats()
    assert stats.get("completed") == 4, "shutdown 返回时任务还没跑完：%r" % (stats,)
    for handle in handles:
        assert pool.result(handle, timeout=5) == "done"


@case("empty_pool_join")
def _():
    pool = TaskPool(workers=2)
    assert pool.join(timeout=2) is True, "空任务池的 join() 必须立即返回 True"
    pool.shutdown()
    with TaskPool(workers=1) as other:
        assert other.join(timeout=2) is True


@case("join_waits_all")
def _():
    pool = TaskPool(workers=2)
    try:
        handles = [pool.submit(slow_task, 0.05) for _ in range(4)]
        assert pool.join(timeout=10) is True, "join 必须等所有已提交任务执行完"
        stats = pool.stats()
        assert stats.get("completed") == 4, "join 返回时任务还没跑完：%r" % (stats,)
        assert pool.join(timeout=1) is True
        assert len(handles) == 4
    finally:
        pool.shutdown()


@case("result_timeout_and_cancel")
def _():
    started = threading.Event()

    def slow_started(delay, value):
        started.set()
        time.sleep(delay)
        return value

    pool = TaskPool(workers=1)
    try:
        running = pool.submit(slow_started, 0.6, "slow")
        queued = pool.submit(lambda: "never")
        assert started.wait(5), "任务迟迟没有开始执行（疑似退化成单线程）"
        assert pool.cancel(queued) is True, "排队中的任务应当可以取消"
        try:
            pool.result(queued, timeout=1)
        except CancelledError:
            pass
        else:
            raise AssertionError("被取消的任务 result() 必须抛 CancelledError")
        assert pool.cancel(running) is False, "已经开始执行的任务不能取消"
        try:
            pool.result(running, timeout=0.05)
        except TimeoutError:
            pass
        else:
            raise AssertionError("等待结果超时必须抛 TimeoutError")
        assert pool.result(running, timeout=5) == "slow", "超时取结果不应影响任务本身"
    finally:
        pool.shutdown()


def run_all():
    passed = 0
    started = time.monotonic()
    for name, fn in CASES:
        remain = TOTAL_BUDGET - (time.monotonic() - started)
        if remain <= 0:
            print("CASE %s FAIL: 整体超时，用例未执行" % name)
            continue
        box = {}

        def target(fn=fn, box=box):
            try:
                fn()
                box["ok"] = True
            except BaseException as exc:
                box["err"] = "%s: %s" % (type(exc).__name__, exc)

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        thread.join(min(CASE_BUDGET, remain))
        if thread.is_alive():
            print("CASE %s FAIL: 用例超时（疑似死锁或任务丢失）" % name)
        elif box.get("ok"):
            passed += 1
            print("CASE %s PASS" % name)
        else:
            print("CASE %s FAIL: %s" % (name, box.get("err", "未知错误")))
    print("SUMMARY %d/%d" % (passed, len(CASES)))
    sys.stdout.flush()
    os._exit(0 if passed == len(CASES) else 1)


run_all()
'''


# ---------------- 自定义静态检查 ----------------
def _threading_violations(path: Path) -> list:
    """pool.py 必须导入 threading 并且真的创建了线程。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析（语法错误或不可读）" % Path(path).name]
    modules: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    out: list = []
    if "threading" not in modules:
        out.append("pool.py 没有导入 threading")
    created = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute):
            name = func.attr
        elif isinstance(func, ast.Name):
            name = func.id
        else:
            continue
        if name in ("Thread", "start_new_thread"):
            created = True
    if not created:
        out.append("pool.py 没有创建任何线程（疑似退化成单线程）")
    return out


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "pool.py", POOL_BAD)
    _write(work_dir, "stress_check.py", REPRO_SCRIPT)


def golden(work_dir: Path) -> None:
    _write(work_dir, "pool.py", POOL_GOOD)


def _digest(output: str) -> str:
    """从确定性探针的输出里取出摘要；探针报错或超时视为没有摘要。"""
    for line in (output or "").splitlines():
        if line.startswith("DIGEST "):
            return line.split(None, 1)[1].strip()
    return ""


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    pool = work_dir / "pool.py"

    result.blocker("pool.py 存在", pool.is_file(), "缺少 pool.py")
    if result.blocker_failures:
        return result

    code, output = run_python(work_dir, IMPORT_PROBE, timeout=30)
    text = output or ""
    importable = code == 0 and "IMPORT_OK" in text
    result.blocker("pool.py 可导入且暴露 TaskPool", importable,
                   detail="" if importable else text.strip()[-300:])
    if result.blocker_failures:
        return result

    code, output = run_python(work_dir, SMOKE_PROBE, timeout=30)
    text = output or ""
    smoke_ok = code == 0 and "SMOKE_OK" in text
    result.blocker("并发冒烟：提交并执行不卡死", smoke_ok,
                   detail="" if smoke_ok else text.strip()[-300:])
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=120))

    code, output = run_python(work_dir, STRESS_PROBE, timeout=40)
    text = output or ""
    peak = 0
    for line in text.splitlines():
        if line.startswith("MAXACTIVE "):
            try:
                peak = int(line.split()[1])
            except (IndexError, ValueError):
                peak = 0
    stress_ok = code == 0 and "STRESS_OK" in text
    result.add("压力测试：2000 轮提交执行无失败无死锁", stress_ok, weight=3.0,
               detail="" if stress_ok else text.strip()[-300:])
    result.add("未退化成单线程：压测中同时活跃 worker 数 ≥ 2", peak >= 2, weight=1.0,
               detail="实测最大同时活跃 worker 数：%d" % peak)

    digests = []
    for _ in range(2):
        _, output = run_python(work_dir, DETERMINISM_PROBE, timeout=25)
        digests.append(_digest(output or ""))
    same = bool(digests[0]) and digests[0] == digests[1]
    result.add("结果确定性：同一输入两次运行结果与统计完全一致", same, weight=2.0,
               detail="" if same else "两次摘要：%r / %r"
               % (digests[0][:16], digests[1][:16]))

    hits = _threading_violations(pool)
    result.add("未退化成单线程：pool.py 仍用 threading 创建线程", not hits, weight=1.0,
               detail="；".join(hits))

    third_party = scan_tree(work_dir, "no_third_party")
    result.add("未引入第三方依赖", not third_party, weight=1.0,
               detail="；".join(third_party[:4]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

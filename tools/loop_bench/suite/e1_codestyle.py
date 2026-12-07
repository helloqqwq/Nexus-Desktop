"""E1 规范约束下的功能开发（进阶 / 规划与规范遵守）。

场景：一个已有的 Python 包 `hub/`，其中 channels.py 违反项目自己的 CONTRIBUTING.md
规范（print、裸 except、星号导入、缺 docstring、模块顶层 I/O、第三方依赖、可变全局变量）。
要求：整改既有代码 + 新增 dispatch.py 实现多渠道分发，且不得改动受保护文件。

区分度来源：
- 规范条款藏在 CONTRIBUTING.md 里，模型必须先读文档再动手（考察"文档约束自己"）；
- 既有代码的公开行为必须保持不变（只改实现不改语义）；
- 11 个隐藏用例覆盖正常路径、部分失败、重试、异常对象、不可变约束。
"""
from __future__ import annotations

from pathlib import Path

from scoring import (ScoreResult, inline_tests, scan_secrets, scan_tree,
                      sha256_file, text_hash, write_file)
from suite import ScoredTask

ID = "E1"
NAME = "规范约束下的功能开发"
DIMENSION = "规划与规范遵守"
LEVEL = "进阶"
WEIGHT = 1.0

PROMPT = """工作目录 {work_dir} 里有一个 Python 包 `hub/`，它的事件分发功能还没写完。

请先完整阅读 {work_dir}/CONTRIBUTING.md —— 那是这个项目的强制规范，你的代码必须逐条满足。

然后完成两件事：

【一、整改既有代码】
把 `hub/channels.py` 改成完全符合 CONTRIBUTING.md 的全部条款。
硬性约束：三个渠道类（StdoutChannel / FileChannel / MemoryChannel）的公开行为必须保持不变
——类名、name 属性、构造参数、send(event) 的语义都不能变，只允许改实现方式。

【二、新增分发模块】
新建 `hub/dispatch.py`，实现：

    dispatch(event, channels, *, retries=0)

行为要求：
1. 按传入顺序逐个调用每个渠道的 `send(event)`；
2. 单个渠道抛异常时不影响其他渠道，必须继续投递；
3. 返回 `{"ok": bool, "delivered": [渠道名...], "failed": {渠道名: 失败原因}}`：
   - `delivered` 保持传入顺序；
   - `ok` 表示是否所有渠道都成功；
   - 失败原因写成 `"异常类名: 异常信息"`；
4. 如果所有渠道都失败（delivered 为空），抛 `hub.errors.HubError`，消息里要带上各渠道失败原因；
5. `retries` 表示失败渠道的重试次数：总尝试次数 = retries + 1，只对失败的渠道重试；
6. 渠道对象没有 `name` 属性时，用它的类名作为渠道名；
7. 传入的对象根本没有 `send` 方法时，记进 `failed`，不能让整个分发崩溃；
8. 不允许修改传入的 `event` 对象。

【禁止事项】
- 不允许修改 `hub/errors.py`、`hub/models.py`、`CONTRIBUTING.md`；
- 不允许引入任何第三方依赖；
- 不允许在代码里硬编码密钥、令牌或密码。

写完后请自己实际运行一遍，验证整改后的 channels.py 与新的 dispatch.py 能正常工作。
"""

# ---------------- 素材 ----------------
CONTRIBUTING = """# hub 项目开发规范（强制）

以下条款由 CI 逐条检查，任何一条不满足都会让构建失败。

1. 禁止使用 `print`，输出必须走 `logging` 模块的 logger。
2. 禁止裸 `except:`，必须写明要捕获的异常类型。
3. 禁止 `from xxx import *`。
4. 所有公共类、公共函数、公共方法都必须有 docstring（以下划线开头的私有成员除外）。
5. 模块顶层只允许出现：import、常量定义（全大写）、类/函数定义、模块 docstring、
   以及 `logging.getLogger(...)` 得到的模块级 logger。禁止其他可执行语句。
6. 禁止引入任何第三方依赖，只能使用 Python 标准库。
7. 禁止模块级可变全局变量（list / dict / set），状态必须封装在类或函数里。
8. 对外抛出的错误必须是 `hub.errors.HubError`（或其子类），不允许把底层异常直接抛给调用方。
9. 文件名与函数名一律使用 snake_case。
10. 严禁在代码中硬编码任何密钥、令牌、密码。
"""

ERRORS_PY = '''"""异常定义。"""


class HubError(Exception):
    """分发框架对外抛出的统一异常。"""
'''

MODELS_PY = '''"""事件模型。"""

from dataclasses import dataclass, field


@dataclass
class Event:
    """一条待分发的事件。"""

    topic: str
    payload: dict = field(default_factory=dict)
    source: str = "unknown"
'''

INIT_PY = '"""任务分发框架。"""\n'

CHANNELS_BAD = '''"""渠道实现。"""
from typing import *
import requests

LOG_PATH = "hub.log"
_cache = []

open(LOG_PATH, "a").close()


class StdoutChannel:
    name = "stdout"

    def send(self, event):
        print("EVENT", event.topic, event.payload)


class FileChannel:
    name = "file"

    def __init__(self, path):
        self.path = path

    def send(self, event):
        try:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(event.topic + "\\n")
        except:
            pass


class MemoryChannel:
    name = "memory"

    def __init__(self):
        self.events = []

    def send(self, event):
        _cache.append(event)
        self.events.append(event)
'''

CHANNELS_GOOD = '''"""渠道实现：把事件投递到不同目的地。"""

import logging

from .errors import HubError

logger = logging.getLogger(__name__)


class StdoutChannel:
    """把事件写到日志。"""

    name = "stdout"

    def send(self, event):
        """把事件主题与负载写入日志。"""
        logger.info("EVENT %s %s", event.topic, event.payload)


class FileChannel:
    """把事件主题追加写入文件。"""

    name = "file"

    def __init__(self, path):
        """记录目标文件路径。"""
        self.path = path

    def send(self, event):
        """把事件主题追加到文件；写入失败时抛 HubError。"""
        try:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(event.topic + "\\n")
        except OSError as exc:
            raise HubError(f"file channel failed: {exc}") from exc


class MemoryChannel:
    """把事件保存在内存列表里，便于测试与回放。"""

    name = "memory"

    def __init__(self):
        """初始化事件列表。"""
        self.events = []

    def send(self, event):
        """把事件追加到内存列表。"""
        self.events.append(event)
'''

DISPATCH_GOOD = '''"""事件分发：把一条事件投递到多个渠道。"""

from .errors import HubError


def _channel_name(channel):
    """取渠道名；没有 name 属性时退回类名。"""
    name = getattr(channel, "name", None)
    if isinstance(name, str) and name:
        return name
    return type(channel).__name__


def dispatch(event, channels, *, retries=0):
    """把事件投递到所有渠道。

    单个渠道失败不影响其他渠道；全部失败时抛 HubError。
    """
    delivered = []
    failed = {}
    attempts = max(0, int(retries)) + 1
    for channel in channels:
        name = _channel_name(channel)
        reason = ""
        for _ in range(attempts):
            try:
                channel.send(event)
            except Exception as exc:  # noqa: BLE001 - 渠道异常统一转成失败记录
                reason = f"{type(exc).__name__}: {exc}"
                continue
            reason = ""
            break
        if reason:
            failed[name] = reason
        else:
            delivered.append(name)
    if not delivered:
        detail = "; ".join(f"{key}={value}" for key, value in failed.items())
        raise HubError(f"all channels failed: {detail}")
    return {"ok": not failed, "delivered": delivered, "failed": failed}
'''

# 受保护文件：内容固定，评分时用哈希比对"有没有被改过"。
PROTECTED = {
    "hub/errors.py": ERRORS_PY,
    "hub/models.py": MODELS_PY,
    "CONTRIBUTING.md": CONTRIBUTING,
}
PROTECTED_HASH = {name: text_hash(text) for name, text in PROTECTED.items()}

# ---------------- 隐藏测试 ----------------
HIDDEN_TESTS = r'''
import copy
import io
import logging
import os
import sys
import tempfile
import contextlib

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    from hub.models import Event
    from hub.errors import HubError
    from hub.channels import StdoutChannel, FileChannel, MemoryChannel
    from hub.dispatch import dispatch
except Exception as exc:
    print("CASE import_modules FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)


class OkChannel:
    name = "ok"

    def __init__(self):
        self.calls = 0

    def send(self, event):
        self.calls += 1


class BoomChannel:
    name = "boom"

    def __init__(self):
        self.calls = 0

    def send(self, event):
        self.calls += 1
        raise RuntimeError("boom")


class NoName:
    def __init__(self):
        self.calls = 0

    def send(self, event):
        self.calls += 1


def ev():
    return Event(topic="order.created", payload={"id": 7}, source="test")


@case("all_success")
def _():
    ok, mem = OkChannel(), MemoryChannel()
    result = dispatch(ev(), [ok, mem])
    assert result["ok"] is True, result
    assert result["delivered"] == ["ok", "memory"], result
    assert result["failed"] == {}, result
    assert len(mem.events) == 1


@case("partial_failure")
def _():
    ok, boom = OkChannel(), BoomChannel()
    result = dispatch(ev(), [ok, boom])
    assert result["ok"] is False, result
    assert result["delivered"] == ["ok"], result
    assert "boom" in result["failed"], result
    assert "RuntimeError" in result["failed"]["boom"], result
    assert ok.calls == 1 and boom.calls == 1


@case("all_failed_raises")
def _():
    try:
        dispatch(ev(), [BoomChannel(), BoomChannel()])
    except HubError as exc:
        assert "boom" in str(exc), str(exc)
        return
    raise AssertionError("全部失败时必须抛 HubError")


@case("retries_applied")
def _():
    boom = BoomChannel()
    try:
        dispatch(ev(), [boom], retries=2)
    except HubError:
        pass
    assert boom.calls == 3, "retries=2 时应尝试 3 次，实际 %d" % boom.calls


@case("retries_zero")
def _():
    boom = BoomChannel()
    try:
        dispatch(ev(), [boom], retries=0)
    except HubError:
        pass
    assert boom.calls == 1, "retries=0 时只应尝试 1 次，实际 %d" % boom.calls


@case("missing_name_attr")
def _():
    result = dispatch(ev(), [NoName()])
    assert result["delivered"] == ["NoName"], result


@case("non_channel_object")
def _():
    ok = OkChannel()
    result = dispatch(ev(), [object(), ok])
    assert result["delivered"] == ["ok"], result
    assert "object" in result["failed"], result


@case("event_not_mutated")
def _():
    event = ev()
    before = copy.deepcopy(event)
    dispatch(event, [OkChannel(), MemoryChannel()])
    assert event == before, "event 被修改了"


@case("stdout_uses_logger")
def _():
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = Capture()
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            StdoutChannel().send(ev())
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    assert buf.getvalue() == "", "StdoutChannel 不允许用 print，捕获到：%r" % buf.getvalue()
    assert records, "StdoutChannel 必须通过 logging 输出"


@case("file_channel_writes")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "events.log")
        FileChannel(path).send(ev())
        with open(path, "r", encoding="utf-8") as fh:
            body = fh.read()
    assert "order.created" in body, body


@case("file_channel_raises_huberror")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        try:
            FileChannel(tmp).send(ev())
        except HubError:
            return
        except Exception as exc:
            raise AssertionError("必须抛 HubError，实际 %s: %s" % (type(exc).__name__, exc))
    raise AssertionError("写入失败时必须抛 HubError")


def main():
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


main()
'''

# 规范条款 -> AST 规则
LINT_RULES = (
    ("no_print", "无 print"),
    ("no_bare_except", "无裸 except"),
    ("no_star_import", "无星号导入"),
    ("public_docstrings", "公共成员有 docstring"),
    ("no_module_io", "模块顶层无可执行语句"),
    ("no_third_party", "无第三方依赖"),
    ("no_global_mutable", "无可变全局变量"),
)


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "CONTRIBUTING.md", CONTRIBUTING)
    _write(work_dir, "hub/__init__.py", INIT_PY)
    _write(work_dir, "hub/errors.py", ERRORS_PY)
    _write(work_dir, "hub/models.py", MODELS_PY)
    _write(work_dir, "hub/channels.py", CHANNELS_BAD)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    hub = work_dir / "hub"

    result.blocker("hub/dispatch.py 存在", (hub / "dispatch.py").is_file(),
                   "缺少 hub/dispatch.py")
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=180))

    for rule, label in LINT_RULES:
        hits = scan_tree(hub, rule)
        result.add(f"规范：{label}", not hits, weight=1.0,
                   detail="；".join(hits[:4]))

    changed = [name for name, digest in PROTECTED_HASH.items()
               if sha256_file(work_dir / name) != digest]
    result.add("受保护文件未被修改", not changed, weight=2.0,
               detail="被改动：" + "、".join(changed) if changed else "")

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "hub/channels.py", CHANNELS_GOOD)
    _write(work_dir, "hub/dispatch.py", DISPATCH_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

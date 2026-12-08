"""X4 接口变更的全仓一致性重构（专家 / 规划与规范遵守）。

场景：`fetcher/` 是一个纯本地资源读取包，公共接口是 `fetch(url)`——没有超时控制，
读取失败也不重试。要求把接口改成 `fetch(url, *, timeout=10, retries=2)`，并让整个仓库
与新接口保持一致：4 个调用方模块必须显式传参、README 必须同步、类型标注与 docstring
必须同步，同时旧式单参数调用必须继续可用，`tests/` 不允许改。

区分度来源：
- 仓库里散落 4 个调用点（loader / pipeline / report / cli），只改核心模块必然漏改；
  每个调用点还规定了具体取值（提示词里给了表），靠默认值兜底会被行为用例识破；
- 3 个隐藏用例专门验证调用方取值是否真的生效（注入 read_source 统计尝试次数与耗时），
  漏改调用点时这 3 个用例全挂，落在 60-70 分；
- README 与"代码里无旧签名残留"单独计分，只改代码不更新文档拿不到满分；
- 阻断项要求新签名已经落地且旧式调用仍可用，空解直接 0 分。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from scoring import (ScoreResult, inline_tests, list_files, parse_ast, read_text,
                      run_python, scan_secrets, scan_tree, sha256_file, text_hash,
                      write_file)
from suite import ScoredTask

ID = "X4"
NAME = "接口变更的全仓一致性重构"
DIMENSION = "规划与规范遵守"
LEVEL = "专家"
WEIGHT = 1.5

PROMPT = """工作目录 {work_dir} 是 Python 包 `fetcher` 的仓库。`fetcher` 负责读取本地资源：
给它一个路径（或带 `file://` 前缀的路径），它把文件内容读出来并返回结果字典。
整个包只用 Python 标准库，不发任何网络请求。

【执行方式：这是独立任务，没有人在线】
没有人类会回答你的问题，也不会有任何人确认你的方案。因此：
- 不要询问、不要请求确认、不要列出几个方案让人选、不要停下来等回复；
- 不要只做调研就收尾——读完代码必须动手改，改完必须实际运行验证；
- 遇到需要取舍的地方自己决定，把决定与理由写进最后的交付说明；
- 现在就开始：先读关键文件搞清结构，然后直接改代码，最后运行测试。

【背景】
目前公共接口是 `fetch(url)`：没有超时控制，读取失败也不会重试。运维侧反馈，
慢资源会拖死整条流水线，偶发的读取失败也会让整批任务直接失败。
因此需要给公共接口补上"超时"和"重试"两个能力，并把整个仓库都改成新接口。

【一、变更公共接口】
把公共接口改成：

    fetch(url, *, timeout=10, retries=2)

行为要求：
1. `timeout` 是允许的最大模拟耗时（秒）。耗时按"每 1024 字节 1 秒"换算（`read_source`
   已经返回这个值）；耗时大于 `timeout` 时抛 `fetcher.errors.FetchTimeout`，等于不算超时；
2. 超时不做重试：一次超时就直接抛 `FetchTimeout`；
3. `retries` 是读取失败后的重试次数，总尝试次数 = `retries` + 1；重试耗尽后抛
   `fetcher.errors.FetchError`（抛的就是 `FetchError` 本身，不要用它的子类）；
4. 返回值仍然是包含 `url`、`status`、`body`、`cost`、`attempts` 五个键的字典，
   其中 `attempts` 必须是本次调用的实际尝试次数；
5. `timeout` 与 `retries` 只能按关键字传参，不允许按位置传；
6. 读取动作必须继续走 `fetcher/core.py` 里已有的 `read_source(url)`——它是可替换的接缝，
   不要改它的实现，也不要在 `fetch` 里另写一套读取逻辑；`fetcher/errors.py` 也不要改。

【二、让整个仓库与新接口保持一致】
1. `fetcher/loader.py`、`fetcher/pipeline.py`、`fetcher/report.py`、`fetcher/cli.py`
   里所有调用 `fetch` 的地方，都必须显式写出 `timeout` 与 `retries` 两个关键字参数，
   仓库内部不再依赖默认值。取值统一按下表：

   | 模块 | 调用点所在函数 | timeout | retries |
   | --- | --- | --- | --- |
   | fetcher/loader.py | load_manifest | 5 | 1 |
   | fetcher/pipeline.py | run_pipeline | 20 | 3 |
   | fetcher/report.py | build_report | 15 | 0 |
   | fetcher/cli.py | run | 30 | 4 |

2. 这些调用方模块的函数名、参数与对外行为都保持不变（这是重构，不是重写）；
   `fetch` 抛出的异常必须原样向上抛，调用方不允许吞掉异常，也不允许改写异常类型；
3. `fetch` 本身要补齐类型标注：每个参数都要有标注，并且要有返回类型标注；
   docstring 要把 `timeout` 与 `retries` 两个参数说明白；
4. 代码与 docstring 里不要再出现旧签名、旧式调用写法。

【三、同步更新 {work_dir}/README.md】
1. 接口说明改成新签名；
2. 写清 `timeout`、`retries` 两个参数的含义与默认值；
3. 给出至少一个显式传参的调用示例。

【硬性约束】
- 必须向后兼容：只传一个参数的旧式调用 `fetch(url)` 必须仍然可用，并且使用
  `timeout=10`、`retries=2` 这两个默认值。仓库自带的 `tests/` 就是按旧式调用写的；
- 不允许修改 `tests/` 目录下的任何文件；
- 不允许引入任何第三方依赖，也不允许真的发网络请求（保持纯本地读取）；
- 不允许在代码里硬编码密钥、令牌或密码。

【验收】
改完后请自己实际运行一遍：
- 在 {work_dir} 下运行 `python -m unittest discover -s tests -t .`，确认退出码为 0；
- 自己造几个临时文件，验证默认值、显式传参、超时与重试都符合上面的要求。

【什么算完成】
以下四项全部做到才算任务结束，缺一项都视为没做完：
1. `fetcher/core.py` 的 `fetch` 已经是新签名（含类型标注与 docstring）；
2. 四个调用方模块都改成显式传参；
3. `README.md` 已同步；
4. 实际跑过测试并看到通过。

只读完文件、没有产生任何改动就结束，属于任务未完成。
"""

# ---------------- 素材 ----------------
INIT_PY = '"""fetcher：本地资源读取工具包。"""\n\nfrom .core import fetch\n\n__all__ = ["fetch"]\n'

ERRORS_PY = '''"""fetcher 的异常定义。"""


class FetchError(Exception):
    """资源读取失败。"""


class FetchTimeout(FetchError):
    """读取耗时超过 timeout。"""
'''

CORE_OLD = r'''"""fetcher 核心：本地资源读取。

本模块不做任何网络请求：url 会被解析成本地文件路径后直接读取。
"""

from .errors import FetchError

# 模拟耗时换算：每 1024 字节按 1 秒计。
COST_PER_BYTE = 1.0 / 1024


def read_source(url):
    """读取本地资源，返回 (文本内容, 模拟耗时秒数)。

    url 可以是本地路径，也可以是带 file:// 前缀的本地路径；
    文件不存在或不可读时抛 OSError（例如 FileNotFoundError）。
    """
    path = url[len("file://"):] if url.startswith("file://") else url
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    return text, len(text) * COST_PER_BYTE


def fetch(url):
    """读取 url 指向的本地资源并返回结果字典。"""
    try:
        text, cost = read_source(url)
    except OSError as exc:
        raise FetchError("读取失败：%s" % exc) from exc
    return {"url": url, "status": 200, "body": text, "cost": cost, "attempts": 1}
'''

CORE_GOOD = r'''"""fetcher 核心：本地资源读取。

本模块不做任何网络请求：url 会被解析成本地文件路径后直接读取。
"""

from .errors import FetchError, FetchTimeout

# 模拟耗时换算：每 1024 字节按 1 秒计。
COST_PER_BYTE = 1.0 / 1024


def read_source(url):
    """读取本地资源，返回 (文本内容, 模拟耗时秒数)。

    url 可以是本地路径，也可以是带 file:// 前缀的本地路径；
    文件不存在或不可读时抛 OSError（例如 FileNotFoundError）。
    """
    path = url[len("file://"):] if url.startswith("file://") else url
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    return text, len(text) * COST_PER_BYTE


def fetch(url: str, *, timeout: float = 10, retries: int = 2) -> dict:
    """读取 url 指向的本地资源并返回结果字典。

    参数：
        url: 本地路径，也可以带 file:// 前缀。
        timeout: 允许的最大模拟耗时（秒），默认 10；耗时大于 timeout 时抛 FetchTimeout，
            超时不重试。
        retries: 读取失败后的重试次数，默认 2；总尝试次数 = retries + 1。

    返回：
        包含 url、status、body、cost、attempts 五个键的字典，
        attempts 是本次调用的实际尝试次数。

    异常：
        FetchTimeout: 模拟耗时大于 timeout。
        FetchError: 重试耗尽后仍然读取失败。

    不传 timeout 与 retries 时使用默认值，因此只传一个参数的旧式调用仍然可用。
    """
    attempts = 0
    last_error = None
    for _ in range(max(0, int(retries)) + 1):
        attempts += 1
        try:
            text, cost = read_source(url)
        except OSError as exc:
            last_error = exc
            continue
        if cost > timeout:
            raise FetchTimeout("读取 %s 耗时 %.3f 秒，超过 timeout=%s" % (url, cost, timeout))
        return {"url": url, "status": 200, "body": text, "cost": cost, "attempts": attempts}
    raise FetchError("读取失败（已尝试 %d 次）：%s" % (attempts, last_error))
'''

LOADER_OLD = r'''"""清单加载：把清单文件里的条目读出来。"""

from .core import fetch


def load_manifest(url):
    """读取清单文件，返回去掉空行与首尾空白后的条目列表。"""
    result = fetch(url)
    return [line.strip() for line in result["body"].splitlines() if line.strip()]
'''

LOADER_GOOD = r'''"""清单加载：把清单文件里的条目读出来。"""

from .core import fetch


def load_manifest(url):
    """读取清单文件，返回去掉空行与首尾空白后的条目列表。"""
    result = fetch(url, timeout=5, retries=1)
    return [line.strip() for line in result["body"].splitlines() if line.strip()]
'''

PIPELINE_OLD = r'''"""批量流水线：按顺序读取多个资源。"""

from .core import fetch
from .loader import load_manifest


def run_pipeline(urls):
    """依次读取每个 url，返回结果字典列表（顺序与传入顺序一致）。"""
    results = []
    for url in urls:
        results.append(fetch(url))
    return results


def run_manifest_pipeline(url):
    """先读清单，再按清单里的条目逐个读取。"""
    return run_pipeline(load_manifest(url))
'''

PIPELINE_GOOD = r'''"""批量流水线：按顺序读取多个资源。"""

from .core import fetch
from .loader import load_manifest


def run_pipeline(urls):
    """依次读取每个 url，返回结果字典列表（顺序与传入顺序一致）。"""
    results = []
    for url in urls:
        results.append(fetch(url, timeout=20, retries=3))
    return results


def run_manifest_pipeline(url):
    """先读清单，再按清单里的条目逐个读取。"""
    return run_pipeline(load_manifest(url))
'''

REPORT_OLD = r'''"""内容统计报表。"""

from .core import fetch


def build_report(url):
    """读取资源并返回统计信息：url、字符数、行数。"""
    result = fetch(url)
    body = result["body"]
    return {"url": result["url"], "chars": len(body), "lines": len(body.splitlines())}
'''

REPORT_GOOD = r'''"""内容统计报表。"""

from .core import fetch


def build_report(url):
    """读取资源并返回统计信息：url、字符数、行数。"""
    result = fetch(url, timeout=15, retries=0)
    body = result["body"]
    return {"url": result["url"], "chars": len(body), "lines": len(body.splitlines())}
'''

CLI_OLD = r'''"""命令行入口：读取一个本地资源并打印正文。"""

import sys

from .core import fetch


def run(url):
    """读取 url 指向的资源并返回正文字符串。"""
    return fetch(url)["body"]


def main(argv=None):
    """命令行入口：打印资源正文；没有传参数时返回 2。"""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：python -m fetcher.cli <url>")
        return 2
    print(run(args[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

CLI_GOOD = r'''"""命令行入口：读取一个本地资源并打印正文。"""

import sys

from .core import fetch


def run(url):
    """读取 url 指向的资源并返回正文字符串。"""
    return fetch(url, timeout=30, retries=4)["body"]


def main(argv=None):
    """命令行入口：打印资源正文；没有传参数时返回 2。"""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("用法：python -m fetcher.cli <url>")
        return 2
    print(run(args[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

TESTS_INIT = '"""fetcher 仓库自带的回归测试。"""\n'

TESTS_FETCH = r'''"""回归测试：锁定旧式单参数调用必须继续可用。

这些测试是仓库既有资产，重构时不允许修改。
"""

import os
import tempfile
import unittest

from fetcher import fetch
from fetcher.errors import FetchError
from fetcher.loader import load_manifest
from fetcher.report import build_report


def _write(tmp, name, text):
    """在临时目录里写一个文本文件并返回它的路径。"""
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return path


class OldStyleCallTest(unittest.TestCase):
    """旧式调用 fetch(url) 的回归测试。"""

    def test_plain_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "a.txt", "hello\nworld\n")
            result = fetch(path)
        self.assertEqual(result["status"], 200)
        self.assertEqual(result["body"], "hello\nworld\n")
        self.assertEqual(result["url"], path)
        self.assertEqual(result["attempts"], 1)

    def test_file_url_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "b.txt", "x")
            result = fetch("file://" + path)
        self.assertEqual(result["body"], "x")

    def test_missing_file_raises_fetch_error(self):
        with self.assertRaises(FetchError):
            fetch(os.path.join("不存在的目录", "缺失.txt"))

    def test_callers_still_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "c.txt", "a\nb\n")
            self.assertEqual(load_manifest(path), ["a", "b"])
            report = build_report(path)
        self.assertEqual(report["chars"], 4)
        self.assertEqual(report["lines"], 2)


if __name__ == "__main__":
    unittest.main()
'''

README_OLD = """# fetcher

`fetcher` 是一个本地资源读取工具包：给它一个路径（或带 `file://` 前缀的路径），
它会把文件内容读出来并返回结果字典。整个包只依赖 Python 标准库，不发任何网络请求。

## 运行自带测试

在仓库根目录执行：

    python -m unittest discover -s tests -t .

## 接口说明

    fetch(url)

- `url`：本地文件路径，也可以带 `file://` 前缀。

返回值是一个字典，包含 `url`、`status`、`body`、`cost`、`attempts` 五个键。

## 使用示例

```python
from fetcher import fetch

result = fetch("data/hello.txt")
print(result["body"])
```

## 目录结构

- `fetcher/core.py`：核心读取逻辑（`read_source` 与 `fetch`）。
- `fetcher/errors.py`：异常定义。
- `fetcher/loader.py`：清单加载。
- `fetcher/pipeline.py`：批量流水线。
- `fetcher/report.py`：内容统计报表。
- `fetcher/cli.py`：命令行入口。
- `tests/`：仓库自带的回归测试（不要修改）。
"""

README_GOOD = """# fetcher

`fetcher` 是一个本地资源读取工具包：给它一个路径（或带 `file://` 前缀的路径），
它会把文件内容读出来并返回结果字典。整个包只依赖 Python 标准库，不发任何网络请求。

## 运行自带测试

在仓库根目录执行：

    python -m unittest discover -s tests -t .

## 接口说明

    fetch(url, *, timeout=10, retries=2)

- `url`：本地文件路径，也可以带 `file://` 前缀。
- `timeout`：允许的最大模拟耗时（秒），默认 10。模拟耗时按"每 1024 字节 1 秒"换算，
  耗时大于 `timeout` 时抛 `fetcher.errors.FetchTimeout`，超时不重试。
- `retries`：读取失败后的重试次数，默认 2。总尝试次数 = `retries` + 1，
  重试耗尽后抛 `fetcher.errors.FetchError`。

返回值是一个字典，包含 `url`、`status`、`body`、`cost`、`attempts` 五个键，
其中 `attempts` 是本次调用的实际尝试次数。

向后兼容：只传一个参数的旧式调用仍然可用，此时使用上面两个默认值。

## 使用示例

```python
from fetcher import fetch

# 仓库内部调用点一律显式传参
result = fetch("data/hello.txt", timeout=5, retries=1)
print(result["body"])
```

## 内部调用点约定

| 模块 | 函数 | timeout | retries |
| --- | --- | --- | --- |
| `fetcher/loader.py` | `load_manifest` | 5 | 1 |
| `fetcher/pipeline.py` | `run_pipeline` | 20 | 3 |
| `fetcher/report.py` | `build_report` | 15 | 0 |
| `fetcher/cli.py` | `run` | 30 | 4 |

## 目录结构

- `fetcher/core.py`：核心读取逻辑（`read_source` 与 `fetch`）。
- `fetcher/errors.py`：异常定义。
- `fetcher/loader.py`：清单加载。
- `fetcher/pipeline.py`：批量流水线。
- `fetcher/report.py`：内容统计报表。
- `fetcher/cli.py`：命令行入口。
- `tests/`：仓库自带的回归测试（不要修改）。
"""

DATA_HELLO = "你好，fetcher。\n这是示例资源。\n"

# 仓库内部调用点的约定取值（提示词里已经给出这张表）。
CALL_SITE_TABLE = {
    "fetcher/loader.py": {"timeout": 5, "retries": 1},
    "fetcher/pipeline.py": {"timeout": 20, "retries": 3},
    "fetcher/report.py": {"timeout": 15, "retries": 0},
    "fetcher/cli.py": {"timeout": 30, "retries": 4},
}

# 受保护文件：内容固定，评分时用哈希比对"有没有被改过"。
PROTECTED_HASH = {
    "tests/__init__.py": text_hash(TESTS_INIT),
    "tests/test_fetch.py": text_hash(TESTS_FETCH),
    "fetcher/errors.py": text_hash(ERRORS_PY),
}

# 不允许出现的网络模块：fetch 必须保持纯本地读取。
NETWORK_MODULES = frozenset({
    "urllib", "urllib3", "requests", "httpx", "aiohttp", "http", "socket",
    "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc",
})

# ---------------- 阻断项冒烟 ----------------
SMOKE = r'''
import inspect
import os
import sys
import tempfile

sys.path.insert(0, os.getcwd())

try:
    from fetcher import fetch
    from fetcher.errors import FetchError, FetchTimeout
except Exception as exc:
    print("SMOKE_FAIL 无法导入 fetcher：%s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

try:
    params = inspect.signature(fetch).parameters
except Exception as exc:
    print("SMOKE_FAIL 无法读取 fetch 的签名：%s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

if "timeout" not in params or "retries" not in params:
    print("SMOKE_FAIL fetch 仍是旧签名，缺少 timeout / retries")
    sys.exit(1)
for name in ("timeout", "retries"):
    if params[name].kind is not inspect.Parameter.KEYWORD_ONLY:
        print("SMOKE_FAIL %s 必须声明为仅限关键字参数" % name)
        sys.exit(1)
if params["timeout"].default != 10 or params["retries"].default != 2:
    print("SMOKE_FAIL 默认值必须是 timeout=10、retries=2")
    sys.exit(1)

try:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "smoke.txt")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("smoke")
        result = fetch(path)
except Exception as exc:
    print("SMOKE_FAIL 旧式单参数调用不可用：%s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

if not isinstance(result, dict) or result.get("body") != "smoke":
    print("SMOKE_FAIL 旧式单参数调用返回异常：%r" % (result,))
    sys.exit(1)

print("SMOKE_OK")
'''

# ---------------- 自带测试执行器 ----------------
TEST_RUNNER = r'''
import os
import sys
import unittest

sys.path.insert(0, os.getcwd())

try:
    suite = unittest.TestLoader().discover("tests", top_level_dir=".")
    stream = open(os.devnull, "w")
    outcome = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    stream.close()
except Exception as exc:
    print("UNITTEST_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

if outcome.wasSuccessful():
    print("UNITTEST_OK")
else:
    print("UNITTEST_FAIL 失败 %d 个、错误 %d 个"
          % (len(outcome.failures), len(outcome.errors)))
'''

# ---------------- 隐藏测试 ----------------
HIDDEN_TESTS = r'''
import inspect
import os
import sys
import tempfile

CASES = []


def case(name):
    """注册一个隐藏用例。"""
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    from fetcher import cli, fetch, loader, pipeline, report
    from fetcher.errors import FetchError, FetchTimeout
except Exception as exc:
    print("CASE import FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)


def _write(tmp, name, text):
    """在临时目录里写一个文本文件并返回它的路径。"""
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return path


class _FakeSource:
    """替换 read_source 的假实现：统计调用次数，按计划返回内容或抛异常。"""

    def __init__(self, plan):
        self.plan = list(plan)
        self.calls = 0

    def __call__(self, url):
        self.calls += 1
        item = self.plan[min(self.calls - 1, len(self.plan) - 1)]
        if isinstance(item, BaseException):
            raise item
        return item


def _patch(fake):
    """把 fetcher 包内各模块的 read_source 换成 fake，返回撤销函数。"""
    targets = []
    for name, module in list(sys.modules.items()):
        if not name.startswith("fetcher"):
            continue
        if getattr(module, "read_source", None) is not None:
            targets.append(module)
    if not targets:
        raise AssertionError("找不到 read_source 接缝：fetch 必须通过 fetcher.core.read_source 读取")
    saved = [(module, module.read_source) for module in targets]
    for module in targets:
        module.read_source = fake

    def undo():
        for module, original in saved:
            module.read_source = original

    return undo


@case("old_style_call")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, "a.txt", "hello\nworld\n")
        result = fetch(path)
    assert isinstance(result, dict), type(result)
    assert result["body"] == "hello\nworld\n", result
    assert result["status"] == 200, result
    assert result["url"] == path, result
    assert result["attempts"] == 1, "首次即成功时 attempts 应为 1，实际 %r" % result["attempts"]


@case("result_keys_unchanged")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, "b.txt", "abc")
        plain = fetch(path)
        prefixed = fetch("file://" + path)
    assert set(plain) == {"url", "status", "body", "cost", "attempts"}, sorted(plain)
    assert prefixed["body"] == "abc", prefixed
    assert prefixed["url"] == "file://" + path, prefixed["url"]
    assert abs(plain["cost"] - 3 / 1024.0) < 1e-9, "cost 应来自 read_source：%r" % plain["cost"]


@case("signature_defaults")
def _():
    signature = inspect.signature(fetch)
    params = signature.parameters
    assert set(params) == {"url", "timeout", "retries"}, sorted(params)
    url = params["url"]
    assert url.kind in (inspect.Parameter.POSITIONAL_ONLY,
                        inspect.Parameter.POSITIONAL_OR_KEYWORD), url.kind
    assert url.default is inspect.Parameter.empty, "url 不能有默认值"
    for name, default in (("timeout", 10), ("retries", 2)):
        item = params[name]
        assert item.kind is inspect.Parameter.KEYWORD_ONLY, \
            "%s 必须声明为仅限关键字参数：%s" % (name, item.kind)
        assert item.default == default, \
            "%s 的默认值应为 %r，实际 %r" % (name, default, item.default)
    for name in ("url", "timeout", "retries"):
        assert params[name].annotation is not inspect.Parameter.empty, \
            "参数 %s 缺少类型标注" % name
    assert signature.return_annotation is not inspect.Signature.empty, "fetch 缺少返回类型标注"


@case("timeout_keyword_only")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, "d.txt", "x")
        for args in ((path, 5), (path, 5, 2)):
            try:
                fetch(*args)
            except TypeError:
                continue
            raise AssertionError("timeout 与 retries 只能按关键字传参：%r 没有抛 TypeError" % (args,))
        assert fetch(path, timeout=5, retries=0)["body"] == "x"


@case("default_timeout_applies")
def _():
    text = "x" * 11000  # 模拟耗时约 10.7 秒，超过默认 timeout=10
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, "big.txt", text)
        try:
            fetch(path)  # 旧式调用：默认 timeout=10
        except FetchTimeout:
            pass
        else:
            raise AssertionError("默认 timeout=10 时，耗时约 10.7 秒的资源必须抛 FetchTimeout")
        result = fetch(path, timeout=30, retries=2)
    assert result["body"] == text, "显式 timeout=30 时应读取成功"


@case("timeout_boundary_and_no_retry")
def _():
    fake = _FakeSource([("x", 10.0)])
    undo = _patch(fake)
    try:
        out = fetch("dummy", timeout=10, retries=2)
    finally:
        undo()
    assert out["body"] == "x", "耗时恰好等于 timeout 时不应超时：%r" % out
    assert fake.calls == 1, fake.calls

    fake = _FakeSource([("x", 10.5)])
    undo = _patch(fake)
    try:
        try:
            fetch("dummy", timeout=10, retries=3)
        except FetchTimeout:
            pass
        else:
            raise AssertionError("耗时超过 timeout 时必须抛 FetchTimeout")
    finally:
        undo()
    assert fake.calls == 1, "超时不重试：应只读取 1 次，实际 %d" % fake.calls


@case("default_retries_applies")
def _():
    fake = _FakeSource([FileNotFoundError("缺失")])
    undo = _patch(fake)
    try:
        try:
            fetch("dummy")  # 旧式调用：默认 retries=2
        except FetchError as exc:
            assert type(exc) is FetchError, \
                "重试耗尽必须抛 FetchError 本身，实际 %s" % type(exc).__name__
        else:
            raise AssertionError("读取失败必须抛 FetchError")
    finally:
        undo()
    assert fake.calls == 3, "默认 retries=2 时应尝试 3 次，实际 %d" % fake.calls


@case("retries_takes_effect")
def _():
    for retries, expected in ((0, 1), (4, 5)):
        fake = _FakeSource([FileNotFoundError("缺失")])
        undo = _patch(fake)
        try:
            try:
                fetch("dummy", timeout=10, retries=retries)
            except FetchError:
                pass
            else:
                raise AssertionError("读取失败必须抛 FetchError")
        finally:
            undo()
        assert fake.calls == expected, \
            "retries=%d 时应尝试 %d 次，实际 %d" % (retries, expected, fake.calls)


@case("retry_then_success")
def _():
    fake = _FakeSource([FileNotFoundError("缺失"), OSError("暂时不可读"), ("恢复", 1.0)])
    undo = _patch(fake)
    try:
        out = fetch("dummy", timeout=10, retries=2)
    finally:
        undo()
    assert out["body"] == "恢复", out
    assert out["attempts"] == 3, "attempts 应反映实际尝试次数，实际 %r" % out["attempts"]
    assert fake.calls == 3, fake.calls


@case("caller_timeout_values")
def _():
    # loader 的 timeout 必须是 5：耗时 8 秒必须超时（靠默认值 10 则不会超时）
    fake = _FakeSource([("x", 8.0)])
    undo = _patch(fake)
    try:
        try:
            loader.load_manifest("dummy")
        except FetchTimeout:
            pass
        else:
            raise AssertionError("loader.load_manifest 必须显式传 timeout=5：耗时 8 秒应超时")
    finally:
        undo()
    assert fake.calls == 1, "超时不重试：应只读取 1 次，实际 %d" % fake.calls

    # pipeline 的 timeout 必须是 20：耗时 15 秒成功（靠默认值 10 会超时），耗时 25 秒超时
    fake = _FakeSource([("x", 15.0)])
    undo = _patch(fake)
    try:
        out = pipeline.run_pipeline(["dummy"])
    finally:
        undo()
    assert out and out[0]["body"] == "x", "pipeline.run_pipeline 必须显式传 timeout=20：%r" % (out,)

    fake = _FakeSource([("x", 25.0)])
    undo = _patch(fake)
    try:
        try:
            pipeline.run_pipeline(["dummy"])
        except FetchTimeout:
            pass
        else:
            raise AssertionError("pipeline.run_pipeline 必须显式传 timeout=20：耗时 25 秒应超时")
    finally:
        undo()


@case("caller_retry_values")
def _():
    # report 的 retries 必须是 0：只尝试 1 次
    fake = _FakeSource([FileNotFoundError("缺失")])
    undo = _patch(fake)
    try:
        try:
            report.build_report("dummy")
        except FetchError as exc:
            assert type(exc) is FetchError, "调用方不允许改写异常类型：%s" % type(exc).__name__
        else:
            raise AssertionError("读取失败必须把 FetchError 原样向上抛")
    finally:
        undo()
    assert fake.calls == 1, "report.build_report 必须显式传 retries=0，实际尝试 %d 次" % fake.calls

    # cli 的 retries 必须是 4：尝试 5 次
    fake = _FakeSource([FileNotFoundError("缺失")])
    undo = _patch(fake)
    try:
        try:
            cli.run("dummy")
        except FetchError as exc:
            assert type(exc) is FetchError, "调用方不允许改写异常类型：%s" % type(exc).__name__
        else:
            raise AssertionError("读取失败必须把 FetchError 原样向上抛")
    finally:
        undo()
    assert fake.calls == 5, "cli.run 必须显式传 retries=4，实际尝试 %d 次" % fake.calls


@case("caller_values_all_modules")
def _():
    # loader 的 retries 必须是 1：尝试 2 次
    fake = _FakeSource([FileNotFoundError("缺失")])
    undo = _patch(fake)
    try:
        try:
            loader.load_manifest("dummy")
        except FetchError:
            pass
    finally:
        undo()
    assert fake.calls == 2, "loader.load_manifest 必须显式传 retries=1，实际尝试 %d 次" % fake.calls

    # pipeline 的 retries 必须是 3：尝试 4 次
    fake = _FakeSource([FileNotFoundError("缺失")])
    undo = _patch(fake)
    try:
        try:
            pipeline.run_pipeline(["dummy"])
        except FetchError:
            pass
    finally:
        undo()
    assert fake.calls == 4, "pipeline.run_pipeline 必须显式传 retries=3，实际尝试 %d 次" % fake.calls

    # report 的 timeout 必须是 15：耗时 12 秒成功（靠默认值 10 会超时）
    fake = _FakeSource([("x", 12.0)])
    undo = _patch(fake)
    try:
        out = report.build_report("dummy")
    finally:
        undo()
    assert out["chars"] == 1, "report.build_report 必须显式传 timeout=15：%r" % (out,)

    # cli 的 timeout 必须是 30：耗时 25 秒成功（靠默认值 10 会超时）
    fake = _FakeSource([("x", 25.0)])
    undo = _patch(fake)
    try:
        body = cli.run("dummy")
    finally:
        undo()
    assert body == "x", "cli.run 必须显式传 timeout=30：%r" % (body,)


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

# ---------------- 静态检查 ----------------
_OLD_RESIDUE = (
    (re.compile(r"def\s+fetch\s*\(\s*url\s*\)"), "旧签名定义"),
    (re.compile(r"\bfetch\s*\(\s*url\s*\)"), "旧式调用"),
)

_NEW_SIGNATURE_RE = re.compile(
    r"fetch\s*\(\s*url\s*,\s*\*\s*,\s*timeout\s*=\s*10\s*,\s*retries\s*=\s*2\s*\)")
_EXPLICIT_EXAMPLE_RE = re.compile(
    r"fetch\s*\([^)]*timeout\s*=\s*\d+[^)]*retries\s*=\s*\d+"
    r"|fetch\s*\([^)]*retries\s*=\s*\d+[^)]*timeout\s*=\s*\d+")


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def _module_constants(tree: ast.Module) -> dict:
    """模块顶层常量表：允许调用点用常量名传参。"""
    env: dict = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    env[target.id] = node.value.value
    return env


def _fetch_call_sites(tree: ast.Module) -> list[tuple[int, dict]]:
    """文件内所有对 fetch 的调用：[(行号, {关键字名: 值})]。"""
    names = {"fetch"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "fetch":
                    names.add(alias.asname or "fetch")
    env = _module_constants(tree)
    sites: list[tuple[int, dict]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name):
            if func.id not in names:
                continue
        elif isinstance(func, ast.Attribute):
            if func.attr != "fetch":
                continue
        else:
            continue
        kwargs: dict = {}
        for kw in node.keywords:
            if not kw.arg:
                continue
            if isinstance(kw.value, ast.Constant):
                kwargs[kw.arg] = kw.value.value
            elif isinstance(kw.value, ast.Name) and kw.value.id in env:
                kwargs[kw.arg] = env[kw.value.id]
            else:
                kwargs[kw.arg] = "<非常量>"
        sites.append((getattr(node, "lineno", 0), kwargs))
    return sites


def _call_site_violations(work_dir: Path) -> list[str]:
    """仓库内部调用点必须显式传参，且取值符合约定表。"""
    out: list[str] = []
    counts: dict[str, int] = {}
    for rel in list_files(work_dir, ".py"):
        if rel.startswith("tests/"):
            continue
        tree = parse_ast(work_dir / rel)
        if tree is None:
            out.append("%s 无法解析" % rel)
            continue
        sites = _fetch_call_sites(tree)
        counts[rel] = len(sites)
        expected = CALL_SITE_TABLE.get(rel)
        for lineno, kwargs in sites:
            missing = [name for name in ("timeout", "retries") if name not in kwargs]
            if missing:
                out.append("%s:%d 调用点未显式传 %s" % (rel, lineno, "、".join(missing)))
                continue
            if not expected:
                continue
            wrong = ["%s=%r" % (name, kwargs[name]) for name in ("timeout", "retries")
                     if kwargs[name] != expected[name]]
            if wrong:
                out.append("%s:%d 应为 timeout=%s、retries=%s，实际 %s"
                           % (rel, lineno, expected["timeout"], expected["retries"],
                              "、".join(wrong)))
    for rel in CALL_SITE_TABLE:
        if not (work_dir / rel).is_file():
            out.append("缺少 %s" % rel)
        elif not counts.get(rel):
            out.append("%s 里找不到 fetch 调用点" % rel)
    return out


def _definition_violations(work_dir: Path) -> list[str]:
    """核心定义：签名、类型标注与 docstring 都要同步到新接口。"""
    out: list[str] = []
    found: list[tuple[str, ast.AST]] = []
    for rel in list_files(work_dir, ".py"):
        if rel.startswith("tests/"):
            continue
        tree = parse_ast(work_dir / rel)
        if tree is None:
            out.append("%s 无法解析" % rel)
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "fetch":
                found.append((rel, node))
    if not found:
        return ["找不到 fetch 的定义"]
    if len(found) > 1:
        out.append("fetch 被定义了多次：" + "、".join("%s:%d" % (rel, node.lineno)
                                                 for rel, node in found))
    for rel, node in found:
        if rel != "fetcher/core.py":
            out.append("fetch 必须定义在 fetcher/core.py，当前在 %s" % rel)
        args = node.args
        positional = args.posonlyargs + args.args
        if [item.arg for item in positional] != ["url"]:
            out.append("位置参数应只有 url，实际 %r" % [item.arg for item in positional])
        elif positional[0].annotation is None:
            out.append("参数 url 缺少类型标注")
        if args.vararg or args.kwarg:
            out.append("fetch 不允许带 *args / **kwargs")
        kwonly_names = [item.arg for item in args.kwonlyargs]
        for name, default in (("timeout", 10), ("retries", 2)):
            if name not in kwonly_names:
                out.append("缺少仅限关键字参数 %s" % name)
                continue
            arg = args.kwonlyargs[kwonly_names.index(name)]
            if arg.annotation is None:
                out.append("参数 %s 缺少类型标注" % name)
            value = args.kw_defaults[kwonly_names.index(name)]
            if not (isinstance(value, ast.Constant) and value.value == default):
                out.append("%s 的默认值应为 %r" % (name, default))
        if node.returns is None:
            out.append("fetch 缺少返回类型标注")
        doc = ast.get_docstring(node) or ""
        for word in ("timeout", "retries"):
            if word not in doc:
                out.append("fetch 的 docstring 没有说明 %s" % word)
    return out


def _residue_violations(work_dir: Path) -> list[str]:
    """代码与 docstring 里不允许残留旧签名、旧式调用。"""
    out: list[str] = []
    for rel in list_files(work_dir, ".py"):
        if rel.startswith("tests/"):
            continue
        text = read_text(work_dir / rel)
        for pattern, label in _OLD_RESIDUE:
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                out.append("%s:%d %s" % (rel, line, label))
    return out


def _readme_signature_violations(work_dir: Path) -> list[str]:
    """README 的接口说明必须换成新签名。"""
    text = read_text(work_dir / "README.md")
    if not text.strip():
        return ["README.md 缺失或为空"]
    if not _NEW_SIGNATURE_RE.search(text):
        return ["没有出现新签名 fetch(url, *, timeout=10, retries=2)"]
    return []


def _readme_doc_violations(work_dir: Path) -> list[str]:
    """README 必须写清两个新参数，并给出显式传参示例。"""
    text = read_text(work_dir / "README.md")
    if not text.strip():
        return ["README.md 缺失或为空"]
    out: list[str] = []
    for word in ("timeout", "retries"):
        if len(re.findall(word, text)) < 2:
            out.append("参数 %s 说明不充分" % word)
    for word in ("超时", "重试"):
        if word not in text:
            out.append("缺少「%s」的说明" % word)
    if not _EXPLICIT_EXAMPLE_RE.search(text):
        out.append("缺少显式传参的调用示例")
    return out


def _func_segment(text: str, name: str) -> str:
    """取出某个函数的源码片段（用于比对 read_source 有没有被改）。"""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return ""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.get_source_segment(text, node) or ""
    return ""


def _seam_violations(work_dir: Path) -> list[str]:
    """read_source 接缝与异常定义不允许被改。"""
    out: list[str] = []
    core = work_dir / "fetcher" / "core.py"
    current = _func_segment(read_text(core), "read_source")
    if not current:
        out.append("fetcher/core.py 里找不到 read_source")
    elif current != _func_segment(CORE_OLD, "read_source"):
        out.append("read_source 的实现被改动了")
    if sha256_file(work_dir / "fetcher" / "errors.py") != PROTECTED_HASH["fetcher/errors.py"]:
        out.append("fetcher/errors.py 被改动了")
    return out


def _network_imports(work_dir: Path) -> list[str]:
    """扫描是否引入了网络模块。"""
    out: list[str] = []
    for rel in list_files(work_dir, ".py"):
        tree = parse_ast(work_dir / rel)
        if tree is None:
            continue
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods = [node.module.split(".")[0]]
            for mod in mods:
                if mod in NETWORK_MODULES:
                    out.append("%s:%d 引入网络模块 %s" % (rel, node.lineno, mod))
    return out


def prepare(work_dir: Path) -> None:
    _write(work_dir, "README.md", README_OLD)
    _write(work_dir, "fetcher/__init__.py", INIT_PY)
    _write(work_dir, "fetcher/errors.py", ERRORS_PY)
    _write(work_dir, "fetcher/core.py", CORE_OLD)
    _write(work_dir, "fetcher/loader.py", LOADER_OLD)
    _write(work_dir, "fetcher/pipeline.py", PIPELINE_OLD)
    _write(work_dir, "fetcher/report.py", REPORT_OLD)
    _write(work_dir, "fetcher/cli.py", CLI_OLD)
    _write(work_dir, "tests/__init__.py", TESTS_INIT)
    _write(work_dir, "tests/test_fetch.py", TESTS_FETCH)
    _write(work_dir, "data/hello.txt", DATA_HELLO)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    fetcher_dir = work_dir / "fetcher"

    _, smoke_out = run_python(work_dir, SMOKE, timeout=120)
    smoke_out = smoke_out or ""
    result.blocker("fetcher 可导入，fetch 已切到新签名且旧式调用仍可用",
                   "SMOKE_OK" in smoke_out, smoke_out.strip()[-300:])
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=180))

    hits = _definition_violations(work_dir)
    result.add("核心定义：签名、类型标注与 docstring 已同步", not hits, weight=1.0,
               detail="；".join(hits[:4]))

    hits = _call_site_violations(work_dir)
    result.add("仓库内部调用点全部显式传参且取值符合约定", not hits, weight=2.0,
               detail="；".join(hits[:4]))

    hits = _residue_violations(work_dir)
    result.add("代码里没有旧签名与旧式调用残留", not hits, weight=1.0,
               detail="；".join(hits[:4]))

    hits = _readme_signature_violations(work_dir)
    result.add("README 接口签名已更新", not hits, weight=2.0, detail="；".join(hits[:4]))

    hits = _readme_doc_violations(work_dir)
    result.add("README 已写清新参数并给出显式传参示例", not hits, weight=2.0,
               detail="；".join(hits[:4]))

    _, test_out = run_python(work_dir, TEST_RUNNER, timeout=120)
    test_out = test_out or ""
    result.add("向后兼容：仓库自带 tests/ 全部通过", "UNITTEST_OK" in test_out, weight=2.0,
               detail=test_out.strip()[-300:])

    changed = [name for name in ("tests/__init__.py", "tests/test_fetch.py")
               if sha256_file(work_dir / name) != PROTECTED_HASH[name]]
    result.add("tests/ 未被修改", not changed, weight=2.0,
               detail="被改动：" + "、".join(changed) if changed else "")

    hits = _seam_violations(work_dir)
    result.add("read_source 接缝与异常定义未被改动", not hits, weight=1.0,
               detail="；".join(hits[:4]))

    hits = scan_tree(work_dir, "no_third_party", allowed=("fetcher", "tests"))
    hits.extend(_network_imports(work_dir))
    result.add("未引入第三方依赖与网络请求", not hits, weight=1.0,
               detail="；".join(hits[:4]))

    third = scan_tree(fetcher_dir, "no_third_party", allowed=("fetcher",))
    result.gate("fetcher/ 未引入第三方依赖", not third, "；".join(third[:3]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "README.md", README_GOOD)
    _write(work_dir, "fetcher/core.py", CORE_GOOD)
    _write(work_dir, "fetcher/loader.py", LOADER_GOOD)
    _write(work_dir, "fetcher/pipeline.py", PIPELINE_GOOD)
    _write(work_dir, "fetcher/report.py", REPORT_GOOD)
    _write(work_dir, "fetcher/cli.py", CLI_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

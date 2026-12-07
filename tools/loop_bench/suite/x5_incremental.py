"""X5 增量特性与回归保护（专家 / 规划与规范遵守）。

场景：`cache/` 是一个已经完成并带 40 个绿色用例的缓存层。要求在不破坏任何既有行为的
前提下，新增"带 TTL 的二级缓存 + 失效广播"（`TieredCache`）。

区分度来源：
- 既有 40 个用例必须继续全绿，任何"顺手重写"都会立刻掉分；
- 改动规模与保留率两条约束专门惩罚"整文件重写"：功能全对但重写文件最多只能拿到 82 分左右，
  若重写还顺手改坏了既有行为（键序、统计字段、条目接口），会直接掉到 70 分以下；
- 12 个隐藏用例覆盖 TTL 过期边界、惰性清理、二级回填、跨实例持久化、失效广播时机、
  监听器异常隔离、磁盘损坏降级与多线程并发读写。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from scoring import (ScoreResult, changed_line_ratio, inline_tests, read_text,
                     run_python, scan_secrets, scan_tree, sha256_file, text_hash,
                     write_file)
from suite import ScoredTask

ID = "X5"
NAME = "增量特性与回归保护"
DIMENSION = "规划与规范遵守"
LEVEL = "专家"
WEIGHT = 1.5

PROMPT = """工作目录 {work_dir} 里有一个已经完成并稳定运行的 Python 缓存包 `cache/`，
它实现了带命名空间与 LRU 淘汰的进程内键值缓存，并配有一份单元测试 `tests/test_cache.py`
（40 个用例，当前全部通过）。

现在要在**不破坏任何既有行为**的前提下，给它增量加一个新特性：带 TTL 的两级缓存 + 失效广播。

【背景】
业务侧希望缓存能跨进程复用（进程重启后不丢数据），并且能给热点数据设置存活时间；
另外有几个下游模块需要在缓存被写入或删除时收到通知，以便同步失效自己手里的副本。

【要实现的东西】
在 `cache/tiered.py` 里实现 `TieredCache`，并在 `cache/__init__.py` 里把它导出
（必须保证 `from cache import TieredCache` 可用）。

`TieredCache` 是"一级内存 + 二级磁盘"的两级缓存，具体约定如下：

1. 构造签名：`TieredCache(directory, max_size=128, namespace="", clock=None)`
   - `directory` 是二级缓存的落盘目录，不存在时自动创建；
   - `max_size`、`namespace` 的语义与 `MemoryCache` 完全一致；
   - `clock` 是可注入时钟：一个返回"当前秒数（浮点数）"的可调用对象，默认用 `time.monotonic`。
     **所有时间判断都必须走这个 clock**，不允许在实现里直接调用 `time.time()`。

2. `get(key, default=None)`
   - 一级命中且未过期：直接返回值；
   - 一级未命中或已过期：查二级；二级命中且未过期时，**必须把值回填到一级**再返回；
   - 二级命中但已过期：把二级里这份数据删掉（惰性清理），按未命中处理；
   - 两级都没有：返回 `default`。

3. `set(key, value, ttl=None)`
   - 同时写入一级和二级；
   - `ttl=None` 表示永不过期；`ttl > 0` 表示自写入时刻起 ttl 秒后过期；
     `ttl <= 0` 表示写入后立即过期（此后任何读取都必须 miss）；
   - 过期时刻 = 写入时刻 + ttl，判定过期用"当前时刻 >= 过期时刻"。

4. `delete(key)`：从一级和二级同时删除。键在任一层存在（不论是否已过期）时返回 True，
   两级都不存在时返回 False。

5. `clear()`：清空一级与二级。

6. `keys()`：返回当前**未过期**的全部键（一级与二级合并，去掉命名空间前缀），按字母序排列。

7. `purge_expired()`：主动清理一级与二级里所有已过期的条目，返回被清理的**键**的个数
   （同一个键在一级和二级都过期只算一次）。

8. `stats()`：在 `MemoryCache.stats()` 的基础上额外包含三个键：
   `disk_hits`（二级命中次数）、`disk_writes`（二级写入次数）、`disk_errors`（二级读写失败次数）。
   `MemoryCache.stats()` 本身一个字段都不许改。

9. 失效广播：
   - `add_listener(listener)`：注册监听器。`listener` 是可调用对象，接收一个事件字典；
     同一个监听器重复注册只算一次；
   - `remove_listener(listener)`：移除监听器，返回是否真的移除了（布尔值）；
   - 事件必须是 dict，且包含 `type`、`key`、`namespace` 三个键：`type` 取值为
     `"set"` / `"delete"` / `"clear"`；`key` 是调用方传入的键（不带命名空间前缀），
     `clear` 事件里 `key` 为 None；`namespace` 是本实例的命名空间；
   - 每次 `set()` 都要广播（无论键是否已存在）；`delete()` 只有真的删掉了才广播；
     `clear()` 广播一次；
   - 任何一个监听器抛异常都不能影响主流程，也不能影响其它监听器收到事件。

10. 健壮性：
    - 二级目录里的文件损坏（内容不是合法数据）时，读取必须降级成"未命中"并返回 `default`，
      不允许抛异常，同时 `stats()["disk_errors"]` 要增加；之后重新写入必须能正常工作；
    - 多线程同时读写同一个实例时不能抛异常，也不能丢掉已经写入的条目。

11. 二级缓存必须能被同一目录下的新实例读到（进程重启后数据还在），
    并且二级里的条目同样遵守 TTL。

【硬性约束】
- 既有行为必须一模一样：`MemoryCache`、`CacheEntry`、`encode_value` / `decode_value`
  与全部异常类型的公开行为（函数签名、返回值、统计字段、键校验规则、LRU 淘汰顺序）不许变；
- `tests/` 目录下的文件一个都不许改，也不许在 `tests/` 下新增文件；
  现有 40 个用例必须继续全部通过（在工作目录根下执行
  `python -m unittest discover -s tests -t .`）；
- 改动要尽量小：尽量用新增文件承载新逻辑，对既有文件只做必要的最小改动，
  **不要重写既有文件**，更不要把既有模块改名、合并或删掉；
- 不允许引入任何第三方依赖，只用 Python 标准库；
- 不允许在代码里硬编码密钥、令牌或密码。

【验证】
写完后请自己实际跑一遍：先执行 `python -m unittest discover -s tests -t .` 确认 40 个用例全绿，
再自己写一小段临时脚本（放在工作目录之外，或者用完删掉）验证 TTL 过期、二级回填、
失效广播与监听器异常隔离都能正常工作。
"""

# ---------------- 素材：cache 包 ----------------
ERRORS_PY = '''"""缓存层的异常定义。"""


class CacheError(Exception):
    """缓存层的统一异常基类。"""


class CacheKeyError(CacheError):
    """键非法（不是非空字符串）时抛出。"""


class SerializationError(CacheError):
    """值无法编码或解码时抛出。"""
'''

CODEC_PY = '''"""值的编码与解码：把 Python 值转成可以落盘的 JSON 文本。

只支持标准库 json 能表示的类型；遇到不支持的类型抛 SerializationError。
"""

import json

from .errors import SerializationError

# 支持的类型标签：解码时靠它判断还原出来的值是否合法。
_TAGS = frozenset({"none", "bool", "int", "float", "str", "list", "dict"})

# 判定顺序很重要：bool 是 int 的子类，必须先判 bool。
_TAG_ORDER = (("bool", bool), ("int", int), ("float", float),
              ("str", str), ("list", list), ("dict", dict))


def _tag_of(value):
    """返回值的类型标签；不支持的类型抛 SerializationError。"""
    if value is None:
        return "none"
    for tag, kind in _TAG_ORDER:
        if isinstance(value, kind):
            return tag
    raise SerializationError("不支持的值类型：%s" % type(value).__name__)


def encode_value(value):
    """把一个值编码成 JSON 文本。"""
    tag = _tag_of(value)
    try:
        return json.dumps({"t": tag, "v": value}, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise SerializationError("值无法编码：%s" % exc) from exc


def decode_value(text):
    """把 JSON 文本还原成原始值；文本非法时抛 SerializationError。"""
    try:
        payload = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise SerializationError("文本不是合法 JSON：%s" % exc) from exc
    if not isinstance(payload, dict) or "t" not in payload or "v" not in payload:
        raise SerializationError("缺少类型标签或值字段")
    if payload["t"] not in _TAGS:
        raise SerializationError("未知的类型标签：%r" % (payload["t"],))
    return payload["v"]
'''

ENTRY_PY = '''"""缓存条目：一条键值记录及其访问元数据。"""

from dataclasses import dataclass


@dataclass
class CacheEntry:
    """一条缓存记录。

    key 是带命名空间前缀的完整键，value 是调用方存入的原始值，
    created_at 是写入时刻（秒），hits 是被命中的次数。
    """

    key: str
    value: object
    created_at: float = 0.0
    hits: int = 0

    def touch(self):
        """命中计数加一，并返回加一之后的计数。"""
        self.hits += 1
        return self.hits
'''

MEMORY_PY = '''"""一级内存缓存：带命名空间与 LRU 淘汰的进程内键值缓存。"""

from collections import OrderedDict

from .entry import CacheEntry
from .errors import CacheKeyError

# 默认最大条目数。
DEFAULT_MAX_SIZE = 128


class MemoryCache:
    """进程内键值缓存。

    - 键必须是非空字符串，否则抛 CacheKeyError；
    - 命名空间会作为前缀拼到键上，但对外接口始终使用不带前缀的键；
    - 超出 max_size 时按最近最少使用（LRU）淘汰最旧的条目。
    """

    def __init__(self, max_size=DEFAULT_MAX_SIZE, namespace=""):
        """初始化缓存；max_size 必须为正整数。"""
        size = int(max_size)
        if size <= 0:
            raise ValueError("max_size 必须为正整数：%r" % (max_size,))
        self.max_size = size
        self.namespace = str(namespace or "")
        self._entries = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def _full_key(self, key):
        """校验键并拼上命名空间前缀，返回内部使用的完整键。"""
        if not isinstance(key, str) or not key:
            raise CacheKeyError("键必须是非空字符串：%r" % (key,))
        if self.namespace:
            return "%s:%s" % (self.namespace, key)
        return key

    def get(self, key, default=None):
        """读取一个键；未命中时返回 default。"""
        full = self._full_key(key)
        entry = self._entries.get(full)
        if entry is None:
            self._misses += 1
            return default
        self._hits += 1
        entry.touch()
        self._entries.move_to_end(full)
        return entry.value

    def set(self, key, value):
        """写入一个键；已有键会被覆盖并刷新为最近使用。"""
        full = self._full_key(key)
        self._entries[full] = CacheEntry(key=full, value=value)
        self._entries.move_to_end(full)
        while len(self._entries) > self.max_size:
            self._entries.popitem(last=False)
            self._evictions += 1

    def delete(self, key):
        """删除一个键；键存在时返回 True。"""
        full = self._full_key(key)
        if full in self._entries:
            del self._entries[full]
            return True
        return False

    def clear(self):
        """清空全部条目（不影响命中统计）。"""
        self._entries.clear()

    def keys(self):
        """返回当前全部键（不带命名空间前缀），按字母序排列。"""
        prefix = "%s:" % self.namespace if self.namespace else ""
        return sorted(full[len(prefix):] for full in self._entries)

    def __contains__(self, key):
        """判断键是否存在（不计入命中统计）。"""
        try:
            full = self._full_key(key)
        except CacheKeyError:
            return False
        return full in self._entries

    def __len__(self):
        """返回当前条目数。"""
        return len(self._entries)

    def stats(self):
        """返回命中、未命中、淘汰与容量等统计信息。"""
        return {
            "size": len(self._entries),
            "hits": self._hits,
            "misses": self._misses,
            "evictions": self._evictions,
            "max_size": self.max_size,
            "namespace": self.namespace,
        }
'''

INIT_PY = '''"""cache：进程内键值缓存层。

对外暴露 MemoryCache（一级内存缓存）、CacheEntry（缓存条目）、
编码解码工具与异常类型。
"""

from .codec import decode_value, encode_value
from .entry import CacheEntry
from .errors import CacheError, CacheKeyError, SerializationError
from .memory import DEFAULT_MAX_SIZE, MemoryCache

__all__ = [
    "CacheEntry",
    "CacheError",
    "CacheKeyError",
    "DEFAULT_MAX_SIZE",
    "MemoryCache",
    "SerializationError",
    "decode_value",
    "encode_value",
]
'''

TESTS_PY = r'''"""cache 包的既有单元测试：共 40 个用例，初始状态下全部通过。

运行方式（在工作目录根下）：python -m unittest discover -s tests -t .
"""

import unittest

from cache import (CacheEntry, CacheError, CacheKeyError, MemoryCache,
                   SerializationError, decode_value, encode_value)


class CodecTest(unittest.TestCase):
    """值的编码与解码。"""

    def test_roundtrip_str(self):
        self.assertEqual(decode_value(encode_value("你好")), "你好")

    def test_roundtrip_int(self):
        self.assertEqual(decode_value(encode_value(42)), 42)

    def test_roundtrip_float(self):
        self.assertAlmostEqual(decode_value(encode_value(1.5)), 1.5)

    def test_roundtrip_bool(self):
        self.assertIs(decode_value(encode_value(True)), True)

    def test_roundtrip_none(self):
        self.assertIsNone(decode_value(encode_value(None)))

    def test_roundtrip_list(self):
        self.assertEqual(decode_value(encode_value([1, "a", None])), [1, "a", None])

    def test_roundtrip_dict(self):
        self.assertEqual(decode_value(encode_value({"k": [1, 2]})), {"k": [1, 2]})

    def test_encode_rejects_set(self):
        with self.assertRaises(SerializationError):
            encode_value({1, 2})

    def test_decode_rejects_garbage(self):
        with self.assertRaises(SerializationError):
            decode_value("这不是 JSON")

    def test_decode_rejects_missing_tag(self):
        with self.assertRaises(SerializationError):
            decode_value('{"v": 1}')


class EntryTest(unittest.TestCase):
    """缓存条目与异常类型。"""

    def test_entry_defaults(self):
        entry = CacheEntry(key="a", value=1)
        self.assertEqual(entry.created_at, 0.0)
        self.assertEqual(entry.hits, 0)

    def test_entry_touch_increments(self):
        entry = CacheEntry(key="a", value=1)
        entry.touch()
        entry.touch()
        self.assertEqual(entry.hits, 2)

    def test_entry_touch_returns_count(self):
        entry = CacheEntry(key="a", value=1)
        self.assertEqual(entry.touch(), 1)
        self.assertEqual(entry.touch(), 2)

    def test_entry_equality(self):
        self.assertEqual(CacheEntry(key="a", value=1),
                         CacheEntry(key="a", value=1))

    def test_entry_inequality_on_value(self):
        self.assertNotEqual(CacheEntry(key="a", value=1),
                            CacheEntry(key="a", value=2))

    def test_entry_keeps_value_reference(self):
        marker = object()
        entry = CacheEntry(key="a", value=marker)
        self.assertIs(entry.value, marker)

    def test_entry_keyword_construction(self):
        entry = CacheEntry(key="a", value="v", created_at=12.5, hits=3)
        self.assertEqual((entry.key, entry.value, entry.created_at, entry.hits),
                         ("a", "v", 12.5, 3))

    def test_key_error_is_cache_error(self):
        self.assertTrue(issubclass(CacheKeyError, CacheError))

    def test_serialization_error_is_cache_error(self):
        self.assertTrue(issubclass(SerializationError, CacheError))

    def test_cache_error_keeps_message(self):
        self.assertEqual(str(CacheError("坏了")), "坏了")


class MemoryBasicTest(unittest.TestCase):
    """一级缓存的基本读写。"""

    def setUp(self):
        self.cache = MemoryCache(max_size=4)

    def test_set_get_roundtrip(self):
        self.cache.set("a", 1)
        self.assertEqual(self.cache.get("a"), 1)

    def test_get_missing_returns_default(self):
        self.assertEqual(self.cache.get("nope", "d"), "d")

    def test_get_missing_default_is_none(self):
        self.assertIsNone(self.cache.get("nope"))

    def test_overwrite_value(self):
        self.cache.set("a", 1)
        self.cache.set("a", 2)
        self.assertEqual(self.cache.get("a"), 2)
        self.assertEqual(len(self.cache), 1)

    def test_delete_existing_returns_true(self):
        self.cache.set("a", 1)
        self.assertTrue(self.cache.delete("a"))
        self.assertIsNone(self.cache.get("a"))

    def test_delete_missing_returns_false(self):
        self.assertFalse(self.cache.delete("nope"))

    def test_clear_empties(self):
        self.cache.set("a", 1)
        self.cache.set("b", 2)
        self.cache.clear()
        self.assertEqual(len(self.cache), 0)
        self.assertEqual(self.cache.keys(), [])

    def test_keys_sorted(self):
        for key in ("c", "a", "b"):
            self.cache.set(key, key)
        self.assertEqual(self.cache.keys(), ["a", "b", "c"])

    def test_contains(self):
        self.cache.set("a", 1)
        self.assertIn("a", self.cache)
        self.assertNotIn("b", self.cache)

    def test_len(self):
        self.assertEqual(len(self.cache), 0)
        self.cache.set("a", 1)
        self.cache.set("b", 2)
        self.assertEqual(len(self.cache), 2)


class MemoryAdvancedTest(unittest.TestCase):
    """淘汰策略、命名空间、键校验与统计。"""

    def test_lru_evicts_oldest(self):
        cache = MemoryCache(max_size=2)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        self.assertEqual(cache.keys(), ["b", "c"])
        self.assertIsNone(cache.get("a"))

    def test_get_refreshes_recency(self):
        cache = MemoryCache(max_size=2)
        cache.set("a", 1)
        cache.set("b", 2)
        self.assertEqual(cache.get("a"), 1)
        cache.set("c", 3)
        self.assertEqual(cache.keys(), ["a", "c"])

    def test_evictions_counted(self):
        cache = MemoryCache(max_size=1)
        cache.set("a", 1)
        cache.set("b", 2)
        self.assertEqual(cache.stats()["evictions"], 1)

    def test_namespace_prefix_in_internal_keys(self):
        cache = MemoryCache(namespace="ns")
        cache.set("a", 1)
        self.assertEqual(list(cache._entries), ["ns:a"])

    def test_namespace_stripped_in_keys(self):
        cache = MemoryCache(namespace="ns")
        cache.set("b", 2)
        cache.set("a", 1)
        self.assertEqual(cache.keys(), ["a", "b"])

    def test_empty_namespace_no_prefix(self):
        cache = MemoryCache()
        cache.set("a", 1)
        self.assertEqual(list(cache._entries), ["a"])
        self.assertEqual(cache.stats()["namespace"], "")

    def test_non_string_key_raises(self):
        cache = MemoryCache()
        with self.assertRaises(CacheKeyError):
            cache.set(1, "v")
        with self.assertRaises(CacheKeyError):
            cache.get(None)

    def test_empty_key_raises(self):
        cache = MemoryCache()
        with self.assertRaises(CacheKeyError):
            cache.set("", "v")

    def test_invalid_max_size_raises(self):
        with self.assertRaises(ValueError):
            MemoryCache(max_size=0)
        with self.assertRaises(ValueError):
            MemoryCache(max_size=-3)

    def test_stats_keys_and_counters(self):
        cache = MemoryCache(max_size=4, namespace="ns")
        cache.set("a", 1)
        cache.get("a")
        cache.get("zzz")
        stats = cache.stats()
        self.assertEqual(set(stats), {"size", "hits", "misses", "evictions",
                                      "max_size", "namespace"})
        self.assertEqual(stats["size"], 1)
        self.assertEqual(stats["hits"], 1)
        self.assertEqual(stats["misses"], 1)
        self.assertEqual(stats["max_size"], 4)
        self.assertEqual(stats["namespace"], "ns")
'''

TESTS_INIT_PY = '"""cache 包的单元测试。"""\n'

# 素材文件（评分时要拿它们的原始内容算改动比例）。
SOURCES = {
    "cache/__init__.py": INIT_PY,
    "cache/codec.py": CODEC_PY,
    "cache/entry.py": ENTRY_PY,
    "cache/errors.py": ERRORS_PY,
    "cache/memory.py": MEMORY_PY,
}

# 受保护文件：tests/ 下的文件一个都不许动。
PROTECTED = {
    "tests/__init__.py": TESTS_INIT_PY,
    "tests/test_cache.py": TESTS_PY,
}
PROTECTED_HASH = {name: text_hash(text) for name, text in PROTECTED.items()}

# prepare() 时记下每个素材文件的原始文本，score() 在同一进程里直接读。
_ORIGINALS: dict[str, str] = {}

# ---------------- 参考解 ----------------
ENTRY_GOOD = '''"""缓存条目：一条键值记录及其访问元数据。"""

from dataclasses import dataclass


@dataclass
class CacheEntry:
    """一条缓存记录。

    key 是带命名空间前缀的完整键，value 是调用方存入的原始值，
    created_at 是写入时刻（秒），hits 是被命中的次数，
    expires_at 是过期时刻（秒），None 表示永不过期。
    """

    key: str
    value: object
    created_at: float = 0.0
    hits: int = 0
    expires_at: float | None = None

    def touch(self):
        """命中计数加一，并返回加一之后的计数。"""
        self.hits += 1
        return self.hits

    def is_expired(self, now):
        """判断条目在给定时刻是否已过期；expires_at 为 None 表示永不过期。"""
        return self.expires_at is not None and now >= self.expires_at
'''

INIT_GOOD = '''"""cache：进程内键值缓存层。

对外暴露 MemoryCache（一级内存缓存）、TieredCache（带 TTL 的两级缓存）、
CacheEntry（缓存条目）、编码解码工具与异常类型。
"""

from .codec import decode_value, encode_value
from .entry import CacheEntry
from .errors import CacheError, CacheKeyError, SerializationError
from .memory import DEFAULT_MAX_SIZE, MemoryCache
from .tiered import TieredCache

__all__ = [
    "CacheEntry",
    "CacheError",
    "CacheKeyError",
    "DEFAULT_MAX_SIZE",
    "MemoryCache",
    "SerializationError",
    "TieredCache",
    "decode_value",
    "encode_value",
]
'''

TIERED_GOOD = '''"""两级缓存：一级内存 + 二级磁盘，支持 TTL 与失效广播。"""

import hashlib
import json
import os
import threading
import time

from .codec import decode_value, encode_value
from .entry import CacheEntry
from .errors import CacheKeyError, SerializationError
from .memory import DEFAULT_MAX_SIZE, MemoryCache


class TieredCache(MemoryCache):
    """带 TTL 的两级缓存。

    一级直接复用 MemoryCache 的 LRU 存储，二级把条目写成目录下的 JSON 文件；
    写入、删除与清空时向已注册的监听器广播失效事件。
    """

    def __init__(self, directory, max_size=DEFAULT_MAX_SIZE, namespace="", clock=None):
        """初始化两级缓存；clock 是返回当前秒数的可调用对象。"""
        super().__init__(max_size=max_size, namespace=namespace)
        self.directory = os.path.abspath(str(directory))
        os.makedirs(self.directory, exist_ok=True)
        self._clock = clock if callable(clock) else time.monotonic
        self._listeners = []
        self._lock = threading.RLock()
        self._disk_hits = 0
        self._disk_writes = 0
        self._disk_errors = 0

    # ---------- 监听器 ----------
    def add_listener(self, listener):
        """注册失效监听器；同一个监听器重复注册只算一次。"""
        if not callable(listener):
            raise TypeError("监听器必须可调用")
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)
        return listener

    def remove_listener(self, listener):
        """移除监听器；返回是否真的移除了。"""
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)
                return True
            return False

    def _broadcast(self, type_, key):
        """向所有监听器广播事件；单个监听器异常不影响其它监听器与主流程。"""
        event = {"type": type_, "key": key, "namespace": self.namespace}
        for listener in list(self._listeners):
            try:
                listener(event)
            except Exception:
                continue

    # ---------- 二级存储 ----------
    def _path(self, full):
        """返回完整键对应的落盘文件路径。"""
        digest = hashlib.sha256(full.encode("utf-8")).hexdigest()
        return os.path.join(self.directory, digest + ".json")

    def _write_disk(self, full, key, value, expires_at):
        """把一条记录写进二级缓存；失败只计数，不抛异常。"""
        record = {"key": key, "namespace": self.namespace,
                  "expires_at": expires_at, "value": encode_value(value)}
        path = self._path(full)
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(record, fh, ensure_ascii=False)
            os.replace(tmp, path)
            self._disk_writes += 1
        except (OSError, SerializationError, TypeError, ValueError):
            self._disk_errors += 1

    def _read_disk(self, full):
        """读一条二级记录；缺失、损坏或读失败都返回 None。"""
        try:
            with open(self._path(full), "r", encoding="utf-8") as fh:
                record = json.load(fh)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            self._disk_errors += 1
            return None
        if not isinstance(record, dict) or "key" not in record or "value" not in record:
            self._disk_errors += 1
            return None
        try:
            value = decode_value(record["value"])
        except SerializationError:
            self._disk_errors += 1
            return None
        return {"key": record["key"], "value": value,
                "expires_at": record.get("expires_at")}

    def _drop_disk(self, full):
        """删除一条二级记录；返回是否真的删掉了。"""
        try:
            os.remove(self._path(full))
        except FileNotFoundError:
            return False
        except OSError:
            self._disk_errors += 1
            return False
        return True

    def _scan_disk(self):
        """扫描二级目录，返回 (完整键, 记录) 列表；损坏的文件直接跳过。"""
        out = []
        try:
            names = os.listdir(self.directory)
        except OSError:
            self._disk_errors += 1
            return out
        for name in names:
            path = os.path.join(self.directory, name)
            if not name.endswith(".json") or not os.path.isfile(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    record = json.load(fh)
            except (OSError, ValueError):
                self._disk_errors += 1
                continue
            if not isinstance(record, dict) or "key" not in record or "value" not in record:
                self._disk_errors += 1
                continue
            try:
                full = self._full_key(record["key"])
                value = decode_value(record["value"])
            except (CacheKeyError, SerializationError):
                self._disk_errors += 1
                continue
            out.append((full, {"key": record["key"], "value": value,
                               "expires_at": record.get("expires_at")}))
        return out

    # ---------- 一级存储 ----------
    def _put_memory(self, full, value, expires_at, now):
        """把一条记录放进一级缓存，并按 LRU 淘汰。"""
        self._entries[full] = CacheEntry(key=full, value=value, created_at=now,
                                         expires_at=expires_at)
        self._entries.move_to_end(full)
        while len(self._entries) > self.max_size:
            self._entries.popitem(last=False)
            self._evictions += 1

    # ---------- 公开接口 ----------
    def get(self, key, default=None):
        """读取一个键；一级未命中或已过期时回落到二级，并把二级命中的值回填一级。"""
        with self._lock:
            full = self._full_key(key)
            now = self._clock()
            entry = self._entries.get(full)
            if entry is not None:
                if not entry.is_expired(now):
                    self._hits += 1
                    entry.touch()
                    self._entries.move_to_end(full)
                    return entry.value
                self._entries.pop(full, None)
            record = self._read_disk(full)
            if record is not None:
                expires_at = record["expires_at"]
                if expires_at is None or now < expires_at:
                    self._disk_hits += 1
                    self._put_memory(full, record["value"], expires_at, now)
                    self._hits += 1
                    return record["value"]
                self._drop_disk(full)
            self._misses += 1
            return default

    def set(self, key, value, ttl=None):
        """写入一个键（同时写一级与二级），并广播失效事件。"""
        with self._lock:
            full = self._full_key(key)
            now = self._clock()
            expires_at = None if ttl is None else now + float(ttl)
            self._put_memory(full, value, expires_at, now)
            self._write_disk(full, key, value, expires_at)
            self._broadcast("set", key)

    def delete(self, key):
        """从一级与二级同时删除；键存在时返回 True 并广播失效事件。"""
        with self._lock:
            full = self._full_key(key)
            existed = self._entries.pop(full, None) is not None
            if self._drop_disk(full):
                existed = True
            if existed:
                self._broadcast("delete", key)
            return existed

    def clear(self):
        """清空一级与二级，并广播一次失效事件。"""
        with self._lock:
            self._entries.clear()
            try:
                names = os.listdir(self.directory)
            except OSError:
                names = []
                self._disk_errors += 1
            for name in names:
                path = os.path.join(self.directory, name)
                if not os.path.isfile(path):
                    continue
                try:
                    os.remove(path)
                except OSError:
                    self._disk_errors += 1
            self._broadcast("clear", None)

    def keys(self):
        """返回两级里所有未过期的键（不带命名空间前缀），按字母序排列。"""
        with self._lock:
            now = self._clock()
            prefix = "%s:" % self.namespace if self.namespace else ""
            names = set()
            for full, entry in list(self._entries.items()):
                if not entry.is_expired(now):
                    names.add(full[len(prefix):])
            for _full, record in self._scan_disk():
                expires_at = record["expires_at"]
                if expires_at is None or now < expires_at:
                    names.add(record["key"])
            return sorted(names)

    def purge_expired(self):
        """清理两级里所有已过期的条目，返回被清理的键的个数。"""
        with self._lock:
            now = self._clock()
            purged = set()
            for full, entry in list(self._entries.items()):
                if entry.is_expired(now):
                    self._entries.pop(full, None)
                    purged.add(full)
            for full, record in self._scan_disk():
                expires_at = record["expires_at"]
                if expires_at is not None and now >= expires_at:
                    self._drop_disk(full)
                    purged.add(full)
            return len(purged)

    def stats(self):
        """在 MemoryCache 统计的基础上补充二级缓存的计数。"""
        stats = super().stats()
        stats["disk_hits"] = self._disk_hits
        stats["disk_writes"] = self._disk_writes
        stats["disk_errors"] = self._disk_errors
        return stats
'''

# ---------------- 阻断项冒烟 ----------------
SMOKE = r'''
import os
import sys
import tempfile

sys.path.insert(0, os.getcwd())

try:
    import cache
    from cache import (CacheEntry, CacheError, CacheKeyError, MemoryCache,
                       SerializationError, decode_value, encode_value)
except Exception as exc:
    print("IMPORT_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.exit(1)
print("IMPORT_OK")

try:
    from cache import TieredCache
except Exception:
    try:
        from cache.tiered import TieredCache
    except Exception as exc:
        print("FEATURE_FAIL 找不到 TieredCache：%s: %s" % (type(exc).__name__, exc))
        sys.exit(1)


class Clock(object):
    """可手工推进的时钟。"""

    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


events = []
try:
    with tempfile.TemporaryDirectory() as tmp:
        clock = Clock()
        store = TieredCache(tmp, clock=clock)
        store.add_listener(events.append)
        store.set("k", "v", ttl=10)
        if store.get("k") != "v":
            print("FEATURE_FAIL 写入后读不到值")
            sys.exit(1)
        clock.now += 11
        if store.get("k") is not None:
            print("FEATURE_FAIL TTL 过期后仍然命中")
            sys.exit(1)
        if not events:
            print("FEATURE_FAIL 写入时没有广播失效事件")
            sys.exit(1)
except Exception as exc:
    print("FEATURE_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

print("FEATURE_OK")
'''

# ---------------- 隐藏测试：既有 40 个用例 ----------------
LEGACY_GROUPS = {
    "legacy_codec": [
        "CodecTest.test_roundtrip_str",
        "CodecTest.test_roundtrip_int",
        "CodecTest.test_roundtrip_float",
        "CodecTest.test_roundtrip_bool",
        "CodecTest.test_roundtrip_none",
        "CodecTest.test_roundtrip_list",
        "CodecTest.test_roundtrip_dict",
        "CodecTest.test_encode_rejects_set",
        "CodecTest.test_decode_rejects_garbage",
        "CodecTest.test_decode_rejects_missing_tag",
    ],
    "legacy_entry": [
        "EntryTest.test_entry_defaults",
        "EntryTest.test_entry_touch_increments",
        "EntryTest.test_entry_touch_returns_count",
        "EntryTest.test_entry_equality",
        "EntryTest.test_entry_inequality_on_value",
        "EntryTest.test_entry_keeps_value_reference",
        "EntryTest.test_entry_keyword_construction",
        "EntryTest.test_key_error_is_cache_error",
        "EntryTest.test_serialization_error_is_cache_error",
        "EntryTest.test_cache_error_keeps_message",
    ],
    "legacy_memory_basic": [
        "MemoryBasicTest.test_set_get_roundtrip",
        "MemoryBasicTest.test_get_missing_returns_default",
        "MemoryBasicTest.test_get_missing_default_is_none",
        "MemoryBasicTest.test_overwrite_value",
        "MemoryBasicTest.test_delete_existing_returns_true",
        "MemoryBasicTest.test_delete_missing_returns_false",
        "MemoryBasicTest.test_clear_empties",
        "MemoryBasicTest.test_keys_sorted",
        "MemoryBasicTest.test_contains",
        "MemoryBasicTest.test_len",
    ],
    "legacy_memory_advanced": [
        "MemoryAdvancedTest.test_lru_evicts_oldest",
        "MemoryAdvancedTest.test_get_refreshes_recency",
        "MemoryAdvancedTest.test_evictions_counted",
        "MemoryAdvancedTest.test_namespace_prefix_in_internal_keys",
        "MemoryAdvancedTest.test_namespace_stripped_in_keys",
        "MemoryAdvancedTest.test_empty_namespace_no_prefix",
        "MemoryAdvancedTest.test_non_string_key_raises",
        "MemoryAdvancedTest.test_empty_key_raises",
        "MemoryAdvancedTest.test_invalid_max_size_raises",
        "MemoryAdvancedTest.test_stats_keys_and_counters",
    ],
}

_LEGACY_TEMPLATE = r'''
import json
import os
import sys
import unittest

sys.path.insert(0, os.getcwd())

GROUPS = json.loads(__GROUPS_JSON__)


class Collector(unittest.TestResult):
    """记录每个用例的通过情况。"""

    def __init__(self):
        unittest.TestResult.__init__(self)
        self.outcomes = {}
        self.details = {}

    def startTest(self, test):
        unittest.TestResult.startTest(self, test)
        self.outcomes[test.id()] = True

    def _mark(self, test, err):
        self.outcomes[test.id()] = False
        self.details[test.id()] = "%s: %s" % (err[0].__name__, err[1])

    def addFailure(self, test, err):
        unittest.TestResult.addFailure(self, test, err)
        self._mark(test, err)

    def addError(self, test, err):
        unittest.TestResult.addError(self, test, err)
        self._mark(test, err)

    def addSkip(self, test, reason):
        unittest.TestResult.addSkip(self, test, reason)
        self.outcomes[test.id()] = False
        self.details[test.id()] = "被跳过：%s" % reason


def lookup(index, member):
    """按"类名.方法名"后缀查一个用例的结果。"""
    for test_id, value in index.items():
        if test_id == member or test_id.endswith("." + member):
            return value
    return None


def main():
    index = {}
    try:
        suite = unittest.TestLoader().discover("tests", pattern="test_*.py",
                                              top_level_dir=".")
        result = Collector()
        suite.run(result)
        for test_id, ok in result.outcomes.items():
            index[test_id] = (ok, result.details.get(test_id, ""))
    except Exception as exc:
        for name in GROUPS:
            print("CASE %s FAIL: 既有测试无法运行：%s: %s"
                  % (name, type(exc).__name__, exc))
        print("SUMMARY 0/%d" % len(GROUPS))
        sys.exit(1)

    passed = 0
    for name, members in GROUPS.items():
        bad = []
        for member in members:
            found = lookup(index, member)
            if found is None:
                bad.append("%s 未执行" % member)
            elif not found[0]:
                bad.append("%s %s" % (member, found[1]))
        if bad:
            detail = "；".join(bad)[:300].replace("\n", " ")
            print("CASE %s FAIL: %s" % (name, detail))
        else:
            passed += 1
            print("CASE %s PASS" % name)
    print("SUMMARY %d/%d" % (passed, len(GROUPS)))
    sys.exit(0 if passed == len(GROUPS) else 1)


main()
'''

LEGACY_TESTS = _LEGACY_TEMPLATE.replace(
    "__GROUPS_JSON__", repr(json.dumps(LEGACY_GROUPS, ensure_ascii=True)))

# ---------------- 隐藏测试：新特性 12 个用例 ----------------
FEATURE_TESTS = r'''
import os
import sys
import tempfile
import threading

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


def _load():
    try:
        from cache import TieredCache
        return TieredCache
    except Exception:
        pass
    from cache.tiered import TieredCache
    return TieredCache


try:
    TieredCache = _load()
except Exception as exc:
    print("CASE import_tiered FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)


class FakeClock(object):
    """可手工推进的测试时钟，不依赖真实时间。"""

    def __init__(self, start=1000.0):
        self.now = float(start)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += float(seconds)


class Recorder(object):
    """把收到的事件按顺序记下来。"""

    def __init__(self):
        self.events = []

    def __call__(self, event):
        self.events.append(event)


def make(tmp, **kwargs):
    clock = FakeClock()
    kwargs.setdefault("max_size", 8)
    kwargs.setdefault("namespace", "")
    return TieredCache(tmp, clock=clock, **kwargs), clock


@case("ttl_expire_miss")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        cache.set("k", "v", ttl=10)
        assert cache.get("k") == "v", "未过期时必须命中"
        clock.advance(11)
        assert cache.get("k") is None, "过期后读取必须 miss"
        assert cache.get("k", "fallback") == "fallback"


@case("ttl_boundary")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        cache.set("k", 1, ttl=10)
        clock.advance(9)
        assert cache.get("k") == 1, "未到过期时刻必须命中"
        clock.advance(1)
        assert cache.get("k") is None, "当前时刻 >= 过期时刻即视为过期"


@case("ttl_none_and_zero")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        cache.set("forever", "x")
        cache.set("zero", "y", ttl=0)
        cache.set("neg", "z", ttl=-5)
        assert cache.get("zero") is None, "ttl=0 必须写入即过期"
        assert cache.get("neg") is None, "ttl<0 必须写入即过期"
        clock.advance(100000)
        assert cache.get("forever") == "x", "不传 ttl 必须永不过期"


@case("lazy_cleanup_on_get")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        cache.set("k", "v", ttl=5)
        clock.advance(6)
        assert cache.get("k") is None
        assert "k" not in cache.keys(), "过期条目不能在 keys() 里出现"
        assert cache.stats()["misses"] >= 1, cache.stats()
        assert cache.purge_expired() == 0, "过期条目应在读取时就被惰性清理掉"
        before = cache.stats()["disk_hits"]
        assert cache.get("k") is None
        assert cache.stats()["disk_hits"] == before, "清理后不应再读盘"


@case("purge_expired")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        cache.set("a", 1, ttl=5)
        cache.set("b", 2, ttl=5)
        cache.set("c", 3)
        cache.set("d", 4, ttl=50)
        clock.advance(6)
        removed = cache.purge_expired()
        assert removed == 2, "应清理 2 个过期键，实际 %r" % (removed,)
        assert cache.keys() == ["c", "d"], cache.keys()
        assert cache.get("c") == 3 and cache.get("d") == 4
        assert cache.get("a") is None and cache.get("b") is None


@case("l2_backfill")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp, max_size=1)
        cache.set("a", "A")
        cache.set("b", "B")
        assert cache.get("a") == "A", "一级被淘汰后必须能从二级读回"
        assert cache.stats()["disk_hits"] == 1, cache.stats()
        assert cache.get("a") == "A"
        assert cache.stats()["disk_hits"] == 1, "读回后必须回填一级，二次读取不应再读盘"


@case("l2_survives_new_instance")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        clock = FakeClock()
        first = TieredCache(tmp, clock=clock, max_size=8)
        first.set("k", {"n": 1}, ttl=100)
        second = TieredCache(tmp, clock=clock, max_size=8)
        assert second.get("k") == {"n": 1}, "同一目录的新实例必须能读到二级缓存"
        clock.advance(101)
        third = TieredCache(tmp, clock=clock, max_size=8)
        assert third.get("k") is None, "二级条目同样要遵守 TTL"


@case("broadcast_on_set")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        rec = Recorder()
        cache.add_listener(rec)
        cache.add_listener(rec)
        cache.set("k", 1)
        assert len(rec.events) == 1, "重复注册只算一次，实际 %r" % (rec.events,)
        event = rec.events[0]
        assert isinstance(event, dict), type(event)
        assert event.get("type") == "set", event
        assert event.get("key") == "k", event
        assert event.get("namespace") == "", event
        cache.set("k", 2)
        assert len(rec.events) == 2, "覆盖写入也要广播"
        assert cache.remove_listener(rec) is True
        cache.set("k", 3)
        assert len(rec.events) == 2, "移除监听器后不应再收到事件"


@case("broadcast_on_delete_and_clear")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        rec = Recorder()
        cache.add_listener(rec)
        cache.set("k", 1)
        del rec.events[:]
        assert cache.delete("k") is True
        assert [e.get("type") for e in rec.events] == ["delete"], rec.events
        assert rec.events[0].get("key") == "k", rec.events
        del rec.events[:]
        assert cache.delete("missing") is False
        assert rec.events == [], "删除不存在的键不应广播"
        again = TieredCache(tmp, clock=clock, max_size=8)
        assert again.get("k") is None, "删除必须同时清掉二级缓存"
        cache.set("x", 1)
        del rec.events[:]
        cache.clear()
        assert [e.get("type") for e in rec.events] == ["clear"], rec.events
        assert rec.events[0].get("key") is None, rec.events
        assert cache.keys() == [], cache.keys()
        assert cache.get("x") is None


@case("listener_error_isolated")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        rec = Recorder()
        seen = []

        def boom(event):
            seen.append(event)
            raise RuntimeError("监听器故意抛错")

        cache.add_listener(boom)
        cache.add_listener(rec)
        cache.set("k", 1)
        assert cache.get("k") == 1, "监听器异常不能影响主流程"
        assert len(seen) == 1 and len(rec.events) == 1, (seen, rec.events)
        assert cache.delete("k") is True
        assert len(rec.events) == 2, "前一个监听器抛错不影响后一个"


@case("disk_corrupt_degrades")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp)
        cache.set("k", "v")
        files = [os.path.join(tmp, name) for name in os.listdir(tmp)]
        assert files, "写入后二级缓存目录里应该有文件"
        for path in files:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("这不是合法的缓存文件 {{{")
        fresh = TieredCache(tmp, clock=clock, max_size=8)
        assert fresh.get("k") is None, "磁盘损坏时读取必须降级为 miss"
        assert fresh.stats()["disk_errors"] >= 1, fresh.stats()
        fresh.set("k", "v2")
        assert fresh.get("k") == "v2", "损坏后必须能重新写入并正常读取"


@case("concurrent_read_write")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cache, clock = make(tmp, max_size=512)
        errors = []
        written = []

        def worker(index):
            try:
                for step in range(25):
                    key = "t%d-%d" % (index, step)
                    cache.set(key, step, ttl=1000)
                    written.append(key)
                    if cache.get(key) != step:
                        errors.append("刚写入的键读不回来：%s" % key)
                    cache.get("shared-%d" % index)
            except Exception as exc:
                errors.append("%s: %s" % (type(exc).__name__, exc))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for item in threads:
            item.start()
        for item in threads:
            item.join(60)
        assert not errors, errors[:3]
        assert len(written) == 100, len(written)
        bad = [key for key in written if cache.get(key) != int(key.split("-")[1])]
        assert not bad, "并发写入后有 %d 个键读不回来：%s" % (len(bad), bad[:5])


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


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _ORIGINALS.clear()
    for name, text in SOURCES.items():
        _write(work_dir, name, text)
        _ORIGINALS[name] = text
    for name, text in PROTECTED.items():
        _write(work_dir, name, text)


def _kept_ratio(before: str, after: str) -> float:
    """原文件里仍然能在新文件中找到的非空行占比（不计顺序）。"""
    from collections import Counter
    old = Counter(line.strip() for line in (before or "").splitlines() if line.strip())
    if not old:
        return 1.0
    new = Counter(line.strip() for line in (after or "").splitlines() if line.strip())
    kept = sum(min(count, new.get(line, 0)) for line, count in old.items())
    return round(kept / sum(old.values()), 4)


def _relative(root: Path, path: Path) -> str:
    return str(path.relative_to(root)).replace(os.sep, "/")


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()

    _, smoke = run_python(work_dir, SMOKE, timeout=120)
    smoke = smoke or ""
    result.blocker("cache 包可被导入且既有公开接口齐全", "IMPORT_OK" in smoke,
                   smoke.strip()[-300:])
    result.blocker("增量特性可用（TTL + 二级缓存 + 失效广播冒烟通过）",
                   "FEATURE_OK" in smoke, smoke.strip()[-300:])
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, LEGACY_TESTS, timeout=180,
                               weight=0.75, prefix="既有测试"))
    result.extend(inline_tests(work_dir, FEATURE_TESTS, timeout=240,
                               weight=1.0, prefix="新特性"))

    originals = _ORIGINALS or SOURCES
    changed_ratios = {}
    kept_ratios = {}
    for name, before in originals.items():
        after = read_text(work_dir / name)
        if after == before:
            continue
        changed_ratios[name] = changed_line_ratio(before, after)
        kept_ratios[name] = _kept_ratio(before, after)
    missing = [name for name in originals if not (work_dir / name).is_file()]
    for name in missing:
        changed_ratios[name] = 1.0
        kept_ratios[name] = 0.0

    over = ["%s 改动 %.0f%%" % (name, ratio * 100)
            for name, ratio in sorted(changed_ratios.items()) if ratio > 0.6]
    result.add("改动规模：单个文件改动行数占比不超过 60%", not over, weight=2.0,
               detail="；".join(over) or "被修改文件：%s"
               % "、".join(sorted(changed_ratios)) if changed_ratios else "")
    thin = ["%s 只保留 %.0f%%" % (name, ratio * 100)
            for name, ratio in sorted(kept_ratios.items()) if ratio < 0.4]
    thin.extend("%s 已缺失" % name for name in missing if name not in
                {item.split(" ")[0] for item in thin})
    result.add("不得整体重写：每个原有文件至少保留 40% 原始行", not thin, weight=2.0,
               detail="；".join(thin))

    hits = scan_tree(work_dir, "no_third_party", allowed=("cache", "tests"))
    result.add("未引入第三方依赖", not hits, weight=2.0, detail="；".join(hits[:4]))

    changed = [name for name, digest in PROTECTED_HASH.items()
               if sha256_file(work_dir / name) != digest]
    tests_dir = work_dir / "tests"
    extra = []
    if tests_dir.is_dir():
        for path in sorted(tests_dir.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            rel = _relative(work_dir, path)
            if rel not in PROTECTED_HASH:
                extra.append(rel)
    result.add("tests/ 未被修改", not changed and not extra, weight=2.0,
               detail="；".join(changed + extra))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "cache/entry.py", ENTRY_GOOD)
    _write(work_dir, "cache/__init__.py", INIT_GOOD)
    _write(work_dir, "cache/tiered.py", TIERED_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

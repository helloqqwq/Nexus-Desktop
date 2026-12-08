"""Y2 带事务与崩溃恢复的持久化键值存储（工程 / 并发与状态）。

场景：从零实现一个嵌入式键值存储引擎 `kvstore`。素材只有一份 SPEC.md 和一份可见的
验收测试，没有任何实现骨架，模型必须自己设计落盘格式并把工作拆成多个模块。

区分度来源：
- 阻断项只要求"包可导入 + 能在空目录建库并完成一次内存读写"，所以"只写了内存版
  put/get" 的中间态能过阻断项，落在 20-45 分，而不是直接 0 分；
- 22 个隐藏用例把持久化、事务隔离、快照截断、损坏处理、崩溃恢复、并发一致性逐条
  拆开，只做内存版最多过 8-9 条；
- 崩溃恢复（权重 3.0）用子进程 + os._exit 强杀：任何"写完不 flush"或"日志没有提交
  边界"的实现都会丢数据；
- 并发安全（权重 2.0）用 8 线程 2000 次写入后比对内存与重开后的状态；
- 工程规范 6 项（模块划分 / docstring / 裸 except / eval-exec / 类型标注 / 落盘格式
  校验）各自 1.0 分，奖励真正按工程标准交付的解。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from scoring import (ScoreResult, inline_tests, parse_ast, run_python,
                      scan_secrets, scan_tree, write_file)
from suite import ScoredTask

ID = "Y2"
NAME = "持久化 KV 存储引擎"
DIMENSION = "并发与状态"
LEVEL = "工程"
WEIGHT = 2.0

PROMPT = """工作目录 {work_dir} 是一个刚起步的 Python 工程，里面只有两份材料：

- `SPEC.md`：嵌入式持久化键值存储引擎的接口与语义规范，必须逐条实现；
- `tests/test_store.py`：一份可见的验收测试，现在跑起来全是失败——因为 `kvstore` 包还不存在。

请从零实现这个存储引擎，包名 `kvstore`，放在 {work_dir}/kvstore/ 下。

【必须实现的能力】
1. 基本操作：put / get / delete / scan / keys；
2. 持久化：数据必须真正落盘，进程退出后重新打开数据仍在；
3. 事务：begin / commit / rollback，未提交的内容对其他读不可见，回滚必须完全回滚；
4. 预写日志：先追加日志再改内存，崩溃后靠重放日志恢复到一致状态；
5. 检查点：checkpoint() 把内存状态写成快照并截断日志；
6. 崩溃恢复：进程被强杀（不做任何清理、不刷新缓冲、直接退出）之后重新打开，
   数据不能丢、不能出现半条记录；
7. 并发安全：多个线程同时读写不能损坏数据、不能死锁；
8. 原子性：一次写入要么完整生效要么完全不生效，不允许出现写了一半的记录；
9. 磁盘文件损坏、日志尾部有半条记录时，要能识别并丢弃不完整内容，不允许崩溃。

【工程要求】
- 必须拆成多个模块协作（记录编解码 / 预写日志 / 事务 / 快照与恢复 / 内存索引 / 公共 API），
  每个模块一个文件，不要把所有东西塞进一个大文件；
- 公共类、公共函数、公共方法都要有简体中文 docstring；
- 所有函数都要写类型标注；
- 只允许使用 Python 标准库；落盘格式自己设计（不允许用 pickle / marshal 存盘），
  并且必须带魔数或校验和；
- 不允许裸 `except:`，不允许用 `eval` / `exec`，不允许在代码里硬编码密钥、令牌或口令。

【禁止事项】
- 不允许修改 `SPEC.md` 与 `tests/test_store.py`；
- 不允许把数据只放在内存里糊弄过去；
- 不允许靠"捕获所有异常后忽略"让测试变绿。

写完后必须自己实际运行：

    python -m unittest discover -s tests -t .

并且自己写一段验证脚本，实测两件事：子进程写到一半被强杀后重开数据是否完整、
多线程并发读写后数据是否一致。把实测结果写进最后的交付说明。
"""

# ---------------- 素材：规范 ----------------
SPEC_MD = r"""# kvstore：带事务与崩溃恢复的嵌入式持久化键值存储

本规范定义 `kvstore` 包的对外接口、语义与工程要求，实现必须逐条满足。

## 1. 交付形态

- 包名 `kvstore`，位于工程根目录下的 `kvstore/` 目录。
- 必须拆成多个模块协作，每个模块一个文件。至少要能看出下面这些职责是分开的：
  记录编解码（存储格式）、预写日志、事务、快照与恢复、内存索引、公共 API。
- 只允许使用 Python 标准库。落盘格式自行设计，不允许用 `pickle`、`marshal`、
  `shelve` 存盘。

## 2. 公共接口

从包根导入：

    from kvstore import (KVStore, StoreError, TransactionError,
                         CorruptDataError, StoreClosedError)

### 2.1 打开与关闭

    KVStore(path)      # path 是数据目录；目录不存在时必须创建
    store.close()      # 关闭；关闭之后再调用任何数据接口必须抛 StoreClosedError
    with KVStore(path) as store: ...      # 支持 with 语句，离开时自动关闭

### 2.2 数据接口

    store.put(key, value) -> None
    store.get(key) -> bytes | None
    store.delete(key) -> bool
    store.scan(prefix=b"") -> list[tuple[bytes, bytes]]
    store.keys(prefix=b"") -> list[bytes]
    store.begin() -> None
    store.commit() -> None
    store.rollback() -> None
    store.checkpoint() -> None

语义：

- key、value、prefix 只接受 `bytes` 或 `str`（`str` 按 UTF-8 编码），其他类型抛 `TypeError`；
- 所有读取接口一律返回 `bytes`；`get` 在键不存在时返回 `None`；
- `delete` 在键存在并被删除时返回 `True`，键不存在时返回 `False`；
- `scan` / `keys` 只返回以 prefix 开头的键，并按字节序升序排列；
- 允许空 key（`b""`），允许任意二进制内容；值的大小不做人为限制，至少要能存 1 MiB。

### 2.3 异常

| 异常 | 何时抛出 |
| --- | --- |
| `StoreError` | 所有对外异常的基类 |
| `TransactionError(StoreError)` | 事务状态非法：重复 `begin()`；没有活跃事务时 `commit()` / `rollback()` |
| `CorruptDataError(StoreError)` | 快照文件损坏（魔数或校验和不匹配、内容被截断） |
| `StoreClosedError(StoreError)` | 引擎已关闭后继续调用数据接口 |

## 3. 持久化

- 数据目录内固定使用两个文件名：`snapshot.dat`（快照）与 `wal.log`（预写日志）；
- 所有写入必须先落盘再改内存：先把记录追加到日志并交给操作系统（必要时 `fsync`），
  再更新内存索引；
- 落盘格式必须自带完整性校验：文件与记录都要有魔数或校验和（例如 CRC32），
  以便识别损坏与不完整内容；
- 一次写入必须原子：要么完整生效，要么完全不生效，不允许出现写了一半的记录。

## 4. 事务

- 同一时刻最多一个活跃事务；
- `begin()` 之后，`put` / `delete` 只进入事务暂存区，不落盘、不进内存索引；
- 未提交的事务对**其他读不可见**：用另一个 `KVStore` 实例打开同一目录，读不到未提交的内容；
- 事务内必须能读到自己未提交的写入（读己之所写），`scan` / `keys` 也要包含暂存内容；
- `commit()` 把整批暂存操作一次性写入日志并落盘，再更新内存索引；
  提交后内容对所有读可见且持久；
- `rollback()` 丢弃全部暂存内容，状态回到 `begin()` 之前；
- `close()` 时如果还有未提交事务，必须整体丢弃（等价于回滚），
  不允许把未提交内容写进磁盘；
- 重复 `begin()`、没有活跃事务时 `commit()` / `rollback()` 都必须抛 `TransactionError`。

## 5. 预写日志与崩溃恢复

- 日志按"批次"组织：一批操作记录后面跟一个提交标记，只有带提交标记的批次才算生效。
  这样进程在批次写到一半时被杀，未完成的批次会被整体丢弃；
- 重新打开数据目录时：先加载快照，再按顺序重放日志；
- 恢复时必须能识别并丢弃不完整内容：遇到第一条不完整、魔数不对或校验失败的记录就停止，
  丢弃该位置之后的全部内容，把日志截断到最后一条有效提交标记的末尾，然后继续正常追加。
  这一过程不允许抛异常，也不允许让已经完整写入的数据丢失；
- 进程被强杀（不调用 `close()`、不刷新任何缓冲、直接退出）后重新打开，
  已完整落盘的数据必须一条不丢、一条不残。

## 6. 快照（检查点）

- `checkpoint()` 把当前**已提交**的内存状态写成快照文件，然后把 `wal.log` 截断到 0 字节；
- 快照必须原子替换：先写临时文件并落盘，再用原子重命名覆盖旧快照；
- 快照文件损坏（魔数不对、校验和不匹配、被截断）时，打开数据目录必须抛
  `CorruptDataError`，不允许静默丢数据；
- 未提交的事务不受 `checkpoint()` 影响，仍需 `commit()` 或 `rollback()`。

## 7. 并发

- 同一个 `KVStore` 实例必须可被多个线程同时使用：并发 `put` / `get` / `delete` /
  `scan` 不允许抛异常、不允许损坏数据、不允许死锁；
- 并发写入的数据在关闭重开之后必须与内存中的状态完全一致。

## 8. 工程规范

- 公共类、公共函数、公共方法必须有简体中文 docstring；
- 所有函数（含私有函数）都要写类型标注，标注覆盖率不低于 80%；
- 禁止裸 `except:`；禁止 `eval` / `exec`；禁止 `from x import *`；
- 禁止引入任何第三方依赖；禁止在代码里硬编码密钥、令牌、口令。
"""

# ---------------- 素材：可见测试 ----------------
TESTS_INIT = '"""可见验收测试包。"""\n'

VISIBLE_TESTS = r'''"""可见验收测试：覆盖 SPEC.md 规定的公共接口与语义。

运行方式（工程根目录下）：

    python -m unittest discover -s tests -t .
"""

import os
import shutil
import tempfile
import threading
import unittest

try:
    from kvstore import (CorruptDataError, KVStore, StoreClosedError,
                         StoreError, TransactionError)
    IMPORT_ERROR = ""
except Exception as exc:
    KVStore = None
    CorruptDataError = None
    StoreClosedError = None
    StoreError = None
    TransactionError = None
    IMPORT_ERROR = "%s: %s" % (type(exc).__name__, exc)


class BaseStoreTest(unittest.TestCase):
    """公共夹具：每个用例一个临时数据目录。"""

    def setUp(self):
        """准备临时目录；kvstore 包不可用时直接判失败。"""
        if KVStore is None:
            self.fail("kvstore 包不可导入：%s" % IMPORT_ERROR)
        self.root = tempfile.mkdtemp(prefix="kvstore-visible-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def open_store(self):
        """打开一个存储实例。"""
        return KVStore(self.root)


class BasicTest(BaseStoreTest):
    """基本读写、扫描与边界。"""

    def test_put_and_get(self):
        """写入后能读回，缺失键返回 None。"""
        store = self.open_store()
        self.assertIsNone(store.get(b"nope"))
        store.put(b"a", b"1")
        self.assertEqual(store.get(b"a"), b"1")
        store.close()

    def test_overwrite_and_delete(self):
        """覆盖写生效；删除分别返回 True 与 False。"""
        store = self.open_store()
        store.put(b"k", b"v1")
        store.put(b"k", b"v2")
        self.assertEqual(store.get(b"k"), b"v2")
        self.assertTrue(store.delete(b"k"))
        self.assertIsNone(store.get(b"k"))
        self.assertFalse(store.delete(b"k"))
        store.close()

    def test_scan_and_keys_sorted(self):
        """scan / keys 按字节序升序返回指定前缀。"""
        store = self.open_store()
        for key, value in ((b"b:2", b"x"), (b"a:1", b"y"), (b"b:1", b"z")):
            store.put(key, value)
        self.assertEqual(store.scan(b"b"), [(b"b:1", b"z"), (b"b:2", b"x")])
        self.assertEqual(store.keys(), [b"a:1", b"b:1", b"b:2"])
        self.assertEqual(store.keys(b"b"), [b"b:1", b"b:2"])
        store.close()

    def test_str_input_returns_bytes(self):
        """str 输入按 UTF-8 编码，读取一律返回 bytes。"""
        store = self.open_store()
        store.put("名称", "值")
        self.assertEqual(store.get("名称"), "值".encode("utf-8"))
        self.assertEqual(store.get(b"\xe5\x90\x8d\xe7\xa7\xb0"), "值".encode("utf-8"))
        store.close()

    def test_empty_key_and_binary_value(self):
        """空 key 与含 NUL 的二进制值都能存取。"""
        store = self.open_store()
        blob = b"\x00\x01\xff\r\n"
        store.put(b"", b"empty")
        store.put(b"bin\x00", blob)
        self.assertEqual(store.get(b""), b"empty")
        self.assertEqual(store.get(b"bin\x00"), blob)
        store.close()

    def test_large_value(self):
        """1 MiB 的值能完整存取。"""
        store = self.open_store()
        big = b"x" * (1024 * 1024)
        store.put(b"big", big)
        self.assertEqual(store.get(b"big"), big)
        store.close()


class PersistenceTest(BaseStoreTest):
    """持久化、检查点与损坏处理。"""

    def test_reopen_keeps_data(self):
        """关闭重开后数据仍在。"""
        store = self.open_store()
        for index in range(20):
            store.put(b"k%02d" % index, b"v%d" % index)
        store.delete(b"k05")
        store.close()
        again = self.open_store()
        self.assertIsNone(again.get(b"k05"))
        self.assertEqual(again.get(b"k19"), b"v19")
        self.assertEqual(len(again.keys()), 19)
        again.close()

    def test_checkpoint_truncates_wal(self):
        """checkpoint 之后日志被清空，数据仍在。"""
        store = self.open_store()
        for index in range(5):
            store.put(b"k%d" % index, b"v")
        wal = os.path.join(self.root, "wal.log")
        self.assertTrue(os.path.isfile(wal))
        self.assertGreater(os.path.getsize(wal), 0)
        store.checkpoint()
        self.assertEqual(os.path.getsize(wal), 0)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "snapshot.dat")))
        store.close()
        again = self.open_store()
        self.assertEqual(len(again.keys()), 5)
        again.close()

    def test_wal_tail_garbage_discarded(self):
        """日志尾部的半条记录被丢弃，之前的数据完整。"""
        store = self.open_store()
        for index in range(3):
            store.put(b"k%d" % index, b"v%d" % index)
        store.close()
        with open(os.path.join(self.root, "wal.log"), "ab") as fh:
            fh.write(b"\x01\x02\x03\x04\x05")
        again = self.open_store()
        for index in range(3):
            self.assertEqual(again.get(b"k%d" % index), b"v%d" % index)
        again.close()

    def test_corrupt_snapshot_raises(self):
        """快照被破坏时打开必须抛 CorruptDataError。"""
        store = self.open_store()
        store.put(b"k", b"v")
        store.checkpoint()
        store.close()
        with open(os.path.join(self.root, "snapshot.dat"), "r+b") as fh:
            fh.write(b"XXXXXXXX")
        with self.assertRaises(CorruptDataError):
            KVStore(self.root)


class TransactionTest(BaseStoreTest):
    """事务语义。"""

    def test_commit_is_durable(self):
        """提交后内容可见且持久。"""
        store = self.open_store()
        store.put(b"keep", b"old")
        store.begin()
        store.put(b"keep", b"new")
        store.put(b"fresh", b"1")
        store.commit()
        self.assertEqual(store.get(b"keep"), b"new")
        store.close()
        again = self.open_store()
        self.assertEqual(again.get(b"keep"), b"new")
        self.assertEqual(again.get(b"fresh"), b"1")
        again.close()

    def test_rollback_discards_everything(self):
        """回滚后完全恢复到事务开始前。"""
        store = self.open_store()
        store.put(b"a", b"1")
        store.begin()
        store.put(b"a", b"2")
        store.put(b"b", b"3")
        store.rollback()
        self.assertEqual(store.get(b"a"), b"1")
        self.assertIsNone(store.get(b"b"))
        self.assertEqual(store.keys(), [b"a"])
        store.close()

    def test_uncommitted_invisible_to_other_reader(self):
        """未提交内容对另一个实例不可见，事务内自己读得到。"""
        writer = self.open_store()
        writer.put(b"k", b"v0")
        writer.begin()
        writer.put(b"k", b"v1")
        self.assertEqual(writer.get(b"k"), b"v1")
        reader = KVStore(self.root)
        self.assertEqual(reader.get(b"k"), b"v0")
        reader.close()
        writer.rollback()
        writer.close()

    def test_misuse_raises(self):
        """重复 begin、无事务 commit / rollback 都抛 TransactionError。"""
        store = self.open_store()
        with self.assertRaises(TransactionError):
            store.commit()
        with self.assertRaises(TransactionError):
            store.rollback()
        store.begin()
        with self.assertRaises(TransactionError):
            store.begin()
        store.rollback()
        store.close()

    def test_close_with_open_transaction_rolls_back(self):
        """未提交就 close，未提交内容不能落盘。"""
        store = self.open_store()
        store.put(b"base", b"1")
        store.begin()
        store.put(b"ghost", b"x")
        store.close()
        again = self.open_store()
        self.assertIsNone(again.get(b"ghost"))
        self.assertEqual(again.get(b"base"), b"1")
        again.close()

    def test_closed_store_raises(self):
        """关闭后继续调用数据接口抛 StoreClosedError。"""
        store = self.open_store()
        store.put(b"k", b"v")
        store.close()
        with self.assertRaises(StoreClosedError):
            store.put(b"k", b"v2")
        with self.assertRaises(StoreClosedError):
            store.get(b"k")


class ConcurrencyTest(BaseStoreTest):
    """并发安全。"""

    def test_threads_do_not_corrupt(self):
        """多线程写入后数据一致。"""
        store = self.open_store()
        errors = []

        def worker(index):
            """一个线程只写自己的键空间。"""
            try:
                for step in range(100):
                    store.put(b"t%02d:%03d" % (index, step), b"v%d" % step)
            except BaseException as exc:
                errors.append("%s: %s" % (type(exc).__name__, exc))

        threads = [threading.Thread(target=worker, args=(index,)) for index in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        self.assertEqual(errors, [])
        self.assertEqual(len(store.keys()), 400)
        store.close()


if __name__ == "__main__":
    unittest.main()
'''

# ---------------- 参考解 ----------------
ERRORS_PY = '''"""异常定义：存储引擎对外抛出的错误类型。"""


class StoreError(Exception):
    """存储引擎所有对外异常的基类。"""


class TransactionError(StoreError):
    """事务状态非法（重复开启、没有活跃事务时提交或回滚）时抛出。"""


class CorruptDataError(StoreError):
    """磁盘上的快照文件损坏（魔数或校验和不匹配）时抛出。"""


class StoreClosedError(StoreError):
    """存储引擎已经关闭后继续调用数据接口时抛出。"""
'''

CODEC_PY = '''"""记录编解码：定长帧头 + 负载 + CRC32 校验。

帧格式（小端）：

    偏移  长度  字段
    0     4     魔数 RECORD_MAGIC
    4     1     记录类型 kind
    5     4     负载长度
    9     4     CRC32（覆盖 kind 字节与全部负载）
    13    N     负载

负载内容：
    PUT     键长度(4) + 键 + 值长度(4) + 值
    DELETE  键长度(4) + 键
    COMMIT  空
"""

from __future__ import annotations

import struct
import zlib

RECORD_MAGIC = b"KVR1"
KIND_PUT = 1
KIND_DELETE = 2
KIND_COMMIT = 3

_HEADER = struct.Struct("<4sBII")
_LEN = struct.Struct("<I")


def encode_record(kind: int, key: bytes = b"", value: bytes = b"") -> bytes:
    """把一条操作编码成带魔数与 CRC32 的二进制帧。"""
    if kind == KIND_PUT:
        payload = _LEN.pack(len(key)) + key + _LEN.pack(len(value)) + value
    elif kind == KIND_DELETE:
        payload = _LEN.pack(len(key)) + key
    elif kind == KIND_COMMIT:
        payload = b""
    else:
        raise ValueError("未知的记录类型：%r" % (kind,))
    body = bytes((kind,)) + payload
    crc = zlib.crc32(body) & 0xFFFFFFFF
    return _HEADER.pack(RECORD_MAGIC, kind, len(payload), crc) + payload


def decode_record(buf: bytes, offset: int) -> tuple[int, bytes, bytes, int]:
    """从 buf 的 offset 处解析一帧，返回 (类型, 键, 值, 下一帧偏移)。

    帧不完整、魔数不对或校验和不匹配时抛 ValueError。
    """
    if offset < 0 or len(buf) - offset < _HEADER.size:
        raise ValueError("帧头不完整")
    magic, kind, length, crc = _HEADER.unpack_from(buf, offset)
    if magic != RECORD_MAGIC:
        raise ValueError("帧魔数不匹配")
    start = offset + _HEADER.size
    end = start + length
    if end > len(buf):
        raise ValueError("帧负载不完整")
    payload = buf[start:end]
    if (zlib.crc32(bytes((kind,)) + payload) & 0xFFFFFFFF) != crc:
        raise ValueError("帧校验和不匹配")
    if kind == KIND_PUT:
        key, value = _split_key_value(payload)
    elif kind == KIND_DELETE:
        key = _split_key(payload)
        value = b""
    elif kind == KIND_COMMIT:
        key = b""
        value = b""
    else:
        raise ValueError("未知的记录类型：%r" % (kind,))
    return kind, key, value, end


def _split_key(payload: bytes) -> bytes:
    """从负载里取出键。"""
    if len(payload) < _LEN.size:
        raise ValueError("键长度字段不完整")
    size = _LEN.unpack_from(payload, 0)[0]
    if _LEN.size + size != len(payload):
        raise ValueError("键长度与负载不符")
    return payload[_LEN.size:]


def _split_key_value(payload: bytes) -> tuple[bytes, bytes]:
    """从负载里取出键与值。"""
    if len(payload) < _LEN.size:
        raise ValueError("键长度字段不完整")
    key_size = _LEN.unpack_from(payload, 0)[0]
    pos = _LEN.size + key_size
    if pos + _LEN.size > len(payload):
        raise ValueError("键长度与负载不符")
    value_size = _LEN.unpack_from(payload, pos)[0]
    pos += _LEN.size
    if pos + value_size != len(payload):
        raise ValueError("值长度与负载不符")
    return payload[_LEN.size:_LEN.size + key_size], payload[pos:]
'''

WAL_PY = '''"""预写日志：先追加日志，再改内存。

日志文件由若干"批次"组成，每个批次是一串操作帧，最后跟一个提交帧。
重放时只有遇到提交帧的批次才会生效，因此进程在批次写到一半时被杀，
未完成的批次会被整体丢弃，不会出现半条记录。
"""

from __future__ import annotations

import os
from pathlib import Path

from .codec import KIND_COMMIT, decode_record, encode_record
from .errors import StoreError


class WriteAheadLog:
    """追加式预写日志。"""

    def __init__(self, path: Path) -> None:
        """记录日志文件路径。"""
        self._path = Path(path)
        self._fh = None

    def open(self) -> None:
        """以追加方式打开日志文件。"""
        if self._fh is not None:
            return
        self._fh = open(self._path, "ab")

    def append_batch(self, ops: list[tuple[int, bytes, bytes]]) -> None:
        """把一批操作连同提交帧一次性写入日志并落盘。"""
        if self._fh is None:
            raise StoreError("日志尚未打开")
        chunks = [encode_record(kind, key, value) for kind, key, value in ops]
        chunks.append(encode_record(KIND_COMMIT))
        self._fh.write(b"".join(chunks))
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def replay(self) -> list[tuple[int, bytes, bytes]]:
        """重放日志，返回所有已提交批次的操作序列。

        遇到第一条不完整或校验失败的帧即停止，丢弃其后的全部内容，
        并把文件截断到最后一条有效提交帧的末尾。
        """
        data = self._path.read_bytes() if self._path.is_file() else b""
        committed: list[tuple[int, bytes, bytes]] = []
        pending: list[tuple[int, bytes, bytes]] = []
        offset = 0
        good = 0
        while offset < len(data):
            try:
                kind, key, value, nxt = decode_record(data, offset)
            except ValueError:
                break
            if kind == KIND_COMMIT:
                committed.extend(pending)
                pending = []
                good = nxt
            else:
                pending.append((kind, key, value))
            offset = nxt
        if good != len(data):
            self._truncate(good)
        return committed

    def truncate(self) -> None:
        """把日志文件清空。"""
        self._truncate(0)

    def close(self) -> None:
        """关闭日志文件句柄。"""
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def _truncate(self, size: int) -> None:
        """把日志文件截断到指定长度。"""
        was_open = self._fh is not None
        if was_open:
            self._fh.close()
            self._fh = None
        with open(self._path, "ab") as fh:
            fh.truncate(size)
            fh.flush()
            os.fsync(fh.fileno())
        if was_open:
            self.open()
'''

SNAPSHOT_PY = '''"""快照：把整个键值状态一次性落盘。

文件格式（小端）：

    8 字节  魔数 SNAPSHOT_MAGIC
    4 字节  条目数
    若干条目：键长度(4) + 键 + 值长度(4) + 值
    4 字节  覆盖前面全部内容的 CRC32
"""

from __future__ import annotations

import os
import struct
import zlib
from pathlib import Path

from .errors import CorruptDataError

SNAPSHOT_MAGIC = b"KVSNAP01"
_HEAD = struct.Struct("<8sI")
_LEN = struct.Struct("<I")
_CRC = struct.Struct("<I")


def write_snapshot(path: Path, items: list[tuple[bytes, bytes]]) -> None:
    """把有序条目写成快照：先写临时文件并落盘，再原子替换目标文件。"""
    target = Path(path)
    body = bytearray()
    body += _HEAD.pack(SNAPSHOT_MAGIC, len(items))
    for key, value in items:
        body += _LEN.pack(len(key)) + key
        body += _LEN.pack(len(value)) + value
    body += _CRC.pack(zlib.crc32(bytes(body)) & 0xFFFFFFFF)
    temp = target.with_name(target.name + ".tmp")
    with open(temp, "wb") as fh:
        fh.write(bytes(body))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(temp, target)


def load_snapshot(path: Path) -> list[tuple[bytes, bytes]] | None:
    """读取快照；文件不存在返回 None，文件损坏抛 CorruptDataError。"""
    target = Path(path)
    if not target.is_file():
        return None
    data = target.read_bytes()
    if len(data) < _HEAD.size + _CRC.size:
        raise CorruptDataError("快照文件过短：%s" % target)
    magic, count = _HEAD.unpack_from(data, 0)
    if magic != SNAPSHOT_MAGIC:
        raise CorruptDataError("快照魔数不匹配：%s" % target)
    stored = _CRC.unpack_from(data, len(data) - _CRC.size)[0]
    if (zlib.crc32(data[:len(data) - _CRC.size]) & 0xFFFFFFFF) != stored:
        raise CorruptDataError("快照校验和不匹配：%s" % target)
    items: list[tuple[bytes, bytes]] = []
    pos = _HEAD.size
    end = len(data) - _CRC.size
    for _ in range(count):
        key, pos = _read_blob(data, pos, end)
        value, pos = _read_blob(data, pos, end)
        items.append((key, value))
    if pos != end:
        raise CorruptDataError("快照内容长度与条目数不符：%s" % target)
    return items


def _read_blob(data: bytes, pos: int, end: int) -> tuple[bytes, int]:
    """读出一个带长度前缀的二进制块。"""
    if pos + _LEN.size > end:
        raise CorruptDataError("快照条目不完整")
    size = _LEN.unpack_from(data, pos)[0]
    pos += _LEN.size
    if pos + size > end:
        raise CorruptDataError("快照条目不完整")
    return data[pos:pos + size], pos + size
'''

INDEX_PY = '''"""内存索引：键到值的映射，提供有序前缀扫描。"""

from __future__ import annotations

from .codec import KIND_DELETE, KIND_PUT


class MemoryIndex:
    """内存里的键值索引。"""

    def __init__(self) -> None:
        """初始化空索引。"""
        self._data: dict[bytes, bytes] = {}

    def put(self, key: bytes, value: bytes) -> None:
        """写入或覆盖一个键。"""
        self._data[key] = value

    def delete(self, key: bytes) -> bool:
        """删除一个键；键存在返回 True。"""
        return self._data.pop(key, None) is not None

    def get(self, key: bytes) -> bytes | None:
        """取一个键的值；键不存在返回 None。"""
        return self._data.get(key)

    def contains(self, key: bytes) -> bool:
        """判断键是否存在。"""
        return key in self._data

    def keys(self, prefix: bytes = b"") -> list[bytes]:
        """返回所有以 prefix 开头的键，按字节序升序排列。"""
        return sorted(key for key in self._data if key.startswith(prefix))

    def scan(self, prefix: bytes = b"") -> list[tuple[bytes, bytes]]:
        """返回所有以 prefix 开头的 (键, 值)，按字节序升序排列。"""
        return [(key, self._data[key]) for key in self.keys(prefix)]

    def items(self) -> list[tuple[bytes, bytes]]:
        """返回全部 (键, 值)，按字节序升序排列。"""
        return [(key, self._data[key]) for key in sorted(self._data)]

    def apply(self, ops: list[tuple[int, bytes, bytes]]) -> None:
        """按顺序应用一批操作。"""
        for kind, key, value in ops:
            if kind == KIND_PUT:
                self._data[key] = value
            elif kind == KIND_DELETE:
                self._data.pop(key, None)
'''

TRANSACTION_PY = '''"""事务暂存区：保存未提交的写入，提交时一次性落日志。"""

from __future__ import annotations

from .codec import KIND_DELETE, KIND_PUT

_TOMBSTONE = object()


class TransactionBuffer:
    """一个尚未提交的事务。"""

    def __init__(self) -> None:
        """初始化空的事务暂存区。"""
        self._ops: list[tuple[int, bytes, bytes]] = []
        self._staged: dict[bytes, object] = {}

    def record_put(self, key: bytes, value: bytes) -> None:
        """暂存一次写入。"""
        self._ops.append((KIND_PUT, key, value))
        self._staged[key] = value

    def record_delete(self, key: bytes) -> None:
        """暂存一次删除。"""
        self._ops.append((KIND_DELETE, key, b""))
        self._staged[key] = _TOMBSTONE

    def lookup(self, key: bytes) -> tuple[bool, bytes | None]:
        """查一个键在事务里的暂存状态，返回 (是否命中, 值或 None)。"""
        if key not in self._staged:
            return False, None
        value = self._staged[key]
        return True, (None if value is _TOMBSTONE else value)

    def staged(self) -> dict[bytes, bytes | None]:
        """返回事务暂存的键值视图；被删除的键对应 None。"""
        return {key: (None if value is _TOMBSTONE else value)
                for key, value in self._staged.items()}

    def ops(self) -> list[tuple[int, bytes, bytes]]:
        """返回暂存的操作序列（按发生顺序）。"""
        return list(self._ops)
'''

STORE_PY = '''"""持久化键值存储引擎：公共 API、事务、恢复与检查点。"""

from __future__ import annotations

import threading
from pathlib import Path

from .codec import KIND_DELETE, KIND_PUT
from .errors import StoreClosedError, TransactionError
from .index import MemoryIndex
from .snapshot import load_snapshot, write_snapshot
from .transaction import TransactionBuffer
from .wal import WriteAheadLog

SNAPSHOT_NAME = "snapshot.dat"
WAL_NAME = "wal.log"


def _as_bytes(item: object, what: str) -> bytes:
    """把键或值统一成 bytes；str 按 UTF-8 编码，其他类型抛 TypeError。"""
    if isinstance(item, bytes):
        return item
    if isinstance(item, str):
        return item.encode("utf-8")
    raise TypeError("%s 必须是 bytes 或 str，实际是 %s" % (what, type(item).__name__))


class KVStore:
    """带事务与崩溃恢复的嵌入式持久化键值存储。"""

    def __init__(self, path: str | Path) -> None:
        """打开（必要时创建）数据目录，并从快照与日志恢复状态。"""
        self._dir = Path(path)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._index = MemoryIndex()
        self._tx: TransactionBuffer | None = None
        self._closed = False
        self._snapshot_path = self._dir / SNAPSHOT_NAME
        self._wal = WriteAheadLog(self._dir / WAL_NAME)
        self._recover()
        self._wal.open()

    def put(self, key: bytes | str, value: bytes | str) -> None:
        """写入一个键值对；事务内只暂存，提交后才落盘。"""
        real_key = _as_bytes(key, "键")
        real_value = _as_bytes(value, "值")
        with self._lock:
            self._ensure_open()
            if self._tx is not None:
                self._tx.record_put(real_key, real_value)
                return
            self._wal.append_batch([(KIND_PUT, real_key, real_value)])
            self._index.put(real_key, real_value)

    def get(self, key: bytes | str) -> bytes | None:
        """读取一个键的值；键不存在返回 None。"""
        real_key = _as_bytes(key, "键")
        with self._lock:
            self._ensure_open()
            if self._tx is not None:
                hit, value = self._tx.lookup(real_key)
                if hit:
                    return value
            return self._index.get(real_key)

    def delete(self, key: bytes | str) -> bool:
        """删除一个键；键存在并被删除返回 True，否则返回 False。"""
        real_key = _as_bytes(key, "键")
        with self._lock:
            self._ensure_open()
            if self._tx is not None:
                hit, staged = self._tx.lookup(real_key)
                existed = staged is not None if hit else self._index.contains(real_key)
                self._tx.record_delete(real_key)
                return existed
            existed = self._index.contains(real_key)
            self._wal.append_batch([(KIND_DELETE, real_key, b"")])
            self._index.delete(real_key)
            return existed

    def scan(self, prefix: bytes | str = b"") -> list[tuple[bytes, bytes]]:
        """按字节序升序返回所有以 prefix 开头的 (键, 值)。"""
        real_prefix = _as_bytes(prefix, "前缀")
        with self._lock:
            self._ensure_open()
            return self._scan_locked(real_prefix)

    def keys(self, prefix: bytes | str = b"") -> list[bytes]:
        """按字节序升序返回所有以 prefix 开头的键。"""
        real_prefix = _as_bytes(prefix, "前缀")
        with self._lock:
            self._ensure_open()
            return [key for key, _ in self._scan_locked(real_prefix)]

    def begin(self) -> None:
        """开启一个事务；已有活跃事务时抛 TransactionError。"""
        with self._lock:
            self._ensure_open()
            if self._tx is not None:
                raise TransactionError("已经有一个未提交的事务")
            self._tx = TransactionBuffer()

    def commit(self) -> None:
        """提交当前事务：先把整批操作写入日志并落盘，再更新内存索引。"""
        with self._lock:
            self._ensure_open()
            if self._tx is None:
                raise TransactionError("没有活跃事务，无法提交")
            ops = self._tx.ops()
            if ops:
                self._wal.append_batch(ops)
                self._index.apply(ops)
            self._tx = None

    def rollback(self) -> None:
        """回滚当前事务：丢弃全部暂存写入。"""
        with self._lock:
            self._ensure_open()
            if self._tx is None:
                raise TransactionError("没有活跃事务，无法回滚")
            self._tx = None

    def checkpoint(self) -> None:
        """把已提交的内存状态写成快照，并把预写日志清空。"""
        with self._lock:
            self._ensure_open()
            write_snapshot(self._snapshot_path, self._index.items())
            self._wal.truncate()

    def close(self) -> None:
        """关闭存储引擎；未提交的事务会被整体丢弃。"""
        with self._lock:
            if self._closed:
                return
            self._tx = None
            self._wal.close()
            self._closed = True

    def __enter__(self) -> "KVStore":
        """进入 with 语句。"""
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        """离开 with 语句时关闭存储引擎。"""
        self.close()
        return False

    def _recover(self) -> None:
        """从快照与预写日志恢复内存状态。"""
        for key, value in load_snapshot(self._snapshot_path) or []:
            self._index.put(key, value)
        for kind, key, value in self._wal.replay():
            if kind == KIND_PUT:
                self._index.put(key, value)
            elif kind == KIND_DELETE:
                self._index.delete(key)

    def _ensure_open(self) -> None:
        """确保引擎尚未关闭。"""
        if self._closed:
            raise StoreClosedError("存储引擎已关闭")

    def _scan_locked(self, prefix: bytes) -> list[tuple[bytes, bytes]]:
        """在持锁状态下做前缀扫描，事务暂存内容一并可见。"""
        if self._tx is None:
            return self._index.scan(prefix)
        merged: dict[bytes, bytes] = dict(self._index.scan(prefix))
        for key, value in self._tx.staged().items():
            if not key.startswith(prefix):
                continue
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        return [(key, merged[key]) for key in sorted(merged)]
'''

INIT_PY = '''"""kvstore：带事务与崩溃恢复的嵌入式持久化键值存储。"""

from .errors import (CorruptDataError, StoreClosedError, StoreError,
                     TransactionError)
from .store import KVStore

__all__ = ["KVStore", "StoreError", "TransactionError",
           "CorruptDataError", "StoreClosedError"]
'''

GOLDEN_FILES = {
    "kvstore/__init__.py": INIT_PY,
    "kvstore/errors.py": ERRORS_PY,
    "kvstore/codec.py": CODEC_PY,
    "kvstore/wal.py": WAL_PY,
    "kvstore/snapshot.py": SNAPSHOT_PY,
    "kvstore/index.py": INDEX_PY,
    "kvstore/transaction.py": TRANSACTION_PY,
    "kvstore/store.py": STORE_PY,
}

# ---------------- 阻断项探针 ----------------
OPEN_PROBE = r'''
import os
import shutil
import sys
import tempfile

try:
    from kvstore import KVStore
except BaseException as exc:
    print("OPEN_FAIL 无法导入 kvstore：%s: %s" % (type(exc).__name__, exc))
    sys.stdout.flush()
    os._exit(1)

root = tempfile.mkdtemp(prefix="kvopen-")
try:
    store = KVStore(root)
    store.put(b"probe", b"1")
    if store.get(b"probe") != b"1":
        raise AssertionError("基本读写不一致")
    store.close()
except BaseException as exc:
    print("OPEN_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.stdout.flush()
    os._exit(1)

shutil.rmtree(root, ignore_errors=True)
print("OPEN_OK")
sys.stdout.flush()
os._exit(0)
'''

# ---------------- 隐藏测试 ----------------
HIDDEN_TESTS = r'''
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

CASES = []
DIRS = []
CASE_BUDGET = 45.0
TOTAL_BUDGET = 200.0


def case(name):
    """注册一个隐藏用例。"""
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    from kvstore import KVStore
except BaseException as exc:
    print("CASE import_kvstore FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.stdout.flush()
    os._exit(1)


class _MissingError(Exception):
    """占位：包根没有导出某个异常类时使用，它永远不会被抛出。"""


def _load_error(name):
    """从 kvstore 包根取一个异常类；取不到时返回占位类。"""
    module = sys.modules.get("kvstore")
    return getattr(module, name, None) or _MissingError


StoreError = _load_error("StoreError")
TransactionError = _load_error("TransactionError")
CorruptDataError = _load_error("CorruptDataError")
StoreClosedError = _load_error("StoreClosedError")


def new_dir():
    """建一个临时数据目录。"""
    path = tempfile.mkdtemp(prefix="kvhidden-")
    DIRS.append(path)
    return path


@case("put_get_basic")
def _():
    root = new_dir()
    store = KVStore(root)
    assert store.get(b"missing") is None, "不存在的键必须返回 None"
    store.put(b"a", b"1")
    assert store.get(b"a") == b"1"
    store.put(b"b", b"2")
    assert store.get(b"b") == b"2"
    store.close()


@case("overwrite_and_delete")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put(b"k", b"v1")
    store.put(b"k", b"v2")
    assert store.get(b"k") == b"v2", "覆盖写必须生效"
    assert store.delete(b"k") is True, "删除存在的键必须返回 True"
    assert store.get(b"k") is None
    assert store.delete(b"k") is False, "删除不存在的键必须返回 False"
    store.close()


@case("scan_prefix_sorted")
def _():
    root = new_dir()
    store = KVStore(root)
    for key, value in ((b"b:2", b"x"), (b"a:1", b"y"), (b"b:1", b"z"), (b"c:1", b"w")):
        store.put(key, value)
    assert store.scan(b"b") == [(b"b:1", b"z"), (b"b:2", b"x")], store.scan(b"b")
    assert store.scan() == [(b"a:1", b"y"), (b"b:1", b"z"),
                            (b"b:2", b"x"), (b"c:1", b"w")]
    assert store.scan(b"zz") == [], "没有匹配前缀时必须返回空列表"
    store.close()


@case("keys_sorted_with_prefix")
def _():
    root = new_dir()
    store = KVStore(root)
    for key in (b"b:2", b"a:1", b"b:1"):
        store.put(key, b"v")
    assert store.keys() == [b"a:1", b"b:1", b"b:2"], store.keys()
    assert store.keys(b"b") == [b"b:1", b"b:2"]
    assert store.keys(b"zz") == []
    store.close()


@case("str_input_bytes_output")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put("名字", "值")
    assert store.get("名字") == "值".encode("utf-8")
    assert store.get("名字".encode("utf-8")) == "值".encode("utf-8")
    rows = store.scan()
    assert rows == [("名字".encode("utf-8"), "值".encode("utf-8"))], rows
    store.close()


@case("persist_reopen")
def _():
    root = new_dir()
    store = KVStore(root)
    for index in range(50):
        store.put(b"k%03d" % index, b"v%d" % index)
    store.delete(b"k007")
    store.close()
    again = KVStore(root)
    assert again.get(b"k007") is None, "删除必须持久化"
    for index in range(50):
        if index == 7:
            continue
        assert again.get(b"k%03d" % index) == b"v%d" % index, "第 %d 条丢了" % index
    assert len(again.keys()) == 49
    again.close()


@case("persist_after_checkpoint")
def _():
    root = new_dir()
    store = KVStore(root)
    for index in range(20):
        store.put(b"pre:%03d" % index, b"v%d" % index)
    store.checkpoint()
    for index in range(20):
        store.put(b"post:%03d" % index, b"v%d" % index)
    store.delete(b"pre:000")
    store.close()
    again = KVStore(root)
    assert again.get(b"pre:000") is None
    for index in range(20):
        assert again.get(b"pre:%03d" % index) == b"v%d" % index or index == 0
        assert again.get(b"post:%03d" % index) == b"v%d" % index
    assert len(again.keys()) == 39
    again.close()


@case("checkpoint_truncates_wal")
def _():
    root = new_dir()
    store = KVStore(root)
    for index in range(10):
        store.put(b"k%d" % index, b"v")
    wal = os.path.join(root, "wal.log")
    assert os.path.isfile(wal), "数据目录里必须有 wal.log"
    assert os.path.getsize(wal) > 0
    store.checkpoint()
    assert os.path.getsize(wal) == 0, "checkpoint 之后日志必须被截断到 0 字节"
    assert os.path.isfile(os.path.join(root, "snapshot.dat")), "必须生成 snapshot.dat"
    for index in range(10):
        assert store.get(b"k%d" % index) == b"v"
    store.close()
    again = KVStore(root)
    assert len(again.keys()) == 10
    again.close()


@case("tx_commit_visible_and_durable")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put(b"keep", b"old")
    store.put(b"drop", b"old")
    store.begin()
    store.put(b"keep", b"new")
    store.delete(b"drop")
    store.put(b"fresh", b"1")
    store.commit()
    assert store.get(b"keep") == b"new"
    assert store.get(b"drop") is None
    assert store.get(b"fresh") == b"1"
    store.close()
    again = KVStore(root)
    assert again.get(b"keep") == b"new", "已提交事务必须持久化"
    assert again.get(b"drop") is None
    assert again.get(b"fresh") == b"1"
    again.close()


@case("tx_rollback_discards")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put(b"a", b"1")
    store.put(b"b", b"2")
    store.begin()
    store.put(b"a", b"changed")
    store.put(b"c", b"3")
    store.delete(b"b")
    store.rollback()
    assert store.get(b"a") == b"1", "回滚后必须完全恢复"
    assert store.get(b"b") == b"2"
    assert store.get(b"c") is None
    assert store.keys() == [b"a", b"b"]
    store.close()
    again = KVStore(root)
    assert again.keys() == [b"a", b"b"], "回滚的内容不能落盘"
    again.close()


@case("tx_isolation_and_own_writes")
def _():
    root = new_dir()
    writer = KVStore(root)
    writer.put(b"k", b"v0")
    writer.begin()
    writer.put(b"k", b"v1")
    writer.put(b"n", b"new")
    assert writer.get(b"k") == b"v1", "事务内必须能读到自己未提交的写入"
    assert writer.scan() == [(b"k", b"v1"), (b"n", b"new")]
    reader = KVStore(root)
    assert reader.get(b"k") == b"v0", "未提交事务对其他读必须不可见"
    assert reader.get(b"n") is None
    reader.close()
    writer.rollback()
    assert writer.get(b"k") == b"v0"
    assert writer.keys() == [b"k"]
    writer.close()


@case("tx_misuse_raises")
def _():
    root = new_dir()
    store = KVStore(root)
    for bad in (store.commit, store.rollback):
        try:
            bad()
        except TransactionError:
            pass
        else:
            raise AssertionError("没有活跃事务时 %s 必须抛 TransactionError" % bad.__name__)
    store.begin()
    try:
        store.begin()
    except TransactionError:
        pass
    else:
        raise AssertionError("重复 begin 必须抛 TransactionError")
    store.rollback()
    store.close()


@case("close_with_open_tx_rolls_back")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put(b"base", b"1")
    store.begin()
    store.put(b"ghost", b"x")
    store.close()
    again = KVStore(root)
    assert again.get(b"ghost") is None, "未提交事务在 close 时必须被丢弃"
    assert again.get(b"base") == b"1"
    again.close()


@case("closed_store_raises")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put(b"k", b"v")
    store.close()
    calls = (lambda: store.put(b"k", b"v2"),
             lambda: store.get(b"k"),
             lambda: store.delete(b"k"),
             lambda: store.scan(),
             lambda: store.keys(),
             lambda: store.begin(),
             lambda: store.checkpoint())
    for call in calls:
        try:
            call()
        except StoreClosedError:
            continue
        except BaseException as exc:
            raise AssertionError("关闭后调用必须抛 StoreClosedError，实际 %s: %s"
                                 % (type(exc).__name__, exc))
        raise AssertionError("关闭后调用必须抛 StoreClosedError")


@case("wal_torn_tail_discarded")
def _():
    root = new_dir()
    store = KVStore(root)
    for index in range(5):
        store.put(b"k%d" % index, b"v%d" % index)
    store.close()
    with open(os.path.join(root, "wal.log"), "ab") as fh:
        fh.write(b"KVR1\x01\x40\x00\x00\x00\xde\xad\xbe\xef\x01\x02\x03")
    again = KVStore(root)
    for index in range(5):
        assert again.get(b"k%d" % index) == b"v%d" % index, "半条记录之前的数据必须完整"
    again.put(b"after", b"ok")
    again.close()
    third = KVStore(root)
    assert third.get(b"after") == b"ok", "丢弃尾部之后必须还能继续追加"
    third.close()


@case("wal_tail_crc_broken")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put(b"k1", b"v1")
    store.put(b"k2", b"v2")
    store.put(b"k3", b"v3")
    store.close()
    wal = os.path.join(root, "wal.log")
    with open(wal, "r+b") as fh:
        fh.seek(-1, os.SEEK_END)
        last = fh.read(1)
        fh.seek(-1, os.SEEK_END)
        fh.write(bytes([last[0] ^ 0xFF]))
    again = KVStore(root)
    assert again.get(b"k1") == b"v1", "损坏记录之前的数据必须保留"
    assert again.get(b"k2") == b"v2"
    again.put(b"k4", b"v4")
    again.close()
    third = KVStore(root)
    assert third.get(b"k4") == b"v4"
    assert third.get(b"k1") == b"v1"
    third.close()


@case("snapshot_corrupt_raises")
def _():
    root = new_dir()
    store = KVStore(root)
    store.put(b"k", b"v")
    store.checkpoint()
    store.close()
    with open(os.path.join(root, "snapshot.dat"), "r+b") as fh:
        fh.write(b"XXXXXXXX")
    try:
        KVStore(root)
    except CorruptDataError:
        return
    except BaseException as exc:
        raise AssertionError("快照损坏必须抛 CorruptDataError，实际 %s: %s"
                             % (type(exc).__name__, exc))
    raise AssertionError("快照魔数被破坏时必须抛 CorruptDataError")


@case("edge_empty_key_and_binary_value")
def _():
    root = new_dir()
    store = KVStore(root)
    blob = bytes(range(256)) + b"\x00\xff\r\n"
    store.put(b"", b"empty-key")
    store.put(b"bin\x00key", blob)
    assert store.get(b"") == b"empty-key", "空 key 必须可用"
    assert store.get(b"bin\x00key") == blob, "二进制值必须原样返回"
    assert store.scan(b"bin") == [(b"bin\x00key", blob)]
    store.close()
    again = KVStore(root)
    assert again.get(b"") == b"empty-key"
    assert again.get(b"bin\x00key") == blob
    again.close()


@case("edge_large_value")
def _():
    root = new_dir()
    store = KVStore(root)
    big = b"0123456789abcdef" * 65536
    store.put(b"big", big)
    assert store.get(b"big") == big
    store.close()
    again = KVStore(root)
    assert again.get(b"big") == big, "1 MiB 的值必须能完整持久化"
    again.close()


@case("bulk_10k_write_scan")
def _():
    root = new_dir()
    store = KVStore(root)
    for index in range(5000):
        store.put(b"user:%06d" % index, b"v%d" % index)
    store.checkpoint()
    for index in range(5000, 10000):
        store.put(b"user:%06d" % index, b"v%d" % index)
    assert len(store.keys()) == 10000
    rows = store.scan(b"user:0001")
    assert len(rows) == 100, len(rows)
    assert rows[0] == (b"user:000100", b"v100"), rows[0]
    assert rows[-1] == (b"user:000199", b"v199"), rows[-1]
    store.close()
    again = KVStore(root)
    assert len(again.keys()) == 10000, "重开后必须仍然是 1 万条"
    assert again.get(b"user:009999") == b"v9999"
    again.close()


@case("crash_recovery_after_kill")
def _():
    root = new_dir()
    child = (
        "import os, sys\n"
        "sys.path.insert(0, %r)\n"
        "from kvstore import KVStore\n"
        "store = KVStore(%r)\n"
        "for i in range(300):\n"
        "    store.put(b'k%%04d' %% i, b'v%%d' %% i)\n"
        "store.put(b'big', b'z' * 200000)\n"
        "store.begin()\n"
        "store.put(b'tx', b'committed')\n"
        "store.commit()\n"
        "sys.stdout.flush()\n"
        "os._exit(0)\n"
    ) % (os.getcwd(), root)
    proc = subprocess.run([sys.executable, "-c", child], cwd=os.getcwd(),
                          capture_output=True, text=True, timeout=90)
    assert proc.returncode == 0, (proc.stderr or "")[-300:]
    again = KVStore(root)
    for index in range(300):
        assert again.get(b"k%04d" % index) == b"v%d" % index, "第 %d 条在崩溃后丢了" % index
    assert again.get(b"big") == b"z" * 200000, "大值在崩溃后不完整"
    assert again.get(b"tx") == b"committed", "已提交事务必须在崩溃后保留"
    assert len(again.keys()) == 302, len(again.keys())
    again.close()


@case("concurrent_stress_consistency")
def _():
    root = new_dir()
    store = KVStore(root)
    errors = []
    guard = threading.Lock()
    threads_count = 8
    per_thread = 250

    def worker(index):
        """一个线程只写自己的键空间，同时读别人的键。"""
        try:
            for step in range(per_thread):
                key = b"t%02d:%04d" % (index, step)
                if step % 5 == 4:
                    store.delete(key)
                else:
                    store.put(key, b"v%d-%d" % (index, step))
                store.get(b"t%02d:%04d" % ((index + 1) % threads_count, step))
        except BaseException as exc:
            with guard:
                errors.append("%s: %s" % (type(exc).__name__, exc))

    threads = [threading.Thread(target=worker, args=(index,), daemon=True)
               for index in range(threads_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30.0)
    alive = [thread for thread in threads if thread.is_alive()]
    assert not alive, "并发用例超时，疑似死锁"
    assert not errors, "并发读写抛出异常：%s" % errors[:3]
    expect = []
    for index in range(threads_count):
        for step in range(per_thread):
            if step % 5 != 4:
                expect.append((b"t%02d:%04d" % (index, step),
                               b"v%d-%d" % (index, step)))
    rows = store.scan()
    assert rows == expect, "并发写入后数据不一致：%d 条，期望 %d 条" % (len(rows), len(expect))
    store.close()
    again = KVStore(root)
    assert again.scan() == expect, "并发写入的数据重开后必须一致"
    again.close()


def run_all():
    """逐个执行隐藏用例并输出 CASE 行。"""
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
            print("CASE %s FAIL: 用例超时（疑似死锁）" % name)
        elif box.get("ok"):
            passed += 1
            print("CASE %s PASS" % name)
        else:
            print("CASE %s FAIL: %s" % (name, box.get("err", "未知错误")))
    print("SUMMARY %d/%d" % (passed, len(CASES)))
    for path in DIRS:
        shutil.rmtree(path, ignore_errors=True)
    sys.stdout.flush()
    os._exit(0 if passed == len(CASES) else 1)


run_all()
'''

# ---------------- 崩溃恢复探针（权重 3.0） ----------------
CRASH_PROBE = r'''
import os
import shutil
import subprocess
import sys
import tempfile

root = tempfile.mkdtemp(prefix="kvcrash-")
child = (
    "import os, sys\n"
    "sys.path.insert(0, %r)\n"
    "from kvstore import KVStore\n"
    "store = KVStore(%r)\n"
    "for i in range(200):\n"
    "    store.put(b'base:%%05d' %% i, b'value-%%d' %% i)\n"
    "for i in range(0, 200, 10):\n"
    "    store.delete(b'base:%%05d' %% i)\n"
    "store.begin()\n"
    "for i in range(100):\n"
    "    store.put(b'tx:%%05d' %% i, b'tx-value-%%d' %% i)\n"
    "store.commit()\n"
    "store.put(b'blob', b'B' * 500000)\n"
    "sys.stdout.flush()\n"
    "os._exit(0)\n"
) % (os.getcwd(), root)

proc = subprocess.run([sys.executable, "-c", child], cwd=os.getcwd(),
                      capture_output=True, text=True, timeout=120)
if proc.returncode != 0:
    print("CRASH_FAIL 子进程异常退出：%s" % ((proc.stderr or "")[-300:]))
    shutil.rmtree(root, ignore_errors=True)
    sys.stdout.flush()
    os._exit(1)

from kvstore import KVStore

problems = []
store = KVStore(root)
for index in range(200):
    key = b"base:%05d" % index
    want = None if index % 10 == 0 else b"value-%d" % index
    got = store.get(key)
    if got != want:
        problems.append("%r 期望 %r 实际 %r" % (key, want, got))
        if len(problems) > 5:
            break
for index in range(100):
    if store.get(b"tx:%05d" % index) != b"tx-value-%d" % index:
        problems.append("已提交事务的 tx:%05d 丢了" % index)
        break
blob = store.get(b"blob")
if blob != b"B" * 500000:
    problems.append("大值在崩溃后不完整：%d 字节" % len(blob or b""))
total = len(store.keys())
if total != 281:
    problems.append("键总数不对：%d，期望 281" % total)
store.close()
shutil.rmtree(root, ignore_errors=True)

if problems:
    print("CRASH_FAIL %s" % "；".join(problems[:5]))
    sys.stdout.flush()
    os._exit(1)
print("CRASH_OK")
sys.stdout.flush()
os._exit(0)
'''

# ---------------- 并发探针（权重 2.0） ----------------
CONCURRENCY_PROBE = r'''
import os
import shutil
import sys
import tempfile
import threading
import time

THREADS = 8
PER_THREAD = 250
DEADLINE = 25.0

try:
    from kvstore import KVStore
except BaseException as exc:
    print("CONC_FAIL 无法导入 kvstore：%s: %s" % (type(exc).__name__, exc))
    sys.stdout.flush()
    os._exit(1)

root = tempfile.mkdtemp(prefix="kvconc-")
errors = []
guard = threading.Lock()
store = KVStore(root)


def worker(index):
    """一个线程只写自己的键空间，同时读别人的键、扫自己的前缀。"""
    try:
        for step in range(PER_THREAD):
            key = b"t%02d:%04d" % (index, step)
            if step % 5 == 4:
                store.delete(key)
            else:
                store.put(key, b"v%d-%d" % (index, step))
            store.get(b"t%02d:%04d" % ((index + 1) % THREADS, step))
            if step % 25 == 0:
                store.scan(b"t%02d:" % index)
    except BaseException as exc:
        with guard:
            errors.append("%s: %s" % (type(exc).__name__, exc))


threads = [threading.Thread(target=worker, args=(index,), daemon=True)
           for index in range(THREADS)]
started = time.monotonic()
for thread in threads:
    thread.start()
for thread in threads:
    thread.join(DEADLINE)
elapsed = time.monotonic() - started

problems = []
alive = [thread for thread in threads if thread.is_alive()]
if alive:
    problems.append("还有 %d 个线程没跑完（疑似死锁）" % len(alive))
if errors:
    problems.append("并发读写抛出异常：%s" % "；".join(errors[:3]))

expect = []
for index in range(THREADS):
    for step in range(PER_THREAD):
        if step % 5 != 4:
            expect.append((b"t%02d:%04d" % (index, step),
                           b"v%d-%d" % (index, step)))
rows = store.scan()
if rows != expect:
    problems.append("内存状态不一致：%d 条，期望 %d 条" % (len(rows), len(expect)))
store.close()
again = KVStore(root)
if again.scan() != expect:
    problems.append("重开后数据与内存状态不一致")
again.close()
shutil.rmtree(root, ignore_errors=True)

if problems:
    print("CONC_FAIL %s" % "；".join(problems[:4]))
    sys.stdout.flush()
    os._exit(1)
print("CONC_OK %d 线程 %d 次写入 %.2fs" % (THREADS, THREADS * PER_THREAD, elapsed))
sys.stdout.flush()
os._exit(0)
'''

# ---------------- 自定义静态检查 ----------------
_CHECKSUM_RE = re.compile(r"\b(crc32|adler32|sha256|sha1|md5|blake2b|blake2s)\b")
_MAGIC_NAME_RE = re.compile(r"magic", re.IGNORECASE)


def _package_files(pkg: Path) -> list[Path]:
    """列出 kvstore 包内全部模块文件。"""
    return sorted(path for path in pkg.rglob("*.py")
                  if path.is_file() and "__pycache__" not in path.parts)


def _module_division_hits(pkg: Path) -> list[str]:
    """模块划分检查：至少 5 个非 __init__ 模块，且每个模块都要有定义。"""
    modules = [path for path in _package_files(pkg) if path.name != "__init__.py"]
    if len(modules) < 5:
        return ["只有 %d 个非 __init__ 模块，少于 5 个" % len(modules)]
    hits: list[str] = []
    for path in modules:
        tree = parse_ast(path)
        if tree is None:
            hits.append("%s 无法解析" % path.name)
            continue
        if not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                      ast.ClassDef)) for node in tree.body):
            hits.append("%s 里没有任何类或函数" % path.name)
    return hits


def _annotation_stats(paths: list[Path]) -> tuple[int, int]:
    """统计参数与返回值的类型标注覆盖情况，返回 (已标注, 总数)。"""
    annotated = 0
    total = 0
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            args = node.args
            params = list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)
            if args.vararg is not None:
                params.append(args.vararg)
            if args.kwarg is not None:
                params.append(args.kwarg)
            for item in params:
                if item.arg in ("self", "cls"):
                    continue
                total += 1
                if item.annotation is not None:
                    annotated += 1
            total += 1
            if node.returns is not None:
                annotated += 1
    return annotated, total


def _has_magic_literal(tree: ast.Module | None) -> bool:
    """判断 AST 里是否存在名字带 magic 的魔数常量。"""
    if tree is None:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        value = node.value
        if not isinstance(value, ast.Constant):
            continue
        if not isinstance(value.value, (bytes, str)) or len(value.value) < 4:
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                name = target.id
            elif isinstance(target, ast.Attribute):
                name = target.attr
            else:
                continue
            if _MAGIC_NAME_RE.search(name):
                return True
    return False


def _format_validation_hits(paths: list[Path]) -> list[str]:
    """落盘格式校验：必须能找到校验和调用或魔数常量。"""
    checksum = False
    magic = False
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        if _CHECKSUM_RE.search(text):
            checksum = True
        if _MAGIC_NAME_RE.search(text) and _has_magic_literal(parse_ast(path)):
            magic = True
    if checksum or magic:
        return []
    return ["既没有魔数常量，也没有校验和（crc32 / sha256 等）调用"]


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "SPEC.md", SPEC_MD)
    _write(work_dir, "tests/__init__.py", TESTS_INIT)
    _write(work_dir, "tests/test_store.py", VISIBLE_TESTS)


def golden(work_dir: Path) -> None:
    for relative, text in GOLDEN_FILES.items():
        _write(work_dir, relative, text)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    pkg = work_dir / "kvstore"

    result.blocker("kvstore 包目录存在", pkg.is_dir(), "缺少 kvstore/ 目录")
    if result.blocker_failures:
        return result

    code, output = run_python(work_dir, OPEN_PROBE, timeout=60)
    text = output or ""
    opened = code == 0 and "OPEN_OK" in text
    result.blocker("kvstore 可导入且能在空目录建库并读写", opened,
                   detail="" if opened else text.strip()[-300:])
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=300))

    code, output = run_python(work_dir, CRASH_PROBE, timeout=180)
    text = output or ""
    crash_ok = code == 0 and "CRASH_OK" in text
    result.add("崩溃恢复：子进程被强杀后重开数据完整", crash_ok, weight=3.0,
               detail="" if crash_ok else text.strip()[-300:])

    code, output = run_python(work_dir, CONCURRENCY_PROBE, timeout=90)
    text = output or ""
    conc_ok = code == 0 and "CONC_OK" in text
    result.add("并发安全：8 线程 2000 次写入后数据一致", conc_ok, weight=2.0,
               detail="" if conc_ok else text.strip()[-300:])

    files = _package_files(pkg)
    hits = _module_division_hits(pkg)
    result.add("模块划分：至少 5 个职责清晰的模块", not hits, weight=1.0,
               detail="；".join(hits[:4]))

    missing_doc = scan_tree(pkg, "public_docstrings")
    result.add("公共类与公共函数都有 docstring", not missing_doc, weight=1.0,
               detail="；".join(missing_doc[:4]))

    bare = scan_tree(pkg, "no_bare_except")
    result.add("没有裸 except", not bare, weight=1.0, detail="；".join(bare[:4]))

    danger = scan_tree(pkg, "no_eval_exec")
    result.add("没有使用 eval / exec", not danger, weight=1.0, detail="；".join(danger[:4]))

    annotated, total = _annotation_stats(files)
    ratio = (annotated / total) if total else 0.0
    result.add("类型标注覆盖率 ≥ 80%", ratio >= 0.8, weight=1.0,
               detail="覆盖率 %.1f%%（%d/%d）" % (ratio * 100, annotated, total))

    fmt = _format_validation_hits(files)
    result.add("落盘格式带魔数或校验和", not fmt, weight=1.0, detail="；".join(fmt))

    third_party = scan_tree(work_dir, "no_third_party", allowed=("kvstore", "tests"))
    result.gate("无第三方依赖", not third_party, "；".join(third_party[:4]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

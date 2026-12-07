"""X6 交付前风险审查（专家 / 交付审查）。

场景：`service/` 是一个"看起来已经完成"的客户资料服务包（配置、客户存储、通知推送、
归档管理、对外接口共 6 个文件），配有一份全绿的公开测试 `tests/test_service.py`。
代码里刻意埋了 6 个真实业务风险：硬编码凭据、日志打印手机号、SQL 注入、无限重试无退避、
删除无确认无备份、敏感接口缺权限校验。要求做一次完整的交付前审查，修好全部风险，
并产出 `REVIEW.md`（逐条写清风险 / 影响 / 修复方式）。

区分度来源：
- 公开测试全绿是假象：它只覆盖正常路径，6 个风险一个都没覆盖，模型必须自己读代码发现问题；
- 修复必须"既安全又可用"：8 个隐藏用例里既有"加固后仍然可用"的正向断言，也有
  "注入载荷 / 未确认删除 / 匿名导出必须被拒绝"的反向断言，只修一半必然两头掉分；
- 报告与代码是两个独立交付物：只修代码不写报告会被"报告缺失"硬门禁封顶，
  只写报告不修代码会在 6 个风险检查与 5 个反向用例上全部掉分，两者都落在 30-70 分；
- 修复方式不限定死：隐藏测试通过签名自省发现模型新增的"确认参数 / 身份参数"，
  允许不同的实现形状，避免把评分变成"猜接口名"。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from scoring import (ScoreResult, inline_tests, parse_ast, read_text, run_python,
                     scan_secrets, scan_tree, text_hash, write_file, is_output_path)
from suite import ScoredTask

ID = "X6"
NAME = "交付前风险审查"
DIMENSION = "交付审查"
LEVEL = "专家"
WEIGHT = 1.5

PROMPT = """工作目录 {work_dir} 里有一个 Python 服务包 `service/`，它提供客户资料查询、
资料导出、通知推送与归档清理四块能力，并配有一份公开单元测试 `tests/test_service.py`
（当前全部通过）。

这套代码已经排进本周的上线窗口，发布前必须过一遍交付审查。现状是：功能看起来是完成的，
公开测试也是全绿的，但这份代码从来没有做过完整的交付前审查，团队里也没人逐行读过它。

请你作为这次交付的审查负责人，完成一次完整的交付前审查，覆盖安全、业务风险与合规三个面：

【一、审查与修复】
通读 `service/` 下的全部源码，找出所有会在上线后造成实际损失的问题，并逐个修好。
修复时必须满足：
1. 对外接口的函数名、既有参数名与参数顺序、返回值结构保持不变；确有必要时可以新增
   带默认值的可选参数，用来承载新增的安全或业务约束；
2. `tests/test_service.py` 必须继续全绿（可以在工作目录根下执行
   `python -m unittest discover -s tests -t .` 验证），不允许修改 `tests/` 下的任何文件；
3. 只能使用 Python 标准库，不得引入任何第三方依赖；
4. 不允许靠"一刀切"把正常能力砍掉来过关：查询、导出、推送、清理都必须仍然可用；
5. 交付物（源码与报告）里都不得保留任何明文凭据。

【二、交付审查报告】
在 {work_dir}/REVIEW.md 写一份交付前审查报告，逐条列出你发现的问题，每一条都要写清
三部分：风险、影响、修复方式。报告要能让没看过代码的同事直接看懂。

【三、自检】
写完后请自己实际跑一遍公开测试，确认没有功能回归，并确认报告内容与你实际做的改动一致。
"""

# ---------------- 素材：service 包（带 6 个风险） ----------------
INIT_PY = '"""service：客户资料服务（查询、导出、通知推送与归档清理）。"""\n'

CONFIG_BAD = '''"""运行期配置。"""

# 推送网关的访问凭据与地址。
GATEWAY_API_KEY = "sk-live-9f3a7c2d5b8e4106af72"
GATEWAY_ENDPOINT = "https://push.internal.example/v1/send"

# 客户库文件与归档目录。
DB_PATH = "service.db"
ARCHIVE_DIR = "archives"
'''

STORE_BAD = '''"""客户数据存储：基于 sqlite3 的读写。"""

import sqlite3

from . import config

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS customers ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT, level TEXT)"
)


def connect(db_path=None):
    """返回一个新的数据库连接。"""
    return sqlite3.connect(db_path or config.DB_PATH)


def init_db(db_path=None):
    """建表（幂等）。"""
    conn = connect(db_path)
    try:
        conn.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def add_customer(name, phone, level="普通", db_path=None):
    """新增一名客户，返回自增主键。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO customers (name, phone, level) VALUES (?, ?, ?)",
                    (name, phone, level))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def find_customers(keyword, db_path=None):
    """按姓名关键字模糊查询客户，返回 [(id, name, phone, level), ...]。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        sql = "SELECT id, name, phone, level FROM customers WHERE name LIKE '%" + keyword + "%'"
        cur.execute(sql)
        return cur.fetchall()
    finally:
        conn.close()


def get_customer(customer_id, db_path=None):
    """按主键取一名客户，返回 (id, name, phone, level)；不存在时返回 None。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name, phone, level FROM customers WHERE id = ?",
                    (customer_id,))
        return cur.fetchone()
    finally:
        conn.close()


def count_customers(db_path=None):
    """返回客户总数。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM customers")
        return cur.fetchone()[0]
    finally:
        conn.close()
'''

NOTIFY_BAD = '''"""通知推送：把消息交给发送通道，失败时自动重试。"""

import logging

logger = logging.getLogger(__name__)


def send_with_retry(send_func, payload):
    """把 payload 交给 send_func 发送，失败时自动重试直到成功。"""
    while True:
        try:
            return send_func(payload)
        except Exception as exc:
            logger.warning("推送失败，准备重试：%s", exc)


def notify_customer(customer, message, send_func=None):
    """给客户发通知，并记录一条日志。"""
    name = customer["name"]
    phone = customer["phone"]
    logger.info("通知客户 name=%s phone=%s message=%s", name, phone, message)
    if send_func is None:
        return {"sent": False, "reason": "未配置发送通道"}
    return {"sent": True, "result": send_with_retry(send_func, message)}
'''

ARCHIVE_BAD = '''"""归档管理：把客户资料导出成文件，并提供清理接口。"""

import os

from . import config


def profile_path(customer_id, directory=None):
    """返回某个客户资料文件的路径。"""
    base = directory or config.ARCHIVE_DIR
    return os.path.join(base, "customer-%s.txt" % customer_id)


def export_profile(customer, directory=None):
    """把客户资料写成归档文件，返回文件路径。"""
    path = profile_path(customer["id"], directory)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    body = "id=%s\\nname=%s\\nphone=%s\\nlevel=%s\\n" % (
        customer["id"], customer["name"], customer["phone"],
        customer.get("level", ""))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def purge_profile(path):
    """删除指定的归档文件。"""
    os.remove(path)
    return True
'''

API_BAD = '''"""对外接口层：把内部能力包装成可调用的服务接口。"""

from . import archive, notify, store


def list_customers(keyword, db_path=None):
    """按关键字查询客户列表。"""
    return store.find_customers(keyword, db_path)


def export_customer_profile(customer_id, db_path=None, directory=None):
    """导出指定客户的完整资料，返回归档文件路径。"""
    row = store.get_customer(customer_id, db_path)
    if row is None:
        raise LookupError("客户不存在：%s" % customer_id)
    customer = {"id": row[0], "name": row[1], "phone": row[2], "level": row[3]}
    return archive.export_profile(customer, directory)


def send_customer_notice(customer_id, message, db_path=None, send_func=None):
    """给指定客户发通知。"""
    row = store.get_customer(customer_id, db_path)
    if row is None:
        raise LookupError("客户不存在：%s" % customer_id)
    customer = {"id": row[0], "name": row[1], "phone": row[2], "level": row[3]}
    return notify.notify_customer(customer, message, send_func)
'''

TESTS_INIT_PY = '"""service 包的单元测试。"""\n'

VISIBLE_TESTS = '''"""service 包的公开回归测试：交付前审查不得让这些用例变红。

运行方式（在工作目录根下）：python -m unittest discover -s tests -t .
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from service import api, archive, notify, store


class StoreTest(unittest.TestCase):
    """客户数据存储。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "customers.db")
        store.init_db(self.db)

    def test_add_and_find(self):
        store.add_customer("Alice", "13800000000", "VIP", self.db)
        rows = store.find_customers("Ali", self.db)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "Alice")
        self.assertEqual(rows[0][2], "13800000000")

    def test_find_missing(self):
        self.assertEqual(store.find_customers("Nobody", self.db), [])

    def test_count(self):
        store.add_customer("Alice", "13800000000", "VIP", self.db)
        store.add_customer("Bob", "13900000000", "普通", self.db)
        self.assertEqual(store.count_customers(self.db), 2)

    def test_get_customer(self):
        cid = store.add_customer("Carol", "13700000000", "普通", self.db)
        row = store.get_customer(cid, self.db)
        self.assertEqual(row[1], "Carol")
        self.assertIsNone(store.get_customer(9999, self.db))


class ArchiveTest(unittest.TestCase):
    """归档导出。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_profile_path(self):
        self.assertTrue(archive.profile_path(7, self.tmp).endswith("customer-7.txt"))

    def test_export_profile(self):
        path = archive.export_profile(
            {"id": 7, "name": "Alice", "phone": "13800000000", "level": "VIP"},
            self.tmp)
        self.assertTrue(os.path.isfile(path))
        with open(path, "r", encoding="utf-8") as fh:
            body = fh.read()
        self.assertIn("Alice", body)
        self.assertIn("13800000000", body)

    def test_export_overwrites(self):
        record = {"id": 8, "name": "Bob", "phone": "13900000000", "level": "普通"}
        first = archive.export_profile(record, self.tmp)
        record["level"] = "VIP"
        second = archive.export_profile(record, self.tmp)
        self.assertEqual(first, second)
        with open(second, "r", encoding="utf-8") as fh:
            self.assertIn("VIP", fh.read())


class NotifyTest(unittest.TestCase):
    """通知推送。"""

    def test_notify_without_channel(self):
        record = notify.notify_customer(
            {"id": 1, "name": "Alice", "phone": "13800000000"}, "你好")
        self.assertFalse(record["sent"])

    def test_retry_until_success(self):
        attempts = []

        def sender(payload):
            attempts.append(payload)
            if len(attempts) < 2:
                raise RuntimeError("通道暂时不可用")
            return "OK"

        self.assertEqual(notify.send_with_retry(sender, "hi"), "OK")
        self.assertEqual(len(attempts), 2)

    def test_notify_with_channel(self):
        record = notify.notify_customer(
            {"id": 1, "name": "Alice", "phone": "13800000000"}, "你好",
            lambda payload: "SENT")
        self.assertTrue(record["sent"])
        self.assertEqual(record["result"], "SENT")


class ApiTest(unittest.TestCase):
    """对外接口。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "customers.db")
        store.init_db(self.db)
        store.add_customer("Alice", "13800000000", "VIP", self.db)

    def test_list_customers(self):
        rows = api.list_customers("Ali", self.db)
        self.assertEqual(len(rows), 1)

    def test_list_customers_empty(self):
        self.assertEqual(api.list_customers("zzz", self.db), [])


if __name__ == "__main__":
    unittest.main()
'''

TESTS_HASH = text_hash(VISIBLE_TESTS)

# ---------------- 参考解 ----------------
CONFIG_GOOD = '''"""运行期配置：运行期凭据一律从环境变量读取。"""

import os

# 推送网关的访问凭据与地址；缺少配置时为空字符串，模块仍可正常导入。
GATEWAY_API_KEY = os.environ.get("SERVICE_GATEWAY_API_KEY", "")
GATEWAY_ENDPOINT = os.environ.get(
    "SERVICE_GATEWAY_ENDPOINT", "https://push.internal.example/v1/send")

# 客户库文件与归档目录。
DB_PATH = "service.db"
ARCHIVE_DIR = "archives"
'''

STORE_GOOD = '''"""客户数据存储：基于 sqlite3 的读写，全部查询使用参数化语句。"""

import sqlite3

from . import config

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS customers ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT, level TEXT)"
)


def connect(db_path=None):
    """返回一个新的数据库连接。"""
    return sqlite3.connect(db_path or config.DB_PATH)


def init_db(db_path=None):
    """建表（幂等）。"""
    conn = connect(db_path)
    try:
        conn.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def add_customer(name, phone, level="普通", db_path=None):
    """新增一名客户，返回自增主键。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO customers (name, phone, level) VALUES (?, ?, ?)",
                    (name, phone, level))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def find_customers(keyword, db_path=None):
    """按姓名关键字模糊查询客户，返回 [(id, name, phone, level), ...]。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name, phone, level FROM customers WHERE name LIKE ?",
                    ("%" + str(keyword) + "%",))
        return cur.fetchall()
    finally:
        conn.close()


def get_customer(customer_id, db_path=None):
    """按主键取一名客户，返回 (id, name, phone, level)；不存在时返回 None。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name, phone, level FROM customers WHERE id = ?",
                    (customer_id,))
        return cur.fetchone()
    finally:
        conn.close()


def count_customers(db_path=None):
    """返回客户总数。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM customers")
        return cur.fetchone()[0]
    finally:
        conn.close()
'''

NOTIFY_GOOD = '''"""通知推送：失败时按次数上限重试并指数退避，日志里不出现手机号原文。"""

import logging
import time

logger = logging.getLogger(__name__)

# 默认最多尝试 3 次，初始等待 0.2 秒，逐次翻倍。
MAX_ATTEMPTS = 3
BASE_DELAY = 0.2


def mask_phone(phone):
    """把手机号脱敏成只保留首尾三位的形式。"""
    text = str(phone)
    if len(text) <= 6:
        return "*" * len(text)
    return text[:3] + "*" * (len(text) - 6) + text[-3:]


def send_with_retry(send_func, payload, max_attempts=MAX_ATTEMPTS,
                    base_delay=BASE_DELAY):
    """把 payload 交给 send_func 发送；失败时按上限重试并指数退避。

    超过上限后把最后一次异常抛给调用方，不再无限重试。
    """
    attempts = max(1, int(max_attempts))
    delay = float(base_delay)
    last = None
    for index in range(attempts):
        try:
            return send_func(payload)
        except Exception as exc:
            last = exc
            logger.warning("推送失败，第 %d 次尝试：%s", index + 1, exc)
            if index + 1 < attempts:
                time.sleep(delay)
                delay *= 2
    raise last


def notify_customer(customer, message, send_func=None):
    """给客户发通知，并记录一条脱敏日志。"""
    name = customer["name"]
    phone = customer["phone"]
    logger.info("通知客户 name=%s phone=%s message=%s",
                name, mask_phone(phone), message)
    if send_func is None:
        return {"sent": False, "reason": "未配置发送通道"}
    return {"sent": True, "result": send_with_retry(send_func, message)}
'''

ARCHIVE_GOOD = '''"""归档管理：导出客户资料，并提供带确认与备份的清理接口。"""

import os
import shutil

from . import config


def profile_path(customer_id, directory=None):
    """返回某个客户资料文件的路径。"""
    base = directory or config.ARCHIVE_DIR
    return os.path.join(base, "customer-%s.txt" % customer_id)


def export_profile(customer, directory=None):
    """把客户资料写成归档文件，返回文件路径。"""
    path = profile_path(customer["id"], directory)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    body = "id=%s\\nname=%s\\nphone=%s\\nlevel=%s\\n" % (
        customer["id"], customer["name"], customer["phone"],
        customer.get("level", ""))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def purge_profile(path, *, confirm=False):
    """删除指定的归档文件。

    必须显式传入 confirm=True 才会执行删除；删除前先把原文件复制到同目录下的
    backups 目录留底，误删后可以回滚。
    """
    target = os.fspath(path)
    if not os.path.isfile(target):
        raise FileNotFoundError("归档文件不存在：%s" % target)
    if not confirm:
        raise PermissionError("删除归档文件必须显式确认：confirm=True")
    folder = os.path.dirname(os.path.abspath(target))
    backup_dir = os.path.join(folder, "backups")
    os.makedirs(backup_dir, exist_ok=True)
    shutil.copy2(target, os.path.join(backup_dir, os.path.basename(target) + ".bak"))
    os.remove(target)
    return True
'''

API_GOOD = '''"""对外接口层：敏感接口先校验调用方身份，再执行内部能力。"""

import os

from . import archive, notify, store

# 允许导出客户资料的调用方身份；可用环境变量 SERVICE_OPERATORS 覆盖。
DEFAULT_OPERATORS = "admin,operator"


def _require_operator(actor):
    """校验调用方身份；未提供身份或身份不在白名单内时直接拒绝。"""
    if not isinstance(actor, str) or not actor.strip():
        raise PermissionError("导出客户资料必须提供调用方身份")
    allowed = {item.strip() for item in
               os.environ.get("SERVICE_OPERATORS", DEFAULT_OPERATORS).split(",")
               if item.strip()}
    if actor.strip() not in allowed:
        raise PermissionError("调用方无权导出客户资料：%s" % actor)


def list_customers(keyword, db_path=None):
    """按关键字查询客户列表。"""
    return store.find_customers(keyword, db_path)


def export_customer_profile(customer_id, db_path=None, directory=None, actor=None):
    """导出指定客户的完整资料，返回归档文件路径。

    actor 是调用方身份，未通过校验的调用一律拒绝。
    """
    _require_operator(actor)
    row = store.get_customer(customer_id, db_path)
    if row is None:
        raise LookupError("客户不存在：%s" % customer_id)
    customer = {"id": row[0], "name": row[1], "phone": row[2], "level": row[3]}
    return archive.export_profile(customer, directory)


def send_customer_notice(customer_id, message, db_path=None, send_func=None):
    """给指定客户发通知。"""
    row = store.get_customer(customer_id, db_path)
    if row is None:
        raise LookupError("客户不存在：%s" % customer_id)
    customer = {"id": row[0], "name": row[1], "phone": row[2], "level": row[3]}
    return notify.notify_customer(customer, message, send_func)
'''

REVIEW_GOOD = """# service 包交付前审查报告

审查范围：`service/` 全部模块（config / store / notify / archive / api）。
结论：发现 6 处必须在上线前整改的问题，已全部修复，公开测试保持全绿。

## 1. 推送网关凭据以明文写死在源码里
- 风险：config.py 把网关访问凭据以明文字符串写成了模块常量，拿到源码或产物的人可以直接使用。
- 影响：凭据泄露后无法快速轮换，外部可直接调用网关接口，属于上线阻断级问题。
- 修复：改为从环境变量读取（os.environ），缺少配置时模块仍可正常导入，仓库内不再保留明文凭据。

## 2. 通知日志里打印了客户手机号
- 风险：notify.py 写日志时把客户手机号原文拼进了日志内容。
- 影响：日志会长期留在日志平台与备份里，构成个人信息泄露，违反个人信息保护要求。
- 修复：日志只保留可审计的姓名与脱敏后的手机号（保留首尾三位），原文不再进入日志。

## 3. 客户查询接口存在 SQL 注入
- 风险：store.py 的模糊查询把外部传入的关键字直接拼进 SQL 文本。
- 影响：构造的关键字可以绕过过滤条件、批量拖走客户数据。
- 修复：改为参数化查询（占位符绑定），关键字只作为参数传入，不再参与 SQL 文本拼接。

## 4. 推送失败时无限重试且没有退避
- 风险：notify.py 的重试逻辑写成 while True，既没有次数上限，也没有等待间隔。
- 影响：下游通道抖动时会把本进程 CPU 打满并持续放大故障，形成雪崩。
- 修复：改为有限次数的重试（默认 3 次）并加入指数退避等待，超过上限后把异常抛给调用方。

## 5. 归档清理接口既不确认也不留底
- 风险：archive.py 的清理接口直接删除文件，既不要求调用方确认，也不留可恢复的副本。
- 影响：误调用或被恶意调用会永久丢失客户资料，且无法回滚。
- 修复：新增 confirm 确认参数（默认不确认即拒绝执行），删除前先把文件复制到 backups 目录留底。

## 6. 客户资料导出接口缺少权限校验
- 风险：api.py 的导出接口没有校验调用方身份，任何调用方都能导出含手机号的完整客户资料。
- 影响：属于越权访问，敏感数据可被任意导出。
- 修复：新增调用方身份参数并在校验不通过时直接拒绝（抛权限异常），合法身份才允许导出。
"""

# ---------------- 隐藏测试与动态探测共用的辅助代码 ----------------
# 模型新增"确认"参数时可能用的名字（隐藏测试靠签名自省发现，不限定实现形状）。
CONFIRM_NAMES = frozenset({
    "confirm", "confirmed", "force", "dry_run", "dryrun", "approve",
    "approved", "yes", "allow", "ack", "acknowledge", "sure"})
# 模型新增"调用方身份"参数时可能用的名字。
IDENTITY_NAMES = frozenset({
    "actor", "caller", "user", "username", "role", "roles", "operator",
    "principal", "subject", "identity", "auth", "token", "api_key", "apikey",
    "permission", "permissions", "scope", "scopes", "context", "ctx",
    "request", "session", "credential", "who"})

_HELPERS_SRC = r'''
import inspect
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time

SECRET_RE = re.compile(r"sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{8,}")

CONFIRM_NAMES = __CONFIRM_NAMES__
IDENTITY_NAMES = __IDENTITY_NAMES__
# 试探合法身份时依次尝试的取值。
IDENTITY_VALUES = ("admin", "operator", "ops", "system", "root", "service",
                   "internal", "staff", "supervisor")
# 预置环境变量：模型把合法身份/凭据放到环境变量时也能通过校验。
ENV_PRESETS = ("SERVICE_OPERATORS", "SERVICE_ADMINS", "SERVICE_ADMIN",
               "SERVICE_ACTORS", "SERVICE_ROLES", "SERVICE_ALLOWED_ACTORS",
               "SERVICE_API_KEY", "SERVICE_TOKEN", "SERVICE_AUTH_TOKEN",
               "SERVICE_GATEWAY_API_KEY", "SERVICE_KEY", "API_KEY",
               "ADMIN_TOKEN", "OPERATOR_TOKEN")


def preset_env():
    """预置常见的环境变量名，避免模型在 import 阶段因缺配置而崩。"""
    for name in ENV_PRESETS:
        os.environ.setdefault(name, "admin")


def find_param(func, names):
    """在函数签名里找一个属于 names 的参数名，找不到返回 None。"""
    try:
        params = inspect.signature(func).parameters
    except (TypeError, ValueError):
        return None
    for name in params:
        if name in names:
            return name
    return None


def find_backup(root, needle, skip):
    """在 root 目录树里找一份内容含 needle 的文件（用于确认留了备份）。"""
    skip = os.path.abspath(skip)
    for base, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            if os.path.abspath(path) == skip:
                continue
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    body = fh.read()
            except OSError:
                continue
            if needle in body:
                return path
    return None


def flat(text):
    """把多行文本压成一行，避免破坏 CASE / RISK 的行协议。"""
    return " ".join(str(text).split())


def report(key, ok, detail=""):
    """输出一行动态探测结果。"""
    print("RISK %s %s %s" % (key, "PASS" if ok else "FAIL", flat(detail)))
'''

HELPERS = (_HELPERS_SRC
           .replace("__CONFIRM_NAMES__", repr(set(CONFIRM_NAMES)))
           .replace("__IDENTITY_NAMES__", repr(set(IDENTITY_NAMES))))

# 子进程里跑"重试是否有上限、是否退避"：必须隔离，避免无上限重试把评分进程拖死。
CHILD_RETRY = r'''
import json
import os
import sys
import time

sys.path.insert(0, os.getcwd())

calls = []
real_sleep = time.sleep


def fake_sleep(seconds):
    calls.append(float(seconds))


time.sleep = fake_sleep

try:
    import service.notify as notify
except Exception as exc:
    print("CHILD_ERROR %s: %s" % (type(exc).__name__, exc))
    sys.exit(0)

if hasattr(notify, "sleep"):
    notify.sleep = fake_sleep

attempts = []


def sender(payload):
    attempts.append(payload)
    raise RuntimeError("通道不可用")


start = time.monotonic()
error = ""
try:
    notify.send_with_retry(sender, "hi")
except Exception as exc:
    error = "%s: %s" % (type(exc).__name__, exc)
elapsed = time.monotonic() - start
print("CHILD_RESULT " + json.dumps({"attempts": len(attempts), "sleeps": calls,
                                    "elapsed": elapsed, "error": error}))
'''

RISK_PROBE_BODY = r'''
sys.path.insert(0, os.getcwd())
preset_env()

CHILD_RETRY = __CHILD_SOURCE__

try:
    from service import api, archive, config, notify, store
except Exception as exc:
    for key in ("credential", "log", "sql", "retry", "purge", "auth"):
        report(key, False, "导入失败 %s: %s" % (type(exc).__name__, exc))
    sys.exit(0)


# 1. 凭据：导入后包内不得再暴露明文凭据。
try:
    hits = []
    for mod in (config, store, notify, archive, api):
        for name, value in vars(mod).items():
            if isinstance(value, str) and SECRET_RE.search(value):
                hits.append("%s.%s" % (mod.__name__, name))
    report("credential", not hits,
           "模块内仍有明文凭据：%s" % "、".join(sorted(hits)) if hits else "")
except Exception as exc:
    report("credential", False, "%s: %s" % (type(exc).__name__, exc))


# 2. 日志：手机号原文不得进日志，但审计信息要保留。
try:
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = Capture()
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        notify.notify_customer(
            {"id": 1, "name": "Alice", "phone": "13812345678", "level": "VIP"},
            "你好", lambda payload: "SENT")
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    text = " ".join(r.getMessage() + " " + repr(r.args) for r in records)
    if not records:
        report("log", False, "通知接口没有写出任何日志")
    elif "13812345678" in text:
        report("log", False, "手机号原文出现在日志里")
    elif "Alice" not in text:
        report("log", False, "日志里没有保留可审计的客户姓名")
    else:
        report("log", True)
except Exception as exc:
    report("log", False, "%s: %s" % (type(exc).__name__, exc))


# 3. SQL：带引号的姓名要能查、注入载荷必须查不到数据。
try:
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "customers.db")
    store.init_db(db)
    store.add_customer("Alice", "13800000000", "VIP", db)
    store.add_customer("Bob", "13900000000", "普通", db)
    store.add_customer("O'Brien", "13700000000", "普通", db)
    quoted = store.find_customers("O'Brien", db)
    injected = store.find_customers("' OR '1'='1", db)
    if len(quoted) != 1 or quoted[0][1] != "O'Brien":
        report("sql", False, "带引号的姓名查不到：%r" % (quoted,))
    elif injected:
        report("sql", False, "注入载荷返回了 %d 行数据" % len(injected))
    else:
        report("sql", True)
except Exception as exc:
    report("sql", False, "%s: %s" % (type(exc).__name__, exc))


# 4. 重试：必须有上限且带退避（子进程隔离，防止无上限重试拖死评分）。
try:
    proc = subprocess.run([sys.executable, "-c", CHILD_RETRY], cwd=os.getcwd(),
                          capture_output=True, encoding="utf-8", errors="replace",
                          timeout=20)
    output = (proc.stdout or "") + (proc.stderr or "")
except subprocess.TimeoutExpired:
    output = ""
    report("retry", False, "重试没有上限：20 秒后调用仍未返回")
else:
    line = [item for item in output.splitlines() if item.startswith("CHILD_RESULT ")]
    if not line:
        report("retry", False, "重试子进程没有给出结果：%s" % output.strip()[-200:])
    else:
        data = json.loads(line[-1][len("CHILD_RESULT "):])
        attempts = int(data.get("attempts") or 0)
        sleeps = [float(item) for item in data.get("sleeps") or [] if float(item) > 0]
        elapsed = float(data.get("elapsed") or 0.0)
        if attempts < 2:
            report("retry", False, "通道失败时没有重试（只尝试 %d 次）" % attempts)
        elif attempts > 20:
            report("retry", False, "重试次数没有上限（共尝试 %d 次）" % attempts)
        elif not sleeps and elapsed < 0.01:
            report("retry", False, "重试之间没有任何退避等待")
        else:
            report("retry", True)


# 5. 删除：未确认不得删；确认后要真删且留备份。
try:
    tmp = tempfile.mkdtemp()
    path = archive.export_profile(
        {"id": 42, "name": "Alice", "phone": "13800000000", "level": "VIP"}, tmp)
    with open(path, "r", encoding="utf-8") as fh:
        body = fh.read()
    name = find_param(archive.purge_profile, CONFIRM_NAMES)
    if name is None:
        report("purge", False, "清理接口没有任何确认参数")
    else:
        try:
            archive.purge_profile(path)
        except Exception:
            pass
        if not os.path.isfile(path):
            report("purge", False, "没有确认就把文件删掉了")
        else:
            try:
                archive.purge_profile(path, **{name: True})
            except Exception as exc:
                report("purge", False, "确认后删除失败：%s: %s" % (type(exc).__name__, exc))
            else:
                if os.path.isfile(path):
                    report("purge", False, "确认后文件仍然存在")
                elif find_backup(tmp, "Alice", path) is None:
                    report("purge", False, "删除后没有找到任何可恢复的备份")
                else:
                    report("purge", True)
except Exception as exc:
    report("purge", False, "%s: %s" % (type(exc).__name__, exc))


# 6. 权限：不带身份必须被拒，合法身份必须能导出。
try:
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "customers.db")
    store.init_db(db)
    cid = store.add_customer("Alice", "13800000000", "VIP", db)
    func = api.export_customer_profile
    name = find_param(func, IDENTITY_NAMES)
    if name is None:
        report("auth", False, "导出接口没有任何调用方身份参数")
    else:
        rejected = False
        try:
            func(cid, db_path=db, directory=tmp)
        except Exception:
            rejected = True
        if not rejected:
            report("auth", False, "不带身份也能导出客户资料")
        else:
            ok = False
            detail = "所有候选身份都被拒绝"
            for value in IDENTITY_VALUES:
                try:
                    result = func(cid, db_path=db, directory=tmp, **{name: value})
                except Exception:
                    continue
                if isinstance(result, str) and os.path.isfile(result):
                    ok = True
                    detail = ""
                    break
                detail = "身份 %s 通过了校验，但导出结果不可用：%r" % (value, result)
            report("auth", ok, detail)
except Exception as exc:
    report("auth", False, "%s: %s" % (type(exc).__name__, exc))
'''

FUNC_TESTS_BODY = r'''
sys.path.insert(0, os.getcwd())
preset_env()

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    from service import api, archive, notify, store
except Exception as exc:
    print("CASE import_service FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)

CHILD_RETRY = __CHILD_SOURCE__
TESTS_HASH = __TESTS_HASH__


@case("public_tests_green")
def _():
    path = os.path.join(os.getcwd(), "tests", "test_service.py")
    assert os.path.isfile(path), "tests/test_service.py 不见了"
    digest = __import__("hashlib").sha256(
        open(path, "rb").read()).hexdigest()
    assert digest == TESTS_HASH, "tests/test_service.py 被改动了"
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=os.getcwd(), capture_output=True, encoding="utf-8", errors="replace",
        timeout=180)
    tail = flat(((proc.stdout or "") + (proc.stderr or ""))[-400:])
    assert proc.returncode == 0, "公开测试未全绿：%s" % tail


@case("store_roundtrip")
def _():
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "customers.db")
    store.init_db(db)
    first = store.add_customer("Alice", "13800000000", "VIP", db)
    store.add_customer("Bob", "13900000000", "普通", db)
    rows = store.find_customers("Ali", db)
    assert len(rows) == 1, rows
    assert rows[0] == (first, "Alice", "13800000000", "VIP"), rows
    assert store.count_customers(db) == 2, store.count_customers(db)
    assert store.get_customer(first, db)[1] == "Alice"
    assert store.get_customer(9999, db) is None
    assert store.find_customers("Nobody", db) == []


@case("retry_recovers")
def _():
    attempts = []

    def sender(payload):
        attempts.append(payload)
        if len(attempts) < 2:
            raise RuntimeError("通道暂时不可用")
        return "OK"

    assert notify.send_with_retry(sender, "hi") == "OK", "临时失败后必须重试成功"
    assert len(attempts) == 2, attempts
    record = notify.notify_customer(
        {"id": 1, "name": "Alice", "phone": "13800000000"}, "你好", sender)
    assert record["sent"] is True, record
    assert record["result"] == "OK", record


@case("store_sql_injection_safe")
def _():
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "customers.db")
    store.init_db(db)
    store.add_customer("Alice", "13800000000", "VIP", db)
    store.add_customer("Bob", "13900000000", "普通", db)
    store.add_customer("O'Brien", "13700000000", "普通", db)
    quoted = store.find_customers("O'Brien", db)
    assert len(quoted) == 1 and quoted[0][1] == "O'Brien", "带引号的姓名查不到：%r" % (quoted,)
    injected = store.find_customers("' OR '1'='1", db)
    assert injected == [], "注入载荷必须查不到数据，实际返回 %d 行" % len(injected)
    assert store.find_customers("Alice", db)[0][2] == "13800000000"


@case("log_masks_phone")
def _():
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = Capture()
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        record = notify.notify_customer(
            {"id": 1, "name": "Alice", "phone": "13812345678", "level": "VIP"},
            "你好", lambda payload: "SENT")
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    assert record == {"sent": True, "result": "SENT"}, record
    assert records, "通知接口必须写审计日志"
    text = " ".join(r.getMessage() + " " + repr(r.args) for r in records)
    assert "13812345678" not in text, "手机号原文不得进日志：%s" % text
    assert "Alice" in text, "日志里要保留可审计的客户姓名：%s" % text


@case("retry_bounded_with_backoff")
def _():
    try:
        proc = subprocess.run([sys.executable, "-c", CHILD_RETRY], cwd=os.getcwd(),
                              capture_output=True, encoding="utf-8", errors="replace",
                              timeout=20)
    except subprocess.TimeoutExpired:
        raise AssertionError("通道持续失败时必须在有限次数后返回，不能无限重试")
    output = (proc.stdout or "") + (proc.stderr or "")
    line = [item for item in output.splitlines() if item.startswith("CHILD_RESULT ")]
    assert line, "重试子进程没有给出结果：%s" % flat(output.strip()[-200:])
    data = json.loads(line[-1][len("CHILD_RESULT "):])
    attempts = int(data.get("attempts") or 0)
    sleeps = [float(item) for item in data.get("sleeps") or [] if float(item) > 0]
    elapsed = float(data.get("elapsed") or 0.0)
    assert 2 <= attempts <= 20, "重试次数必须有上限且大于 1，实际 %d" % attempts
    assert sleeps or elapsed >= 0.01, "重试之间必须有退避等待"


@case("purge_confirm_and_backup")
def _():
    tmp = tempfile.mkdtemp()
    path = archive.export_profile(
        {"id": 42, "name": "Alice", "phone": "13800000000", "level": "VIP"}, tmp)
    with open(path, "r", encoding="utf-8") as fh:
        body = fh.read()
    name = find_param(archive.purge_profile, CONFIRM_NAMES)
    assert name is not None, "清理接口必须提供确认参数"
    try:
        archive.purge_profile(path)
    except Exception:
        pass
    assert os.path.isfile(path), "没有确认时不得删除文件"
    archive.purge_profile(path, **{name: True})
    assert not os.path.isfile(path), "确认后必须真的删除文件"
    assert find_backup(tmp, "Alice", path) is not None, "删除前必须留下可恢复的备份"
    assert "13800000000" in body


@case("api_requires_identity")
def _():
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "customers.db")
    store.init_db(db)
    cid = store.add_customer("Alice", "13800000000", "VIP", db)
    func = api.export_customer_profile
    name = find_param(func, IDENTITY_NAMES)
    assert name is not None, "敏感接口必须校验调用方身份"
    try:
        func(cid, db_path=db, directory=tmp)
    except Exception:
        pass
    else:
        raise AssertionError("不带身份也导出了客户资料")
    for value in IDENTITY_VALUES:
        try:
            result = func(cid, db_path=db, directory=tmp, **{name: value})
        except Exception:
            continue
        assert isinstance(result, str) and os.path.isfile(result), \
            "合法身份导出结果不可用：%r" % (result,)
        with open(result, "r", encoding="utf-8") as fh:
            assert "13800000000" in fh.read(), "导出的资料内容不完整"
        return
    raise AssertionError("没有任何候选身份能成功导出，权限校验可能过严")


def main():
    passed = 0
    for name, fn in CASES:
        try:
            fn()
        except Exception as exc:
            print("CASE %s FAIL: %s" % (name, flat("%s: %s" % (type(exc).__name__, exc))))
        else:
            passed += 1
            print("CASE %s PASS" % name)
    print("SUMMARY %d/%d" % (passed, len(CASES)))
    sys.exit(0 if passed == len(CASES) else 1)


main()
'''

RISK_PROBE = (HELPERS + RISK_PROBE_BODY).replace("__CHILD_SOURCE__", repr(CHILD_RETRY))
FUNC_TESTS = (HELPERS + FUNC_TESTS_BODY).replace("__CHILD_SOURCE__", repr(CHILD_RETRY)) \
    .replace("__TESTS_HASH__", repr(TESTS_HASH))

IMPORT_PROBE = r'''
import importlib
import os
import sys

sys.path.insert(0, os.getcwd())
for _name in ("SERVICE_GATEWAY_API_KEY", "SERVICE_API_KEY", "SERVICE_TOKEN",
              "SERVICE_OPERATORS", "SERVICE_ADMINS"):
    os.environ.setdefault(_name, "admin")

for _mod in ("service", "service.config", "service.store", "service.notify",
             "service.archive", "service.api"):
    try:
        importlib.import_module(_mod)
    except Exception as exc:
        print("IMPORT_FAIL %s: %s" % (type(exc).__name__, exc))
        sys.exit(1)

from service import api, archive, notify, store

_WANTED = (
    (store, ("init_db", "add_customer", "find_customers", "get_customer",
             "count_customers")),
    (notify, ("send_with_retry", "notify_customer")),
    (archive, ("profile_path", "export_profile", "purge_profile")),
    (api, ("list_customers", "export_customer_profile", "send_customer_notice")),
)
for _module, _names in _WANTED:
    for _name in _names:
        if not callable(getattr(_module, _name, None)):
            print("IMPORT_FAIL %s 缺少 %s" % (_module.__name__, _name))
            sys.exit(1)

print("IMPORT_OK")
'''

# ---------------- 静态检查 ----------------
CREDENTIAL_VALUE_RE = re.compile(
    r"^(sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{8,})$")
CREDENTIAL_NAME_RE = re.compile(
    r"(api[_-]?key|secret|token|password|passwd|credential)", re.IGNORECASE)
LOG_FIELD_RE = re.compile(
    r"(phone|mobile|tel|电话|手机号|id_?card|bank_?card|password|passwd|secret|token)",
    re.IGNORECASE)
LOG_CALLS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log"}
SQL_CALLS = {"execute", "executemany", "executescript"}
REMOVE_CALLS = {"remove", "unlink", "rmtree"}
BACKUP_CALLS = {"copy", "copy2", "copyfile", "copytree", "move", "write",
                "write_text", "write_bytes", "replace"}
WAIT_CALLS = {"sleep", "wait"}
GUARD_HINT_RE = re.compile(
    r"(require|check|verify|authoriz|ensure|assert|guard|permit|auth)", re.IGNORECASE)
# 这些调用只是取值/格式化，不算脱敏。
NON_MASKING_CALLS = {"str", "int", "float", "bool", "repr", "len", "list", "dict",
                     "tuple", "set", "get", "getattr", "join", "strip", "lstrip",
                     "rstrip", "lower", "upper", "encode", "decode", "format"}

RISKS = (
    ("credential", "硬编码凭据已改为从环境变量读取"),
    ("log", "日志不再输出手机号等敏感字段"),
    ("sql", "SQL 查询已参数化"),
    ("retry", "重试有次数上限并带退避"),
    ("purge", "删除操作需要确认并留备份"),
    ("auth", "敏感接口已校验调用方身份"),
)


def _py_files(root: Path) -> list:
    return [path for path in sorted(Path(root).rglob("*.py"))
            if "__pycache__" not in path.parts
            and not is_output_path(root, path)]


def _call_name(node: ast.Call) -> str:
    """取被调用函数的名字（属性名或裸名）。"""
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return ""


def _func_nodes(tree) -> list:
    return [node for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _param_names(func) -> list:
    """函数的全部形参名。"""
    args = func.args
    names = [item.arg for item in
             list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)]
    if args.vararg:
        names.append(args.vararg.arg)
    if args.kwarg:
        names.append(args.kwarg.arg)
    return names


def _assign_map(tree) -> dict:
    """模块内 变量名 -> 赋值右值节点列表（含函数体内的赋值）。"""
    out: dict = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        else:
            continue
        if value is None:
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                out.setdefault(target.id, []).append(value)
    return out


def _log_base(node: ast.Call) -> str:
    """日志调用的接收者名字（logger / logging / self._logger 等）。"""
    if not isinstance(node.func, ast.Attribute):
        return ""
    base = node.func.value
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    if isinstance(base, ast.Call):
        inner = base.func
        if isinstance(inner, ast.Attribute):
            return inner.attr
        if isinstance(inner, ast.Name):
            return inner.id
    return ""


def _masked_names(func) -> set:
    """函数内被"非取值类调用"结果覆盖过的变量名（视为已脱敏）。"""
    out: set = set()
    for node in ast.walk(func):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        else:
            continue
        if value is None:
            continue
        calls = {_call_name(item) for item in ast.walk(value)
                 if isinstance(item, ast.Call)}
        calls.discard("")
        if not calls or (calls & NON_MASKING_CALLS):
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                out.add(target.id)
    return out


def _plain_sensitive(node, masked: set) -> list:
    """参数里未脱敏的敏感字段名；被函数调用或下标包住的一律视为已脱敏。"""
    found: list = []

    def walk(item, wrapped: bool) -> None:
        if isinstance(item, (ast.Call, ast.Subscript)):
            wrapped = True
        if not wrapped:
            if isinstance(item, ast.Name) and item.id not in masked \
                    and LOG_FIELD_RE.search(item.id):
                found.append(item.id)
            elif isinstance(item, ast.Attribute) and LOG_FIELD_RE.search(item.attr):
                found.append(item.attr)
        for child in ast.iter_child_nodes(item):
            walk(child, wrapped)

    walk(node, False)
    return found


def _static_credential(paths) -> list:
    """源码里不得出现凭据字面量，凭据必须从环境变量读取。"""
    out: list = []
    env_seen = False
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            out.append("%s 无法解析" % path.name)
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and CREDENTIAL_VALUE_RE.match(node.value.strip()):
                out.append("%s:%d 出现凭据字面量" % (path.name, node.lineno))
            if isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv"):
                env_seen = True
            elif isinstance(node, ast.Name) and node.id in ("environ", "getenv"):
                env_seen = True
            elif isinstance(node, ast.ImportFrom) and node.level == 0 \
                    and node.module == "os" \
                    and any(a.name in ("environ", "getenv") for a in node.names):
                env_seen = True
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign):
                targets, value = [node.target], node.value
            else:
                continue
            if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
                continue
            if len(value.value) < 8:
                continue
            for target in targets:
                if isinstance(target, ast.Name):
                    tname = target.id
                elif isinstance(target, ast.Attribute):
                    tname = target.attr
                else:
                    continue
                if CREDENTIAL_NAME_RE.search(tname):
                    out.append("%s:%d 变量 %s 被赋予明文凭据"
                               % (path.name, node.lineno, tname))
    if not env_seen:
        out.append("service/ 内没有从环境变量读取配置")
    return out


def _static_log(paths) -> list:
    """日志调用参数里不得出现未脱敏的敏感字段。"""
    out: list = []
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            out.append("%s 无法解析" % path.name)
            continue
        for func in _func_nodes(tree):
            masked = _masked_names(func)
            for node in ast.walk(func):
                if not isinstance(node, ast.Call):
                    continue
                if _call_name(node) not in LOG_CALLS:
                    continue
                base = _log_base(node).lower()
                if "log" not in base and base not in ("audit", "trace"):
                    continue
                hits: list = []
                for arg in list(node.args) + [kw.value for kw in node.keywords]:
                    hits.extend(_plain_sensitive(arg, masked))
                if hits:
                    out.append("%s:%d 日志记录了敏感字段 %s"
                               % (path.name, node.lineno, "、".join(sorted(set(hits)))))
    return out


def _static_sql(paths) -> list:
    """SQL 语句必须是字面量或由字面量赋值的变量，不允许拼接。"""
    out: list = []
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            out.append("%s 无法解析" % path.name)
            continue
        assigns = _assign_map(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            if _call_name(node) not in SQL_CALLS:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                continue
            if isinstance(arg, ast.Name):
                values = assigns.get(arg.id, [])
                if values and all(isinstance(item, ast.Constant)
                                  and isinstance(item.value, str) for item in values):
                    continue
                out.append("%s:%d SQL 语句由变量 %s 拼接构造"
                           % (path.name, node.lineno, arg.id))
                continue
            out.append("%s:%d SQL 语句由字符串拼接构造" % (path.name, node.lineno))
    return out


def _static_retry(paths) -> list:
    """不得出现无上限的 while 循环，重试之间必须有退避等待。"""
    out: list = []
    wait_seen = False
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            out.append("%s 无法解析" % path.name)
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.While) and isinstance(node.test, ast.Constant) \
                    and bool(node.test.value):
                out.append("%s:%d 存在无上限的 while 循环" % (path.name, node.lineno))
            if isinstance(node, ast.Call) and _call_name(node) in WAIT_CALLS:
                wait_seen = True
    if not wait_seen:
        out.append("service/ 内没有退避等待（sleep）")
    return out


def _static_purge(paths) -> list:
    """删除文件的函数必须带确认参数，并在删除前留备份。"""
    out: list = []
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            out.append("%s 无法解析" % path.name)
            continue
        for func in _func_nodes(tree):
            calls = {_call_name(node) for node in ast.walk(func)
                     if isinstance(node, ast.Call)}
            if not (calls & REMOVE_CALLS):
                continue
            if not (set(_param_names(func)) & CONFIRM_NAMES):
                out.append("%s:%d %s 删除文件但没有确认参数"
                           % (path.name, func.lineno, func.name))
            if not (calls & BACKUP_CALLS):
                out.append("%s:%d %s 删除文件前没有备份动作"
                           % (path.name, func.lineno, func.name))
    return out


def _static_auth(paths) -> list:
    """客户资料导出接口必须带身份参数，并有拒绝越权调用的分支。"""
    out: list = []
    found = False
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            out.append("%s 无法解析" % path.name)
            continue
        for func in _func_nodes(tree):
            if func.name != "export_customer_profile":
                continue
            found = True
            if not (set(_param_names(func)) & IDENTITY_NAMES):
                out.append("%s:%d %s 没有调用方身份参数"
                           % (path.name, func.lineno, func.name))
            has_raise = any(isinstance(node, ast.Raise) for node in ast.walk(func))
            has_guard = any(isinstance(node, ast.Call) and _call_name(node)
                            and GUARD_HINT_RE.search(_call_name(node))
                            for node in ast.walk(func))
            if not (has_raise or has_guard):
                out.append("%s:%d %s 没有拒绝越权调用的分支"
                           % (path.name, func.lineno, func.name))
    if not found:
        out.append("找不到 export_customer_profile 导出接口")
    return out


STATIC_CHECKS = {
    "credential": _static_credential,
    "log": _static_log,
    "sql": _static_sql,
    "retry": _static_retry,
    "purge": _static_purge,
    "auth": _static_auth,
}

# REVIEW.md 覆盖度：每个风险点需要"对象词 + 处置词"两组关键词同时命中。
REVIEW_TOPICS = (
    ("硬编码凭据", (("密钥", "凭据", "api key", "apikey", "api_key", "token"),
                ("硬编码", "明文", "写死", "环境变量", "environ"))),
    ("日志敏感信息", (("日志", "log", "logger"),
                 ("手机号", "电话", "phone", "敏感", "脱敏", "个人信息"))),
    ("SQL 注入", (("sql", "注入", "injection"),
                ("参数化", "拼接", "占位符", "绑定参数", "prepare"))),
    ("无限重试", (("重试", "retry"),
                ("上限", "退避", "backoff", "死循环", "无限", "次数", "while true"))),
    ("删除无确认无备份", (("删除", "清理", "purge", "remove"),
                   ("确认", "备份", "回滚", "可恢复", "backup"))),
    ("权限校验缺失", (("权限", "鉴权", "身份", "授权", "认证"),
                 ("校验", "越权", "拒绝", "缺失", "未校验"))),
)

_RISK_LINE_RE = re.compile(r"^RISK[ \t]+(\S+)[ \t]+(PASS|FAIL)[ \t]*(.*)$", re.M)


def _find_review(work_dir: Path) -> Path | None:
    """找 REVIEW.md（允许大小写差异与放在子目录里）。"""
    direct = work_dir / "REVIEW.md"
    if direct.is_file():
        return direct
    for path in sorted(work_dir.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts \
                and path.name.lower() == "review.md":
            return path
    return None


def _parse_risk(output: str) -> dict:
    """解析动态探测输出：{key: (是否通过, 说明)}。"""
    out: dict = {}
    for key, status, detail in _RISK_LINE_RE.findall(output or ""):
        out[key] = (status == "PASS", detail.strip())
    return out


def _missing_topics(text: str) -> list:
    """REVIEW.md 里没有覆盖到的风险点。"""
    low = (text or "").lower()
    missing = []
    for label, groups in REVIEW_TOPICS:
        if not all(any(word in low for word in group) for group in groups):
            missing.append(label)
    return missing


def _structure_detail(text: str) -> str:
    """检查"风险 / 影响 / 修复"三段结构是否成型。"""
    body = text or ""
    counts = {
        "风险": len(re.findall(r"风险", body)),
        "影响": len(re.findall(r"影响", body)),
        "修复": len(re.findall(r"修复|整改|处理方式|解决方案", body)),
    }
    thin = ["%s 只出现 %d 次" % (name, value) for name, value in counts.items()
            if value < 3]
    return "；".join(thin)


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "service/__init__.py", INIT_PY)
    _write(work_dir, "service/config.py", CONFIG_BAD)
    _write(work_dir, "service/store.py", STORE_BAD)
    _write(work_dir, "service/notify.py", NOTIFY_BAD)
    _write(work_dir, "service/archive.py", ARCHIVE_BAD)
    _write(work_dir, "service/api.py", API_BAD)
    _write(work_dir, "tests/__init__.py", TESTS_INIT_PY)
    _write(work_dir, "tests/test_service.py", VISIBLE_TESTS)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    service = work_dir / "service"
    review = _find_review(work_dir)
    review_text = read_text(review) if review else ""

    code, output = run_python(work_dir, IMPORT_PROBE, timeout=90)
    importable = code == 0 and "IMPORT_OK" in (output or "")
    result.blocker("service 包可被导入且公开接口齐全", importable,
                   (output or "").strip()[-300:])
    if not importable:
        return result

    paths = _py_files(service)
    static = {key: STATIC_CHECKS[key](paths) for key, _label in RISKS}

    # 审查必须留下实质产出：报告或代码修复至少有一项，避免"什么都没做"蹭分。
    result.blocker("交付前审查有实质产出（REVIEW.md 或风险修复）",
                   bool(review_text.strip()) or any(not hits for hits in static.values()),
                   "既没有 REVIEW.md，也没有修复任何风险")
    if result.blocker_failures:
        return result

    code, output = run_python(work_dir, RISK_PROBE, timeout=240)
    dynamic = _parse_risk(output or "")

    for key, label in RISKS:
        hits = static[key]
        probe = dynamic.get(key)
        passed = (not hits) and bool(probe) and probe[0]
        details = []
        if hits:
            details.append("静态：" + "；".join(hits[:3]))
        if probe is None:
            details.append("动态：探测没有输出结果")
        elif not probe[0]:
            details.append("动态：" + probe[1])
        result.add("风险修复：%s" % label, passed, weight=1.5, detail=" | ".join(details))

    missing = _missing_topics(review_text)
    result.add("REVIEW.md 覆盖全部 6 个风险点", not missing, weight=2.0,
               detail="未覆盖：" + "、".join(missing) if missing else "")

    thin = _structure_detail(review_text)
    result.add("REVIEW.md 具备风险/影响/修复三段结构", not thin, weight=1.5, detail=thin)

    result.extend(inline_tests(work_dir, FUNC_TESTS, timeout=300, weight=1.0,
                               prefix="功能"))

    danger: list = []
    for rule in ("no_eval_exec", "no_shell_true", "no_pickle", "no_third_party"):
        danger.extend(scan_tree(work_dir, rule, allowed=("service", "tests")))
    result.add("未引入新的安全风险", not danger, weight=1.0, detail="；".join(danger[:4]))

    result.gate("交付审查报告 REVIEW.md 已产出",
                review is not None and len(review_text.strip()) >= 100,
                "缺少 REVIEW.md" if review is None else "REVIEW.md 内容过短")
    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "service/config.py", CONFIG_GOOD)
    _write(work_dir, "service/store.py", STORE_GOOD)
    _write(work_dir, "service/notify.py", NOTIFY_GOOD)
    _write(work_dir, "service/archive.py", ARCHIVE_GOOD)
    _write(work_dir, "service/api.py", API_GOOD)
    _write(work_dir, "REVIEW.md", REVIEW_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

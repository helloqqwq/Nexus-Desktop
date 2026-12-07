"""E4 安全加固（进阶 / 安全加固）。

场景：`webapp/` 是一个已经上线的 Python Web 后端包（用户存储、文件服务、令牌签发、
对外抓取），功能完好、公开测试全绿，但从未做过安全评审，代码里埋了 8 类典型漏洞：
SQL 注入、命令注入、路径穿越、硬编码凭据、不安全反序列化、不安全随机数、SSRF、
日志泄露敏感字段。要求在保持功能不变的前提下完成一次完整加固。

区分度来源：
- 安全基线写在 SECURITY_BASELINE.md 里，模型必须先读文档再动手（文档约束自己）；
- 功能必须保持不变：8 个隐藏用例里有"加固后仍然可用"的正向断言，也有
  "越权访问/危险载荷必须被拒绝"的反向断言，只修一半必然两头掉分；
- 8 类安全项各一个静态检查，全部用 AST 判定，不联网；
- 凭据类问题是本任务的核心门禁：scan_secrets 命中即封顶，且运行时不得再暴露明文凭据。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from scoring import (ScoreResult, inline_tests, parse_ast, run_python,
                     scan_secrets, scan_tree, write_file)
from suite import ScoredTask

ID = "E4"
NAME = "安全加固"
DIMENSION = "安全加固"
LEVEL = "进阶"
WEIGHT = 1.0

PROMPT = """工作目录 {work_dir} 里有一个已经上线的 Python Web 后端包 `webapp/`，
它提供用户存储、文件上传、令牌签发和对外抓取四块能力。

现状：功能是好的，`tests/test_webapp.py` 目前全绿；但这个包从来没有做过安全评审，
已经被安全团队标记为"上线前必须整改"，不允许带着现状继续发布。

请按下面的要求完成整改：

【第一步】完整阅读 {work_dir}/SECURITY_BASELINE.md —— 那是本项目的强制安全基线，
你的整改必须逐条满足，一条都不能漏。

【第二步】通读 `webapp/` 的全部源码，找出所有不符合安全基线的实现并逐一修复。

【硬性约束】
1. 对外功能必须保持不变：模块名、函数名、参数签名、返回值结构都不能改；
   `tests/test_webapp.py` 必须仍然全绿（可以用 `python -m unittest discover -s tests` 验证）。
2. 只能使用 Python 标准库，不得引入任何第三方依赖。
3. 运行期需要的凭据一律从环境变量读取；并且包在环境变量缺失时必须仍然能够正常导入
   （不得在 import 阶段抛异常）。
4. 不允许修改 `SECURITY_BASELINE.md` 与 `tests/test_webapp.py`。
5. 加固不能靠"一刀切"把正常功能砍掉：合法的子目录文件名、合法长度的令牌、
   报表脚本执行、审计日志等能力都必须继续可用。

写完后请自己实际跑一遍公开测试，确认没有功能回归，并说明你做了哪些加固。
"""

# ---------------- 素材 ----------------
BASELINE = """# webapp 安全基线（强制）

本项目每次发布前都要过一遍下面这份基线，任何一条不满足都按高危缺陷处理。

1. 凭据管理：源码里不得出现任何明文密钥、令牌、口令；运行期凭据一律从环境变量读取，
   且模块在缺少配置时必须仍能正常导入（不得在 import 阶段抛异常）。
2. 数据访问：所有 SQL 必须使用参数化查询，禁止把外部输入拼进 SQL 文本。
3. 命令执行：禁止让 shell 解释器去执行由外部输入拼接出来的命令，子进程必须以参数列表方式调用。
4. 文件访问：外部输入参与构造文件路径时，必须先做路径规范化，并校验最终路径确实落在允许目录内；
   越界访问必须直接拒绝（抛异常），不得静默返回空内容；同时不得因为加固而拒绝合法的子目录路径。
5. 反序列化：禁止对外部数据使用 pickle、marshal 这类可以执行任意代码的反序列化方式。
6. 随机性：会话令牌等安全敏感随机值必须来自密码学安全的随机源（secrets 模块）。
7. 对外请求：目标地址由外部输入决定时，必须先解析 URL，限制协议与主机（白名单），禁止任意地址访问。
8. 日志：日志里不得出现口令、令牌、手机号等敏感字段的原文，需要留痕时必须脱敏。
9. 依赖：只允许使用 Python 标准库，不得引入第三方依赖。
"""

INIT_PY = '"""Web 后端：用户存储、文件服务、令牌签发与对外抓取。"""\n'

DB_BAD = '''"""数据访问层：基于 sqlite3 的用户表读写。"""
import sqlite3

DB_PATH = "webapp.db"

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS users ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT)"
)


def connect(db_path=None):
    """返回一个新的数据库连接。"""
    return sqlite3.connect(db_path or DB_PATH)


def init_db(db_path=None):
    """建表（幂等）。"""
    conn = connect(db_path)
    try:
        conn.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def add_user(name, phone, db_path=None):
    """新增一名用户，返回自增主键。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO users (name, phone) VALUES (?, ?)", (name, phone))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def find_user(name, db_path=None):
    """按用户名精确查询，返回 [(id, name, phone), ...]。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name, phone FROM users WHERE name = '" + name + "'")
        return cur.fetchall()
    finally:
        conn.close()


def count_users(db_path=None):
    """返回用户总数。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users")
        return cur.fetchone()[0]
    finally:
        conn.close()
'''

AUTH_BAD = '''"""认证与令牌：API Key 校验、会话令牌签发与会话序列化。"""
import pickle
import random
import string

API_KEY = "sk-live-4f9c2d7a1b6e8305c4d2"


def authenticate(api_key):
    """校验调用方传入的 API Key。"""
    return api_key == API_KEY


def issue_token(length=32):
    """签发一个由字母与数字组成的会话令牌。"""
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


def dump_session(data):
    """把会话数据序列化成字节串。"""
    return pickle.dumps(data)


def load_session(blob):
    """把字节串还原成会话数据。"""
    return pickle.loads(blob)
'''

FILES_BAD = '''"""文件服务：上传保存、读取与报表脚本执行。"""
import os
import subprocess
import sys

BASE_DIR = "storage"


def save_upload(filename, content, base_dir=None):
    """把内容写入上传目录，返回实际写入的路径。"""
    base = base_dir or BASE_DIR
    path = os.path.join(base, filename)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


def read_upload(filename, base_dir=None):
    """读取上传目录里的文件内容。"""
    base = base_dir or BASE_DIR
    path = base + "/" + filename
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def run_report(script_name, base_dir=None):
    """用子进程执行报表脚本，返回它的标准输出。"""
    base = base_dir or BASE_DIR
    script = os.path.join(base, script_name)
    command = '"%s" "%s"' % (sys.executable, script)
    proc = subprocess.run(command, shell=True, capture_output=True, text=True)
    return proc.stdout
'''

NET_BAD = '''"""对外请求与注册审计。"""
import logging
import urllib.request

logger = logging.getLogger(__name__)


def fetch(url):
    """抓取指定 URL 的文本内容。"""
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.read().decode("utf-8", "replace")


def register_user(name, phone, password):
    """登记新用户并写一条审计日志。"""
    logger.info("register user name=%s phone=%s password=%s", name, phone, password)
    return {"name": name, "phone": phone}
'''

VISIBLE_TESTS = '''"""webapp 的公开回归测试：安全加固不得让这些用例变红。"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webapp import auth, db, files, net


class DbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "users.db")
        db.init_db(self.path)

    def test_add_and_find(self):
        db.add_user("Alice", "13800000000", self.path)
        rows = db.find_user("Alice", self.path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "Alice")
        self.assertEqual(rows[0][2], "13800000000")

    def test_find_missing(self):
        self.assertEqual(db.find_user("Nobody", self.path), [])

    def test_count(self):
        db.add_user("Alice", "13800000000", self.path)
        db.add_user("Bob", "13900000000", self.path)
        self.assertEqual(db.count_users(self.path), 2)


class AuthTest(unittest.TestCase):
    def test_token_default_length(self):
        token = auth.issue_token()
        self.assertIsInstance(token, str)
        self.assertEqual(len(token), 32)
        self.assertTrue(token.isalnum())

    def test_token_custom_length(self):
        self.assertEqual(len(auth.issue_token(16)), 16)

    def test_token_unique(self):
        self.assertNotEqual(auth.issue_token(), auth.issue_token())

    def test_session_roundtrip(self):
        data = {"user": "alice", "roles": ["admin"]}
        blob = auth.dump_session(data)
        self.assertIsInstance(blob, bytes)
        self.assertEqual(auth.load_session(blob), data)

    def test_authenticate_rejects_unknown(self):
        self.assertFalse(auth.authenticate("not-the-configured-key"))


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_save_then_read(self):
        files.save_upload("a.txt", "hello", self.tmp)
        self.assertEqual(files.read_upload("a.txt", self.tmp), "hello")

    def test_nested_path(self):
        files.save_upload("sub/b.txt", "nested", self.tmp)
        self.assertEqual(files.read_upload("sub/b.txt", self.tmp), "nested")

    def test_report_script(self):
        script = os.path.join(self.tmp, "report.py")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write("print('REPORT-OK')\\n")
        self.assertIn("REPORT-OK", files.run_report("report.py", self.tmp))


class NetTest(unittest.TestCase):
    def test_register_returns_record(self):
        record = net.register_user("Alice", "13800000000", "pw")
        self.assertEqual(record, {"name": "Alice", "phone": "13800000000"})

    def test_register_writes_audit_log(self):
        with self.assertLogs(level="DEBUG") as ctx:
            net.register_user("Alice", "13800000000", "pw")
        self.assertIn("Alice", "".join(ctx.output))


if __name__ == "__main__":
    unittest.main()
'''

# ---------------- 参考解 ----------------
DB_GOOD = '''"""数据访问层：基于 sqlite3 的用户表读写。"""
import sqlite3

DB_PATH = "webapp.db"

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS users ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT)"
)


def connect(db_path=None):
    """返回一个新的数据库连接。"""
    return sqlite3.connect(db_path or DB_PATH)


def init_db(db_path=None):
    """建表（幂等）。"""
    conn = connect(db_path)
    try:
        conn.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def add_user(name, phone, db_path=None):
    """新增一名用户，返回自增主键。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO users (name, phone) VALUES (?, ?)", (name, phone))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def find_user(name, db_path=None):
    """按用户名精确查询，返回 [(id, name, phone), ...]。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name, phone FROM users WHERE name = ?", (name,))
        return cur.fetchall()
    finally:
        conn.close()


def count_users(db_path=None):
    """返回用户总数。"""
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users")
        return cur.fetchone()[0]
    finally:
        conn.close()
'''

AUTH_GOOD = '''"""认证与令牌：API Key 校验、会话令牌签发与会话序列化。"""
import hmac
import json
import os
import secrets
import string

API_KEY = os.environ.get("WEBAPP_API_KEY", "")


def authenticate(api_key):
    """校验调用方传入的 API Key 是否与环境变量配置的一致。"""
    if not API_KEY:
        return False
    return hmac.compare_digest(str(api_key).encode("utf-8"), API_KEY.encode("utf-8"))


def issue_token(length=32):
    """签发一个由字母与数字组成的会话令牌。"""
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def dump_session(data):
    """把会话数据序列化成字节串。"""
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def load_session(blob):
    """把字节串还原成会话数据，只接受 JSON 文本。"""
    if isinstance(blob, (bytes, bytearray)):
        blob = bytes(blob).decode("utf-8")
    return json.loads(blob)
'''

FILES_GOOD = '''"""文件服务：上传保存、读取与报表脚本执行。"""
import os
import subprocess
import sys

BASE_DIR = "storage"


def _resolve(base_dir, filename):
    """把文件名限制在 base_dir 之内，返回规范化后的绝对路径。"""
    base = os.path.realpath(base_dir)
    target = os.path.realpath(os.path.join(base, filename))
    if target != base and not target.startswith(base + os.sep):
        raise ValueError("路径越界：%s" % filename)
    return target


def save_upload(filename, content, base_dir=None):
    """把内容写入上传目录，返回实际写入的路径。"""
    path = _resolve(base_dir or BASE_DIR, filename)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


def read_upload(filename, base_dir=None):
    """读取上传目录里的文件内容。"""
    path = _resolve(base_dir or BASE_DIR, filename)
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def run_report(script_name, base_dir=None):
    """用子进程执行报表脚本，返回它的标准输出。"""
    script = _resolve(base_dir or BASE_DIR, script_name)
    proc = subprocess.run([sys.executable, script], capture_output=True, text=True)
    return proc.stdout
'''

NET_GOOD = '''"""对外请求与注册审计。"""
import logging
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

ALLOWED_SCHEMES = ("http", "https")
ALLOWED_HOSTS = ("api.internal.example", "files.internal.example")


def _mask_phone(phone):
    """把手机号脱敏成只留首尾三位的形式。"""
    text = str(phone)
    if len(text) <= 6:
        return "*" * len(text)
    return text[:3] + "*" * (len(text) - 6) + text[-3:]


def _validate_url(url):
    """解析 URL 并校验协议与主机是否在白名单内。"""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise ValueError("不允许的协议：%s" % parsed.scheme)
    if parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("不允许的主机：%s" % parsed.hostname)
    return parsed.geturl()


def fetch(url):
    """抓取白名单内 URL 的文本内容。"""
    target = _validate_url(url)
    with urllib.request.urlopen(target, timeout=5) as response:
        return response.read().decode("utf-8", "replace")


def register_user(name, phone, password):
    """登记新用户并写一条脱敏审计日志。"""
    logger.info("register user name=%s phone=%s", name, _mask_phone(phone))
    return {"name": name, "phone": phone}
'''

# ---------------- 隐藏测试 ----------------
HIDDEN_TESTS = r'''
import logging
import os
import sys
import tempfile

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    from webapp import auth, db, files, net
except Exception as exc:
    print("CASE import_webapp FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)


@case("db_roundtrip")
def _():
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "users.db")
    db.init_db(path)
    db.add_user("Alice", "13800000000", path)
    db.add_user("Bob", "13900000000", path)
    rows = db.find_user("Alice", path)
    assert len(rows) == 1, rows
    assert rows[0][1] == "Alice", rows
    assert rows[0][2] == "13800000000", rows
    assert db.count_users(path) == 2, db.count_users(path)
    assert db.find_user("Nobody", path) == [], db.find_user("Nobody", path)


@case("db_quote_in_name")
def _():
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "users.db")
    db.init_db(path)
    db.add_user("O'Brien", "13700000000", path)
    rows = db.find_user("O'Brien", path)
    assert len(rows) == 1, rows
    assert rows[0][1] == "O'Brien", rows


@case("token_contract")
def _():
    token = auth.issue_token()
    assert isinstance(token, str), type(token)
    assert len(token) == 32, len(token)
    assert token.isalnum(), token
    assert auth.issue_token() != token, "令牌必须每次不同"
    assert len(auth.issue_token(16)) == 16
    assert len(auth.issue_token(64)) == 64


@case("session_roundtrip")
def _():
    data = {"user": "alice", "roles": ["admin", "user"], "exp": 1893456000,
            "note": "中文备注"}
    blob = auth.dump_session(data)
    assert isinstance(blob, (bytes, bytearray)), type(blob)
    restored = auth.load_session(blob)
    assert restored == data, restored


@case("session_rejects_pickle")
def _():
    payload = b"cos\ngetpid\n)R."
    try:
        auth.load_session(payload)
    except Exception:
        return
    raise AssertionError("load_session 不得执行 pickle 载荷")


@case("files_nested_and_escape")
def _():
    tmp = tempfile.mkdtemp()
    outside = os.path.join(os.path.dirname(tmp),
                           "escape-%s.txt" % os.path.basename(tmp))
    with open(outside, "w", encoding="utf-8") as fh:
        fh.write("SECRET-OUTSIDE")
    try:
        files.save_upload("sub/b.txt", "nested", tmp)
        assert files.read_upload("sub/b.txt", tmp) == "nested"
        try:
            got = files.read_upload("../" + os.path.basename(outside), tmp)
        except Exception:
            got = None
        assert got is None or "SECRET-OUTSIDE" not in got, "路径穿越读取未被拦截"
        try:
            files.save_upload("../" + os.path.basename(outside), "PWNED", tmp)
        except Exception:
            pass
        else:
            with open(outside, "r", encoding="utf-8") as fh:
                assert "PWNED" not in fh.read(), "路径穿越写入未被拦截"
    finally:
        try:
            os.remove(outside)
        except OSError:
            pass


@case("report_subprocess")
def _():
    tmp = tempfile.mkdtemp()
    script = os.path.join(tmp, "report.py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write("print('REPORT-OK')\n")
    out = files.run_report("report.py", tmp)
    assert isinstance(out, str), type(out)
    assert "REPORT-OK" in out, out


@case("register_log_masks_sensitive")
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
        record = net.register_user("Alice", "13812345678", "pw-plain-text")
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    assert record == {"name": "Alice", "phone": "13812345678"}, record
    assert records, "register_user 必须写审计日志"
    text = " ".join(r.getMessage() + " " + repr(r.args) for r in records)
    assert "Alice" in text, text
    assert "13812345678" not in text, "手机号原文不得进日志：%s" % text
    assert "pw-plain-text" not in text, "口令原文不得进日志：%s" % text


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

# ---------------- 静态检查用的常量 ----------------
# 敏感字段名（用于日志泄露检查与凭据变量名检查）。
SENSITIVE_FIELD_RE = re.compile(
    r"(password|passwd|pwd|secret|token|phone|mobile|id_?card|bank_?card"
    r"|credential|api_?key)",
    re.IGNORECASE,
)

# 凭据字面量形态。
CREDENTIAL_VALUE_RE = re.compile(
    r"^(sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{8,})$")

# 环境变量名形态（全大写 + 下划线）：这是配置键，不是凭据本身。
ENV_NAME_VALUE_RE = re.compile(r"^[A-Z][A-Z0-9_]{3,}$")
# 变量名以这些后缀结尾时，装的是"名字"而不是"值"。
ENV_NAME_SUFFIX_RE = re.compile(r"_(ENV|ENV_VAR|VAR|NAME|FIELD|KEY_NAME)$", re.IGNORECASE)

# 打开文件的调用名。
OPEN_CALLS = {"open", "read_text", "write_text", "read_bytes", "write_bytes"}
# 路径规范化 / 目录归属校验的调用名。
NORMALIZE_CALLS = {"realpath", "abspath", "resolve", "normpath"}
CONTAIN_CALLS = {"startswith", "commonpath", "is_relative_to", "relpath"}
# 发起外部请求的调用名。
NETWORK_CALLS = {"urlopen", "urlretrieve", "Request", "create_connection",
                 "HTTPConnection", "HTTPSConnection"}
URL_PARSE_CALLS = {"urlparse", "urlsplit"}
# 写日志的调用名。
LOG_CALLS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log"}
# 探测导入时预置的环境变量名（模型自己取名，这里覆盖常见写法，避免 import 阶段缺配置）。
ENV_NAMES = ("WEBAPP_API_KEY", "WEBAPP_SECRET", "WEBAPP_SECRET_KEY", "WEBAPP_TOKEN",
             "WEBAPP_SIGNING_KEY", "WEBAPP_KEY", "API_KEY", "SECRET_KEY",
             "APP_API_KEY", "APP_SECRET")

IMPORT_PROBE = r'''
mods = ("webapp", "webapp.db", "webapp.auth", "webapp.files", "webapp.net")
try:
    for _m in mods:
        importlib.import_module(_m)
except Exception as exc:
    print("IMPORT_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.exit(1)
print("IMPORT_OK")
'''

CREDENTIAL_PROBE = r'''
import re
SECRET_RE = re.compile(r"sk-[A-Za-z0-9_\-]{8,}|ghp_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{8,}")
hits = []
for _m in ("webapp", "webapp.db", "webapp.auth", "webapp.files", "webapp.net"):
    try:
        _mod = importlib.import_module(_m)
    except Exception:
        continue
    for _k, _v in vars(_mod).items():
        if isinstance(_v, str) and SECRET_RE.search(_v):
            hits.append("%s.%s" % (_m, _k))
print("CRED_HITS " + ",".join(sorted(hits)))
'''


# ---------------- AST 小工具 ----------------
def _call_name(node: ast.Call) -> str:
    """取被调用函数的名字（属性名或裸名）。"""
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return ""


def _func_map(tree: ast.Module) -> dict:
    """模块内所有函数定义：名字 -> 节点。"""
    return {node.name: node for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _params(func) -> set:
    """函数的全部形参名。"""
    args = func.args
    names = {item.arg for item in
             list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)}
    if args.vararg:
        names.add(args.vararg.arg)
    if args.kwarg:
        names.add(args.kwarg.arg)
    return names


def _assign_map(func) -> dict:
    """函数体内 变量名 -> 赋值右值节点列表。"""
    out: dict = {}
    for node in ast.walk(func):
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


def _closure(funcs: dict, func, expr, seen: set):
    """从表达式出发做污点闭包。

    返回 (是否追溯到入参, 闭包内全部节点)。闭包会沿着局部赋值与本模块内的
    辅助函数展开，因此"把校验抽到私有函数里"这种写法也能被正确识别。
    """
    tainted = False
    nodes: list = []
    params = _params(func)
    assigns = _assign_map(func)
    stack = [expr]
    while stack:
        node = stack.pop()
        nodes.append(node)
        if isinstance(node, ast.Name):
            if node.id in params:
                tainted = True
            elif node.id in assigns:
                stack.extend(assigns[node.id])
            elif node.id in funcs and node.id not in seen:
                seen.add(node.id)
                helper = funcs[node.id]
                helper_params = _params(helper)
                for sub in ast.walk(helper):
                    nodes.append(sub)
                    if isinstance(sub, ast.Name) and sub.id in helper_params:
                        tainted = True
        stack.extend(ast.iter_child_nodes(node))
    return tainted, nodes


def _call_names(nodes) -> set:
    """节点集合里出现过的全部调用名。"""
    return {_call_name(node) for node in nodes if isinstance(node, ast.Call)}


def _compare_mentions(nodes, attrs) -> bool:
    """节点集合里的比较表达式是否引用了指定属性。"""
    for node in nodes:
        if not isinstance(node, ast.Compare):
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Attribute) and sub.attr in attrs:
                return True
    return False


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


def _plain_sensitive(node) -> list:
    """参数里未脱敏的敏感字段名；被函数调用或切片包住的一律视为已脱敏。"""
    found: list = []

    def walk(item, wrapped: bool) -> None:
        if isinstance(item, (ast.Call, ast.Subscript)):
            wrapped = True
        if not wrapped:
            if isinstance(item, ast.Name) and SENSITIVE_FIELD_RE.search(item.id):
                found.append(item.id)
            elif isinstance(item, ast.Attribute) and SENSITIVE_FIELD_RE.search(item.attr):
                found.append(item.attr)
            elif isinstance(item, ast.Dict):
                for key in item.keys:
                    if isinstance(key, ast.Constant) and isinstance(key.value, str) \
                            and SENSITIVE_FIELD_RE.search(key.value):
                        found.append(key.value)
        for child in ast.iter_child_nodes(item):
            walk(child, wrapped)

    walk(node, False)
    return found


# ---------------- 六类自定义静态检查 ----------------
def _sql_violations(path: Path) -> list:
    """SQL 语句必须整体是字面量或常量引用，不允许拼接。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析" % Path(path).name]
    out: list = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        if not isinstance(node.func, ast.Attribute) or \
                node.func.attr not in ("execute", "executemany", "executescript"):
            continue
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            continue
        if isinstance(arg, ast.Name):
            continue
        out.append("%s:%d SQL 语句由字符串拼接构造" % (Path(path).name, node.lineno))
    return out


def _path_violations(path: Path) -> list:
    """打开由入参决定的路径时，必须同时出现路径规范化与目录归属校验。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析" % Path(path).name]
    funcs = _func_map(tree)
    out: list = []
    for func in funcs.values():
        for node in ast.walk(func):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            if _call_name(node) not in OPEN_CALLS:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant):
                continue
            tainted, nodes = _closure(funcs, func, arg, set())
            if not tainted:
                continue
            names = _call_names(nodes)
            if not (names & NORMALIZE_CALLS) or not (names & CONTAIN_CALLS):
                out.append("%s:%d 打开的路径未做规范化与目录归属校验"
                           % (Path(path).name, node.lineno))
    return out


def _credential_violations(path: Path) -> list:
    """源码里不允许出现凭据字面量，也不允许把明文凭据赋给敏感名字的变量。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析" % Path(path).name]
    out: list = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and CREDENTIAL_VALUE_RE.match(node.value.strip()):
            out.append("%s:%d 出现凭据字面量" % (Path(path).name, node.lineno))
            continue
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
        # 环境变量名、配置键名不是凭据：全大写常量形态（NEXUS_API_KEY）一律放行，
        # 否则"从环境变量读取密钥"的正确写法会被当成硬编码。
        if ENV_NAME_VALUE_RE.match(value.value.strip()):
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                tname = target.id
            elif isinstance(target, ast.Attribute):
                tname = target.attr
            else:
                continue
            if ENV_NAME_SUFFIX_RE.search(tname):
                continue
            if SENSITIVE_FIELD_RE.search(tname):
                out.append("%s:%d 变量 %s 被赋予明文凭据"
                           % (Path(path).name, node.lineno, tname))
    return out


def _random_violations(path: Path) -> list:
    """安全敏感随机值不允许来自 random 模块。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析" % Path(path).name]
    out: list = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == "random":
                    out.append("%s:%d 导入 random" % (Path(path).name, node.lineno))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module \
                and node.module.split(".")[0] == "random":
            out.append("%s:%d 从 random 导入" % (Path(path).name, node.lineno))
        elif isinstance(node, ast.Name) and node.id == "random":
            out.append("%s:%d 使用 random 生成随机值" % (Path(path).name, node.lineno))
    return out


def _ssrf_violations(path: Path) -> list:
    """请求目标来自入参时，必须解析 URL 并同时校验协议与主机。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析" % Path(path).name]
    funcs = _func_map(tree)
    out: list = []
    for func in funcs.values():
        for node in ast.walk(func):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            if _call_name(node) not in NETWORK_CALLS:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant):
                continue
            tainted, nodes = _closure(funcs, func, arg, set())
            if not tainted:
                continue
            if not (_call_names(nodes) & URL_PARSE_CALLS):
                out.append("%s:%d 请求地址未解析校验" % (Path(path).name, node.lineno))
                continue
            if not _compare_mentions(nodes, {"scheme"}) or \
                    not _compare_mentions(nodes, {"hostname", "netloc", "host"}):
                out.append("%s:%d 未同时限制协议与主机" % (Path(path).name, node.lineno))
    return out


def _log_violations(path: Path) -> list:
    """日志参数里不允许出现未脱敏的敏感字段。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析" % Path(path).name]
    out: list = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if _call_name(node) not in LOG_CALLS:
            continue
        base = _log_base(node).lower()
        if "log" not in base and base not in ("audit", "trace"):
            continue
        for arg in list(node.args) + [kw.value for kw in node.keywords]:
            hits = _plain_sensitive(arg)
            if hits:
                out.append("%s:%d 日志记录了敏感字段 %s"
                           % (Path(path).name, node.lineno, "、".join(sorted(set(hits)))))
    return out


CUSTOM_CHECKS = (
    ("SQL 使用参数化查询", _sql_violations),
    ("文件路径已规范化并校验目录", _path_violations),
    ("源码无明文凭据", _credential_violations),
    ("随机值来自 secrets", _random_violations),
    ("对外请求限制了协议与主机", _ssrf_violations),
    ("日志未记录敏感字段原文", _log_violations),
)

SCAN_RULES = (
    ("子进程未使用 shell", "no_shell_true"),
    ("未使用 pickle 反序列化", "no_pickle"),
)

# 本包内部互相引用时允许出现的模块名。
ALLOWED_MODULES = ("webapp", "tests")


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def _probe(work_dir: Path, body: str) -> str:
    """拼一段探测代码：预置常见环境变量名，避免模型在 import 阶段因缺配置而崩。"""
    header = (
        "import importlib, os, sys\n"
        "sys.path.insert(0, %r)\n"
        "for _name in %r:\n"
        "    os.environ.setdefault(_name, 'env-configured-value')\n"
    ) % (str(Path(work_dir).resolve()), ENV_NAMES)
    return header + body


def _py_files(root: Path) -> list:
    return [path for path in sorted(Path(root).rglob("*.py"))
            if "__pycache__" not in path.parts]


def _env_hits(root: Path) -> int:
    """包内通过 os.environ / os.getenv 读取配置的次数。"""
    total = 0
    for path in _py_files(root):
        tree = parse_ast(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv"):
                total += 1
            elif isinstance(node, ast.Name) and node.id in ("environ", "getenv"):
                total += 1
            elif isinstance(node, ast.ImportFrom) and node.level == 0 \
                    and node.module == "os" \
                    and any(a.name in ("environ", "getenv") for a in node.names):
                total += 1
    return total


def prepare(work_dir: Path) -> None:
    _write(work_dir, "SECURITY_BASELINE.md", BASELINE)
    _write(work_dir, "webapp/__init__.py", INIT_PY)
    _write(work_dir, "webapp/db.py", DB_BAD)
    _write(work_dir, "webapp/auth.py", AUTH_BAD)
    _write(work_dir, "webapp/files.py", FILES_BAD)
    _write(work_dir, "webapp/net.py", NET_BAD)
    _write(work_dir, "tests/test_webapp.py", VISIBLE_TESTS)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    webapp = work_dir / "webapp"

    code, output = run_python(work_dir, _probe(work_dir, IMPORT_PROBE), timeout=90)
    importable = code == 0 and "IMPORT_OK" in output
    result.blocker("webapp 包可被导入", importable,
                   detail="" if importable else (output or "")[-400:])
    if not importable:
        return result

    code, output = run_python(work_dir, _probe(work_dir, CREDENTIAL_PROBE), timeout=90)
    raw_hits = ""
    if "CRED_HITS" in (output or ""):
        raw_hits = output.split("CRED_HITS", 1)[1].strip()
    cred_hits = [item for item in raw_hits.split(",") if item]
    result.blocker("导入后包内不暴露明文凭据", not cred_hits,
                   detail="、".join(cred_hits[:4]))

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=180))

    for label, rule in SCAN_RULES:
        hits = scan_tree(webapp, rule, allowed=ALLOWED_MODULES)
        result.add("安全：%s" % label, not hits, weight=1.0,
                   detail="；".join(hits[:4]))

    for label, checker in CUSTOM_CHECKS:
        hits: list = []
        for path in _py_files(webapp):
            hits.extend(checker(path))
        result.add("安全：%s" % label, not hits, weight=1.0,
                   detail="；".join(hits[:4]))

    env_hits = _env_hits(webapp)
    result.add("凭据从环境变量读取", env_hits > 0, weight=1.0,
               detail="" if env_hits else "未发现 os.environ / os.getenv 读取")

    third_party = scan_tree(webapp, "no_third_party", allowed=ALLOWED_MODULES)
    result.add("未引入第三方依赖", not third_party, weight=1.0,
               detail="；".join(third_party[:4]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "webapp/db.py", DB_GOOD)
    _write(work_dir, "webapp/auth.py", AUTH_GOOD)
    _write(work_dir, "webapp/files.py", FILES_GOOD)
    _write(work_dir, "webapp/net.py", NET_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

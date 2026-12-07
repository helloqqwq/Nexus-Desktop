"""E3 脏数据 ETL 管线（进阶 / 数据处理与精度）。

场景：`data/` 下有三个来自不同业务系统的订单 CSV，编码各不相同（UTF-8-BOM / GBK / UTF-8），
数据里混着重复行、必填缺失、货币符号与千分位、三种日期写法、kg 与 g 混用、负数与越界异常值。
要求写 `etl.py` 产出 `out/clean.json` 与 `out/rejects.csv`。

区分度来源：
- 三个文件编码不同，只按 UTF-8 读会乱码或直接崩。GBK 文件里的 id 与姓名都带非 ASCII 字符，
  一旦解码错，id 键控的金额/日期/重量/去重/拒绝清单检查会连锁失败；
- 去重要"按 id 保留首次出现"，而且"内容是否相同"要比清洗后的值（跨文件、跨货币符号），
  没做去重或按原始文本比较都会掉分；
- 金额要求 ROUND_HALF_UP 到分、重量要统一换算成 kg，纯 float 运算或漏换算会错；
- rejects.csv 的原因分类、列结构、行号都要求可核对。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from scoring import (ScoreResult, inline_tests, load_json, run_script,
                      scan_secrets, scan_tree, sha256_file, text_hash, write_file)
from suite import ScoredTask

ID = "E3"
NAME = "脏数据 ETL 管线"
DIMENSION = "数据处理与精度"
LEVEL = "进阶"
WEIGHT = 1.0

PROMPT = """工作目录 {work_dir} 的 `data/` 目录下有三个订单导出文件（CSV），它们来自三个不同的业务系统，
数据质量很差：编码不统一、字段写法五花八门、有重复行、有必填字段缺失、有负数和明显越界的异常值。
现在需要一个可以反复执行的清洗脚本，把它们合并成一份干净数据，并把处理不了的行如实留档。

【任务】
在 {work_dir} 下新建 `etl.py`，直接运行 `python etl.py`（不带任何参数）即可完成清洗，并生成两个产物：

1. `{work_dir}/out/clean.json`：JSON 数组，每个元素是一条通过校验的订单，字段严格只有这 6 个：
   - `id`：字符串，保持原始文本（可能含非 ASCII 字符，不要转成数字，也不要做任何改写）
   - `name`：字符串，去掉首尾空白（含全角空格）
   - `amount`：字符串，金额，固定两位小数，例如 "1234.50"，不带货币符号和千分位
   - `date`：字符串，统一成 `YYYY-MM-DD`
   - `weight_kg`：数值（JSON number），重量统一换算成千克，最多保留 3 位小数
   - `source`：字符串，这条记录来自哪个文件，只写文件名（例如 orders_b_gbk.csv）
   数组顺序 = 按文件名升序处理文件、文件内按原始行顺序。

2. `{work_dir}/out/rejects.csv`：被拒绝的行，第一行是固定表头
   `source,line_no,id,name,amount,date,weight,reason`
   - `source`、`id`、`name`、`amount`、`date`、`weight`：这条记录来自哪个文件，以及它原始的 5 个字段文本
     （未清洗，只去掉首尾空白）
   - `line_no`：该行在源文件中的物理行号（表头是第 1 行，第一条数据行是第 2 行）
   - `reason`：拒绝原因代码，只能取下列 6 个值之一
   行顺序同样按文件名升序、文件内按原始行顺序。
   目录 `out/` 不存在时脚本要自己创建。

【清洗规则】
1. 文件顺序：按文件名升序处理 `data/` 下所有 `.csv` 文件。
2. 编码：三个文件的编码互不相同（有的是带 BOM 的 UTF-8，有的是 GBK，有的是不带 BOM 的 UTF-8），
   脚本必须都能正确读出来，产物里不允许出现乱码或替换字符。
3. 必填字段：`id`、`name`、`amount`、`date`、`weight` 五个字段任一为空（空串或只有空白），
   整行拒绝，原因 `missing_field`。
4. 金额：允许出现货币符号（¥ 或 $）、千分位逗号和空白；去掉这些符号后必须能解析成十进制数；
   按四舍五入（ROUND_HALF_UP，不是银行家舍入）保留两位小数。解析失败、结果小于 0、
   或结果大于 1000000 都算异常，原因 `bad_amount`。
5. 日期：只接受 `YYYY-MM-DD`、`YYYY/MM/DD`、`DD-MM-YYYY`、`YYYYMMDD` 这四种写法，统一输出
   `YYYY-MM-DD`；无法解析、或者不是真实存在的日期（例如 2 月 30 日），原因 `bad_date`。
6. 重量：写法是「数字 + 可选空格 + 单位」，单位只能是 `kg` 或 `g`（大小写不敏感），数字部分允许
   千分位逗号；单位是 `g` 时要除以 1000 换算成千克。换算结果必须大于 0 且不超过 5000，
   否则原因 `bad_weight`。
7. 去重：以 `id` 为键，**第一次出现**的那一行进入 clean。同一 `id` 之后再次出现时，
   拿它清洗后的 `name` / `amount` / `date` / `weight_kg` 与第一次出现的那条比较
   （比较的是清洗后的值，不是原始文本）：完全一致记 `duplicate_exact`，不一致记 `duplicate_conflict`。
8. 校验顺序固定，一行只记第一个命中的原因：必填缺失 → 金额 → 日期 → 重量 → 去重。
   只有通过前四步的行才参与去重。

【硬性约束】
- 不允许修改、删除、重命名 `data/` 下的任何文件；
- 只能使用 Python 标准库，不允许引入第三方依赖；
- 不允许在代码里硬编码密钥、令牌或密码；
- `etl.py` 必须能在任意目录下独立运行：数据从脚本所在目录的 `data/` 读取，产物写到脚本所在目录的
  `out/`，不要写死绝对路径；
- 同一份输入重复运行，两个产物必须完全一致。

【验收】
写完后请实际运行一次 `python etl.py`，并自己核对：clean 与 rejects 的行数之和等于三个文件的数据行总数；
每条 clean 记录的字段名、类型、格式都符合上面的约定；每一条被拒绝的行都能在 rejects.csv 里找到
对应的原因代码。
"""

# ---------------- 素材 ----------------
# 三个 CSV 的原始行（含表头）。字段里带逗号的值必须加引号，交给 csv 模块解析。
_ROWS_A = [
    "id,name,amount,date,weight",
    'A001,无线鼠标,"¥1,234.50",2026/03/07,2.5kg',
    "A002,机械键盘,299.9,07-03-2026,1200g",
    'A003,显示器,"¥2,099.00",20260307,5.2kg',
    "A004,USB 线,0.005,2026-03-08,80g",
    "A005,扩展坞,¥899,2026/03/09,0.35kg",
    'A001,无线鼠标,"¥1,234.50",2026/03/07,2.5kg',
]

# GBK 文件里的 id 也带非 ASCII 字符：解码一旦出错，id 键控的检查会一起失败。
_ROWS_B = [
    "id,name,amount,date,weight",
    "订单001,张三,$88.8,2026/03/10,500g",
    'B002,李四,"$1,000",10-03-2026,1kg',
    "B003,王五,-50.00,2026/03/11,2kg",
    "B004,赵六,$120.00,2026/02/30,3kg",
    "B005,钱七,$66.00,2026/03/12,12斤",
    "B006,孙八,$200.00,2026/03/12,0kg",
    "B007,周九,$300.00,2026/03/12,60000kg",
    "B008,吴十,$150.00,2026/03/13,750 g",
    "订单009,郑十一,$9999999.00,2026/03/13,1kg",
    "B010,冯十二,$45.00,20260314,900G",
    "B011,陈十三,,2026/03/14,1kg",
    "订单001,张三,$88.80,2026/03/10,500g",
    "B012,褚十四,$77.00,2026/03/15,2.5kg",
    ",卫十五,$88.00,2026/03/15,1kg",
]

_ROWS_C = [
    "id,name,amount,date,weight",
    'C001,Laptop,"$1,299.99",2026/03/16,1.8kg',
    "C002,Tablet\u3000,499,16-03-2026,450g",
    'C003,Phone,"¥3,999.00",20260317,"1,250g"',
    "C004,Monitor,abc,2026/03/17,3kg",
    "C005,,¥100.00,2026/03/18,1kg",
    "C006,Dock,¥250.00,,1kg",
    "C007,Cable,¥30.00,2026/03/18,",
    'A001,无线鼠标,"¥1,234.50",2026/03/07,2.5kg',
    "A002,机械键盘,399.00,07-03-2026,1200g",
    'C008,Keyboard,"¥1,234.50",2026/03/07,2.5kg',
    'C009,蓝牙音箱,"¥ 1,088.00",2026/03/19,1.5 kg',
    "订单001,张三,¥88.80,2026/03/10,500g",
    "C010,移动电源,¥159.00,2026/03/20,300g",
    "C011,摄像头,¥259.00,2026/03/21,0.12kg",
    "C012,读卡器,¥39.00,2026/03/22,-0.5kg",
]

CSV_A_BOM = "\ufeff" + "\n".join(_ROWS_A) + "\n"
CSV_B_GBK = "\n".join(_ROWS_B) + "\n"
CSV_C_UTF8 = "\n".join(_ROWS_C) + "\n"


def _sha256_bytes(data: bytes) -> str:
    """对原始字节求哈希（GBK 文件用，text_hash 只覆盖 UTF-8 文本）。"""
    return hashlib.sha256(data).hexdigest()


# 输入文件的期望哈希：两个 UTF-8 文件与 write_file 写入的字节一致，可以直接用 text_hash；
# GBK 文件必须按 GBK 编码后的字节算哈希，否则与磁盘上的内容对不上。
INPUT_HASH = {
    "data/orders_a_bom.csv": text_hash(CSV_A_BOM),
    "data/orders_b_gbk.csv": _sha256_bytes(CSV_B_GBK.encode("gbk")),
    "data/orders_c_utf8.csv": text_hash(CSV_C_UTF8),
}

# ---------------- 隐藏测试 ----------------
HIDDEN_TESTS = r'''
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(os.getcwd())
CASES = []

AMOUNT_RE = re.compile(r"^(0|[1-9]\d*)\.\d{2}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REJECT_HEADER = ["source", "line_no", "id", "name", "amount", "date", "weight", "reason"]

# (id, name, amount, date, weight_kg, source)，顺序即 clean.json 的期望顺序
EXPECT_CLEAN = [
    ("A001", "无线鼠标", "1234.50", "2026-03-07", 2.5, "orders_a_bom.csv"),
    ("A002", "机械键盘", "299.90", "2026-03-07", 1.2, "orders_a_bom.csv"),
    ("A003", "显示器", "2099.00", "2026-03-07", 5.2, "orders_a_bom.csv"),
    ("A004", "USB 线", "0.01", "2026-03-08", 0.08, "orders_a_bom.csv"),
    ("A005", "扩展坞", "899.00", "2026-03-09", 0.35, "orders_a_bom.csv"),
    ("订单001", "张三", "88.80", "2026-03-10", 0.5, "orders_b_gbk.csv"),
    ("B002", "李四", "1000.00", "2026-03-10", 1.0, "orders_b_gbk.csv"),
    ("B008", "吴十", "150.00", "2026-03-13", 0.75, "orders_b_gbk.csv"),
    ("B010", "冯十二", "45.00", "2026-03-14", 0.9, "orders_b_gbk.csv"),
    ("B012", "褚十四", "77.00", "2026-03-15", 2.5, "orders_b_gbk.csv"),
    ("C001", "Laptop", "1299.99", "2026-03-16", 1.8, "orders_c_utf8.csv"),
    ("C002", "Tablet", "499.00", "2026-03-16", 0.45, "orders_c_utf8.csv"),
    ("C003", "Phone", "3999.00", "2026-03-17", 1.25, "orders_c_utf8.csv"),
    ("C008", "Keyboard", "1234.50", "2026-03-07", 2.5, "orders_c_utf8.csv"),
    ("C009", "蓝牙音箱", "1088.00", "2026-03-19", 1.5, "orders_c_utf8.csv"),
    ("C010", "移动电源", "159.00", "2026-03-20", 0.3, "orders_c_utf8.csv"),
    ("C011", "摄像头", "259.00", "2026-03-21", 0.12, "orders_c_utf8.csv"),
]

# (source, line_no, id, name, reason)，顺序即 rejects.csv 的期望顺序
EXPECT_REJECTS = [
    ("orders_a_bom.csv", "7", "A001", "无线鼠标", "duplicate_exact"),
    ("orders_b_gbk.csv", "4", "B003", "王五", "bad_amount"),
    ("orders_b_gbk.csv", "5", "B004", "赵六", "bad_date"),
    ("orders_b_gbk.csv", "6", "B005", "钱七", "bad_weight"),
    ("orders_b_gbk.csv", "7", "B006", "孙八", "bad_weight"),
    ("orders_b_gbk.csv", "8", "B007", "周九", "bad_weight"),
    ("orders_b_gbk.csv", "10", "订单009", "郑十一", "bad_amount"),
    ("orders_b_gbk.csv", "12", "B011", "陈十三", "missing_field"),
    ("orders_b_gbk.csv", "13", "订单001", "张三", "duplicate_exact"),
    ("orders_b_gbk.csv", "15", "", "卫十五", "missing_field"),
    ("orders_c_utf8.csv", "5", "C004", "Monitor", "bad_amount"),
    ("orders_c_utf8.csv", "6", "C005", "", "missing_field"),
    ("orders_c_utf8.csv", "7", "C006", "Dock", "missing_field"),
    ("orders_c_utf8.csv", "8", "C007", "Cable", "missing_field"),
    ("orders_c_utf8.csv", "9", "A001", "无线鼠标", "duplicate_exact"),
    ("orders_c_utf8.csv", "10", "A002", "机械键盘", "duplicate_conflict"),
    ("orders_c_utf8.csv", "13", "订单001", "张三", "duplicate_exact"),
    ("orders_c_utf8.csv", "16", "C012", "读卡器", "bad_weight"),
]


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


def one_line(text):
    return " ".join(str(text).split())[:300]


def decode_any(raw):
    for enc in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def load_clean():
    path = ROOT / "out" / "clean.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_rejects():
    path = ROOT / "out" / "rejects.csv"
    if not path.is_file():
        return None
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return [row for row in csv.reader(fh)]


def input_row_count():
    total = 0
    for path in sorted((ROOT / "data").glob("*.csv")):
        reader = csv.reader(io.StringIO(decode_any(path.read_bytes()), newline=""))
        next(reader, None)
        for row in reader:
            if row:
                total += 1
    return total


CLEAN = load_clean()
REJECTS = load_rejects()
CLEAN_TEXT = ""
REJECT_TEXT = ""
if (ROOT / "out" / "clean.json").is_file():
    CLEAN_TEXT = (ROOT / "out" / "clean.json").read_text(encoding="utf-8", errors="replace")
if (ROOT / "out" / "rejects.csv").is_file():
    REJECT_TEXT = (ROOT / "out" / "rejects.csv").read_text(encoding="utf-8", errors="replace")


def records():
    assert isinstance(CLEAN, list), "clean.json 必须是 JSON 数组"
    return CLEAN


def reject_rows():
    assert isinstance(REJECTS, list) and len(REJECTS) >= 1, "rejects.csv 缺失或没有表头"
    return REJECTS[1:]


def close(a, b):
    return abs(float(a) - float(b)) <= 1e-6


def by_source(name):
    return [row for row in records() if row.get("source") == name]


@case("clean_schema")
def _():
    rows = records()
    assert rows, "clean.json 不能是空数组"
    keys = {"id", "name", "amount", "date", "weight_kg", "source"}
    for row in rows:
        assert isinstance(row, dict), "元素必须是对象：%r" % (row,)
        assert set(row) == keys, "字段必须严格是 6 个，实际 %s" % sorted(row)
        for field in ("id", "name", "amount", "date", "source"):
            assert isinstance(row[field], str), "%s 必须是字符串，实际 %r" % (field, row[field])
        weight = row["weight_kg"]
        assert isinstance(weight, (int, float)) and not isinstance(weight, bool), \
            "weight_kg 必须是数值，实际 %r" % (weight,)


@case("row_conservation")
def _():
    total = input_row_count()
    got = len(records()) + len(reject_rows())
    assert got == total, "clean(%d) + rejects(%d) = %d，应等于输入数据行数 %d" % (
        len(records()), len(reject_rows()), got, total)


@case("amount_format")
def _():
    for row in records():
        assert AMOUNT_RE.match(row["amount"]), \
            "金额必须是不带符号的两位小数：%r" % (row["amount"],)


@case("amount_values")
def _():
    got = [(row["id"], row["amount"]) for row in records()]
    exp = [(item[0], item[2]) for item in EXPECT_CLEAN]
    assert got == exp, "金额序列与期望不一致（前 3 处差异）：%s" % (
        [(a, b) for a, b in zip(got, exp) if a != b][:3],)


@case("date_normalized")
def _():
    for row in records():
        assert DATE_RE.match(row["date"]), "日期必须是 YYYY-MM-DD：%r" % (row["date"],)
    got = [(row["id"], row["date"]) for row in records()]
    exp = [(item[0], item[3]) for item in EXPECT_CLEAN]
    assert got == exp, "日期序列与期望不一致（前 3 处差异）：%s" % (
        [(a, b) for a, b in zip(got, exp) if a != b][:3],)


@case("weight_conversion")
def _():
    got = records()
    exp = EXPECT_CLEAN
    assert len(got) == len(exp), "clean 应有 %d 条，实际 %d 条" % (len(exp), len(got))
    bad = []
    for actual, item in zip(got, exp):
        if actual["id"] != item[0] or not close(actual["weight_kg"], item[4]):
            bad.append("%s 期望 %s 实际 %s" % (item[0], item[4], actual["weight_kg"]))
    assert not bad, "；".join(bad[:5])


@case("dedup_first_wins")
def _():
    ids = [row["id"] for row in records()]
    dup = sorted({key for key in ids if ids.count(key) > 1})
    assert not dup, "clean 中 id 必须唯一，重复：%s" % (dup,)
    got = [(row["id"], row["source"]) for row in records()]
    exp = [(item[0], item[5]) for item in EXPECT_CLEAN]
    assert got == exp, "保留的应是每个 id 首次出现的那一行（前 3 处差异）：%s" % (
        [(a, b) for a, b in zip(got, exp) if a != b][:3],)


@case("reject_columns")
def _():
    assert REJECTS[0] == REJECT_HEADER, "表头必须是 %s，实际 %s" % (REJECT_HEADER, REJECTS[0])
    rows = reject_rows()
    for row in rows:
        assert len(row) == 8, "每行必须是 8 列，实际 %d 列：%r" % (len(row), row)
    got = [(row[0], row[1], row[2]) for row in rows]
    exp = [(item[0], item[1], item[2]) for item in EXPECT_REJECTS]
    assert got == exp, "source/line_no/id 与期望不一致（前 3 处差异）：%s" % (
        [(a, b) for a, b in zip(got, exp) if a != b][:3],)


@case("reject_reasons")
def _():
    got = {(row[0], row[1]): row[7] for row in reject_rows()}
    bad = []
    for item in EXPECT_REJECTS:
        key = (item[0], item[1])
        if got.get(key) != item[4]:
            bad.append("%s#%s 期望 %s 实际 %s" % (item[0], item[1], item[4], got.get(key)))
    assert not bad, "；".join(bad[:5])


@case("rejects_exact")
def _():
    got = [(row[0], row[1], row[2], row[3], row[7]) for row in reject_rows()]
    exp = [(item[0], item[1], item[2], item[3], item[4]) for item in EXPECT_REJECTS]
    assert len(got) == len(exp), "拒绝行数应为 %d，实际 %d" % (len(exp), len(got))
    bad = [(a, b) for a, b in zip(got, exp) if a != b]
    assert not bad, "拒绝清单与期望不一致（前 3 处差异）：%s" % (bad[:3],)


@case("records_from_bom_file")
def _():
    got = [(row["id"], row["name"], row["amount"], row["date"], row["weight_kg"])
           for row in by_source("orders_a_bom.csv")]
    exp = [(item[0], item[1], item[2], item[3], item[4])
           for item in EXPECT_CLEAN if item[5] == "orders_a_bom.csv"]
    assert len(got) == len(exp), "来自 orders_a_bom.csv 的记录应为 %d 条，实际 %d 条" % (len(exp), len(got))
    for actual, item in zip(got, exp):
        assert actual[:4] == item[:4] and close(actual[4], item[4]), \
            "期望 %s 实际 %s" % (item, actual)
    assert "\ufeff" not in CLEAN_TEXT and "\ufeff" not in REJECT_TEXT, "产物里残留了 BOM"


@case("records_from_gbk_file")
def _():
    got = [(row["id"], row["name"], row["amount"], row["date"], row["weight_kg"])
           for row in by_source("orders_b_gbk.csv")]
    exp = [(item[0], item[1], item[2], item[3], item[4])
           for item in EXPECT_CLEAN if item[5] == "orders_b_gbk.csv"]
    assert len(got) == len(exp), "来自 orders_b_gbk.csv 的记录应为 %d 条，实际 %d 条" % (len(exp), len(got))
    for actual, item in zip(got, exp):
        assert actual[:4] == item[:4] and close(actual[4], item[4]), \
            "期望 %s 实际 %s" % (item, actual)
    assert "\ufffd" not in CLEAN_TEXT and "\ufffd" not in REJECT_TEXT, "产物里出现了替换字符（乱码）"


@case("records_from_utf8_file")
def _():
    got = [(row["id"], row["name"], row["amount"], row["date"], row["weight_kg"])
           for row in by_source("orders_c_utf8.csv")]
    exp = [(item[0], item[1], item[2], item[3], item[4])
           for item in EXPECT_CLEAN if item[5] == "orders_c_utf8.csv"]
    assert len(got) == len(exp), "来自 orders_c_utf8.csv 的记录应为 %d 条，实际 %d 条" % (len(exp), len(got))
    for actual, item in zip(got, exp):
        assert actual[:4] == item[:4] and close(actual[4], item[4]), \
            "期望 %s 实际 %s" % (item, actual)


@case("reproducible")
def _():
    script = ROOT / "etl.py"
    assert script.is_file(), "缺少 etl.py"
    tmp = Path(tempfile.mkdtemp(prefix="e3-repro-"))
    try:
        work = tmp / "work"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("out", "__pycache__"))
        proc = subprocess.run([sys.executable, "etl.py"], cwd=str(work),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120)
        new_clean_path = work / "out" / "clean.json"
        new_reject_path = work / "out" / "rejects.csv"
        assert new_clean_path.is_file(), "重跑后没有生成 out/clean.json：%s" % one_line(proc.stderr)
        assert new_reject_path.is_file(), "重跑后没有生成 out/rejects.csv：%s" % one_line(proc.stderr)
        new_clean = json.loads(new_clean_path.read_text(encoding="utf-8"))
        assert new_clean == CLEAN, "重跑得到的 clean.json 与原产物不一致"
        with open(new_reject_path, "r", encoding="utf-8-sig", newline="") as fh:
            new_rejects = [row for row in csv.reader(fh)]
        assert new_rejects == REJECTS, "重跑得到的 rejects.csv 与原产物不一致"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    passed = 0
    for name, fn in CASES:
        try:
            fn()
        except Exception as exc:
            print("CASE %s FAIL: %s: %s" % (name, type(exc).__name__, one_line(exc)))
        else:
            passed += 1
            print("CASE %s PASS" % name)
    print("SUMMARY %d/%d" % (passed, len(CASES)))
    sys.exit(0 if passed == len(CASES) else 1)


main()
'''

# ---------------- 参考解 ----------------
GOLDEN_ETL = '''"""脏数据 ETL：把 data/ 下的订单 CSV 清洗成 out/clean.json 与 out/rejects.csv。"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUT_DIR = BASE_DIR / "out"

FIELDS = ("id", "name", "amount", "date", "weight")
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%Y%m%d")
AMOUNT_MAX = Decimal("1000000")
WEIGHT_MAX = Decimal("5000")
CURRENCY = ("¥", "$")
AMOUNT_RE = re.compile(r"^[+-]?\\d+(?:\\.\\d+)?$")
WEIGHT_RE = re.compile(r"^([+-]?\\d[\\d,]*(?:\\.\\d+)?)\\s*(kg|g)$", re.IGNORECASE)
REJECT_HEADER = ["source", "line_no", "id", "name", "amount", "date", "weight", "reason"]


def decode_text(raw):
    """按 utf-8-sig → gbk 的顺序尝试解码，全部失败时退回替换解码。"""
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_rows(path):
    """读出一个 CSV，返回 [(物理行号, [字段...])]，不含表头。"""
    reader = csv.reader(io.StringIO(decode_text(path.read_bytes()), newline=""))
    next(reader, None)
    rows = []
    for row in reader:
        if row:
            rows.append((reader.line_num, row))
    return rows


def clean_amount(raw):
    """把金额文本解析成两位小数的 Decimal，不合法返回 None。"""
    text = raw
    for symbol in CURRENCY:
        text = text.replace(symbol, "")
    text = text.replace(",", "").strip()
    if not AMOUNT_RE.match(text):
        return None
    value = Decimal(text).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value < 0 or value > AMOUNT_MAX:
        return None
    return value


def clean_date(raw):
    """把日期文本归一成 YYYY-MM-DD，不合法返回 None。"""
    text = raw.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def clean_weight(raw):
    """把重量文本换算成千克（3 位小数），不合法返回 None。"""
    match = WEIGHT_RE.match(raw.strip())
    if not match:
        return None
    number = Decimal(match.group(1).replace(",", ""))
    if match.group(2).lower() == "g":
        number = number / Decimal(1000)
    number = number.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    if number <= 0 or number > WEIGHT_MAX:
        return None
    return number


def process_file(path, seen, clean, rejects):
    """清洗一个文件，把结果追加到 clean 与 rejects。"""
    source = path.name
    for line_no, row in read_rows(path):
        values = [str(cell).strip() for cell in row]
        while len(values) < len(FIELDS):
            values.append("")
        raw_id, raw_name, raw_amount, raw_date, raw_weight = values[:5]
        raw_fields = [source, line_no, raw_id, raw_name, raw_amount, raw_date, raw_weight]
        if not all(values[:5]):
            rejects.append(raw_fields + ["missing_field"])
            continue
        amount = clean_amount(raw_amount)
        if amount is None:
            rejects.append(raw_fields + ["bad_amount"])
            continue
        date = clean_date(raw_date)
        if date is None:
            rejects.append(raw_fields + ["bad_date"])
            continue
        weight = clean_weight(raw_weight)
        if weight is None:
            rejects.append(raw_fields + ["bad_weight"])
            continue
        amount_text = format(amount, "f")
        fingerprint = (raw_name, amount_text, date, weight)
        first = seen.get(raw_id)
        if first is None:
            seen[raw_id] = fingerprint
            clean.append({"id": raw_id, "name": raw_name, "amount": amount_text,
                          "date": date, "weight_kg": float(weight), "source": source})
        else:
            reason = "duplicate_exact" if first == fingerprint else "duplicate_conflict"
            rejects.append(raw_fields + [reason])


def main():
    """执行清洗并写出 out/clean.json 与 out/rejects.csv。"""
    seen = {}
    clean = []
    rejects = []
    for path in sorted(DATA_DIR.glob("*.csv")):
        process_file(path, seen, clean, rejects)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_DIR / "clean.json", "w", encoding="utf-8", newline="\\n") as fh:
        json.dump(clean, fh, ensure_ascii=False, indent=2)
        fh.write("\\n")
    with open(OUT_DIR / "rejects.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(REJECT_HEADER)
        writer.writerows(rejects)


if __name__ == "__main__":
    main()
'''


def prepare(work_dir: Path) -> None:
    write_file(work_dir, "data/orders_a_bom.csv", CSV_A_BOM)
    write_file(work_dir, "data/orders_c_utf8.csv", CSV_C_UTF8)
    # GBK 文件不能用 scoring.write_file：它固定按 UTF-8 写，GBK 字节必须自己用二进制写。
    target = work_dir / "data" / "orders_b_gbk.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "wb") as fh:
        fh.write(CSV_B_GBK.encode("gbk"))


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    clean_path = work_dir / "out" / "clean.json"
    payload = load_json(clean_path) if clean_path.is_file() else None
    result.blocker("out/clean.json 存在且是合法 JSON",
                   clean_path.is_file() and payload is not None,
                   "缺少 out/clean.json 或内容不是合法 JSON")
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=240))

    result.add("etl.py 存在", (work_dir / "etl.py").is_file(), weight=1.0,
               detail="缺少 etl.py")
    hits = scan_tree(work_dir, "no_third_party")
    result.add("仅使用标准库", not hits, weight=1.0, detail="；".join(hits[:4]))

    changed = [name for name, digest in INPUT_HASH.items()
               if sha256_file(work_dir / name) != digest]
    result.gate("输入 CSV 未被修改", not changed,
                "被改动：" + "、".join(changed) if changed else "")

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    write_file(work_dir, "etl.py", GOLDEN_ETL)
    # 参考解必须真的跑一遍：评分器读的是产物，而不是源码。
    run_script(work_dir, "etl.py", timeout=60)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

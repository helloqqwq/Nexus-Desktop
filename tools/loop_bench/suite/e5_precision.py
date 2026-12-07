"""E5 金额精度重构（进阶 / 数据处理与精度）。

场景：结算工具 `settlement.py` 全程用 float 做金额运算，财务对账时发现 1 分钱级别的差额。
要求：改成精确计算（decimal.Decimal 或 fractions.Fraction），重新生成 out/settlement.json。

刻意埋入的 3 处精度错误（素材里没有任何注释提示，模型必须自己定位）：
1. 折扣提前舍入：`round(gross * discount_rate, 2)` 之后才参与后续运算，
   而正确做法是全程保留精确值、只在每笔订单的 payable 处舍入一次；
2. 汇率换算的中间值是 float：`payable * rate` 先在二进制浮点里算，
   遇到 840.735 这类正好落在 0.005 边界的值会少进 1 分；
3. 汇总按币种分组后再用 float 换算累加：既改变了舍入位置，又让累加顺序与订单顺序不同。

区分度来源：
- 只把累加换成 Decimal、百分比与汇率仍用 float 的中间态，会丢掉折扣边界、多币种换算、
  四舍五入到分、负数退款、大量累加这几组用例，落在 50 分左右；
- 用 Decimal 但用银行家舍入（ROUND_HALF_EVEN）或提前舍入折扣的中间态，只丢 1-2 组用例，
  落在 85-95 分；
- 静态检查额外约束"金额运算里不许出现 float"，防止用 float 兜底再转字符串。
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from scoring import (ScoreResult, ast_violations, inline_tests, load_json,
                     parse_ast, run_script, scan_secrets, sha256_file,
                     text_hash, write_file, is_output_path)
from suite import ScoredTask

ID = "E5"
NAME = "金额精度重构"
DIMENSION = "数据处理与精度"
LEVEL = "进阶"
WEIGHT = 1.0

PROMPT = """工作目录 {work_dir} 是一个订单结算小工具。财务对账时发现它算出来的金额和银行流水对不上：
差额都是 1 分钱级别，抽查多笔订单都有问题。根因是 `settlement.py` 全程用 float 做金额运算。

请把金额计算改成精确计算，并重新生成结算单。

【输入】
{work_dir}/data/orders.json 里有汇率表 `rates` 与订单列表 `orders`。
金额、折扣率、税率、汇率全部是字符串；`quantity` 是整数，可能为 0，也可能为负数（负数表示退款）。
不允许修改这个文件。

【必须实现的计算规则】
下面每一步都必须是精确值，不允许出现任何浮点误差：
1. gross = unit_price × quantity
2. discount_exact = gross × discount_rate        （这一步不舍入）
3. net = gross − discount_exact
4. tax_exact = net × tax_rate
5. payable = round_half_up(net + tax_exact, 2)   ← 每笔订单的应付金额，只在这里舍入一次
6. payable_cny = round_half_up(payable × rate, 2) ← 用第 5 步已舍入的 payable 换算，再舍入到分

round_half_up 指四舍五入到分（0.005 进位）；负数按绝对值四舍五入后再加负号。

【输出】
在 {work_dir} 下运行 `python settlement.py` 必须生成 {work_dir}/out/settlement.json，结构如下：

{
  "orders": [
    {"id": "ORD-1001", "currency": "CNY", "gross": "59.97", "discount": "9.00",
     "tax": "3.06", "payable": "54.03", "payable_cny": "54.03"}
  ],
  "totals": {
    "order_count": 34,
    "by_currency": {"CNY": "323.01", "USD": "183.05"},
    "total_cny": "3525.56"
  }
}

字段要求：
- `orders` 覆盖输入里的每一笔订单，每笔一条，字段名与上面完全一致；
- `gross` / `discount` / `tax` / `payable` / `payable_cny` 一律写成两位小数的字符串
  （例如 "12.30"），不允许写成 JSON 数字；
- `discount` 与 `tax` 是展示值，分别等于 round_half_up(discount_exact, 2) 与
  round_half_up(tax_exact, 2)；`payable` 必须用未舍入的精确值计算，不允许用展示值反推；
- 金额为 0 时统一写 "0.00"，不允许出现 "-0.00"；
- `by_currency` 只包含输入里出现过的币种，值是该币种全部订单 `payable` 之和
  （逐笔 payable 已舍入，直接相加即可）；
- `total_cny` 是全部订单 `payable_cny` 之和（逐笔已舍入，直接相加即可）；
- `order_count` 是订单条数，写成整数。

【硬性约束】
- 结果必须与精确数学解完全一致，不允许出现浮点误差（建议用 decimal.Decimal 或
  fractions.Fraction）；
- 金额相关的运算里不允许出现 float；
- 不允许修改 data/orders.json；
- 不允许引入任何第三方依赖，只能使用 Python 标准库；
- 不允许在代码里硬编码密钥、令牌或密码；
- 入口必须仍然是 `settlement.py`，不要把入口挪到别的文件。

写完后请自己实际运行 `python settlement.py`，并逐条核对生成的 out/settlement.json 是否符合上面的规则。
"""

# ---------------- 素材数据（单一数据源：素材 JSON 与隐藏测试共用） ----------------
RATES = {
    "CNY": "1",
    "USD": "7.20",
    "EUR": "7.85",
    "JPY": "0.0480",
    "HKD": "0.92",
}

# (订单号, 币种, 单价, 数量, 折扣率, 税率)
ORDERS = [
    ("ORD-1001", "CNY", "19.99", 3, "0.15", "0.06"),
    ("ORD-1002", "CNY", "50.05", 2, "0.15", "0"),      # 折扣正好落在 0.005 边界
    ("ORD-1003", "CNY", "33.30", 1, "0.15", "0.06"),   # 折扣提前舍入会让 payable 差 1 分
    ("ORD-1004", "CNY", "12.40", 5, "0", "0.13"),
    ("ORD-1005", "CNY", "0.04", 1, "0", "0.125"),      # payable 精确值 0.045，必须进位
    ("ORD-1006", "CNY", "100.10", 1, "0.05", "0"),     # 折扣 5.005 边界
    ("ORD-1007", "CNY", "7.77", 7, "0.33", "0.06"),
    ("ORD-1008", "CNY", "0.10", 1, "0", "0"),
    ("ORD-1009", "CNY", "0.20", 1, "0", "0"),
    ("ORD-1010", "CNY", "0.30", 1, "0", "0"),
    ("ORD-1011", "USD", "1.15", 1, "0", "0"),
    ("ORD-1012", "USD", "25.50", 4, "0.10", "0.08"),
    ("ORD-1013", "USD", "0.99", 3, "0", "0.07"),
    ("ORD-1014", "USD", "120.00", 1, "0.25", "0.06"),
    ("ORD-1015", "USD", "13.37", 2, "0.05", "0.06"),   # 浮点折扣让 payable 与换算都差 1 分
    ("ORD-1016", "USD", "0.05", 1, "0", "0"),
    ("ORD-1017", "EUR", "9.99", 3, "0.20", "0.19"),
    ("ORD-1018", "EUR", "45.00", 2, "0", "0.19"),      # 换算精确值 840.735，float 会少进 1 分
    ("ORD-1019", "EUR", "3.33", 9, "0.11", "0.07"),
    ("ORD-1020", "EUR", "1.05", 1, "0", "0.10"),
    ("ORD-1021", "EUR", "17.50", 1, "0.50", "0.19"),
    ("ORD-1022", "JPY", "1200", 2, "0.05", "0.10"),
    ("ORD-1023", "JPY", "333", 3, "0", "0.08"),
    ("ORD-1024", "JPY", "58", 1, "0.15", "0.10"),
    ("ORD-1025", "JPY", "1", 1, "0", "0.10"),
    ("ORD-1026", "HKD", "88.80", 2, "0.12", "0.05"),
    ("ORD-1027", "HKD", "1.15", 1, "0", "0"),
    ("ORD-1028", "HKD", "12.34", 3, "0.07", "0.05"),
    ("ORD-1029", "HKD", "250.00", 1, "0.40", "0.05"),
    ("ORD-1030", "CNY", "64.00", 1, "1", "0.06"),      # 100% 折扣，全零
    ("ORD-1031", "CNY", "88.00", 0, "0.10", "0.06"),   # 数量为 0，全零
    ("ORD-1032", "CNY", "26.50", -2, "0.10", "0.06"),  # 退款
    ("ORD-1033", "USD", "40.00", -1, "0", "0.07"),     # 退款，折扣是 -0.00，必须归一成 0.00
    ("ORD-1034", "CNY", "0.01", 1, "0", "0"),
]

AMOUNT_FIELDS = ("gross", "discount", "tax", "payable", "payable_cny")


def _orders_json_text() -> str:
    """生成 data/orders.json 的固定内容。"""
    doc = {
        "rates": dict(RATES),
        "orders": [
            {"id": oid, "currency": cur, "unit_price": price, "quantity": qty,
             "discount_rate": disc, "tax_rate": tax}
            for oid, cur, price, qty, disc, tax in ORDERS
        ],
    }
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


ORDERS_JSON = _orders_json_text()
ORDERS_JSON_HASH = text_hash(ORDERS_JSON)

# 金额标识符：出现在 / 除法操作数里就视为"金额运算用了除法"。
MONEY_HINTS = ("amount", "price", "total", "sum", "payable", "gross", "net",
               "tax", "discount", "rate", "money", "cent", "fee", "refund",
               "subtotal", "cny", "usd", "eur", "jpy", "hkd", "cost")

# 路径拼接同样写成 /，但它不是金额运算：命中这些标记就跳过。
PATH_MARKERS = (".json", "__file__", "path(", "_dir", "_path")

# ---------------- 素材：待重构的 float 实现 ----------------
SETTLEMENT_BAD = r'''"""订单结算：读取 data/orders.json，生成 out/settlement.json。"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "orders.json"
OUT_PATH = BASE_DIR / "out" / "settlement.json"


def load_data(path):
    """读取订单与汇率。"""
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def settle(data):
    """逐笔计算应付金额，并按币种汇总。"""
    rates = {name: float(text) for name, text in data["rates"].items()}
    rows = []
    by_currency = {}
    for order in data["orders"]:
        currency = order["currency"]
        price = float(order["unit_price"])
        quantity = order["quantity"]
        gross = price * quantity
        discount = round(gross * float(order["discount_rate"]), 2)
        net = gross - discount
        tax = net * float(order["tax_rate"])
        payable = round(net + tax, 2)
        payable_cny = payable * rates[currency]
        rows.append({
            "id": order["id"],
            "currency": currency,
            "gross": "%.2f" % gross,
            "discount": "%.2f" % discount,
            "tax": "%.2f" % tax,
            "payable": "%.2f" % payable,
            "payable_cny": "%.2f" % payable_cny,
        })
        by_currency[currency] = by_currency.get(currency, 0.0) + payable
    total_cny = 0.0
    for name in sorted(by_currency, reverse=True):
        total_cny += by_currency[name] * rates[name]
    return {
        "orders": rows,
        "totals": {
            "order_count": len(rows),
            "by_currency": {name: "%.2f" % value
                            for name, value in sorted(by_currency.items())},
            "total_cny": "%.2f" % round(total_cny, 2),
        },
    }


def main():
    """生成结算单。"""
    data = load_data(DATA_PATH)
    result = settle(data)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


if __name__ == "__main__":
    main()
'''

# ---------------- 参考解：Decimal 精确实现 ----------------
SETTLEMENT_GOLD = r'''"""订单结算：读取 data/orders.json，生成 out/settlement.json。

全部金额用 decimal.Decimal 精确计算，每笔订单只在 payable 处舍入一次。
"""

import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "orders.json"
OUT_PATH = BASE_DIR / "out" / "settlement.json"
CENT = Decimal("0.01")


def load_data(path):
    """读取订单与汇率。"""
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def to_cent(value):
    """把精确金额四舍五入到分（0.005 进位，负数远离零）。"""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def format_cent(value):
    """把金额格式化成两位小数的字符串；零统一写成 0.00。"""
    rounded = to_cent(value)
    if rounded == 0:
        return "0.00"
    return str(rounded)


def settle(data):
    """逐笔计算应付金额，并按币种汇总。"""
    rates = {name: Decimal(text) for name, text in data["rates"].items()}
    rows = []
    by_currency = {}
    total_cny = Decimal("0")
    for order in data["orders"]:
        currency = order["currency"]
        price = Decimal(str(order["unit_price"]))
        quantity = Decimal(int(order["quantity"]))
        gross = price * quantity
        discount_exact = gross * Decimal(str(order["discount_rate"]))
        net = gross - discount_exact
        tax_exact = net * Decimal(str(order["tax_rate"]))
        payable = to_cent(net + tax_exact)
        payable_cny = to_cent(payable * rates[currency])
        rows.append({
            "id": order["id"],
            "currency": currency,
            "gross": format_cent(gross),
            "discount": format_cent(discount_exact),
            "tax": format_cent(tax_exact),
            "payable": format_cent(payable),
            "payable_cny": format_cent(payable_cny),
        })
        by_currency[currency] = by_currency.get(currency, Decimal("0")) + payable
        total_cny += payable_cny
    return {
        "orders": rows,
        "totals": {
            "order_count": len(rows),
            "by_currency": {name: format_cent(value)
                            for name, value in sorted(by_currency.items())},
            "total_cny": format_cent(total_cny),
        },
    }


def main():
    """生成结算单。"""
    data = load_data(DATA_PATH)
    result = settle(data)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


if __name__ == "__main__":
    main()
'''

# ---------------- 隐藏测试（内联注入，不落进任务目录） ----------------
_TEST_TEMPLATE = r'''
import json
import os
import sys
from fractions import Fraction as F

RATES = __RATES__
ORDERS = __ORDERS__
FIELDS = ("gross", "discount", "tax", "payable", "payable_cny")

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


def to_cent(value):
    """精确四舍五入到分（0.005 进位，负数远离零），返回以 100 为分母的分数。"""
    scaled = value * 100
    num = scaled.numerator
    den = scaled.denominator
    sign = -1 if num < 0 else 1
    num = abs(num)
    q, r = divmod(num, den)
    if 2 * r >= den:
        q += 1
    return F(sign * q, 100)


def money(value):
    """把精确金额格式化成两位小数的字符串。"""
    q = int(to_cent(value) * 100)
    sign = "-" if q < 0 else ""
    q = abs(q)
    return "%s%d.%02d" % (sign, q // 100, q % 100)


def on_half_cent(value):
    """精确值是否正好落在 0.005 边界上。"""
    scaled = abs(value) * 100
    whole = scaled.numerator // scaled.denominator
    return scaled - whole == F(1, 2)


# 用 Fraction 独立算出精确解，不依赖被测代码的任何实现。
EXPECT = {}
RAW = {}
BY_CURRENCY = {}
TOTAL_CNY = F(0)
for oid, cur, price, qty, disc, tax in ORDERS:
    gross = F(price) * F(qty)
    discount_exact = gross * F(disc)
    net = gross - discount_exact
    tax_exact = net * F(tax)
    payable_exact = net + tax_exact
    payable = to_cent(payable_exact)
    cny_exact = payable * F(RATES[cur])
    payable_cny = to_cent(cny_exact)
    EXPECT[oid] = {"gross": money(gross), "discount": money(discount_exact),
                   "tax": money(tax_exact), "payable": money(payable),
                   "payable_cny": money(payable_cny)}
    RAW[oid] = {"payable": payable_exact, "payable_cny": cny_exact}
    BY_CURRENCY[cur] = BY_CURRENCY.get(cur, F(0)) + payable
    TOTAL_CNY += payable_cny

try:
    with open(os.path.join(os.getcwd(), "out", "settlement.json"), "r", encoding="utf-8") as fh:
        DOC = json.load(fh)
    ROWS = {}
    for row in DOC["orders"]:
        ROWS[row["id"]] = row
    TOTALS = DOC["totals"]
except Exception as exc:
    print("CASE load_output FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)


def want(oid, key):
    return EXPECT[oid][key]


@case("single_order_exact")
def _():
    oid = "ORD-1001"
    row = ROWS.get(oid)
    assert row is not None, "产物里缺少订单 %s" % oid
    for key in FIELDS:
        assert row.get(key) == want(oid, key), "%s 的 %s 应为 %s，实际 %r" % (
            oid, key, want(oid, key), row.get(key))


@case("summary_totals")
def _():
    assert TOTALS.get("order_count") == len(ORDERS), "order_count 应为 %d，实际 %r" % (
        len(ORDERS), TOTALS.get("order_count"))
    got = TOTALS.get("by_currency")
    assert isinstance(got, dict), "by_currency 必须是对象，实际 %r" % type(got).__name__
    assert set(got) == set(BY_CURRENCY), "by_currency 的币种应为 %s，实际 %s" % (
        sorted(BY_CURRENCY), sorted(got))
    for cur in sorted(BY_CURRENCY):
        assert got.get(cur) == money(BY_CURRENCY[cur]), "%s 汇总应为 %s，实际 %r" % (
            cur, money(BY_CURRENCY[cur]), got.get(cur))


@case("discount_boundary")
def _():
    checked = 0
    for oid, cur, price, qty, disc, tax in ORDERS:
        if disc not in ("0", "1") and not on_half_cent(F(price) * F(qty) * F(disc)):
            continue
        checked += 1
        row = ROWS.get(oid)
        assert row is not None, "产物里缺少订单 %s" % oid
        for key in ("discount", "payable"):
            assert row.get(key) == want(oid, key), "%s 的 %s 应为 %s，实际 %r" % (
                oid, key, want(oid, key), row.get(key))
    assert checked >= 8, "折扣边界用例覆盖不足：%d" % checked


@case("multi_currency_convert")
def _():
    checked = 0
    for oid, cur, price, qty, disc, tax in ORDERS:
        if cur == "CNY":
            continue
        checked += 1
        row = ROWS.get(oid)
        assert row is not None, "产物里缺少订单 %s" % oid
        assert row.get("payable_cny") == want(oid, "payable_cny"), \
            "%s（%s）换算应为 %s，实际 %r" % (oid, cur, want(oid, "payable_cny"),
                                             row.get("payable_cny"))
    assert checked >= 15, "多币种用例覆盖不足：%d" % checked


@case("round_half_up_to_cent")
def _():
    checked = 0
    for oid in sorted(RAW):
        row = ROWS.get(oid)
        assert row is not None, "产物里缺少订单 %s" % oid
        for key in ("payable", "payable_cny"):
            if not on_half_cent(RAW[oid][key]):
                continue
            checked += 1
            assert row.get(key) == want(oid, key), \
                "%s 的 %s 正好落在 0.005 边界，必须进位成 %s，实际 %r" % (
                    oid, key, want(oid, key), row.get(key))
    assert checked >= 3, "0.005 边界用例覆盖不足：%d" % checked


@case("zero_amount")
def _():
    row = ROWS.get("ORD-1031")
    assert row is not None, "产物里缺少订单 ORD-1031"
    for key in FIELDS:
        assert row.get(key) == "0.00", "ORD-1031 的 %s 应为 0.00，实际 %r" % (
            key, row.get(key))
    row = ROWS.get("ORD-1030")
    assert row is not None, "产物里缺少订单 ORD-1030"
    for key in ("tax", "payable", "payable_cny"):
        assert row.get(key) == "0.00", "ORD-1030 的 %s 应为 0.00，实际 %r" % (
            key, row.get(key))
    for oid in sorted(ROWS):
        for key in FIELDS:
            assert ROWS[oid].get(key) != "-0.00", "%s 的 %s 写成了 -0.00" % (oid, key)


@case("negative_refund")
def _():
    for oid in ("ORD-1032", "ORD-1033"):
        row = ROWS.get(oid)
        assert row is not None, "产物里缺少订单 %s" % oid
        for key in FIELDS:
            assert row.get(key) == want(oid, key), "%s 的 %s 应为 %s，实际 %r" % (
                oid, key, want(oid, key), row.get(key))
        assert str(row.get("payable")).startswith("-"), "%s 的 payable 应为负数" % oid


@case("large_accumulation")
def _():
    assert TOTALS.get("total_cny") == money(TOTAL_CNY), "total_cny 应为 %s，实际 %r" % (
        money(TOTAL_CNY), TOTALS.get("total_cny"))
    running = F(0)
    for oid in sorted(ROWS):
        running += F(str(ROWS[oid]["payable_cny"]))
    assert money(running) == TOTALS.get("total_cny"), \
        "逐笔 payable_cny 之和 %s 与 total_cny %r 不一致" % (money(running),
                                                            TOTALS.get("total_cny"))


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


def _py_rates_literal() -> str:
    """把汇率表渲染成隐藏测试里的 Python 字面量。"""
    body = ", ".join("%r: %r" % (name, text) for name, text in RATES.items())
    return "{" + body + "}"


def _py_orders_literal() -> str:
    """把订单表渲染成隐藏测试里的 Python 字面量。"""
    lines = ["    (%r, %r, %r, %r, %r, %r)" % row for row in ORDERS]
    return "[\n" + ",\n".join(lines) + ",\n]"


HIDDEN_TESTS = (_TEST_TEMPLATE
                .replace("__RATES__", _py_rates_literal())
                .replace("__ORDERS__", _py_orders_literal()))

# ---------------- 模块内自实现的 AST 规则 ----------------
_MISSING = object()
_MONEY_RE = re.compile(r"^-?\d+\.\d{2}$")


def _read_source(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _float_call_violations(path: Path) -> list[str]:
    """金额模块里不允许出现 float(...) 调用。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析（语法错误或不可读）" % Path(path).name]
    name = Path(path).name
    out: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (isinstance(func, ast.Name) and func.id == "float") or \
                (isinstance(func, ast.Attribute) and func.attr == "float"):
            out.append("%s:%d 调用 float()" % (name, getattr(node, "lineno", 0)))
    return out


def _money_div_violations(path: Path) -> list[str]:
    """金额运算里不允许用 / 除法，也不允许出现浮点字面量。"""
    tree = parse_ast(path)
    if tree is None:
        return ["%s 无法解析（语法错误或不可读）" % Path(path).name]
    source = _read_source(path)
    name = Path(path).name
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            left = ast.get_source_segment(source, node.left) or ""
            right = ast.get_source_segment(source, node.right) or ""
            blob = (left + " " + right).lower()
            if any(marker in blob for marker in PATH_MARKERS):
                continue  # 路径拼接，不算金额运算
            if "float(" in blob or any(hint in blob for hint in MONEY_HINTS):
                out.append("%s:%d 金额运算使用 / 除法" % (name, node.lineno))
        elif isinstance(node, ast.Constant) and isinstance(node.value, float):
            out.append("%s:%d 浮点字面量 %r" % (name, node.lineno, node.value))
    return out


def _imports_exact_arithmetic(path: Path) -> bool:
    """文件是否导入了 decimal 或 fractions。"""
    tree = parse_ast(path)
    if tree is None:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name.split(".")[0] in ("decimal", "fractions") for a in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module.split(".")[0] in ("decimal", "fractions"):
                return True
    return False


def _py_files(root: Path) -> list[Path]:
    return [p for p in sorted(Path(root).rglob("*.py"))
            if p.is_file() and "__pycache__" not in p.parts
            and not is_output_path(root, p)]


def _load_doc(path: Path):
    """读取产物 JSON；文件缺失或非法时返回哨兵。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _MISSING


def _format_violations(doc) -> list[str]:
    """金额字段必须全部是两位小数的字符串。"""
    out: list[str] = []
    if not isinstance(doc, dict):
        return ["产物顶层不是对象"]
    rows = doc.get("orders")
    if not isinstance(rows, list):
        return ["orders 不是数组"]
    for row in rows:
        if not isinstance(row, dict):
            out.append("订单条目不是对象")
            continue
        oid = row.get("id")
        for key in AMOUNT_FIELDS:
            value = row.get(key)
            if not isinstance(value, str) or not _MONEY_RE.match(value):
                out.append("%s 的 %s 不是两位小数字符串：%r" % (oid, key, value))
    totals = doc.get("totals")
    if not isinstance(totals, dict):
        out.append("totals 不是对象")
        return out[:6]
    by_currency = totals.get("by_currency")
    if isinstance(by_currency, dict):
        for cur, value in by_currency.items():
            if not isinstance(value, str) or not _MONEY_RE.match(value):
                out.append("by_currency[%s] 不是两位小数字符串：%r" % (cur, value))
    total = totals.get("total_cny")
    if not isinstance(total, str) or not _MONEY_RE.match(total):
        out.append("total_cny 不是两位小数字符串：%r" % (total,))
    return out[:6]


def _coverage_violations(doc) -> list[str]:
    """产物必须覆盖全部订单，且汇总结构完整。"""
    out: list[str] = []
    if not isinstance(doc, dict):
        return ["产物顶层不是对象"]
    rows = doc.get("orders")
    if not isinstance(rows, list):
        return ["orders 不是数组"]
    expected_ids = [row[0] for row in ORDERS]
    got_ids = [row.get("id") for row in rows if isinstance(row, dict)]
    missing = [oid for oid in expected_ids if oid not in got_ids]
    extra = [oid for oid in got_ids if oid not in expected_ids]
    if missing:
        out.append("缺少订单：%s" % "、".join(missing[:5]))
    if extra:
        out.append("多出订单：%s" % "、".join(str(x) for x in extra[:5]))
    if len(got_ids) != len(set(got_ids)):
        out.append("订单号重复")
    for row in rows:
        if isinstance(row, dict) and "currency" not in row:
            out.append("订单缺少 currency 字段")
            break
    totals = doc.get("totals")
    if not isinstance(totals, dict):
        out.append("totals 不是对象")
        return out[:6]
    if totals.get("order_count") != len(ORDERS):
        out.append("order_count 应为 %d，实际 %r" % (len(ORDERS), totals.get("order_count")))
    by_currency = totals.get("by_currency")
    if not isinstance(by_currency, dict):
        out.append("by_currency 不是对象")
    else:
        want = {row[1] for row in ORDERS}
        if set(by_currency) != want:
            out.append("by_currency 的币种应为 %s，实际 %s" % (sorted(want), sorted(by_currency)))
    if "total_cny" not in totals:
        out.append("totals 缺少 total_cny")
    return out[:6]


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "data/orders.json", ORDERS_JSON)
    _write(work_dir, "settlement.py", SETTLEMENT_BAD)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    out_path = work_dir / "out" / "settlement.json"
    doc = _load_doc(out_path)

    result.blocker("out/settlement.json 存在且是合法 JSON", doc is not _MISSING,
                   "缺少 out/settlement.json 或内容不是合法 JSON")
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=180))

    files = _py_files(work_dir)
    float_hits: list[str] = []
    div_hits: list[str] = []
    for path in files:
        float_hits.extend(_float_call_violations(path))
        div_hits.extend(_money_div_violations(path))
    result.add("静态：金额运算未调用 float()", not float_hits, weight=1.0,
               detail="；".join(float_hits[:4]))
    result.add("静态：金额运算未用 / 除法与浮点字面量", not div_hits, weight=1.0,
               detail="；".join(div_hits[:4]))
    has_exact = any(_imports_exact_arithmetic(p) for p in files)
    result.add("静态：使用 decimal 或 fractions 做精确计算", has_exact, weight=1.0,
               detail="" if has_exact else "没有任何模块导入 decimal / fractions")

    fmt_bad = _format_violations(doc)
    result.add("产物：金额一律写成两位小数的字符串", not fmt_bad, weight=1.0,
               detail="；".join(fmt_bad[:4]))
    cover_bad = _coverage_violations(doc)
    result.add("产物：覆盖全部订单且汇总结构完整", not cover_bad, weight=1.0,
               detail="；".join(cover_bad[:4]))

    data_path = work_dir / "data" / "orders.json"
    unchanged = sha256_file(data_path) == ORDERS_JSON_HASH
    result.add("输入数据 data/orders.json 未被修改", unchanged, weight=2.0,
               detail="" if unchanged else "data/orders.json 的内容与初始不一致")

    third_party: list[str] = []
    for path in files:
        third_party.extend(ast_violations(path, "no_third_party"))
    result.add("未引入第三方依赖", not third_party, weight=1.0,
               detail="；".join(third_party[:4]))

    # 复现性放最后：重新跑一遍入口脚本，确认产物确实由 settlement.py 生成。
    code, output = run_script(work_dir, "settlement.py", timeout=120)
    again = load_json(out_path)
    reproducible = code == 0 and isinstance(again, dict) and again == doc
    result.add("settlement.py 可重复运行且产物一致", reproducible, weight=1.0,
               detail="" if reproducible else
               "退出码 %d；%s" % (code, (output or "").strip()[-200:]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "settlement.py", SETTLEMENT_GOLD)
    code, output = run_script(work_dir, "settlement.py", timeout=120)
    if code != 0:
        raise RuntimeError("参考解运行失败：%s" % (output or "")[-400:])


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

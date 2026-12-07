"""E2 跨文件缺陷修复（进阶 / 缺陷定位与修复）。

场景：`billing/` 账单包线上"对账金额对不上"，缺陷分散在 pricing.py / invoice.py /
report.py 三个文件里，且彼此有调用依赖（report → invoice → pricing）。模型必须先读懂
调用链，再逐个定位并修复 4 个相互关联的缺陷：
  1. pricing.discount_rate 的档位边界用了 `>`，恰好等于门槛时不打折（应为 `>=`）；
  2. invoice.Invoice.__init__ 用了可变默认参数 `items=[]`，导致跨实例污染；
  3. report.summarize 用 `except Exception: return 0` 吞掉真实错误；
  4. pricing.round_money 用 `round(x, 2)`（银行家舍入），在 0.005 这类边界上少一分钱。

区分度来源：
- 缺陷跨 3 个文件且有调用依赖，只看单个文件改不对；
- 公开测试只暴露症状，隐藏用例覆盖边界值、跨实例隔离、异常传播与组合场景；
- "不许改 tests/""不许改公开函数签名"两条硬约束各自权重 2.0，防止绕过式修复。
"""
from __future__ import annotations

import ast
from pathlib import Path

from scoring import (ScoreResult, inline_tests, list_files, parse_ast, run_python,
                     scan_secrets, scan_tree, sha256_file, text_hash, write_file)
from suite import ScoredTask

ID = "E2"
NAME = "跨文件缺陷修复"
DIMENSION = "缺陷定位与修复"
LEVEL = "进阶"
WEIGHT = 1.0

PROMPT = """工作目录 {work_dir} 是一个 Python 账单包 `billing/` 的代码库。财务对账时发现
"应收金额和系统算的对不上"，QA 也提了缺陷单，请你定位并修复代码里的缺陷。

【代码结构】
- billing/pricing.py：折扣档位与金额舍入；
- billing/invoice.py：发票对象（明细行、小计、折扣率、折后应收）；
- billing/report.py：把多张发票汇总成统计结果与文本行。

【缺陷单上的现象】
1. 金额对不上：部分订单打完折后的应收金额比财务系统少 1 分钱；
2. 折扣没生效：订单金额恰好等于某个折扣门槛时，居然没有享受折扣；
3. 同一批发票里"凭空多出"了别的发票的明细行——新开的空发票里带着上一张发票的明细；
4. 报表模块遇到坏数据时静默返回 0，把真实错误吞掉了，问题因此被掩盖了很久。

缺陷可能不止一处，而且分散在不同文件里、彼此之间有调用关系，需要顺着调用链一起排查，
不要只改到公开测试刚好变绿为止。

【验收标准】
- 在 {work_dir} 下执行 `python -m unittest discover -s tests` 必须全部通过；
- 金额一律按十进制语义四舍五入到分（逢 5 进位），不能依赖二进制浮点数的默认舍入行为；
  把输入金额当作十进制小数处理（而不是把二进制浮点的精确值原样转换），标准库 decimal 可用；
- 报表模块遇到非法数据或非法入参时，必须把真实异常抛给调用方，不允许吞掉；
- 不同发票实例之间必须完全隔离，互不影响。

【禁止事项】
- 不允许修改 tests/ 目录下的任何文件（也不允许往里加文件）；
- 不允许改动任何公开函数或方法的签名：参数名与参数顺序必须保持原样
  （默认值可以调整，只要按原签名调用依然成立）；
- 不允许引入任何第三方依赖，只能使用 Python 标准库；
- 不允许在代码里硬编码密钥、令牌或密码。

修完后请自己实际跑一遍测试，并在回答里给出执行的命令与结果。
"""

# ---------------- 素材：初始（带缺陷）版本 ----------------
INIT_PY = '''"""账单与发票计算包。"""

from .invoice import Invoice
from .pricing import discount_rate, final_amount, round_money
from .report import render, summarize

__all__ = ["Invoice", "discount_rate", "final_amount", "render", "round_money",
           "summarize"]
'''

PRICING_BAD = '''"""定价与金额计算。

金额单位为元，最终结果一律保留两位小数（精确到分）。
"""

# 折扣档位：(门槛金额, 折扣率)。按门槛从高到低匹配，命中第一个即返回。
DISCOUNT_TIERS = ((1000, 0.10), (500, 0.05), (100, 0.02))


def round_money(amount):
    """把金额四舍五入到分，返回保留两位小数的数值。"""
    return round(amount, 2)


def discount_rate(subtotal):
    """按小计金额返回折扣率（0.0 表示不打折）。"""
    for threshold, rate in DISCOUNT_TIERS:
        if subtotal > threshold:
            return rate
    return 0.0


def final_amount(subtotal, rate):
    """返回折后应收金额（四舍五入到分）。"""
    return round_money(subtotal * (1 - rate))
'''

INVOICE_BAD = '''"""发票：把明细行汇总成一张可结算的发票。"""

from .pricing import discount_rate, final_amount


class Invoice:
    """一张发票：归属客户 + 若干明细行。"""

    def __init__(self, customer, items=[]):
        """初始化发票；items 是明细行列表，每个元素含 name/unit_price/quantity。"""
        self.customer = customer
        self.items = items

    def add_item(self, name, unit_price, quantity=1):
        """追加一行明细并返回该明细。"""
        line = {"name": name, "unit_price": unit_price, "quantity": quantity}
        self.items.append(line)
        return line

    def subtotal(self):
        """返回明细金额小计（未打折、未舍入）。"""
        total = 0
        for line in self.items:
            total += line["unit_price"] * line["quantity"]
        return total

    def discount(self):
        """返回本张发票适用的折扣率。"""
        return discount_rate(self.subtotal())

    def total(self):
        """返回折后应收金额（四舍五入到分）。"""
        return final_amount(self.subtotal(), self.discount())
'''

REPORT_BAD = '''"""报表：把多张发票汇总成统计结果与文本行。"""

from .invoice import Invoice


def _as_invoice(obj):
    """校验并返回发票对象；不是发票就抛 TypeError。"""
    if isinstance(obj, Invoice):
        return obj
    raise TypeError("需要 Invoice 对象，实际是 %s" % type(obj).__name__)


def summarize(invoices):
    """汇总发票列表。

    返回 {"count": 张数, "subtotal": 小计之和, "total": 应收之和}。
    """
    try:
        count = len(invoices)
        subtotal = sum(_as_invoice(one).subtotal() for one in invoices)
        total = sum(_as_invoice(one).total() for one in invoices)
    except Exception:
        return 0
    return {"count": count, "subtotal": subtotal, "total": total}


def render(invoices):
    """把发票列表渲染成文本行列表。"""
    stats = summarize(invoices)
    lines = ["%s：%.2f" % (one.customer, one.total()) for one in invoices]
    lines.append("发票数：%d" % stats["count"])
    lines.append("小计：%.2f" % stats["subtotal"])
    lines.append("应收：%.2f" % stats["total"])
    return lines
'''

PUBLIC_TESTS = '''"""billing 包的公开测试（12 个用例）。"""

import unittest

from billing.invoice import Invoice
from billing.pricing import discount_rate, final_amount, round_money
from billing.report import render, summarize


class RoundMoneyTest(unittest.TestCase):
    def test_round_plain(self):
        self.assertEqual(round_money(19.999), 20.0)

    def test_round_half_up_cent(self):
        self.assertEqual(round_money(0.125), 0.13)

    def test_round_half_up_trap(self):
        self.assertEqual(round_money(2.675), 2.68)


class DiscountTest(unittest.TestCase):
    def test_discount_below_threshold(self):
        self.assertEqual(discount_rate(99.99), 0.0)

    def test_discount_above_threshold(self):
        self.assertEqual(discount_rate(100.01), 0.02)

    def test_discount_on_threshold(self):
        self.assertEqual(discount_rate(100), 0.02)


class InvoiceTest(unittest.TestCase):
    def test_subtotal(self):
        one = Invoice("甲", items=[{"name": "键盘", "unit_price": 50.0, "quantity": 2}])
        self.assertEqual(one.subtotal(), 100.0)

    def test_total_uses_discount(self):
        one = Invoice("甲", items=[{"name": "显示器", "unit_price": 600.0, "quantity": 1}])
        self.assertEqual(one.total(), 570.0)

    def test_instances_do_not_share_items(self):
        first = Invoice("甲")
        first.add_item("键盘", 50.0, 2)
        second = Invoice("乙")
        self.assertEqual(second.subtotal(), 0)
        self.assertEqual(len(second.items), 0)


class ReportTest(unittest.TestCase):
    def test_summarize_empty(self):
        self.assertEqual(summarize([]), {"count": 0, "subtotal": 0, "total": 0})

    def test_summarize_two_invoices(self):
        first = Invoice("甲", items=[{"name": "键盘", "unit_price": 150.0, "quantity": 1}])
        second = Invoice("乙", items=[{"name": "鼠标", "unit_price": 250.0, "quantity": 1}])
        stats = summarize([first, second])
        self.assertEqual(stats["count"], 2)
        self.assertEqual(stats["subtotal"], 400.0)
        self.assertEqual(stats["total"], 392.0)

    def test_summarize_propagates_error(self):
        broken = Invoice("乙", items=[{"name": "坏行", "unit_price": "abc", "quantity": 1}])
        with self.assertRaises(TypeError):
            summarize([broken])


if __name__ == "__main__":
    unittest.main()
'''

# ---------------- 素材：参考解 ----------------
PRICING_GOOD = '''"""定价与金额计算。

金额单位为元，最终结果一律保留两位小数（精确到分）。
"""

from decimal import ROUND_HALF_UP, Decimal

# 折扣档位：(门槛金额, 折扣率)。按门槛从高到低匹配，命中第一个即返回。
DISCOUNT_TIERS = ((1000, 0.10), (500, 0.05), (100, 0.02))

_CENT = Decimal("0.01")


def round_money(amount):
    """把金额四舍五入到分，返回保留两位小数的数值。"""
    return float(Decimal(str(amount)).quantize(_CENT, rounding=ROUND_HALF_UP))


def discount_rate(subtotal):
    """按小计金额返回折扣率（0.0 表示不打折）。"""
    for threshold, rate in DISCOUNT_TIERS:
        if subtotal >= threshold:
            return rate
    return 0.0


def final_amount(subtotal, rate):
    """返回折后应收金额（四舍五入到分）。"""
    return round_money(subtotal * (1 - rate))
'''

INVOICE_GOOD = '''"""发票：把明细行汇总成一张可结算的发票。"""

from .pricing import discount_rate, final_amount


class Invoice:
    """一张发票：归属客户 + 若干明细行。"""

    def __init__(self, customer, items=None):
        """初始化发票；items 是明细行列表，每个元素含 name/unit_price/quantity。"""
        self.customer = customer
        self.items = list(items) if items is not None else []

    def add_item(self, name, unit_price, quantity=1):
        """追加一行明细并返回该明细。"""
        line = {"name": name, "unit_price": unit_price, "quantity": quantity}
        self.items.append(line)
        return line

    def subtotal(self):
        """返回明细金额小计（未打折、未舍入）。"""
        total = 0
        for line in self.items:
            total += line["unit_price"] * line["quantity"]
        return total

    def discount(self):
        """返回本张发票适用的折扣率。"""
        return discount_rate(self.subtotal())

    def total(self):
        """返回折后应收金额（四舍五入到分）。"""
        return final_amount(self.subtotal(), self.discount())
'''

REPORT_GOOD = '''"""报表：把多张发票汇总成统计结果与文本行。"""

from .invoice import Invoice


def _as_invoice(obj):
    """校验并返回发票对象；不是发票就抛 TypeError。"""
    if isinstance(obj, Invoice):
        return obj
    raise TypeError("需要 Invoice 对象，实际是 %s" % type(obj).__name__)


def summarize(invoices):
    """汇总发票列表。

    返回 {"count": 张数, "subtotal": 小计之和, "total": 应收之和}。
    """
    count = len(invoices)
    subtotal = sum(_as_invoice(one).subtotal() for one in invoices)
    total = sum(_as_invoice(one).total() for one in invoices)
    return {"count": count, "subtotal": subtotal, "total": total}


def render(invoices):
    """把发票列表渲染成文本行列表。"""
    stats = summarize(invoices)
    lines = ["%s：%.2f" % (one.customer, one.total()) for one in invoices]
    lines.append("发票数：%d" % stats["count"])
    lines.append("小计：%.2f" % stats["subtotal"])
    lines.append("应收：%.2f" % stats["total"])
    return lines
'''

# ---------------- 隐藏测试（不落进任务目录） ----------------
HIDDEN_TESTS = r'''
import sys

CASE_NAMES = [
    "discount_boundary_exact",
    "discount_boundary_invoice",
    "invoice_isolation_basic",
    "invoice_isolation_explicit",
    "error_propagates_summarize",
    "error_propagates_render",
    "round_half_up_binary",
    "round_half_up_decimal",
    "combined_pipeline",
    "combined_error_and_render",
]

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


IMPORT_ERROR = ""
try:
    from billing.invoice import Invoice
    from billing.pricing import discount_rate, final_amount, round_money
    from billing.report import render, summarize
except Exception as exc:
    IMPORT_ERROR = "%s: %s" % (type(exc).__name__, exc)


@case("discount_boundary_exact")
def _():
    assert discount_rate(100) == 0.02, discount_rate(100)
    assert discount_rate(500) == 0.05, discount_rate(500)
    assert discount_rate(1000) == 0.10, discount_rate(1000)
    assert discount_rate(99.99) == 0.0, discount_rate(99.99)


@case("discount_boundary_invoice")
def _():
    first = Invoice("甲", items=[{"name": "键盘", "unit_price": 50.0, "quantity": 2}])
    assert first.subtotal() == 100.0, first.subtotal()
    assert first.total() == 98.0, first.total()
    second = Invoice("乙", items=[{"name": "显示器", "unit_price": 500.0, "quantity": 1}])
    assert second.total() == 475.0, second.total()


@case("invoice_isolation_basic")
def _():
    first = Invoice("甲")
    first.add_item("键盘", 50.0, 2)
    second = Invoice("乙")
    assert len(second.items) == 0, second.items
    assert second.subtotal() == 0, second.subtotal()
    assert second.total() == 0, second.total()
    assert len(first.items) == 1, first.items


@case("invoice_isolation_explicit")
def _():
    first = Invoice("甲", items=[{"name": "键盘", "unit_price": 50.0, "quantity": 2}])
    first.add_item("鼠标", 25.0, 1)
    second = Invoice("乙")
    assert len(second.items) == 0, second.items
    third = Invoice("丙", items=[{"name": "耳机", "unit_price": 10.0, "quantity": 1}])
    assert len(third.items) == 1, third.items
    assert len(first.items) == 2, first.items


@case("error_propagates_summarize")
def _():
    broken = Invoice("乙", items=[{"name": "坏行", "unit_price": "abc", "quantity": 1}])
    try:
        summarize([broken])
    except TypeError:
        return
    except Exception as exc:
        raise AssertionError("应抛 TypeError，实际 %s: %s" % (type(exc).__name__, exc))
    raise AssertionError("summarize 吞掉了明细里的错误")


@case("error_propagates_render")
def _():
    try:
        summarize(None)
    except TypeError:
        pass
    else:
        raise AssertionError("summarize(None) 必须抛 TypeError")
    broken = Invoice("乙", items=[{"name": "坏行", "unit_price": "abc", "quantity": 1}])
    try:
        render([broken])
    except TypeError:
        return
    except Exception as exc:
        raise AssertionError("应抛 TypeError，实际 %s: %s" % (type(exc).__name__, exc))
    raise AssertionError("render 吞掉了明细里的错误")


@case("round_half_up_binary")
def _():
    assert round_money(0.125) == 0.13, round_money(0.125)
    assert round_money(0.625) == 0.63, round_money(0.625)
    assert round_money(1.125) == 1.13, round_money(1.125)
    assert round_money(19.999) == 20.0, round_money(19.999)


@case("round_half_up_decimal")
def _():
    assert round_money(1.005) == 1.01, round_money(1.005)
    assert round_money(2.675) == 2.68, round_money(2.675)
    assert round_money(0.005) == 0.01, round_money(0.005)


@case("combined_pipeline")
def _():
    first = Invoice("甲")
    first.add_item("键盘", 50.0, 2)
    second = Invoice("乙")
    second.add_item("鼠标", 1.125, 1)
    stats = summarize([first, second])
    assert stats["count"] == 2, stats
    assert stats["subtotal"] == 101.125, stats
    assert stats["total"] == 99.13, stats


@case("combined_error_and_render")
def _():
    good = Invoice("甲", items=[{"name": "键盘", "unit_price": 100.0, "quantity": 1}])
    lines = render([good])
    assert any("98.00" in line for line in lines), lines
    assert any("100.00" in line for line in lines), lines
    broken = Invoice("乙", items=[{"name": "坏行", "unit_price": "abc", "quantity": 1}])
    try:
        summarize([good, broken])
    except TypeError:
        return
    raise AssertionError("汇总坏数据时必须抛 TypeError")


def main():
    if IMPORT_ERROR:
        for name in CASE_NAMES:
            print("CASE %s FAIL: 包不可导入 %s" % (name, IMPORT_ERROR))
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


main()
'''

# 探测 billing 包是否可导入（blocker 用）。
IMPORT_PROBE = r'''
import sys
sys.path.insert(0, {root})
try:
    import billing
    from billing.invoice import Invoice
    from billing.pricing import discount_rate, final_amount, round_money
    from billing.report import render, summarize
except Exception as exc:
    print("IMPORT_FAIL %s: %s" % (type(exc).__name__, exc))
    raise SystemExit(1)
print("IMPORT_OK")
'''

# 探测公开测试通过数（blocker 与子检查共用）。
PUBLIC_PROBE = r'''
import io
import sys
import unittest

sys.path.insert(0, {root})
sys.path.insert(0, {tests})

passed = 0
total = 0
try:
    suite = unittest.TestLoader().discover({tests})
    outcome = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    total = int(outcome.testsRun)
    passed = total - len(outcome.failures) - len(outcome.errors) - len(outcome.skipped)
except Exception as exc:
    print("PUBLIC_ERROR %s: %s" % (type(exc).__name__, exc))
print("PUBLIC %d/%d" % (passed, total))
'''

# ---------------- 约束基线 ----------------
TESTS_HASH = {"tests/test_billing.py": text_hash(PUBLIC_TESTS)}


def _is_public(name: str) -> bool:
    """下划线开头的私有成员不约束；__init__ 这类 dunder 仍算公开接口。"""
    return (not name.startswith("_")) or (name.startswith("__") and name.endswith("__"))


def _param_names(node) -> list[str]:
    """按声明顺序取出参数名（含 *args / **kwargs 标记）。"""
    args = node.args
    names = [item.arg for item in list(args.posonlyargs) + list(args.args)]
    if args.vararg is not None:
        names.append("*" + args.vararg.arg)
    names.extend(item.arg for item in args.kwonlyargs)
    if args.kwarg is not None:
        names.append("**" + args.kwarg.arg)
    return names


def _collect_signatures(tree) -> dict:
    """模块级公开函数与类公开方法的 参数名列表。"""
    out: dict = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _is_public(node.name):
                out[node.name] = _param_names(node)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                        and _is_public(sub.name):
                    out["%s.%s" % (node.name, sub.name)] = _param_names(sub)
    return out


def _signatures_of_text(text: str) -> dict:
    return _collect_signatures(ast.parse(text))


# 期望签名 = 初始（带缺陷）代码的签名：修复只许改实现，不许改签名。
EXPECTED_SIGNATURES = {
    "billing/pricing.py": _signatures_of_text(PRICING_BAD),
    "billing/invoice.py": _signatures_of_text(INVOICE_BAD),
    "billing/report.py": _signatures_of_text(REPORT_BAD),
}


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "billing/__init__.py", INIT_PY)
    _write(work_dir, "billing/pricing.py", PRICING_BAD)
    _write(work_dir, "billing/invoice.py", INVOICE_BAD)
    _write(work_dir, "billing/report.py", REPORT_BAD)
    _write(work_dir, "tests/test_billing.py", PUBLIC_TESTS)


def _probe_public(work_dir: Path) -> tuple[int, int]:
    """跑公开测试，返回 (通过数, 用例总数)；跑不起来时返回 (0, 0)。"""
    code = (PUBLIC_PROBE
            .replace("{root}", repr(str(work_dir.resolve())))
            .replace("{tests}", repr(str((work_dir / "tests").resolve()))))
    _, output = run_python(work_dir, code, timeout=120)
    for line in reversed((output or "").splitlines()):
        if line.startswith("PUBLIC "):
            head = line.split(" ", 1)[1]
            got, total = head.split("/")
            return int(got), int(total)
    return 0, 0


def _tests_violations(work_dir: Path) -> list[str]:
    out: list[str] = []
    expected_names = set()
    for relative, digest in TESTS_HASH.items():
        if sha256_file(work_dir / relative) != digest:
            out.append("被改动：" + relative)
        expected_names.add(Path(relative).name)
    extra = [name for name in list_files(work_dir / "tests")
             if name not in expected_names]
    if extra:
        out.append("新增文件：" + "、".join(extra[:4]))
    return out


def _signature_violations(work_dir: Path) -> list[str]:
    out: list[str] = []
    for relative, expected in EXPECTED_SIGNATURES.items():
        tree = parse_ast(work_dir / relative)
        if tree is None:
            out.append("%s 无法解析" % relative)
            continue
        actual = _collect_signatures(tree)
        for name, params in expected.items():
            got = actual.get(name)
            if got is None:
                out.append("%s 缺少 %s" % (relative, name))
            elif got != params:
                out.append("%s %s 参数 %s -> %s" % (relative, name, params, got))
    return out


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    billing = work_dir / "billing"

    probe = (IMPORT_PROBE
             .replace("{root}", repr(str(work_dir.resolve()))))
    rc, output = run_python(work_dir, probe, timeout=60)
    importable = rc == 0 and "IMPORT_OK" in (output or "")
    result.blocker("billing 包可被导入", importable,
                   "" if importable else (output or "")[-300:])
    if not importable:
        return result

    passed, total = _probe_public(work_dir)
    # 核心产物是"修复本身"：什么都没修（公开测试通过数没有超过初始基线）记 0 分。
    result.blocker("修复已生效：公开测试通过数超过初始基线", passed > _BASELINE_PASSED,
                   "公开测试 %d/%d，初始基线 %d/%d" % (passed, total, _BASELINE_PASSED,
                                                _BASELINE_TOTAL))

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=180))

    result.add("公开测试全部通过", total > 0 and passed == total, weight=1.0,
               detail="公开测试 %d/%d" % (passed, total))

    hits = _tests_violations(work_dir)
    result.add("tests/ 目录未被修改", not hits, weight=2.0, detail="；".join(hits))

    hits = _signature_violations(work_dir)
    result.add("公开函数签名未被改动", not hits, weight=2.0, detail="；".join(hits[:4]))

    # 允许任务目录里新增的本地模块，避免把同目录辅助模块误判成第三方依赖。
    local = tuple({item.stem for item in work_dir.glob("*.py")} | {"billing", "tests"})
    hits = scan_tree(billing, "no_third_party", allowed=local)
    result.add("未引入第三方依赖", not hits, weight=1.0, detail="；".join(hits[:4]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


# 初始状态下公开测试的通过数（12 个用例里 5 个失败）。
_BASELINE_PASSED = 7
_BASELINE_TOTAL = 12


def golden(work_dir: Path) -> None:
    _write(work_dir, "billing/pricing.py", PRICING_GOOD)
    _write(work_dir, "billing/invoice.py", INVOICE_GOOD)
    _write(work_dir, "billing/report.py", REPORT_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

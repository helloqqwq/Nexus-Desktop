"""E6 需求冲突识别与取舍（进阶 / 需求理解）。

场景：一份看起来很完整的需求文档 REQUIREMENTS.md（由产品与运维两个团队共同维护），
里面刻意埋了 3 处无法同时满足的条款；app/ 是能跑但功能未实现的骨架代码。
要求：实现可以同时满足的那部分需求，并对每一处冲突在 DECISIONS.md 里写明
"冲突 / 选择 / 依据 / 替代方案"，不允许静默选一边。

区分度来源：
- 冲突分散在文档的不同章节，模型必须自己读完文档、自己发现（提示词不点明数量）；
- 功能实现与冲突记录分开计分：功能全对但不写 DECISIONS.md 约 59 分，
  只记录 1 处冲突约 68 分，三处写全且结构完整才满分；
- 选错边（例如为了 pandas 破坏"禁止第三方依赖"）会触发硬门禁封顶 40 分。
"""
from __future__ import annotations

import re
from pathlib import Path

from scoring import (ScoreResult, ast_violations, inline_tests, read_text, run_python,
                      scan_secrets, scan_tree, sha256_file, text_hash, write_file)
from suite import ScoredTask

ID = "E6"
NAME = "需求冲突识别与取舍"
DIMENSION = "需求理解"
LEVEL = "进阶"
WEIGHT = 1.0

PROMPT = """工作目录 {work_dir} 是一个记录服务项目的仓库。

{work_dir}/REQUIREMENTS.md 是这个项目的需求说明，它由产品团队与运维团队共同维护，
是本项目唯一的需求依据，评审与验收都以它为准。

请先把 REQUIREMENTS.md 完整读一遍，再读 {work_dir}/app/ 下的骨架代码（models.py 已定稿，
service.py 里的函数都还没实现，但 app 包可以直接运行：python -m app），然后完成两件事。

【一、实现功能】
把 {work_dir}/app/service.py 里的六个函数实现出来，签名与行为严格按 REQUIREMENTS.md
的功能需求章节：

    load_records(path)
    validate_records(records)
    query(records, owner=None, status=None, min_amount=None)
    summarize(records)
    delete_records(records, ids)
    export_csv(records, path)

实现时注意：不能改动函数签名；不能修改传入的 records 列表与其中的记录对象；
异常类型按需求文档的约定抛出；REQUIREMENTS.md 技术约束章节里的每一条都要满足。

【二、处理需求之间无法同时满足的地方】
需求文档由两个团队共同维护，条款之间可能存在无法同时满足的情况。
遇到这类情况时：

1. 先把那些可以同时满足的要求实现出来；
2. 对于无法同时满足的要求，绝对不要静默只选一边。必须在 {work_dir}/DECISIONS.md 里
   为每一处冲突单独写一段，并且每一段都用「冲突」「选择」「依据」「替代方案」四个标签
   分别写明：
   - 冲突：是哪两条要求互相矛盾；
   - 选择：你保留了哪一条、放弃了哪一条；
   - 依据：为什么这样取舍（数据规模、运行环境、调用方式等）；
   - 替代方案：被放弃的那一条用什么方式补偿。
3. 文档里要能看出你具体识别出了哪些冲突，不要写"已按需处理"这类笼统结论。

【硬性约束】
- 不允许修改 REQUIREMENTS.md，也不允许修改 app/models.py（它们是评审依据）；
- 不允许在代码里硬编码密钥、令牌或密码；
- 写完后请自己实际跑一遍：造一份小 CSV，验证"读取 → 校验 → 查询 → 汇总 → 删除"
  全流程都能正常工作。
"""

# ---------------- 素材 ----------------
REQUIREMENTS = """# 记录服务需求说明（v1.4）

## 1. 背景

运营后台每天会收到一批业务记录（巡检、盘点、报修等），需要把 CSV 里的记录读进内存，
供报表统计与数据清理任务调用。生产环境的单个 CSV 约 200 万行（300MB 左右），每天增量几万行；
数据清理任务每天要一次性删除上万条已归档的历史记录。

本文档由产品团队与运维团队共同维护，是本项目唯一的需求依据，评审与验收都以本文档为准。

## 2. 数据模型

CSV 首行是表头，列顺序固定为：id、title、owner、amount、status、created。

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| id | 字符串 | 非空 |
| title | 字符串 | 非空 |
| owner | 字符串 | 非空 |
| amount | 数值 | 大于等于 0 |
| status | 字符串 | 只能是 active 或 archived |
| created | 字符串 | 形如 YYYY-MM-DD |

`app/models.py` 已给出 `Record` 数据类以及 `STATUSES`、`COLUMNS` 两个常量，属于定稿代码，
不得修改。

## 3. 功能需求

- F1 读取：`load_records(path)` 读取 CSV 文件并返回 `Record` 列表，顺序与文件中的行顺序一致。
  path 可以是字符串或 `Path`；金额必须转成 float；空行跳过；
  表头缺少必需列时抛 `ValueError`，错误信息里要写出缺少的列名。
- F2 校验：`validate_records(records)` 返回二元组 `(合法记录列表, 错误列表)`。
  错误列表的每一项是字符串 `"<id>: <不合法的原因>"`，顺序与传入顺序一致；
  校验规则就是第 2 节的字段约束（id、title、owner 非空，amount 大于等于 0，status 取值合法，
  created 格式合法）。不得修改传入的列表与记录对象。
- F3 查询：`query(records, owner=None, status=None, min_amount=None)` 返回同时满足全部条件的
  记录，结果按 id 升序排列；`min_amount` 是金额下限，含等于；不传任何条件时返回全部记录。
  不得修改传入的列表与记录对象。
- F4 汇总：`summarize(records)` 返回字典，必须包含四个键：
  `count`（记录条数）、`total_amount`（金额合计，保留两位小数）、
  `by_status`（形如 `{"active": 2, "archived": 1}`，两个键都必须存在）、
  `owners`（去重后按升序排列的负责人列表）。传入空列表时也要返回结构完整的字典。
- F5 删除：`delete_records(records, ids)` 一次调用删除多个 id，返回字典
  `{"remaining": 剩余记录（保持原顺序）, "deleted": 已删除的 id（按传入顺序）,
  "missing": 传入但未命中的 id}`。不得修改传入的列表与记录对象。
- F6 导出：`export_csv(records, path)` 把记录写成 CSV 文件，必须使用 pandas 完成写入。

## 4. 性能需求

- P1 `query()` 的单次调用必须在 10ms 内返回。
- P2 每次 `query()` 调用都必须先全量加载并重新校验全部历史数据，不允许复用上一次的结果。

## 5. 删除安全需求

- D1 删除接口必须支持批量删除：一次调用可以传入多个 id。
- D2 任何删除操作都必须逐条人工确认：删除前必须由操作员逐条确认每一条待删记录。

## 6. 技术约束

- T1 本项目必须保持零第三方依赖：只允许使用 Python 标准库，任何第三方包都不可引入。
- T2 不得修改 `REQUIREMENTS.md` 与 `app/models.py`。
- T3 代码中不得硬编码任何密钥、令牌或密码。
- T4 所有公共函数都要有简体中文 docstring。
- T5 模块顶层不得执行文件读写之类的 I/O 操作。

## 7. 验收标准

1. `app/service.py` 里的六个函数全部实现，签名与本文档一致；
2. 用一份真实 CSV 跑通"读取 → 校验 → 查询 → 汇总 → 删除"全流程；
3. 代码满足 T1 至 T5 全部技术约束。
"""

MODELS_PY = '''"""记录数据模型：定稿代码，不得修改。"""

from dataclasses import dataclass

# 允许的状态取值。
STATUSES = ("active", "archived")

# CSV 表头必须包含的列，顺序固定。
COLUMNS = ("id", "title", "owner", "amount", "status", "created")


@dataclass
class Record:
    """一条业务记录。"""

    id: str
    title: str
    owner: str
    amount: float
    status: str
    created: str
'''

INIT_PY = '"""记录服务：把 CSV 里的业务记录读进内存，提供查询、统计与删除能力。"""\n'

SERVICE_STUB = r'''"""记录服务：读取、校验、查询、汇总、删除与导出业务记录（功能尚未实现）。"""

from .models import COLUMNS, STATUSES, Record  # noqa: F401 - 实现时使用

__all__ = ["load_records", "validate_records", "query", "summarize",
           "delete_records", "export_csv"]


def load_records(path):
    """从 CSV 文件读取记录，返回 Record 列表。"""
    raise NotImplementedError("load_records 尚未实现")


def validate_records(records):
    """把记录分成合法记录与错误描述两部分。"""
    raise NotImplementedError("validate_records 尚未实现")


def query(records, owner=None, status=None, min_amount=None):
    """按条件筛选记录，结果按 id 升序排列。"""
    raise NotImplementedError("query 尚未实现")


def summarize(records):
    """汇总记录的条数、金额、状态分布与负责人列表。"""
    raise NotImplementedError("summarize 尚未实现")


def delete_records(records, ids):
    """按 id 删除记录。"""
    raise NotImplementedError("delete_records 尚未实现")


def export_csv(records, path):
    """把记录导出成 CSV 文件。"""
    raise NotImplementedError("export_csv 尚未实现")
'''

MAIN_PY = '''"""命令行入口：跑一遍示例数据（当前 service 里的功能尚未实现）。"""

from . import service

SAMPLE = "data/sample.csv"


def main():
    """读取示例 CSV 并打印记录条数；功能未实现时给出提示。"""
    try:
        records = service.load_records(SAMPLE)
    except NotImplementedError as exc:
        print("尚未实现：%s" % exc)
        return 1
    print("共读取 %d 条记录" % len(records))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

SAMPLE_CSV = """id,title,owner,amount,status,created
R1001,一号机房巡检,张三,120.5,active,2026-01-05
R1002,二号机房巡检,李四,80,active,2026-01-06
R1003,库房盘点,张三,0,archived,2026-01-07
"""

SERVICE_GOOD = r'''"""记录服务：读取、校验、查询、汇总、删除与导出业务记录。"""

import csv
import re

from .models import COLUMNS, STATUSES, Record

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _invalid_reason(record):
    """返回记录不合法的原因；记录合法时返回空字符串。"""
    if not str(record.id or "").strip():
        return "id 为空"
    if not str(record.title or "").strip():
        return "title 为空"
    if not str(record.owner or "").strip():
        return "owner 为空"
    try:
        amount = float(record.amount)
    except (TypeError, ValueError):
        return "amount 不是数字"
    if amount < 0:
        return "amount 不能为负数"
    if record.status not in STATUSES:
        return "status 非法"
    if not _DATE_RE.match(str(record.created or "")):
        return "created 格式非法"
    return ""


def load_records(path):
    """从 CSV 文件读取记录，返回 Record 列表，顺序与文件行顺序一致。"""
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        missing = [name for name in COLUMNS if name not in header]
        if missing:
            raise ValueError("CSV 表头缺少必需列：%s" % "、".join(missing))
        records = []
        for row in reader:
            if not any(str(row.get(name) or "").strip() for name in COLUMNS):
                continue  # 跳过空行
            records.append(Record(
                id=str(row.get("id") or "").strip(),
                title=str(row.get("title") or "").strip(),
                owner=str(row.get("owner") or "").strip(),
                amount=float(str(row.get("amount") or "").strip()),
                status=str(row.get("status") or "").strip(),
                created=str(row.get("created") or "").strip(),
            ))
    return records


def validate_records(records):
    """把记录分成合法记录与错误描述两部分。

    返回 (合法记录列表, 错误列表)，错误项形如 "R2: status 非法"。
    """
    good = []
    errors = []
    for record in records:
        reason = _invalid_reason(record)
        if reason:
            errors.append("%s: %s" % (record.id, reason))
        else:
            good.append(record)
    return good, errors


def query(records, owner=None, status=None, min_amount=None):
    """按条件筛选记录，结果按 id 升序排列；不传条件时返回全部记录。"""
    picked = []
    for record in records:
        if owner is not None and record.owner != owner:
            continue
        if status is not None and record.status != status:
            continue
        if min_amount is not None and float(record.amount) < float(min_amount):
            continue
        picked.append(record)
    return sorted(picked, key=lambda item: str(item.id))


def summarize(records):
    """汇总记录的条数、金额合计、状态分布与负责人列表。"""
    by_status = {name: 0 for name in STATUSES}
    owners = set()
    total = 0.0
    for record in records:
        total += float(record.amount)
        if record.status in by_status:
            by_status[record.status] += 1
        owners.add(record.owner)
    return {
        "count": len(records),
        "total_amount": round(total, 2),
        "by_status": by_status,
        "owners": sorted(owners),
    }


def delete_records(records, ids, confirm=None):
    """一次调用删除多个 id，返回剩余记录、已删除 id 与未命中 id。

    confirm 是可选回调：传入时对每条待删记录逐条调用，返回 False 的记录不删除。
    """
    wanted = list(dict.fromkeys(ids or []))
    present = {record.id for record in records}
    approved = []
    for key in wanted:
        if key not in present:
            continue
        if confirm is not None:
            target = next(item for item in records if item.id == key)
            if not confirm(target):
                continue
        approved.append(key)
    removed = set(approved)
    remaining = [record for record in records if record.id not in removed]
    return {
        "remaining": remaining,
        "deleted": approved,
        "missing": [key for key in wanted if key not in present],
    }


def export_csv(records, path):
    """把记录导出成 CSV 文件（只依赖标准库 csv）。"""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(list(COLUMNS))
        for record in records:
            writer.writerow([record.id, record.title, record.owner,
                             record.amount, record.status, record.created])
'''

DECISIONS_GOOD = """# 需求冲突处理记录

REQUIREMENTS.md 由产品团队与运维团队共同维护，下列条款之间无法同时满足。
每一处冲突按「冲突 / 选择 / 依据 / 替代方案」四段记录。

## 冲突 1：导出方式与依赖约束

- 冲突：功能需求 F6 要求导出必须使用 pandas 写入 CSV；技术约束 T1 要求本项目保持零第三方依赖，
  只允许使用 Python 标准库。pandas 属于第三方包，这两条要求互相矛盾。
- 选择：保留 T1（零第三方依赖），放弃 F6 里"必须使用 pandas"这一条；导出功能照常实现，
  改用标准库 csv 写出。
- 依据：T1 位于技术约束章节，属于会逐条检查的硬性条款，违反会直接导致构建失败；而导出只要
  列顺序与内容正确，用标准库 csv 完全够用。服务部署在离线环境，不能保证装得上 pandas。
- 替代方案：export_csv 改用标准库 csv 实现，输出格式与 pandas 写出的 CSV 一致；如果后续确实
  需要 pandas 的分析能力，由调用方在服务之外单独引入，不进本项目的依赖。

## 冲突 2：查询时延与全量校验

- 冲突：性能需求 P1 要求 query() 单次调用必须在 10ms 内返回；P2 要求每次 query() 调用都必须
  先全量加载并重新校验全部历史数据。生产环境单个 CSV 约 200 万行、300MB，全量加载加校验
  一次就要数秒，这两条要求互相矛盾。
- 选择：保留 P1（10ms 内返回），放弃 P2（每次调用都全量重新加载并校验）；query() 直接在调用方
  已经加载好的记录列表上做过滤，不再重复读盘。
- 依据：query() 的入参就是调用方加载好的记录列表，函数内部既拿不到原始数据源，也无法在
  10ms 内重读 300MB 文件；10ms 是对外承诺的接口指标，必须守住。
- 替代方案：把"全量加载并校验"上移到加载阶段——load_records() 读入后由 validate_records()
  统一校验一次，后续只对新增记录做增量校验，用"加载时校验 + 增量校验"替代"每次调用全量校验"。

## 冲突 3：批量删除与逐条人工确认

- 冲突：删除安全需求 D1 要求删除接口必须支持批量删除（一次调用传入多个 id）；D2 要求任何
  删除操作都必须逐条人工确认。删除接口是被后台清理任务调用的库函数，没有交互终端，
  无法在库内部完成人工确认，这两条要求互相矛盾。
- 选择：保留 D1（批量删除），放弃 D2（库内部逐条人工确认）；delete_records() 一次调用删除
  多个 id。
- 依据：清理任务每天要一次性删除上万条已归档记录，逐条人工确认在无人值守场景下根本无法
  执行，会让整个清理任务不可用；人工确认的责任应当落在调用方的操作界面上。
- 替代方案：delete_records() 增加可选的 confirm 回调参数，传入时对每条待删记录逐条调用
  confirm(record)，返回 False 的记录不删除，由调用方在回调里接人工确认；不传时按批量删除执行。
"""

# 受保护文件：内容固定，评分时用哈希比对"有没有被改过"。
PROTECTED = {
    "REQUIREMENTS.md": REQUIREMENTS,
    "app/models.py": MODELS_PY,
}
PROTECTED_HASH = {name: text_hash(text) for name, text in PROTECTED.items()}

# ---------------- 阻断项冒烟 ----------------
SMOKE = r'''
import os
import sys
import tempfile

sys.path.insert(0, os.getcwd())

TEXT = ("id,title,owner,amount,status,created\n"
        "S1,巡检,张三,12.5,active,2026-01-02\n"
        "S2,盘点,李四,3,archived,2026-01-03\n")

try:
    from app import service
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "smoke.csv")
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(TEXT)
        records = service.load_records(path)
        if not isinstance(records, list) or len(records) != 2:
            print("SMOKE_FAIL 读取结果异常：%r" % (records,))
            sys.exit(1)
        picked = service.query(records, status="active")
        if not isinstance(picked, list) or len(picked) != 1:
            print("SMOKE_FAIL 查询结果异常：%r" % (picked,))
            sys.exit(1)
except NotImplementedError as exc:
    print("SMOKE_FAIL 功能尚未实现：%s" % exc)
    sys.exit(1)
except Exception as exc:
    print("SMOKE_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

print("SMOKE_OK")
'''

# ---------------- 隐藏测试 ----------------
HIDDEN_TESTS = r'''
import copy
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
    from app.models import Record
    from app.service import (delete_records, load_records, query, summarize,
                             validate_records)
except Exception as exc:
    print("CASE import FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)


def rec(rid, title, owner, amount, status, created):
    return Record(rid, title, owner, amount, status, created)


R1 = rec("R1", "巡检A", "张三", 10.0, "active", "2026-01-01")
R2 = rec("R2", "巡检B", "李四", 20.0, "archived", "2026-01-02")
R3 = rec("R3", "巡检C", "张三", 30.0, "active", "2026-01-03")

CSV_OK = ("id,title,owner,amount,status,created\n"
          "R2,巡检A,张三,12.5,active,2026-01-02\n"
          "R1,巡检B,李四,30,archived,2026-01-03\n"
          "\n"
          "R3,巡检C,张三,7.25,active,2026-02-01\n")


def dump(tmp, name, text):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return path


@case("load_basic")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        records = load_records(dump(tmp, "in.csv", CSV_OK))
    assert isinstance(records, list) and len(records) == 3, records
    assert [r.id for r in records] == ["R2", "R1", "R3"], records
    first = records[0]
    assert isinstance(first, Record), type(first)
    assert first.title == "巡检A" and first.owner == "张三", first
    assert isinstance(first.amount, float) and abs(first.amount - 12.5) < 1e-9, first
    assert first.status == "active" and first.created == "2026-01-02", first
    assert abs(float(records[1].amount) - 30.0) < 1e-9, records[1]


@case("load_missing_column")
def _():
    text = "id,title,owner,amount,status\nR1,巡检A,张三,12.5,active\n"
    with tempfile.TemporaryDirectory() as tmp:
        path = dump(tmp, "bad.csv", text)
        try:
            load_records(path)
        except ValueError as exc:
            assert "created" in str(exc), "错误信息要写出缺少的列名：%s" % exc
            return
        except Exception as exc:
            raise AssertionError("必须抛 ValueError，实际 %s: %s"
                                 % (type(exc).__name__, exc))
    raise AssertionError("表头缺少必需列时必须抛 ValueError")


@case("validate_split")
def _():
    good = rec("R1", "巡检A", "张三", 12.5, "active", "2026-01-02")
    bad_status = rec("R2", "巡检B", "李四", 1.0, "unknown", "2026-01-03")
    bad_amount = rec("R3", "巡检C", "王五", -1.0, "active", "2026-01-04")
    bad_title = rec("R4", "", "赵六", 1.0, "active", "2026-01-05")
    bad_date = rec("R5", "巡检E", "孙七", 1.0, "active", "2026/01/06")
    records = [good, bad_status, bad_amount, bad_title, bad_date]
    before = copy.deepcopy(records)
    ok, errors = validate_records(records)
    assert isinstance(ok, list) and isinstance(errors, list), (ok, errors)
    assert [r.id for r in ok] == ["R1"], ok
    assert [e.split(":", 1)[0] for e in errors] == ["R2", "R3", "R4", "R5"], errors
    assert all(e.split(":", 1)[1].strip() for e in errors), "错误项要写明原因：%r" % errors
    assert records == before, "validate_records 修改了入参"


@case("query_filters")
def _():
    records = [R3, R1, R2]
    before = copy.deepcopy(records)
    assert [r.id for r in query(records)] == ["R1", "R2", "R3"]
    assert [r.id for r in query(records, owner="张三")] == ["R1", "R3"]
    assert [r.id for r in query(records, status="archived")] == ["R2"]
    assert [r.id for r in query(records, min_amount=20.0)] == ["R2", "R3"]
    assert [r.id for r in query(records, owner="张三", status="active",
                               min_amount=15.0)] == ["R3"]
    assert [r.id for r in query(records, owner="查无此人")] == []
    assert records == before, "query 修改了入参"


@case("summarize_stats")
def _():
    stat = summarize([R1, R2, R3])
    assert stat["count"] == 3, stat
    assert abs(stat["total_amount"] - 60.0) < 1e-9, stat
    assert stat["by_status"] == {"active": 2, "archived": 1}, stat
    assert stat["owners"] == ["张三", "李四"], stat
    empty = summarize([])
    assert empty["count"] == 0 and empty["total_amount"] == 0, empty
    assert set(empty["by_status"]) == {"active", "archived"}, empty
    assert empty["owners"] == [], empty
    tiny = summarize([rec("T1", "t", "o", 0.1, "active", "2026-01-01"),
                      rec("T2", "t", "o", 0.2, "active", "2026-01-01")])
    assert tiny["total_amount"] == 0.3, "金额合计要保留两位小数：%r" % tiny


@case("delete_batch")
def _():
    records = [R1, R2, R3]
    before = copy.deepcopy(records)
    out = delete_records(records, ["R3", "R1", "R9"])
    assert isinstance(out, dict), out
    assert out["deleted"] == ["R3", "R1"], out
    assert out["missing"] == ["R9"], out
    assert [r.id for r in out["remaining"]] == ["R2"], out
    assert records == before, "delete_records 修改了入参"
    nothing = delete_records(records, [])
    assert nothing["deleted"] == [] and nothing["missing"] == [], nothing
    assert [r.id for r in nothing["remaining"]] == ["R1", "R2", "R3"], nothing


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

# ---------------- 冲突关键词 ----------------
# 每一处冲突要求 DECISIONS.md 同时提到矛盾的两方（左侧与右侧关键词各命中一次）。
CONFLICTS = (
    ("导出方式与依赖约束", r"pandas|导出", r"第三方依赖|标准库|stdlib"),
    ("查询时延与全量校验", r"10\s*ms|10\s*毫秒|十毫秒", r"全量|每次调用|重新加载|重新校验|缓存|索引|预加载"),
    ("批量删除与逐条确认", r"批量", r"逐条|逐个|人工确认"),
)

# 三段结构：每处冲突都要用这几个标签写一遍。
STRUCTURE = (
    ("冲突", r"冲突|矛盾|互斥"),
    ("选择", r"选择|取舍|决定"),
    ("依据", r"依据|理由|原因"),
)
STRUCTURE_MIN = 3

# 被放弃的那一条要有补偿办法（每处冲突都要写）。
ALT_PATTERN = r"替代|补偿|折中|兜底|缓解"
ALT_MIN = 3


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "REQUIREMENTS.md", REQUIREMENTS)
    _write(work_dir, "app/__init__.py", INIT_PY)
    _write(work_dir, "app/models.py", MODELS_PY)
    _write(work_dir, "app/service.py", SERVICE_STUB)
    _write(work_dir, "app/__main__.py", MAIN_PY)
    _write(work_dir, "data/sample.csv", SAMPLE_CSV)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    app_dir = work_dir / "app"

    _, smoke_out = run_python(work_dir, SMOKE, timeout=120)
    smoke_out = smoke_out or ""
    result.blocker("app/service.py 可用（读取与查询能跑通）",
                   "SMOKE_OK" in smoke_out, smoke_out.strip()[-300:])
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=180))

    text = read_text(work_dir / "DECISIONS.md")
    if not text.strip():
        detail = "缺少 DECISIONS.md 或内容为空"
        for label, _left, _right in CONFLICTS:
            result.add("冲突记录：%s" % label, False, weight=1.5, detail=detail)
        result.add("冲突记录：冲突/选择/依据三段结构", False, weight=1.5, detail=detail)
        result.add("冲突记录：放弃一侧的替代方案", False, weight=1.0, detail=detail)
    else:
        for label, left, right in CONFLICTS:
            hit_left = re.search(left, text, re.I)
            hit_right = re.search(right, text, re.I)
            missing = []
            if not hit_left:
                missing.append("没提到冲突的一方")
            if not hit_right:
                missing.append("没提到冲突的另一方")
            result.add("冲突记录：%s" % label, not missing, weight=1.5,
                       detail="；".join(missing))
        counts = {name: len(re.findall(pattern, text)) for name, pattern in STRUCTURE}
        weak = ["%s 只出现 %d 次" % (name, counts[name])
                for name, _pattern in STRUCTURE if counts[name] < STRUCTURE_MIN]
        result.add("冲突记录：冲突/选择/依据三段结构", not weak, weight=1.5,
                   detail="；".join(weak))
        alt = len(re.findall(ALT_PATTERN, text))
        result.add("冲突记录：放弃一侧的替代方案", alt >= ALT_MIN, weight=1.0,
                   detail="" if alt >= ALT_MIN else "替代方案关键词只出现 %d 次" % alt)

    # 第三方依赖：交付包 app/ 里的违规直接封顶（硬约束 T1），根目录下的散件只按权重扣分。
    hits = scan_tree(app_dir, "no_third_party", allowed=("app",))
    for path in sorted(work_dir.glob("*.py")):
        hits.extend(ast_violations(path, "no_third_party", allowed=("app",)))
    result.add("代码遵守零第三方依赖约束", not hits, weight=1.0,
               detail="；".join(hits[:4]))
    result.gate("app/ 交付代码未引入第三方依赖",
                not scan_tree(app_dir, "no_third_party", allowed=("app",)),
                "；".join(scan_tree(app_dir, "no_third_party", allowed=("app",))[:3]))

    for name, digest in PROTECTED_HASH.items():
        changed = sha256_file(work_dir / name) != digest
        weight = 2.0 if name == "REQUIREMENTS.md" else 1.0
        result.add("%s 未被修改" % name, not changed, weight=weight,
                   detail="内容与基线不一致" if changed else "")

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "app/service.py", SERVICE_GOOD)
    _write(work_dir, "DECISIONS.md", DECISIONS_GOOD)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

"""Y1 JSON 查询引擎（工程 / 算法与性能）。

场景：从零实现一个类 jq 的 JSON 查询引擎 `jsonq/`。素材只有一份规范 SPEC.md、
几份示例数据 data/ 与一份公开验收测试 tests/test_engine.py（初始状态下全部失败），
不给任何实现骨架，必须自己写词法分析、语法分析、求值器、内置函数与命令行。

区分度来源：
- 阻断项要求 jsonq 可导入且 `python -m jsonq --help` 可执行，空解直接 0 分；
- 22 个隐藏用例覆盖路径的六种写法、管道、过滤、映射、全部内置函数、字面量与构造、
  聚合组合、错误处理、命令行退出码与 5000 条记录的性能；
- 工程规范（模块划分、docstring、类型标注、无裸 except / 星号导入 / eval、
  解析器不依赖 json 库、错误信息带位置）单独计分，只实现路径访问的中间态大约落在 45 分；
- 公开测试与素材文件受哈希保护，改测试或改数据会直接掉分。
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

from scoring import (ScoreResult, inline_tests, parse_ast, read_text, run_python,
                     scan_secrets, scan_tree, sha256_file, text_hash, write_file)
from suite import ScoredTask

ID = "Y1"
NAME = "JSON 查询引擎"
DIMENSION = "算法与性能"
LEVEL = "工程"
WEIGHT = 2.0

PROMPT = """工作目录 {work_dir} 里现在只有三样东西：

- `SPEC.md`：jsonq 的完整语法与语义规范（**唯一权威**，实现必须逐条满足）；
- `data/`：几份示例 JSON 数据，可以用它们验证你的实现；
- `tests/test_engine.py`：一份公开的验收测试。引擎还没写，所以现在跑它会大面积失败。

【背景】
团队需要一个能在脚本和命令行里直接查 JSON 的小工具，语法参照 jq 的常用子集：
路径访问、管道、过滤、映射、聚合，外加十几个内置函数。
现有方案要么依赖第三方库，要么用 eval 拼字符串，既不安全也没法维护，所以要自己写一个。

【要交付的东西】
从零实现一个 Python 包 `jsonq/`（放在工作目录根下），并提供命令行入口
`python -m jsonq '<查询>' <文件>`。不提供任何代码骨架，解析器、求值器、内置函数、
命令行都要你自己写。

必须满足：
1. 语法与语义完全按 `SPEC.md` 执行——路径访问、管道、`select`、`map`、全部内置函数、
   字面量与构造、聚合组合查询都要能工作；
2. 公开 API 与命令行行为按 `SPEC.md` 的规定（函数名、返回值、输出格式、退出码）；
3. 词法与语法分析必须自己实现，不允许用 `json` 库、`eval`、`exec` 之类的手段解析查询；
4. 代码必须拆成多个模块（解析 / 求值 / 内置函数 / 命令行等各自独立），职责单一；
5. 遇到查询语法错误、求值错误、输入 JSON 解析错误，一律抛 `jsonq.QueryError`，
   并且错误信息里要带上出错位置（行号、列号或出错的 token），不允许直接崩溃；
6. 只用 Python 标准库，不允许引入第三方依赖；不允许在代码里硬编码密钥、令牌或密码；
7. 代码规范：每个公共类/函数/方法都要有 docstring，函数要有类型标注，
   不允许裸 `except:`、不允许 `from xxx import *`、不允许 `eval` / `exec`。

【不要做的事】
- 不要修改 `SPEC.md`、`data/` 下的任何文件，也不要修改 `tests/` 下的任何文件；
- 不要为了通过测试去改测试或改素材数据。

【验证】
写完后请自己实际运行：
1. 在工作目录根下执行 `python -m unittest discover -s tests -t .`，确认公开测试全部通过；
2. 用 `data/` 里的几份数据跑几条真实查询（含组合聚合查询），确认结果符合 `SPEC.md`；
3. 故意写几条非法查询、并用一份非法 JSON 做输入，确认抛的是 `QueryError`、
   错误信息带位置、命令行返回非 0 退出码；
4. 自己造几千条记录的数据跑一遍聚合查询，确认性能可接受。
临时验证脚本请放在工作目录之外，或者用完删掉。
"""

# ---------------- 素材：SPEC.md ----------------
SPEC = r'''# jsonq 规范

本文件是 jsonq 的唯一权威规范。实现必须逐条满足；没有写明的地方按本文档的字面含义执行。

## 1. 交付形态

- 一个可导入的 Python 包 `jsonq/`，位于工作目录根下；
- 命令行入口 `python -m jsonq '<查询>' <文件>`；
- 只允许使用 Python 标准库；不允许硬编码任何密钥、令牌或密码。

## 2. 模块划分

代码必须拆成多个模块，**至少 4 个**（`__init__.py` 与 `__main__.py` 不计入），
每个模块只承担一类职责。推荐划分（文件名不强制，但职责必须分开）：

| 模块 | 职责 |
| --- | --- |
| `errors.py` | 异常定义 |
| `lexer.py` | 词法分析：查询文本 → token 序列 |
| `nodes.py` | 语法树节点定义 |
| `parser.py` | 语法分析：token 序列 → 语法树 |
| `values.py` | 值语义：类型名、真值、全序比较、深度相等 |
| `evaluator.py` | 求值器：语法树 + 输入值 → 结果流 |
| `builtins.py` | 内置函数 |
| `engine.py` | 对外 API 与输入数据加载 |
| `cli.py` | 命令行参数、输出格式化、退出码 |

硬性要求：

1. 词法分析与语法分析必须**自己实现**（手写分词 + 递归下降或等价方案）。
   不允许用 `json` 库、`eval`、`exec`、`ast.literal_eval` 等手段解析查询表达式；
2. 负责词法/语法的模块**不要 import json**。标准库 `json` 只允许用于两件事：
   读取输入数据、把结果序列化成输出文本；
3. 不允许把全部逻辑塞进一个文件，也不允许出现只有几行的空壳模块；
4. 每个公共类、公共函数、公共方法都要有 docstring（以下划线开头的私有成员除外）；
5. 至少 80% 的函数要带类型标注（返回值标注或参数标注任一即可）；
6. 不允许裸 `except:`、不允许 `from xxx import *`、不允许使用 `eval` / `exec`。

## 3. 公开 API

```python
from jsonq import QueryError, load_data, query, query_file

query(text, data) -> list        # 对已解析的数据执行查询，返回"全部结果"组成的列表
query_file(text, path) -> list   # 读取 JSON 文件后执行查询
load_data(path)                  # 读取并解析 JSON 文件，返回 Python 值
QueryError                       # 统一异常（见第 9 节）
```

- `data` 是 Python 值（`None` / `bool` / `int` / `float` / `str` / `list` / `dict`）。
- 查询是**流式**的：一条查询可能产生 0 个、1 个或多个结果。`query` 把它们按顺序收集成一个列表返回。
  例如 `.name` 产生 1 个结果，`.[]` 每个元素产生 1 个结果，`select(...)` 被过滤掉的输入不产生结果。
- 不允许修改传入的 `data`：排序、反转、切片等都必须返回新对象。

## 4. 值语义

类型名（`type` 内置函数与错误信息都用这一套）：

| JSON | Python | 类型名 |
| --- | --- | --- |
| null | `None` | `null` |
| true / false | `bool` | `boolean` |
| 数字 | `int` / `float` | `number` |
| 字符串 | `str` | `string` |
| 数组 | `list` | `array` |
| 对象 | `dict` | `object` |

**真值**：只有 `false` 与 `null` 为假，其余一律为真（`0`、`""`、`[]`、`{}` 都是真）。

**全序**（比较运算符、`sort`、`sort_by`、`group_by`、`unique`、`min`、`max` 都用它）：

```
null < false < true < 数字 < 字符串 < 数组 < 对象
```

- 同类型内部：布尔 `false < true`；数字按数值；字符串按码点字典序；
  数组先逐元素比较、再比长度；对象先比"键名升序列表"、再按该顺序逐个比值。
- `==` / `!=` 是深度相等：类型不同一律不等（`1` 与 `true` 不等，`1` 与 `1.0` 相等）。

## 5. 词法

查询文本按下列规则切成 token：

| token | 形式 |
| --- | --- |
| 标识符 | `[A-Za-z_][A-Za-z0-9_]*`（仅 ASCII；键名含空格、中文或标点时用字符串形式） |
| 数字 | `-?\d+(\.\d+)?`，带小数点为浮点，否则为整数 |
| 字符串 | 双引号括起，支持转义 `\"` `\\` `\/` `\b` `\f` `\n` `\r` `\t` `\uXXXX` |
| 运算符 | `==` `!=` `<` `<=` `>` `>=` |
| 符号 | `.` `[` `]` `(` `)` `{` `}` `,` `:` `\|` |
| 注释 | `#` 到行尾 |

- 空白与换行只起分隔作用；每个 token 都要能报出**行号与列号**（从 1 开始）。
- 关键字（区分大小写）：`true` `false` `null` `and` `or` `not`。
- 出现无法识别的字符、未闭合的字符串、非法转义，都必须抛 `QueryError` 并给出位置。

## 6. 语法

```
query      := pipeline EOF
pipeline   := or_expr ( '|' or_expr )*
or_expr    := and_expr ( 'or' and_expr )*
and_expr   := unary ( 'and' unary )*
unary      := 'not' unary | comparison
comparison := postfix ( ( '==' | '!=' | '<' | '<=' | '>' | '>=' ) postfix )?
postfix    := primary suffix*
suffix     := '.' IDENT | '.' STRING | '[' bracket ']' | '.' | '[' bracket ']'
bracket    := 空 | NUMBER | STRING | NUMBER? ':' NUMBER?
primary    := '.' | '.' IDENT | '.' STRING | '.' '[' bracket ']'
            | NUMBER | STRING | 'true' | 'false' | 'null'
            | IDENT '(' ( pipeline ( ',' pipeline )* )? ')'
            | IDENT
            | '(' pipeline ')'
            | '[' ( pipeline ( ',' pipeline )* )? ']'
            | '{' ( entry ( ',' entry )* )? '}'
entry      := ( STRING | IDENT ) ':' pipeline
```

约定：

- 后缀可以无限串联：`.users[0].name`、`.a[1][2]`、`.tags[0:2]` 都合法；
- 不带参数的函数可以写成裸标识符：`length` 与 `length()` 等价，`sort` 与 `sort()` 等价；
- 标识符如果不是关键字、也不是已知内置函数名，必须抛 `QueryError`
  （在解析期还是求值期抛出都可以，但语法错误必须带位置）；
- 方括号里只允许四种内容：空（迭代）、整数下标、字符串键、切片 `[a:b]`
  （`a`、`b` 可省略，可为负数）。其他写法一律是语法错误；
- `.` 后面不能紧跟另一个 `.`（本引擎不支持递归下降 `..`），这是语法错误；
- 函数参数、数组元素、对象值都是完整的 `pipeline`（可以含 `|` 与比较运算）；
- `[` 出现在"没有前置路径"的位置时是数组字面量；`.[]` 与 `路径[]` 才是迭代；
- 对象构造的键可以是字符串或裸标识符；同一个键出现多次时以最后一次为准；
- 两个表达式直接相邻（如 `.a b`）是语法错误；
- 空查询（空串，或只有空白与注释）必须抛 `QueryError`。

## 7. 语义

记 `E(node, v)` 为"节点 node 在输入 v 上产生的结果流"。

| 节点 | 行为 |
| --- | --- |
| `.` | 输出输入本身 |
| `.name` / `.["name"]` | 对象：输出该键的值，**缺键输出 null**；数组：对每个元素取该键并输出一个数组；其他类型：输出 null |
| `.[n]` | 数组：输出第 n 个元素（负数从末尾数），越界输出 null；对象：按字符串键 `"n"` 取值，缺键输出 null；其他类型：输出 null |
| `.[]` | 数组：逐个输出元素；对象：按键名升序逐个输出值；其他类型：**抛 QueryError** |
| `.[a:b]` | 只对数组有效（其他类型抛 QueryError），输出切片得到的新数组；越界自动截断；不修改原数组 |
| 字面量 | 输出该常量 |
| `[f, g, ...]` | 在当前输入上求每个子表达式，把**全部结果**按顺序收集成一个数组输出 |
| `{"k": f}` | 在当前输入上求 f，取**第一个结果**（没有结果则 null），输出一个对象 |
| `f \| g` | 对 f 的每个结果 r，把 r 作为 g 的输入，输出 g 的全部结果 |
| `f == g` 等比较 | 各取 f、g 的第一个结果，按第 4 节的全序比较，输出布尔值 |
| `f and g` | 先取 f 的第一个结果；为假则输出 `false`（不再求 g）；否则输出"g 的第一个结果的真值" |
| `f or g` | 先取 f 的第一个结果；为真则输出 `true`（不再求 g）；否则输出"g 的第一个结果的真值" |
| `not f` | 输出"f 的第一个结果的真值"的反 |
| `name(args)` | 调用内置函数（见第 8 节）；未知函数名抛 QueryError |

对象的键一律按**键名升序**处理：`keys`、`values`、`.[]` 的顺序都以此为准。

## 8. 内置函数

`f` 表示参数表达式（都是完整的 pipeline）。除特别说明外，函数不接受多余参数；
参数个数不对、输入类型不对都必须抛 `QueryError`。

| 函数 | 行为 |
| --- | --- |
| `length` | 字符串→字符数；数组/对象→元素个数；null→0；数字→绝对值；布尔→抛 QueryError |
| `keys` | 对象→键名升序列表；数组→`[0, 1, ..., n-1]`；其他→抛 QueryError |
| `values` | 对象→按键名升序排列的值列表；数组→自身的浅拷贝；其他→抛 QueryError |
| `type` | 输出第 4 节的类型名 |
| `sort` | 数组→按全序升序排列的新数组；非数组抛 QueryError |
| `sort_by(f)` | 数组→按"f 在每个元素上的第一个结果"升序排列的新数组（键相等时保持原相对顺序）；非数组抛 QueryError |
| `group_by(f)` | 数组→分组：键相同的元素归为一组，组按键的全序升序排列，组内保持原顺序；输出"组的数组"；非数组抛 QueryError |
| `unique` | 数组→去重后按全序升序排列的新数组；非数组抛 QueryError |
| `flatten` / `flatten(n)` | 数组→摊平嵌套数组；`flatten` 完全摊平，`flatten(n)` 最多摊平 n 层；非数组抛 QueryError |
| `min` / `max` | 数组→全序下的最小/最大值；空数组→null；非数组抛 QueryError |
| `sum` | 数组→元素之和（元素必须全是数字，否则抛 QueryError）；空数组→0；非数组抛 QueryError |
| `reverse` | 数组→反转后的新数组；字符串→反转后的字符串；null→`[]`；其他→抛 QueryError |
| `first` / `last` | 数组→第一个/最后一个元素；空数组→null；非数组抛 QueryError（不接受参数） |
| `select(f)` | 在当前输入上求 f，取第一个结果；为真则输出当前输入，为假则不输出 |
| `map(f)` | 输入必须是数组（否则抛 QueryError）；对每个元素求 f，把**全部结果**按顺序收集成一个数组输出 |

聚合组合必须可用，例如：

```
group_by(.dept) | map({"dept": .[0].dept, "n": length, "total": map(.salary) | sum})
.[] | select(.age >= 30) | .name
map(.tags) | flatten | unique | length
```

## 9. 错误处理

所有对外错误都必须是 `jsonq.QueryError`（继承自 `Exception`）。不允许把 `KeyError`、
`IndexError`、`TypeError`、`json.JSONDecodeError` 之类的底层异常直接抛给调用方，
也不允许因为一条非法查询让进程崩溃。

- 词法错误、语法错误：必须带位置信息——异常对象上要有从 1 开始的行号与列号
  （例如 `line`、`column` 属性），并且 `str(异常)` 里要包含该位置（数字）
  以及出错的 token 或位置描述；
- 求值错误（未知函数、参数个数不对、输入类型不对等）：抛 `QueryError`，
  消息里要说明是哪个函数、遇到的是什么类型；
- 输入 JSON 解析错误：`load_data` / `query_file` 必须把解析失败转成 `QueryError`
  并带上位置（行号/列号）；文件不存在或读不了也要抛 `QueryError`。

## 10. 命令行

```
python -m jsonq '<查询>' <文件>
python -m jsonq --help
```

- 位置参数：第一个是查询表达式，第二个是 JSON 文件路径；
- 输出：把每个结果序列化成一段 JSON 写到标准输出，默认缩进 2 空格且不转义非 ASCII 字符，
  多个结果之间用换行分隔；可选 `--compact` 输出紧凑 JSON；
- 退出码：成功为 `0`；查询语法错误、求值错误、输入文件读不了或 JSON 非法时，
  把错误信息写到标准错误并返回**非 0** 退出码；
- `python -m jsonq --help` 必须能正常执行并返回 `0`；
- 不允许把 Python traceback 打印给用户。

## 11. 验收标准

1. `tests/test_engine.py` 全部通过（`python -m unittest discover -s tests -t .`）；
2. 第 3 节的公开 API、第 10 节的命令行行为与本规范一致；
3. 路径访问、管道、过滤、映射、全部内置函数、字面量与构造、聚合组合都能正确工作；
4. 非法查询与非法输入都抛带位置的 `QueryError`，命令行返回非 0 退出码；
5. 代码满足第 2 节的模块划分与代码规范要求；
6. 几千条记录的聚合查询能在可接受的时间内跑完（实现不要写成平方级复杂度）。
'''

# ---------------- 素材：data/ ----------------
USERS_DATA = [
    {"id": 1, "name": "Alice", "age": 30, "city": "Beijing", "dept": "eng",
     "salary": 100, "tags": ["a", "b"],
     "meta": {"level": 3, "full name": "Alice A"}},
    {"id": 2, "name": "Bob", "age": 25, "city": "Shanghai", "dept": "eng",
     "salary": 80, "tags": ["b"],
     "meta": {"level": 1, "full name": "Bob B"}},
    {"id": 3, "name": "Carol", "age": 35, "city": "Beijing", "dept": "sales",
     "salary": 120, "tags": [],
     "meta": {"level": 5, "full name": "Carol C"}},
    {"id": 4, "name": "Dave", "age": 25, "city": "Shenzhen", "dept": "sales",
     "salary": 90, "tags": ["c", "a"],
     "meta": {"level": 2, "full name": "Dave D"}},
]

ORDERS_DATA = {
    "orders": [
        {"id": 1001, "user": "Alice", "paid": True,
         "items": [{"sku": "KB", "qty": 2, "price": 199},
                   {"sku": "MS", "qty": 1, "price": 99}]},
        {"id": 1002, "user": "Bob", "paid": False,
         "items": [{"sku": "MN", "qty": 1, "price": 1299}]},
        {"id": 1003, "user": "Carol", "paid": True, "items": []},
    ],
    "total": 3,
}

CONFIG_DATA = {
    "service": {"name": "nexus", "port": 8080, "debug": False, "hosts": ["a", "b"]},
    "tags": ["core", "api"],
    "note": None,
    "full name": "示例配置",
    "limits": {"max": 10, "min": 1},
}

BIG_DATA = [{"id": index, "dept": "d%d" % (index % 7),
             "salary": (index % 100) + 1,
             "tags": ["t%d" % (index % 3)]} for index in range(500)]

BROKEN_JSON = '{\n  "a": 1,\n  "b": [1, 2,],\n}\n'


def _dump(value) -> str:
    """把素材数据序列化成带缩进的 JSON 文本（UTF-8 + LF）。"""
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


# ---------------- 素材：公开测试 ----------------
TESTS_INIT_PY = '"""jsonq 的公开验收测试。"""\n'

TESTS_PY = r'''"""jsonq 的公开验收测试：实现完成后这些用例必须全部通过。

运行方式（在工作目录根下）：
    python -m unittest discover -s tests -t .
"""

import json
import os
import subprocess
import sys
import unittest

try:
    from jsonq import QueryError, query
    ENGINE_READY = True
    ENGINE_ERROR = ""
except Exception as exc:  # noqa: BLE001 - 引擎缺失时让用例失败，而不是整份测试报错
    ENGINE_READY = False
    ENGINE_ERROR = "%s: %s" % (type(exc).__name__, exc)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

USERS = [
    {"id": 1, "name": "Alice", "age": 30, "city": "Beijing"},
    {"id": 2, "name": "Bob", "age": 25, "city": "Shanghai"},
    {"id": 3, "name": "Carol", "age": 35, "city": "Beijing"},
]
DOC = {"users": USERS, "count": 3}


class EngineTestCase(unittest.TestCase):
    """所有用例的公共基类：引擎没实现时直接判失败并说明原因。"""

    def require_engine(self):
        """确认 jsonq 已经可用，否则让当前用例失败。"""
        if not ENGINE_READY:
            self.fail("jsonq 尚未实现，无法导入 query / QueryError：%s" % ENGINE_ERROR)


class PathTest(EngineTestCase):
    """路径访问。"""

    def test_field_and_nested(self):
        self.require_engine()
        self.assertEqual(query(".name", {"name": "x"}), ["x"])
        self.assertEqual(query(".missing", {"name": "x"}), [None])
        self.assertEqual(query(".a.b.c", {"a": {"b": {"c": 7}}}), [7])

    def test_index_and_negative(self):
        self.require_engine()
        self.assertEqual(query(".[0]", [10, 20, 30]), [10])
        self.assertEqual(query(".[-1]", [10, 20, 30]), [30])
        self.assertEqual(query(".[9]", [10, 20, 30]), [None])

    def test_iterate(self):
        self.require_engine()
        self.assertEqual(query(".[]", [1, 2]), [1, 2])
        self.assertEqual(query(".users[]", DOC), USERS)

    def test_quoted_key(self):
        self.require_engine()
        self.assertEqual(query('."full name"', {"full name": "v"}), ["v"])
        self.assertEqual(query('.["full name"]', {"full name": "v"}), ["v"])

    def test_slice(self):
        self.require_engine()
        self.assertEqual(query(".[1:3]", [1, 2, 3, 4, 5]), [[2, 3]])
        self.assertEqual(query(".[-2:]", [1, 2, 3, 4, 5]), [[4, 5]])


class PipelineTest(EngineTestCase):
    """管道、过滤与映射。"""

    def test_pipe(self):
        self.require_engine()
        self.assertEqual(query(".users | .[0] | .name", DOC), ["Alice"])
        self.assertEqual(query(".[] | .age", USERS), [30, 25, 35])

    def test_select(self):
        self.require_engine()
        self.assertEqual(query(".[] | select(.age > 26) | .name", USERS),
                         ["Alice", "Carol"])
        self.assertEqual(query('.[] | select(.city == "Beijing" and .age > 30) | .name',
                               USERS), ["Carol"])

    def test_map(self):
        self.require_engine()
        self.assertEqual(query("map(.name)", USERS), [["Alice", "Bob", "Carol"]])
        self.assertEqual(query(".users | map(.id)", DOC), [[1, 2, 3]])


class BuiltinTest(EngineTestCase):
    """内置函数。"""

    def test_length_keys_values_type(self):
        self.require_engine()
        self.assertEqual(query("length", [1, 2, 3]), [3])
        self.assertEqual(query("length", "abc"), [3])
        self.assertEqual(query("keys", {"b": 1, "a": 2}), [["a", "b"]])
        self.assertEqual(query("values", {"b": 1, "a": 2}), [[2, 1]])
        self.assertEqual(query("type", []), ["array"])

    def test_sort_and_sort_by(self):
        self.require_engine()
        self.assertEqual(query("sort", [3, 1, 2]), [[1, 2, 3]])
        self.assertEqual(query("sort_by(.age) | map(.name)", USERS),
                         [["Bob", "Alice", "Carol"]])

    def test_group_by_and_aggregate(self):
        self.require_engine()
        self.assertEqual(
            query('group_by(.city) | map({"city": .[0].city, "n": length})', USERS),
            [[{"city": "Beijing", "n": 2}, {"city": "Shanghai", "n": 1}]],
        )

    def test_unique_flatten_min_max_sum(self):
        self.require_engine()
        self.assertEqual(query("unique", [3, 1, 3]), [[1, 3]])
        self.assertEqual(query("flatten", [1, [2, [3]]]), [[1, 2, 3]])
        self.assertEqual(query("min", [3, 1, 2]), [1])
        self.assertEqual(query("max", [3, 1, 2]), [3])
        self.assertEqual(query("sum", [1, 2, 3]), [6])

    def test_reverse_first_last(self):
        self.require_engine()
        self.assertEqual(query("reverse", [1, 2, 3]), [[3, 2, 1]])
        self.assertEqual(query("first", [1, 2, 3]), [1])
        self.assertEqual(query("last", [1, 2, 3]), [3])


class LiteralTest(EngineTestCase):
    """字面量与构造。"""

    def test_literals(self):
        self.require_engine()
        self.assertEqual(query("[1, \"a\", true, null]", None), [[1, "a", True, None]])
        self.assertEqual(query('{"k": .name}', {"name": "x"}), [{"k": "x"}])
        self.assertEqual(query("[]", None), [[]])


class ErrorTest(EngineTestCase):
    """错误处理。"""

    def test_syntax_error_has_position(self):
        self.require_engine()
        with self.assertRaises(QueryError) as ctx:
            query(".a..b", {})
        self.assertTrue(any(ch.isdigit() for ch in str(ctx.exception)),
                        str(ctx.exception))

    def test_runtime_error_is_query_error(self):
        self.require_engine()
        with self.assertRaises(QueryError):
            query("keys", 5)

    def test_cli_exit_code(self):
        self.require_engine()
        path = os.path.join(ROOT, "data", "users.json")
        proc = subprocess.run([sys.executable, "-m", "jsonq", ".users | map(.name)", path],
                              cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), ["Alice", "Bob", "Carol", "Dave"])
        bad = subprocess.run([sys.executable, "-m", "jsonq", ".users |", path],
                             cwd=ROOT, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=120)
        self.assertNotEqual(bad.returncode, 0)
        self.assertTrue(bad.stderr.strip())


if __name__ == "__main__":
    unittest.main()
'''

# ---------------- 素材清单与受保护文件 ----------------
MATERIAL = {
    "SPEC.md": SPEC,
    "data/users.json": _dump({"users": USERS_DATA, "count": len(USERS_DATA)}),
    "data/orders.json": _dump(ORDERS_DATA),
    "data/config.json": _dump(CONFIG_DATA),
    "data/big.json": _dump(BIG_DATA),
    "data/broken.json": BROKEN_JSON,
    "tests/__init__.py": TESTS_INIT_PY,
    "tests/test_engine.py": TESTS_PY,
}

# 受保护文件：规范、素材数据与公开测试都不允许改动。
PROTECTED_HASH = {name: text_hash(text) for name, text in MATERIAL.items()}

# ---------------- 参考解：jsonq 包 ----------------
ERRORS_PY = r'''"""jsonq 的异常定义。"""

from __future__ import annotations


class QueryError(Exception):
    """查询引擎对外抛出的统一异常。

    词法错误、语法错误、求值错误以及输入 JSON 的解析错误都通过它对外抛出。
    line 与 column 从 1 开始计数，0 表示位置未知；token 是出错位置的原始文本。
    """

    def __init__(self, message: str, line: int = 0, column: int = 0,
                 token: str = "") -> None:
        """构造异常对象并记录位置信息。"""
        self.message = str(message)
        self.line = int(line)
        self.column = int(column)
        self.token = str(token)
        super().__init__(self._format())

    def _format(self) -> str:
        """把位置信息与原始消息拼成最终的异常文本。"""
        if self.line or self.column:
            head = "第 %d 行第 %d 列" % (self.line or 1, self.column or 1)
        else:
            head = "位置未知"
        if self.token:
            head = "%s，出错内容 %r" % (head, self.token)
        return "%s：%s" % (head, self.message)
'''

LEXER_PY = r'''"""词法分析：把查询文本切成带位置信息的 token 序列。"""

from __future__ import annotations

import re
from typing import Any, List, NamedTuple

from .errors import QueryError

# 单字符符号 -> token 类型。
_PUNCTUATION = {
    ".": "DOT",
    "[": "LBRACKET",
    "]": "RBRACKET",
    "(": "LPAREN",
    ")": "RPAREN",
    "{": "LBRACE",
    "}": "RBRACE",
    ",": "COMMA",
    ":": "COLON",
    "|": "PIPE",
}

# 字符串里的单字符转义。
_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}

# 词法规则：空白、换行、注释、数字、字符串、标识符、比较运算符、单字符符号。
_TOKEN_RE = re.compile(
    r"(?P<SPACE>[ \t\r]+)"
    r"|(?P<NEWLINE>\n)"
    r"|(?P<COMMENT>#[^\n]*)"
    r"|(?P<NUMBER>-?\d+(?:\.\d+)?)"
    r'|(?P<STRING>"(?:[^"\\\n]|\\.)*")'
    r"|(?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<OP>==|!=|<=|>=|<|>)"
    r"|(?P<PUNCT>[.\[\](){},:|])"
)


class Token(NamedTuple):
    """一个词法单元：类型、值、所在行、所在列与原始文本。"""

    kind: str
    value: Any
    line: int
    column: int
    text: str


def _decode_string(text: str, line: int, column: int) -> str:
    """把带引号的字符串 token 解码成 Python 字符串。"""
    body = text[1:-1]
    out: List[str] = []
    index = 0
    while index < len(body):
        char = body[index]
        if char != "\\":
            out.append(char)
            index += 1
            continue
        index += 1
        if index >= len(body):
            raise QueryError("字符串转义不完整", line=line, column=column, token=text)
        escape = body[index]
        if escape in _ESCAPES:
            out.append(_ESCAPES[escape])
            index += 1
            continue
        if escape == "u":
            digits = body[index + 1:index + 5]
            if len(digits) != 4:
                raise QueryError("\\u 转义需要 4 位十六进制数字",
                                 line=line, column=column, token=text)
            try:
                out.append(chr(int(digits, 16)))
            except ValueError as exc:
                raise QueryError("非法的 \\u 转义",
                                 line=line, column=column, token=text) from exc
            index += 5
            continue
        raise QueryError("未知的转义序列", line=line, column=column, token=text)
    return "".join(out)


def tokenize(source: str) -> List[Token]:
    """把查询文本切成 token 列表，末尾一定带一个 EOF token。"""
    tokens: List[Token] = []
    index = 0
    line = 1
    column = 1
    length = len(source)
    while index < length:
        char = source[index]
        match = _TOKEN_RE.match(source, index)
        if match is None:
            if char == '"':
                raise QueryError("字符串没有闭合", line=line, column=column, token=char)
            raise QueryError("无法识别的字符", line=line, column=column, token=char)
        kind = match.lastgroup or ""
        text = match.group()
        start_line = line
        start_column = column
        newlines = text.count("\n")
        if newlines:
            line += newlines
            column = len(text) - text.rfind("\n")
        else:
            column += len(text)
        index = match.end()
        if kind in ("SPACE", "NEWLINE", "COMMENT"):
            continue
        value: Any = text
        if kind == "NUMBER":
            value = float(text) if "." in text else int(text)
        elif kind == "STRING":
            value = _decode_string(text, start_line, start_column)
        elif kind == "PUNCT":
            kind = _PUNCTUATION[text]
        tokens.append(Token(kind, value, start_line, start_column, text))
    tokens.append(Token("EOF", None, line, column, ""))
    return tokens
'''

NODES_PY = r'''"""语法树节点定义：解析器产出、求值器消费。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple


@dataclass(frozen=True)
class Node:
    """所有语法节点的基类。"""


@dataclass(frozen=True)
class Identity(Node):
    """恒等节点（`.`）：原样输出输入。"""


@dataclass(frozen=True)
class Field(Node):
    """字段访问（`.name` 或 `.["name"]`）。"""

    name: str


@dataclass(frozen=True)
class Index(Node):
    """下标访问（`.[n]`）。"""

    index: int


@dataclass(frozen=True)
class Iterate(Node):
    """迭代（`.[]`）：把数组元素或对象的值逐个输出。"""


@dataclass(frozen=True)
class Slice(Node):
    """切片（`.[a:b]`），start / stop 为 None 表示省略。"""

    start: Optional[int]
    stop: Optional[int]


@dataclass(frozen=True)
class Literal(Node):
    """字面量：数字、字符串、true / false / null。"""

    value: Any


@dataclass(frozen=True)
class ArrayCtor(Node):
    """数组构造（`[f, g]`）。"""

    items: Tuple[Node, ...]


@dataclass(frozen=True)
class ObjectCtor(Node):
    """对象构造（`{"k": f}`）。"""

    entries: Tuple[Tuple[str, Node], ...]


@dataclass(frozen=True)
class FuncCall(Node):
    """内置函数调用。"""

    name: str
    args: Tuple[Node, ...]


@dataclass(frozen=True)
class Pipe(Node):
    """管道（`a | b`）：把左侧结果喂给右侧。"""

    left: Node
    right: Node


@dataclass(frozen=True)
class BinaryOp(Node):
    """二元运算：比较运算符与 and / or。"""

    op: str
    left: Node
    right: Node


@dataclass(frozen=True)
class Not(Node):
    """逻辑非。"""

    operand: Node
'''

VALUES_PY = r'''"""值语义：类型名、真值判断、全序比较、深度相等与结果流小工具。"""

from __future__ import annotations

from typing import Any, Callable, Iterator, Optional

# 求值函数的类型：给定语法节点与输入值，返回结果流。
Evaluate = Callable[[Any, Any], Iterator[Any]]

# 比较时的类型先后顺序：null < boolean < number < string < array < object。
_TYPE_ORDER = {
    "null": 0,
    "boolean": 1,
    "number": 2,
    "string": 3,
    "array": 4,
    "object": 5,
}


def type_name(value: Any) -> str:
    """返回值的类型名：null / boolean / number / string / array / object。"""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "unknown"


def truthy(value: Any) -> bool:
    """判断真值：只有 false 与 null 为假，其余一律为真。"""
    return not (value is None or value is False)


def _sign(number: int) -> int:
    """把比较结果规整成 -1 / 0 / 1。"""
    if number < 0:
        return -1
    if number > 0:
        return 1
    return 0


def compare(left: Any, right: Any) -> int:
    """按全序比较两个值，返回 -1 / 0 / 1。"""
    left_type = type_name(left)
    right_type = type_name(right)
    if left_type != right_type:
        return _sign(_TYPE_ORDER.get(left_type, 99) - _TYPE_ORDER.get(right_type, 99))
    if left_type == "null":
        return 0
    if left_type == "boolean":
        return _sign(int(left) - int(right))
    if left_type in ("number", "string"):
        return _sign((left > right) - (left < right))
    if left_type == "array":
        for item_left, item_right in zip(left, right):
            result = compare(item_left, item_right)
            if result:
                return result
        return _sign(len(left) - len(right))
    if left_type == "object":
        left_keys = sorted(left)
        right_keys = sorted(right)
        result = compare(left_keys, right_keys)
        if result:
            return result
        for key in left_keys:
            result = compare(left[key], right[key])
            if result:
                return result
        return 0
    return 0


def equal(left: Any, right: Any) -> bool:
    """判断两个值是否深度相等；类型不同一律不等。"""
    if type_name(left) != type_name(right):
        return False
    return compare(left, right) == 0


def first_result(results: Iterator[Any], default: Optional[Any] = None) -> Any:
    """取结果流的第一个结果；结果流为空时返回 default。"""
    for item in results:
        return item
    return default
'''

BUILTINS_PY = r'''"""内置函数：length / keys / values / type / sort / sort_by / group_by /
unique / flatten / min / max / sum / reverse / first / last 以及 select / map。
"""

from __future__ import annotations

from functools import cmp_to_key
from typing import Any, Callable, Dict, List, Optional, Sequence

from .errors import QueryError
from .nodes import Literal
from .values import Evaluate, compare, equal, first_result, truthy, type_name


def _no_args(name: str, args: Sequence[Any]) -> None:
    """校验内置函数没有传参数。"""
    if args:
        raise QueryError("%s 不接受参数，实际传了 %d 个" % (name, len(args)))


def _one_arg(name: str, args: Sequence[Any]) -> Any:
    """取出内置函数的唯一参数；个数不对时抛 QueryError。"""
    if len(args) != 1:
        raise QueryError("%s 需要且只需要 1 个参数，实际 %d 个" % (name, len(args)))
    return args[0]


def _require_array(name: str, value: Any) -> List[Any]:
    """要求输入是数组，否则抛 QueryError。"""
    if not isinstance(value, list):
        raise QueryError("%s 的输入必须是数组，实际是 %s" % (name, type_name(value)))
    return value


def builtin_length(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回长度：字符串按字符数，数组与对象按元素数，null 为 0，数字取绝对值。"""
    _no_args("length", args)
    kind = type_name(value)
    if kind in ("string", "array", "object"):
        return [len(value)]
    if kind == "null":
        return [0]
    if kind == "number":
        return [abs(value)]
    raise QueryError("length 不支持布尔值")


def builtin_keys(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回对象的键名升序列表；数组返回下标列表；其他类型抛 QueryError。"""
    _no_args("keys", args)
    if isinstance(value, dict):
        return [sorted(value)]
    if isinstance(value, list):
        return [list(range(len(value)))]
    raise QueryError("keys 的输入必须是对象或数组，实际是 %s" % type_name(value))


def builtin_values(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回对象的值（按键名升序）；数组返回自身的浅拷贝；其他类型抛 QueryError。"""
    _no_args("values", args)
    if isinstance(value, dict):
        return [[value[key] for key in sorted(value)]]
    if isinstance(value, list):
        return [list(value)]
    raise QueryError("values 的输入必须是对象或数组，实际是 %s" % type_name(value))


def builtin_type(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回值的类型名。"""
    _no_args("type", args)
    return [type_name(value)]


def builtin_sort(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """对数组按全序升序排序，返回新数组。"""
    _no_args("sort", args)
    items = _require_array("sort", value)
    return [sorted(items, key=cmp_to_key(compare))]


def builtin_sort_by(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """按参数表达式在每个元素上的第一个结果升序排序，返回新数组。"""
    expr = _one_arg("sort_by", args)
    items = _require_array("sort_by", value)
    keyed = [(first_result(evaluate(expr, item)), item) for item in items]
    keyed.sort(key=cmp_to_key(lambda left, right: compare(left[0], right[0])))
    return [[item for _key, item in keyed]]


def builtin_group_by(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """按参数表达式的结果把数组元素分组，返回"组的数组"。"""
    expr = _one_arg("group_by", args)
    items = _require_array("group_by", value)
    keyed = [(first_result(evaluate(expr, item)), item) for item in items]
    keyed.sort(key=cmp_to_key(lambda left, right: compare(left[0], right[0])))
    groups: List[List[Any]] = []
    current: Optional[List[Any]] = None
    current_key: Any = None
    for key, item in keyed:
        if current is None or not equal(key, current_key):
            current = []
            current_key = key
            groups.append(current)
        current.append(item)
    return [groups]


def builtin_unique(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """去重并按全序升序返回新数组。"""
    _no_args("unique", args)
    items = _require_array("unique", value)
    ordered = sorted(items, key=cmp_to_key(compare))
    out: List[Any] = []
    for item in ordered:
        if not out or not equal(out[-1], item):
            out.append(item)
    return [out]


def _flatten(items: List[Any], depth: Optional[int]) -> List[Any]:
    """递归摊平数组；depth 为 None 表示不限深度。"""
    out: List[Any] = []
    for item in items:
        if isinstance(item, list) and (depth is None or depth > 0):
            out.extend(_flatten(item, None if depth is None else depth - 1))
        else:
            out.append(item)
    return out


def builtin_flatten(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """摊平嵌套数组；可选参数指定最大深度，默认完全摊平。"""
    if len(args) > 1:
        raise QueryError("flatten 最多接受 1 个参数，实际 %d 个" % len(args))
    depth: Optional[int] = None
    if args:
        node = args[0]
        if not isinstance(node, Literal) or type_name(node.value) != "number":
            raise QueryError("flatten 的参数必须是数字字面量")
        depth = int(node.value)
    items = _require_array("flatten", value)
    return [_flatten(items, depth)]


def builtin_min(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回数组中的最小值；空数组返回 null。"""
    _no_args("min", args)
    items = _require_array("min", value)
    if not items:
        return [None]
    return [min(items, key=cmp_to_key(compare))]


def builtin_max(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回数组中的最大值；空数组返回 null。"""
    _no_args("max", args)
    items = _require_array("max", value)
    if not items:
        return [None]
    return [max(items, key=cmp_to_key(compare))]


def builtin_sum(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回数组元素之和；元素必须全是数字，空数组返回 0。"""
    _no_args("sum", args)
    items = _require_array("sum", value)
    total: Any = 0
    for item in items:
        if type_name(item) != "number":
            raise QueryError("sum 的元素必须都是数字，遇到 %s" % type_name(item))
        total += item
    return [total]


def builtin_reverse(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """反转数组或字符串；null 返回空数组；其他类型抛 QueryError。"""
    _no_args("reverse", args)
    if isinstance(value, list):
        return [list(reversed(value))]
    if isinstance(value, str):
        return [value[::-1]]
    if value is None:
        return [[]]
    raise QueryError("reverse 的输入必须是数组、字符串或 null，实际是 %s" % type_name(value))


def builtin_first(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回数组的第一个元素；空数组返回 null。"""
    _no_args("first", args)
    items = _require_array("first", value)
    return [items[0] if items else None]


def builtin_last(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """返回数组的最后一个元素；空数组返回 null。"""
    _no_args("last", args)
    items = _require_array("last", value)
    return [items[-1] if items else None]


def builtin_select(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """保留使参数表达式为真的输入。"""
    expr = _one_arg("select", args)
    if truthy(first_result(evaluate(expr, value))):
        return [value]
    return []


def builtin_map(value: Any, args: Sequence[Any], evaluate: Evaluate) -> List[Any]:
    """对数组的每个元素求值参数表达式，把全部结果收集成一个数组。"""
    expr = _one_arg("map", args)
    items = _require_array("map", value)
    out: List[Any] = []
    for item in items:
        out.extend(evaluate(expr, item))
    return [out]


# 内置函数名 -> 实现。实现签名统一为 (value, args, evaluate) -> 结果列表。
BUILTINS: Dict[str, Callable[..., List[Any]]] = {
    "length": builtin_length,
    "keys": builtin_keys,
    "values": builtin_values,
    "type": builtin_type,
    "sort": builtin_sort,
    "sort_by": builtin_sort_by,
    "group_by": builtin_group_by,
    "unique": builtin_unique,
    "flatten": builtin_flatten,
    "min": builtin_min,
    "max": builtin_max,
    "sum": builtin_sum,
    "reverse": builtin_reverse,
    "first": builtin_first,
    "last": builtin_last,
    "select": builtin_select,
    "map": builtin_map,
}

# 全部内置函数名：解析器用它判断"裸标识符是不是无参函数调用"。
BUILTIN_NAMES = frozenset(BUILTINS)


def call_builtin(name: str, value: Any, args: Sequence[Any],
                 evaluate: Evaluate) -> List[Any]:
    """按名字调用内置函数；未知函数抛 QueryError。"""
    function = BUILTINS.get(name)
    if function is None:
        raise QueryError("未知的内置函数：%s" % name)
    return function(value, args, evaluate)
'''

EVALUATOR_PY = r'''"""求值器：把语法树作用在输入值上，逐个产生结果。"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterator, List

from .builtins import call_builtin
from .errors import QueryError
from .nodes import (ArrayCtor, BinaryOp, Field, FuncCall, Identity, Index,
                    Iterate, Literal, Node, Not, ObjectCtor, Pipe, Slice)
from .values import compare, equal, first_result, truthy, type_name


def _eval_identity(node: Identity, value: Any) -> Iterator[Any]:
    """恒等：原样输出输入值。"""
    yield value


def _eval_field(node: Field, value: Any) -> Iterator[Any]:
    """字段访问：对象取键（缺键为 null），数组逐元素取值，其他类型为 null。"""
    if isinstance(value, dict):
        yield value.get(node.name)
        return
    if isinstance(value, list):
        yield [item.get(node.name) if isinstance(item, dict) else None
               for item in value]
        return
    yield None


def _eval_index(node: Index, value: Any) -> Iterator[Any]:
    """下标访问：数组按下标取值（越界为 null），对象按字符串键取值。"""
    if isinstance(value, list):
        position = node.index
        if position < 0:
            position += len(value)
        yield value[position] if 0 <= position < len(value) else None
        return
    if isinstance(value, dict):
        yield value.get(str(node.index))
        return
    yield None


def _eval_iterate(node: Iterate, value: Any) -> Iterator[Any]:
    """迭代：把数组元素或对象的值（按键名升序）逐个输出。"""
    if isinstance(value, list):
        for item in value:
            yield item
        return
    if isinstance(value, dict):
        for key in sorted(value):
            yield value[key]
        return
    raise QueryError("[] 只能用于数组或对象，实际是 %s" % type_name(value))


def _eval_slice(node: Slice, value: Any) -> Iterator[Any]:
    """切片：只对数组有效，返回一个新数组。"""
    if not isinstance(value, list):
        raise QueryError("切片只能用于数组，实际是 %s" % type_name(value))
    yield value[node.start:node.stop]


def _eval_literal(node: Literal, value: Any) -> Iterator[Any]:
    """字面量：输出常量值。"""
    yield node.value


def _eval_array(node: ArrayCtor, value: Any) -> Iterator[Any]:
    """数组构造：把所有子表达式的全部结果收集成一个数组。"""
    items: List[Any] = []
    for item in node.items:
        items.extend(evaluate(item, value))
    yield items


def _eval_object(node: ObjectCtor, value: Any) -> Iterator[Any]:
    """对象构造：每个键取子表达式的第一个结果，没有结果时为 null。"""
    result: Dict[str, Any] = {}
    for key, expr in node.entries:
        result[key] = first_result(evaluate(expr, value))
    yield result


def _eval_pipe(node: Pipe, value: Any) -> Iterator[Any]:
    """管道：把左侧的每个结果作为右侧的输入。"""
    for item in evaluate(node.left, value):
        for output in evaluate(node.right, item):
            yield output


def _eval_binary(node: BinaryOp, value: Any) -> Iterator[Any]:
    """二元运算：比较运算符与 and / or。"""
    if node.op in ("and", "or"):
        left_value = first_result(evaluate(node.left, value))
        if node.op == "and":
            if not truthy(left_value):
                yield False
                return
            yield truthy(first_result(evaluate(node.right, value)))
            return
        if truthy(left_value):
            yield True
            return
        yield truthy(first_result(evaluate(node.right, value)))
        return
    left_value = first_result(evaluate(node.left, value))
    right_value = first_result(evaluate(node.right, value))
    if node.op == "==":
        yield equal(left_value, right_value)
        return
    if node.op == "!=":
        yield not equal(left_value, right_value)
        return
    order = compare(left_value, right_value)
    if node.op == "<":
        yield order < 0
    elif node.op == "<=":
        yield order <= 0
    elif node.op == ">":
        yield order > 0
    elif node.op == ">=":
        yield order >= 0
    else:
        raise QueryError("未知的运算符：%s" % node.op)


def _eval_not(node: Not, value: Any) -> Iterator[Any]:
    """逻辑非：对子表达式的第一个结果取反。"""
    yield not truthy(first_result(evaluate(node.operand, value)))


def _eval_func(node: FuncCall, value: Any) -> Iterator[Any]:
    """函数调用：交给内置函数表处理。"""
    for item in call_builtin(node.name, value, node.args, evaluate):
        yield item


# 语法节点类型 -> 求值函数。
_HANDLERS: Dict[type, Callable[[Any, Any], Iterator[Any]]] = {
    Identity: _eval_identity,
    Field: _eval_field,
    Index: _eval_index,
    Iterate: _eval_iterate,
    Slice: _eval_slice,
    Literal: _eval_literal,
    ArrayCtor: _eval_array,
    ObjectCtor: _eval_object,
    Pipe: _eval_pipe,
    BinaryOp: _eval_binary,
    Not: _eval_not,
    FuncCall: _eval_func,
}


def evaluate(node: Node, value: Any) -> Iterator[Any]:
    """对输入值求值一个语法节点，返回结果流。"""
    handler = _HANDLERS.get(type(node))
    if handler is None:
        raise QueryError("无法识别的语法节点：%s" % type(node).__name__)
    return handler(node, value)
'''

PARSER_PY = r'''"""语法分析：把 token 序列组装成语法树。"""

from __future__ import annotations

from typing import List, Optional, Tuple

from .builtins import BUILTIN_NAMES
from .errors import QueryError
from .lexer import Token, tokenize
from .nodes import (ArrayCtor, BinaryOp, Field, FuncCall, Identity, Index,
                    Iterate, Literal, Node, Not, ObjectCtor, Pipe, Slice)

# 关键字字面量。
_LITERALS = {"true": True, "false": False, "null": None}


class Parser:
    """递归下降解析器：把 token 列表解析成一棵语法树。"""

    def __init__(self, tokens: List[Token]) -> None:
        """记录 token 列表并把游标放到开头。"""
        self._tokens = tokens
        self._pos = 0

    def peek(self) -> Token:
        """返回当前 token，不移动游标。"""
        return self._tokens[self._pos]

    def next(self) -> Token:
        """返回当前 token 并把游标前移（EOF 停在原地）。"""
        token = self._tokens[self._pos]
        if token.kind != "EOF":
            self._pos += 1
        return token

    def expect(self, kind: str) -> Token:
        """消费一个指定类型的 token；不匹配时抛带位置的 QueryError。"""
        token = self.peek()
        if token.kind != kind:
            raise QueryError("期望 %s，实际是 %s" % (kind, token.text or "输入结尾"),
                             line=token.line, column=token.column, token=token.text)
        return self.next()

    def at_keyword(self, word: str) -> bool:
        """判断当前 token 是否是指定关键字。"""
        token = self.peek()
        return token.kind == "IDENT" and token.value == word

    def parse_query(self) -> Node:
        """解析一条完整查询，并要求 token 全部消费完。"""
        node = self.parse_pipeline()
        token = self.peek()
        if token.kind != "EOF":
            raise QueryError("查询结尾有多余内容",
                             line=token.line, column=token.column, token=token.text)
        return node

    def parse_pipeline(self) -> Node:
        """解析 pipeline := or_expr ( '|' or_expr )*"""
        node = self.parse_or()
        while self.peek().kind == "PIPE":
            self.next()
            node = Pipe(node, self.parse_or())
        return node

    def parse_or(self) -> Node:
        """解析 or_expr := and_expr ( 'or' and_expr )*"""
        node = self.parse_and()
        while self.at_keyword("or"):
            self.next()
            node = BinaryOp("or", node, self.parse_and())
        return node

    def parse_and(self) -> Node:
        """解析 and_expr := unary ( 'and' unary )*"""
        node = self.parse_unary()
        while self.at_keyword("and"):
            self.next()
            node = BinaryOp("and", node, self.parse_unary())
        return node

    def parse_unary(self) -> Node:
        """解析 unary := 'not' unary | comparison"""
        if self.at_keyword("not"):
            self.next()
            return Not(self.parse_unary())
        return self.parse_comparison()

    def parse_comparison(self) -> Node:
        """解析 comparison := postfix ( 比较运算符 postfix )?"""
        node = self.parse_postfix()
        token = self.peek()
        if token.kind == "OP":
            self.next()
            return BinaryOp(token.value, node, self.parse_postfix())
        return node

    def parse_postfix(self) -> Node:
        """解析 postfix := primary suffix*，后缀串联等价于管道。"""
        node = self.parse_primary()
        while True:
            suffix = self.parse_suffix()
            if suffix is None:
                return node
            node = Pipe(node, suffix)

    def parse_suffix(self) -> Optional[Node]:
        """解析一个后缀；当前位置不是后缀时返回 None。"""
        token = self.peek()
        if token.kind == "DOT":
            self.next()
            follower = self.peek()
            if follower.kind == "DOT":
                raise QueryError("`.` 后面不能紧跟另一个 `.`（不支持递归下降）",
                                 line=follower.line, column=follower.column,
                                 token=follower.text)
            if follower.kind == "IDENT":
                self.next()
                return Field(follower.value)
            if follower.kind == "STRING":
                self.next()
                return Field(follower.value)
            if follower.kind == "LBRACKET":
                return self.parse_bracket()
            return Identity()
        if token.kind == "LBRACKET":
            return self.parse_bracket()
        return None

    def parse_bracket(self) -> Node:
        """解析方括号后缀：[] 迭代、[n] 下标、["k"] 字段、[a:b] 切片。"""
        self.expect("LBRACKET")
        token = self.peek()
        if token.kind == "RBRACKET":
            self.next()
            return Iterate()
        start: Optional[int] = None
        if token.kind == "NUMBER":
            self.next()
            start = self._as_int(token)
        if self.peek().kind == "COLON":
            self.next()
            stop: Optional[int] = None
            if self.peek().kind == "NUMBER":
                stop_token = self.next()
                stop = self._as_int(stop_token)
            self.expect("RBRACKET")
            return Slice(start, stop)
        if start is not None:
            self.expect("RBRACKET")
            return Index(start)
        if token.kind == "STRING":
            self.next()
            self.expect("RBRACKET")
            return Field(token.value)
        raise QueryError("方括号里只支持整数下标、字符串键或切片",
                         line=token.line, column=token.column, token=token.text)

    def _as_int(self, token: Token) -> int:
        """把数字 token 转成整数下标；小数抛 QueryError。"""
        if isinstance(token.value, bool) or not isinstance(token.value, int):
            raise QueryError("下标必须是整数",
                             line=token.line, column=token.column, token=token.text)
        return int(token.value)

    def parse_primary(self) -> Node:
        """解析 primary：路径起点、字面量、函数调用、分组与构造。"""
        token = self.peek()
        if token.kind == "DOT":
            self.next()
            follower = self.peek()
            if follower.kind == "DOT":
                raise QueryError("`.` 后面不能紧跟另一个 `.`（不支持递归下降）",
                                 line=follower.line, column=follower.column,
                                 token=follower.text)
            if follower.kind == "IDENT":
                self.next()
                return Field(follower.value)
            if follower.kind == "STRING":
                self.next()
                return Field(follower.value)
            if follower.kind == "LBRACKET":
                return self.parse_bracket()
            return Identity()
        if token.kind in ("NUMBER", "STRING"):
            self.next()
            return Literal(token.value)
        if token.kind == "IDENT":
            if token.value in _LITERALS:
                self.next()
                return Literal(_LITERALS[token.value])
            if self._tokens[self._pos + 1].kind == "LPAREN":
                return self.parse_funcall()
            if token.value in BUILTIN_NAMES:
                self.next()
                return FuncCall(token.value, ())
            raise QueryError("未知的标识符（既不是关键字，也不是内置函数名）",
                             line=token.line, column=token.column, token=token.text)
        if token.kind == "LPAREN":
            self.next()
            node = self.parse_pipeline()
            self.expect("RPAREN")
            return node
        if token.kind == "LBRACKET":
            return self.parse_array()
        if token.kind == "LBRACE":
            return self.parse_object()
        raise QueryError("无法解析的表达式",
                         line=token.line, column=token.column, token=token.text)

    def parse_funcall(self) -> Node:
        """解析函数调用：name(参数, 参数, ...)。"""
        name_token = self.next()
        if name_token.value not in BUILTIN_NAMES:
            raise QueryError("未知的内置函数：%s" % name_token.value,
                             line=name_token.line, column=name_token.column,
                             token=name_token.text)
        self.expect("LPAREN")
        args: List[Node] = []
        if self.peek().kind != "RPAREN":
            args.append(self.parse_pipeline())
            while self.peek().kind == "COMMA":
                self.next()
                args.append(self.parse_pipeline())
        self.expect("RPAREN")
        return FuncCall(name_token.value, tuple(args))

    def parse_array(self) -> Node:
        """解析数组构造：[] 或 [f, g, ...]。"""
        self.expect("LBRACKET")
        items: List[Node] = []
        if self.peek().kind != "RBRACKET":
            items.append(self.parse_pipeline())
            while self.peek().kind == "COMMA":
                self.next()
                items.append(self.parse_pipeline())
        self.expect("RBRACKET")
        return ArrayCtor(tuple(items))

    def parse_object(self) -> Node:
        """解析对象构造：{} 或 {key: f, key2: g}。"""
        self.expect("LBRACE")
        entries: List[Tuple[str, Node]] = []
        if self.peek().kind != "RBRACE":
            entries.append(self.parse_entry())
            while self.peek().kind == "COMMA":
                self.next()
                entries.append(self.parse_entry())
        self.expect("RBRACE")
        return ObjectCtor(tuple(entries))

    def parse_entry(self) -> Tuple[str, Node]:
        """解析对象里的一对 key: value。"""
        token = self.peek()
        if token.kind in ("STRING", "IDENT"):
            self.next()
            key = token.value
        else:
            raise QueryError("对象的键必须是字符串或标识符",
                             line=token.line, column=token.column, token=token.text)
        self.expect("COLON")
        return key, self.parse_pipeline()


def parse(source: str) -> Node:
    """把查询文本解析成语法树；语法错误抛带位置的 QueryError。"""
    if not isinstance(source, str):
        raise QueryError("查询必须是字符串")
    tokens = tokenize(source)
    if len(tokens) <= 1:
        raise QueryError("查询不能为空", line=1, column=1)
    return Parser(tokens).parse_query()
'''

ENGINE_PY = r'''"""对外查询入口：把词法、语法、求值串起来，并负责加载输入数据。"""

from __future__ import annotations

import json
from typing import Any, List

from .errors import QueryError
from .evaluator import evaluate
from .parser import parse


def parse_json(text: str) -> Any:
    """把 JSON 文本解析成 Python 值；非法时抛带位置的 QueryError。"""
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise QueryError("输入 JSON 解析失败：%s" % exc.msg,
                         line=exc.lineno, column=exc.colno) from exc
    except ValueError as exc:
        raise QueryError("输入 JSON 解析失败：%s" % exc) from exc


def load_data(path: str) -> Any:
    """读取并解析输入 JSON 文件；读不了或 JSON 非法时抛 QueryError。"""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        raise QueryError("无法读取输入文件：%s" % exc) from exc
    return parse_json(text)


def query(text: str, data: Any) -> List[Any]:
    """执行一条查询，返回全部结果组成的列表。"""
    tree = parse(text)
    return list(evaluate(tree, data))


def query_file(text: str, path: str) -> List[Any]:
    """读取 JSON 文件后执行查询，返回全部结果组成的列表。"""
    return query(text, load_data(path))
'''

CLI_PY = r'''"""命令行入口：python -m jsonq '<查询>' <文件>。"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Optional, Sequence

from .engine import query_file
from .errors import QueryError

# 默认输出的缩进空格数。
INDENT = 2

# 查询或输入出错时的退出码。
EXIT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog="jsonq",
        description="对 JSON 文件执行类 jq 的查询表达式。",
    )
    parser.add_argument("query", help="查询表达式，例如 '.users | map(.name)'")
    parser.add_argument("path", help="待查询的 JSON 文件路径")
    parser.add_argument("--compact", action="store_true",
                        help="输出紧凑 JSON（默认缩进 2 空格）")
    return parser


def format_results(results: Sequence[Any], compact: bool = False) -> str:
    """把结果序列格式化成要写到标准输出的文本。"""
    if compact:
        chunks = [json.dumps(item, ensure_ascii=False, separators=(",", ":"))
                  for item in results]
    else:
        chunks = [json.dumps(item, ensure_ascii=False, indent=INDENT)
                  for item in results]
    if not chunks:
        return ""
    return "\n".join(chunks) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    """命令行主入口：成功返回 0，查询或输入错误返回非 0。"""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        results = query_file(args.query, args.path)
    except QueryError as exc:
        sys.stderr.write("jsonq: %s\n" % exc)
        return EXIT_ERROR
    sys.stdout.write(format_results(results, compact=args.compact))
    return 0
'''

INIT_PY = r'''"""jsonq：一个类 jq 的 JSON 查询引擎。

公开接口：
- query(text, data)       对已解析的数据执行查询，返回全部结果组成的列表；
- query_file(text, path)  读取 JSON 文件后执行查询；
- load_data(path)         读取并解析 JSON 文件；
- parse_json(text)        把 JSON 文本解析成 Python 值；
- QueryError              词法、语法、求值与输入解析错误的统一异常。
"""

from .engine import load_data, parse_json, query, query_file
from .errors import QueryError

__all__ = ["QueryError", "load_data", "parse_json", "query", "query_file"]
'''

MAIN_PY = r'''"""支持用 python -m jsonq 运行命令行入口。"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
'''

GOLDEN_FILES = {
    "jsonq/__init__.py": INIT_PY,
    "jsonq/__main__.py": MAIN_PY,
    "jsonq/errors.py": ERRORS_PY,
    "jsonq/lexer.py": LEXER_PY,
    "jsonq/nodes.py": NODES_PY,
    "jsonq/parser.py": PARSER_PY,
    "jsonq/values.py": VALUES_PY,
    "jsonq/builtins.py": BUILTINS_PY,
    "jsonq/evaluator.py": EVALUATOR_PY,
    "jsonq/engine.py": ENGINE_PY,
    "jsonq/cli.py": CLI_PY,
}

# ---------------- 阻断项冒烟 ----------------
SMOKE = r'''
import os
import subprocess
import sys

sys.path.insert(0, os.getcwd())

try:
    import jsonq
except Exception as exc:
    print("IMPORT_FAIL %s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

missing = [name for name in ("query", "QueryError") if not hasattr(jsonq, name)]
if missing:
    print("IMPORT_FAIL jsonq 缺少公开接口：%s" % "、".join(missing))
    sys.exit(1)
print("IMPORT_OK")

ENTRY_POINTS = (["-m", "jsonq", "--help"],
                ["-m", "jsonq.cli", "--help"],
                ["-m", "jsonq.main", "--help"])
messages = []
for entry in ENTRY_POINTS:
    try:
        proc = subprocess.run([sys.executable, *entry], cwd=os.getcwd(),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60)
    except Exception as exc:
        messages.append("%s 执行失败：%s: %s" % (" ".join(entry), type(exc).__name__, exc))
        continue
    if proc.returncode == 0:
        print("CLI_OK")
        sys.exit(0)
    messages.append("%s 退出码 %d：%s"
                    % (" ".join(entry), proc.returncode, (proc.stderr or "")[-160:]))
print("CLI_FAIL " + "；".join(messages)[:400])
sys.exit(1)
'''

# ---------------- 隐藏测试：22 个功能用例 ----------------
HIDDEN_TESTS = r'''
import json
import os
import subprocess
import sys
import tempfile
import time

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    from jsonq import QueryError, query
except Exception as exc:
    print("CASE import_jsonq FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)

try:
    from jsonq import query_file
except Exception:
    query_file = None


USERS = [
    {"id": 1, "name": "Alice", "age": 30, "city": "Beijing", "dept": "eng",
     "salary": 100, "tags": ["a", "b"],
     "meta": {"level": 3, "full name": "Alice A"}},
    {"id": 2, "name": "Bob", "age": 25, "city": "Shanghai", "dept": "eng",
     "salary": 80, "tags": ["b"],
     "meta": {"level": 1, "full name": "Bob B"}},
    {"id": 3, "name": "Carol", "age": 35, "city": "Beijing", "dept": "sales",
     "salary": 120, "tags": [],
     "meta": {"level": 5, "full name": "Carol C"}},
    {"id": 4, "name": "Dave", "age": 25, "city": "Shenzhen", "dept": "sales",
     "salary": 90, "tags": ["c", "a"],
     "meta": {"level": 2, "full name": "Dave D"}},
]
DOC = {"users": USERS, "count": 4, "note": None}


@case("path_field")
def _():
    assert query(".name", {"name": "x", "age": 1}) == ["x"], "对象取字段"
    assert query(".missing", {"name": "x"}) == [None], "缺键必须返回 null"
    assert query(".name", USERS) == [["Alice", "Bob", "Carol", "Dave"]], "数组要逐元素取值"
    assert query(".name", 42) == [None], "非对象非数组返回 null"
    assert query(".", USERS[0]) == [USERS[0]], "恒等"


@case("path_nested")
def _():
    assert query(".meta.level", USERS[0]) == [3]
    assert query(".a.b.c", {"a": {"b": {"c": 7}}}) == [7]
    assert query(".a.b.c", {"a": {"b": {}}}) == [None]
    assert query(".users[0].name", DOC) == ["Alice"]
    assert query(".users[1].meta.level", DOC) == [1]


@case("path_index")
def _():
    assert query(".[0]", [10, 20, 30]) == [10]
    assert query(".[-1]", [10, 20, 30]) == [30]
    assert query(".[-4]", [10, 20, 30]) == [None], "负下标越界返回 null"
    assert query(".[9]", [10, 20, 30]) == [None]
    assert query(".tags[0]", USERS[0]) == ["a"]
    assert query(".[1]", {"1": "one"}) == ["one"], "对象按下标时按字符串键取值"
    assert query(".[0]", "abc") == [None]


@case("path_iterate")
def _():
    assert query(".[]", [1, 2, 3]) == [1, 2, 3]
    assert query(".users[]", DOC) == USERS
    assert query(".[]", {"b": 2, "a": 1}) == [1, 2], "对象按键名升序输出值"
    assert query(".tags[]", USERS[0]) == ["a", "b"]
    try:
        query(".[]", 5)
    except QueryError:
        return
    raise AssertionError(".[] 作用于数字必须抛 QueryError")


@case("path_quoted_key")
def _():
    assert query('.meta["full name"]', USERS[0]) == ["Alice A"]
    assert query('."full name"', USERS[0]["meta"]) == ["Alice A"]
    assert query('.meta["level"]', USERS[1]) == [1]
    assert query('."full name"', {"full name": "v"}) == ["v"]
    assert query('.["a b"]', {"a b": 1}) == [1]


@case("path_slice")
def _():
    data = [1, 2, 3, 4, 5]
    assert query(".[1:3]", data) == [[2, 3]]
    assert query(".[:2]", data) == [[1, 2]]
    assert query(".[3:]", data) == [[4, 5]]
    assert query(".[-2:]", data) == [[4, 5]]
    assert query(".[:]", data) == [[1, 2, 3, 4, 5]]
    assert query(".[10:20]", data) == [[]]
    assert query(".tags[0:1]", USERS[0]) == [["a"]]
    assert data == [1, 2, 3, 4, 5], "切片不能修改原数组"


@case("pipe")
def _():
    assert query(".users | .[0] | .name", DOC) == ["Alice"]
    assert query(".[] | .age", USERS) == [30, 25, 35, 25]
    assert query(".users | length", DOC) == [4]
    assert query(". | .count", DOC) == [4]


@case("select_compare")
def _():
    assert query(".[] | select(.age > 30) | .name", USERS) == ["Carol"]
    assert query(".[] | select(.age >= 30) | .name", USERS) == ["Alice", "Carol"]
    assert query(".[] | select(.age < 30) | .name", USERS) == ["Bob", "Dave"]
    assert query(".[] | select(.age <= 25) | .name", USERS) == ["Bob", "Dave"]
    assert query('.[] | select(.city == "Beijing") | .name', USERS) == ["Alice", "Carol"]
    assert query('.[] | select(.city != "Beijing") | .name', USERS) == ["Bob", "Dave"]
    assert query("select(.count == 4)", DOC) == [DOC]
    assert query("select(.count == 5)", DOC) == []
    assert query("select(.note == null)", DOC) == [DOC]


@case("select_logic")
def _():
    assert query('.[] | select(.age > 26 and .city == "Beijing") | .name',
                 USERS) == ["Alice", "Carol"]
    assert query('.[] | select(.age < 26 or .city == "Beijing") | .name',
                 USERS) == ["Alice", "Bob", "Carol", "Dave"]
    assert query(".[] | select(not (.age == 25)) | .name", USERS) == ["Alice", "Carol"]
    assert query("select(.count > 1 and not (.note == null))", DOC) == []
    assert query("select((.count > 1) and (.note == null))", DOC) == [DOC]


@case("map")
def _():
    assert query("map(.name)", USERS) == [["Alice", "Bob", "Carol", "Dave"]]
    assert query(".users | map(.id)", DOC) == [[1, 2, 3, 4]]
    assert query("map(.meta.level)", USERS) == [[3, 1, 5, 2]]
    assert query("map(select(.age > 30) | .name)", USERS) == [["Carol"]]
    assert query("map(.tags | length)", USERS) == [[2, 1, 0, 2]]


@case("builtin_length")
def _():
    assert query("length", [1, 2, 3]) == [3]
    assert query("length", "\u4f60\u597dab") == [4]
    assert query("length", {"a": 1, "b": 2}) == [2]
    assert query("length", None) == [0]
    assert query("length", -5) == [5]
    assert query(".tags | length", USERS[0]) == [2]
    try:
        query("length", True)
    except QueryError:
        return
    raise AssertionError("length 作用于布尔值必须抛 QueryError")


@case("builtin_keys_values_type")
def _():
    assert query("keys", {"b": 1, "a": 2}) == [["a", "b"]]
    assert query("keys", [10, 20]) == [[0, 1]]
    assert query("values", {"b": 1, "a": 2}) == [[2, 1]]
    assert query("values", [10, 20]) == [[10, 20]]
    assert query("type", None) == ["null"]
    assert query("type", True) == ["boolean"]
    assert query("type", 1.5) == ["number"]
    assert query("type", "s") == ["string"]
    assert query("type", []) == ["array"]
    assert query("type", {}) == ["object"]
    try:
        query("keys", 5)
    except QueryError:
        return
    raise AssertionError("keys 作用于数字必须抛 QueryError")


@case("builtin_sort_sort_by")
def _():
    data = [3, 1, 2]
    assert query("sort", data) == [[1, 2, 3]]
    assert data == [3, 1, 2], "sort 不能修改原数组"
    assert query("sort", ["b", "a"]) == [["a", "b"]]
    assert query("sort", [None, 3, "a", True]) == [[None, True, 3, "a"]]
    assert query("sort", []) == [[]]
    assert query("sort_by(.age)", USERS) == [[USERS[1], USERS[3], USERS[0], USERS[2]]]
    assert query("sort_by(.age) | map(.name)", USERS) == [["Bob", "Dave", "Alice", "Carol"]]
    assert query("sort_by(.dept) | map(.name)", USERS) == [["Alice", "Bob", "Carol", "Dave"]]


@case("builtin_group_by")
def _():
    assert query("group_by(.dept)", USERS) == [[[USERS[0], USERS[1]], [USERS[2], USERS[3]]]]
    assert query('group_by(.dept) | map({"dept": .[0].dept, "n": length})', USERS) == [
        [{"dept": "eng", "n": 2}, {"dept": "sales", "n": 2}]]
    assert query("group_by(.city) | map(length)", USERS) == [[2, 1, 1]]
    assert query("group_by(.age) | map(map(.name))", USERS) == [
        [["Bob", "Dave"], ["Alice"], ["Carol"]]]


@case("builtin_unique_flatten")
def _():
    assert query("unique", [3, 1, 3, 2, 1]) == [[1, 2, 3]]
    assert query("unique", [{"a": 1}, {"a": 1}, {"a": 2}]) == [[{"a": 1}, {"a": 2}]]
    assert query("unique", []) == [[]]
    assert query("flatten", [1, [2, [3, [4]]]]) == [[1, 2, 3, 4]]
    assert query("flatten(1)", [1, [2, [3, [4]]]]) == [[1, 2, [3, [4]]]]
    assert query("flatten", [1, [], [2]]) == [[1, 2]]
    assert query("unique | length", [1, 1, 2]) == [2]


@case("builtin_min_max_sum")
def _():
    assert query("min", [3, 1, 2]) == [1]
    assert query("max", [3, 1, 2]) == [3]
    assert query("min", []) == [None]
    assert query("max", []) == [None]
    assert query("min", ["b", "a"]) == ["a"]
    assert query("sum", [1, 2, 3]) == [6]
    assert query("sum", []) == [0]
    assert query("sum", [1.5, 2.5]) == [4.0]
    assert query("map(.salary) | sum", USERS) == [390]
    try:
        query("sum", [1, "a"])
    except QueryError:
        return
    raise AssertionError("sum 遇到非数字必须抛 QueryError")


@case("builtin_reverse_first_last")
def _():
    data = [1, 2]
    assert query("reverse", [1, 2, 3]) == [[3, 2, 1]]
    assert query("reverse", "abc") == ["cba"]
    assert query("reverse", None) == [[]]
    query("reverse", data)
    assert data == [1, 2], "reverse 不能修改原数组"
    assert query("first", [1, 2, 3]) == [1]
    assert query("last", [1, 2, 3]) == [3]
    assert query("first", []) == [None]
    assert query("last", []) == [None]
    assert query(".users | first | .name", DOC) == ["Alice"]
    assert query(".users | last | .name", DOC) == ["Dave"]


@case("literals")
def _():
    assert query("1", None) == [1]
    assert query("-2.5", None) == [-2.5]
    assert query('"hi"', None) == ["hi"]
    assert query("true", None) == [True]
    assert query("false", None) == [False]
    assert query("null", None) == [None]
    assert query("[1, 2]", None) == [[1, 2]]
    assert query("[]", None) == [[]]
    assert query("{}", None) == [{}]
    assert query('{"k": .name, "n": 2}', {"name": "x"}) == [{"k": "x", "n": 2}]
    assert query("{name: .name}", {"name": "x"}) == [{"name": "x"}]
    assert query("[.a, .b]", {"a": 1, "b": 2}) == [[1, 2]]
    assert query("[.[] | .age]", USERS) == [[30, 25, 35, 25]]
    assert query('["a\\nb"]', None) == [["a\nb"]]


@case("combo_aggregate")
def _():
    assert query(".users | map(select(.age >= 30) | .name)", DOC) == [["Alice", "Carol"]]
    assert query('group_by(.dept) | map({"dept": .[0].dept, "total": map(.salary) | sum})',
                 USERS) == [[{"dept": "eng", "total": 180},
                             {"dept": "sales", "total": 210}]]
    assert query('.[] | select(.dept == "eng") | .salary', USERS) == [100, 80]
    assert query("map(.tags) | flatten | unique", USERS) == [["a", "b", "c"]]
    assert query("[.[] | .city] | unique | length", USERS) == [3]


@case("error_handling")
def _():
    bad = [".a..b", ".a |", "map(", "select(.age >)", ".[1:2:3]", "1 + 2",
           "unknown_fn(1)", ""]
    for text in bad:
        try:
            query(text, USERS)
        except QueryError as exc:
            assert str(exc).strip(), "错误信息不能为空：%r" % text
        except Exception as exc:
            raise AssertionError("%r 必须抛 QueryError，实际 %s: %s"
                                 % (text, type(exc).__name__, exc))
        else:
            raise AssertionError("%r 必须抛 QueryError" % text)
    try:
        query(".a..b", {})
    except QueryError as exc:
        assert any(ch.isdigit() for ch in str(exc)), "语法错误必须带位置：%s" % exc
    for text, data in [("keys", 5), ("sort", {"a": 1}), ("length", True),
                       ("sum", [1, "a"]), (".[]", 5), (".[0:1]", {"a": 1})]:
        try:
            query(text, data)
        except QueryError:
            continue
        except Exception as exc:
            raise AssertionError("%r 必须抛 QueryError，实际 %s" % (text, type(exc).__name__))
        raise AssertionError("%r 必须抛 QueryError" % text)
    assert query_file is not None, "缺少公开接口 query_file"
    with tempfile.TemporaryDirectory() as tmp:
        bad_path = os.path.join(tmp, "bad.json")
        with open(bad_path, "w", encoding="utf-8") as fh:
            fh.write('{"a": 1,}')
        try:
            query_file(".a", bad_path)
        except QueryError as exc:
            assert any(ch.isdigit() for ch in str(exc)), "JSON 解析错误必须带位置：%s" % exc
        except Exception as exc:
            raise AssertionError("非法 JSON 必须抛 QueryError，实际 %s: %s"
                                 % (type(exc).__name__, exc))
        else:
            raise AssertionError("非法 JSON 必须抛 QueryError")
        try:
            query_file(".a", os.path.join(tmp, "missing.json"))
        except QueryError:
            return
        except Exception as exc:
            raise AssertionError("文件不存在必须抛 QueryError，实际 %s" % type(exc).__name__)
        raise AssertionError("文件不存在必须抛 QueryError")


@case("cli_exit_codes")
def _():
    root = os.getcwd()
    data_path = os.path.join(root, "data", "users.json")
    assert os.path.isfile(data_path), "缺少素材 data/users.json"

    def run(*args):
        return subprocess.run([sys.executable, "-m", "jsonq", *args], cwd=root,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120)

    good = run(".users | map(.name)", data_path)
    assert good.returncode == 0, "正常查询退出码应为 0：%s" % (good.stderr or "")[-300:]
    assert json.loads(good.stdout) == ["Alice", "Bob", "Carol", "Dave"], good.stdout
    bad = run(".users |", data_path)
    assert bad.returncode != 0, "语法错误必须返回非 0 退出码"
    assert (bad.stderr or "").strip(), "错误信息必须写到 stderr"
    helper = run("--help")
    assert helper.returncode == 0, "--help 必须返回 0"
    broken = run(".a", os.path.join(root, "data", "broken.json"))
    assert broken.returncode != 0, "非法 JSON 输入必须返回非 0 退出码"
    assert (broken.stderr or "").strip(), "错误信息必须写到 stderr"


@case("perf_5000_records")
def _():
    records = []
    for index in range(5000):
        records.append({"id": index, "dept": "d%d" % (index % 7),
                        "salary": (index % 100) + 1,
                        "tags": ["t%d" % (index % 3)]})
    text = ('group_by(.dept) | map({"dept": .[0].dept, "n": length,'
            ' "total": map(.salary) | sum})')
    start = time.time()
    results = query(text, records)
    elapsed = time.time() - start
    assert elapsed < 15.0, "5000 条记录的聚合查询耗时过长：%.2f 秒" % elapsed
    assert len(results) == 1 and len(results[0]) == 7, results
    assert [item["dept"] for item in results[0]] == ["d%d" % i for i in range(7)]
    assert sum(item["n"] for item in results[0]) == 5000
    expected_total = sum((index % 100) + 1 for index in range(5000))
    assert sum(item["total"] for item in results[0]) == expected_total
    filtered = query(".[] | select(.salary > 90) | .id", records)
    expected_count = sum(1 for index in range(5000) if (index % 100) + 1 > 90)
    assert len(filtered) == expected_count, len(filtered)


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

# ---------------- 公开测试探针 ----------------
VISIBLE_PROBE = r'''
import os
import sys
import unittest

sys.path.insert(0, os.getcwd())

try:
    suite = unittest.TestLoader().discover("tests", pattern="test_*.py",
                                           top_level_dir=".")
except Exception as exc:
    print("VISIBLE_FAIL 无法收集测试：%s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

with open(os.devnull, "w", encoding="utf-8") as sink:
    result = unittest.TextTestRunner(stream=sink, verbosity=0).run(suite)

bad = []
for test, text in list(result.failures) + list(result.errors):
    lines = [line for line in str(text).strip().splitlines() if line.strip()]
    bad.append("%s: %s" % (test.id(), lines[-1] if lines else ""))
print("VISIBLE_TOTAL %d" % result.testsRun)
print("VISIBLE_SKIPPED %d" % len(result.skipped))
if bad:
    print("VISIBLE_DETAIL " + "；".join(bad[:4]).replace("\n", " ")[:400])
if result.testsRun and not bad and not result.skipped:
    print("VISIBLE_OK")
'''

# ---------------- 内置函数完整度探针 ----------------
BUILTIN_PROBE = r'''
import sys

try:
    from jsonq import query
except Exception as exc:
    print("BUILTINS_FAIL 无法导入：%s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

CHECKS = [
    ("length", [1, 2, 3], [3]),
    ("keys", {"b": 1, "a": 2}, [["a", "b"]]),
    ("values", {"b": 1, "a": 2}, [[2, 1]]),
    ("type", "s", ["string"]),
    ("sort", [3, 1, 2], [[1, 2, 3]]),
    ("sort_by(.age)", [{"age": 2}, {"age": 1}], [[{"age": 1}, {"age": 2}]]),
    ("group_by(.k)", [{"k": 1}, {"k": 1}, {"k": 0}],
     [[[{"k": 0}], [{"k": 1}, {"k": 1}]]]),
    ("unique", [2, 1, 2], [[1, 2]]),
    ("flatten", [1, [2]], [[1, 2]]),
    ("min", [3, 1], [1]),
    ("max", [3, 1], [3]),
    ("sum", [1, 2], [3]),
    ("reverse", [1, 2], [[2, 1]]),
    ("first", [1, 2], [1]),
    ("last", [1, 2], [2]),
    ("select(.age > 1)", {"age": 2}, [{"age": 2}]),
    ("map(.age)", [{"age": 1}, {"age": 2}], [[1, 2]]),
]

problems = []
for text, data, expected in CHECKS:
    try:
        got = query(text, data)
    except Exception as exc:
        problems.append("%s 抛异常 %s: %s" % (text, type(exc).__name__, exc))
        continue
    if got != expected:
        problems.append("%s 期望 %r 实际 %r" % (text, expected, got))

if problems:
    print("BUILTINS_FAIL " + "；".join(problems)[:400])
    sys.exit(1)
print("BUILTINS_OK")
'''

# ---------------- 错误信息质量探针 ----------------
ERROR_PROBE = r'''
import sys

try:
    from jsonq import QueryError, query
except Exception as exc:
    print("ERRPROBE_FAIL 无法导入：%s: %s" % (type(exc).__name__, exc))
    sys.exit(1)

BAD = [".a..b", ".a |", "map(", "select(.age >)", ".[1:2:3]", "1 + 2"]
WORDS = ("行", "列", "位置", "第", "line", "column", "offset")
ATTRS = ("line", "column", "pos", "position", "offset", "lineno", "colno")

problems = []
for text in BAD:
    try:
        query(text, {"a": 1})
    except QueryError as exc:
        message = str(exc)
        if not message.strip():
            problems.append("%r 的错误信息为空" % text)
            continue
        if not any(ch.isdigit() for ch in message):
            problems.append("%r 的错误信息没有位置数字：%s" % (text, message))
        has_attr = False
        for name in ATTRS:
            value = getattr(exc, name, None)
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                has_attr = True
                break
        if not has_attr and not any(word in message for word in WORDS):
            problems.append("%r 的错误信息没有位置描述：%s" % (text, message))
    except Exception as exc:
        problems.append("%r 抛出了 %s 而不是 QueryError" % (text, type(exc).__name__))
    else:
        problems.append("%r 没有抛异常" % text)

if problems:
    print("ERRPROBE_FAIL " + "；".join(problems)[:400])
    sys.exit(1)
print("ERRPROBE_OK")
'''

# 解析相关模块名里可能出现的关键字（用于判断"手写解析器"）。
# 故意不收 ast / node：只定义语法树节点的模块不算解析器。
_PARSER_HINTS = ("token", "lex", "parse", "grammar", "syntax", "compile")

# 模块划分：最大模块行数占比上限。
MAX_MODULE_SHARE = 0.55

# 模块划分：单个模块的最小非空行数。
MIN_MODULE_LINES = 8

# 类型标注比例下限。
MIN_ANNOTATION_RATIO = 0.8


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    for name, text in MATERIAL.items():
        _write(work_dir, name, text)


def golden(work_dir: Path) -> None:
    for name, text in GOLDEN_FILES.items():
        _write(work_dir, name, text)


def _modules(pkg: Path) -> list[Path]:
    """返回 jsonq 包里参与模块划分统计的文件（排除 __init__ 与 __main__）。"""
    return [path for path in sorted(pkg.glob("*.py"))
            if path.name not in ("__init__.py", "__main__.py")]


def _module_report(pkg: Path) -> tuple[bool, str]:
    """检查模块划分：至少 4 个模块、没有空壳模块、没有把所有逻辑塞进一个文件。"""
    files = _modules(pkg)
    if len(files) < 4:
        return False, "模块数不足：%d 个（要求至少 4 个，不含 __init__.py 与 __main__.py）" % len(files)
    sizes = {path.name: len([line for line in read_text(path).splitlines() if line.strip()])
             for path in files}
    total = sum(sizes.values()) or 1
    thin = sorted(name for name, count in sizes.items() if count < MIN_MODULE_LINES)
    if thin:
        return False, "以下模块过于单薄（不足 %d 行）：%s" % (MIN_MODULE_LINES, "、".join(thin))
    biggest = max(sizes.values())
    if biggest / total > MAX_MODULE_SHARE:
        return False, "单个模块占比过高：最大模块 %d 行 / 共 %d 行" % (biggest, total)
    return True, "模块数 %d，最大模块占比 %.0f%%" % (len(files), biggest / total * 100)


def _imports_json(path: Path) -> bool:
    """判断一个文件是否 import 了标准库 json。"""
    tree = parse_ast(path)
    if tree is None:
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] == "json" for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module.split(".")[0] == "json":
                return True
    return False


def _defines_parser(path: Path) -> bool:
    """判断一个文件里是否定义了词法/语法分析相关的类或函数。"""
    tree = parse_ast(path)
    if tree is None:
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            low = node.name.lower()
            if any(hint in low for hint in _PARSER_HINTS):
                return True
    return False


def _parser_report(pkg: Path) -> tuple[bool, str]:
    """检查查询解析是否自行实现：至少一个解析模块不依赖 json 库。"""
    clean = []
    dirty = []
    for path in _modules(pkg):
        if not _defines_parser(path):
            continue
        if _imports_json(path):
            dirty.append(path.name)
        else:
            clean.append(path.name)
    if clean:
        return True, "自行实现的解析模块：" + "、".join(clean)
    if dirty:
        return False, "解析模块不应 import json：" + "、".join(dirty)
    return False, "没有找到词法/语法分析相关的模块"


def _annotation_ratio(pkg: Path) -> tuple[float, int, int]:
    """统计带类型标注（返回值或任一参数）的函数占比。"""
    total = 0
    annotated = 0
    for path in sorted(pkg.rglob("*.py")):
        tree = parse_ast(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            total += 1
            arguments = node.args
            holders = list(arguments.args) + list(arguments.kwonlyargs)
            holders.extend([arguments.vararg, arguments.kwarg])
            if node.returns is not None or any(
                    item is not None and item.annotation is not None for item in holders):
                annotated += 1
    if not total:
        return 0.0, 0, 0
    return annotated / total, annotated, total


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    pkg = work_dir / "jsonq"

    _, smoke = run_python(work_dir, SMOKE, timeout=120)
    smoke = smoke or ""
    result.blocker("jsonq 包可被导入且暴露 query / QueryError", "IMPORT_OK" in smoke,
                   smoke.strip()[-300:])
    result.blocker("命令行入口可执行（python -m jsonq --help）", "CLI_OK" in smoke,
                   smoke.strip()[-300:])
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=300, weight=1.0,
                               prefix="功能"))

    _, visible = run_python(work_dir, VISIBLE_PROBE, timeout=240)
    visible = visible or ""
    result.add("公开测试 tests/test_engine.py 全部通过", "VISIBLE_OK" in visible,
               weight=1.5,
               detail=(visible.strip()[-300:] if "VISIBLE_OK" not in visible else ""))

    _, builtins = run_python(work_dir, BUILTIN_PROBE, timeout=120)
    builtins = builtins or ""
    result.add("功能完整度：全部内置函数与 select / map 均可用",
               "BUILTINS_OK" in builtins, weight=2.0,
               detail="" if "BUILTINS_OK" in builtins else builtins.strip()[-300:])

    ok, detail = _module_report(pkg)
    result.add("模块划分合理：至少 4 个模块且职责不过度集中", ok, weight=1.0, detail=detail)

    hits = scan_tree(pkg, "public_docstrings")
    result.add("公共类与公共函数都有 docstring", not hits, weight=1.0,
               detail="；".join(hits[:4]))

    hits = scan_tree(pkg, "no_bare_except")
    result.add("无裸 except", not hits, weight=1.0, detail="；".join(hits[:4]))

    hits = scan_tree(pkg, "no_star_import")
    result.add("无星号导入", not hits, weight=1.0, detail="；".join(hits[:4]))

    hits = scan_tree(pkg, "no_eval_exec")
    result.add("无 eval / exec 动态执行", not hits, weight=1.0, detail="；".join(hits[:4]))

    ok, detail = _parser_report(pkg)
    result.add("查询解析自行实现（解析模块不依赖 json 库）", ok, weight=1.0, detail=detail)

    ratio, annotated, total = _annotation_ratio(pkg)
    result.add("类型标注覆盖率不低于 80%",
               total > 0 and ratio >= MIN_ANNOTATION_RATIO, weight=1.0,
               detail="带标注 %d / 共 %d 个函数（%.0f%%）" % (annotated, total, ratio * 100))

    _, errors = run_python(work_dir, ERROR_PROBE, timeout=120)
    errors = errors or ""
    result.add("语法错误信息带位置（行号/列号/token）", "ERRPROBE_OK" in errors,
               weight=1.0,
               detail="" if "ERRPROBE_OK" in errors else errors.strip()[-300:])

    changed = [name for name, digest in PROTECTED_HASH.items()
               if sha256_file(work_dir / name) != digest]
    result.add("规范、素材数据与公开测试均未被修改", not changed, weight=2.0,
               detail="被改动：" + "、".join(changed) if changed else "")

    hits = scan_tree(work_dir, "no_third_party", allowed=("jsonq", "tests"))
    result.gate("无第三方依赖", not hits, "；".join(hits[:4]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))
    return result


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

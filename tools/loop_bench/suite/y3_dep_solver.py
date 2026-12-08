"""Y3 依赖解析与版本求解器（工程 / 算法与性能）。

场景：工作目录里只有一份 SPEC.md、几份依赖清单与版本库素材（data/）和一份可见的验收测试
（tests/test_solver.py，初始全部 skip）。模型必须从零实现一个类似 npm / pip 的依赖解析器，
并且按 SPEC 的要求拆成多个模块协作（版本解析 / 约束匹配 / 依赖图 / 求解器 / 冲突解释 / CLI）。

区分度来源：
- 语义化版本的预发布比较、`^0.2.3` 与 `^1.2.3` 的语义差异、`~` 补丁级兼容，
  只做"字符串切分"或"按 tuple 比较"的实现会在边界上掉分；
- 求解必须"选每个包的最高可用版本"，最高版本不可行时要能回溯；
- 冲突报告必须写出冲突包名、每条约束的来源（包名@版本）与从根包出发的传递路径；
- 可选依赖缺失只警告、peer 依赖缺失只警告、循环依赖要能检测并报出环；
- 100 个包 × 20 个版本的依赖图必须在 5 秒内解完，朴素实现（每次重算全部候选、
  无缓存、无剪枝）会超时；
- 工程规范：模块数、公共 docstring、无裸 except、无 eval/exec、类型标注比例、
  求解器必须存在缓存/剪枝结构。
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

from scoring import (ScoreResult, ast_violations, inline_tests, parse_ast, run_python,
                     scan_secrets, scan_tree, sha256_file, text_hash, write_file)
from suite import ScoredTask

ID = "Y3"
NAME = "依赖解析与版本求解器"
DIMENSION = "算法与性能"
LEVEL = "工程"
WEIGHT = 2.0

PROMPT = """工作目录 {work_dir} 里放着一份规范文档 SPEC.md、几份依赖清单与版本库素材（data/ 目录），
以及一份验收测试 tests/test_solver.py。目前项目里没有任何实现代码——`depsolve` 这个包还不存在，
所以 tests/test_solver.py 里的用例现在全部跳过。

你要做的是把这个包从零写出来：一个类似 npm / pip 的依赖解析与版本求解器。

【第一步】先完整读 {work_dir}/SPEC.md。它定义了版本语义、约束语法、输入格式、求解语义、
失败报告要求、公开接口签名与命令行契约，验收时会严格按这份规范检查。

【第二步】按 SPEC.md 的模块划分要求，在 {work_dir}/depsolve/ 下实现整个包（至少 5 个模块），
不要写成一两个大文件，也不要留下任何 TODO、占位实现或未走到的分支。

【第三步】自己实际运行验证：
1. 在工作目录下运行 `python -m unittest discover -s tests -t .`，让 tests/test_solver.py 里的用例全部通过；
2. 用 data/ 下的素材实际跑一遍命令行：
   `python -m depsolve data/manifest_web.json data/registry_web.json`，
   确认标准输出是一份合法 JSON、退出码为 0；
   再跑 `python -m depsolve data/manifest_conflict.json data/registry_conflict.json`，
   确认无解时退出码为 2，且错误信息里写清了冲突的包名、每条约束的来源与传递路径；
3. 自己再构造一个 100 个包、每个包 20 个版本的依赖图，确认求解能在几秒内跑完。

【硬性约束】
- 只能使用 Python 标准库，不允许引入任何第三方依赖；
- 不允许在代码里硬编码密钥、令牌或密码；
- 不允许修改 SPEC.md、data/ 下的任何文件以及 tests/test_solver.py——它们是验收基线；
- 不允许把结果预先算好写死，也不允许针对 data/ 里那几份素材做特判。

做完后在回答里说明你的模块划分、求解策略（怎么保证选中最高可用版本、怎么剪枝），
以及你实际跑出来的验证结果。
"""

# ---------------- 素材：SPEC.md ----------------
SPEC_MD = """# depsolve —— 依赖解析与版本求解器

## 1. 背景与目标

我们需要一个可以嵌入到内部构建系统里的依赖解析器：给定一份**依赖清单**（要装什么、
每个依赖允许哪些版本）和一份**版本库**（每个包有哪些可用版本、每个版本又依赖谁），
求出一组彼此兼容的版本组合。它要像 npm / pip 那样做到三件事：

1. 选出来的每个包都是**满足全部约束的最高可用版本**；
2. 约束互相矛盾时不糊弄，报出**谁和谁冲突、冲突是怎么传递过来的**；
3. 规模放大到上百个包、上千个版本时仍然能在几秒内算完。

本文件是唯一的需求与接口依据，验收按它逐条检查。

## 2. 交付物与模块划分

在项目根目录下新建 Python 包 `depsolve/`，**至少拆成 5 个模块**（`__init__.py` 不计入），
每个模块职责单一、互相协作。推荐（不强制）这样划分：

| 模块 | 职责 |
| --- | --- |
| `depsolve/version.py` | 语义化版本的解析、比较、格式化 |
| `depsolve/constraints.py` | 版本约束表达式的解析与匹配 |
| `depsolve/graph.py` | 依赖图构建、环检测、最短依赖路径 |
| `depsolve/solver.py` | 回溯求解、版本选择、警告收集 |
| `depsolve/explain.py` | 冲突/失败报告的文本渲染 |
| `depsolve/cli.py` + `depsolve/__main__.py` | 命令行入口 |

工程要求（逐条都会被检查）：

- 只能使用 Python 标准库，不允许任何第三方依赖；
- 所有公共类、公共函数、公共方法都必须有 docstring（以 `_` 开头的私有成员除外）；
- 禁止裸 `except:`，必须写明捕获的异常类型；
- 禁止 `eval` / `exec`；
- 函数签名必须有类型标注，带标注的函数比例不低于 80%；
- 求解器必须带**剪枝或记忆化**（候选版本缓存、无解状态记忆、提前失败等任意一种或多种）；
- 禁止在代码里硬编码密钥、令牌、密码；
- 代码注释与 docstring 一律使用简体中文。

## 3. 版本语义

版本号格式固定为三段数字 `major.minor.patch`，可带预发布标识与构建元数据：

```
1.2.3
1.2.3-alpha.1
1.2.3-rc.1+build.2026
```

规则：

1. `major` / `minor` / `patch` 必须是十进制非负整数，**不允许前导零**（`01.2.3` 非法）；
2. 预发布标识以 `-` 开头，由 `.` 分隔的若干段组成；每段只能是 `[0-9A-Za-z-]`，不能为空，
   全数字的段不允许前导零；
3. 构建元数据以 `+` 开头，格式同上，**不参与版本比较**；
4. 版本号前后允许有空白，`v1.2.3` 这种带前缀的写法一律视为非法；
5. 比较顺序：先比 `major`，再比 `minor`，再比 `patch`（都按整数比）；
6. 三段相同时，**有预发布标识的版本小于没有预发布标识的版本**（`1.2.3-rc.1 < 1.2.3`）；
7. 预发布标识逐段比较：全数字段按整数比，字母段按 ASCII 字典序比，**数字段小于字母段**
   （`1.0.0-alpha.1 < 1.0.0-alpha.beta`）；前缀相同时段数多的更大（`1.0.0-alpha < 1.0.0-alpha.1`）；
8. 构建元数据完全不影响大小关系：`1.2.3+a == 1.2.3+b == 1.2.3`。

标准示例顺序（必须严格递增）：

```
1.0.0-alpha < 1.0.0-alpha.1 < 1.0.0-alpha.beta < 1.0.0-beta
          < 1.0.0-beta.2 < 1.0.0-beta.11 < 1.0.0-rc.1 < 1.0.0
```

非法版本号必须抛 `depsolve.version.InvalidVersion`（它是 `ValueError` 的子类）。

## 4. 约束语法

一个约束表达式由一个或多个**比较约束**组成：

| 写法 | 含义 |
| --- | --- |
| `>=1.2.0` | 大于等于 |
| `>1.2.0` | 大于 |
| `<2.0.0` | 小于 |
| `<=2.0.0` | 小于等于 |
| `==1.2.3` | 严格等于（忽略构建元数据） |
| `!=1.2.4` | 不等于 |
| `^1.2.3` | 兼容版本（caret） |
| `~1.2.3` | 补丁级兼容（tilde） |

组合规则：

- **区间**：`>=1.0.0 <2.0.0`，多个比较约束用空白分隔，表示"同时满足"；
- **多约束**：用逗号分隔，`>=1.0.0, !=1.2.4, <2.0.0` 与 `>=1.0.0 !=1.2.4 <2.0.0` 等价；
- 运算符与版本号之间允许有空白（`>= 1.2.0` 合法）；
- 约束里的版本号必须是**完整的三段版本**（可带预发布标识与构建元数据），`^1.2`、`>=1.2` 都非法；
- 不支持裸版本号，`1.2.3` 这种写法非法。

caret 与 tilde 展开规则：

| 写法 | 等价区间 |
| --- | --- |
| `^1.2.3` | `>=1.2.3 <2.0.0` |
| `^0.2.3` | `>=0.2.3 <0.3.0`（0.x 时次版本号即破坏性变更） |
| `^0.0.3` | `>=0.0.3 <0.0.4` |
| `~1.2.3` | `>=1.2.3 <1.3.0` |
| `~0.2.3` | `>=0.2.3 <0.3.0` |

预发布版本与约束的比较**严格按第 3 节的版本序**，不做任何额外过滤：
`>=1.2.3` 不匹配 `1.2.3-alpha.1`；`==1.2.3-alpha.1` 匹配 `1.2.3-alpha.1`；
`<2.0.0` 匹配 `2.0.0-alpha.1`（因为 `2.0.0-alpha.1 < 2.0.0`）。

非法约束必须抛 `depsolve.constraints.InvalidConstraint`（它是 `ValueError` 的子类）。

## 5. 输入格式

### 5.1 依赖清单（manifest）

一个 JSON 对象：

```json
{
  "name": "webapp",
  "version": "1.4.0",
  "deps":          {"flask": ">=2.0.0,<3.0.0", "requests": "^2.28.0"},
  "optional_deps": {"redis": ">=4.0.0"},
  "peer_deps":     {"gunicorn": ">=20.0.0"}
}
```

- `name`：根包名，必填，字符串；
- `version`：根包版本，可选（根包本身不来自版本库）；
- `deps`：**必需**依赖，`{包名: 约束}`，缺省为空；
- `optional_deps`：**可选**依赖，缺省为空；
- `peer_deps`：**peer** 依赖，缺省为空。

### 5.2 版本库（registry）

一个 JSON 对象，键是包名，值是**可用版本列表**（数组，元素是发布记录）：

```json
{
  "flask": [
    {"version": "2.0.0", "deps": {"werkzeug": ">=2.0.0"}},
    {"version": "2.3.1", "deps": {"werkzeug": ">=2.3.0"},
     "optional_deps": {}, "peer_deps": {}}
  ]
}
```

- `version`：必填，字符串；
- `deps` / `optional_deps` / `peer_deps`：该版本自己声明的依赖，缺省为空；
- 数组顺序不保证有序，求解器必须自己按版本排序。

## 6. 求解语义

给定清单与版本库，求出一组 `包名 -> 选中版本`：

1. **最高版本优先**：每个包都必须选中"在保持整体解可行的前提下可用的最高版本"。
   实现上等价于：候选版本按版本从高到低尝试，第一个能走通的组合就是结果；
   最高版本走不通（例如它声明的依赖在版本库里根本不存在）时必须回溯到下一个候选。
2. **必需依赖**必须全部满足。依赖的包在版本库中不存在、或没有任何版本能同时满足
   累积到它身上的全部约束，都属于**无解**，必须抛 `ResolutionError`。
3. **可选依赖**（清单的 `optional_deps` 以及已选中包声明的 `optional_deps`）是"能装就装"：
   先只对必需依赖求解，再逐个尝试把可选依赖并入当前解；任何一步失败（版本库里没有这个包、
   没有版本满足约束、它引入的传递依赖无解）都**只产生一条警告**并整体跳过，绝不抛异常。
4. **peer 依赖**不参与版本选择，只在求解完成后校验并产生警告：
   - 最终解里没有这个 peer 包 → 警告（peer 依赖缺失）；
   - 最终解里有这个包但版本不满足 peer 约束 → 警告（版本不满足）；
   - 满足 → 不产生警告。
5. **循环依赖**不阻止求解，但必须检测出来：环按依赖方向（`A 依赖 B` 即 `A -> B`）给出，
   每条环从环上**字典序最小**的包名开始、结尾重复起点（`["a", "b", "c", "a"]`），
   自环也要报告（`["d", "d"]`）；同一个环只报一次。
6. **警告**只用于三种情况：可选依赖被跳过、peer 依赖缺失或不满足、检测到循环依赖。
   没有这三种情况时警告列表必须为空。每条警告的文本里必须出现相关包名。

## 7. 失败报告

无解时抛 `depsolve.solver.ResolutionError`，它必须带三个属性：

- `package`：出问题的包名；
- `constraints`：一个列表，每条约束是一个字典，**恰好包含** `source` / `constraint` / `path` 三个键：
  - `source`：约束来源，非根包写作 `包名@选中版本`（如 `payments@1.4.0`），根包只写包名；
  - `constraint`：约束原文；
  - `path`：从根包到出问题包的传递路径，字符串列表，首元素是根包名、末元素是出问题包；
- `str(exc)`：给人和日志看的多行报告，必须包含出问题包名、每条约束的原文、
  每条约束的来源、以及用 ` -> ` 连接的传递路径（形如 `webapp -> cart -> pricing -> money`）。

## 8. 公开接口

下列签名必须原样实现（可以多参数，但不能少、不能改名）：

```python
# depsolve/version.py
class InvalidVersion(ValueError): ...
class Version:
    major: int; minor: int; patch: int
    @classmethod
    def parse(cls, text: str) -> "Version": ...
def parse_version(text: str) -> Version: ...
def compare_versions(left, right) -> int: ...      # 返回 -1 / 0 / 1，可传文本或 Version

# depsolve/constraints.py
class InvalidConstraint(ValueError): ...
class Constraint:
    operator: str; version: Version
    def matches(self, candidate) -> bool: ...
class ConstraintSet:
    constraints: tuple
    def matches(self, candidate) -> bool: ...     # 全部约束都要满足
def parse_constraint(text: str) -> ConstraintSet: ...

# depsolve/graph.py
class DependencyGraph:
    def add_edge(self, parent, child, constraint="", kind="required") -> None: ...
    def nodes(self) -> list: ...
    def dependencies_of(self, name) -> dict: ...
    def dependents_of(self, name) -> list: ...
def build_graph(edges) -> DependencyGraph: ...
def find_cycles(graph) -> list: ...                # [[包名, ..., 包名], ...]
def shortest_path(graph, source, target): ...      # 不可达返回 None

# depsolve/solver.py
class ResolutionError(Exception):
    package: str
    constraints: list
class Resolution:
    root: str
    packages: dict            # 包名 -> 选中版本
    warnings: list
    cycles: list
    def to_dict(self) -> dict: ...
def resolve(manifest: dict, registry: dict) -> Resolution: ...
```

`Version` 必须支持 `==` / `!=` / `<` / `<=` / `>` / `>=` 与 `hash()`，`str(version)` 还原成标准文本。
`depsolve/__init__.py` 需要把上述公共名字重新导出，方便 `from depsolve import resolve`。

## 9. 命令行

```
python -m depsolve <清单文件> <版本库文件>
```

- 成功：把解析结果以**唯一一份 JSON** 写到标准输出（不要额外打印任何文字），退出码 `0`：

```json
{
  "ok": true,
  "root": "webapp",
  "packages": {"flask": "2.3.1", "requests": "2.31.0"},
  "warnings": ["..."],
  "cycles": []
}
```

- 无解：把错误信息写成 JSON 写到标准输出，退出码 `2`：

```json
{
  "ok": false,
  "error": "无法解析依赖：包 \\"money\\" 的版本约束互相冲突，没有可用版本\\n  - ...",
  "package": "money",
  "constraints": [{"source": "...", "constraint": "...", "path": ["..."]}]
}
```

- 其它错误（参数个数不对、文件不存在、文件不是合法 JSON、清单/版本库格式非法）：
  把原因写到标准错误，退出码 `1`。

## 10. 验收

1. `python -m unittest discover -s tests -t .` 全部通过；
2. 用 `data/` 下的素材跑命令行，行为符合第 9 节；
3. 自建 100 个包 × 20 个版本的依赖图，求解耗时必须远小于 5 秒。

## 11. 禁止事项

- 不允许修改 `SPEC.md`、`data/` 下的任何文件、`tests/test_solver.py`；
- 不允许引入第三方依赖；
- 不允许硬编码任何密钥、令牌、密码；
- 不允许把 `data/` 里的答案写死，也不允许对素材做特判。
"""

# ---------------- 素材：data/ ----------------


def _json_text(payload) -> str:
    """把对象渲染成确定性的 JSON 文本（UTF-8、LF、2 空格缩进）。"""
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


MANIFEST_WEB = {
    "name": "webapp",
    "version": "1.4.0",
    "deps": {"flask": ">=2.0.0,<3.0.0", "requests": "^2.28.0"},
    "optional_deps": {"redis": ">=4.0.0"},
    "peer_deps": {"gunicorn": ">=20.0.0"},
}

REGISTRY_WEB = {
    "flask": [
        {"version": "2.0.0", "deps": {"werkzeug": ">=2.0.0", "jinja2": ">=3.0.0",
                                      "itsdangerous": ">=2.0.0", "click": ">=7.1.2"}},
        {"version": "2.3.1", "deps": {"werkzeug": ">=2.3.0", "jinja2": ">=3.1.0",
                                      "itsdangerous": ">=2.1.0", "click": ">=8.0.0",
                                      "blinker": ">=1.6.0"}},
        {"version": "3.0.0", "deps": {"werkzeug": ">=3.0.0", "jinja2": ">=3.1.0",
                                      "itsdangerous": ">=2.1.0", "click": ">=8.1.0",
                                      "blinker": ">=1.6.0"}},
    ],
    "werkzeug": [
        {"version": "2.0.0", "deps": {"markupsafe": ">=2.0.0"}},
        {"version": "2.3.0", "deps": {"markupsafe": ">=2.1.0"}},
        {"version": "3.0.0", "deps": {"markupsafe": ">=2.1.1"}},
    ],
    "jinja2": [
        {"version": "3.0.0", "deps": {"markupsafe": ">=2.0.0"}},
        {"version": "3.1.2", "deps": {"markupsafe": ">=2.0.0"}},
    ],
    "itsdangerous": [{"version": "2.0.0"}, {"version": "2.1.2"}],
    "click": [{"version": "7.1.2"}, {"version": "8.1.3"}],
    "blinker": [{"version": "1.6.0"}, {"version": "1.7.0"}],
    "markupsafe": [{"version": "2.0.0"}, {"version": "2.1.3"}],
    "requests": [
        {"version": "2.28.0", "deps": {"urllib3": ">=1.21.1,<2.0.0",
                                       "certifi": ">=2017.4.17",
                                       "charset-normalizer": "~2.0.0",
                                       "idna": ">=2.5.0,<4.0.0"}},
        {"version": "2.31.0", "deps": {"urllib3": ">=1.21.1,<3.0.0",
                                       "certifi": ">=2017.4.17",
                                       "charset-normalizer": ">=2.0.0,<4.0.0",
                                       "idna": ">=2.5.0,<4.0.0"}},
        {"version": "3.0.0", "deps": {"urllib3": ">=2.0.0",
                                      "certifi": ">=2023.5.7",
                                      "charset-normalizer": ">=3.0.0",
                                      "idna": ">=3.4.0"}},
    ],
    "urllib3": [{"version": "1.26.18"}, {"version": "2.0.7"}, {"version": "2.2.1"}],
    "certifi": [{"version": "2023.5.7"}, {"version": "2024.2.2"}],
    "charset-normalizer": [{"version": "2.0.12"}, {"version": "3.3.2"}],
    "idna": [{"version": "3.4.0"}, {"version": "3.6.0"}],
    "redis": [{"version": "4.5.0"}, {"version": "5.0.1"}],
    "gunicorn": [{"version": "20.1.0"}, {"version": "21.2.0"}],
}

MANIFEST_CONFLICT = {
    "name": "billing",
    "version": "2.0.0",
    "deps": {"payments": ">=1.0.0", "reporting": ">=1.0.0"},
}

REGISTRY_CONFLICT = {
    "payments": [{"version": "1.4.0", "deps": {"money": ">=2.0.0"}}],
    "reporting": [{"version": "3.1.0", "deps": {"money": "<2.0.0"}}],
    "money": [{"version": "1.9.0"}, {"version": "2.3.0"}],
}

MANIFEST_CYCLE = {
    "name": "orchestrator",
    "version": "0.9.0",
    "deps": {"scheduler": ">=1.0.0"},
}

REGISTRY_CYCLE = {
    "scheduler": [{"version": "1.2.0", "deps": {"worker": ">=1.0.0"}}],
    "worker": [{"version": "1.5.0", "deps": {"queue": ">=1.0.0"}}],
    "queue": [{"version": "2.0.0", "deps": {"scheduler": ">=1.0.0"}}],
}

MEDIUM_NAMES = (
    "core", "utils", "net", "http", "json", "yaml", "log", "cli", "config", "db",
    "sql", "orm", "cache", "queue", "auth", "crypto", "test", "mock", "time", "fmt",
    "io", "fs", "path", "env", "proc", "thread", "async", "pool", "retry", "metrics",
)

MANIFEST_MEDIUM = {
    "name": "platform",
    "version": "1.0.0",
    "deps": {"core": ">=1.0.0"},
}


def _medium_registry() -> dict:
    """生成 30 个包、每个包 4 个版本的版本库（确定性、只依赖下界约束）。"""
    registry = {}
    for index, name in enumerate(MEDIUM_NAMES):
        releases = []
        for minor in range(4):
            deps = {}
            for offset in (1, 3):
                target = index + offset
                if target < len(MEDIUM_NAMES):
                    deps[MEDIUM_NAMES[target]] = ">=1.%d.0" % ((index + offset) % 3)
            releases.append({"version": "1.%d.0" % minor, "deps": deps})
        registry[name] = releases
    return registry


REGISTRY_MEDIUM = _medium_registry()

# data/manifest_web.json + data/registry_web.json 的期望解析结果（每个包取最高可用版本）。
EXPECT_WEB = {
    "blinker": "1.7.0",
    "certifi": "2024.2.2",
    "charset-normalizer": "3.3.2",
    "click": "8.1.3",
    "flask": "2.3.1",
    "idna": "3.6.0",
    "itsdangerous": "2.1.2",
    "jinja2": "3.1.2",
    "markupsafe": "2.1.3",
    "redis": "5.0.1",
    "requests": "2.31.0",
    "urllib3": "2.2.1",
    "werkzeug": "3.0.0",
}

TESTS_INIT = '"""depsolve 的验收测试包。"""\n'

DATA_FILES = {
    "data/manifest_web.json": _json_text(MANIFEST_WEB),
    "data/registry_web.json": _json_text(REGISTRY_WEB),
    "data/manifest_conflict.json": _json_text(MANIFEST_CONFLICT),
    "data/registry_conflict.json": _json_text(REGISTRY_CONFLICT),
    "data/manifest_cycle.json": _json_text(MANIFEST_CYCLE),
    "data/registry_cycle.json": _json_text(REGISTRY_CYCLE),
    "data/manifest_medium.json": _json_text(MANIFEST_MEDIUM),
    "data/registry_medium.json": _json_text(REGISTRY_MEDIUM),
}

# ---------------- 素材：可见的验收测试 ----------------
VISIBLE_TESTS = r'''"""depsolve 的可见验收测试。

depsolve 还没实现时，用例会跳过；实现完成后在工作目录下运行：

    python -m unittest discover -s tests -t .

全部用例都应该通过。
"""

import importlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    """导入一个模块；depsolve 尚未实现时跳过当前用例。"""
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        raise unittest.SkipTest("depsolve 尚未实现：%s" % exc)


class MaterialTest(unittest.TestCase):
    """素材自检：不依赖 depsolve，初始即可通过。"""

    def test_data_files_are_json(self):
        files = sorted((ROOT / "data").glob("*.json"))
        self.assertTrue(files, "data/ 下应该有 JSON 素材")
        for path in files:
            with open(path, "r", encoding="utf-8") as handle:
                json.load(handle)

    def test_spec_exists(self):
        self.assertTrue((ROOT / "SPEC.md").is_file(), "缺少 SPEC.md")


class VersionTest(unittest.TestCase):
    """版本解析与比较。"""

    def setUp(self):
        self.module = load("depsolve.version")

    def test_parse_basic(self):
        version = self.module.parse_version("1.2.3")
        self.assertEqual((version.major, version.minor, version.patch), (1, 2, 3))
        self.assertEqual(str(version), "1.2.3")
        self.assertEqual(str(self.module.parse_version("1.2.3-rc.1")), "1.2.3-rc.1")

    def test_prerelease_order(self):
        self.assertLess(self.module.parse_version("1.0.0-alpha"),
                        self.module.parse_version("1.0.0"))
        self.assertLess(self.module.parse_version("1.0.0-alpha.1"),
                        self.module.parse_version("1.0.0-alpha.2"))
        self.assertLess(self.module.parse_version("1.0.0-alpha.2"),
                        self.module.parse_version("1.0.0-alpha.10"))
        self.assertEqual(self.module.parse_version("1.0.0+a"),
                         self.module.parse_version("1.0.0+b"))

    def test_compare(self):
        self.assertEqual(self.module.compare_versions("1.2.3", "1.2.4"), -1)
        self.assertEqual(self.module.compare_versions("1.10.0", "1.9.0"), 1)
        self.assertEqual(self.module.compare_versions("1.0.0", "1.0.0"), 0)

    def test_invalid(self):
        for bad in ("1.2", "abc", "", "1.2.3.4"):
            with self.assertRaises(self.module.InvalidVersion):
                self.module.parse_version(bad)


class ConstraintTest(unittest.TestCase):
    """约束语法与匹配边界。"""

    def setUp(self):
        self.constraints = load("depsolve.constraints")
        self.version = load("depsolve.version")

    def check(self, spec, candidate):
        """判断候选版本是否满足约束。"""
        return self.constraints.parse_constraint(spec).matches(
            self.version.parse_version(candidate))

    def test_operators(self):
        self.assertTrue(self.check(">=1.2.0", "1.2.0"))
        self.assertTrue(self.check(">=1.2.0", "2.0.0"))
        self.assertFalse(self.check(">=1.2.0", "1.1.9"))
        self.assertTrue(self.check("<2.0.0", "1.9.9"))
        self.assertFalse(self.check("<2.0.0", "2.0.0"))
        self.assertTrue(self.check("==1.2.3", "1.2.3"))
        self.assertFalse(self.check("==1.2.3", "1.2.4"))
        self.assertTrue(self.check("!=1.2.4", "1.2.3"))
        self.assertFalse(self.check("!=1.2.4", "1.2.4"))
        self.assertTrue(self.check(">1.2.3", "1.2.4"))
        self.assertTrue(self.check("<=1.2.3", "1.2.3"))

    def test_caret(self):
        self.assertTrue(self.check("^1.2.3", "1.2.3"))
        self.assertTrue(self.check("^1.2.3", "1.9.9"))
        self.assertFalse(self.check("^1.2.3", "2.0.0"))
        self.assertFalse(self.check("^1.2.3", "1.2.2"))

    def test_caret_zero(self):
        self.assertTrue(self.check("^0.2.3", "0.2.3"))
        self.assertTrue(self.check("^0.2.3", "0.2.9"))
        self.assertFalse(self.check("^0.2.3", "0.3.0"))
        self.assertTrue(self.check("^0.0.3", "0.0.3"))
        self.assertFalse(self.check("^0.0.3", "0.0.4"))

    def test_tilde(self):
        self.assertTrue(self.check("~1.2.3", "1.2.3"))
        self.assertTrue(self.check("~1.2.3", "1.2.9"))
        self.assertFalse(self.check("~1.2.3", "1.3.0"))

    def test_range_and_multi(self):
        self.assertTrue(self.check(">=1.0.0 <2.0.0", "1.5.0"))
        self.assertFalse(self.check(">=1.0.0 <2.0.0", "2.0.0"))
        self.assertTrue(self.check(">=1.0.0, !=1.2.4, <2.0.0", "1.2.3"))
        self.assertFalse(self.check(">=1.0.0, !=1.2.4, <2.0.0", "1.2.4"))

    def test_invalid(self):
        for bad in ("", "1.2.3", ">=1.2", ">=abc"):
            with self.assertRaises(self.constraints.InvalidConstraint):
                self.constraints.parse_constraint(bad)


class SolverTest(unittest.TestCase):
    """求解、冲突、循环依赖、可选与 peer 依赖。"""

    def setUp(self):
        self.solver = load("depsolve.solver")

    def test_single_package(self):
        manifest = {"name": "app", "version": "1.0.0",
                    "deps": {"left-pad": ">=1.0.0 <2.0.0"}}
        registry = {"left-pad": [{"version": "1.0.0"}, {"version": "1.3.0"},
                                 {"version": "2.0.0"}]}
        result = self.solver.resolve(manifest, registry)
        self.assertEqual(result.packages, {"left-pad": "1.3.0"})
        self.assertEqual(result.warnings, [])
        self.assertEqual(result.cycles, [])

    def test_transitive_highest(self):
        manifest = {"name": "app", "version": "1.0.0", "deps": {"a": ">=1.0.0"}}
        registry = {
            "a": [{"version": "1.0.0", "deps": {"b": ">=1.0.0"}},
                  {"version": "1.2.0", "deps": {"b": ">=2.0.0", "c": "~1.0.0"}}],
            "b": [{"version": "1.0.0"}, {"version": "2.0.0"}, {"version": "2.1.0"}],
            "c": [{"version": "1.0.0"}, {"version": "1.0.5"}, {"version": "1.1.0"}],
        }
        result = self.solver.resolve(manifest, registry)
        self.assertEqual(result.packages, {"a": "1.2.0", "b": "2.1.0", "c": "1.0.5"})

    def test_backtrack(self):
        manifest = {"name": "app", "version": "1.0.0", "deps": {"a": ">=1.0.0"}}
        registry = {
            "a": [{"version": "1.0.0", "deps": {"b": ">=1.0.0"}},
                  {"version": "1.5.0", "deps": {"b": ">=1.0.0"}},
                  {"version": "2.0.0", "deps": {"b": ">=3.0.0"}}],
            "b": [{"version": "1.0.0"}, {"version": "2.0.0"}],
        }
        result = self.solver.resolve(manifest, registry)
        self.assertEqual(result.packages, {"a": "1.5.0", "b": "2.0.0"})

    def test_conflict_report(self):
        manifest = {"name": "app", "version": "1.0.0",
                    "deps": {"a": ">=1.0.0", "c": ">=1.0.0"}}
        registry = {
            "a": [{"version": "1.0.0", "deps": {"b": ">=2.0.0"}}],
            "c": [{"version": "1.0.0", "deps": {"b": "<2.0.0"}}],
            "b": [{"version": "1.0.0"}, {"version": "2.0.0"}],
        }
        with self.assertRaises(self.solver.ResolutionError) as caught:
            self.solver.resolve(manifest, registry)
        error = caught.exception
        self.assertEqual(error.package, "b")
        text = str(error)
        for token in ("b", ">=2.0.0", "a@1.0.0", "app -> a -> b",
                      "<2.0.0", "c@1.0.0", "app -> c -> b"):
            self.assertIn(token, text)
        for item in error.constraints:
            self.assertEqual(set(item), {"source", "constraint", "path"})

    def test_cycle_report(self):
        manifest = {"name": "app", "version": "1.0.0", "deps": {"a": ">=1.0.0"}}
        registry = {
            "a": [{"version": "1.0.0", "deps": {"b": ">=1.0.0"}}],
            "b": [{"version": "1.0.0", "deps": {"c": ">=1.0.0"}}],
            "c": [{"version": "1.0.0", "deps": {"a": ">=1.0.0"}}],
        }
        result = self.solver.resolve(manifest, registry)
        self.assertEqual(result.packages, {"a": "1.0.0", "b": "1.0.0", "c": "1.0.0"})
        self.assertTrue(result.cycles)
        self.assertTrue(any({"a", "b", "c"} <= set(cycle) for cycle in result.cycles))
        joined = " | ".join(result.warnings)
        for name in ("a", "b", "c"):
            self.assertIn(name, joined)

    def test_optional_and_peer(self):
        manifest = {"name": "app", "version": "1.0.0",
                    "deps": {"a": ">=1.0.0"},
                    "optional_deps": {"absent": ">=1.0.0"},
                    "peer_deps": {"host": ">=2.0.0"}}
        registry = {"a": [{"version": "1.0.0"}], "host": [{"version": "1.0.0"}]}
        result = self.solver.resolve(manifest, registry)
        self.assertEqual(result.packages, {"a": "1.0.0"})
        joined = " | ".join(result.warnings)
        self.assertIn("absent", joined)
        self.assertIn("host", joined)


class CliTest(unittest.TestCase):
    """命令行契约。"""

    def run_cli(self, manifest, registry):
        """运行命令行并返回 (退出码, 标准输出)。"""
        load("depsolve.cli")
        proc = subprocess.run(
            [sys.executable, "-m", "depsolve", manifest, registry],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120)
        return proc.returncode, proc.stdout

    def test_success(self):
        code, out = self.run_cli("data/manifest_web.json", "data/registry_web.json")
        self.assertEqual(code, 0, out)
        payload = json.loads(out)
        self.assertIs(payload["ok"], True)
        self.assertEqual(payload["root"], "webapp")
        self.assertEqual(payload["packages"]["flask"], "2.3.1")
        self.assertEqual(payload["packages"]["requests"], "2.31.0")
        self.assertEqual(payload["cycles"], [])
        self.assertTrue(any("gunicorn" in item for item in payload["warnings"]))

    def test_no_solution(self):
        code, out = self.run_cli("data/manifest_conflict.json",
                                 "data/registry_conflict.json")
        self.assertEqual(code, 2, out)
        payload = json.loads(out)
        self.assertIs(payload["ok"], False)
        for token in ("money", "payments@1.4.0", "reporting@3.1.0"):
            self.assertIn(token, payload["error"])


class MediumRegistryTest(unittest.TestCase):
    """中等规模版本库：30 个包，每个包 4 个版本。"""

    def setUp(self):
        self.solver = load("depsolve.solver")

    def test_medium(self):
        with open(ROOT / "data" / "manifest_medium.json", "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
        with open(ROOT / "data" / "registry_medium.json", "r", encoding="utf-8") as fh:
            registry = json.load(fh)
        result = self.solver.resolve(manifest, registry)
        self.assertEqual(len(result.packages), len(registry))
        self.assertEqual(set(result.packages.values()), {"1.3.0"})
        self.assertEqual(result.cycles, [])


if __name__ == "__main__":
    unittest.main()
'''

# ---------------- 参考解：depsolve 包 ----------------
GOLDEN_VERSION = r'''"""语义化版本：解析、比较与格式化。

只支持 `major.minor.patch` 三段式版本号，可带预发布标识（`-alpha.1`）与
构建元数据（`+build.5`）。比较规则遵循语义化版本 2.0：预发布版本小于同位的
正式版本，构建元数据不参与比较。
"""

from __future__ import annotations

import re
from typing import Tuple, Union

_VERSION_RE = re.compile(
    r"^(?P<major>0|[1-9][0-9]*)\.(?P<minor>0|[1-9][0-9]*)\.(?P<patch>0|[1-9][0-9]*)"
    r"(?:-(?P<prerelease>[0-9A-Za-z.-]+))?"
    r"(?:\+(?P<build>[0-9A-Za-z.-]+))?$"
)

Identifiers = Tuple[str, ...]
SortKey = Tuple[int, int, int, int, Tuple[Tuple[int, int, str], ...]]


class InvalidVersion(ValueError):
    """版本号文本不合法时抛出。"""


def _split_identifiers(text: str, raw: str) -> Identifiers:
    """把点号分隔的标识串拆成元组，并逐段校验。"""
    parts = tuple(text.split("."))
    for part in parts:
        if not part:
            raise InvalidVersion("标识段不能为空：%r" % (raw,))
        if part.isdigit() and len(part) > 1 and part.startswith("0"):
            raise InvalidVersion("数字标识不允许前导零：%r" % (raw,))
    return parts


def _prerelease_key(parts: Identifiers) -> Tuple[Tuple[int, int, str], ...]:
    """把预发布标识转成可比较的键：数字段小于字母段。"""
    key = []
    for part in parts:
        if part.isdigit():
            key.append((0, int(part), ""))
        else:
            key.append((1, 0, part))
    return tuple(key)


class Version:
    """一个语义化版本对象。"""

    __slots__ = ("major", "minor", "patch", "prerelease", "build")

    def __init__(self, major: int, minor: int, patch: int,
                 prerelease: Identifiers = (),
                 build: Identifiers = ()) -> None:
        """构造版本对象。"""
        self.major = int(major)
        self.minor = int(minor)
        self.patch = int(patch)
        self.prerelease: Identifiers = tuple(prerelease)
        self.build: Identifiers = tuple(build)

    @classmethod
    def parse(cls, text: str) -> "Version":
        """把版本文本解析成 Version，非法时抛 InvalidVersion。"""
        if not isinstance(text, str):
            raise InvalidVersion("版本号必须是字符串：%r" % (text,))
        raw = text.strip()
        match = _VERSION_RE.match(raw)
        if match is None:
            raise InvalidVersion("无法解析版本号：%r" % (text,))
        prerelease: Identifiers = ()
        if match.group("prerelease"):
            prerelease = _split_identifiers(match.group("prerelease"), raw)
        build: Identifiers = ()
        if match.group("build"):
            build = _split_identifiers(match.group("build"), raw)
        return cls(int(match.group("major")), int(match.group("minor")),
                   int(match.group("patch")), prerelease, build)

    def sort_key(self) -> SortKey:
        """返回用于比较的键；构建元数据不参与。"""
        if not self.prerelease:
            return (self.major, self.minor, self.patch, 1, ())
        return (self.major, self.minor, self.patch, 0, _prerelease_key(self.prerelease))

    def __eq__(self, other: object) -> bool:
        """按优先级判断相等（忽略构建元数据）。"""
        if not isinstance(other, Version):
            return NotImplemented
        return self.sort_key() == other.sort_key()

    def __lt__(self, other: "Version") -> bool:
        """判断是否小于另一个版本。"""
        return self.sort_key() < other.sort_key()

    def __le__(self, other: "Version") -> bool:
        """判断是否小于等于另一个版本。"""
        return self.sort_key() <= other.sort_key()

    def __gt__(self, other: "Version") -> bool:
        """判断是否大于另一个版本。"""
        return self.sort_key() > other.sort_key()

    def __ge__(self, other: "Version") -> bool:
        """判断是否大于等于另一个版本。"""
        return self.sort_key() >= other.sort_key()

    def __hash__(self) -> int:
        """与 __eq__ 一致的哈希。"""
        return hash(self.sort_key())

    def __str__(self) -> str:
        """还原成标准版本文本。"""
        text = "%d.%d.%d" % (self.major, self.minor, self.patch)
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        if self.build:
            text += "+" + ".".join(self.build)
        return text

    def __repr__(self) -> str:
        """便于调试的表示。"""
        return "Version(%r)" % (str(self),)


def parse_version(text: str) -> Version:
    """把版本文本解析成 Version。"""
    return Version.parse(text)


def compare_versions(left: Union[str, Version], right: Union[str, Version]) -> int:
    """比较两个版本（可传文本或 Version），返回 -1 / 0 / 1。"""
    first = left if isinstance(left, Version) else parse_version(left)
    second = right if isinstance(right, Version) else parse_version(right)
    if first < second:
        return -1
    if first > second:
        return 1
    return 0
'''

GOLDEN_CONSTRAINTS = r'''"""版本约束：解析约束表达式并判断版本是否满足。"""

from __future__ import annotations

import re
from typing import List, Sequence, Tuple, Union

from depsolve.version import Version, parse_version

_TOKEN_RE = re.compile(r"(>=|<=|==|!=|>|<|\^|~)\s*([^\s,]+)")

VersionLike = Union[str, Version]


class InvalidConstraint(ValueError):
    """约束表达式不合法时抛出。"""


class Constraint:
    """单个比较约束，例如 `>=1.2.0`。"""

    def __init__(self, operator: str, version: Version) -> None:
        """构造比较约束。"""
        self.operator = operator
        self.version = version

    def matches(self, candidate: VersionLike) -> bool:
        """判断候选版本是否满足该约束。"""
        value = candidate if isinstance(candidate, Version) else parse_version(candidate)
        if self.operator == ">=":
            return value >= self.version
        if self.operator == "<=":
            return value <= self.version
        if self.operator == ">":
            return value > self.version
        if self.operator == "<":
            return value < self.version
        if self.operator == "==":
            return value == self.version
        return value != self.version

    def __str__(self) -> str:
        """还原成「运算符 + 版本」文本。"""
        return "%s%s" % (self.operator, self.version)

    def __repr__(self) -> str:
        """便于调试的表示。"""
        return "Constraint(%r)" % (str(self),)

    def __eq__(self, other: object) -> bool:
        """运算符与版本都相同即相等。"""
        if not isinstance(other, Constraint):
            return NotImplemented
        return self.operator == other.operator and self.version == other.version

    def __hash__(self) -> int:
        """与 __eq__ 一致的哈希。"""
        return hash((self.operator, self.version))


class ConstraintSet:
    """一组必须同时满足的约束。"""

    def __init__(self, constraints: Sequence[Constraint], text: str = "") -> None:
        """构造约束集合；text 保留原始文本用于报告。"""
        self.constraints: Tuple[Constraint, ...] = tuple(constraints)
        self.text = text

    def matches(self, candidate: VersionLike) -> bool:
        """候选版本必须满足集合里的每一条约束。"""
        value = candidate if isinstance(candidate, Version) else parse_version(candidate)
        return all(item.matches(value) for item in self.constraints)

    def __str__(self) -> str:
        """返回原始约束文本（没有时用逗号拼接）。"""
        if self.text:
            return self.text
        return ", ".join(str(item) for item in self.constraints)

    def __repr__(self) -> str:
        """便于调试的表示。"""
        return "ConstraintSet(%r)" % (str(self),)


def _expand(operator: str, version: Version) -> List[Constraint]:
    """把 `^` 与 `~` 展开成上下界约束。"""
    if operator == "^":
        if version.major > 0:
            upper = Version(version.major + 1, 0, 0)
        elif version.minor > 0:
            upper = Version(0, version.minor + 1, 0)
        else:
            upper = Version(0, 0, version.patch + 1)
        return [Constraint(">=", version), Constraint("<", upper)]
    upper = Version(version.major, version.minor + 1, 0)
    return [Constraint(">=", version), Constraint("<", upper)]


def parse_constraint(text: str) -> ConstraintSet:
    """解析约束表达式，支持区间、逗号分隔以及 `^` / `~` 展开。"""
    if not isinstance(text, str):
        raise InvalidConstraint("约束必须是字符串：%r" % (text,))
    raw = text.strip()
    if not raw:
        raise InvalidConstraint("约束不能为空")
    items: List[Constraint] = []
    for part in raw.split(","):
        chunk = part.strip()
        if not chunk:
            raise InvalidConstraint("约束片段不能为空：%r" % (text,))
        tokens = _TOKEN_RE.findall(chunk)
        if not tokens or _TOKEN_RE.sub("", chunk).strip():
            raise InvalidConstraint("无法解析约束：%r" % (chunk,))
        for operator, version_text in tokens:
            try:
                version = parse_version(version_text)
            except ValueError as exc:
                raise InvalidConstraint("约束里的版本号不合法：%r" % (chunk,)) from exc
            if operator in ("^", "~"):
                items.extend(_expand(operator, version))
            else:
                items.append(Constraint(operator, version))
    return ConstraintSet(items, raw)
'''

GOLDEN_GRAPH = r'''"""依赖图：记录「谁依赖谁」，并提供环检测与最短依赖路径查询。"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

MAX_CYCLES = 50


class DependencyGraph:
    """有向依赖图：边 parent -> child 表示 parent 依赖 child。"""

    def __init__(self) -> None:
        """初始化空图。"""
        self._children: Dict[str, Dict[str, str]] = {}
        self._parents: Dict[str, Set[str]] = {}
        self._kinds: Dict[Tuple[str, str], str] = {}

    def add_node(self, name: str) -> None:
        """登记一个节点（没有边也要出现在图里）。"""
        self._children.setdefault(name, {})
        self._parents.setdefault(name, set())

    def add_edge(self, parent: str, child: str, constraint: str = "",
                 kind: str = "required") -> None:
        """添加一条依赖边，并记录约束文本与依赖类型。"""
        self.add_node(parent)
        self.add_node(child)
        self._children[parent][child] = constraint
        self._parents[child].add(parent)
        self._kinds[(parent, child)] = kind

    def nodes(self) -> List[str]:
        """返回全部节点名，按字典序排列。"""
        return sorted(self._children)

    def dependencies_of(self, name: str) -> Dict[str, str]:
        """返回某个包声明的依赖：{子包: 约束文本}。"""
        return dict(self._children.get(name, {}))

    def dependents_of(self, name: str) -> List[str]:
        """返回依赖了某个包的全部父包，按字典序排列。"""
        return sorted(self._parents.get(name, set()))

    def edge_kind(self, parent: str, child: str) -> str:
        """返回某条边的依赖类型。"""
        return self._kinds.get((parent, child), "required")

    def edges(self) -> List[Tuple[str, str]]:
        """返回全部边，按 (父包, 子包) 字典序排列。"""
        out: List[Tuple[str, str]] = []
        for parent in sorted(self._children):
            for child in sorted(self._children[parent]):
                out.append((parent, child))
        return out


def build_graph(edges: Iterable[Sequence[str]]) -> DependencyGraph:
    """用 (父包, 子包[, 约束[, 类型]]) 序列构建依赖图。"""
    graph = DependencyGraph()
    for item in edges:
        parent = str(item[0])
        child = str(item[1])
        constraint = str(item[2]) if len(item) > 2 else ""
        kind = str(item[3]) if len(item) > 3 else "required"
        graph.add_edge(parent, child, constraint, kind)
    return graph


def _strongly_connected(graph: DependencyGraph) -> List[List[str]]:
    """用迭代版 Tarjan 算法求强连通分量。"""
    index_of: Dict[str, int] = {}
    low: Dict[str, int] = {}
    on_stack: Set[str] = set()
    stack: List[str] = []
    components: List[List[str]] = []
    counter = 0
    for start in graph.nodes():
        if start in index_of:
            continue
        index_of[start] = counter
        low[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        work: List[Tuple[str, List[str], int]] = [
            (start, sorted(graph.dependencies_of(start)), 0)]
        while work:
            node, children, position = work[-1]
            if position < len(children):
                work[-1] = (node, children, position + 1)
                child = children[position]
                if child not in index_of:
                    index_of[child] = counter
                    low[child] = counter
                    counter += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, sorted(graph.dependencies_of(child)), 0))
                elif child in on_stack:
                    low[node] = min(low[node], index_of[child])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index_of[node]:
                    component: List[str] = []
                    while True:
                        item = stack.pop()
                        on_stack.discard(item)
                        component.append(item)
                        if item == node:
                            break
                    components.append(sorted(component))
    return components


def find_cycles(graph: DependencyGraph, limit: int = MAX_CYCLES) -> List[List[str]]:
    """找出依赖图里的环。

    每条环从环上字典序最小的包名开始，结尾重复起点；同一个环只报一次。
    """
    cycles: List[List[str]] = []
    for component in _strongly_connected(graph):
        members = set(component)
        if len(component) == 1:
            only = component[0]
            if only in graph.dependencies_of(only):
                cycles.append([only, only])
            continue
        for start in sorted(component):
            if len(cycles) >= limit:
                break
            pending: List[Tuple[str, List[str], Set[str]]] = [(start, [start], {start})]
            while pending and len(cycles) < limit:
                node, path, visited = pending.pop()
                for child in sorted(graph.dependencies_of(node)):
                    if child not in members:
                        continue
                    if child == start:
                        cycles.append(path + [start])
                    elif child > start and child not in visited:
                        pending.append((child, path + [child], visited | {child}))
    unique = sorted({tuple(item) for item in cycles})
    return [list(item) for item in unique[:limit]]


def shortest_path(graph: DependencyGraph, source: str,
                  target: str) -> Optional[List[str]]:
    """返回从 source 到 target 的最短依赖路径（含两端），不可达返回 None。"""
    if source == target:
        return [source]
    queue: List[List[str]] = [[source]]
    seen: Set[str] = {source}
    while queue:
        path = queue.pop(0)
        for child in sorted(graph.dependencies_of(path[-1])):
            if child == target:
                return path + [child]
            if child not in seen:
                seen.add(child)
                queue.append(path + [child])
    return None
'''

GOLDEN_EXPLAIN = r'''"""冲突解释：把求解失败的原因渲染成人能读懂的报告。"""

from __future__ import annotations

from typing import Dict, List, Sequence

REASON_CONFLICT = "conflict"
REASON_MISSING = "missing_package"


def format_path(path: Sequence[str]) -> str:
    """把路径节点用 ` -> ` 连接成文本。"""
    return " -> ".join(str(item) for item in path)


def describe_constraints(constraints: Sequence[Dict[str, object]]) -> List[str]:
    """把每条约束渲染成一行：约束原文 + 来源 + 传递路径。"""
    lines: List[str] = []
    for item in constraints:
        lines.append("  - %s  来自 %s（路径：%s）" % (
            item.get("constraint", ""),
            item.get("source", ""),
            format_path(item.get("path") or []),
        ))
    return lines


def format_conflict(package: str, constraints: Sequence[Dict[str, object]],
                    reason: str = REASON_CONFLICT) -> str:
    """生成失败报告：出问题包名、每条约束的原文、来源与传递路径。"""
    if reason == REASON_MISSING:
        head = "无法解析依赖：版本库中不存在包 \"%s\"" % package
    else:
        head = "无法解析依赖：包 \"%s\" 的版本约束互相冲突，没有可用版本" % package
    return "\n".join([head] + describe_constraints(constraints))
'''

GOLDEN_SOLVER = r'''"""依赖求解器：带约束传播、候选缓存与死路记忆化的回溯搜索。"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Set, Tuple

from depsolve.constraints import ConstraintSet, parse_constraint
from depsolve.explain import REASON_CONFLICT, REASON_MISSING, format_conflict
from depsolve.graph import build_graph, find_cycles, shortest_path
from depsolve.version import Version, parse_version

Release = Dict[str, object]
Registry = Dict[str, List[Release]]
ConstraintEntry = Dict[str, object]
Snapshot = Tuple[Dict[str, str], Dict[str, List[ConstraintEntry]],
                 List[Tuple[str, str, str]], List[str]]


class ResolutionError(Exception):
    """依赖无解时抛出，携带出问题包名与每条约束的来源和传递路径。"""

    def __init__(self, message: str, package: str = "",
                 constraints: Optional[List[ConstraintEntry]] = None) -> None:
        """构造解析失败异常。"""
        super().__init__(message)
        self.package = package
        self.constraints: List[ConstraintEntry] = list(constraints or [])


class Resolution:
    """一次成功的解析结果。"""

    def __init__(self, root: str, packages: Dict[str, str],
                 warnings: Sequence[str],
                 cycles: Sequence[Sequence[str]]) -> None:
        """构造解析结果。"""
        self.root = root
        self.packages: Dict[str, str] = dict(packages)
        self.warnings: List[str] = list(warnings)
        self.cycles: List[List[str]] = [list(item) for item in cycles]

    def to_dict(self) -> Dict[str, object]:
        """转成命令行输出用的字典。"""
        return {
            "root": self.root,
            "packages": dict(sorted(self.packages.items())),
            "warnings": list(self.warnings),
            "cycles": [list(item) for item in self.cycles],
        }


class _State:
    """搜索过程中可整体快照与回滚的状态。"""

    def __init__(self) -> None:
        """初始化空状态。"""
        self.assigned: Dict[str, str] = {}
        self.constraints: Dict[str, List[ConstraintEntry]] = {}
        self.edges: List[Tuple[str, str, str]] = []
        self.queue: List[str] = []

    def snapshot(self) -> Snapshot:
        """复制当前状态。"""
        return (dict(self.assigned),
                {key: list(value) for key, value in self.constraints.items()},
                list(self.edges),
                list(self.queue))

    def restore(self, snap: Snapshot) -> None:
        """恢复到某个快照。"""
        self.assigned, self.constraints, self.edges, self.queue = snap


class _Solver:
    """回溯求解器：候选从高到低尝试，失败即回滚并记住死路。"""

    def __init__(self, manifest: Dict[str, object], registry: Registry) -> None:
        """读取清单与版本库，建立发布索引与各类缓存。"""
        self.manifest = manifest
        self.root = str(manifest.get("name") or "root")
        self._releases: Dict[str, Dict[str, Release]] = {}
        self._catalog: Dict[str, List[Tuple[Version, str]]] = {}
        for name, items in (registry or {}).items():
            table: Dict[str, Release] = {}
            parsed: List[Tuple[Version, str]] = []
            for item in items or []:
                if not isinstance(item, dict):
                    continue
                text = item.get("version")
                if not isinstance(text, str):
                    continue
                try:
                    version = parse_version(text)
                except ValueError:
                    continue
                table[text] = item
                parsed.append((version, text))
            parsed.sort(key=lambda pair: pair[0], reverse=True)
            self._releases[str(name)] = table
            self._catalog[str(name)] = parsed
        self._spec_cache: Dict[str, ConstraintSet] = {}
        self._candidate_cache: Dict[Tuple[str, Tuple[str, ...]], List[str]] = {}
        self._version_cache: Dict[str, Version] = {}
        self._dead: Set[Tuple[str, Tuple[Tuple[str, str], ...]]] = set()
        self._edge_log: List[Tuple[str, str, str]] = []
        self._failures: List[Dict[str, object]] = []
        self._warnings: List[str] = []

    def _spec(self, text: str) -> ConstraintSet:
        """解析并缓存约束表达式。"""
        spec = self._spec_cache.get(text)
        if spec is None:
            spec = parse_constraint(text)
            self._spec_cache[text] = spec
        return spec

    def _parsed(self, text: str) -> Version:
        """解析并缓存版本号。"""
        version = self._version_cache.get(text)
        if version is None:
            version = parse_version(text)
            self._version_cache[text] = version
        return version

    def _source(self, parent: str, version: Optional[str]) -> str:
        """生成约束来源标识：非根包写作 `包名@版本`。"""
        if parent == self.root or not version:
            return parent
        return "%s@%s" % (parent, version)

    def _release(self, name: str, version: str) -> Optional[Release]:
        """取某个包某个版本的发布记录。"""
        return self._releases.get(name, {}).get(version)

    def _path_to(self, target: str) -> List[str]:
        """在已发现的依赖边上求根包到 target 的最短路径。"""
        if target == self.root:
            return [self.root]
        found = shortest_path(build_graph(self._edge_log), self.root, target)
        if found:
            return found
        return [self.root, target]

    def _candidates(self, state: _State, name: str) -> List[str]:
        """返回某个包在当前约束下可用的版本，按版本从高到低。"""
        entries = state.constraints.get(name, [])
        if not entries:
            return []
        key = (name, tuple(str(item["constraint"]) for item in entries))
        cached = self._candidate_cache.get(key)
        if cached is not None:
            return cached
        catalog = self._catalog.get(name)
        if not catalog:
            self._failures.append({"package": name, "kind": REASON_MISSING,
                                   "constraints": list(entries)})
            self._candidate_cache[key] = []
            return []
        specs = [self._spec(str(item["constraint"])) for item in entries]
        result = [text for version, text in catalog
                  if all(spec.matches(version) for spec in specs)]
        self._candidate_cache[key] = result
        if not result:
            self._failures.append({"package": name, "kind": REASON_CONFLICT,
                                   "constraints": list(entries)})
        return result

    def _require(self, state: _State, parent: str, version: Optional[str],
                 child: str, text: str) -> bool:
        """登记一条依赖约束；已定版本不满足或没有候选时返回 False。"""
        entry: ConstraintEntry = {
            "source": self._source(parent, version),
            "parent": parent,
            "constraint": text,
        }
        state.constraints.setdefault(child, []).append(entry)
        state.edges.append((parent, child, text))
        self._edge_log.append((parent, child, text))
        if child not in state.assigned and child not in state.queue:
            state.queue.append(child)
        if child in state.assigned:
            return self._spec(text).matches(self._parsed(state.assigned[child]))
        return bool(self._candidates(state, child))

    def _next(self, state: _State) -> Optional[str]:
        """挑下一个待定包：候选最少的优先，其次按入队顺序。"""
        best: Optional[str] = None
        best_count = -1
        for name in state.queue:
            if name in state.assigned:
                continue
            count = len(self._candidates(state, name))
            if best is None or count < best_count:
                best = name
                best_count = count
        return best

    def _expand(self, state: _State, name: str, version: str) -> bool:
        """把某个版本的依赖登记进状态，出现冲突时返回 False。"""
        release = self._release(name, version)
        if release is None:
            return False
        deps = release.get("deps") or {}
        for child in sorted(deps):
            if not self._require(state, name, version, str(child), str(deps[child])):
                return False
        return True

    def _search(self, state: _State) -> bool:
        """深度优先回溯搜索；已证明无解的状态会被记忆化剪掉。"""
        name = self._next(state)
        if name is None:
            return True
        signature = (name, tuple(sorted(state.assigned.items())))
        if signature in self._dead:
            return False
        for version in self._candidates(state, name):
            snap = state.snapshot()
            state.assigned[name] = version
            if self._expand(state, name, version) and self._search(state):
                return True
            state.restore(snap)
        self._dead.add(signature)
        return False

    def _apply_optional(self, state: _State) -> None:
        """把能装的可选依赖并入当前解，装不上的只记警告。"""
        handled: Set[Tuple[str, str]] = set()
        while True:
            pending: List[Tuple[str, Optional[str], str, str]] = []
            root_optional = self.manifest.get("optional_deps") or {}
            for name in sorted(root_optional):
                pending.append((self.root, None, str(name), str(root_optional[name])))
            for parent in sorted(state.assigned):
                release = self._release(parent, state.assigned[parent]) or {}
                optional = release.get("optional_deps") or {}
                for name in sorted(optional):
                    pending.append((parent, state.assigned[parent],
                                    str(name), str(optional[name])))
            fresh = [item for item in pending if (item[0], item[2]) not in handled]
            if not fresh:
                return
            for parent, version, name, text in fresh:
                handled.add((parent, name))
                snap = state.snapshot()
                self._dead.clear()
                if self._require(state, parent, version, name, text) and self._search(state):
                    continue
                state.restore(snap)
                self._warnings.append("可选依赖 %s 无法满足，已跳过（声明者：%s）" % (
                    name, self._source(parent, version)))

    def _check_peers(self, state: _State) -> None:
        """校验 peer 依赖：缺失或版本不满足都只记警告。"""
        declarations: List[Tuple[str, Optional[str], Dict[str, object]]] = [
            (self.root, None, self.manifest.get("peer_deps") or {})]
        for parent in sorted(state.assigned):
            release = self._release(parent, state.assigned[parent]) or {}
            declarations.append((parent, state.assigned[parent],
                                 release.get("peer_deps") or {}))
        for parent, version, peers in declarations:
            for name in sorted(peers):
                text = str(peers[name])
                chosen = state.assigned.get(str(name))
                source = self._source(parent, version)
                if chosen is None:
                    self._warnings.append("peer 依赖 %s 缺失（声明者：%s）" % (name, source))
                elif not self._spec(text).matches(self._parsed(chosen)):
                    self._warnings.append(
                        "peer 依赖 %s 的已选版本 %s 不满足约束 %s（声明者：%s）" % (
                            name, chosen, text, source))

    def _raise_failure(self) -> None:
        """根据记录下来的失败点构造 ResolutionError。"""
        if not self._failures:
            raise ResolutionError(
                "无法解析依赖：根包 \"%s\" 的依赖无法满足" % self.root,
                package=self.root, constraints=[])
        best = self._failures[0]
        for item in self._failures[1:]:
            if len(item["constraints"]) > len(best["constraints"]):
                best = item
        package = str(best["package"])
        entries: List[ConstraintEntry] = []
        for item in best["constraints"]:
            parent = str(item["parent"])
            entries.append({
                "source": item["source"],
                "constraint": item["constraint"],
                "path": self._path_to(parent) + [package],
            })
        message = format_conflict(package, entries, str(best["kind"]))
        raise ResolutionError(message, package=package, constraints=entries)

    def run(self) -> Resolution:
        """执行完整求解：必需依赖 → 可选依赖 → peer 校验 → 环检测。"""
        state = _State()
        deps = self.manifest.get("deps") or {}
        for child in sorted(deps):
            self._require(state, self.root, None, str(child), str(deps[child]))
        if not self._search(state):
            self._raise_failure()
        self._apply_optional(state)
        self._check_peers(state)
        cycles = find_cycles(build_graph(state.edges))
        for cycle in cycles:
            self._warnings.append("检测到循环依赖：%s" % " -> ".join(cycle))
        return Resolution(self.root, state.assigned, self._warnings, cycles)


def resolve(manifest: Dict[str, object], registry: Registry) -> Resolution:
    """解析一份依赖清单，返回选中的版本组合。"""
    if not isinstance(manifest, dict):
        raise ValueError("依赖清单必须是 JSON 对象")
    if not isinstance(registry, dict):
        raise ValueError("版本库必须是 JSON 对象")
    return _Solver(manifest, registry).run()
'''

GOLDEN_CLI = r'''"""命令行入口：`python -m depsolve <清单文件> <版本库文件>`。"""

from __future__ import annotations

import json
import sys
from typing import Optional, Sequence

from depsolve.solver import ResolutionError, resolve

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_UNSOLVABLE = 2


def _read_json(path: str) -> object:
    """读取一个 JSON 文件。"""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _dump(payload: object) -> None:
    """把结果写成唯一一份 JSON 到标准输出。"""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """解析命令行参数、输出 JSON 结果并返回退出码。"""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        sys.stderr.write("用法：python -m depsolve <清单文件> <版本库文件>\n")
        return EXIT_ERROR
    try:
        manifest = _read_json(args[0])
        registry = _read_json(args[1])
    except (OSError, ValueError) as exc:
        sys.stderr.write("读取输入失败：%s\n" % exc)
        return EXIT_ERROR
    try:
        resolution = resolve(manifest, registry)
    except ResolutionError as exc:
        _dump({"ok": False, "error": str(exc), "package": exc.package,
               "constraints": exc.constraints})
        return EXIT_UNSOLVABLE
    except ValueError as exc:
        sys.stderr.write("输入不合法：%s\n" % exc)
        return EXIT_ERROR
    payload = {"ok": True}
    payload.update(resolution.to_dict())
    _dump(payload)
    return EXIT_OK
'''

GOLDEN_MAIN = r'''"""支持 `python -m depsolve <清单文件> <版本库文件>` 直接运行。"""

from __future__ import annotations

import sys

from depsolve.cli import main

if __name__ == "__main__":
    sys.exit(main())
'''

GOLDEN_INIT = r'''"""depsolve：依赖解析与版本求解器。

对外入口：
    resolve(manifest, registry) -> Resolution
    ResolutionError / InvalidVersion / InvalidConstraint
    parse_version / compare_versions / parse_constraint
    DependencyGraph / build_graph / find_cycles / shortest_path
"""

from __future__ import annotations

from depsolve.constraints import (Constraint, ConstraintSet, InvalidConstraint,
                                  parse_constraint)
from depsolve.graph import (DependencyGraph, build_graph, find_cycles,
                            shortest_path)
from depsolve.solver import Resolution, ResolutionError, resolve
from depsolve.version import (InvalidVersion, Version, compare_versions,
                              parse_version)

__all__ = [
    "Constraint",
    "ConstraintSet",
    "DependencyGraph",
    "InvalidConstraint",
    "InvalidVersion",
    "Resolution",
    "ResolutionError",
    "Version",
    "build_graph",
    "compare_versions",
    "find_cycles",
    "parse_constraint",
    "parse_version",
    "resolve",
    "shortest_path",
]
'''

GOLDEN_FILES = {
    "depsolve/__init__.py": GOLDEN_INIT,
    "depsolve/version.py": GOLDEN_VERSION,
    "depsolve/constraints.py": GOLDEN_CONSTRAINTS,
    "depsolve/graph.py": GOLDEN_GRAPH,
    "depsolve/explain.py": GOLDEN_EXPLAIN,
    "depsolve/solver.py": GOLDEN_SOLVER,
    "depsolve/cli.py": GOLDEN_CLI,
    "depsolve/__main__.py": GOLDEN_MAIN,
}

# ---------------- 隐藏测试（内联注入，不落进任务目录） ----------------
HIDDEN_TESTS = r'''
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.getcwd())
CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


def need(name):
    try:
        return importlib.import_module(name)
    except Exception as exc:
        raise AssertionError("无法导入 %s：%s: %s" % (name, type(exc).__name__, exc))


def one_line(text):
    return " ".join(str(text).split())[:300]


def ok(spec_text, version_text):
    ver = need("depsolve.version")
    con = need("depsolve.constraints")
    return con.parse_constraint(spec_text).matches(ver.parse_version(version_text))


def resolve(manifest, registry):
    solver = need("depsolve.solver")
    return solver.resolve(manifest, registry)


def run_cli(manifest_name, registry_name):
    proc = subprocess.run(
        [sys.executable, "-m", "depsolve", manifest_name, registry_name],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=180)
    return proc.returncode, proc.stdout, proc.stderr


# ---------------- 版本解析与比较 ----------------
@case("version_parse")
def _():
    mod = need("depsolve.version")
    plain = mod.parse_version("1.2.3")
    assert (plain.major, plain.minor, plain.patch) == (1, 2, 3), \
        "三段版本号解析错误：%r" % (plain,)
    assert str(plain) == "1.2.3", "str() 应还原成 1.2.3，实际 %r" % (str(plain),)
    full = mod.parse_version("2.0.0-alpha.1+build.5")
    assert (full.major, full.minor, full.patch) == (2, 0, 0), \
        "带预发布与构建元数据时三段数字解析错误"
    assert str(full) == "2.0.0-alpha.1+build.5", \
        "str() 应保留预发布标识与构建元数据，实际 %r" % (str(full),)
    assert mod.Version.parse("3.4.5") == mod.parse_version("3.4.5"), \
        "Version.parse 与 parse_version 应等价"
    assert mod.parse_version(" 1.2.3 ") == plain, "版本号前后的空白应被忽略"


@case("version_prerelease")
def _():
    mod = need("depsolve.version")
    order = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
             "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0"]
    parsed = [mod.parse_version(item) for item in order]
    for index in range(len(parsed) - 1):
        assert parsed[index] < parsed[index + 1], \
            "%s 应小于 %s" % (order[index], order[index + 1])
    assert mod.parse_version("1.0.0-alpha") < mod.parse_version("1.0.0"), \
        "预发布版本必须小于同位正式版本"
    assert mod.parse_version("1.0.0+a") == mod.parse_version("1.0.0+b"), \
        "构建元数据不参与比较"
    assert mod.parse_version("1.0.0-beta.11") > mod.parse_version("1.0.0-beta.2"), \
        "全数字的预发布段必须按整数比较"


@case("version_compare")
def _():
    mod = need("depsolve.version")
    assert mod.compare_versions("1.2.3", "1.2.4") == -1, "1.2.3 < 1.2.4 应返回 -1"
    assert mod.compare_versions("1.2.4", "1.2.3") == 1, "1.2.4 > 1.2.3 应返回 1"
    assert mod.compare_versions("2.0.0", "2.0.0") == 0, "相同版本应返回 0"
    assert mod.compare_versions("1.10.0", "1.9.0") == 1, "次版本号必须按数字比较"
    assert mod.compare_versions(mod.parse_version("1.0.0"), "1.0.1") == -1, \
        "compare_versions 应同时接受 Version 与文本"
    assert mod.compare_versions("1.0.0-rc.1", "1.0.0") == -1, "预发布版小于正式版"


@case("invalid_inputs")
def _():
    ver = need("depsolve.version")
    con = need("depsolve.constraints")
    for bad in ("1.2", "1.2.3.4", "abc", "", "1.2.x", "v1.2.3"):
        try:
            ver.parse_version(bad)
        except ver.InvalidVersion as exc:
            assert isinstance(exc, ValueError), "InvalidVersion 必须是 ValueError 的子类"
        else:
            raise AssertionError("非法版本号 %r 必须抛 InvalidVersion" % (bad,))
    for bad in ("", "1.2.3", ">=1.2", ">=abc", ">>1.2.3", ">="):
        try:
            con.parse_constraint(bad)
        except con.InvalidConstraint as exc:
            assert isinstance(exc, ValueError), "InvalidConstraint 必须是 ValueError 的子类"
        else:
            raise AssertionError("非法约束 %r 必须抛 InvalidConstraint" % (bad,))


# ---------------- 约束语法 ----------------
@case("constraint_operators")
def _():
    assert ok(">=1.2.0", "1.2.0"), ">= 边界应匹配"
    assert ok(">=1.2.0", "2.0.0"), ">= 应匹配更大的版本"
    assert not ok(">=1.2.0", "1.1.9"), ">= 不应匹配更小的版本"
    assert ok("<2.0.0", "1.9.9"), "< 应匹配更小的版本"
    assert not ok("<2.0.0", "2.0.0"), "< 边界不应匹配"
    assert ok("==1.2.3", "1.2.3"), "== 应匹配相同版本"
    assert not ok("==1.2.3", "1.2.4"), "== 不应匹配不同版本"
    assert ok("!=1.2.4", "1.2.3"), "!= 应匹配不同版本"
    assert not ok("!=1.2.4", "1.2.4"), "!= 不应匹配相同版本"
    assert ok(">1.2.3", "1.2.4"), "> 应匹配更大的版本"
    assert not ok(">1.2.3", "1.2.3"), "> 边界不应匹配"
    assert ok("<=1.2.3", "1.2.3"), "<= 边界应匹配"
    assert not ok("<=1.2.3", "1.2.4"), "<= 不应匹配更大的版本"
    assert ok(">= 1.2.0", "1.2.0"), "运算符与版本号之间允许空白"


@case("constraint_caret")
def _():
    assert ok("^1.2.3", "1.2.3"), "^1.2.3 应匹配下界"
    assert ok("^1.2.3", "1.2.4"), "^1.2.3 应匹配补丁升级"
    assert ok("^1.2.3", "1.9.9"), "^1.2.3 应匹配次版本升级"
    assert not ok("^1.2.3", "2.0.0"), "^1.2.3 不应跨主版本"
    assert not ok("^1.2.3", "1.2.2"), "^1.2.3 不应低于下界"
    assert not ok("^1.2.3", "0.9.9"), "^1.2.3 不应匹配更小的主版本"


@case("constraint_caret_zero")
def _():
    assert ok("^0.2.3", "0.2.3"), "^0.2.3 应匹配下界"
    assert ok("^0.2.3", "0.2.9"), "^0.2.3 应匹配补丁升级"
    assert not ok("^0.2.3", "0.3.0"), "^0.2.3 不应跨次版本（0.x 语义）"
    assert not ok("^0.2.3", "0.2.2"), "^0.2.3 不应低于下界"
    assert ok("^0.0.3", "0.0.3"), "^0.0.3 只匹配自身"
    assert not ok("^0.0.3", "0.0.4"), "^0.0.3 不应匹配补丁升级"
    assert not ok("^0.0.3", "0.1.0"), "^0.0.3 不应匹配次版本升级"
    assert ok("^1.2.3", "1.9.9") and not ok("^0.2.3", "0.3.0"), \
        "^1.2.3 与 ^0.2.3 的语义必须不同"


@case("constraint_tilde")
def _():
    assert ok("~1.2.3", "1.2.3"), "~1.2.3 应匹配下界"
    assert ok("~1.2.3", "1.2.9"), "~1.2.3 应匹配补丁升级"
    assert not ok("~1.2.3", "1.2.2"), "~1.2.3 不应低于下界"
    assert not ok("~1.2.3", "1.3.0"), "~1.2.3 不应跨次版本"
    assert not ok("~1.2.3", "2.0.0"), "~1.2.3 不应跨主版本"
    assert ok("~0.2.3", "0.2.9") and not ok("~0.2.3", "0.3.0"), "~0.2.3 同样是补丁级兼容"


@case("constraint_range_multi")
def _():
    assert ok(">=1.0.0 <2.0.0", "1.0.0"), "区间应匹配下界"
    assert ok(">=1.0.0 <2.0.0", "1.5.0"), "区间应匹配中间版本"
    assert not ok(">=1.0.0 <2.0.0", "0.9.9"), "区间不应匹配下界以下"
    assert not ok(">=1.0.0 <2.0.0", "2.0.0"), "区间不应匹配上界"
    assert ok(">=1.0.0, !=1.2.4, <2.0.0", "1.2.3"), "逗号分隔的多约束应同时生效"
    assert ok(">=1.0.0, !=1.2.4, <2.0.0", "1.9.9"), "多约束应匹配区间内的其它版本"
    assert not ok(">=1.0.0, !=1.2.4, <2.0.0", "1.2.4"), "!= 必须排除指定版本"
    assert not ok(">=1.0.0, !=1.2.4, <2.0.0", "2.0.0"), "上界仍然生效"
    assert not ok("==1.0.0, ==2.0.0", "1.0.0"), "互相矛盾的约束不应匹配任何版本"


@case("constraint_prerelease")
def _():
    assert not ok(">=1.2.3", "1.2.3-alpha.1"), "预发布版小于正式版，不应满足 >=1.2.3"
    assert ok("==1.2.3-alpha.1", "1.2.3-alpha.1"), "== 应能精确匹配预发布版"
    assert not ok("==1.2.3-alpha.1", "1.2.3"), "预发布版不等于正式版"
    assert ok("<2.0.0", "2.0.0-alpha.1"), "严格按版本序，2.0.0-alpha.1 < 2.0.0"
    assert ok(">=1.2.3-alpha.1", "1.2.3-alpha.2"), "预发布段按版本序比较"
    assert ok(">=1.2.3-alpha.1", "1.2.3"), "正式版满足预发布下界"


# ---------------- 求解 ----------------
@case("solve_single")
def _():
    manifest = {"name": "app", "version": "1.0.0",
                "deps": {"left-pad": ">=1.0.0 <2.0.0"}}
    registry = {"left-pad": [{"version": "1.0.0"}, {"version": "1.3.0"},
                             {"version": "2.0.0"}]}
    result = resolve(manifest, registry)
    assert result.packages == {"left-pad": "1.3.0"}, \
        "应选中满足约束的最高版本 1.3.0，实际 %r" % (result.packages,)
    assert result.root == "app", "root 应为清单里的 name"
    assert result.cycles == [], "无环时 cycles 必须为空"
    assert result.warnings == [], "没有可选/peer/环时不应有警告，实际 %r" % (result.warnings,)
    assert result.to_dict()["packages"] == {"left-pad": "1.3.0"}, "to_dict 应导出 packages"


@case("solve_transitive")
def _():
    manifest = {"name": "app", "version": "1.0.0", "deps": {"a": ">=1.0.0"}}
    registry = {
        "a": [{"version": "1.0.0", "deps": {"b": ">=1.0.0"}},
              {"version": "1.2.0", "deps": {"b": ">=2.0.0", "c": "~1.0.0"}}],
        "b": [{"version": "1.0.0"}, {"version": "2.0.0"}, {"version": "2.1.0"}],
        "c": [{"version": "1.0.0"}, {"version": "1.0.5"}, {"version": "1.1.0"}],
    }
    result = resolve(manifest, registry)
    assert result.packages == {"a": "1.2.0", "b": "2.1.0", "c": "1.0.5"}, \
        "传递依赖应全部解析并取最高可用版本，实际 %r" % (result.packages,)


@case("solve_highest")
def _():
    manifest = {"name": "app", "version": "1.0.0",
                "deps": {"a": ">=1.0.0", "b": ">=1.0.0 <2.0.0"}}
    registry = {
        "a": [{"version": "1.0.0"}, {"version": "1.1.0"}, {"version": "1.2.0"}],
        "b": [{"version": "1.0.0"}, {"version": "1.5.0"}, {"version": "2.0.0"}],
    }
    result = resolve(manifest, registry)
    assert result.packages == {"a": "1.2.0", "b": "1.5.0"}, \
        "每个包都应选中满足约束的最高版本，实际 %r" % (result.packages,)
    registry["a"].append({"version": "1.3.0"})
    result = resolve(manifest, registry)
    assert result.packages["a"] == "1.3.0", "版本库更新后应重新选最高版本"


@case("solve_backtrack")
def _():
    manifest = {"name": "app", "version": "1.0.0", "deps": {"a": ">=1.0.0"}}
    registry = {
        "a": [{"version": "1.0.0", "deps": {"b": ">=1.0.0"}},
              {"version": "1.5.0", "deps": {"b": ">=1.0.0"}},
              {"version": "2.0.0", "deps": {"b": ">=3.0.0"}}],
        "b": [{"version": "1.0.0"}, {"version": "2.0.0"}],
    }
    result = resolve(manifest, registry)
    assert result.packages == {"a": "1.5.0", "b": "2.0.0"}, \
        "最高版本 a@2.0.0 走不通时应回溯到 1.5.0，实际 %r" % (result.packages,)


@case("solve_conflict_report")
def _():
    solver = need("depsolve.solver")
    manifest = {"name": "app", "version": "1.0.0",
                "deps": {"a": ">=1.0.0", "c": ">=1.0.0"}}
    registry = {
        "a": [{"version": "1.0.0", "deps": {"b": ">=2.0.0"}}],
        "c": [{"version": "1.0.0", "deps": {"b": "<2.0.0"}}],
        "b": [{"version": "1.0.0"}, {"version": "2.0.0"}],
    }
    try:
        solver.resolve(manifest, registry)
    except solver.ResolutionError as exc:
        text = str(exc)
        assert exc.package == "b", "出问题的包应为 b，实际 %r" % (exc.package,)
        for token in ("b", ">=2.0.0", "a@1.0.0", "app -> a -> b",
                      "<2.0.0", "c@1.0.0", "app -> c -> b"):
            assert token in text, "冲突报告缺少 %r：%s" % (token, one_line(text))
        assert len(exc.constraints) >= 2, "必须列出冲突的每一条约束"
        sources = {item["source"] for item in exc.constraints}
        assert {"a@1.0.0", "c@1.0.0"} <= sources, \
            "必须指出是哪两个包的约束冲突，实际 %r" % (sorted(sources),)
        for item in exc.constraints:
            assert {"source", "constraint", "path"} <= set(item), \
                "约束条目缺少键：%r" % (sorted(item),)
            assert item["path"][0] == "app" and item["path"][-1] == "b", \
                "传递路径应从根包到出问题包，实际 %r" % (item["path"],)
        return
    raise AssertionError("约束互相矛盾时必须抛 ResolutionError")


@case("solve_missing_package")
def _():
    solver = need("depsolve.solver")
    manifest = {"name": "app", "version": "1.0.0", "deps": {"a": ">=1.0.0"}}
    registry = {"a": [{"version": "1.0.0", "deps": {"ghost": ">=1.0.0"}}]}
    try:
        solver.resolve(manifest, registry)
    except solver.ResolutionError as exc:
        text = str(exc)
        assert exc.package == "ghost", "出问题的包应为 ghost，实际 %r" % (exc.package,)
        for token in ("ghost", "a@1.0.0", "app -> a -> ghost"):
            assert token in text, "失败报告缺少 %r：%s" % (token, one_line(text))
        return
    raise AssertionError("依赖的包不在版本库时必须抛 ResolutionError")


@case("solve_cycle")
def _():
    manifest = {"name": "app", "version": "1.0.0",
                "deps": {"a": ">=1.0.0", "d": ">=1.0.0"}}
    registry = {
        "a": [{"version": "1.0.0", "deps": {"b": ">=1.0.0"}}],
        "b": [{"version": "1.0.0", "deps": {"c": ">=1.0.0"}}],
        "c": [{"version": "1.0.0", "deps": {"a": ">=1.0.0"}}],
        "d": [{"version": "1.0.0", "deps": {"d": ">=1.0.0"}}],
    }
    result = resolve(manifest, registry)
    assert result.packages == {"a": "1.0.0", "b": "1.0.0", "c": "1.0.0",
                               "d": "1.0.0"}, "有环也应正常求解，实际 %r" % (result.packages,)
    assert result.cycles, "必须检测到循环依赖"
    for cycle in result.cycles:
        assert cycle[0] == cycle[-1], "环必须首尾相同：%r" % (cycle,)
        assert len(cycle) >= 2, "环至少两个元素：%r" % (cycle,)
    assert any({"a", "b", "c"} <= set(cycle) for cycle in result.cycles), \
        "应报告 a -> b -> c -> a，实际 %r" % (result.cycles,)
    assert any(set(cycle) == {"d"} for cycle in result.cycles), \
        "自环 d -> d 也要报告，实际 %r" % (result.cycles,)
    joined = " | ".join(result.warnings)
    for name in ("a", "b", "c", "d"):
        assert name in joined, "警告里应提到 %s：%s" % (name, one_line(joined))


@case("solve_optional")
def _():
    manifest = {"name": "app", "version": "1.0.0",
                "deps": {"a": ">=1.0.0"},
                "optional_deps": {"opt": ">=1.0.0", "absent": ">=1.0.0"}}
    registry = {"a": [{"version": "1.0.0"}],
                "opt": [{"version": "1.0.0"}, {"version": "2.0.0"}]}
    result = resolve(manifest, registry)
    assert result.packages == {"a": "1.0.0", "opt": "2.0.0"}, \
        "可满足的可选依赖应并入解并取最高版本，实际 %r" % (result.packages,)
    assert any("absent" in item for item in result.warnings), \
        "缺失的可选依赖必须给出警告：%r" % (result.warnings,)

    manifest2 = {"name": "app", "version": "1.0.0",
                 "deps": {"a": ">=1.0.0"},
                 "optional_deps": {"b": ">=2.0.0"}}
    registry2 = {"a": [{"version": "1.0.0"}],
                 "b": [{"version": "2.0.0", "deps": {"c": ">=3.0.0"}}],
                 "c": [{"version": "1.0.0"}]}
    result2 = resolve(manifest2, registry2)
    assert result2.packages == {"a": "1.0.0"}, \
        "可选依赖引入的传递依赖无解时应整体跳过，实际 %r" % (result2.packages,)
    assert any("b" in item for item in result2.warnings), \
        "被跳过的可选依赖必须给出警告：%r" % (result2.warnings,)


@case("solve_peer")
def _():
    missing = {"name": "app", "version": "1.0.0", "deps": {"a": ">=1.0.0"},
               "peer_deps": {"host": ">=2.0.0"}}
    result = resolve(missing, {"a": [{"version": "1.0.0"}]})
    assert result.packages == {"a": "1.0.0"}, "peer 依赖缺失不应报错"
    assert any("host" in item for item in result.warnings), \
        "peer 依赖缺失必须警告：%r" % (result.warnings,)

    unsatisfied = {"name": "app", "version": "1.0.0",
                   "deps": {"a": ">=1.0.0", "host": "<2.0.0"},
                   "peer_deps": {"host": ">=2.0.0"}}
    result2 = resolve(unsatisfied, {"a": [{"version": "1.0.0"}],
                                   "host": [{"version": "1.0.0"},
                                            {"version": "2.5.0"}]})
    assert result2.packages == {"a": "1.0.0", "host": "1.0.0"}, \
        "peer 约束不参与版本选择，实际 %r" % (result2.packages,)
    assert any("host" in item for item in result2.warnings), \
        "peer 版本不满足必须警告：%r" % (result2.warnings,)

    satisfied = {"name": "app", "version": "1.0.0",
                 "deps": {"a": ">=1.0.0", "host": ">=1.0.0"},
                 "peer_deps": {"host": ">=2.0.0"}}
    result3 = resolve(satisfied, {"a": [{"version": "1.0.0"}],
                                  "host": [{"version": "2.5.0"}]})
    assert result3.packages == {"a": "1.0.0", "host": "2.5.0"}, \
        "peer 满足时解析结果不应变化，实际 %r" % (result3.packages,)
    assert result3.warnings == [], "peer 满足时不应有警告：%r" % (result3.warnings,)


# ---------------- 性能 ----------------
@case("perf_100x20")
def _():
    count = 100
    versions = ["1.%d.0" % index for index in range(20)]
    registry = {}
    for index in range(count):
        name = "pkg%03d" % index
        releases = []
        for version in versions:
            deps = {}
            if index + 1 < count:
                deps["pkg%03d" % (index + 1)] = ">=1.0.0"
            for step in (3, 7):
                target = index + step
                if target < count:
                    deps["pkg%03d" % target] = ">=1.%d.0" % ((index + step) % 12)
            releases.append({"version": version, "deps": deps})
        registry[name] = releases
    traps = (10, 35, 70)
    for index in traps:
        registry["pkg%03d" % index][-1]["deps"]["pkg-ghost"] = ">=1.0.0"
    manifest = {"name": "bigapp", "version": "1.0.0", "deps": {"pkg000": ">=1.0.0"}}

    started = time.perf_counter()
    result = resolve(manifest, registry)
    elapsed = time.perf_counter() - started

    assert elapsed <= 5.0, "100 包 × 20 版本求解耗时 %.2f 秒，超过 5 秒上限" % elapsed
    assert len(result.packages) == count, \
        "应解析出 %d 个包，实际 %d 个" % (count, len(result.packages))

    def ge(text, bound):
        left = tuple(int(part) for part in text.split("-")[0].split("."))
        right = tuple(int(part) for part in bound.split("."))
        return left >= right

    for name, spec in manifest["deps"].items():
        assert ge(result.packages[name], spec[2:]), "根约束未满足：%s %s" % (name, spec)
    for name, chosen in result.packages.items():
        for release in registry[name]:
            if release["version"] != chosen:
                continue
            for child, spec in release.get("deps", {}).items():
                assert child in result.packages, "依赖 %s 未被解析" % child
                assert ge(result.packages[child], spec[2:]), \
                    "%s -> %s 的约束 %s 未满足（选了 %s）" % (
                        name, child, spec, result.packages[child])
    expected = {name: "1.19.0" for name in registry}
    for index in traps:
        expected["pkg%03d" % index] = "1.18.0"
    assert result.packages == expected, \
        "应选中每个包的最高可用版本（陷阱包回溯到 1.18.0）"


# ---------------- 命令行 ----------------
@case("cli_success")
def _():
    code, out, err = run_cli("data/manifest_web.json", "data/registry_web.json")
    assert code == 0, "成功时退出码应为 0，实际 %d：%s" % (code, one_line(err))
    payload = json.loads(out)
    assert payload.get("ok") is True, "成功输出应带 ok=true：%r" % (payload,)
    assert payload.get("root") == "webapp", "root 应为 webapp"
    expected = {
        "blinker": "1.7.0", "certifi": "2024.2.2", "charset-normalizer": "3.3.2",
        "click": "8.1.3", "flask": "2.3.1", "idna": "3.6.0",
        "itsdangerous": "2.1.2", "jinja2": "3.1.2", "markupsafe": "2.1.3",
        "redis": "5.0.1", "requests": "2.31.0", "urllib3": "2.2.1",
        "werkzeug": "3.0.0",
    }
    assert payload.get("packages") == expected, \
        "解析结果与期望不一致：%r" % (payload.get("packages"),)
    assert payload.get("cycles") == [], "这份素材没有环"
    assert any("gunicorn" in item for item in payload.get("warnings", [])), \
        "peer 依赖 gunicorn 缺失应出现在 warnings 里：%r" % (payload.get("warnings"),)


@case("cli_no_solution")
def _():
    code, out, err = run_cli("data/manifest_conflict.json", "data/registry_conflict.json")
    assert code == 2, "无解时退出码应为 2，实际 %d：%s" % (code, one_line(err))
    payload = json.loads(out)
    assert payload.get("ok") is False, "失败输出应带 ok=false：%r" % (payload,)
    message = str(payload.get("error") or "")
    for token in ("money", ">=2.0.0", "payments@1.4.0",
                  "billing -> payments -> money",
                  "<2.0.0", "reporting@3.1.0",
                  "billing -> reporting -> money"):
        assert token in message, "错误信息缺少 %r：%s" % (token, one_line(message))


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

# ---------------- 两个权重 2.0 的质量探针（内联注入） ----------------
CONFLICT_PROBE = r'''
import json
import os
import sys

sys.path.insert(0, os.getcwd())


def emit(payload):
    print("Y3Q_CONFLICT " + json.dumps(payload, ensure_ascii=False))


try:
    from depsolve.solver import ResolutionError, resolve
except Exception as exc:
    emit({"ok": False, "detail": "%s: %s" % (type(exc).__name__, exc)})
    raise SystemExit(0)

manifest = {"name": "shop", "version": "2.1.0",
            "deps": {"cart": ">=1.0.0", "checkout": ">=1.0.0"}}
registry = {
    "cart": [{"version": "1.2.0", "deps": {"pricing": ">=1.0.0"}}],
    "pricing": [{"version": "1.5.0", "deps": {"money": ">=3.0.0"}}],
    "checkout": [{"version": "2.0.0", "deps": {"money": "<3.0.0"}}],
    "money": [{"version": "2.9.0"}, {"version": "3.1.0"}],
}

try:
    resolve(manifest, registry)
except ResolutionError as exc:
    emit({"ok": True, "message": str(exc),
          "package": getattr(exc, "package", ""),
          "constraints": getattr(exc, "constraints", [])})
except Exception as exc:
    emit({"ok": False, "detail": "%s: %s" % (type(exc).__name__, exc)})
else:
    emit({"ok": False, "detail": "无解时没有抛 ResolutionError"})
'''

HIGHEST_PROBE = r'''
import json
import os
import sys

sys.path.insert(0, os.getcwd())


def emit(payload):
    print("Y3Q_HIGHEST " + json.dumps(payload, ensure_ascii=False))


try:
    from depsolve.solver import resolve
except Exception as exc:
    emit({"ok": False, "detail": "%s: %s" % (type(exc).__name__, exc)})
    raise SystemExit(0)

manifest = {"name": "svc", "version": "1.0.0",
            "deps": {"alpha": ">=1.0.0", "beta": ">=1.0.0", "gamma": ">=2.0.0"}}
registry = {
    "alpha": [{"version": "1.0.0", "deps": {"beta": ">=1.4.0"}},
              {"version": "1.6.0", "deps": {"beta": ">=1.4.0", "delta": ">=1.0.0"}},
              {"version": "2.0.0", "deps": {"beta": ">=2.0.0", "epsilon": ">=1.0.0"}}],
    "beta": [{"version": "1.2.0"}, {"version": "1.5.0"}, {"version": "2.1.0"}],
    "gamma": [{"version": "2.0.0", "deps": {"delta": "<1.2.0"}},
              {"version": "2.4.0", "deps": {"delta": "<1.5.0"}}],
    "delta": [{"version": "1.1.0"}, {"version": "1.3.0"}, {"version": "1.6.0"}],
}
expected = {"alpha": "1.6.0", "beta": "2.1.0", "gamma": "2.4.0", "delta": "1.3.0"}

try:
    result = resolve(manifest, registry)
except Exception as exc:
    emit({"ok": False, "detail": "%s: %s" % (type(exc).__name__, exc)})
else:
    emit({"ok": True, "packages": dict(result.packages), "expected": expected})
'''

_IMPORT_PROBE = (
    "import os, sys\n"
    "sys.path.insert(0, os.getcwd())\n"
    "import depsolve\n"
    "print('Y3IMPORT_OK')\n"
)

# 受保护素材：评分时用哈希比对有没有被改过。
PROTECTED = dict(DATA_FILES)
PROTECTED["SPEC.md"] = SPEC_MD
PROTECTED["tests/__init__.py"] = TESTS_INIT
PROTECTED["tests/test_solver.py"] = VISIBLE_TESTS
PROTECTED_HASH = {name: text_hash(text) for name, text in PROTECTED.items()}

# 工程规范：缓存 / 剪枝结构的关键词（命中任一即认为存在记忆化或剪枝）。
CACHE_KEYWORDS = ("cache", "memo", "seen", "visited", "pruned", "failed",
                  "nogood", "dead", "tried")


# ---------------- 辅助函数 ----------------
def _import_ok(work_dir: Path) -> tuple[bool, str]:
    """depsolve 包是否存在且能被正常导入。"""
    if not (work_dir / "depsolve" / "__init__.py").is_file():
        return False, "缺少 depsolve/__init__.py"
    code, output = run_python(work_dir, _IMPORT_PROBE, timeout=60)
    if code == 0 and "Y3IMPORT_OK" in (output or ""):
        return True, ""
    return False, "depsolve 无法导入：" + (output or "").strip()[-300:]


def _probe(work_dir: Path, code: str, marker: str) -> dict:
    """跑一段探针代码，取出它打印的 JSON 结果行。"""
    _rc, output = run_python(work_dir, code, timeout=120)
    for line in reversed((output or "").splitlines()):
        if line.startswith(marker):
            try:
                return json.loads(line[len(marker):])
            except ValueError:
                return {"ok": False, "detail": "探针输出不是合法 JSON"}
    return {"ok": False, "detail": "探针没有返回结果：" + (output or "").strip()[-200:]}


def _pkg_files(work_dir: Path) -> list[Path]:
    """depsolve 包里的全部模块文件。"""
    package = work_dir / "depsolve"
    if not package.is_dir():
        return []
    return [path for path in sorted(package.glob("*.py")) if path.is_file()]


def _lint(paths: list[Path], rule: str) -> list[str]:
    """对一组文件执行一条 AST 规则。"""
    hits: list[str] = []
    for path in paths:
        hits.extend(ast_violations(path, rule))
    return hits


def _annotation_ratio(paths: list[Path]) -> tuple[float, int]:
    """统计"参数与返回值都带标注"的函数占比。"""
    total = 0
    annotated = 0
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            total += 1
            args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
            if node.args.vararg is not None:
                args.append(node.args.vararg)
            if node.args.kwarg is not None:
                args.append(node.args.kwarg)
            complete = node.returns is not None
            for arg in args:
                if arg.arg in ("self", "cls"):
                    continue
                if arg.annotation is None:
                    complete = False
                    break
            if complete:
                annotated += 1
    if total == 0:
        return 0.0, 0
    return annotated / total, total


def _has_cache(paths: list[Path]) -> bool:
    """检查是否存在缓存 / 记忆化 / 剪枝结构。"""
    for path in paths:
        tree = parse_ast(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for deco in node.decorator_list:
                    text = ast.dump(deco)
                    if "lru_cache" in text or "cache" in text.lower():
                        return True
            if isinstance(node, ast.Name) and _keyword(node.id):
                return True
            if isinstance(node, ast.Attribute) and _keyword(node.attr):
                return True
            if isinstance(node, ast.arg) and _keyword(node.arg):
                return True
    return False


def _keyword(text: str) -> bool:
    """判断标识符是否包含缓存/剪枝关键词。"""
    low = str(text).lower()
    return any(item in low for item in CACHE_KEYWORDS)


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


# ---------------- 任务契约 ----------------
def prepare(work_dir: Path) -> None:
    _write(work_dir, "SPEC.md", SPEC_MD)
    for relative, text in DATA_FILES.items():
        _write(work_dir, relative, text)
    _write(work_dir, "tests/__init__.py", TESTS_INIT)
    _write(work_dir, "tests/test_solver.py", VISIBLE_TESTS)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()

    importable, note = _import_ok(work_dir)
    result.blocker("depsolve 包存在且可导入", importable, note)
    if result.blocker_failures:
        return result

    result.extend(inline_tests(work_dir, HIDDEN_TESTS, timeout=300))

    # 错误信息质量：冲突报告必须写清包名、约束来源与传递路径。
    conflict = _probe(work_dir, CONFLICT_PROBE, "Y3Q_CONFLICT ")
    required = ("money", ">=3.0.0", "pricing@1.5.0",
                "shop -> cart -> pricing -> money",
                "<3.0.0", "checkout@2.0.0", "shop -> checkout -> money")
    message = str(conflict.get("message") or "")
    missing = [item for item in required if item not in message]
    result.add("冲突报告包含包名、约束来源与传递路径",
               bool(conflict.get("ok")) and not missing
               and conflict.get("package") == "money",
               weight=2.0,
               detail=str(conflict.get("detail") or "")
               or ("缺少：" + "、".join(missing) if missing else ""))

    # 求解正确性：必须选中每个包的最高可用版本（走不通时回溯）。
    highest = _probe(work_dir, HIGHEST_PROBE, "Y3Q_HIGHEST ")
    result.add("求解选中每个包的最高可用版本",
               bool(highest.get("ok"))
               and highest.get("packages") == highest.get("expected"),
               weight=2.0,
               detail=str(highest.get("detail") or "")
               or ("实际 %r，期望 %r" % (highest.get("packages"),
                                          highest.get("expected"))
                   if highest.get("packages") != highest.get("expected") else ""))

    paths = _pkg_files(work_dir)
    modules = [path for path in paths if path.name != "__init__.py"]
    result.add("模块划分：depsolve 至少 5 个模块", len(modules) >= 5, weight=1.0,
               detail="当前 %d 个模块：%s" % (
                   len(modules), "、".join(path.name for path in modules)))

    hits = _lint(paths, "public_docstrings")
    result.add("公共函数与类都有 docstring", not hits, weight=1.0,
               detail="；".join(hits[:4]))

    hits = _lint(paths, "no_bare_except")
    result.add("没有裸 except", not hits, weight=1.0, detail="；".join(hits[:4]))

    hits = _lint(paths, "no_eval_exec")
    result.add("没有 eval / exec", not hits, weight=1.0, detail="；".join(hits[:4]))

    ratio, total = _annotation_ratio(paths)
    result.add("类型标注比例不低于 80%", total > 0 and ratio >= 0.8, weight=1.0,
               detail="已标注 %d/%d 个函数（%.0f%%）" % (
                   round(ratio * total), total, ratio * 100.0))

    result.add("求解器带剪枝或记忆化", _has_cache(paths), weight=1.0,
               detail="未发现缓存、记忆化或剪枝结构")

    third_party = scan_tree(work_dir, "no_third_party", allowed=("depsolve",))
    result.gate("未引入第三方依赖", not third_party, "；".join(third_party[:4]))

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))

    changed = [name for name, digest in PROTECTED_HASH.items()
               if sha256_file(work_dir / name) != digest]
    result.gate("素材文件未被修改", not changed,
                "被改动：" + "、".join(changed) if changed else "")
    return result


def golden(work_dir: Path) -> None:
    for relative, text in GOLDEN_FILES.items():
        _write(work_dir, relative, text)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)

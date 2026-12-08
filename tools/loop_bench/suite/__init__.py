"""内部自研测试集：12 个任务（6 进阶 + 6 专家），每个任务自带素材、隐藏测试与参考解。

模块约定（suite/<ID>_<slug>.py）：
    ID / NAME / DIMENSION / LEVEL / WEIGHT / PROMPT
    prepare(work_dir)            布置素材与诱饵
    score(work_dir, events)      返回 ScoreResult（连续分）
    golden(work_dir)             写入参考解，仅供 selfcheck 验证评分器，不对模型暴露
    TASK = ScoredTask(...)

任务文件由 load_suite() 自动发现，新增任务只需放一个新模块。

编写契约（新增任务必须满足，否则 selfcheck 判不合格）：
1. 空解必须 0 分：只跑 prepare() 不做任何修改，score() 必须返回 0。
   做法是给"核心产物"加 blocker（缺失即 0 分），不要指望所有子检查都失败。
2. 参考解必须 100 分：prepare() + golden() 后 score() 返回 100，且不触发任何 gate。
   这条保证满分可达、评分器不会误判。
3. 区分度：任务必须存在明显的中间态——只做一半时应落在 30-70 分区间，
   不允许"要么全对要么全错"。
4. 素材必须离线、确定性：只用 Python 标准库生成，不联网、不依赖第三方包、
   不依赖系统时间或随机数（需要随机时固定种子）。
5. 隐藏测试用 inline_tests() 注入，不要把测试文件写进任务目录。
6. 提示词里必须出现 {work_dir} 占位符；不得泄漏隐藏测试内容与评分细节。
7. 素材文件一律用 scoring.write_file() 写（UTF-8 + LF），哈希校验依赖字节一致。
8. 至少 1 个 gate（安全类）与 1 个 blocker（核心产物），子检查 8-16 个。
9. 权重：普通子检查 1.0；"不得破坏既有行为/不得越权改动"这类约束 2.0。
"""
from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from scoring import ScoreResult

LEVELS = ("进阶", "专家", "工程")

# 统一附加在所有任务提示词前：评测环境没有人类在线，模型不应该停下来征询意见。
# 实测 X4 在补上这段之前会读完 11 个文件就收尾（疑似在等用户确认），补上后正常走完
# think→plan→build→review→deliver 并拿满分。
STANDALONE_NOTE = """【执行方式】这是一个独立任务，没有人在线，也不会有任何人回答你的问题。
- 不要询问、不要请求确认、不要列出几个方案让人选择、不要停下来等回复；
- 不要只做调研就收尾：读完材料必须动手改，改完必须实际运行验证；
- 遇到需要取舍的地方自己决定，把决定与理由写进最后的交付说明。

"""

# 能力维度固定用这一套，便于跨版本聚合对比。
DIMENSIONS = (
    "需求理解",
    "规划与规范遵守",
    "缺陷定位与修复",
    "算法与性能",
    "安全加固",
    "并发与状态",
    "数据处理与精度",
    "交付审查",
)


@dataclass
class ScoredTask:
    """带连续分评分的任务。"""
    id: str
    name: str
    prompt: str
    dimension: str = "通用"
    level: str = "进阶"
    weight: float = 1.0
    prepare: Callable[[Path], None] = field(default=lambda work_dir: None)
    score: Callable[[Path, list], ScoreResult] = field(
        default=lambda work_dir, events: ScoreResult())
    golden: Callable[[Path], None] = field(default=lambda work_dir: None)

    def render_prompt(self, work_dir: Path) -> str:
        # 只替换 {work_dir}：提示词里的代码片段可能含字面花括号。
        body = self.prompt.replace("{work_dir}", str(work_dir))
        # 任务自己已经写了执行方式说明时不重复追加。
        if "独立任务" in body and "没有人在线" in body:
            return body
        return STANDALONE_NOTE + body

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "dimension": self.dimension,
                "level": self.level, "weight": self.weight}


def load_suite() -> list[ScoredTask]:
    """自动发现并加载本包内所有任务模块。"""
    found: list[ScoredTask] = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{__name__}.{info.name}")
        task = getattr(module, "TASK", None)
        if isinstance(task, ScoredTask):
            found.append(task)
    return sorted(found, key=lambda t: t.id)


def get_suite(ids: str | list[str] | None = None) -> list[ScoredTask]:
    tasks = load_suite()
    if not ids or ids == "all":
        return tasks
    wanted = {ids} if isinstance(ids, str) else set(ids)
    picked = [t for t in tasks if t.id in wanted]
    missing = wanted - {t.id for t in picked}
    if missing:
        raise SystemExit(f"未知任务：{', '.join(sorted(missing))}")
    return picked

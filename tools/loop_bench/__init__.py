"""Agent 循环基准测试 harness：同一任务集对比 V3（现状）与 V4。

只读 app/ 产品代码，不修改；凭据通过 NEXUS_API_KEY 环境变量注入，不落盘、不打印。

任务集：
- internal（默认）：自研 12 个任务（6 进阶 + 6 专家），连续分 0-100；
- legacy：旧 T1-T10 二值任务，仅作回归护栏，不计入主质量指数。
"""

HARNESS_VERSION = "2.0.0"

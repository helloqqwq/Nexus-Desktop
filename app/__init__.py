"""Nexus —— 本地优先桌面智能助手。"""
import os as _os

__version__ = "0.3.0"

# OpenBLAS / OpenMP 默认按逻辑核心数预热线程缓冲区：numpy 2.x 在 24 核机器上
# 一导入就提交近 800MB 私有内存。Nexus 的数值计算都是小矩阵，单线程足够，
# 必须在 numpy 被导入前设置，因此放在包的入口处。
for _key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
             "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    _os.environ.setdefault(_key, "1")

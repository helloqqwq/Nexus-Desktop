"""Nexus 分体式启动器：EXE 只做入口，业务代码放在外部 lib/app（仅 .pyc）。

PyInstaller 只分析本文件与第三方依赖；app 包通过 importlib 动态加载，
不会被塞进 EXE 的 PYZ 归档，避免 EXE 被一次性解包出全部业务逻辑。
"""
from __future__ import annotations

import ctypes
import importlib
import sys
import time
from pathlib import Path

def _collect_dependencies() -> None:
    """仅供 PyInstaller 静态分析：导入构建时生成的依赖清单，运行时不调用。"""
    import bundle_imports  # noqa: F401


def _base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def _startup_error(message: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(
            None, message, "Nexus 启动失败", 0x00000010)
    except Exception:
        print(message, file=sys.stderr, flush=True)


def main() -> int:
    base = _base()
    lib = base / "lib"
    if lib.is_dir():
        sys.path.insert(0, str(lib))
    else:  # 开发模式：直接从仓库根目录加载源码
        sys.path.insert(0, str(base))

    last_error: Exception | None = None
    for attempt in range(16):
        try:
            module = importlib.import_module("app.main")
            return int(module.main())
        except ModuleNotFoundError as exc:
            # 更新器可能仍在复制 lib；只对 app 自身的缺失短暂等待。
            if not (exc.name == "app" or (exc.name or "").startswith("app.")):
                raise
            last_error = exc
            for name in list(sys.modules):
                if name == "app" or name.startswith("app."):
                    sys.modules.pop(name, None)
            importlib.invalidate_caches()
            if attempt < 15:
                time.sleep(1.0)

    expected = lib / "app" / "main.pyc"
    _startup_error(
        "Nexus 业务程序不完整，无法加载 app.main。\n\n"
        f"入口文件：{expected}\n"
        f"具体错误：{last_error}\n\n"
        "这通常是更新或打包复制中断造成的。请关闭 Nexus，重新解压完整绿色包，"
        "或重新运行安装程序；data 目录中的配置和会话数据不会因此被删除。"
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

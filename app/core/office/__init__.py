"""办公文件（PDF / Word / Excel / PowerPoint）读取、预览与生成。

各子模块按需加载：启动时只暴露 kind_of 这类纯函数，避免把 openpyxl /
python-docx / python-pptx / pypdfium2 全部拉进常驻内存（openpyxl 还会
连带导入 numpy，在 24 核机器上提交近 800MB 私有内存）。
"""
from __future__ import annotations

import importlib
from pathlib import Path

__all__ = ["docx_doc", "html2pptx", "pdf_doc", "pptx_doc", "xlsx_doc",
           "kind_of", "read_any"]

_SUBMODULES = ("docx_doc", "html2pptx", "pdf_doc", "pptx_doc", "xlsx_doc")

KIND_BY_SUFFIX = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".doc": "docx",
    ".xlsx": "xlsx",
    ".xlsm": "xlsx",
    ".xls": "xlsx",
    ".pptx": "pptx",
    ".ppt": "pptx",
}


def __getattr__(name: str):
    if name in _SUBMODULES:
        module = importlib.import_module(f".{name}", __name__)
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def kind_of(path: Path | str) -> str:
    return KIND_BY_SUFFIX.get(Path(path).suffix.lower(), "")


def read_any(path: Path, **kwargs) -> dict:
    kind = kind_of(path)
    if kind == "pdf":
        return __getattr__("pdf_doc").text(
            path, max_chars=int(kwargs.get("max_chars") or 12000))
    if kind == "docx":
        return __getattr__("docx_doc").text(
            path, max_chars=int(kwargs.get("max_chars") or 14000))
    if kind == "xlsx":
        return __getattr__("xlsx_doc").read(
            path, sheet=kwargs.get("sheet"),
            max_rows=int(kwargs.get("max_rows") or 60),
            max_cols=int(kwargs.get("max_cols") or 24))
    if kind == "pptx":
        return __getattr__("pptx_doc").read(
            path, max_chars=int(kwargs.get("max_chars") or 12000))
    return {"ok": False, "error": "不支持的办公文件类型：" + path.suffix}

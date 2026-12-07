"""工具装配：所有工具都由内置或第三方插件注册。"""
from __future__ import annotations

from ..config import Config
from ..safety import Safety
from ..store import Store
from .registry import Registry, Tool

# 电脑控制模式：接管屏幕期间只能使用这些工具，退出后才可以写文件、跑命令。
# 与 desktop_tools 中的屏幕接管、app_tools 中的程序启动保持一致。
CONTROL_TOOLS = frozenset({
    "release_control",
    "ui_windows", "ui_tree", "ui_find", "ui_act", "app_focus_capture",
    "screenshot_capture", "app_open", "app_launch",
})

# 安全模式只保留读取类工具，任何会改动系统或文件的工具都不可见。
SAFE_EXCLUDE = {
    "fs_write", "fs_edit", "fs_delete",
    "shell_run", "shell_exec",
    "app_open", "app_launch",
    "ui_act",
    "computer_enable", "computer_prepare_runtime", "computer_start", "computer_exec", "computer_files",
    "computer_pointer", "computer_keyboard", "computer_ui_act", "computer_write_output",
    "computer_export", "computer_stop",
    "sandbox_enable", "sandbox_start", "sandbox_exec", "sandbox_ui_act",
    "sandbox_write_report", "sandbox_export", "sandbox_stop",
    "schedule_task", "cancel_schedule",
    "docx_write", "xlsx_write", "pptx_write", "html_to_pptx", "office_edit",
    "plugin_create",
}


def exclude_for(mode: str, registry: Registry | None = None) -> set[str]:
    mode = (mode or "supervised").lower()
    if mode == "safe":
        exclude = set(SAFE_EXCLUDE)
        manager = getattr(registry, "plugins", None) if registry is not None else None
        if manager is not None:
            try:
                exclude |= manager.safe_exclude()
            except Exception:
                pass
        return exclude
    return set()


def build(config: Config, safety: Safety, store: Store | None = None) -> Registry:
    from ..plugins import PluginManager

    reg = Registry()
    manager = PluginManager(config, safety, store, reg)
    manager.discover()
    manager.ensure_ready()
    return reg


__all__ = ["build", "Registry", "Tool", "SAFE_EXCLUDE", "CONTROL_TOOLS", "exclude_for"]

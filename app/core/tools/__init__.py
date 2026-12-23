"""工具装配：所有工具都由内置或第三方插件注册。"""
from __future__ import annotations

from ..config import Config
from ..safety import Safety
from ..store import Store
from .registry import Registry, Tool

# 电脑控制模式：接管屏幕期间只能使用这些工具，退出后才可以写文件、跑命令。
# 与 desktop_tools 中的屏幕接管、app_tools 中的程序启动保持一致。
# 截图不影响用户实际操作，属于普通工具，不放入这里。
CONTROL_TOOLS = frozenset({
    "release_control",
    "desktop_cli",
    "ui_windows", "ui_tree", "ui_find", "ui_map", "ui_inspect", "ui_act", "app_focus_capture",
    "app_open", "app_launch",
})

# 控制模式期间也放行的普通工具：不会接管屏幕、不屏蔽键鼠，也不需要先交还控制权。
# tool_output_read 用于回读被分页的长结果；screenshot_capture 是普通截图工具，随时可用；
# 文件读取/查找与联网搜索属于只读类，不占用屏幕控制权。
CONTROL_READONLY_TOOLS = frozenset({
    "tool_output_read", "screenshot_capture", "app_list",
    "web_search", "web_fetch",
    "fs_read", "fs_list", "fs_glob", "fs_search",
})

# 语音控制模式暴露桌面控制工具、只读工具、基本文件读写（含编辑）、shell 与联网搜索（按权限开关可再禁用）。
# 灵动岛语音 agent 必须能完成最基础的读/写/查文件与执行命令，不能只会桌面操作。
VOICE_CONTROL_TOOLS = frozenset(
    CONTROL_TOOLS | CONTROL_READONLY_TOOLS |
    {"skill_use", "fs_write", "fs_edit", "shell_run", "shell_exec"}
)

# 细项权限：分组对应的工具集合与配置键（设置里每个分组一个开关，默认全部允许）
PERMISSION_GROUPS = {
    "desktop": ("perm.desktop", CONTROL_TOOLS),
    "fs_read": ("perm.fs_read", frozenset({"fs_read", "fs_list", "fs_glob", "fs_search"})),
    "fs_write": ("perm.fs_write", frozenset({
        "fs_write", "fs_edit", "fs_delete",
        "docx_write", "xlsx_write", "pptx_write", "html_to_pptx", "office_edit",
    })),
    "shell": ("perm.shell", frozenset({"shell_run", "shell_exec"})),
    "web": ("perm.web", frozenset({"web_search", "web_fetch"})),
}
PERMISSION_ORDER = ("desktop", "fs_read", "fs_write", "shell", "web")


def permissions_state(config: Config) -> dict[str, bool]:
    """读取细项权限开关（缺失时默认允许）。"""
    return {group: bool(config.get(key, True)) for group, (key, _names) in PERMISSION_GROUPS.items()}


def permission_excludes(config: Config, registry: Registry | None = None) -> set[str]:
    """按细项权限开关计算需要从模型工具列表里剔除的工具集合。"""
    excluded: set[str] = set()
    for group, (key, names) in PERMISSION_GROUPS.items():
        if bool(config.get(key, True)):
            continue
        excluded |= set(names)
        if group == "desktop" and registry is not None:
            # 桌面控制分组同时包含所有 control=True 的插件/内置工具
            excluded |= {tool.name for tool in registry.tools() if tool.control}
    return excluded

# 安全模式只保留读取类工具，任何会改动系统或文件的工具都不可见。
SAFE_EXCLUDE = {
    "fs_write", "fs_edit", "fs_delete",
    "shell_run", "shell_exec",
    "app_open", "app_launch",
    "ui_act", "desktop_cli",
    "computer_enable", "computer_prepare_runtime", "computer_start", "computer_exec", "computer_files",
    "computer_pointer", "computer_keyboard", "computer_ui_act", "computer_browser",
    "computer_reflex", "computer_write_output",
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


__all__ = ["build", "Registry", "Tool", "SAFE_EXCLUDE", "CONTROL_TOOLS",
           "CONTROL_READONLY_TOOLS", "exclude_for", "PERMISSION_GROUPS",
           "PERMISSION_ORDER", "permissions_state", "permission_excludes"]

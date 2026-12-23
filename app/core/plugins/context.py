"""进程内插件上下文：把注册动作转成可撤销的贡献。"""
from __future__ import annotations

import inspect
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..tools.registry import Tool

if TYPE_CHECKING:
    from .manager import PluginManager, PluginRecord


class PluginConfig:
    def __init__(self, manager: "PluginManager", record: "PluginRecord"):
        self._manager = manager
        self._record = record

    def get(self, key: str, default=None):
        return self._manager._get_plugin_json(self._record, "config.json", key, default)

    def set(self, key: str, value) -> None:
        self._manager._set_plugin_json(self._record, "config.json", key, value)

    def all(self) -> dict:
        return self._manager._read_plugin_json(self._record, "config.json")


class PluginStorage:
    def __init__(self, manager: "PluginManager", record: "PluginRecord"):
        self._manager = manager
        self._record = record

    def get(self, key: str, default=None):
        return self._manager._get_plugin_json(self._record, "storage.json", key, default)

    def set(self, key: str, value) -> None:
        self._manager._set_plugin_json(self._record, "storage.json", key, value)

    def delete(self, key: str) -> None:
        self._manager._delete_plugin_json(self._record, "storage.json", key)

    def keys(self) -> list[str]:
        return list(self._manager._read_plugin_json(self._record, "storage.json").keys())


class CoreBridge:
    """内核服务入口；子进程插件通过同名 API 走 RPC。"""

    def __init__(self, manager: "PluginManager", record: "PluginRecord"):
        self._manager = manager
        self._record = record
        self.config = PluginConfig(manager, record)
        self.storage = PluginStorage(manager, record)

    def get(self, name: str):
        return self._manager._services.get(str(name))

    def has(self, name: str) -> bool:
        return self._manager._services.get(str(name)) is not None

    def ask(self, question: str, options: list | None = None,
            allow_text: bool = True) -> dict:
        return self._manager.core_call(self._record, "ask", {
            "question": question, "options": options or [], "allow_text": allow_text,
        })

    def notify(self, title: str, message: str) -> dict:
        return self._manager.core_call(self._record, "notify", {
            "title": title, "message": message,
        })

    def call_tool(self, name: str, args: dict | None = None) -> dict:
        return self._manager.core_call(self._record, "call_tool", {
            "name": name, "args": args or {},
        })

    def resolve_path(self, path: str, for_write: bool = False,
                     action: str = "") -> dict:
        return self._manager.core_call(self._record, "resolve_path", {
            "path": path, "for_write": for_write, "action": action,
        })

    def set_control(self, active: bool) -> dict:
        return self._manager.core_call(self._record, "set_control",
                                       {"active": bool(active)})

    def emit(self, payload: dict) -> dict:
        return self._manager.core_call(self._record, "emit", {"payload": payload})

    def log(self, message: str) -> dict:
        return self._manager.core_call(self._record, "log", {"message": message})

    def plugin(self) -> dict:
        return self._manager.core_call(self._record, "plugin", {})


def _wrap_handler(handler, ctx: "PluginContext"):
    if not callable(handler):
        return handler
    try:
        params = inspect.signature(handler).parameters
        wants_ctx = len(params) >= 2
    except (TypeError, ValueError):
        wants_ctx = False
    if not wants_ctx:
        return handler

    def wrapped(args):
        return handler(args, ctx)

    return wrapped


class _RegistryAdapter:
    """兼容现有工具模块的 register(reg, ...) 写法。"""

    def __init__(self, ctx: "PluginContext"):
        self._ctx = ctx

    @property
    def cancel_event(self):
        """取消信号必须委托真实注册表：工具注册时拿到的是适配器，取消按钮/语音打断依赖它。"""
        return getattr(self._ctx._manager.registry, "cancel_event", None)

    @cancel_event.setter
    def cancel_event(self, value) -> None:
        self._ctx._manager.registry.cancel_event = value

    def add(self, tool: Tool) -> None:
        if not isinstance(tool, Tool):
            raise TypeError("工具必须是 Tool 实例")
        self._ctx._manager.register_dynamic_tool(
            self._ctx._record,
            tool.name,
            tool.description,
            tool.parameters,
            tool.handler,
            needs_confirm=tool.needs_confirm,
            tag=tool.tag,
            read_only=tool.read_only,
            control=tool.control,
            interactive=tool.interactive,
            timeout=tool.timeout,
            activity=tool.activity,
        )


class PluginContext:
    """插件 setup(ctx) 拿到的对象。所有注册都可在卸载时回滚。"""

    def __init__(self, manager: "PluginManager", record: "PluginRecord"):
        self._manager = manager
        self._record = record
        self.manager = manager
        self.id = record.id
        self.name = record.manifest.name
        self.version = record.manifest.version
        self.dir = Path(record.manifest.root)
        self.data_dir = manager.data_dir_for(record.id)
        self.log = manager._logger(record)
        self.core = CoreBridge(manager, record)
        self._adapter = _RegistryAdapter(self)
        self._tokens: list = []

    def registry_adapter(self) -> _RegistryAdapter:
        return self._adapter

    def tool(self, name: str, description: str = "", parameters: dict | None = None,
             handler=None, *, needs_confirm: bool = False, tag: str = "plugin",
             read_only: bool = False, control: bool = False,
             interactive: bool = False, timeout: float = 0.0, activity: str = ""):
        if not callable(handler):
            raise ValueError("插件工具必须提供 handler")
        token = self._manager.register_dynamic_tool(
            self._record, name, description, parameters,
            _wrap_handler(handler, self), needs_confirm=needs_confirm, tag=tag,
            read_only=read_only, control=control, interactive=interactive,
            timeout=timeout, activity=activity,
        )
        if token:
            self._tokens.append(token)
        return token

    def skill(self, sid: str, name: str = "", description: str = "",
              when_to_use: str = "", body: str = ""):
        token = self._manager.register_dynamic_skill(
            self._record, sid, name or sid, description, when_to_use, body)
        if token:
            self._tokens.append(token)
        return token

    def prompt(self, name: str, body: str):
        token = self._manager.register_dynamic_prompt(self._record, name, body)
        if token:
            self._tokens.append(token)
        return token

    def command(self, name: str, description: str = "",
                parameters: dict | None = None, handler=None):
        if not callable(handler):
            raise ValueError("插件命令必须提供 handler")
        token = self._manager.register_dynamic_command(
            self._record, name, description, parameters,
            _wrap_handler(handler, self))
        if token:
            self._tokens.append(token)
        return token

    def panel(self, panel_id: str, title: str, path: str, height: int = 420):
        token = self._manager.register_dynamic_panel(
            self._record, panel_id, title, path, height)
        if token:
            self._tokens.append(token)
        return token

    def ui(self, ui_id: str, label: str = "", css: str = "", js: str = ""):
        """向主界面注入 CSS/JS；插件停用或重载时自动撤销。"""
        token = self._manager.register_dynamic_ui(
            self._record, ui_id, label, css, js)
        if token:
            self._tokens.append(token)
        return token

    def on(self, event: str, handler):
        if not callable(handler):
            raise ValueError("插件钩子必须提供 handler")
        return self._manager.register_dynamic_hook(
            self._record, event, _wrap_handler(handler, self))

    def when_service(self, name: str, callback) -> None:
        """内核服务就绪时再执行回调；用于定时任务这类后置装配。"""
        if not callable(callback):
            raise ValueError("服务回调必须可调用")
        service = self._manager._services.get(str(name))
        if service is not None:
            callback(service)
            return
        self._record.service_hooks.setdefault(str(name), []).append(callback)

    def revoke(self, token) -> bool:
        return self._manager.revoke(self._record, token)

    def summary(self) -> dict:
        return self._manager._summary(self._record)

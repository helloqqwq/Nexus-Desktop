"""工具注册表。"""
from __future__ import annotations

import contextvars
from dataclasses import dataclass
from typing import Callable

# Agent 在 dispatch 前写入本轮上下文（emit / confirm / ask / notify / session_id），
# 插件通过 registry.current_context() 复用同一套交互通道。
_DISPATCH_CONTEXT: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "nexus_tool_context", default=None)


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[[dict], dict]
    needs_confirm: bool = False
    tag: str = "general"
    origin: str = "core"          # 注册来源：core 或插件 id
    read_only: bool = False       # 安全模式下是否仍可见
    control: bool = False         # 是否触发桌面控制态（光晕/输入屏蔽）
    interactive: bool = False     # 是否可能向用户提问或发通知
    timeout: float = 0.0          # 单次调用超时，0 表示由调用方决定
    activity: str = ""            # 顶栏「当前操作」显示文案，供插件自定义
    hidden: bool = False          # 兼容别名：可 dispatch，但不向模型列出

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters or {"type": "object", "properties": {}},
            },
        }


class Registry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}
        self.cancel_event = None
        self.plugins = None
        # 每轮对话都会重新取一次 schema；按排除/包含集缓存，避免重复构造字典。
        self._schema_cache: dict[tuple[frozenset, frozenset], list[dict]] = {}

    def add(self, tool: Tool) -> None:
        existing = self._tools.get(tool.name)
        if existing and existing.origin != tool.origin:
            raise ValueError(
                f"工具名冲突：{tool.name} 已由 {existing.origin} 注册，"
                f"{tool.origin} 不能重复使用"
            )
        self._tools[tool.name] = tool
        self._schema_cache.clear()

    def remove(self, name: str) -> bool:
        removed = self._tools.pop(name, None)
        if removed is not None:
            self._schema_cache.clear()
        return removed is not None

    def remove_origin(self, origin: str) -> int:
        names = [n for n, t in self._tools.items() if t.origin == origin]
        for name in names:
            self._tools.pop(name, None)
        if names:
            self._schema_cache.clear()
        return len(names)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def tools(self) -> list[Tool]:
        return list(self._tools.values())

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self, exclude: set[str] | None = None,
                include: set[str] | frozenset[str] | None = None) -> list[dict]:
        key = (frozenset(exclude or ()), frozenset(include or ()))
        cached = self._schema_cache.get(key)
        if cached is None:
            cached = [
                t.schema() for n, t in self._tools.items()
                if not t.hidden and n not in key[0] and (not key[1] or n in key[1])
            ]
            self._schema_cache[key] = cached
        return cached

    # ---------- 调用上下文 ----------
    def use_context(self, context: dict):
        return _DISPATCH_CONTEXT.set(context)

    @staticmethod
    def reset_context(token) -> None:
        _DISPATCH_CONTEXT.reset(token)

    @staticmethod
    def current_context() -> dict | None:
        return _DISPATCH_CONTEXT.get()

    def dispatch(self, name: str, args: dict | None) -> dict:
        tool = self._tools.get(name)
        if not tool:
            return {"ok": False, "error": f"未知工具：{name}"}
        try:
            result = tool.handler(args or {})
            if not isinstance(result, dict):
                return {"ok": False, "error": "工具返回格式异常"}
            return result
        except PermissionError as e:
            return {"ok": False, "error": str(e), "denied": True}
        except TimeoutError as e:
            return {"ok": False, "error": f"执行超时：{e}"}
        except Exception as e:  # 工具层兜底，避免整轮对话中断
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

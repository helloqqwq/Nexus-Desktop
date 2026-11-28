"""第三方插件工作进程：加载 main.py，通过 TCP JSON Lines 与宿主通信。"""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path

from .manifest import PluginError, load_manifest

log = logging.getLogger("nexus.plugin.worker")


class RemoteConfig:
    def __init__(self, context: "WorkerContext"):
        self._ctx = context

    def get(self, key: str, default=None):
        result = self._ctx.request("core", {
            "op": "config.get", "payload": {"key": key, "default": default},
        })
        if isinstance(result, dict) and result.get("ok"):
            return result.get("value", default)
        return default

    def set(self, key: str, value) -> None:
        self._ctx.request("core", {
            "op": "config.set", "payload": {"key": key, "value": value},
        })

    def all(self) -> dict:
        result = self._ctx.request("core", {"op": "config.get", "payload": {}})
        return result.get("value") if isinstance(result, dict) else {}


class RemoteStorage:
    def __init__(self, context: "WorkerContext"):
        self._ctx = context

    def get(self, key: str, default=None):
        result = self._ctx.request("core", {
            "op": "storage.get", "payload": {"key": key, "default": default},
        })
        return result.get("value", default) if isinstance(result, dict) else default

    def set(self, key: str, value) -> None:
        self._ctx.request("core", {
            "op": "storage.set", "payload": {"key": key, "value": value},
        })

    def delete(self, key: str) -> None:
        self._ctx.request("core", {
            "op": "storage.delete", "payload": {"key": key},
        })

    def keys(self) -> list[str]:
        result = self._ctx.request("core", {"op": "storage.keys", "payload": {}})
        return list(result.get("keys") or []) if isinstance(result, dict) else []


class RemoteLog:
    def __init__(self, context: "WorkerContext"):
        self._ctx = context

    def _send(self, level: str, message: str) -> None:
        try:
            self._ctx.notify_log(f"[{level}] {message}")
        except Exception:
            pass

    def debug(self, message, *args):
        self._send("debug", str(message) % args if args else str(message))

    def info(self, message, *args):
        self._send("info", str(message) % args if args else str(message))

    def warning(self, message, *args):
        self._send("warning", str(message) % args if args else str(message))

    def error(self, message, *args):
        self._send("error", str(message) % args if args else str(message))


class WorkerCore:
    def __init__(self, context: "WorkerContext"):
        self._ctx = context
        self.config = RemoteConfig(context)
        self.storage = RemoteStorage(context)

    def get(self, name: str):
        name = str(name or "")
        if name == "config":
            return self.config
        if name == "storage":
            return self.storage
        return None

    def has(self, name: str) -> bool:
        return str(name or "") in ("config", "storage")

    def ask(self, question: str, options: list | None = None,
            allow_text: bool = True) -> dict:
        return self._ctx.request("core", {
            "op": "ask",
            "payload": {"question": question, "options": options or [],
                        "allow_text": allow_text},
        })

    def notify(self, title: str, message: str) -> dict:
        return self._ctx.request("core", {
            "op": "notify", "payload": {"title": title, "message": message},
        })

    def call_tool(self, name: str, args: dict | None = None) -> dict:
        return self._ctx.request("core", {
            "op": "call_tool", "payload": {"name": name, "args": args or {}},
        }, timeout=180)

    def resolve_path(self, path: str, for_write: bool = False,
                     action: str = "") -> dict:
        return self._ctx.request("core", {
            "op": "resolve_path",
            "payload": {"path": path, "for_write": for_write, "action": action},
        })

    def set_control(self, active: bool) -> dict:
        return self._ctx.request("core", {
            "op": "set_control", "payload": {"active": bool(active)},
        })

    def emit(self, payload: dict) -> dict:
        return self._ctx.request("core", {
            "op": "emit", "payload": {"payload": payload},
        })

    def log(self, message: str) -> dict:
        return self._ctx.request("core", {
            "op": "log", "payload": {"message": message},
        })

    def plugin(self) -> dict:
        return self._ctx.request("core", {"op": "plugin", "payload": {}})


class WorkerContext:
    def __init__(self, transport: "_Transport", manifest, data_dir: Path):
        self._transport = transport
        self.manifest = manifest
        self.id = manifest.id
        self.name = manifest.name
        self.version = manifest.version
        self.dir = Path(manifest.root)
        self.data_dir = Path(data_dir)
        self.core = WorkerCore(self)
        self.log = RemoteLog(self)
        self._tools: dict[str, object] = {}
        self._commands: dict[str, object] = {}
        self._hooks: dict[str, object] = {}
        self._tokens: list = []

    # ---------- 注册 ----------
    def tool(self, name: str, description: str = "", parameters: dict | None = None,
             handler=None, *, needs_confirm: bool = False, tag: str = "plugin",
             read_only: bool = False, control: bool = False,
             interactive: bool = False, timeout: float = 0.0, activity: str = ""):
        if not callable(handler):
            raise ValueError("插件工具必须提供 handler")
        self._tools[str(name)] = handler
        self._transport.notify("register", {"kind": "tool", "spec": {
            "name": name, "description": description, "parameters": parameters,
            "needs_confirm": needs_confirm, "tag": tag, "read_only": read_only,
            "control": control, "interactive": interactive, "timeout": timeout,
            "activity": activity,
        }})
        token = ("tool", str(name))
        self._tokens.append(token)
        return token

    def skill(self, sid: str, name: str = "", description: str = "",
              when_to_use: str = "", body: str = ""):
        self._transport.notify("register", {"kind": "skill", "spec": {
            "id": sid, "name": name or sid, "description": description,
            "when_to_use": when_to_use, "body": body,
        }})
        token = ("skill", f"{self.id}:{sid}")
        self._tokens.append(token)
        return token

    def prompt(self, name: str, body: str):
        self._transport.notify("register", {"kind": "prompt",
                                            "spec": {"name": name, "body": body}})
        token = ("prompt", str(name))
        self._tokens.append(token)
        return token

    def command(self, name: str, description: str = "",
                parameters: dict | None = None, handler=None):
        if not callable(handler):
            raise ValueError("插件命令必须提供 handler")
        self._commands[str(name)] = handler
        self._transport.notify("register", {"kind": "command", "spec": {
            "name": name, "description": description, "parameters": parameters,
        }})
        token = ("command", str(name))
        self._tokens.append(token)
        return token

    def panel(self, panel_id: str, title: str, path: str, height: int = 420):
        self._transport.notify("register", {"kind": "panel", "spec": {
            "id": panel_id, "title": title, "path": path, "height": height,
        }})
        token = ("panel", str(panel_id))
        self._tokens.append(token)
        return token

    def on(self, event: str, handler):
        if not callable(handler):
            raise ValueError("插件钩子必须提供 handler")
        self._hooks[str(event)] = handler
        self._transport.notify("register", {"kind": "hook",
                                            "spec": {"event": event}})
        return ("hook", str(event))

    def revoke(self, token) -> bool:
        try:
            self._transport.notify("unregister", {"token": list(token)})
            if token in self._tokens:
                self._tokens.remove(token)
            kind, key = token
            if kind == "tool":
                self._tools.pop(key, None)
            elif kind == "command":
                self._commands.pop(key, None)
            elif kind == "hook":
                self._hooks.pop(key, None)
            return True
        except Exception:
            return False

    # ---------- 通信 ----------
    def request(self, method: str, params: dict | None, timeout: float = 120):
        return self._transport.request(method, params, timeout)

    def notify_log(self, message: str) -> None:
        self._transport.notify("log", {"message": message})

    def summary(self) -> dict:
        result = self.core.plugin()
        return result.get("plugin") if isinstance(result, dict) else {}

    # ---------- 调用 ----------
    def find(self, kind: str, name: str):
        if kind == "tool":
            return self._tools.get(name)
        if kind == "command":
            return self._commands.get(name)
        if kind == "hook":
            return self._hooks.get(name)
        return None


class _Transport:
    def __init__(self, sock: socket.socket):
        self._sock = sock
        self._file = sock.makefile("rb")
        self._lock = threading.Lock()
        self._pending_lock = threading.Lock()
        self._pending: dict[int, dict] = {}
        self._next_id = 0
        self._stop = threading.Event()
        self._welcome = threading.Event()
        self._handler = None

    def set_handler(self, handler) -> None:
        self._handler = handler

    def start_reader(self) -> None:
        threading.Thread(target=self._reader_loop, daemon=True,
                         name="plugin-worker-reader").start()

    def wait_welcome(self, timeout: float = 10) -> bool:
        return self._welcome.wait(timeout)

    def notify(self, method: str, params: dict | None = None) -> None:
        self._send({"method": method, "params": params or {}})

    def request(self, method: str, params: dict | None, timeout: float = 120):
        with self._pending_lock:
            self._next_id += 1
            msg_id = self._next_id
            slot = {"event": threading.Event(), "result": None, "error": None}
            self._pending[msg_id] = slot
        self._send({"id": msg_id, "method": method, "params": params or {}})
        if not slot["event"].wait(max(0.1, float(timeout))):
            with self._pending_lock:
                self._pending.pop(msg_id, None)
            raise TimeoutError(f"宿主调用超时（{timeout}s）")
        if slot["error"]:
            raise RuntimeError(str(slot["error"]))
        return slot["result"]

    def _send(self, payload: dict) -> None:
        data = (json.dumps(payload, ensure_ascii=False, default=str) + "\n").encode("utf-8")
        with self._lock:
            self._sock.sendall(data)

    def _reader_loop(self) -> None:
        while not self._stop.is_set():
            line = self._file.readline()
            if not line:
                break
            try:
                message = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(message, dict):
                continue
            if "method" in message:
                method = str(message.get("method") or "")
                params = message.get("params") or {}
                if method == "welcome":
                    self._welcome.set()
                    continue
                if method == "shutdown":
                    if message.get("id") is not None:
                        self._send({"id": message["id"], "result": {"ok": True}})
                    self._stop.set()
                    continue
                if method == "ping":
                    if message.get("id") is not None:
                        self._send({"id": message["id"], "result": {"ok": True}})
                    continue
                if method == "invoke":
                    threading.Thread(target=self._handle_invoke,
                                     args=(message.get("id"), params),
                                     daemon=True).start()
                    continue
                if message.get("id") is not None:
                    self._send({"id": message["id"],
                                "error": f"未知方法：{method}"})
                continue
            msg_id = message.get("id")
            with self._pending_lock:
                slot = self._pending.pop(msg_id, None)
            if slot is None:
                continue
            slot["result"] = message.get("result")
            slot["error"] = message.get("error")
            slot["event"].set()

    def _handle_invoke(self, msg_id, params: dict) -> None:
        kind = str(params.get("kind") or "")
        name = str(params.get("name") or "")
        args = params.get("args") or {}
        handler = self._handler
        if handler is None:
            result = {"ok": False, "error": "插件尚未完成初始化"}
        else:
            try:
                result = handler(kind, name, args)
            except Exception as exc:
                result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if msg_id is not None:
            try:
                self._send({"id": msg_id, "result": result})
            except Exception as exc:
                try:
                    self._send({"id": msg_id, "result": {
                        "ok": False,
                        "error": f"插件结果无法序列化：{type(exc).__name__}: {exc}",
                    }})
                except Exception:
                    pass

    def close(self) -> None:
        self._stop.set()
        try:
            self._file.close()
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass


def _load_module(manifest):
    path = manifest.entry_path
    name = "nexus_plugin_worker_" + manifest.id.replace(".", "_")
    root = str(manifest.root)
    if root not in sys.path:
        sys.path.insert(0, root)
    if path.suffix.lower() == ".pyc":
        from importlib.machinery import SourcelessFileLoader
        loader = SourcelessFileLoader(name, str(path))
        spec = importlib.util.spec_from_loader(name, loader, origin=str(path))
    else:
        spec = importlib.util.spec_from_file_location(
            name, str(path), submodule_search_locations=[root])
    if spec is None or spec.loader is None:
        raise PluginError(f"无法加载入口：{path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _call(handler, arg, ctx):
    try:
        params = inspect.signature(handler).parameters
        if len(params) >= 2:
            return handler(arg, ctx)
    except (TypeError, ValueError):
        pass
    return handler(arg)


def main(argv: list[str] | None = None) -> int:
    # 冻结版是 windowed 程序，stdout/stderr 可能为 None；先兜底，避免
    # logging/print 在插件进程里抛出二次异常。
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("plugin_dir")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--output-dir", default="")
    args = parser.parse_args(argv)

    logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        sys.stdout = sys.stderr
    except Exception:
        pass

    root = Path(args.plugin_dir).resolve()
    data_dir = Path(args.data_dir) if args.data_dir else root / ".data"

    sock = None
    deadline = time.time() + 12
    while time.time() < deadline:
        try:
            sock = socket.create_connection(("127.0.0.1", args.port), timeout=3)
            break
        except OSError:
            time.sleep(0.15)
    if sock is None:
        print(f"无法连接插件宿主：127.0.0.1:{args.port}", file=sys.stderr)
        return 1
    sock.settimeout(None)
    transport = _Transport(sock)
    transport.start_reader()
    transport.notify("hello", {"token": args.token})
    if not transport.wait_welcome(10):
        print("等待宿主握手超时", file=sys.stderr)
        transport.close()
        return 1

    ctx = None
    try:
        manifest = load_manifest(root, builtin=False)
        module = _load_module(manifest)
        ctx = WorkerContext(transport, manifest, data_dir)
        setup = getattr(module, "setup", None)
        if callable(setup):
            setup(ctx)

        def invoke(kind: str, name: str, value):
            if kind == "tool":
                attr = name.replace("-", "_")
                handler = ctx.find("tool", name) or getattr(
                    module, f"tool_{attr}", None) or getattr(module, "TOOLS", {}).get(name)
                if not callable(handler):
                    return {"ok": False, "error": f"插件没有实现工具：{name}"}
                result = _call(handler, value, ctx)
                return result if isinstance(result, dict) else {
                    "ok": True, "output": str(result or "")}
            if kind == "command":
                attr = name.replace("-", "_")
                handler = ctx.find("command", name) or getattr(
                    module, f"command_{attr}", None) or getattr(
                    module, "COMMANDS", {}).get(name)
                if not callable(handler):
                    return {"ok": False, "error": f"插件没有实现命令：{name}"}
                result = _call(handler, value, ctx)
                return result if isinstance(result, dict) else {
                    "ok": True, "output": str(result or "")}
            if kind == "hook":
                handler = ctx.find("hook", name) or getattr(
                    module, f"on_{name}", None) or getattr(module, "HOOKS", {}).get(name)
                if not callable(handler):
                    return None
                return _call(handler, value, ctx)
            return {"ok": False, "error": f"未知调用类型：{kind}"}

        transport.set_handler(invoke)
        transport.notify("ready", {})
        while not transport._stop.wait(0.5):
            pass
        teardown = getattr(module, "teardown", None)
        if callable(teardown):
            try:
                teardown(ctx)
            except Exception:
                log.debug("插件 teardown 失败", exc_info=True)
    except Exception as exc:
        try:
            transport.notify("fatal", {"error": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
        print(f"插件加载失败：{exc}", file=sys.stderr)
        return 1
    finally:
        transport.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

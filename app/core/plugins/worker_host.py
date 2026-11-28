"""第三方插件宿主：每个插件一个子进程，TCP JSON Lines 双向 RPC。"""
from __future__ import annotations

import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .manager import PluginManager, PluginRecord

log = logging.getLogger("nexus.plugins.worker")


class PluginTimeout(Exception):
    pass


class PluginProcessError(Exception):
    pass


class PluginWorker:
    def __init__(self, manager: "PluginManager", record: "PluginRecord"):
        self.manager = manager
        self.record = record
        self.root = Path(record.manifest.root)
        self.started_at = time.time()
        self._process: subprocess.Popen | None = None
        self._server: socket.socket | None = None
        self._conn: socket.socket | None = None
        self._file = None
        self._write_lock = threading.Lock()
        self._pending_lock = threading.Lock()
        self._pending: dict[int, dict] = {}
        self._next_id = 0
        self._invoke_lock = threading.Lock()
        self._ready = threading.Event()
        self._closed = threading.Event()
        self._fatal = ""
        self._token = ""
        self._port = 0

    # ---------------- 生命周期 ----------------
    def start(self) -> None:
        if self.alive():
            return
        self._closed.clear()
        self._ready.clear()
        self._fatal = ""
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(1)
        self._server.settimeout(20)
        self._port = int(self._server.getsockname()[1])
        self._token = secrets.token_urlsafe(32)
        try:
            self._process = self._spawn()
        except Exception:
            self._close_socket()
            raise
        threading.Thread(target=self._accept_loop, daemon=True,
                         name=f"plugin-accept-{self.record.id}").start()
        threading.Thread(target=self._stderr_loop, daemon=True,
                         name=f"plugin-stderr-{self.record.id}").start()
        if not self._ready.wait(25):
            error = self._fatal or "插件进程启动超时"
            self.stop()
            raise PluginProcessError(error)
        if self._fatal:
            error = self._fatal
            self.stop()
            raise PluginProcessError(error)

    def alive(self) -> bool:
        return (self._process is not None and self._process.poll() is None
                and not self._closed.is_set())

    @property
    def busy(self) -> bool:
        if self._invoke_lock.locked():
            return True
        with self._pending_lock:
            return bool(self._pending)

    def stop(self) -> None:
        process = self._process
        if process is None:
            self._close_socket()
            return
        if process.poll() is None and self._conn is not None:
            try:
                self.request("shutdown", {}, timeout=1.5)
            except Exception:
                pass
        self._closed.set()
        self._close_socket()
        if process.poll() is None:
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
        self._fail_pending(PluginProcessError("插件进程已停止"))
        self._process = None

    def invoke(self, kind: str, name: str, args: dict | None, timeout: float = 120):
        with self._invoke_lock:
            if not self.alive():
                raise PluginProcessError("插件进程未运行")
            result = self.request("invoke", {
                "kind": kind, "name": name, "args": args or {},
            }, timeout=timeout)
            if isinstance(result, dict) and result.get("__error__"):
                raise PluginProcessError(str(result.get("error") or "插件调用失败"))
            return result

    # ---------------- 进程 ----------------
    def _spawn(self) -> subprocess.Popen:
        env = os.environ.copy()
        for key in ("NEXUS_API_KEY", "NEXUS_HOME", "OPENAI_API_KEY",
                    "DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY"):
            env.pop(key, None)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        env["NEXUS_PLUGIN_HOST"] = "1"
        args = [
            str(self.root),
            "--port", str(self._port),
            "--token", self._token,
            "--data-dir", str(self.manager.data_dir_for(self.record.id)),
            "--output-dir", str(self.manager.config.output_dir),
        ]
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--plugin-host"] + args
            cwd = str(self.root)
        else:
            root = Path(__file__).resolve().parents[3]
            env["PYTHONPATH"] = str(root)
            cmd = [sys.executable, "-m", "app.core.plugins.worker"] + args
            cwd = str(root)
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=flags,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def _stderr_loop(self) -> None:
        process = self._process
        if process is None or process.stderr is None:
            return
        logger = self.manager._logger(self.record)
        for line in process.stderr:
            text = str(line or "").rstrip()
            if text:
                logger.info("stderr: %s", text[:2000])

    # ---------------- 连接 ----------------
    def _accept_loop(self) -> None:
        server = self._server
        if server is None:
            return
        try:
            conn, _ = server.accept()
        except (socket.timeout, OSError):
            if not self._closed.is_set():
                self._fatal = "插件进程没有连回宿主"
                self._ready.set()
            return
        finally:
            try:
                server.close()
            except OSError:
                pass
            self._server = None
        self._conn = conn
        conn.settimeout(None)
        self._file = conn.makefile("rb")
        try:
            line = self._file.readline()
            hello = json.loads(line.decode("utf-8")) if line else {}
            params = hello.get("params") or {}
            if hello.get("method") != "hello" or params.get("token") != self._token:
                self._fatal = "插件连接鉴权失败"
                self._ready.set()
                self._close_socket()
                return
            self._send({"method": "welcome", "params": {
                "id": self.record.id,
                "version": self.record.manifest.version,
            }})
            self._reader_loop()
            if not self._closed.is_set():
                self._closed.set()
                if not self._ready.is_set():
                    self._fatal = "插件连接在就绪前断开"
                    self._ready.set()
                self._fail_pending(PluginProcessError("插件连接已断开"))
        except Exception as exc:
            if not self._closed.is_set():
                self._fatal = f"插件连接异常：{type(exc).__name__}: {exc}"
            self._ready.set()
            self._closed.set()
            self._fail_pending(PluginProcessError(self._fatal or "插件连接断开"))

    def _reader_loop(self) -> None:
        assert self._file is not None
        while not self._closed.is_set():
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
                self._handle_request(message)
                continue
            self._resolve(message)

    def _handle_request(self, message: dict) -> None:
        method = str(message.get("method") or "")
        params = message.get("params") or {}
        msg_id = message.get("id")
        if method == "ready":
            self._ready.set()
            return
        if method == "fatal":
            self._fatal = str(params.get("error") or "插件加载失败")
            self._ready.set()
            return
        if method == "register":
            self._handle_register(params)
            return
        if method == "unregister":
            token = params.get("token")
            if isinstance(token, list) and len(token) == 2:
                self.manager.revoke(self.record, tuple(token))
            return
        if method == "log":
            self.manager._logger(self.record).info(
                "%s", str(params.get("message") or "")[:2000])
            return
        if method == "core":
            threading.Thread(target=self._handle_core, args=(msg_id, params),
                             daemon=True).start()
            return
        if msg_id is not None:
            self._send({"id": msg_id, "error": f"未知方法：{method}"})

    def _handle_register(self, params: dict) -> None:
        kind = str(params.get("kind") or "")
        spec = params.get("spec") or {}
        try:
            if kind == "tool":
                self.manager.register_dynamic_tool(
                    self.record,
                    name=str(spec.get("name") or ""),
                    description=str(spec.get("description") or ""),
                    parameters=spec.get("parameters"),
                    handler=None,
                    needs_confirm=bool(spec.get("needs_confirm")),
                    tag=str(spec.get("tag") or "plugin"),
                    read_only=bool(spec.get("read_only")),
                    control=bool(spec.get("control")),
                    interactive=bool(spec.get("interactive")),
                    timeout=float(spec.get("timeout") or 0),
                )
            elif kind == "skill":
                self.manager.register_dynamic_skill(
                    self.record, str(spec.get("id") or ""),
                    str(spec.get("name") or ""), str(spec.get("description") or ""),
                    str(spec.get("when_to_use") or ""), str(spec.get("body") or ""))
            elif kind == "prompt":
                self.manager.register_dynamic_prompt(
                    self.record, str(spec.get("name") or ""),
                    str(spec.get("body") or ""))
            elif kind == "command":
                self.manager.register_dynamic_command(
                    self.record, str(spec.get("name") or ""),
                    str(spec.get("description") or ""), spec.get("parameters"))
            elif kind == "panel":
                self.manager.register_dynamic_panel(
                    self.record, str(spec.get("id") or "main"),
                    str(spec.get("title") or "Plugin panel"),
                    str(spec.get("path") or "panel.html"),
                    int(spec.get("height") or 420))
            elif kind == "hook":
                self.manager._register_hook(self.record, str(spec.get("event") or ""))
        except Exception as exc:
            self.manager._logger(self.record).warning(
                "动态注册失败：%s / %s（%s）", kind, spec, exc)

    def _handle_core(self, msg_id, params: dict) -> None:
        op = str(params.get("op") or "")
        payload = params.get("payload") or {}
        try:
            result = self.manager.core_call(self.record, op, payload)
        except Exception as exc:
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if msg_id is not None:
            self._send({"id": msg_id, "result": result})

    def _resolve(self, message: dict) -> None:
        msg_id = message.get("id")
        if msg_id is None:
            return
        with self._pending_lock:
            slot = self._pending.pop(msg_id, None)
        if slot is None:
            return
        slot["result"] = message.get("result")
        slot["error"] = message.get("error")
        slot["event"].set()

    # ---------------- 发送 ----------------
    def _send(self, payload: dict) -> None:
        data = (json.dumps(payload, ensure_ascii=False, default=str) + "\n").encode("utf-8")
        with self._write_lock:
            conn = self._conn
            if conn is None:
                raise PluginProcessError("插件连接未建立")
            try:
                conn.sendall(data)
            except OSError as exc:
                self._closed.set()
                raise PluginProcessError(f"插件连接已断开：{exc}") from exc

    def request(self, method: str, params: dict | None, timeout: float = 120):
        if not self.alive():
            raise PluginProcessError("插件进程未运行")
        with self._pending_lock:
            self._next_id += 1
            msg_id = self._next_id
            slot = {"event": threading.Event(), "result": None, "error": None}
            self._pending[msg_id] = slot
        try:
            self._send({"id": msg_id, "method": method, "params": params or {}})
        except Exception:
            with self._pending_lock:
                self._pending.pop(msg_id, None)
            raise
        if not slot["event"].wait(max(0.1, float(timeout))):
            with self._pending_lock:
                self._pending.pop(msg_id, None)
            raise PluginTimeout(f"插件调用超时（{timeout}s）")
        if slot["error"]:
            raise PluginProcessError(str(slot["error"]))
        return slot["result"]

    def _fail_pending(self, exc: Exception) -> None:
        with self._pending_lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for slot in pending:
            slot["error"] = str(exc)
            slot["event"].set()

    def _close_socket(self) -> None:
        for obj in (self._file, self._conn):
            try:
                if obj is not None:
                    obj.close()
            except OSError:
                pass
        self._file = None
        self._conn = None
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
            self._server = None

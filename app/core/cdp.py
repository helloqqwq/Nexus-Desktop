"""零依赖的极简 Chrome DevTools Protocol 客户端。

仅使用标准库：HTTP 发现目标后，通过 RFC6455 WebSocket 发送 JSON-RPC 命令。
供模型电脑内的浏览器自动化使用，也可以在宿主测试脚本中直接复用。
"""
from __future__ import annotations

import base64
import json
import os
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse


class CdpError(RuntimeError):
    pass


class CdpConnection:
    """单条 WebSocket 连接上的同步 CDP 会话（内部串行化调用）。"""

    def __init__(self, ws_url: str, timeout: float = 15.0):
        self.ws_url = ws_url
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._buf = bytearray()
        self._next_id = 0
        self._lock = threading.RLock()
        self._closed = False
        self.events: list[dict] = []

    # ---------------- 连接 ----------------
    def connect(self) -> "CdpConnection":
        parsed = urlparse(self.ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        sock = socket.create_connection((host, port), timeout=self.timeout)
        sock.settimeout(self.timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        sock.sendall(request.encode("ascii"))
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk:
                sock.close()
                raise CdpError("WebSocket 握手期间连接被关闭")
            data += chunk
            if len(data) > 65536:
                sock.close()
                raise CdpError("WebSocket 握手响应过大")
        head, rest = data.split(b"\r\n\r\n", 1)
        status_line = head.split(b"\r\n", 1)[0].decode("latin-1", "replace")
        if " 101" not in status_line:
            sock.close()
            detail = head.decode("latin-1", "replace")[:300]
            raise CdpError(f"WebSocket 握手失败：{detail}")
        self._sock = sock
        self._buf = bytearray(rest)
        self._closed = False
        return self

    def close(self) -> None:
        self._closed = True
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    @property
    def alive(self) -> bool:
        return self._sock is not None and not self._closed

    # ---------------- 帧收发 ----------------
    def _send_frame(self, opcode: int, payload: bytes) -> None:
        sock = self._sock
        if sock is None:
            raise CdpError("WebSocket 未连接")
        header = bytearray([0x80 | (opcode & 0x0F)])
        size = len(payload)
        if size < 126:
            header.append(0x80 | size)
        elif size < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack(">H", size))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack(">Q", size))
        mask = os.urandom(4)
        header.extend(mask)
        if payload:
            masked = bytes(byte ^ mask[index & 3]
                           for index, byte in enumerate(payload))
            sock.sendall(bytes(header) + masked)
        else:
            sock.sendall(bytes(header))

    def _read_exact(self, count: int) -> bytes:
        sock = self._sock
        if sock is None:
            raise CdpError("WebSocket 已关闭")
        while len(self._buf) < count:
            chunk = sock.recv(max(4096, count - len(self._buf)))
            if not chunk:
                raise CdpError("WebSocket 连接被对端关闭")
            self._buf.extend(chunk)
        out = bytes(self._buf[:count])
        del self._buf[:count]
        return out

    def _read_message(self) -> str:
        fragments: list[bytes] = []
        message_opcode = 0
        while True:
            head = self._read_exact(2)
            fin = bool(head[0] & 0x80)
            opcode = head[0] & 0x0F
            masked = bool(head[1] & 0x80)
            length = head[1] & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read_exact(8))[0]
            mask = self._read_exact(4) if masked else None
            payload = self._read_exact(length) if length else b""
            if mask:
                payload = bytes(byte ^ mask[index & 3]
                                for index, byte in enumerate(payload))
            if opcode == 0x9:  # ping
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode == 0x8:  # close
                raise CdpError("WebSocket 已被浏览器关闭")
            if opcode in (0x1, 0x2):
                message_opcode = opcode
                fragments = [payload]
            elif opcode == 0x0 and fragments:
                fragments.append(payload)
            else:
                continue
            if not fin:
                continue
            if message_opcode == 0x2:
                return ""
            return b"".join(fragments).decode("utf-8", "replace")

    # ---------------- 命令 ----------------
    def call(self, method: str, params: dict | None = None,
             timeout: float | None = None) -> dict:
        with self._lock:
            if not self.alive:
                raise CdpError("WebSocket 未连接")
            self._next_id += 1
            call_id = self._next_id
            body = json.dumps({"id": call_id, "method": method,
                               "params": params or {}}, ensure_ascii=False)
            self._send_frame(0x1, body.encode("utf-8"))
            deadline = time.time() + (timeout or self.timeout)
            while True:
                remaining = deadline - time.time()
                if remaining <= 0:
                    raise CdpError(f"CDP 调用超时：{method}")
                assert self._sock is not None
                self._sock.settimeout(max(0.05, remaining))
                try:
                    text = self._read_message()
                except socket.timeout:
                    continue
                except OSError as exc:
                    self._closed = True
                    raise CdpError(f"WebSocket 读取失败：{exc}") from exc
                if not text:
                    continue
                try:
                    message = json.loads(text)
                except ValueError:
                    continue
                if message.get("id") == call_id:
                    if "error" in message:
                        error = message.get("error") or {}
                        raise CdpError(
                            f"{method}: {error.get('message') or error}")
                    return message.get("result") or {}
                if "method" in message:
                    self.events.append(message)
                    if len(self.events) > 40:
                        del self.events[:-40]

    def evaluate(self, expression: str, timeout: float = 15.0):
        result = self.call("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
            "userGesture": True,
        }, timeout=timeout)
        if result.get("exceptionDetails"):
            details = result["exceptionDetails"]
            text = (details.get("exception") or {}).get("description") \
                or details.get("text") or "页面脚本异常"
            raise CdpError(str(text)[:400])
        return (result.get("result") or {}).get("value")


def http_json(url: str, timeout: float = 2.0):
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))

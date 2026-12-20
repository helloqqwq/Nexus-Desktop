"""极速连续操作循环：并行对冲 + 小图单动作。

用于游戏、连续按键/点击等需要高反应频率的场景。每步把当前小图同时发给
hedge 路等价请求，取最快返回的合法动作，再在客户机内用一次 fast_step
完成“执行动作 + 等待重绘 + 抓下一帧”，把单步压到百毫秒级。
"""
from __future__ import annotations

import base64
import http.client
import json
import queue
import re
import socket
import ssl
import threading
import time
import urllib.request
from urllib.parse import unquote, urlsplit

from . import audit as runtime_audit
from . import thinking
from .config import Config
from .llm import LLMClient, LLMError

_REFLEX_LOCK = threading.Lock()
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _parse_region(raw) -> list[int] | None:
    if raw is None:
        return None
    try:
        if isinstance(raw, dict):
            x = int(raw.get("x") or 0)
            y = int(raw.get("y") or 0)
            w = int(raw.get("w", raw.get("width")) or 0)
            h = int(raw.get("h", raw.get("height")) or 0)
            values = [x, y, w, h]
        elif isinstance(raw, str):
            parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
            values = [int(float(v)) for v in parts[:4]]
        else:
            values = [int(float(v)) for v in list(raw)[:4]]
    except (TypeError, ValueError):
        return None
    if len(values) != 4 or values[2] <= 0 or values[3] <= 0:
        return None
    return [max(0, values[0]), max(0, values[1]), values[2], values[3]]


def _proxy_for(scheme: str, host: str) -> str | None:
    if host in _LOCAL_HOSTS:
        return None
    try:
        proxies = urllib.request.getproxies()
    except Exception:
        return None
    proxy = proxies.get(scheme) or proxies.get("http")
    if not proxy:
        return None
    try:
        if urllib.request.proxy_bypass(host):
            return None
    except Exception:
        pass
    if "://" not in proxy:
        proxy = "http://" + proxy
    return proxy


class _Race:
    """一次车轮战：多波请求中最快返回合法动作者获胜。"""

    def __init__(self, total: int, checker):
        self.total = max(1, int(total))
        self.checker = checker
        self.event = threading.Event()
        self.lock = threading.Lock()
        self.action = None
        self.text = ""
        self.error = ""
        self.failures = 0
        self.finished = False
        self.winner_conn = None
        self.conns: dict[int, object] = {}
        self.sent = 0

    def register(self, conn) -> None:
        if conn is None:
            return
        with self.lock:
            self.conns[id(conn)] = conn

    def unregister(self, conn) -> None:
        if conn is None:
            return
        with self.lock:
            self.conns.pop(id(conn), None)

    def offer(self, action, text: str, conn=None) -> bool:
        with self.lock:
            if self.action is not None or self.error:
                return False
            self.action = action
            self.text = text
            self.winner_conn = conn
            self.event.set()
            return True

    def fail(self, message: str) -> None:
        with self.lock:
            if self.action is not None or self.error:
                return
            self.failures += 1
            if self.failures >= self.total:
                self.error = message or "全部请求失败"
                self.event.set()

    def abort_losers(self) -> None:
        """切断尚未完成的慢连接，让它们对应的 worker 立刻回到连接池。"""
        with self.lock:
            targets = [conn for conn in self.conns.values()
                       if conn is not None and conn is not self.winner_conn]
        for conn in targets:
            try:
                sock = getattr(conn, "sock", None)
                if sock is not None:
                    sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass


class HedgePool:
    """固定数量的常驻 worker + 持久连接；慢请求继续排空以便连接复用。"""

    def __init__(self, url: str, headers: dict, kind: str = "openai",
                 workers: int = 72, timeout: float = 6.0):
        parts = urlsplit(url)
        self._scheme = (parts.scheme or "https").lower()
        self._host = parts.hostname or ""
        self._port = parts.port or (443 if self._scheme == "https" else 80)
        self._path = parts.path or "/"
        if parts.query:
            self._path += "?" + parts.query
        if not self._host:
            raise ValueError("接口地址无效")
        self._kind = kind
        self._headers = dict(headers)
        self._timeout = max(1.0, float(timeout))
        self._ssl_ctx = ssl.create_default_context() if self._scheme == "https" else None
        self._tunnel = _proxy_for(self._scheme, self._host) if self._scheme == "https" else None
        self._jobs: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._closing = False
        self.issued = 0
        self.completed = 0
        self.usage_responses = 0
        self.usage = {"input": 0, "output": 0, "cache_read": 0,
                      "cache_write": 0, "total": 0}
        self._workers = []
        for index in range(max(1, int(workers))):
            thread = threading.Thread(
                target=self._worker, name=f"nexus-hedge-{index}", daemon=True)
            thread.start()
            self._workers.append(thread)

    # ---------- 对外 ----------
    def submit(self, race: _Race, payload: bytes, headers: dict) -> None:
        with self._lock:
            self.issued += 1
        self._jobs.put((race, payload, headers))

    def usage_snapshot(self) -> dict:
        with self._lock:
            return dict(self.usage)

    def usage_report(self) -> tuple[dict, int, int]:
        """返回 (已确认用量, 已确认响应数, 已发出请求数)。"""
        with self._lock:
            return dict(self.usage), int(self.usage_responses), int(self.issued)

    def close(self, wait: float = 0.4) -> None:
        with self._lock:
            if self._closing:
                return
            self._closing = True
        for _ in self._workers:
            self._jobs.put(None)
        deadline = time.perf_counter() + max(0.0, wait)
        for thread in self._workers:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                break
            thread.join(timeout=remaining)

    # ---------- 连接 ----------
    def _connect(self):
        if self._tunnel:
            parts = urlsplit(self._tunnel)
            phost = parts.hostname or ""
            pport = parts.port or 80
            sock = socket.create_connection((phost, pport), timeout=self._timeout)
            try:
                hostport = f"{self._host}:{self._port}"
                lines = [
                    f"CONNECT {hostport} HTTP/1.1",
                    f"Host: {hostport}",
                    "Proxy-Connection: keep-alive",
                ]
                if parts.username is not None:
                    cred = f"{unquote(parts.username)}:{unquote(parts.password or '')}"
                    token = base64.b64encode(cred.encode("utf-8")).decode("ascii")
                    lines.append(f"Proxy-Authorization: Basic {token}")
                sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = sock.recv(4096)
                    if not chunk:
                        raise OSError("代理 CONNECT 连接被关闭")
                    data += chunk
                    if len(data) > 32768:
                        raise OSError("代理 CONNECT 响应过大")
                status = data.split(b"\r\n", 1)[0].decode("latin1", "replace")
                words = status.split()
                code = int(words[1]) if len(words) >= 2 and words[1].isdigit() else 0
                if code != 200:
                    raise OSError(f"代理 CONNECT 失败：{status[:80]}")
                tls = self._ssl_ctx.wrap_socket(sock, server_hostname=self._host)
            except Exception:
                try:
                    sock.close()
                except Exception:
                    pass
                raise
            conn = http.client.HTTPSConnection(
                self._host, self._port, timeout=self._timeout, context=self._ssl_ctx)
            conn.sock = tls
            return conn
        if self._scheme == "https":
            return http.client.HTTPSConnection(
                self._host, self._port, timeout=self._timeout, context=self._ssl_ctx)
        return http.client.HTTPConnection(self._host, self._port, timeout=self._timeout)

    def _worker(self) -> None:
        conn = None
        while True:
            job = self._jobs.get()
            if job is None:
                break
            if self._closing:
                continue
            race, payload, headers = job
            try:
                conn = self._run_job(conn, payload, headers, race)
            except Exception:
                try:
                    if conn is not None:
                        conn.close()
                except Exception:
                    pass
                conn = None
            if conn is None and not self._closing:
                # 被中止或服务端关闭的连接在空闲时立即重建，下一轮车轮战仍拿得到热连接。
                try:
                    conn = self._connect()
                except Exception:
                    conn = None
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass

    def _run_job(self, conn, payload: bytes, headers: dict, race: _Race):
        if race.finished or race.action is not None or race.error:
            return conn
        if conn is None:
            try:
                conn = self._connect()
            except Exception as exc:
                race.fail(f"{type(exc).__name__}: {exc}")
                return None
        active_conn = conn
        race.register(active_conn)
        try:
            conn.request("POST", self._path, body=payload, headers=headers)
            resp = conn.getresponse()
        except Exception as exc:
            race.unregister(active_conn)
            try:
                conn.close()
            except Exception:
                pass
            race.fail(f"{type(exc).__name__}: {exc}")
            return None
        if resp.status >= 400:
            body = ""
            try:
                body = resp.read(300).decode("utf-8", "replace")
            except Exception:
                pass
            race.unregister(active_conn)
            try:
                conn.close()
            except Exception:
                pass
            race.fail(f"HTTP {resp.status} {body[:80]}".strip())
            return None
        content = ""
        decided = False
        stream_error = ""
        completed_stream = False
        try:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if not chunk or chunk == "[DONE]":
                    continue
                try:
                    obj = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                self._take_usage(obj)
                text = self._delta_text(obj)
                if not text:
                    continue
                content += text
                if not decided and not race.finished:
                    action = race.checker(content, False)
                    if action is not None:
                        decided = True
                        race.offer(action, content, conn)
            completed_stream = True
        except Exception as exc:
            stream_error = f"{type(exc).__name__}: {exc}"
            try:
                conn.close()
            except Exception:
                pass
            conn = None
        if not decided and conn is not None and not race.finished and completed_stream:
            action = race.checker(content, True)
            if action is not None:
                race.offer(action, content, conn)
            else:
                detail = content[:40].replace("\n", " ")
                message = stream_error or f"无法解析动作：{detail!r}"
                race.fail(message)
        if not decided and conn is not None and race.finished and not completed_stream:
            # 被中途切断的响应不能再复用连接，直接关闭。
            try:
                conn.close()
            except Exception:
                pass
            conn = None
        race.unregister(active_conn)
        if conn is not None:
            try:
                if resp.will_close:
                    conn.close()
                    conn = None
            except Exception:
                conn = None
        with self._lock:
            self.completed += 1
        return conn

    def _delta_text(self, obj: dict) -> str:
        if self._kind == "anthropic":
            if str(obj.get("type") or "") == "content_block_delta":
                delta = obj.get("delta") or {}
                if str(delta.get("type") or "") == "text_delta":
                    return str(delta.get("text") or "")
            return ""
        choices = obj.get("choices") or []
        if not choices:
            return ""
        delta = (choices[0] or {}).get("delta") or {}
        content = delta.get("content")
        return content if isinstance(content, str) else ""

    def _take_usage(self, obj: dict) -> None:
        usage = obj.get("usage")
        raw = None
        if isinstance(usage, dict):
            if "prompt_tokens" in usage or "completion_tokens" in usage:
                raw = LLMClient._normalize_openai_usage(usage)
            elif "input_tokens" in usage or "output_tokens" in usage:
                inp = int(usage.get("input_tokens") or 0)
                out = int(usage.get("output_tokens") or 0)
                cr = int(usage.get("cache_read_input_tokens") or 0)
                cw = int(usage.get("cache_creation_input_tokens") or 0)
                if inp or out or cr or cw:
                    raw = {"input": inp, "output": out, "cache_read": cr,
                           "cache_write": cw, "total": inp + out + cr + cw}
        elif str(obj.get("type") or "") == "message_start":
            u = (obj.get("message") or {}).get("usage") or {}
            inp = int(u.get("input_tokens") or 0)
            out = int(u.get("output_tokens") or 0)
            cr = int(u.get("cache_read_input_tokens") or 0)
            cw = int(u.get("cache_creation_input_tokens") or 0)
            if inp or out or cr or cw:
                raw = {"input": inp, "output": out, "cache_read": cr,
                       "cache_write": cw, "total": inp + out + cr + cw}
        elif str(obj.get("type") or "") == "message_delta":
            u = obj.get("usage") or {}
            out = int(u.get("output_tokens") or 0)
            if out:
                raw = {"output": out, "total": out}
        if not raw:
            return
        with self._lock:
            for key in ("input", "output", "cache_read", "cache_write", "total"):
                self.usage[key] += int(raw.get(key) or 0)
            self.usage_responses += 1


def _build_spec(args: dict) -> dict:
    goal = str(args.get("goal") or "").strip()
    if not goal:
        raise ValueError("缺少 goal：请写清连续操作要达成的目标")
    control = str(args.get("control") or "").strip().lower()
    if control not in ("keys", "grid", "click"):
        raise ValueError("control 必须是 keys / grid / click")
    spec = {"goal": goal[:800], "control": control}
    if control == "keys":
        raw = args.get("choices")
        if isinstance(raw, str):
            mapping = {}
            for part in re.split(r"[,;\n]+", raw):
                if "=" in part:
                    token, key = part.split("=", 1)
                elif ":" in part:
                    token, key = part.split(":", 1)
                else:
                    continue
                token = token.strip().lower()
                key = key.strip().lower()
                if token and key:
                    mapping[token] = key
            raw = mapping
        if not isinstance(raw, dict) or not raw:
            raise ValueError("keys 模式需要 choices，例如 {\"u\":\"up\",\"d\":\"down\"}")
        choices = {}
        for token, key in raw.items():
            tok = str(token or "").strip().lower()
            val = str(key or "").strip().lower()
            if not tok or not val or len(tok) > 16:
                continue
            choices[tok] = val
        if not choices:
            raise ValueError("choices 无效：请提供 令牌=按键，例如 {\"u\":\"up\"}")
        spec["choices"] = choices
        spec["single"] = all(len(token) == 1 for token in choices)
    elif control == "grid":
        try:
            rows = int(args.get("rows") or 5)
            cols = int(args.get("cols") or 5)
        except (TypeError, ValueError):
            rows, cols = 5, 5
        rows = max(2, min(16, rows))
        cols = max(2, min(16, cols))
        spec.update({"rows": rows, "cols": cols, "total": rows * cols})
    try:
        spec["ahead"] = max(1, min(16, int(args.get("ahead") or 1)))
    except (TypeError, ValueError):
        spec["ahead"] = 1
    try:
        spec["max_width"] = max(128, min(1024, int(args.get("max_width") or 384)))
    except (TypeError, ValueError):
        spec["max_width"] = 384
    try:
        spec["quality"] = max(30, min(90, int(args.get("quality") or 65)))
    except (TypeError, ValueError):
        spec["quality"] = 65
    try:
        spec["duration_ms"] = max(1000, min(120000, int(args.get("duration_ms") or 15000)))
    except (TypeError, ValueError):
        spec["duration_ms"] = 15000
    try:
        spec["max_steps"] = max(0, min(5000, int(args.get("max_steps") or 0)))
    except (TypeError, ValueError):
        spec["max_steps"] = 0
    try:
        spec["settle_ms"] = max(0.0, min(500.0, float(args.get("settle_ms", 15))))
    except (TypeError, ValueError):
        spec["settle_ms"] = 15.0
    try:
        spec["hedge"] = max(1, min(80, int(args.get("hedge") or 32)))
    except (TypeError, ValueError):
        spec["hedge"] = 32
    try:
        wave = int(args.get("wave") or 0)
    except (TypeError, ValueError):
        wave = 0
    spec["wave"] = max(1, min(spec["hedge"], wave if wave > 0 else 16))
    try:
        spec["wave_ms"] = max(0.0, min(200.0, float(args.get("wave_ms", 15))))
    except (TypeError, ValueError):
        spec["wave_ms"] = 15.0
    try:
        spec["stall_steps"] = max(0, min(60, int(args.get("stall_steps", 10))))
    except (TypeError, ValueError):
        spec["stall_steps"] = 10
    spec["region"] = _parse_region(args.get("region"))
    return spec


def _system_prompt(spec: dict) -> str:
    ahead = int(spec.get("ahead") or 1)
    if spec["control"] == "keys":
        listing = ", ".join(f"{tok}={val}" for tok, val in spec["choices"].items())
        if ahead > 1:
            action = (
                f"Reply ONLY up to {ahead} characters, one per line, in order: {listing}. "
                "Only include moves that stay valid after the previous ones; stop early if unsure; "
                "never choose a blocked direction.")
        else:
            action = (f"Reply ONLY one character: {listing}. Choose a legal move that shifts or "
                      "merges at least one tile; never choose a blocked direction.")
    elif spec["control"] == "grid":
        if ahead > 1:
            action = (
                f"The {spec['rows']}x{spec['cols']} grid is numbered 1-{spec['total']} row by row "
                f"from top-left. Reply ONLY up to {ahead} cell numbers to click, one per line, in "
                "order. Only include cells that stay valid after previous clicks; stop early if unsure.")
        else:
            action = (
                f"The {spec['rows']}x{spec['cols']} grid is numbered 1-{spec['total']} row by row "
                "from top-left. Reply ONLY the cell number to click.")
    else:
        if ahead > 1:
            action = (
                f"Reply ONLY up to {ahead} clicks, one per line, each as 'x y' in 0-1000 "
                "normalized image coordinates, in order. Only include clicks that stay valid "
                "after the previous ones; stop early if unsure.")
        else:
            action = (
                "Reply ONLY two integers 'x y' in 0-1000 normalized image coordinates to click.")
    return (
        f"Goal: {spec['goal']}\n"
        f"{action}\n"
        "Every move must change the screen. No other text."
    )


def _max_tokens(spec: dict) -> int:
    ahead = int(spec.get("ahead") or 1)
    if spec["control"] == "keys":
        if spec.get("single"):
            return max(4, ahead * 2 + 2)
        return max(8, ahead * 6 + 2)
    if spec["control"] == "grid":
        return max(4, ahead * (len(str(spec["total"])) + 2) + 2)
    return max(12, ahead * 14)


def _make_checker(spec: dict):
    ahead = int(spec.get("ahead") or 1)
    if spec["control"] == "keys":
        choices = spec["choices"]
        single = bool(spec.get("single"))

        if ahead > 1:
            def check_keys_plan(text: str, final: bool):
                if not final:
                    return None
                raw = text.strip().lower()
                if not raw:
                    return None
                actions: list[str] = []
                for line in raw.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    if single:
                        for char in line:
                            if char in choices and len(actions) < ahead:
                                actions.append(choices[char])
                    else:
                        token = line.split()[0].strip(".,:;`'\"")
                        if token in choices and len(actions) < ahead:
                            actions.append(choices[token])
                    if len(actions) >= ahead:
                        break
                return actions or None

            return check_keys_plan

        def check_keys(text: str, final: bool):
            raw = text.strip().lower()
            if not raw:
                return None
            if single:
                for char in raw:
                    if char in choices:
                        return choices[char]
                return None
            line = raw.split("\n", 1)[0]
            token = line.split()[0] if line.split() else ""
            token = token.strip(".,:;`'\"")
            if token in choices:
                return choices[token]
            return None

        return check_keys
    if spec["control"] == "grid":
        total = spec["total"]
        width = len(str(total))

        if ahead > 1:
            def check_grid_plan(text: str, final: bool):
                if not final:
                    return None
                raw = text.strip()
                if not raw:
                    return None
                actions: list[str] = []
                for line in raw.splitlines():
                    found = re.search(r"\d+", line)
                    if not found:
                        continue
                    value = int(found.group(0))
                    if 1 <= value <= total and len(actions) < ahead:
                        actions.append(f"grid:{value}")
                    if len(actions) >= ahead:
                        break
                return actions or None

            return check_grid_plan

        def check_grid(text: str, final: bool):
            raw = text.strip()
            if not raw:
                return None
            line = raw.split("\n", 1)[0].strip()
            found = re.search(r"\d+", line)
            if not found:
                return None
            digits = found.group(0)
            complete = final or "\n" in raw or len(digits) >= width
            if not complete:
                return None
            if len(digits) > width and "\n" not in raw and not final:
                return None
            value = int(digits)
            if 1 <= value <= total:
                return f"grid:{value}"
            if final:
                first = int(digits[:width])
                if 1 <= first <= total:
                    return f"grid:{first}"
            return None

        return check_grid

    if ahead > 1:
        def check_click_plan(text: str, final: bool):
            if not final:
                return None
            raw = text.strip()
            if not raw:
                return None
            actions: list[str] = []
            for line in raw.splitlines():
                numbers = re.findall(r"-?\d+", line)
                if len(numbers) < 2:
                    continue
                x = max(0, min(1000, int(numbers[0])))
                y = max(0, min(1000, int(numbers[1])))
                actions.append(f"click:{x},{y}")
                if len(actions) >= ahead:
                    break
            return actions or None

        return check_click_plan

    def check_click(text: str, final: bool):
        raw = text.strip()
        if not raw:
            return None
        if "\n" not in raw and not final:
            return None
        numbers = re.findall(r"-?\d+", raw)
        if len(numbers) < 2:
            return None
        x = max(0, min(1000, int(numbers[0])))
        y = max(0, min(1000, int(numbers[1])))
        return f"click:{x},{y}"

    return check_click


def _openai_headers(target: dict) -> dict:
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {target['api_key']}",
        "Accept": "text/event-stream",
        "Connection": "keep-alive",
        "User-Agent": "Nexus/0.5",
    }


def _anthropic_headers(target: dict) -> dict:
    return {
        "Content-Type": "application/json",
        "x-api-key": target["api_key"],
        "Authorization": f"Bearer {target['api_key']}",
        "anthropic-version": "2023-06-01",
        "Accept": "text/event-stream",
        "Connection": "keep-alive",
        "User-Agent": "Nexus/0.5",
    }


def _payload_builder(target: dict, spec: dict, system_prompt: str):
    provider = target["provider"]
    model = target["model"]
    kind = target["kind"]
    level = thinking.fastest_level(provider, model, kind)
    think_params = thinking.build_params(provider, model, kind, level)
    max_tokens = _max_tokens(spec)
    active = thinking.thinking_active(think_params)
    if kind == "anthropic":
        def build(image_b64: str, feedback: str) -> bytes:
            payload = {
                "model": model,
                "max_tokens": max_tokens,
                "temperature": 1 if active else 0,
                "stream": True,
                "system": system_prompt,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": feedback},
                        {"type": "image", "source": {
                            "type": "base64", "media_type": "image/jpeg",
                            "data": image_b64}},
                    ],
                }],
                "stop_sequences": ["\n"],
            }
            # 多步预测模式需要模型输出多行动作，不能在第一行就截断
            if int(spec.get("ahead") or 1) > 1:
                payload.pop("stop_sequences", None)
            payload.update(think_params)
            return json.dumps(payload, ensure_ascii=False).encode("utf-8")

        url = LLMClient._anthropic_url(target["base_url"])
        headers = _anthropic_headers(target)
    else:
        def build(image_b64: str, feedback: str) -> bytes:
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": [
                        {"type": "text", "text": feedback},
                        {"type": "image_url", "image_url": {
                            "url": f"data:image/jpeg;base64,{image_b64}"}},
                    ]},
                ],
                "stream": True,
                "stream_options": {"include_usage": True},
                "temperature": 0,
                "stop": ["\n"],
            }
            # 多步预测模式需要模型输出多行动作，不能在第一行就截断
            if int(spec.get("ahead") or 1) > 1:
                payload.pop("stop", None)
            if provider == "mimo":
                payload["max_completion_tokens"] = max_tokens
            else:
                payload["max_tokens"] = max_tokens
            payload.update(think_params)
            return json.dumps(payload, ensure_ascii=False).encode("utf-8")

        url = f"{target['base_url'].rstrip('/')}/chat/completions"
        headers = _openai_headers(target)
    return build, headers, url, kind, level


def _reap_losers(race: _Race, grace: float) -> None:
    try:
        time.sleep(max(0.0, grace))
        race.abort_losers()
    except Exception:
        pass


def _hedge_step(pool: HedgePool, payload: bytes, headers: dict, checker,
                hedge: int, timeout: float, cancel=None,
                wave: int = 0, wave_ms: float = 25.0) -> dict:
    """车轮战：按波次持续投入请求，直到任意一路返回合法动作。"""
    total = max(1, int(hedge))
    wave_size = max(1, min(total, int(wave) if wave else total))
    gap = max(0.0, min(500.0, float(wave_ms))) / 1000.0
    race = _Race(total, checker)
    started = time.perf_counter()
    deadline = started + max(0.1, timeout)
    sent = 0
    next_wave = started
    result = None
    while True:
        if cancel is not None and cancel.is_set():
            race.finished = True
            race.abort_losers()
            result = {
                "ok": False, "cancelled": True, "action": None, "text": "",
                "error": "已停止",
                "sent": sent,
                "ms": max(1, int(round((time.perf_counter() - started) * 1000))),
            }
            break
        if race.event.is_set():
            race.finished = True
            if race.action is not None:
                # 获胜后给其他请求留足自然收尾时间，避免频繁重建 TLS 连接；
                # 仅切断仍卡在长尾上的极慢请求。
                threading.Thread(
                    target=_reap_losers, args=(race, 0.7), daemon=True,
                    name="nexus-hedge-reaper").start()
            else:
                race.abort_losers()
            result = {
                "ok": race.action is not None,
                "action": race.action,
                "text": race.text,
                "error": race.error,
                "sent": sent,
                "ms": max(1, int(round((time.perf_counter() - started) * 1000))),
            }
            break
        now = time.perf_counter()
        if now >= deadline:
            race.finished = True
            race.abort_losers()
            result = {
                "ok": False,
                "action": None,
                "text": "",
                "error": "模型响应超时",
                "timeout": True,
                "sent": sent,
                "ms": max(1, int(round((time.perf_counter() - started) * 1000))),
            }
            break
        if sent < total and now >= next_wave:
            batch = min(wave_size, total - sent)
            for _ in range(batch):
                pool.submit(race, payload, headers)
            sent += batch
            next_wave = now + gap
        wait_until = deadline
        if sent < total:
            wait_until = min(wait_until, next_wave)
        delay = wait_until - time.perf_counter()
        if delay <= 0:
            delay = 0.002
        race.event.wait(min(max(delay, 0.001), 0.02))
    return result or {
        "ok": False, "action": None, "text": "", "error": "模型响应超时",
        "timeout": True, "sent": sent,
        "ms": max(1, int(round((time.perf_counter() - started) * 1000))),
    }


def _action_to_step(spec: dict, action: str, region: list[int]) -> dict:
    rx, ry, rw, rh = region
    if spec["control"] == "keys":
        return {"kind": "keys", "keys": action}
    if spec["control"] == "grid":
        try:
            number = int(action.split(":", 1)[1])
        except (ValueError, IndexError):
            return {}
        rows, cols = spec["rows"], spec["cols"]
        row = (number - 1) // cols
        col = (number - 1) % cols
        x = rx + (col + 0.5) * rw / cols
        y = ry + (row + 0.5) * rh / rows
        return {"kind": "click", "x": int(round(x)), "y": int(round(y))}
    try:
        parts = action.split(":", 1)[1].split(",")
        nx, ny = int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return {}
    x = rx + nx / 1000.0 * rw
    y = ry + ny / 1000.0 * rh
    return {"kind": "click", "x": int(round(x)), "y": int(round(y))}


def run_reflex(config: Config, manager, args: dict, cancel=None,
               store=None, session_id: int = 0) -> dict:
    if not _REFLEX_LOCK.acquire(blocking=False):
        return {"ok": False, "error": "已有一个极速连续操作正在运行"}
    pool = None
    try:
        try:
            spec = _build_spec(args or {})
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            target = LLMClient(config).target()
            LLMClient._require_key(target)
        except LLMError as exc:
            return {"ok": False, "error": exc.message, "hint": exc.hint}
        except Exception as exc:
            return {"ok": False, "error": f"无法读取模型配置：{exc}"}
        checker = _make_checker(spec)
        system_prompt = _system_prompt(spec)
        build, headers, url, kind, level = _payload_builder(target, spec, system_prompt)
        frame_args = {
            "region": spec["region"],
            "max_width": spec["max_width"],
            "quality": spec["quality"],
        }
        started = time.perf_counter()
        frame = manager.fast_frame(frame_args)
        if not frame.get("ok"):
            return {"ok": False, "error": str(frame.get("error") or "无法获取初始画面")}
        try:
            current_bytes = open(frame["path"], "rb").read()
        except OSError as exc:
            return {"ok": False, "error": f"读取画面失败：{exc}"}
        region = frame.get("region") or [
            0, 0, int(frame.get("screen_w") or 0), int(frame.get("screen_h") or 0)]
        if len(region) < 4 or region[2] <= 0 or region[3] <= 0:
            return {"ok": False, "error": "画面区域无效"}
        hedge = spec["hedge"]
        workers = max(96, min(192, hedge * 3))
        try:
            pool = HedgePool(url, headers, kind=kind, workers=workers, timeout=6.0)
        except Exception as exc:
            return {"ok": False, "error": f"无法初始化极速请求连接：{exc}"}
        loop_started = time.perf_counter()
        deadline = loop_started + spec["duration_ms"] / 1000.0
        steps = 0
        invalid_attempts = 0
        identical = 0
        previous_bytes = current_bytes
        stop_reason = "duration"
        error = ""
        decision_ms_list: list[int] = []
        io_ms_list: list[int] = []
        step_ms_list: list[int] = []
        guest_action: list[int] = []
        guest_capture: list[int] = []
        guest_encode: list[int] = []
        guest_step: list[int] = []
        last_action = ""
        feedback = "Frame."
        blocked: list[str] = []
        trace: list[dict] = []
        current_frame = frame
        last_region = region
        loop_ended = loop_started
        # 多步预测：ahead>1 时模型一次响应可给出多步动作（发挥输出速度快的优势），
        # 这里逐步执行并在每步抓帧校验；画面未按预期变化就丢弃剩余预测、重看画面。
        plan: list[str] = []
        plan_size = 0
        plan_ms = 0
        plan_text = ""
        while True:
            if cancel is not None and cancel.is_set():
                stop_reason = "cancelled"
                break
            remaining = deadline - time.perf_counter()
            if remaining <= 0.12:
                stop_reason = "duration"
                break
            if spec["max_steps"] and steps >= spec["max_steps"]:
                stop_reason = "max_steps"
                break
            step_started = time.perf_counter()
            if not plan:
                image_b64 = base64.b64encode(current_bytes).decode("ascii")
                payload = build(image_b64, feedback)
                decision = _hedge_step(
                    pool, payload, headers, checker, hedge,
                    timeout=max(0.5, min(2.5, remaining)), cancel=cancel,
                    wave=spec["wave"], wave_ms=spec["wave_ms"])
                if not decision["ok"]:
                    invalid_attempts += 1
                    if cancel is not None and cancel.is_set():
                        stop_reason = "cancelled"
                        break
                    if invalid_attempts >= 2 or remaining < 0.6:
                        error = str(decision.get("error") or "模型没有返回有效动作")
                        stop_reason = "error"
                        break
                    time.sleep(0.05)
                    continue
                raw_action = decision["action"]
                if isinstance(raw_action, (list, tuple)):
                    plan = [str(a) for a in raw_action if a][:spec.get("ahead", 1)]
                else:
                    plan = [str(raw_action)]
                if not plan:
                    invalid_attempts += 1
                    if invalid_attempts >= 2 or remaining < 0.6:
                        error = "模型没有返回有效动作"
                        stop_reason = "error"
                        break
                    time.sleep(0.05)
                    continue
                invalid_attempts = 0
                plan_size = len(plan)
                plan_ms = int(decision.get("ms") or 0)
                plan_text = str(decision.get("text") or "").strip()
            action = plan.pop(0)
            planned = bool(plan)
            decision_ms = int(round(plan_ms / max(1, plan_size)))
            decision_ms_list.append(decision_ms)
            step_params = {
                "region": spec["region"],
                "max_width": spec["max_width"],
                "quality": spec["quality"],
                "settle_ms": spec["settle_ms"],
            }
            mapping = _action_to_step(spec, action, last_region)
            if not mapping:
                error = f"无法映射动作：{action}"
                stop_reason = "error"
                break
            step_params.update(mapping)
            io_started = time.perf_counter()
            step_result = manager.fast_step(step_params)
            io_ms = max(1, int(round((time.perf_counter() - io_started) * 1000)))
            io_ms_list.append(io_ms)
            if not step_result.get("ok"):
                error = str(step_result.get("error") or "模型电脑执行动作失败")
                stop_reason = "error"
                break
            try:
                next_bytes = open(step_result["path"], "rb").read()
            except OSError as exc:
                error = f"读取新画面失败：{exc}"
                stop_reason = "error"
                break
            steps += 1
            invalid_attempts = 0
            last_action = action
            current_frame = step_result
            last_region = step_result.get("region") or last_region
            changed = next_bytes != previous_bytes
            if changed:
                identical = 0
            else:
                identical += 1
                # 画面没有变化：丢弃本次预测的剩余动作，下一轮重新看画面决策
                plan.clear()
            previous_bytes = next_bytes
            current_bytes = next_bytes
            if changed:
                blocked.clear()
                feedback = "Frame."
            else:
                if spec["control"] == "keys":
                    label = action
                elif spec["control"] == "grid":
                    label = "cell " + action.split(":", 1)[-1]
                else:
                    label = "click " + action.split(":", 1)[-1].replace(",", " ")
                if label not in blocked:
                    blocked.append(label)
                if len(blocked) > 4:
                    del blocked[:-4]
                if spec["control"] == "keys":
                    feedback = (f"Frame. Blocked: {', '.join(blocked)}. "
                                "Choose a direction not blocked.")
                else:
                    feedback = (f"Frame. No change from: {', '.join(blocked)}. "
                                "Choose a different target.")
            if len(trace) < 600:
                trace.append({
                    "step": steps,
                    "at_ms": int(round((time.perf_counter() - loop_started) * 1000)),
                    "model_text": plan_text,
                    "action": action,
                    "decision_ms": decision_ms,
                    "io_ms": io_ms,
                    "changed": bool(changed),
                    "blocked": list(blocked),
                    "planned": planned,
                })
            step_ms_list.append(max(1, int(round((time.perf_counter() - step_started) * 1000))))
            for source, bucket in (
                ("action_ms", guest_action), ("capture_ms", guest_capture),
                ("encode_ms", guest_encode), ("step_rpc_ms", guest_step),
            ):
                value = step_result.get(source)
                if isinstance(value, (int, float)):
                    bucket.append(int(value))
            all_blocked = (spec["control"] == "keys"
                           and len(blocked) >= len(spec["choices"]))
            if all_blocked or (spec["stall_steps"] and identical >= spec["stall_steps"]):
                stop_reason = "stalled"
                break
        loop_ended = time.perf_counter()
        loop_ms = max(1, int(round((loop_ended - loop_started) * 1000)))
        pool.close(wait=0.6)
        usage, confirmed, issued = pool.usage_report()
        missing = max(0, issued - confirmed)
        if missing:
            if confirmed > 0:
                avg_input = usage["input"] / confirmed
                avg_cache = usage["cache_read"] / confirmed
                avg_output = usage["output"] / confirmed
            else:
                avg_input, avg_cache, avg_output = 230.0, 0.0, 1.0
            usage["input"] += int(round(avg_input * missing))
            usage["cache_read"] += int(round(avg_cache * missing))
            usage["output"] += int(round(max(1.0, avg_output) * missing))
            usage["total"] = (usage["input"] + usage["cache_read"]
                              + usage["cache_write"] + usage["output"])
            usage["estimated_requests"] = missing
        elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        apm = int(round(steps * 60000.0 / loop_ms)) if steps else 0
        wall_apm = int(round(steps * 60000.0 / elapsed_ms)) if steps else 0
        avg_step = int(round(loop_ms / steps)) if steps else 0
        avg_decision = (int(round(sum(decision_ms_list) / len(decision_ms_list)))
                        if decision_ms_list else 0)
        avg_io = (int(round(sum(io_ms_list) / len(io_ms_list)))
                  if io_ms_list else 0)

        def _avg(values: list[int]) -> int:
            return int(round(sum(values) / len(values))) if values else 0

        payload_result = {
            "ok": stop_reason != "error" or steps > 0,
            "control": spec["control"],
            "steps": steps,
            "loop_ms": loop_ms,
            "elapsed_ms": elapsed_ms,
            "actions_per_minute": apm,
            "wall_actions_per_minute": wall_apm,
            "avg_step_ms": avg_step,
            "avg_decision_ms": avg_decision,
            "decision_min_ms": min(decision_ms_list) if decision_ms_list else 0,
            "decision_max_ms": max(decision_ms_list) if decision_ms_list else 0,
            "avg_io_ms": avg_io,
            "guest_action_ms": _avg(guest_action),
            "guest_capture_ms": _avg(guest_capture),
            "guest_encode_ms": _avg(guest_encode),
            "guest_step_ms": _avg(guest_step),
            "hedge": hedge,
            "wave": spec["wave"],
            "wave_ms": spec["wave_ms"],
            "ahead": spec.get("ahead", 1),
            "requests": int(pool.issued),
            "stop_reason": stop_reason,
            "cancelled": stop_reason == "cancelled",
            "last_action": last_action,
            "usage": usage,
            "level": level,
            "provider": str(target["provider"]),
            "model": str(target["model"]),
            "trace": trace,
        }
        if error:
            payload_result["error"] = error
            payload_result["output"] = (
                f"极速连续操作中止：{steps} 步，{apm} 次/分钟，{error}")
        else:
            payload_result["output"] = (
                f"极速连续操作完成：{steps} 步，{apm} 次/分钟"
                f"（平均 {avg_step} ms/步，模型 {avg_decision} ms，执行与抓帧 {avg_io} ms，"
                f"停止原因：{stop_reason}）")
        try:
            image_bytes = open(current_frame["path"], "rb").read()
            payload_result["image_base64"] = base64.b64encode(image_bytes).decode("ascii")
            payload_result["image_mime"] = "image/jpeg"
            payload_result["frame"] = {
                "relative": current_frame.get("relative") or "",
                "width": current_frame.get("width"),
                "height": current_frame.get("height"),
                "bytes": len(image_bytes),
            }
        except (OSError, KeyError):
            pass
        if store is not None and any(usage.values()):
            try:
                store.add_usage_event(
                    usage, session_id=session_id or None,
                    kind="computer:reflex",
                    provider=str(target["provider"]), model=str(target["model"]))
            except Exception:
                pass
        runtime_audit.event(
            "computer_reflex", "done",
            control=spec["control"], steps=steps, loop_ms=loop_ms,
            actions_per_minute=apm, avg_step_ms=avg_step,
            avg_decision_ms=avg_decision, avg_io_ms=avg_io,
            hedge=hedge, requests=int(pool.issued), stop_reason=stop_reason,
            error=error[:200], tokens=int(usage.get("total") or 0),
            provider=str(target["provider"]), model=str(target["model"]),
        )
        return payload_result
    finally:
        if pool is not None:
            try:
                pool.close(wait=0.2)
            except Exception:
                pass
        _REFLEX_LOCK.release()

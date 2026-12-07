"""运行在模型电脑内部的 Nexus 控制代理。

该入口由 Nexus.exe --sandbox-agent 调起，不读取宿主配置、数据库或密钥。
它只监听本次映射目录中的请求文件，并把执行结果写回 control/responses。
"""
from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from ctypes import wintypes
from pathlib import Path

from .sandbox_proto import append_jsonl, atomic_json, read_json, read_jsonl


_CREATE_NO_WINDOW = 0x08000000
_MAX_OUTPUT = 12000


def _decode_output(raw: bytes) -> tuple[str, str]:
    """Decode redirected child output. Node/Python commonly emit UTF-8 while
    native Windows tools use the OEM code page, so UTF-8 must be tried first."""
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("mbcs", "replace"), "mbcs"
    except LookupError:
        return raw.decode("utf-8", "replace"), "utf-8-replace"


def _popen_command_line(cmd: list[str]) -> str | None:
    """Build a raw command line for CMD /C instead of CRT-escaping quotes.

    ``subprocess.list2cmdline`` turns embedded quotes into ``\\\"`` for the
    C runtime parser. CMD does not interpret those escapes the same way and
    can strip PowerShell ``$_`` or split ``&`` expressions. The text after
    /C must reach CMD verbatim.
    """
    if len(cmd) < 2 or Path(cmd[0]).name.lower() not in ("cmd", "cmd.exe"):
        return None
    lower = [str(item).lower() for item in cmd[1:]]
    markers = [index for index, item in enumerate(lower) if item in ("/c", "/k")]
    if not markers:
        return None
    marker = markers[0] + 1
    head = subprocess.list2cmdline(cmd[:marker + 1])
    rest = [str(item) for item in cmd[marker + 1:]]
    if not rest:
        return head
    tail = rest[0] if len(rest) == 1 else subprocess.list2cmdline(rest)
    if "/s" in lower[:markers[0]]:
        # /S strips the first and last quote of the /C string. An outer pair
        # preserves quotes around a quoted executable path and its args.
        tail = '"' + tail + '"'
    return head + " " + tail


class GuestAgent:
    def __init__(self, exchange: Path):
        self.exchange = exchange
        self.control = exchange / "control"
        self.requests = self.control / "requests"
        self.responses = self.control / "responses"
        self.out = exchange / "out"
        self.work = exchange / "work"
        self.payload = exchange / "payload"
        for path in (self.requests, self.responses, self.out, self.work):
            path.mkdir(parents=True, exist_ok=True)
        self.started = time.time()
        self._stop = threading.Event()
        self._uia_initialized = False
        self._inflight: set[str] = set()
        self._inflight_lock = threading.Lock()
        self._seen_ids: set[str] = set()
        self._response_lock = threading.Lock()
        self._log_lock = threading.Lock()
        self._scan_count = 0
        self._dispatch_count = 0
        self._loop_errors = 0
        self._last_error = ""
        self._last_scan_at = 0.0
        from .sandbox_video import GuestVideoStreamer
        self.video = GuestVideoStreamer(self.control, self.log)
        self.window_diagnostics = None

    def log(self, message: str) -> None:
        """最好努力写入本次控制目录；目录随沙箱关闭删除，不长期留存。"""
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n"
        try:
            with self._log_lock:
                with (self.control / "agent.log").open(
                        "a", encoding="utf-8") as stream:
                    stream.write(line)
        except OSError:
            pass

    # ---------------- 基础 ----------------
    @staticmethod
    def display_info() -> dict:
        """客户机当前桌面的物理像素尺寸，供宿主等比显示远程画面。"""
        try:
            user32 = ctypes.windll.user32
            return {
                "width": int(user32.GetSystemMetrics(0) or 0),
                "height": int(user32.GetSystemMetrics(1) or 0),
                "virtual_left": int(user32.GetSystemMetrics(76) or 0),
                "virtual_top": int(user32.GetSystemMetrics(77) or 0),
                "virtual_width": int(user32.GetSystemMetrics(78) or 0),
                "virtual_height": int(user32.GetSystemMetrics(79) or 0),
            }
        except Exception:
            return {"width": 0, "height": 0}

    def heartbeat_loop(self) -> None:
        path = self.control / "heartbeat.json"
        while not self._stop.is_set():
            try:
                atomic_json(path, {
                    "ok": True,
                    "pid": os.getpid(),
                    "display": self.display_info(),
                    "uptime": round(time.time() - self.started, 1),
                    "time": time.time(),
                    "scans": self._scan_count,
                    "dispatched": self._dispatch_count,
                    "loop_errors": self._loop_errors,
                    "last_error": self._last_error[-500:],
                    "last_scan_age": round(time.time() - self._last_scan_at, 2)
                    if self._last_scan_at else None,
                    "threads": threading.active_count(),
                })
            except OSError:
                pass
            self._stop.wait(2.0)

    def task(self) -> dict:
        data = (read_json(self.payload / "computer.json")
                or read_json(self.payload / "test-task.json") or {})
        return {
            "ok": True,
            "task": str(data.get("task") or ""),
            "inputs": data.get("inputs") or [],
            "directories": data.get("directories") or [],
            "work_dir": r"C:\NexusExchange\work",
            "out_dir": r"C:\NexusExchange\out",
            "payload_dir": r"C:\NexusExchange\payload",
            "tools_dir": r"C:\NexusTools",
            "hint": "项目位于 work/projects；Node.js 与 Python 位于 C:\\NexusTools。可在客户机内自由管理文件、运行程序和操作界面。",
        }

    def disk_space(self) -> dict:
        usage = shutil.disk_usage("C:\\")
        return {
            "ok": True,
            "total_gb": round(usage.total / (1024 ** 3), 2),
            "free_gb": round(usage.free / (1024 ** 3), 2),
            "used_gb": round(usage.used / (1024 ** 3), 2),
        }

    def environment(self) -> dict:
        try:
            import uiautomation as auto
            auto.SetGlobalSearchTimeout(1.0)
            uia = True
        except Exception:
            uia = False
        return {
            "ok": True,
            "pid": os.getpid(),
            "python": platform.python_version(),
            "windows": platform.platform(),
            "uiautomation": uia,
            "exchange": str(self.exchange),
            "computer": os.environ.get("COMPUTERNAME", ""),
            "user": os.environ.get("USERNAME", ""),
        }

    # ---------------- 进程 ----------------
    def exec(self, params: dict) -> dict:
        program = str(params.get("program") or "").strip()
        command = str(params.get("command") or "").strip()
        args = params.get("args") or []
        if isinstance(args, str):
            args = [args]
        if not isinstance(args, list):
            return {"ok": False, "error": "args 必须是字符串数组"}
        args = [str(item) for item in args][:200]
        if not program and command:
            program = os.environ.get("COMSPEC") or "cmd.exe"
            args = ["/d", "/s", "/c", command] + args
        if not program:
            return {"ok": False, "error": "缺少 program 或 command"}
        cwd_text = str(params.get("cwd") or r"C:\NexusExchange\work").strip()
        cwd = Path(cwd_text)
        if not cwd.is_dir():
            cwd = self.work
        try:
            timeout = max(1, min(300, int(params.get("timeout") or 90)))
        except (TypeError, ValueError):
            timeout = 90
        wait = bool(params.get("wait", True))
        env = os.environ.copy()
        tools = r"C:\NexusTools"
        env["PATH"] = ";".join([
            rf"{tools}\node",
            rf"{tools}\node\node_modules\npm\bin",
            rf"{tools}\python",
            rf"{tools}\python\Scripts",
            env.get("PATH", ""),
        ])
        env.setdefault("PYTHONUTF8", "1")
        # Windows 上 npm/npx/pip 等入口可能是 .cmd/.bat，不能直接用
        # CreateProcess 启动；统一交给 CMD 执行并保留参数边界。
        if Path(program).suffix.lower() in (".cmd", ".bat") or (
                not Path(program).suffix and program.lower() in
                ("npm", "npx", "pnpm", "yarn", "pip")):
            command_line = subprocess.list2cmdline([program] + args)
            program = os.environ.get("COMSPEC") or "cmd.exe"
            args = ["/d", "/s", "/c", command_line]
        # CreateProcess 只用调用方自身的 PATH 查找可执行文件，不读取上面传入的
        # env；因此 node/python/pip 这类裸名称会报 WinError 2。先按客户机 PATH
        # 解析成绝对路径，保证工具说明里的“PATH 已包含 C:\NexusTools”成立。
        if not os.path.dirname(program):
            program = shutil.which(program, path=env["PATH"]) or program
        cmd = [program] + args
        command_line = _popen_command_line(cmd)
        started = time.time()
        if not wait:
            try:
                proc = subprocess.Popen(
                    command_line or cmd, cwd=str(cwd), close_fds=True, env=env,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
                return {"ok": True, "pid": proc.pid, "waited": False,
                        "output": f"已在沙箱内启动进程 pid={proc.pid}"}
            except OSError as exc:
                return {"ok": False, "error": f"启动失败：{exc}"}
        log_path = self.work / f"process-{int(started)}-{uuid.uuid4().hex[:4]}.log"
        try:
            with log_path.open("wb") as log:
                proc = subprocess.Popen(
                    command_line or cmd, cwd=str(cwd), stdout=log,
                    stderr=subprocess.STDOUT, env=env,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
        except OSError as exc:
            return {"ok": False, "error": f"启动失败：{exc}"}
        timed_out = False
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            code = None
            try:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True, timeout=15,
                    creationflags=_CREATE_NO_WINDOW,
                )
            except Exception:
                try:
                    proc.kill()
                except OSError:
                    pass
            try:
                code = proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                code = None
        try:
            output_bytes = log_path.stat().st_size
            # 只读取有界尾部，避免失控命令产生数 GB 日志时把整个文件载入内存。
            tail_bytes = max(_MAX_OUTPUT * 4, 49152)
            with log_path.open("rb") as stream:
                if output_bytes > tail_bytes:
                    stream.seek(-tail_bytes, os.SEEK_END)
                    raw = stream.read()
                    # 从 UTF-8/多字节字符中间开始时丢掉第一个不完整行。
                    raw = raw.split(b"\n", 1)[-1]
                    bytes_truncated = True
                else:
                    raw = stream.read()
                    bytes_truncated = False
        except OSError:
            raw = b""
            output_bytes = 0
            bytes_truncated = False
        text, output_encoding = _decode_output(raw)
        total_chars = None if bytes_truncated else len(text)
        truncated = bytes_truncated or len(text) > _MAX_OUTPUT
        if len(text) > _MAX_OUTPUT:
            text = text[-_MAX_OUTPUT:]
        result = {
            "ok": bool(code == 0 and not timed_out),
            "exit_code": code,
            "timed_out": timed_out,
            "duration_ms": int((time.time() - started) * 1000),
            "log": str(log_path),
            "output_encoding": output_encoding,
            "output_bytes": output_bytes,
            "output_chars": total_chars,
            "truncated": truncated,
            "output": text or ("进程已结束，无输出" if code == 0 else f"进程退出码 {code}"),
            "error": ("执行超时，已结束进程树" if timed_out else
                      ("" if code == 0 else f"进程退出码 {code}")),
        }
        if truncated:
            size_note = (f"完整日志至少有 {output_bytes} 字节，" if bytes_truncated
                         else f"完整输出共 {total_chars} 字符，")
            result["hint"] = (
                f"{size_note}当前仅返回末尾最多 {_MAX_OUTPUT} 字符；"
                f"完整日志在客户机 {log_path}。小于 10MB 时可用 computer_files "
                f"action=read path={log_path} offset=0 limit=100000 分段读取；"
                "更大的日志请用 computer_exec 过滤关键行。"
            )
        return result

    # ---------------- UI 自动化 ----------------
    def _uia(self):
        from app.core.tools import desktop_tools as dt

        if not self._uia_initialized:
            try:
                import comtypes
                comtypes.CoInitialize()
            except Exception:
                pass
            self._uia_initialized = True
        auto = dt._uia()
        auto.SetGlobalSearchTimeout(1.2)
        return dt, auto

    def ui_windows(self) -> dict:
        dt, auto = self._uia()
        with dt._lock:
            items = dt._list_windows(auto)
        lines = []
        for idx, item in enumerate(items, 1):
            flags = []
            if item.get("active"):
                flags.append("当前")
            if item.get("minimized"):
                flags.append("最小化")
            if item.get("blocked"):
                flags.append("禁止操作")
            tail = f" [{'/'.join(flags)}]" if flags else ""
            lines.append(
                f"{idx}. {item['title']} | {item['proc'] or '未知程序'} | "
                f"{item['w']}x{item['h']} | hwnd={item['hwnd']}{tail}"
            )
        return {"ok": True, "items": items,
                "output": "\n".join(lines) or "沙箱中没有找到可见窗口"}

    def ui_tree(self, params: dict) -> dict:
        dt, auto = self._uia()
        depth = max(1, min(int(params.get("depth") or 3), dt.READ_DEPTH))
        max_nodes = max(20, min(int(params.get("max_nodes") or 80), dt.MAX_TREE_NODES))
        with dt._lock:
            root = dt._window(params.get("hwnd"), auto)
            dt._check_root(root)
            result = dt._tree(root, depth, max_nodes, str(params.get("path") or ""))
            window = (root.Name or "").strip()[:60]
        result["window"] = window
        return result

    def ui_find(self, params: dict) -> dict:
        dt, auto = self._uia()
        name = str(params.get("name") or "").strip()
        ctype = str(params.get("control_type") or "").strip()
        aid = str(params.get("automation_id") or "").strip()
        cls = str(params.get("class_name") or "").strip()
        if not any((name, ctype, aid, cls)):
            return {"ok": False, "error": "请至少提供 name / control_type / automation_id / class_name 之一"}
        max_results = max(1, min(int(params.get("max_results") or 10), 30))
        max_depth = max(1, min(int(params.get("depth") or dt.READ_DEPTH), dt.READ_DEPTH))
        with dt._lock:
            root = dt._window(params.get("hwnd"), auto)
            dt._check_root(root)
            result = dt._find(root, name, ctype, aid, cls, bool(params.get("exact")),
                              max_results, max_depth)
            window = (root.Name or "").strip()[:60]
        result["window"] = window
        return result

    def pointer_act(self, params: dict) -> dict:
        """按屏幕坐标操作，适用于画布、游戏和自绘界面。"""
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
        action = str(params.get("action") or "click").lower()
        if action not in ("move", "click", "double_click", "right_click",
                          "down", "up", "wheel", "drag"):
            return {"ok": False, "error": f"不支持的指针动作：{action}"}
        user32 = ctypes.windll.user32
        user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        user32.SetCursorPos.restype = wintypes.BOOL
        x = int(params.get("x") or 0)
        y = int(params.get("y") or 0)
        screen_w = int(user32.GetSystemMetrics(0) or 0)
        screen_h = int(user32.GetSystemMetrics(1) or 0)
        if action == "drag":
            x2 = int(params.get("x2") or x)
            y2 = int(params.get("y2") or y)
        else:
            x2, y2 = x, y
        # 所有输入都通过客户机自身的 user32 发送；宿主不会收到这些事件。
        user32.SetCursorPos(x, y)
        MOUSEEVENTF_LEFTDOWN = 0x0002
        MOUSEEVENTF_LEFTUP = 0x0004
        MOUSEEVENTF_RIGHTDOWN = 0x0008
        MOUSEEVENTF_RIGHTUP = 0x0010
        MOUSEEVENTF_WHEEL = 0x0800
        if action in ("click", "double_click", "down", "drag"):
            user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            if action in ("click", "double_click"):
                user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            if action == "double_click":
                user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        elif action == "up":
            user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        elif action == "right_click":
            user32.mouse_event(MOUSEEVENTF_RIGHTDOWN, 0, 0, 0, 0)
            user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
        elif action == "wheel":
            delta = max(-2400, min(2400, int(params.get("delta") or -120)))
            user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
        if action == "drag":
            steps = max(2, min(60, int(params.get("steps") or 12)))
            for index in range(1, steps + 1):
                cx = round(x + (x2 - x) * index / steps)
                cy = round(y + (y2 - y) * index / steps)
                user32.SetCursorPos(cx, cy)
                time.sleep(0.015)
            user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        event = {
            "action": action, "x": x2 if action == "drag" else x,
            "y": y2 if action == "drag" else y,
            "screen_w": screen_w, "screen_h": screen_h,
            "at": time.time(),
        }
        atomic_json(self.control / "last-action.json", event)
        return {"ok": True, "action": action,
                "pointer": {"x": event["x"], "y": event["y"],
                            "screen_w": screen_w, "screen_h": screen_h},
                "output": f"已在模型电脑内执行 {action}"}

    def keyboard_act(self, params: dict) -> dict:
        """向客户机前台窗口发送全局快捷键，无需先定位 UIA 控件。"""
        user32 = ctypes.windll.user32
        key_map = {
            "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B,
            "escape": 0x1B, "space": 0x20, "backspace": 0x08, "delete": 0x2E,
            "del": 0x2E, "home": 0x24, "end": 0x23, "pgup": 0x21, "pgdn": 0x22,
            "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
            "insert": 0x2D, "printscreen": 0x2C,
            "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10,
            "win": 0x5B, "windows": 0x5B, "super": 0x5B,
        }
        for index in range(1, 25):
            key_map[f"f{index}"] = 0x70 + index - 1
        raw = str(params.get("keys") or "").strip().lower()
        if not raw:
            return {"ok": False, "error": "缺少 keys，例如 win+r 或 ctrl+shift+esc"}
        chords = [item for item in raw.replace(",", " ").split() if item]
        executed = []
        for chord in chords[:12]:
            names = [part for part in chord.split("+") if part]
            vks = []
            for name in names:
                if len(name) == 1 and name.isalnum():
                    vks.append(ord(name.upper()))
                elif name in key_map:
                    vks.append(key_map[name])
                else:
                    return {"ok": False, "error": f"不支持的按键：{name}"}
            modifiers = vks[:-1]
            main_key = vks[-1]
            for vk in modifiers:
                user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(main_key, 0, 0, 0)
            user32.keybd_event(main_key, 0, 0x0002, 0)
            for vk in reversed(modifiers):
                user32.keybd_event(vk, 0, 0x0002, 0)
            executed.append(chord)
            time.sleep(0.12)
        return {"ok": True, "keys": " ".join(executed),
                "output": f"已在模型电脑内发送快捷键：{' '.join(executed)}"}

    def files(self, params: dict) -> dict:
        """客户机内文件操作；调用方已明确授予模型电脑内的完整工作权限。"""
        action = str(params.get("action") or "list").lower()
        raw = str(params.get("path") or r"C:\NexusExchange\work").strip()
        path = Path(raw)
        try:
            if action == "list":
                if not path.is_dir():
                    return {"ok": False, "error": f"目录不存在：{path}"}
                try:
                    offset = max(0, int(params.get("offset") or 0))
                    limit = max(1, min(500, int(params.get("limit") or 500)))
                except (TypeError, ValueError):
                    return {"ok": False, "error": "offset/limit 必须是整数"}
                entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
                selected = entries[offset:offset + limit]
                items = []
                for entry in selected:
                    stat = entry.stat()
                    items.append({
                        "name": entry.name, "path": str(entry),
                        "dir": entry.is_dir(), "size": 0 if entry.is_dir() else stat.st_size,
                        "mtime": stat.st_mtime,
                    })
                end = offset + len(items)
                has_more = end < len(entries)
                result = {"ok": True, "path": str(path), "items": items,
                          "total": len(entries), "offset": offset,
                          "returned": len(items), "has_more": has_more,
                          "truncated": has_more,
                          "next_offset": end if has_more else None}
                if has_more:
                    result["hint"] = f"目录共 {len(entries)} 项；继续列出请传 offset={end}。"
                return result
            if action == "read":
                if not path.is_file():
                    return {"ok": False, "error": f"文件不存在：{path}"}
                try:
                    offset = max(0, int(params.get("offset") or 0))
                    limit = max(1, min(100000, int(params.get("limit") or 20000)))
                except (TypeError, ValueError):
                    return {"ok": False, "error": "offset/limit 必须是整数"}
                if path.stat().st_size > 10_000_000:
                    return {"ok": False, "error": "文件超过 10MB，请先用 computer_exec 提取关键内容或分段复制"}
                raw = path.read_bytes()
                encoding = str(params.get("encoding") or "auto").lower()
                if encoding == "mbcs":
                    text = raw.decode("mbcs", "replace")
                    used_encoding = "mbcs"
                else:
                    text, used_encoding = _decode_output(raw)
                total_chars = len(text)
                if offset >= total_chars and total_chars:
                    return {"ok": False, "path": str(path), "offset": offset,
                            "total_chars": total_chars,
                            "error": f"offset 超出文件长度：共 {total_chars} 个字符",
                            "hint": "从 offset=0 开始，或使用小于 total_chars 的 offset。"}
                content = text[offset:offset + limit]
                end = offset + len(content)
                has_more = end < total_chars
                result = {
                    "ok": True, "path": str(path), "encoding": used_encoding,
                    "content": content, "offset": offset, "end": end,
                    "total_chars": total_chars, "returned_chars": len(content),
                    "has_more": has_more, "truncated": has_more,
                    "next_offset": end if has_more else None,
                }
                if has_more:
                    result["hint"] = (f"文件共 {total_chars} 字符，本次返回到 {end}；"
                                      f"续读请传 offset={end}、limit={limit}。")
                return result
            if action == "write":
                path.parent.mkdir(parents=True, exist_ok=True)
                content = str(params.get("content") or "")
                if len(content) > 2_000_000:
                    return {"ok": False, "error": "单次写入内容超过 200 万字符"}
                encoding = "utf-8" if str(params.get("encoding") or "utf-8").lower() != "mbcs" else "mbcs"
                path.write_text(content, encoding=encoding)
                return {"ok": True, "path": str(path), "bytes": path.stat().st_size}
            if action == "mkdir":
                path.mkdir(parents=True, exist_ok=True)
                return {"ok": True, "path": str(path)}
            if action in ("copy", "move", "delete"):
                destination = Path(str(params.get("destination") or "").strip())
                if action == "delete":
                    if path == Path(path.root):
                        return {"ok": False, "error": "不允许删除驱动器根目录"}
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
                    return {"ok": True, "deleted": str(path)}
                if not str(destination):
                    return {"ok": False, "error": "缺少 destination"}
                destination.parent.mkdir(parents=True, exist_ok=True)
                if action == "copy":
                    if path.is_dir():
                        shutil.copytree(path, destination, dirs_exist_ok=True)
                    else:
                        shutil.copy2(path, destination)
                else:
                    shutil.move(str(path), str(destination))
                return {"ok": True, "path": str(destination), "source": str(path)}
            return {"ok": False, "error": f"不支持的文件动作：{action}"}
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": f"文件操作失败：{exc}"}

    def ui_act(self, params: dict) -> dict:
        dt, auto = self._uia()
        action = str(params.get("action") or "click").lower()
        if action not in ("click", "double_click", "right_click", "focus",
                          "invoke", "set_text", "send_keys"):
            return {"ok": False, "error": f"不支持的动作：{action}"}
        with dt._lock:
            root = dt._window(params.get("hwnd"), auto)
            dt._check_root(root)
            ctrl = dt._resolve(root, str(params.get("path") or ""))
            info = {
                "window": (root.Name or "").strip()[:60],
                "control": (ctrl.Name or "").strip()[:80],
                "type": dt._type_name(ctrl),
            }
            rect = dt._rect(ctrl)
            screen_w = int(ctypes.windll.user32.GetSystemMetrics(0) or 0)
            screen_h = int(ctypes.windll.user32.GetSystemMetrics(1) or 0)
            event = {
                "action": action,
                "hwnd": int(params.get("hwnd") or 0),
                "window": info["window"],
                "control": info["control"] or info["type"],
                "x": rect[0] + rect[2] // 2 if rect[2] > 0 else 0,
                "y": rect[1] + rect[3] // 2 if rect[3] > 0 else 0,
                "screen_w": screen_w,
                "screen_h": screen_h,
                "at": time.time(),
            }
            atomic_json(self.control / "last-action.json", event)
            dt._activate(int(params.get("hwnd")))
            if action == "click":
                ctrl.Click()
            elif action == "double_click":
                ctrl.DoubleClick()
            elif action == "right_click":
                ctrl.RightClick()
            elif action == "focus":
                ctrl.SetFocus()
            elif action == "invoke":
                try:
                    ctrl.GetInvokePattern().Invoke()
                except Exception:
                    ctrl.Click()
            elif action == "set_text":
                text = str(params.get("text") or "")[:dt.MAX_TEXT]
                if not text:
                    return {"ok": False, "error": "缺少 text"}
                done = False
                try:
                    ctrl.GetValuePattern().SetValue(text)
                    done = True
                except Exception:
                    pass
                if not done:
                    ctrl.SetFocus()
                    auto.SendKeys("{Ctrl}a")
                    auto.SendKeys(text.replace("{", "{{}").replace("}", "{}}"))
                info["text"] = text[:120]
            elif action == "send_keys":
                keys = str(params.get("keys") or "").strip().lower()
                if not keys:
                    return {"ok": False, "error": "缺少 keys"}
                tokens = [token for token in keys.replace(",", " ").split() if token]
                unknown = [token for token in tokens if token not in dt.KEY_MAP]
                if unknown:
                    return {"ok": False,
                            "error": f"不支持的按键：{', '.join(unknown)}"}
                ctrl.SetFocus()
                auto.SendKeys("".join(dt.KEY_MAP[token] for token in tokens))
                info["keys"] = " ".join(tokens)
        return {"ok": True, "action": action, "control": info,
                "pointer": {"x": event["x"], "y": event["y"],
                            "screen_w": event["screen_w"], "screen_h": event["screen_h"]},
                "output": f"已在沙箱「{info['window']}」执行 {action}"}

    def screenshot(self, params: dict) -> dict:
        from PIL import ImageGrab

        hwnd = int(params.get("hwnd") or 0)
        method = "screen"
        if hwnd:
            dt, auto = self._uia()
            ctrl = auto.ControlFromHandle(hwnd)
            if ctrl is None:
                return {"ok": False, "error": f"窗口不存在：{hwnd}"}
            root = ctrl
            dt._check_root(root)
            x, y, w, h = dt._window_bounds(hwnd)
            if w <= 2 or h <= 2:
                return {"ok": False, "error": "窗口尺寸无效，可能仍在最小化"}
            image = dt._print_window(hwnd, w, h)
            method = "print"
            if image is None or all(lo == hi == 0 for lo, hi in image.getextrema()):
                image = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
                method = "screen"
        else:
            image = ImageGrab.grab(all_screens=True)
        live = bool(params.get("live"))
        if live:
            # 右侧实时画面始终覆盖同一文件，避免轮询产生大量临时截图。
            path = self.out / "live.png"
            image.save(path, "PNG")
            relative = "live.png"
        else:
            folder = self.out / "screenshots"
            folder.mkdir(parents=True, exist_ok=True)
            name = f"sandbox-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.png"
            path = folder / name
            image.save(path, "PNG")
            relative = f"screenshots/{name}"
        try:
            from . import audit as runtime_audit
            runtime_audit.event("screenshot", "guest_capture", width=image.width,
                                 height=image.height, method=method, live=live)
        except Exception:
            pass
        return {
            "ok": True,
            "relative": relative,
            "width": image.width,
            "height": image.height,
            "method": method,
            "output": f"截图已保存到 out/{relative}",
        }

    def write_report(self, params: dict) -> dict:
        name = str(params.get("name") or "report").strip()
        safe = "".join(ch for ch in name if ch.isalnum() or ch in "-_ .")[:80]
        if not safe:
            safe = "report"
        if not safe.lower().endswith((".md", ".txt", ".json", ".log", ".html")):
            safe += ".md"
        path = self.out / safe
        content = str(params.get("content") or "")
        if len(content) > 200000:
            return {"ok": False, "error": "输出内容超过 200000 字符，未写入任何内容",
                    "hint": "请拆成多份报告，或改用 computer_files action=write "
                            "写入 work/projects 后再导出；不要假定超长部分已保存。"}
        path.write_text(content, encoding="utf-8")
        return {"ok": True, "relative": safe, "bytes": len(content.encode("utf-8")),
                "output": f"报告已保存到 out/{safe}"}

    def shutdown(self) -> dict:
        try:
            self.video.stop()
        except Exception:
            pass
        self._stop.set()
        try:
            # 先短暂等待真实结果。shutdown.exe 若快速返回“拒绝访问”等错误，
            # 宿主要能看到；若它继续等待服务退出，则不杀进程，转为分离运行。
            proc = subprocess.Popen(
                ["shutdown.exe", "/s", "/f", "/t", "0"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                close_fds=True,
                creationflags=_CREATE_NO_WINDOW,
            )
            try:
                output = proc.communicate(timeout=5)[0] or b""
                code = proc.returncode
            except subprocess.TimeoutExpired:
                output = b"shutdown still running; detached"
                code = None
            text = output.decode("gbk", errors="replace")[-2000:]
            self.log(f"shutdown exit={code} output={text!r}")
            return {"ok": code in (0, None), "exit_code": code,
                    "output": text or "正在关闭沙箱", "detached": code is None}
        except Exception as exc:
            self.log(f"shutdown start failed: {type(exc).__name__}: {exc}")
            return {"ok": False, "error": f"启动关机命令失败：{exc}"}

    # ---------------- 请求循环 ----------------
    def dispatch(self, action: str, params: dict) -> dict:
        if action == "ping":
            return {"ok": True, "pong": True, "pid": os.getpid(),
                    "display": self.display_info(),
                    "uptime": round(time.time() - self.started, 1)}
        if action == "task":
            return self.task()
        if action == "disk_space":
            return self.disk_space()
        if action == "environment":
            return self.environment()
        if action == "exec":
            return self.exec(params)
        if action == "pointer_act":
            return self.pointer_act(params)
        if action == "keyboard_act":
            return self.keyboard_act(params)
        if action == "display_set":
            from .sandbox_input import change_display_mode
            requested_w = int(params.get("width") or 3840)
            requested_h = int(params.get("height") or 2160)
            before = self.display_info()
            result = change_display_mode(requested_w, requested_h)
            after = self.display_info()
            if result.get("ok"):
                result["ok"] = True
            result.update({"display": after, "before": before})
            # RDP 动态分辨率可能在模式切换后再次改变尺寸；心跳会持续上报真实值。
            self.log(f"display_set {requested_w}x{requested_h}: {result}")
            return result
        if action == "display_max":
            from .sandbox_input import max_display_mode
            result = max_display_mode()
            self.log(f"display_max: {result}")
            return result
        if action == "files":
            return self.files(params)
        if action == "ui_windows":
            return self.ui_windows()
        if action == "ui_tree":
            return self.ui_tree(params)
        if action == "ui_find":
            return self.ui_find(params)
        if action == "ui_act":
            return self.ui_act(params)
        if action == "screenshot":
            return self.screenshot(params)
        if action == "video_start":
            return self.video.start(params)
        if action == "video_stop":
            return self.video.stop()
        if action == "video_status":
            return {"ok": True, **self.video.info()}
        if action == "write_report":
            return self.write_report(params)
        if action == "shutdown":
            return self.shutdown()
        return {"ok": False, "error": f"未知的沙箱动作：{action}"}

    def run(self) -> int:
        threading.Thread(target=self.heartbeat_loop, daemon=True,
                         name="sandbox-heartbeat").start()
        try:
            from .window_diagnostics import WindowDiagnostics
            self.window_diagnostics = WindowDiagnostics(
                self.control, all_windows=True)
            self.window_diagnostics.path = self.control / "guest-windows.jsonl"
            self.window_diagnostics.start()
        except Exception as exc:
            self.log(f"window diagnostics unavailable: {exc}")
        self.log("agent loop started")
        while not self._stop.is_set():
            self._scan_count += 1
            self._last_scan_at = time.time()
            try:
                self._scan_once()
            except Exception as exc:
                self._loop_errors += 1
                self._last_error = f"{type(exc).__name__}: {exc}"
                self.log("scan error: " + traceback.format_exc(limit=6)[-3000:])
                time.sleep(0.5)
            time.sleep(0.12)
        self.log("agent loop stopped")
        return 0

    def _scan_once(self) -> None:
        # 不再依赖共享目录的新文件通知：反复读取同一个追加日志。按 id 去重，
        # 因此即使客户机看到延迟或从头重读，也不会重复执行有副作用的动作。
        for request in read_jsonl(self.control / "requests.jsonl"):
            request_id = str(request.get("id") or "")
            action = str(request.get("action") or "")
            params = request.get("params") or {}
            if not request_id or not action or not isinstance(params, dict):
                continue
            with self._inflight_lock:
                if request_id in self._inflight or request_id in self._seen_ids:
                    continue
                self._inflight.add(request_id)
                self._seen_ids.add(request_id)
            self._dispatch_count += 1
            self.log(f"dispatch {action} {request_id}")
            # 长命令在独立线程等待；截图/窗口读取等请求仍可并行处理。
            # UI 操作内部的 _lock 会串行化真正的 UIA 调用。
            threading.Thread(
                target=self._handle_request,
                args=(request_id, action, params),
                daemon=True,
                name=f"guest-{action}",
            ).start()

    def _handle_request(self, request_id: str,
                        action: str, params: dict) -> None:
        try:
            result = self.dispatch(action, params)
        except Exception as exc:
            result = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc(limit=4)[-2000:],
            }
        response = {
            "id": request_id,
            "ok": bool(result.get("ok")),
            "result": result,
            "finished_at": time.time(),
        }
        # 追加同一请求 ID 的响应；主线程按 ID 匹配。写失败只重试响应，
        # 不重新执行 dispatch，因此命令和 UI 操作最多执行一次。
        try:
            with self._response_lock:
                append_jsonl(self.control / "responses.jsonl", response)
            self.log(f"completed {action} {request_id}")
        except OSError as exc:
            self.log(f"response write failed {action} {request_id}: {exc}")
        finally:
            with self._inflight_lock:
                self._inflight.discard(request_id)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return 2
    exchange = Path(argv[0]).expanduser().resolve()
    if not exchange.is_dir():
        return 2
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    return GuestAgent(exchange).run()

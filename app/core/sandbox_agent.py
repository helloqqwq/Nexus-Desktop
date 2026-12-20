"""运行在模型电脑内部的 Nexus 控制代理。

该入口由 Nexus.exe --sandbox-agent 调起，不读取宿主配置、数据库或密钥。
它只监听本次映射目录中的请求文件，并把执行结果写回 control/responses。
"""
from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from ctypes import wintypes
from pathlib import Path

from .sandbox_proto import JsonlTail, append_jsonl, atomic_json, read_json, read_jsonl


_CREATE_NO_WINDOW = 0x08000000
_MAX_OUTPUT = 12000

_MOUSE_BUTTONS = {
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}
_MOUSEEVENTF_WHEEL = 0x0800
_POINTER_ACTIONS = ("move", "click", "double_click", "right_click", "middle_click",
                    "down", "up", "wheel", "drag")
_POINTER_BATCH_ACTIONS = ("batch_click", "click_many", "sequence", "macro")

_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


class _FastBmiHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _FastBmi(ctypes.Structure):
    _fields_ = [("bmiHeader", _FastBmiHeader), ("bmiColors", wintypes.DWORD * 3)]


class _FastGrabber:
    """GDI BitBlt 只抓目标区域，复用 DIB 缓冲并直接解码为 RGB。"""

    def __init__(self):
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        self._lock = threading.Lock()
        self._size = (0, 0)
        self._mem = 0
        self._bmp = 0
        self._bits = ctypes.c_void_p()
        u = self.user32
        g = self.gdi32
        u.GetDC.argtypes = [wintypes.HWND]
        u.GetDC.restype = wintypes.HDC
        u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        u.ReleaseDC.restype = ctypes.c_int
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        u.GetSystemMetrics.restype = ctypes.c_int
        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.CreateDIBSection.argtypes = [
            wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
        ]
        g.CreateDIBSection.restype = wintypes.HBITMAP
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.BitBlt.argtypes = [
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
        ]
        g.BitBlt.restype = wintypes.BOOL
        g.StretchBlt.argtypes = [
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.DWORD,
        ]
        g.StretchBlt.restype = wintypes.BOOL
        g.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
        g.SetStretchBltMode.restype = ctypes.c_int
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        g.DeleteObject.restype = wintypes.BOOL
        g.DeleteDC.argtypes = [wintypes.HDC]
        g.DeleteDC.restype = wintypes.BOOL

    def _release(self) -> None:
        try:
            if self._bmp:
                self.gdi32.DeleteObject(self._bmp)
            if self._mem:
                self.gdi32.DeleteDC(self._mem)
        except Exception:
            pass
        self._size = (0, 0)
        self._mem = 0
        self._bmp = 0
        self._bits = ctypes.c_void_p()

    def _surface(self, hdc, w: int, h: int) -> bool:
        if self._size == (w, h) and self._mem and self._bmp and self._bits:
            return True
        self._release()
        mem = self.gdi32.CreateCompatibleDC(hdc)
        if not mem:
            return False
        bmi = _FastBmi()
        head = bmi.bmiHeader
        head.biSize = ctypes.sizeof(_FastBmiHeader)
        head.biWidth = w
        head.biHeight = -h
        head.biPlanes = 1
        head.biBitCount = 32
        bits = ctypes.c_void_p()
        bmp = self.gdi32.CreateDIBSection(
            hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        if not bmp or not bits:
            self.gdi32.DeleteDC(mem)
            return False
        self.gdi32.SelectObject(mem, bmp)
        self._size = (w, h)
        self._mem = mem
        self._bmp = bmp
        self._bits = bits
        return True

    def screen_size(self) -> tuple[int, int]:
        return (int(self.user32.GetSystemMetrics(0) or 0),
                int(self.user32.GetSystemMetrics(1) or 0))

    def grab(self, region=None, out_width: int = 0):
        from PIL import Image

        sw, sh = self.screen_size()
        if sw <= 0 or sh <= 0:
            return None
        if isinstance(region, (list, tuple)) and len(region) >= 4:
            x = max(0, min(sw - 1, int(region[0])))
            y = max(0, min(sh - 1, int(region[1])))
            w = max(1, min(sw - x, int(region[2])))
            h = max(1, min(sh - y, int(region[3])))
        else:
            x, y, w, h = 0, 0, sw, sh
        dst_w, dst_h = w, h
        if out_width and int(out_width) < w:
            dst_w = max(1, int(out_width))
            dst_h = max(1, int(round(h * dst_w / float(w))))
        with self._lock:
            hdc = self.user32.GetDC(0)
            if not hdc:
                return None
            try:
                if not self._surface(hdc, dst_w, dst_h):
                    return None
                if dst_w == w and dst_h == h:
                    ok = self.gdi32.BitBlt(
                        self._mem, 0, 0, w, h, hdc, x, y, 0x00CC0020)
                else:
                    self.gdi32.SetStretchBltMode(self._mem, 3)  # COLORONCOLOR
                    ok = self.gdi32.StretchBlt(
                        self._mem, 0, 0, dst_w, dst_h,
                        hdc, x, y, w, h, 0x00CC0020)
                if not ok:
                    return None
                raw = ctypes.string_at(self._bits, dst_w * dst_h * 4)
            finally:
                try:
                    self.user32.ReleaseDC(0, hdc)
                except Exception:
                    pass
            image = Image.frombuffer(
                "RGB", (dst_w, dst_h), raw, "raw", "BGRX", 0, 1)
            return image, [x, y, w, h]


_FAST_GRABBER = None
_FAST_GRABBER_LOCK = threading.Lock()


def _fast_grabber():
    global _FAST_GRABBER
    if _FAST_GRABBER is None:
        with _FAST_GRABBER_LOCK:
            if _FAST_GRABBER is None:
                try:
                    _FAST_GRABBER = _FastGrabber()
                except Exception:
                    _FAST_GRABBER = False
    return _FAST_GRABBER or None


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
        self._requests_tail = JsonlTail(self.control / "requests.jsonl")
        from .sandbox_video import GuestVideoStreamer
        self.video = GuestVideoStreamer(self.control, self.log)
        self.window_diagnostics = None
        from .sandbox_browser import GuestBrowser
        self.browser = GuestBrowser(self.work, self.control, self.log)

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
        want_labels = bool(params.get("labels"))
        has_filter = any((name, ctype, aid, cls))
        if not has_filter and not want_labels:
            return {"ok": False, "error": "请至少提供 name / control_type / automation_id / class_name 之一"}
        default_results = 500 if want_labels else 10
        try:
            max_results = max(1, min(int(params.get("max_results") or default_results), 500))
        except (TypeError, ValueError):
            max_results = default_results
        try:
            max_depth = max(1, min(int(params.get("depth") or dt.READ_DEPTH), dt.READ_DEPTH))
        except (TypeError, ValueError):
            max_depth = dt.READ_DEPTH
        with dt._lock:
            root = dt._window(params.get("hwnd"), auto)
            dt._check_root(root)
            window = (root.Name or "").strip()[:60]
            if want_labels and not has_filter:
                wanted = {"button", "hyperlink", "listitem", "checkbox", "radiobutton",
                          "tabitem", "menuitem", "treeitem", "splitbutton"}
                items = dt.scan_label_controls(root, wanted, max_results, max_depth)
                labels = "|".join(item["n"] for item in items)
                result = {
                    "ok": True, "window": window, "count": len(items),
                    "labels": labels,
                    "truncated": len(items) >= max_results,
                    "hint": "labels 是界面树中的可交互控件名称（| 分隔，按树顺序）。"
                            "把名称按任意顺序传给 computer_ui_act action=click_many "
                            "targets=[...]，由界面树解析控件真实位置并高速点击。",
                }
                if not items:
                    result["hint"] = "窗口内没有找到带名称的按钮类控件；可用 computer_ui_tree 查看结构。"
                return result
            result = dt._find(root, name, ctype, aid, cls, bool(params.get("exact")),
                              max_results, max_depth)
            result["window"] = window
            if want_labels:
                items = result.get("items") or []
                labels = "|".join(
                    str(it.get("n") or it.get("i") or it.get("p") or "").strip() or str(it.get("p"))
                    for it in items)
                result = {
                    "ok": True, "window": window, "count": len(items),
                    "labels": labels, "truncated": bool(result.get("truncated")),
                    "hint": "labels 为匹配到的控件名称（| 分隔），可传给 "
                            "computer_ui_act action=click_many targets=[...]。",
                }
        return result

    @staticmethod
    def _pointer_user32():
        user32 = ctypes.windll.user32
        try:
            user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
            user32.SetCursorPos.restype = wintypes.BOOL
        except Exception:
            pass
        return user32

    @staticmethod
    def _clamp_point(x, y, screen_w: int, screen_h: int) -> tuple[int, int]:
        x = int(x)
        y = int(y)
        if screen_w > 0:
            x = max(0, min(screen_w - 1, x))
        if screen_h > 0:
            y = max(0, min(screen_h - 1, y))
        return x, y

    @staticmethod
    def _mouse_down(user32, button: str) -> None:
        down, _ = _MOUSE_BUTTONS.get(button, _MOUSE_BUTTONS["left"])
        user32.mouse_event(down, 0, 0, 0, 0)

    @staticmethod
    def _mouse_up(user32, button: str) -> None:
        _, up = _MOUSE_BUTTONS.get(button, _MOUSE_BUTTONS["left"])
        user32.mouse_event(up, 0, 0, 0, 0)

    def _click_at(self, user32, x: int, y: int, button: str = "left",
                  settle_ms: float = 5.0, hold_ms: float = 5.0) -> None:
        user32.SetCursorPos(int(x), int(y))
        if settle_ms > 0:
            time.sleep(settle_ms / 1000.0)
        self._mouse_down(user32, button)
        if hold_ms > 0:
            time.sleep(hold_ms / 1000.0)
        self._mouse_up(user32, button)

    @staticmethod
    def _parse_points(raw) -> list[tuple[int, int]]:
        if raw is None:
            return []
        items = raw
        if isinstance(raw, str):
            items = [part for part in re.split(r"[;\n]+", raw.strip()) if part.strip()]
        if not isinstance(items, list):
            return []
        points: list[tuple[int, int]] = []
        for item in items:
            if isinstance(item, dict):
                if item.get("x") is None or item.get("y") is None:
                    continue
                try:
                    points.append((int(item["x"]), int(item["y"])))
                except (TypeError, ValueError):
                    continue
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                try:
                    points.append((int(item[0]), int(item[1])))
                except (TypeError, ValueError):
                    continue
            elif isinstance(item, str):
                found = re.match(r"^\s*(-?\d+)\s*[, ]\s*(-?\d+)\s*$", item)
                if found:
                    points.append((int(found.group(1)), int(found.group(2))))
        return points

    def pointer_act(self, params: dict) -> dict:
        """按屏幕坐标操作，适用于画布、游戏、自绘界面；支持批量与动作序列。"""
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
        action = str(params.get("action") or "click").lower()
        if action in _POINTER_BATCH_ACTIONS:
            return self.pointer_batch(action, params)
        if action not in _POINTER_ACTIONS:
            return {"ok": False, "error": f"不支持的指针动作：{action}"}
        user32 = self._pointer_user32()
        screen_w = int(user32.GetSystemMetrics(0) or 0)
        screen_h = int(user32.GetSystemMetrics(1) or 0)
        raw_x = int(params.get("x") or 0)
        raw_y = int(params.get("y") or 0)
        x, y = self._clamp_point(raw_x, raw_y, screen_w, screen_h)
        button = str(params.get("button") or "left").lower()
        if button not in _MOUSE_BUTTONS:
            button = "left"
        started = time.perf_counter()
        if action == "drag":
            raw_x2 = int(params.get("x2") or raw_x)
            raw_y2 = int(params.get("y2") or raw_y)
            x2, y2 = self._clamp_point(raw_x2, raw_y2, screen_w, screen_h)
        else:
            x2, y2 = x, y
        # 所有输入都通过客户机自身的 user32 发送；宿主不会收到这些事件。
        if action == "move":
            user32.SetCursorPos(x, y)
        elif action in ("click", "double_click", "right_click", "middle_click"):
            use = ("right" if action == "right_click" else
                   "middle" if action == "middle_click" else button)
            times = 2 if action == "double_click" else 1
            for index in range(times):
                self._click_at(user32, x, y, use, 6.0, 6.0)
                if index + 1 < times:
                    time.sleep(0.03)
        elif action == "down":
            user32.SetCursorPos(x, y)
            time.sleep(0.005)
            self._mouse_down(user32, button)
        elif action == "up":
            user32.SetCursorPos(x, y)
            time.sleep(0.005)
            self._mouse_up(user32, button)
        elif action == "wheel":
            user32.SetCursorPos(x, y)
            time.sleep(0.005)
            delta = max(-2400, min(2400, int(params.get("delta") or -120)))
            user32.mouse_event(_MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
        elif action == "drag":
            steps = max(2, min(120, int(params.get("steps") or 12)))
            user32.SetCursorPos(x, y)
            time.sleep(0.005)
            self._mouse_down(user32, button)
            for index in range(1, steps + 1):
                cx = round(x + (x2 - x) * index / steps)
                cy = round(y + (y2 - y) * index / steps)
                user32.SetCursorPos(cx, cy)
                time.sleep(0.015)
            self._mouse_up(user32, button)
        elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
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
                "elapsed_ms": elapsed_ms,
                "output": f"已在模型电脑内执行 {action}"}

    def pointer_batch(self, action: str, params: dict) -> dict:
        """一次请求内执行大量指针动作，消除逐次往返延迟。"""
        def number(name: str, default: float, low: float, high: float) -> float:
            try:
                return max(low, min(high, float(params.get(name, default))))
            except (TypeError, ValueError):
                return default

        settle_ms = number("settle_ms", 5.0, 0.0, 200.0)
        hold_ms = number("hold_ms", 5.0, 0.0, 200.0)
        interval_ms = number("interval_ms", 10.0, 0.0, 1000.0)
        button = str(params.get("button") or "left").lower()
        if button not in _MOUSE_BUTTONS:
            button = "left"
        batch_clicks = action in ("batch_click", "click_many")
        if batch_clicks:
            raw = params.get("clicks")
            if raw is None:
                raw = params.get("points")
            points = self._parse_points(raw)
            if not points:
                return {"ok": False,
                        "error": "缺少 clicks：按顺序传入 [[x,y], ...] 或 \"x,y;x,y\""}
            steps = [{"action": "click", "x": x, "y": y} for x, y in points]
        else:
            raw = params.get("actions")
            if raw is None:
                raw = params.get("steps")
            if not isinstance(raw, list) or not raw:
                return {"ok": False, "error": "缺少 actions 数组（每项含 action/x/y 等）"}
            steps = raw
        if len(steps) > 5000:
            return {"ok": False, "error": "单次序列最多 5000 步"}
        user32 = self._pointer_user32()
        screen_w = int(user32.GetSystemMetrics(0) or 0)
        screen_h = int(user32.GetSystemMetrics(1) or 0)
        started = time.perf_counter()
        done = 0
        clicks = 0
        skipped: list[str] = []
        last_x = last_y = 0
        for index, step in enumerate(steps):
            if not isinstance(step, dict):
                skipped.append(f"#{index}: 不是对象")
                continue
            kind = str(step.get("action") or "click").lower()
            try:
                if kind == "wait":
                    wait_ms = max(0.0, min(60000.0, float(
                        step.get("ms", step.get("delay_ms", 100)))))
                    time.sleep(wait_ms / 1000.0)
                    done += 1
                    continue
                x = int(step.get("x", last_x) or 0)
                y = int(step.get("y", last_y) or 0)
                x, y = self._clamp_point(x, y, screen_w, screen_h)
                if kind == "move":
                    user32.SetCursorPos(x, y)
                    last_x, last_y = x, y
                    if interval_ms > 0:
                        time.sleep(interval_ms / 1000.0)
                elif kind == "click":
                    step_button = str(step.get("button") or button).lower()
                    if step_button not in _MOUSE_BUTTONS:
                        step_button = button
                    self._click_at(user32, x, y, step_button, settle_ms, hold_ms)
                    last_x, last_y = x, y
                    clicks += 1
                    if interval_ms > 0:
                        time.sleep(interval_ms / 1000.0)
                elif kind == "double_click":
                    step_button = str(step.get("button") or button).lower()
                    if step_button not in _MOUSE_BUTTONS:
                        step_button = button
                    for attempt in range(2):
                        self._click_at(user32, x, y, step_button, settle_ms, hold_ms)
                        if attempt == 0:
                            time.sleep(0.03)
                    last_x, last_y = x, y
                    clicks += 2
                    if interval_ms > 0:
                        time.sleep(interval_ms / 1000.0)
                elif kind in ("right_click", "middle_click"):
                    use = "right" if kind == "right_click" else "middle"
                    self._click_at(user32, x, y, use, settle_ms, hold_ms)
                    last_x, last_y = x, y
                    clicks += 1
                    if interval_ms > 0:
                        time.sleep(interval_ms / 1000.0)
                elif kind in ("down", "up"):
                    user32.SetCursorPos(x, y)
                    last_x, last_y = x, y
                    if kind == "down":
                        time.sleep(settle_ms / 1000.0)
                        self._mouse_down(user32, button)
                    else:
                        self._mouse_up(user32, button)
                    clicks += 1
                elif kind == "wheel":
                    user32.SetCursorPos(x, y)
                    last_x, last_y = x, y
                    delta = max(-2400, min(2400, int(step.get("delta") or -120)))
                    user32.mouse_event(_MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
                    if interval_ms > 0:
                        time.sleep(interval_ms / 1000.0)
                elif kind == "drag":
                    raw_x2 = int(step.get("x2", x) or x)
                    raw_y2 = int(step.get("y2", y) or y)
                    x2, y2 = self._clamp_point(raw_x2, raw_y2, screen_w, screen_h)
                    duration_ms = max(0.0, min(30000.0, float(
                        step.get("duration_ms", 240))))
                    segments = max(2, min(120, int(
                        step.get("steps") or max(8, int(duration_ms / 15)))))
                    user32.SetCursorPos(x, y)
                    time.sleep(settle_ms / 1000.0)
                    self._mouse_down(user32, button)
                    for seg in range(1, segments + 1):
                        time.sleep(duration_ms / segments / 1000.0)
                        cx = round(x + (x2 - x) * seg / segments)
                        cy = round(y + (y2 - y) * seg / segments)
                        user32.SetCursorPos(cx, cy)
                    self._mouse_up(user32, button)
                    last_x, last_y = x2, y2
                    clicks += 1
                else:
                    skipped.append(f"#{index}: 不支持的动作 {kind}")
                    continue
                done += 1
            except (TypeError, ValueError, OSError, AttributeError) as exc:
                skipped.append(f"#{index}: {exc}")
        elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        cpm = int(round(clicks * 60000.0 / elapsed_ms)) if clicks else 0
        event = {
            "action": action, "x": last_x, "y": last_y,
            "count": clicks, "steps": done,
            "screen_w": screen_w, "screen_h": screen_h, "at": time.time(),
        }
        try:
            atomic_json(self.control / "last-action.json", event)
        except OSError:
            pass
        result = {
            "ok": bool(done or clicks),
            "action": action,
            "steps_done": done,
            "clicks": clicks,
            "elapsed_ms": elapsed_ms,
            "clicks_per_minute": cpm,
            "skipped": skipped[:10],
            "pointer": {"x": last_x, "y": last_y,
                        "screen_w": screen_w, "screen_h": screen_h},
        }
        if batch_clicks:
            result["output"] = (
                f"已在模型电脑内批量点击 {clicks} 次，用时 {elapsed_ms} ms"
                f"（{cpm} 次/分钟）"
                + (f"，跳过 {len(skipped)} 步" if skipped else "")
            )
        else:
            result["output"] = (
                f"已在模型电脑内执行 {done} 步动作（点击 {clicks} 次），"
                f"用时 {elapsed_ms} ms"
                + (f"，跳过 {len(skipped)} 步" if skipped else "")
            )
        if not result["ok"]:
            result["error"] = "没有可执行的有效动作"
        return result

    def keyboard_act(self, params: dict) -> dict:
        """向客户机前台窗口发送快捷键或任意文本，无需先定位 UIA 控件。"""
        action = str(params.get("action") or "").strip().lower()
        if action == "type" or (params.get("text") is not None and not params.get("keys")):
            return self.keyboard_type(params)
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
        try:
            hold_ms = max(1.0, min(200.0, float(params.get("hold_ms", 8))))
        except (TypeError, ValueError):
            hold_ms = 8.0
        try:
            interval_ms = max(0.0, min(1000.0, float(params.get("interval_ms", 12))))
        except (TypeError, ValueError):
            interval_ms = 12.0
        executed = []
        started = time.perf_counter()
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
            if modifiers:
                time.sleep(min(0.004, hold_ms / 2000.0))
            user32.keybd_event(main_key, 0, 0, 0)
            time.sleep(hold_ms / 1000.0)
            user32.keybd_event(main_key, 0, 0x0002, 0)
            for vk in reversed(modifiers):
                user32.keybd_event(vk, 0, 0x0002, 0)
            executed.append(chord)
            if interval_ms > 0:
                time.sleep(interval_ms / 1000.0)
        elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        return {"ok": True, "action": "keys", "keys": " ".join(executed),
                "keys_sent": len(executed), "elapsed_ms": elapsed_ms,
                "output": f"已在模型电脑内发送按键：{' '.join(executed)}（用时 {elapsed_ms} ms）"}

    def keyboard_type(self, params: dict) -> dict:
        """用 SendInput 的 Unicode 通道高速输入任意文本（含中文与符号）。"""
        text = str(params.get("text") or "")
        if not text:
            return {"ok": False, "error": "缺少 text"}
        if len(text) > 20000:
            text = text[:20000]
        user32 = ctypes.windll.user32
        try:
            user32.SendInput.argtypes = [
                wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
            user32.SendInput.restype = wintypes.UINT
        except Exception:
            pass
        events: list[_INPUT] = []

        def push(vk: int, scan: int, flags: int) -> None:
            item = _INPUT()
            item.type = _INPUT_KEYBOARD
            item.u.ki = _KEYBDINPUT(vk, scan, flags, 0, 0)
            events.append(item)

        for ch in text:
            if ch in "\r\n":
                push(0x0D, 0, 0)
                push(0x0D, 0, _KEYEVENTF_KEYUP)
                continue
            if ch == "\t":
                push(0x09, 0, 0)
                push(0x09, 0, _KEYEVENTF_KEYUP)
                continue
            data = ch.encode("utf-16-le")
            for offset in range(0, len(data), 2):
                scan = int.from_bytes(data[offset:offset + 2], "little")
                push(0, scan, _KEYEVENTF_UNICODE)
                push(0, scan, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP)
        sent = 0
        chunk_size = 128
        for start in range(0, len(events), chunk_size):
            chunk = events[start:start + chunk_size]
            array = (_INPUT * len(chunk))(*chunk)
            count = int(user32.SendInput(len(chunk), array, ctypes.sizeof(_INPUT)) or 0)
            sent += count
            if count < len(chunk):
                break
        if sent < len(events):
            # SendInput 被环境拦截时退回旧接口，尽量保证文本仍能输入。
            for ch in text:
                if ch in "\r\n\t":
                    continue
                data = ch.encode("utf-16-le")
                for offset in range(0, len(data), 2):
                    scan = int.from_bytes(data[offset:offset + 2], "little")
                    user32.keybd_event(0, scan, _KEYEVENTF_UNICODE, 0)
                    user32.keybd_event(0, scan, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP, 0)
        if params.get("submit"):
            user32.keybd_event(0x0D, 0, 0, 0)
            time.sleep(0.01)
            user32.keybd_event(0x0D, 0, _KEYEVENTF_KEYUP, 0)
        return {
            "ok": True, "action": "type", "chars": len(text),
            "submit": bool(params.get("submit")),
            "output": f"已在模型电脑内输入 {len(text)} 个字符"
                      + ("并回车" if params.get("submit") else ""),
        }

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
        if action == "click_many":
            return self.ui_click_many(params)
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
        label = info["control"] or info["type"] or info["window"] or action
        return {"ok": True, "action": action, "control": info,
                "pointer": {"x": event["x"], "y": event["y"],
                            "screen_w": event["screen_w"], "screen_h": event["screen_h"]},
                "pointer_trace": [{
                    "x": event["x"], "y": event["y"],
                    "label": label[:48], "action": action,
                }],
                "output": f"已在沙箱「{info['window']}」执行 {action}"}

    def ui_click_many(self, params: dict) -> dict:
        """按界面树把一批控件名称/路径解析成真实位置并高速点击。"""
        dt, auto = self._uia()
        raw = params.get("targets")
        if raw is None:
            raw = params.get("items", params.get("order"))
        targets = dt.parse_target_list(raw)
        if not targets:
            return {
                "ok": False,
                "error": "缺少 targets：按点击顺序传入控件名称或元素路径列表",
                "hint": "名称可用 computer_ui_find labels=true 获取，例如 targets=\"283,17,5\"。",
            }
        if len(targets) > 5000:
            return {"ok": False, "error": "单次最多 5000 个点击目标"}

        def number(name: str, default: float, low: float, high: float) -> float:
            try:
                return max(low, min(high, float(params.get(name, default))))
            except (TypeError, ValueError):
                return default

        settle_ms = number("settle_ms", 5.0, 0.0, 200.0)
        hold_ms = number("hold_ms", 5.0, 0.0, 200.0)
        interval_ms = number("interval_ms", 10.0, 0.0, 1000.0)
        try:
            max_depth = max(1, min(int(params.get("depth") or dt.READ_DEPTH),
                                   dt.READ_DEPTH))
        except (TypeError, ValueError):
            max_depth = dt.READ_DEPTH
        by = str(params.get("by") or "auto").lower()
        with dt._lock:
            root = dt._window(params.get("hwnd"), auto)
            dt._check_root(root)
            dt._activate(int(params.get("hwnd")))
            matched, missing = dt.resolve_targets(root, targets, by, max_depth)
            resolved: list[tuple[int, int, str]] = []
            fallback_clicked = 0
            for target, ctrl in matched:
                try:
                    rect = dt._rect(ctrl)
                except Exception:
                    rect = [0, 0, 0, 0]
                if rect[2] <= 0 or rect[3] <= 0:
                    # 矩形无效时尝试调用 UIA 默认动作，避免漏点。
                    try:
                        ctrl.Click()
                        fallback_clicked += 1
                        continue
                    except Exception:
                        missing.append(target)
                        continue
                resolved.append((rect[0] + rect[2] // 2, rect[1] + rect[3] // 2,
                                 str(target or "")))
        user32 = self._pointer_user32()
        screen_w = int(user32.GetSystemMetrics(0) or 0)
        screen_h = int(user32.GetSystemMetrics(1) or 0)
        started = time.perf_counter()
        clicked = fallback_clicked
        last_x = last_y = 0
        trace: list[dict] = []
        for x, y, target in resolved:
            x, y = self._clamp_point(x, y, screen_w, screen_h)
            self._click_at(user32, x, y, "left", settle_ms, hold_ms)
            last_x, last_y = x, y
            clicked += 1
            trace.append({"x": x, "y": y, "label": target[:48]})
            if interval_ms > 0:
                time.sleep(interval_ms / 1000.0)
        elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        cpm = int(round(clicked * 60000.0 / elapsed_ms)) if clicked else 0
        if clicked:
            try:
                atomic_json(self.control / "last-action.json", {
                    "action": "click_many", "x": last_x, "y": last_y,
                    "count": clicked, "screen_w": screen_w,
                    "screen_h": screen_h, "at": time.time(),
                })
            except OSError:
                pass
        result = {
            "ok": clicked > 0,
            "requested": len(targets),
            "clicked": clicked,
            "missing_count": len(missing),
            "missing": missing[:20],
            "elapsed_ms": elapsed_ms,
            "clicks_per_minute": cpm,
            "pointer": {"x": last_x, "y": last_y,
                        "screen_w": screen_w, "screen_h": screen_h},
        }
        if trace:
            from .sandbox_browser import compact_trace
            result["pointer_trace"] = compact_trace(trace)
        if not clicked:
            result["error"] = "没有找到可点击的控件"
            result["hint"] = ("先用 computer_ui_find labels=true 获取控件名称，"
                              "或用 computer_ui_tree 查看元素路径。")
            return result
        result["output"] = (
            f"已在模型电脑界面点击 {clicked}/{len(targets)} 个控件，"
            f"用时 {elapsed_ms} ms（{cpm} 次/分钟）"
            + (f"，{len(missing)} 个未找到" if missing else "")
        )
        return result

    def wait_action(self, params: dict) -> dict:
        """在客户机内等待界面/窗口/文件状态出现或消失，避免模型反复轮询。"""
        try:
            timeout = max(0.1, min(60.0, float(params.get("timeout") or 10)))
        except (TypeError, ValueError):
            timeout = 10.0
        file_target = str(params.get("file") or "").strip()
        title = str(params.get("title") or "").strip()
        name = str(params.get("name") or "").strip()
        ctype = str(params.get("control_type") or "").strip()
        try:
            hwnd = int(params.get("hwnd") or 0)
        except (TypeError, ValueError):
            hwnd = 0
        if not any((file_target, title, hwnd and (name or ctype))):
            return {"ok": False,
                    "error": "请提供 file、title 或 hwnd+name/control_type 之一"}
        gone = bool(params.get("gone"))
        started = time.perf_counter()
        deadline = started + timeout
        dt = auto = None
        if title or (hwnd and (name or ctype)):
            dt, auto = self._uia()
        last_error = ""
        while True:
            satisfied = False
            try:
                if file_target:
                    satisfied = Path(file_target).exists()
                elif title:
                    with dt._lock:
                        windows = dt._list_windows(auto)
                    needle = title.lower()
                    satisfied = any(needle in str(item.get("title") or "").lower()
                                    for item in windows)
                else:
                    with dt._lock:
                        root = dt._window(hwnd, auto)
                        dt._check_root(root)
                        depth = max(1, min(int(params.get("depth") or 4), dt.READ_DEPTH))
                        found = dt._find(root, name, ctype, "", "", True, 1, depth)
                    satisfied = bool(found.get("items"))
                if gone:
                    satisfied = not satisfied
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                satisfied = False
            if satisfied:
                waited_ms = int(round((time.perf_counter() - started) * 1000))
                return {"ok": True, "satisfied": True, "gone": gone,
                        "waited_ms": waited_ms,
                        "output": f"条件已满足，用时 {waited_ms} ms"}
            if time.time() >= deadline:
                waited_ms = int(round((time.perf_counter() - started) * 1000))
                return {"ok": False, "satisfied": False, "timed_out": True,
                        "gone": gone, "waited_ms": waited_ms,
                        "error": f"等待超时（{timeout:g} 秒）"
                                 + (f"：{last_error}" if last_error else ""),
                        "hint": "可调用 computer_screenshot 查看当前画面，或用 "
                                "computer_ui_windows 确认窗口状态。"}
            time.sleep(0.12)

    def screenshot(self, params: dict) -> dict:
        from PIL import Image, ImageGrab

        hwnd = int(params.get("hwnd") or 0)
        method = "screen"
        region = params.get("region")
        box = None
        if isinstance(region, (list, tuple)) and len(region) >= 4:
            try:
                rx, ry, rw, rh = (int(float(v)) for v in region[:4])
                rx, ry = max(0, rx), max(0, ry)
                rw, rh = max(1, rw), max(1, rh)
                box = (rx, ry, rx + rw, ry + rh)
            except (TypeError, ValueError):
                box = None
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
        if box:
            try:
                x0 = max(0, min(image.width, box[0]))
                y0 = max(0, min(image.height, box[1]))
                x1 = max(x0, min(image.width, box[2]))
                y1 = max(y0, min(image.height, box[3]))
                if x1 > x0 and y1 > y0:
                    image = image.crop((x0, y0, x1, y1))
            except (TypeError, ValueError):
                pass
        live = bool(params.get("live"))
        fmt = str(params.get("format") or "").strip().lower()
        jpeg = (not live) and fmt in ("jpeg", "jpg")
        if live:
            # 右侧实时画面始终覆盖同一文件，避免轮询产生大量临时截图。
            path = self.out / "live.png"
            image.save(path, "PNG")
            relative = "live.png"
        elif jpeg:
            # 客户机直接缩放并输出 JPEG，宿主无需再解码重编码。
            try:
                max_width = max(320, min(1920, int(params.get("max_width") or 1568)))
            except (TypeError, ValueError):
                max_width = 1568
            try:
                quality = max(30, min(95, int(params.get("quality") or 82)))
            except (TypeError, ValueError):
                quality = 82
            max_height = max(1, int(round(max_width * 980 / 1568)))
            if image.width > max_width or image.height > max_height:
                resampling = getattr(Image, "Resampling", Image).BILINEAR
                image.thumbnail((max_width, max_height), resampling)
            if image.mode != "RGB":
                image = image.convert("RGB")
            folder = self.out / "screenshots"
            folder.mkdir(parents=True, exist_ok=True)
            name = f"sandbox-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.jpg"
            path = folder / name
            image.save(path, "JPEG", quality=quality)
            relative = f"screenshots/{name}"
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
        result = {
            "ok": True,
            "relative": relative,
            "width": image.width,
            "height": image.height,
            "method": method,
            "output": f"截图已保存到 out/{relative}",
        }
        if jpeg:
            result["format"] = "jpeg"
        return result

    def fast_frame(self, params: dict) -> dict:
        """低延迟抓帧：GDI 区域抓取 + 缩放 JPEG，供极速动作循环使用。"""
        from PIL import Image, ImageGrab

        started = time.perf_counter()
        raw_region = params.get("region")
        region = None
        if isinstance(raw_region, (list, tuple)) and len(raw_region) >= 4:
            try:
                region = [int(float(v)) for v in raw_region[:4]]
            except (TypeError, ValueError):
                region = None
        try:
            max_width = max(128, min(1280, int(params.get("max_width") or 384)))
        except (TypeError, ValueError):
            max_width = 384
        try:
            quality = max(30, min(90, int(params.get("quality") or 65)))
        except (TypeError, ValueError):
            quality = 65
        grab_started = time.perf_counter()
        method = "gdi"
        image = None
        used_region = None
        screen_w = screen_h = 0
        grabber = _fast_grabber()
        if grabber is not None:
            try:
                screen_w, screen_h = grabber.screen_size()
                got = grabber.grab(region, max_width)
                if not got:
                    got = grabber.grab(region)
                if got:
                    image, used_region = got
            except Exception:
                image = None
        if image is None:
            method = "grab"
            full = ImageGrab.grab(all_screens=True)
            screen_w, screen_h = full.width, full.height
            if region:
                rx = max(0, min(screen_w - 1, region[0]))
                ry = max(0, min(screen_h - 1, region[1]))
                rw = max(1, min(screen_w - rx, region[2]))
                rh = max(1, min(screen_h - ry, region[3]))
            else:
                rx, ry, rw, rh = 0, 0, screen_w, screen_h
            image = full.crop((rx, ry, rx + rw, ry + rh))
            used_region = [rx, ry, rw, rh]
        capture_ms = max(1, int(round((time.perf_counter() - grab_started) * 1000)))
        encode_started = time.perf_counter()
        if image.width > max_width:
            new_h = max(1, int(round(image.height * max_width / float(image.width))))
            image = image.resize((max_width, new_h), Image.BILINEAR)
        if image.mode != "RGB":
            image = image.convert("RGB")
        folder = self.out / "fast"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "frame.jpg"
        image.save(path, "JPEG", quality=quality)
        encode_ms = max(1, int(round((time.perf_counter() - encode_started) * 1000)))
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        return {
            "ok": True,
            "relative": "fast/frame.jpg",
            "width": image.width,
            "height": image.height,
            "format": "jpeg",
            "method": method,
            "region": used_region,
            "screen_w": screen_w,
            "screen_h": screen_h,
            "bytes": size,
            "capture_ms": capture_ms,
            "encode_ms": encode_ms,
            "total_ms": max(1, int(round((time.perf_counter() - started) * 1000))),
            "output": f"极速画面已更新（{image.width}x{image.height}）",
        }

    def fast_step(self, params: dict) -> dict:
        """在同一个客户机请求内执行输入 → 等待重绘 → 抓下一帧。"""
        started = time.perf_counter()
        kind = str(params.get("kind") or "none").strip().lower()
        action_ms = 0
        extra: dict = {}
        if kind == "keys":
            keys = str(params.get("keys") or "").strip()
            if not keys:
                return {"ok": False, "error": "fast_step 缺少 keys"}
            result = self.keyboard_act({
                "action": "keys", "keys": keys, "hold_ms": 3, "interval_ms": 0,
            })
            if not result.get("ok"):
                return result
            action_ms = int(result.get("elapsed_ms") or 0)
            extra = {"action": "keys", "keys": keys}
        elif kind == "click":
            try:
                x = int(float(params.get("x")))
                y = int(float(params.get("y")))
            except (TypeError, ValueError):
                return {"ok": False, "error": "fast_step click 需要 x,y"}
            user32 = self._pointer_user32()
            sw = int(user32.GetSystemMetrics(0) or 0)
            sh = int(user32.GetSystemMetrics(1) or 0)
            x, y = self._clamp_point(x, y, sw, sh)
            click_started = time.perf_counter()
            self._click_at(user32, x, y, "left", 3.0, 5.0)
            action_ms = max(1, int(round((time.perf_counter() - click_started) * 1000)))
            extra = {"action": "click", "x": x, "y": y,
                     "pointer": {"x": x, "y": y, "screen_w": sw, "screen_h": sh}}
        elif kind not in ("none", ""):
            return {"ok": False, "error": f"不支持的 fast_step 类型：{kind}"}
        try:
            settle_ms = max(0.0, min(500.0, float(params.get("settle_ms", 25))))
        except (TypeError, ValueError):
            settle_ms = 25.0
        if settle_ms > 0:
            time.sleep(settle_ms / 1000.0)
        frame = self.fast_frame(params)
        if not frame.get("ok"):
            return frame
        frame.update(extra)
        frame["action_ms"] = action_ms
        frame["settle_ms"] = int(round(settle_ms))
        frame["step_rpc_ms"] = max(1, int(round((time.perf_counter() - started) * 1000)))
        return frame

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
        if action == "browser":
            return self.browser.handle(str(params.get("action") or "status"), params)
        if action == "wait":
            return self.wait_action(params)
        if action == "screenshot":
            return self.screenshot(params)
        if action == "fast_frame":
            return self.fast_frame(params)
        if action == "fast_step":
            return self.fast_step(params)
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
            time.sleep(0.0025)
        self.log("agent loop stopped")
        return 0

    def _scan_once(self) -> None:
        # 不再依赖共享目录的新文件通知：增量读取同一个追加日志。按 id 去重，
        # 因此即使客户机看到延迟或从头重读，也不会重复执行有副作用的动作。
        for request in self._requests_tail.read_new():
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

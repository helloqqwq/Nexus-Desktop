"""游戏守护：检测游戏与启动器，自动隐藏悬浮球，并按用户确认做一次可逆优化。

优化只作用于 Nexus 自身与 Windows 电源计划，可随时恢复：
- 切换到 Windows 高性能电源计划（记录原计划，退出游戏后恢复）
- 把 Nexus 自身进程树降到低于正常优先级
- 释放自身工作集
不会结束、不修改用户的其他程序。
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path

from .perf import process_table, process_tree

_IS_WIN = os.name == "nt"

HIGH_PERF_SCHEME = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
_BELOW_NORMAL = 0x00004000
_NORMAL = 0x00000020
_PROCESS_QUERY_LIMITED = 0x1000
_PROCESS_SET_INFORMATION = 0x0200
_CREATE_NO_WINDOW = 0x08000000

# 常见游戏平台
LAUNCHERS = {
    "steam.exe": "Steam",
    "epicgameslauncher.exe": "Epic Games",
    "battle.net.exe": "Battle.net",
    "eadesktop.exe": "EA App",
    "ubisoftconnect.exe": "Ubisoft Connect",
    "goggalaxy.exe": "GOG Galaxy",
    "wegame.exe": "WeGame",
    "riotclientservices.exe": "Riot Client",
}

# 游戏安装目录特征：命中即视为游戏进程（排除启动器与辅助进程）
GAME_DIR_MARKERS = (
    "\\steamapps\\common\\",
    "\\epic games\\",
    "\\gog galaxy\\games\\",
    "\\ubisoft game launcher\\games\\",
    "\\riot games\\",
    "\\battle.net\\games\\",
    "\\wegameapps\\",
)

# 常见游戏可执行文件（应对无边框全屏、无法从目录判断的情况）
KNOWN_GAMES = {
    "cs2.exe", "dota2.exe", "valorant.exe", "league of legends.exe",
    "genshinimpact.exe", "yuanshen.exe", "starrail.exe", "zenlesszonezero.exe",
    "pubg.exe", "tslgame.exe", "r5apex.exe", "apex_dx12.exe",
    "gta5.exe", "rdr2.exe", "eldenring.exe", "cyberpunk2077.exe",
    "overwatch.exe", "destiny2.exe", "warframe.x64.exe", "wot.exe",
    "worldofwarships.exe", "crossfire.exe", "dnf.exe", "minecraft.windows.exe",
}
_SKIP_PATH = {"explorer.exe", "svchost.exe", "runtimebroker.exe", "searchapp.exe"}
# 位于游戏目录、但不属于游戏本身的常驻程序
_NON_GAME = {
    "wallpaper64.exe", "wallpaper32.exe", "steamwebhelper.exe",
    "steam.exe", "steamservice.exe", "steamerrorreporter.exe",
}

if _IS_WIN:
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _psapi = ctypes.WinDLL("psapi", use_last_error=True)
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = ctypes.c_void_p
    _kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    _kernel32.SetPriorityClass.restype = wintypes.BOOL
    _kernel32.SetProcessWorkingSetSize.argtypes = [
        ctypes.c_void_p, ctypes.c_ssize_t, ctypes.c_ssize_t]
    _psapi.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
    _psapi.EmptyWorkingSet.restype = wintypes.BOOL


def _process_path(pid: int) -> str:
    if not _IS_WIN:
        return ""
    handle = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if _kernel32.QueryFullProcessImageNameW(
                handle, 0, buf, ctypes.byref(size)):
            return buf.value
    finally:
        _kernel32.CloseHandle(handle)
    return ""


def _fullscreen_app() -> bool:
    """Windows 通知状态为 D3D 全屏时视为正在游戏。"""
    if not _IS_WIN:
        return False
    try:
        state = ctypes.c_int(0)
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        return state.value == 3
    except Exception:
        return False


def _foreground_pid() -> int:
    if not _IS_WIN:
        return 0
    try:
        hwnd = int(ctypes.windll.user32.GetForegroundWindow() or 0)
        if not hwnd:
            return 0
        pid = wintypes.DWORD(0)
        ctypes.windll.user32.GetWindowThreadProcessId(
            wintypes.HWND(hwnd), ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def _detect() -> tuple[str, str]:
    """返回 (启动器名称, 游戏名称)；没有则为空字符串。

    游戏只认前台进程或 D3D 全屏状态，避免把位于游戏目录里的
    壁纸、语音、商店等后台程序误判成正在游戏。
    """
    if not _IS_WIN:
        return "", ""
    try:
        table = process_table()
    except Exception:
        table = {}
    launcher = ""
    for _pid, (_ppid, _threads, name) in table.items():
        low = (name or "").lower()
        if low in LAUNCHERS:
            launcher = LAUNCHERS[low]
            break

    game = ""
    pid = _foreground_pid()
    fg_name = ""
    if pid:
        fg_name = (table.get(pid, (0, 0, ""))[2] or "").lower()
    if _fullscreen_app():
        if fg_name and fg_name not in _SKIP_PATH and fg_name not in LAUNCHERS \
                and fg_name not in _NON_GAME:
            game = Path(fg_name).stem
        elif not fg_name:
            game = "全屏游戏"
    if not game and pid and fg_name and fg_name not in _SKIP_PATH \
            and fg_name not in LAUNCHERS and fg_name not in _NON_GAME:
        path = _process_path(pid).lower()
        if fg_name in KNOWN_GAMES or any(marker in path for marker in GAME_DIR_MARKERS):
            if not any(word in fg_name for word in
                       ("launcher", "helper", "crash", "setup", "uninstall")):
                game = Path(path or fg_name).stem
    return launcher, game


def _active_scheme() -> str:
    try:
        out = subprocess.run(
            ["powercfg", "/getactivescheme"], capture_output=True, text=True,
            errors="ignore", timeout=6,
            creationflags=_CREATE_NO_WINDOW if _IS_WIN else 0)
        match = re.search(r"([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})", out.stdout or "")
        return match.group(1).lower() if match else ""
    except Exception:
        return ""


def _set_scheme(guid: str) -> bool:
    if not _IS_WIN or not guid:
        return False
    try:
        out = subprocess.run(
            ["powercfg", "/setactive", guid], capture_output=True, text=True,
            errors="ignore", timeout=8, creationflags=_CREATE_NO_WINDOW)
        return out.returncode == 0
    except Exception:
        return False


def _set_priority(cls: int) -> int:
    if not _IS_WIN:
        return 0
    done = 0
    for pid in process_tree(os.getpid()):
        handle = _kernel32.OpenProcess(_PROCESS_SET_INFORMATION | _PROCESS_QUERY_LIMITED, False, pid)
        if not handle:
            continue
        try:
            if _kernel32.SetPriorityClass(handle, cls):
                done += 1
        finally:
            _kernel32.CloseHandle(handle)
    return done


def _trim_tree() -> int:
    if not _IS_WIN:
        return 0
    done = 0
    for pid in process_tree(os.getpid()):
        handle = _kernel32.OpenProcess(_PROCESS_SET_INFORMATION | _PROCESS_QUERY_LIMITED, False, pid)
        if not handle:
            continue
        try:
            _psapi.EmptyWorkingSet(handle)
            _kernel32.SetProcessWorkingSetSize(handle, -1, -1)
            done += 1
        finally:
            _kernel32.CloseHandle(handle)
    return done


class GameGuard:
    """后台轮询游戏状态；状态变化时回调 UI。"""

    def __init__(self, config, on_launcher=None, on_game_start=None, on_game_end=None):
        self.config = config
        self._on_launcher = on_launcher
        self._on_game_start = on_game_start
        self._on_game_end = on_game_end
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._launcher = ""
        self._game = ""
        self._prompted_for = ""
        self._declined_for = ""
        self._optimized = False
        self._scheme_before = ""
        self._last_actions: list[str] = []
        self._last_warnings: list[str] = []
        self._primed = False

    # ---------- 设置 ----------
    def enabled(self) -> bool:
        return bool(self.config.get("game.guard", True))

    def prompt_enabled(self) -> bool:
        return bool(self.config.get("game.prompt", True))

    def auto_optimize(self) -> bool:
        return bool(self.config.get("game.auto_optimize", False))

    def status(self) -> dict:
        with self._lock:
            return {
                "ok": True,
                "enabled": self.enabled(),
                "prompt": self.prompt_enabled(),
                "auto": self.auto_optimize(),
                "launcher": self._launcher,
                "game": self._game,
                "optimized": self._optimized,
                "actions": list(self._last_actions),
                "warnings": list(self._last_warnings),
            }

    # ---------- 生命周期 ----------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="nexus-game-guard")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.restore(force=True)

    def _loop(self) -> None:
        while not self._stop.wait(4.0):
            try:
                self._tick()
            except Exception:
                pass

    def _tick(self) -> None:
        if not self.enabled():
            return
        launcher, game = _detect()
        if not self._primed:
            # 首次采样只建立基线：启动前就开着的 Steam 不重复弹提醒。
            self._primed = True
            with self._lock:
                self._launcher = launcher
                self._game = game
            if game:
                self._fire(self._on_game_start, game)
            return
        appeared = ""
        disappeared = ""
        started = ""
        ended = ""
        with self._lock:
            if launcher != self._launcher:
                if launcher and not self._launcher:
                    appeared = launcher
                if not launcher:
                    if self._launcher:
                        disappeared = self._launcher
                    self._declined_for = ""
                self._launcher = launcher
            if game and not self._game:
                self._game = game
                started = game
            elif not game and self._game:
                ended = self._game
                self._game = ""
        if appeared:
            if self.auto_optimize() and not self._optimized:
                self.optimize()
            elif (self.prompt_enabled() and not self._optimized
                  and self._declined_for != appeared):
                self._prompted_for = appeared
                self._fire(self._on_launcher, appeared)
        if started:
            if self.auto_optimize() and not self._optimized:
                self.optimize()
            self._fire(self._on_game_start, started)
        if ended:
            if self._optimized:
                self.restore()
            self._fire(self._on_game_end, ended)
        elif disappeared and self._optimized and not self._game:
            # 只开了平台、没有真正进游戏就退出时，也把优化恢复掉
            self.restore()

    @staticmethod
    def _fire(callback, value: str) -> None:
        if callback is None:
            return
        try:
            callback(value)
        except Exception:
            pass

    def decline(self, launcher: str = "") -> None:
        with self._lock:
            self._declined_for = launcher or self._launcher
            self._prompted_for = ""

    # ---------- 优化 ----------
    def optimize(self) -> dict:
        with self._lock:
            if self._optimized:
                return {"ok": True, "already": True, "actions": list(self._last_actions),
                        "warnings": list(self._last_warnings)}
            actions: list[str] = []
            warnings: list[str] = []
            before = _active_scheme()
            if before:
                self._scheme_before = before
            if before and before != HIGH_PERF_SCHEME:
                if _set_scheme(HIGH_PERF_SCHEME):
                    actions.append("已切换到高性能电源计划")
                else:
                    warnings.append("电源计划切换被系统拒绝")
            count = _set_priority(_BELOW_NORMAL)
            if count:
                actions.append(f"已降低 {count} 个 Nexus 进程的优先级")
            if _trim_tree():
                actions.append("已释放 Nexus 自身内存")
            self._optimized = True
            self._last_actions = actions
            self._last_warnings = warnings
            return {"ok": True, "optimized": True, "actions": actions, "warnings": warnings}

    def restore(self, force: bool = False) -> dict:
        with self._lock:
            if not self._optimized and not force:
                return {"ok": True, "optimized": False}
            actions: list[str] = []
            if self._scheme_before and _set_scheme(self._scheme_before):
                actions.append("已恢复原电源计划")
            _set_priority(_NORMAL)
            self._optimized = False
            self._last_actions = actions
            self._last_warnings = []
            return {"ok": True, "optimized": False, "actions": actions}

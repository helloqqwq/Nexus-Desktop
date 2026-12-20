"""Windows Sandbox 一次性隔离测试编排。

沙箱拥有独立、临时的文件系统与注册表。宿主只映射本次明确选择的安装包、
只读 Nexus 运行时和一次性请求队列；沙箱关闭后，安装、登录状态、注册表和
临时文件全部丢弃，宿主不保留测试产物。

安全边界：
- 不映射程序根目录（其中可能有 data/config.dat、nexus.db 和密钥）；
- 不映射用户主目录，只复制明确选择且通过敏感路径检查的测试文件；
- 网络、剪贴板、音频、视频、打印机默认关闭；
- 只接受本次 run_id 的响应，截图等临时文件只能位于本次运行目录；
- 只有用户显式选择“导出产物”时，才把指定文件复制到正常目录。
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid
import winreg
from ctypes import wintypes
from pathlib import Path
from xml.sax.saxutils import escape

from . import audit as runtime_audit
from .computer_profiles import ComputerProfiles, agent_role
from .sandbox_proto import JsonlTail, append_jsonl, atomic_json, read_json, read_jsonl
from .computer_runtime import GUEST_PATH as COMPUTER_PATH
from .computer_runtime import GUEST_ROOT as COMPUTER_TOOLS
from .computer_runtime import RuntimeManager
from .sandbox_stream import VideoStreamServer


log = logging.getLogger("nexus.sandbox")

_CREATE_NO_WINDOW = 0x08000000
_FEATURE = "Containers-DisposableClientVM"
_SANDBOX_EXE = "WindowsSandbox.exe"
_SESSION_PROCESS_NAMES = (
    "WindowsSandboxRemoteSession.exe", "WindowsSandboxClient.exe",
)
_EXCHANGE = r"C:\NexusExchange"
_RUNTIME = r"C:\NexusRuntime"

# 即使被明确选择，也绝不复制这些位置的文件进入沙箱。
_DENY_PARTS = (
    "\\.ssh", "\\id_rsa", "\\id_ed25519", "\\cookies", "\\login data",
    "\\web data", "\\local state", "\\microsoft\\credentials",
    "\\microsoft\\protect", "\\ntuser.dat",
)

_state_lock = threading.RLock()
_default_manager: "SandboxManager | None" = None


def set_default_manager(manager: "SandboxManager | None") -> None:
    global _default_manager
    with _state_lock:
        _default_manager = manager


def get_default_manager(config=None) -> "SandboxManager":
    global _default_manager
    with _state_lock:
        if _default_manager is None:
            if config is None:
                raise RuntimeError("沙箱管理器尚未初始化")
            _default_manager = SandboxManager(config)
        return _default_manager


def _remove_tree(path: Path) -> None:
    """删除一次性目录；遇到 junction/符号链接只删链接，绝不跟随到安装目录。"""
    if not path.exists() and not path.is_symlink():
        return

    def walk(directory: Path) -> None:
        with os.scandir(directory) as entries:
            for entry in entries:
                item = Path(entry.path)
                try:
                    attributes = entry.stat(follow_symlinks=False).st_file_attributes
                except OSError:
                    attributes = 0
                if entry.is_symlink() or attributes & 0x0400:
                    try:
                        os.unlink(item)
                    except OSError:
                        os.rmdir(item)
                elif entry.is_dir(follow_symlinks=False):
                    walk(item)
                else:
                    try:
                        os.unlink(item)
                    except OSError:
                        os.chmod(item, 0o700)
                        os.unlink(item)
        os.rmdir(directory)

    try:
        attributes = path.lstat().st_file_attributes
    except OSError:
        attributes = 0
    if path.is_symlink() or attributes & 0x0400:
        try:
            path.unlink()
        except OSError:
            path.rmdir()
        return
    walk(path)


def _run_hidden(cmd: list[str], timeout: int = 12) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, text=True, errors="ignore", timeout=timeout,
        creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def _edition() -> tuple[str, int]:
    edition = ""
    build = 0
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
        ) as key:
            try:
                edition = str(winreg.QueryValueEx(key, "EditionID")[0] or "")
            except OSError:
                pass
            try:
                build = int(winreg.QueryValueEx(key, "CurrentBuildNumber")[0] or 0)
            except (OSError, ValueError):
                try:
                    build = int(winreg.QueryValueEx(key, "CurrentBuild")[0] or 0)
                except (OSError, ValueError):
                    pass
    except OSError:
        pass
    return edition, build


def _memory_mb() -> int:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD),
            ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(stat)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            total = int(stat.ullTotalPhys / (1024 * 1024))
            return max(2048, min(8192, total // 4))
    except Exception:
        pass
    return 4096


def _sandbox_exe() -> str:
    found = shutil.which(_SANDBOX_EXE)
    if found:
        return found
    candidates = [
        Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / _SANDBOX_EXE,
        Path(os.environ.get("ProgramFiles") or r"C:\Program Files")
        / "WindowsApps" / _SANDBOX_EXE,
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return ""


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _feature_state_from_cbs() -> tuple[int | None, str]:
    """从 CBS 注册表推断可选功能状态，作为 WMI 查询失败时的回退。

    部分机器的 Win32_OptionalFeature 会因组件存储错误（例如 0x800f0831）
    整体查询失败，但注册表里的功能包状态仍然可读。CurrentState 取值：
    112=已安装并启用，80=已暂存，64=未启用。只看不带语言后缀的主包，
    并取版本号最新的一项。
    """
    root = (r"SOFTWARE\Microsoft\Windows\CurrentVersion"
            r"\Component Based Servicing\Packages")
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as key:
            index = 0
            candidates: list[tuple[tuple[int, ...], int]] = []
            while True:
                try:
                    name = winreg.EnumKey(key, index)
                    index += 1
                except OSError:
                    break
                low = name.lower()
                if "containers-disposableclientvm" not in low:
                    continue
                # 语言包（en-US、zh-CN）与 merged 包不用于判定主功能。
                if "~en-us~" in low or "~zh-cn~" in low or "-merged-" in low:
                    continue
                try:
                    with winreg.OpenKey(key, name) as pkg:
                        state = int(winreg.QueryValueEx(pkg, "CurrentState")[0])
                except OSError:
                    continue
                version: tuple[int, ...] = ()
                for part in name.split("~"):
                    if part.count(".") >= 3 and all(p.isdigit() for p in part.split(".")):
                        version = tuple(int(p) for p in part.split("."))
                candidates.append((version, state))
    except OSError as exc:
        return None, f"CBS 注册表读取失败：{exc}"
    if not candidates:
        return None, "CBS 注册表未找到 Containers-DisposableClientVM 包"
    candidates.sort(key=lambda item: item[0])
    state = candidates[-1][1]
    if state == 112:
        return 1, f"CBS CurrentState={state}（已安装）"
    if state in (64, 80):
        return 2, f"CBS CurrentState={state}（未启用/未完成）"
    return None, f"CBS CurrentState={state}（无法识别）"


def _services_running(names: tuple[str, ...]) -> bool:
    """通过 SCM 判断计算服务是否运行；失败时返回 False，不作为唯一判据。"""
    try:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        advapi32.OpenSCManagerW.argtypes = [
            wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        advapi32.OpenSCManagerW.restype = wintypes.SC_HANDLE
        advapi32.OpenServiceW.argtypes = [
            wintypes.SC_HANDLE, wintypes.LPCWSTR, wintypes.DWORD]
        advapi32.OpenServiceW.restype = wintypes.SC_HANDLE
        advapi32.QueryServiceStatus.argtypes = [
            wintypes.SC_HANDLE, ctypes.c_void_p]
        advapi32.QueryServiceStatus.restype = wintypes.BOOL
        advapi32.CloseServiceHandle.argtypes = [wintypes.SC_HANDLE]
        advapi32.CloseServiceHandle.restype = wintypes.BOOL

        class SERVICE_STATUS(ctypes.Structure):
            _fields_ = [
                ("dwServiceType", wintypes.DWORD),
                ("dwCurrentState", wintypes.DWORD),
                ("dwControlsAccepted", wintypes.DWORD),
                ("dwWin32ExitCode", wintypes.DWORD),
                ("dwServiceSpecificExitCode", wintypes.DWORD),
                ("dwCheckPoint", wintypes.DWORD),
                ("dwWaitHint", wintypes.DWORD),
            ]

        scm = advapi32.OpenSCManagerW(None, None, 0x0001)  # SC_MANAGER_CONNECT
        if not scm:
            return False
        try:
            for name in names:
                service = advapi32.OpenServiceW(scm, name, 0x0004)  # SERVICE_QUERY_STATUS
                if not service:
                    return False
                try:
                    status = SERVICE_STATUS()
                    if not advapi32.QueryServiceStatus(
                            service, ctypes.byref(status)):
                        return False
                    if status.dwCurrentState != 4:  # SERVICE_RUNNING
                        return False
                finally:
                    advapi32.CloseServiceHandle(service)
            return True
        finally:
            advapi32.CloseServiceHandle(scm)
    except Exception:
        return False


class _SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", ctypes.c_ulong),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def _run_elevated_dism() -> tuple[bool, int]:
    """通过一次 UAC 提权启用可选功能；不修改 PowerShell 执行策略。"""
    see = _SHELLEXECUTEINFOW()
    see.cbSize = ctypes.sizeof(see)
    see.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    see.lpVerb = "runas"
    see.lpFile = "dism.exe"
    see.lpParameters = (
        f"/online /enable-feature /featurename:{_FEATURE} /all /norestart"
    )
    see.nShow = 0  # SW_HIDE
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    if not shell32.ShellExecuteExW(ctypes.byref(see)):
        error = ctypes.get_last_error()
        return False, error
    if not see.hProcess:
        return False, 0
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    try:
        kernel32.WaitForSingleObject(see.hProcess, 15 * 60 * 1000)
        code = wintypes.DWORD(1)
        kernel32.GetExitCodeProcess(see.hProcess, ctypes.byref(code))
        # 0=成功；3010=成功但需要重启（ERROR_SUCCESS_REBOOT_REQUIRED）。
        return code.value in (0, 3010), int(code.value)
    finally:
        kernel32.CloseHandle(see.hProcess)


class SandboxManager:
    def __init__(self, config, emit=None):
        self.config = config
        self._emit = emit
        self.runtime = RuntimeManager(config)
        # 多台可命名电脑的档案：关闭沙盒后工作区仍保留在宿主数据目录。
        self.profiles = ComputerProfiles(config)
        self._lock = threading.RLock()
        self._queue_lock = threading.Lock()
        # 响应日志按偏移增量读取；高频请求时不再每次都解析整个 responses.jsonl。
        self._response_lock = threading.Lock()
        self._response_tails: dict[str, JsonlTail] = {}
        self._response_cache: dict[str, dict] = {}
        self._cap_cache: dict = {}
        self._cap_at = 0.0
        self._run: dict | None = None
        self._proc: subprocess.Popen | None = None
        self._session_pids: set[int] = set()
        self._session_known_pids: set[int] = set()
        self._session_baseline: set[int] | None = None
        self._display: dict = {}
        self._video_server: VideoStreamServer | None = None
        self._video_info: dict = {}
        self._video_status: dict = {}
        self._video_prepare_thread: threading.Thread | None = None
        self._video_prepare_result: dict = {}
        self._video_starting = False
        self._monitor: threading.Thread | None = None
        self._window_guard = None
        self._cleaning = False
        self._cleanup_thread: threading.Thread | None = None
        self._cleanup_started_at = 0.0
        self._state = "idle"
        self._message = ""
        self._last_heartbeat = 0.0
        self._stop_requested = False
        self._start_phase = ""
        self._start_detail = ""
        self._start_at = 0.0
        # 全部都是一次性运行数据：即使位于数据目录，也不做长期归档。
        self.root = Path(config.dir) / "sandbox-tmp"
        self.root.mkdir(parents=True, exist_ok=True)

    # ---------------- 能力检测 / 启用 ----------------
    def capabilities(self, refresh: bool = False) -> dict:
        with self._lock:
            if not refresh and self._cap_cache and time.time() - self._cap_at < 60:
                return dict(self._cap_cache)
        edition, build = _edition()
        unsupported = edition.lower() in {
            "core", "corecountryspecific", "coresinglelanguage", "home",
            "homechina", "homepremium", "starter",
        } or (build and build < 18362)
        state = None
        detection = ""
        detection_error = ""
        # 先读 CBS 注册表：它通常是毫秒级，而部分机器的 Win32_OptionalFeature
        # 会因组件存储损坏而长时间挂起（实测 12 秒超时）。CBS 能明确判定时
        # 不再等待 WMI，避免每次启动都卡住。
        if os.name == "nt" and not unsupported:
            state, cbs_note = _feature_state_from_cbs()
            if state is not None:
                detection = "cbs_registry"
            else:
                detection_error = cbs_note
        if state is None and os.name == "nt" and not unsupported:
            try:
                out = _run_hidden([
                    "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                    "(Get-CimInstance Win32_OptionalFeature -Filter "
                    f"\"Name='{_FEATURE}'\").InstallState",
                ], timeout=8)
                digits = "".join(ch for ch in (out.stdout or "") if ch.isdigit())
                if out.returncode == 0 and digits:
                    state = int(digits[:1])
                    detection = "wmi"
                    detection_error = ""
                else:
                    detection_error = (
                        (detection_error + "；" if detection_error else "")
                        + ((out.stderr or out.stdout or "").strip()[-500:]
                           or f"PowerShell exit={out.returncode}"))
            except (OSError, subprocess.SubprocessError) as exc:
                detection_error = (
                    (detection_error + "；" if detection_error else "")
                    + f"{type(exc).__name__}: {exc}")
        exe = _sandbox_exe()
        services_ok = _services_running(("vmcompute", "hns")) if os.name == "nt" else False
        if state is None and exe and services_ok:
            # 可执行文件存在且 Hyper-V 计算服务、主机网络服务都在运行：
            # 即使功能状态查不到，也按可用处理，启动失败再由真实错误兜底。
            state = 1
            detection = "services_inference"
        enabled = state == 1 and bool(exe)
        if unsupported:
            code = "unsupported"
            message = "当前 Windows 版本不支持 Windows 沙盒，需要专业版、企业版或教育版。"
        elif enabled:
            code = "ready"
            message = "Windows 沙盒已就绪。"
        elif state == 1 and not exe:
            code = "reboot_required"
            message = "Windows 沙盒功能已启用，可能需要重启电脑后才能使用。"
        elif state == 2:
            code = "disabled"
            message = "Windows 沙盒尚未启用。启用时需要管理员确认，完成后需重启电脑。"
        else:
            code = "unavailable"
            message = "无法确认 Windows 沙盒状态，请检查系统版本、虚拟化支持和可选功能。"
        result = {
            "ok": True,
            "supported": not unsupported,
            "edition": edition,
            "build": build,
            "feature": _FEATURE,
            "feature_state": state,
            "feature_detection": detection,
            "feature_detection_error": detection_error[-800:],
            "services_running": services_ok,
            "enabled": enabled,
            "exe": exe,
            "is_admin": _is_admin(),
            "can_enable": not unsupported and state in (1, 2, None),
            "code": code,
            "message": message,
            "memory_mb": _memory_mb(),
        }
        if detection_error:
            log.warning("Windows 沙盒功能状态探测：%s（state=%s, exe=%s, services=%s）",
                        detection_error, state, bool(exe), services_ok)
        with self._lock:
            self._cap_cache = result
            self._cap_at = time.time()
        return dict(result)

    def enable(self) -> dict:
        cap = self.capabilities(refresh=True)
        if cap.get("enabled"):
            return {"ok": True, "already": True, "reboot_required": False}
        if cap.get("feature_state") == 1 or cap.get("code") == "reboot_required":
            return {
                "ok": True, "already": True, "reboot_required": True,
                "message": "Windows 沙盒功能已启用，请手动重启电脑后再使用；无需再次授权。",
            }
        if not cap.get("supported"):
            return {"ok": False, "code": "unsupported", "error": cap["message"]}
        try:
            ok, code = _run_elevated_dism()
        except Exception as exc:
            return {"ok": False, "error": f"无法请求管理员权限：{exc}"}
        if not ok:
            if code == 1223:
                return {"ok": False, "cancelled": True, "error": "已取消管理员授权。"}
            return {"ok": False, "error": f"启用 Windows 沙盒失败（退出码 {code}）。"}
        self.capabilities(refresh=True)
        return {
            "ok": True,
            "reboot_required": True,
            "message": "功能已启用。请保存工作并重启电脑，然后回到这里开始隔离测试；Nexus 不会自动重启。",
        }

    # ---------------- 状态 ----------------
    def _set_state(self, state: str, message: str = "") -> None:
        changed = False
        with self._lock:
            changed = state != self._state or message != self._message
            self._state = state
            self._message = message
            if state not in ("preparing", "starting"):
                self._start_phase = ""
                self._start_detail = ""
                self._start_at = 0.0
        if changed:
            runtime_audit.event("sandbox", "state", state=state, message=message[:300],
                                 sandbox_id=(self._run or {}).get("id") if hasattr(self, "_run") else "")
            self._emit_state()

    def _start_progress(self, phase: str, detail: str = "") -> None:
        with self._lock:
            self._start_phase = phase
            self._start_detail = detail
            if not self._start_at:
                self._start_at = time.time()
            state = self._state
        runtime_audit.event("sandbox", "start_progress", phase=phase, detail=detail[:300])
        self._set_state(state, detail or phase)

    def _emit_state(self) -> None:
        if self._emit is None:
            return
        try:
            self._emit({"type": "sandbox_state", **self.status()})
        except Exception:
            pass

    def recoverable_runs(self) -> list[dict]:
        """只发现心跳新鲜、可重新接管的运行；不改变任何进程或目录。"""
        items: list[dict] = []
        for root in self.root.glob("20*"):
            try:
                heartbeat = read_json(root / "control" / "heartbeat.json", limit=65536)
                if not heartbeat:
                    continue
                age = time.time() - float(heartbeat.get("time") or 0)
                if 0 <= age < 30 and (root / "sandbox.wsb").is_file():
                    items.append({
                        "run_id": root.name,
                        "heartbeat_age": round(age, 1),
                        "last_seen": heartbeat.get("time"),
                        "display": heartbeat.get("display") or {},
                    })
            except (OSError, ValueError, TypeError):
                continue
        items.sort(key=lambda item: float(item.get("last_seen") or 0), reverse=True)
        return items

    def _run_snapshot(self) -> dict:
        with self._lock:
            return dict(self._run or {})

    def _profile_info(self, run: dict | None) -> dict:
        ident = str((run or {}).get("profile_id") or "")
        record = self.profiles.get(ident) if ident else None
        if record is None:
            return {}
        return {
            "id": record["id"], "name": record["name"],
            "roles": record["roles"],
            "saved_bytes": record["saved_bytes"],
            "saved_files": record["saved_files"],
            "last_saved_at": record["last_saved_at"],
        }

    def status(self, lightweight: bool = False) -> dict:
        run = self._run_snapshot()
        with self._lock:
            state = self._state
            message = self._message
            last = self._last_heartbeat
            display = dict(self._display)
            video_status = dict(self._video_status)
            session_pids = sorted(self._session_pids)
            start_phase = self._start_phase
            start_detail = self._start_detail
            start_at = self._start_at
            cleaning = self._cleaning
        cap = self.capabilities()
        heartbeat_age = round(time.time() - last, 1) if last else None
        files: list[dict] = []
        out_dir: Path | None = None
        if run:
            out_dir = Path(run["root"]) / "out"
            files = self.list_outputs(out_dir)
        disk = self.disk_usage() if run and state == "running" and not lightweight else {}
        runtime = self.runtime.status()
        return {
            **cap,
            **runtime,
            # 前端与工具使用统一 runtime 命名空间；顶层的 node/python/video
            # 保留给旧调用方，避免破坏兼容性。
            "runtime": runtime,
            "active": bool(run),
            "cleaning": cleaning,
            "persistent_output": bool(run and run.get("profile_id")),
            "disk_budget_gb": 5,
            "disk_used_gb": disk.get("used_gb"),
            "disk_free_gb": disk.get("free_gb"),
            "disk_source": disk.get("source", ""),
            "disk_budget_exceeded": bool(disk.get("budget_exceeded")),
            "state": state if run else ("ready" if cap.get("enabled") else cap["code"]),
            "state_message": message,
            "start_phase": start_phase,
            "start_detail": start_detail,
            "start_elapsed": max(0, round(time.time() - start_at, 1)) if start_at else 0,
            "run_id": run.get("id", ""),
            "profile": self._profile_info(run),
            "profiles": self.profiles.list(),
            "profile_saved": bool(run.get("saved")),
            "profile_discard": bool(run.get("discard")),
            "network": bool(run.get("network")),
            "task": run.get("task", ""),
            "started_at": run.get("started_at", 0),
            "heartbeat_age": heartbeat_age,
            "display": display,
            # 客户机编码器的实时状态：started_at 变化说明编码器已重启，
            # 前端据此立刻重建播放器，而不是等看门狗超时。
            "video_status": video_status,
            "resolution_4k": display.get("width", 0) >= 3840 and display.get("height", 0) >= 2160,
            "session_pids": session_pids,
            "root": str(run.get("root", "")) if run else "",
            "out_dir": str(out_dir) if out_dir else "",
            "files": files[:30],
            "recoverable": [] if run else self.recoverable_runs(),
            # 没有可接管的心跳、但系统里仍存在沙箱窗口：通常是上次退出遗留，
            # 前端据此提供“关闭未托管的沙箱窗口”入口。
            "untracked_pids": [] if run else self.untracked_pids(),
        }

    def untracked_pids(self) -> list[int]:
        """当前没有托管运行、但系统里仍有沙箱远程会话窗口时返回其 PID。"""
        with self._lock:
            if self._run:
                return []
        try:
            from .sandbox_view import discover_sandbox_pids
            return discover_sandbox_pids()
        except Exception:
            log.debug("枚举未托管沙箱窗口失败", exc_info=True)
            return []

    def cleanup_untracked(self) -> dict:
        """关闭没有控制通道的残留沙箱窗口并清理一次性目录。"""
        pids = self.untracked_pids()
        for pid in pids:
            try:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
                    capture_output=True, timeout=8,
                    creationflags=_CREATE_NO_WINDOW,
                )
            except (OSError, subprocess.SubprocessError):
                pass
        self.cleanup_stale()
        log.info("已关闭未托管的沙箱窗口：%s", pids)
        return {"ok": True, "closed": len(pids), "pids": pids}

    def is_result(self, path: Path) -> bool:
        """只允许预览当前运行中的临时截图；关闭后路径即失效。"""
        run = self._run_snapshot()
        if not run:
            return False
        try:
            target = path.resolve()
            out = (Path(run["root"]) / "out").resolve()
            return self._inside(target, out)
        except OSError:
            return False

    @staticmethod
    def _inside(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False

    def list_outputs(self, out_dir: Path, limit: int = 40) -> list[dict]:
        items = []
        try:
            root = out_dir.resolve()
            paths = [p for p in root.rglob("*") if p.is_file()]
            paths.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            for path in paths[:200]:
                try:
                    target = path.resolve()
                    if not self._inside(target, root):
                        continue
                    stat = path.stat()
                    items.append({
                        "name": path.name,
                        "relative": str(path.relative_to(root)).replace("\\", "/"),
                        "path": str(path),
                        "size": stat.st_size,
                        "mtime": stat.st_mtime,
                        "kind": "image" if path.suffix.lower() in
                                (".png", ".jpg", ".jpeg", ".webp") else "file",
                    })
                    if len(items) >= limit:
                        break
                except OSError:
                    continue
        except OSError:
            pass
        return items

    # ---------------- 输入文件 / 运行时 ----------------
    def _allowed_source(self, path: Path, explicit: bool) -> None:
        low = str(path).lower()
        if any(part in low for part in _DENY_PARTS):
            raise PermissionError("为避免泄露凭据，该位置不能带入沙箱。")
        # 只禁止 Nexus 自己的配置、数据库和密钥；普通软件测试目录中可能也有
        # config.json，不能按文件名全局误杀。data/files 输出目录仍可正常选择。
        sensitive = {
            Path(self.config.path).resolve(),
            Path(self.config.db_path).resolve(),
            (self.config.dir / "config.json").resolve(),
            (self.config.dir / "secret.key").resolve(),
            (self.config.dir / "audit.key").resolve(),
            (self.config.dir / "key.bin").resolve(),
        }
        if path in sensitive:
            raise PermissionError("Nexus 配置、密钥和对话数据不能带入模型电脑。")
        if path == Path.home().resolve() or path.anchor == str(path):
            raise PermissionError("不能把整个用户主目录或驱动器根目录带入模型电脑；请只选择需要的项目或文件。")
        if low in (r"c:\users", r"c:\users\\") or low in (r"c:\\", r"c:"):
            raise PermissionError("不能把整个用户目录或系统盘带入模型电脑。")
        data_dir = Path(self.config.dir).resolve()
        try:
            path.relative_to(data_dir)
            # data/files 是默认产物出口，允许明确选择其中的单个文件或项目。
            # 只有 output_dir 确实是 data 的子目录且不是 data 本身时才放行；
            # 如果用户把 output_dir 配成 data 或其祖先，不能因此放开整个 data。
            allow_output = False
            try:
                output = Path(self.config.output_dir).resolve()
                output.relative_to(data_dir)
                if output != data_dir:
                    path.relative_to(output)
                    allow_output = True
            except ValueError:
                pass
            if not allow_output:
                raise PermissionError("Nexus 配置、密钥、数据库和数据子目录不能带入模型电脑。")
        except ValueError:
            pass
        # 反向检查：选中的目录若是 Nexus data 的祖先，复制它同样会带走密钥和
        # 对话数据库。文件不可能是目录祖先，因此只对目录执行。
        if path.is_dir() and self._inside(data_dir, path):
            raise PermissionError("所选文件夹包含 Nexus 数据目录，请缩小到具体项目或 data/files 产物。")
        if not explicit:
            # Agent 可以读取用户目录中的安装包，但仍需通过启动确认；系统目录中的
            # 运行文件不复制，避免把无关系统组件带进交换目录。
            system_roots = (
                Path(os.environ.get("SystemRoot") or r"C:\Windows").resolve(),
                Path(os.environ.get("ProgramFiles") or r"C:\Program Files").resolve(),
                Path(os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)").resolve(),
            )
            if any(self._inside(path, root) for root in system_roots):
                raise PermissionError("请选择下载目录或工作区中的安装包，而不是已安装的系统程序。")

    def _copy_inputs(self, files: list, payload: Path, explicit: bool) -> list[dict]:
        copied = []
        used = set()
        for raw in files or []:
            if isinstance(raw, dict):
                raw = raw.get("path") or raw.get("host_path") or raw.get("name")
            text = str(raw or "").strip().strip('"')
            if not text:
                continue
            source = Path(os.path.expandvars(os.path.expanduser(text))).resolve()
            if not source.is_file():
                raise FileNotFoundError(f"测试文件不存在：{source}")
            self._allowed_source(source, explicit)
            name = source.name[:120]
            stem, suffix = source.stem, source.suffix
            candidate = name
            index = 2
            while candidate.lower() in used:
                candidate = f"{stem}_{index}{suffix}"
                index += 1
            used.add(candidate.lower())
            dest = payload / candidate
            # 必须完整复制，不能用硬链接：沙箱内若原地修改文件，不能影响用户原件。
            shutil.copy2(str(source), str(dest))
            copied.append({
                "name": candidate,
                "host_path": str(dest),
                "sandbox_path": f"{_EXCHANGE}\\payload\\{candidate}",
                "work_path": f"{_EXCHANGE}\\work\\inputs\\{candidate}",
                "size": dest.stat().st_size,
                "kind": "file",
            })
        return copied

    def _copy_directories(self, directories: list, work: Path,
                          explicit: bool) -> list[dict]:
        """把完整项目冻结到 work/projects，绝不映射或原地修改宿主目录。"""
        copied = []
        used: set[str] = set()
        for raw in directories or []:
            if isinstance(raw, dict):
                raw = raw.get("path") or raw.get("host_path") or raw.get("name")
            text = str(raw or "").strip().strip('"')
            if not text:
                continue
            source = Path(os.path.expandvars(os.path.expanduser(text))).resolve()
            if not source.is_dir():
                raise NotADirectoryError(f"项目文件夹不存在：{source}")
            self._allowed_source(source, explicit)
            candidate = source.name[:100] or "project"
            stem, index = candidate, 2
            while candidate.lower() in used:
                candidate = f"{stem}_{index}"
                index += 1
            used.add(candidate.lower())
            dest = work / "projects" / candidate
            dest.parent.mkdir(parents=True, exist_ok=True)
            # 项目必须按启动时原貌冻结；不能擅自排除 .git、node_modules 或
            # 虚拟环境。复制前扫描 reparse point：符号链接和目录联接可能指向
            # Nexus 数据/凭据，既不能跟随读取，也不能把未知链接带进工作区。
            for current, dirnames, filenames in os.walk(source, followlinks=False):
                for name in dirnames + filenames:
                    entry = Path(current) / name
                    try:
                        mode = entry.lstat().st_mode
                    except OSError as exc:
                        raise OSError(f"无法读取项目条目：{entry}: {exc}") from exc
                    # Python 3.11 的 stat.S_ISLNK 不识别 Windows junction，
                    # Path.is_junction 也尚未提供；必须检查 Win32 reparse point。
                    is_reparse = bool(
                        getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
                        & 0x0400
                    )
                    if stat.S_ISLNK(mode) or is_reparse:
                        raise PermissionError(f"项目包含符号链接或目录联接，已拒绝复制：{entry}")
            shutil.copytree(source, dest, dirs_exist_ok=False, symlinks=True)
            copied.append({
                "name": candidate,
                "host_path": str(source),
                "sandbox_path": f"{_EXCHANGE}\\work\\projects\\{candidate}",
                "kind": "directory",
            })
        return copied

    def _app_runtime_root(self) -> Path | None:
        if not getattr(sys, "frozen", False):
            return None
        root = Path(sys.executable).resolve().parent
        if (root / "Nexus.exe").is_file() and (root / "lib").is_dir() \
                and (root / "_internal").is_dir():
            return root
        return None

    @staticmethod
    def _copy_tree(src: Path, dest: Path) -> None:
        def copy_one(source: str, target: str) -> None:
            try:
                os.link(source, target)
            except OSError:
                shutil.copy2(source, target)

        # 注意：lib/app 在发行版中只有 .pyc，不能按源码项目的习惯排除 *.pyc。
        shutil.copytree(str(src), str(dest), copy_function=copy_one)

    def _prepare_runtime(self, run_root: Path) -> Path:
        source = self._app_runtime_root()
        if source is None:
            raise RuntimeError("模型电脑需要使用完整的 Nexus 安装版或开发打包版，暂不支持直接从 Python 源码启动。")
        # 只能映射一个 runtime 根目录。把 _internal/lib 分别映射到其客户机子目录
        # 会触发 Windows Sandbox 0x80070005（已实机复现）。这里逐文件硬链接合并
        # 到本次 runtime，跨卷或权限不允许时复制；不能用目录联接，因为客户机
        # 不能穿过联接访问未共享的宿主目标。绝不映射整个安装根目录，因此旁边的
        # data/config.dat、nexus.db 不会进入沙箱。
        target = run_root / "runtime"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / "Nexus.exe", target / "Nexus.exe")
        self._copy_tree(source / "_internal", target / "_internal")
        self._copy_tree(source / "lib", target / "lib")
        return target

    @staticmethod
    def _any_sandbox_process() -> bool:
        try:
            out = _run_hidden(["tasklist.exe", "/fi", "IMAGENAME eq WindowsSandbox.exe",
                               "/fo", "csv", "/nh"], timeout=8)
            return "WindowsSandbox.exe".lower() in (out.stdout or "").lower()
        except Exception:
            # 无法确认时不删除，避免清掉仍在使用的映射目录。
            return True

    def cleanup_stale(self) -> None:
        """没有任何沙箱进程时，清理上次异常退出留下的一次性目录。"""
        with self._lock:
            if self._run:
                return
        if self._any_sandbox_process():
            return
        try:
            children = list(self.root.iterdir())
        except OSError:
            return
        for path in children:
            if path.is_dir():
                try:
                    _remove_tree(path)
                except OSError:
                    pass

    def export_all(self, destination: str) -> dict:
        """唯一的持久化出口：由用户明确选择目录并导出当前 out 产物。"""
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "当前没有可导出的测试。"}
        source = (Path(run["root"]) / "out").resolve()
        if not source.is_dir() or not any(source.rglob("*")):
            return {"ok": False, "error": "还没有可导出的报告或截图。"}
        try:
            target_parent = Path(destination).expanduser().resolve()
            target_parent.mkdir(parents=True, exist_ok=True)
            target = target_parent / f"Nexus-Test-{run['id']}"
            if target.exists():
                return {"ok": False, "error": f"导出目录已存在：{target}"}
            # 沙箱可能在 out 中制造链接。逐文件解析并确认仍位于 out，避免把
            # 宿主任意文件当作测试产物复制出去。
            files = []
            for item in source.rglob("*"):
                if not item.is_file():
                    continue
                resolved = item.resolve()
                if not self._inside(resolved, source):
                    return {"ok": False, "error": f"产物路径越界，已拒绝导出：{item.name}"}
                files.append(item)
            target.mkdir(parents=True, exist_ok=False)
            for item in files:
                rel = item.relative_to(source)
                dest = target / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest, follow_symlinks=False)
        except OSError as exc:
            return {"ok": False, "error": f"导出失败：{exc}"}
        return {"ok": True, "path": str(target),
                "output": f"已把本次测试产物导出到 {target}"}

    # ---------------- 启动前对齐 ----------------
    @staticmethod
    def _pe_arch(path: Path) -> str:
        try:
            with path.open("rb") as handle:
                dos = handle.read(64)
                if len(dos) < 64 or dos[:2] != b"MZ":
                    return ""
                offset = int.from_bytes(dos[60:64], "little")
                handle.seek(offset)
                signature = handle.read(4)
                if signature != b"PE\0\0":
                    return ""
                machine = int.from_bytes(handle.read(2), "little")
            return {0x8664: "x64", 0xAA64: "ARM64", 0x014C: "x86"}.get(machine, "")
        except OSError:
            return ""

    def preflight(self, files: list | None = None,
                  directories: list | None = None) -> dict:
        cap = self.capabilities(refresh=True)
        warnings: list[str] = []
        blockers: list[str] = []
        runtime = self._app_runtime_root()
        if runtime is None:
            blockers.append("请使用完整的 Nexus 安装版或开发打包版；源码运行模式无法向沙箱提供独立 Python 运行时。")
        try:
            usage = shutil.disk_usage(str(self.root))
            free_gb = usage.free / (1024 ** 3)
            if free_gb < 2:
                blockers.append(f"临时目录所在磁盘仅剩 {free_gb:.1f} GB，至少需要 2 GB 可用空间。")
            elif free_gb < 8:
                warnings.append(f"磁盘剩余空间为 {free_gb:.1f} GB，大型安装包可能空间不足。")
        except OSError:
            free_gb = 0
            warnings.append("无法读取磁盘剩余空间。")
        items = []
        total = 0
        for raw in files or []:
            if isinstance(raw, dict):
                raw = raw.get("path") or raw.get("host_path")
            try:
                source = Path(str(raw or "")).expanduser().resolve()
                if not source.is_file():
                    blockers.append(f"文件不存在：{source}")
                    continue
                self._allowed_source(source, True)
                size = source.stat().st_size
                total += size
                arch = self._pe_arch(source) if source.suffix.lower() in (
                    ".exe", ".dll", ".sys") else ""
                host_arch = str(os.environ.get("PROCESSOR_ARCHITECTURE") or "AMD64").upper()
                if arch == "ARM64" and host_arch != "ARM64":
                    blockers.append(f"{source.name} 是 ARM64 程序，与当前 x64 主机/沙箱不兼容。")
                elif arch == "x64" and host_arch == "ARM64":
                    warnings.append(f"{source.name} 是 x64 程序，ARM64 沙箱中可能依赖模拟运行。")
                items.append({"name": source.name, "path": str(source),
                              "size": size, "architecture": arch})
            except (OSError, PermissionError, ValueError) as exc:
                blockers.append(str(exc))
        directory_items = []
        for raw in directories or []:
            if isinstance(raw, dict):
                raw = raw.get("path") or raw.get("host_path")
            try:
                source = Path(str(raw or "")).expanduser().resolve()
                if not source.is_dir():
                    blockers.append(f"项目文件夹不存在：{source}")
                    continue
                self._allowed_source(source, True)
                directory_items.append({"name": source.name, "path": str(source)})
            except (OSError, PermissionError, ValueError) as exc:
                blockers.append(str(exc))
        if total and free_gb and total * 2 / (1024 ** 3) > free_gb:
            blockers.append("文件复制与沙箱临时磁盘所需空间可能超过当前可用空间。")
        if not cap.get("supported"):
            blockers.append(cap.get("message") or "当前系统不支持 Windows 沙盒。")
        elif not cap.get("enabled"):
            warnings.append("Windows 沙盒尚未启用；需先完成一次管理员启用并重启。")
        return {
            "ok": not blockers,
            "aligned": not blockers,
            "host": {
                "edition": cap.get("edition"),
                "build": cap.get("build"),
                "architecture": str(os.environ.get("PROCESSOR_ARCHITECTURE") or "AMD64"),
                "memory_mb": cap.get("memory_mb"),
                "disk_free_gb": round(free_gb, 1),
                "runtime_ready": runtime is not None,
            },
            "files": items,
            "directories": directory_items,
            "total_bytes": total,
            "warnings": warnings,
            "blockers": blockers,
            "summary": "环境检查通过；将使用与当前系统同架构的干净、一次性 Windows 沙箱。"
                       if not blockers else "启动前检查未通过，请先处理阻止项。",
            "persistent_output": False,
        }

    # ---------------- .wsb / 启动 ----------------
    def _write_wsb(self, run: dict, runtime: Path) -> Path:
        def folder(host: Path, sandbox: str, read_only: bool) -> str:
            return (
                "    <MappedFolder>\n"
                f"      <HostFolder>{escape(str(host))}</HostFolder>\n"
                f"      <SandboxFolder>{escape(sandbox)}</SandboxFolder>\n"
                f"      <ReadOnly>{'true' if read_only else 'false'}</ReadOnly>\n"
                "    </MappedFolder>\n"
            )

        mappings = [
            folder(Path(run["root"]) / "payload", f"{_EXCHANGE}\\payload", True),
            folder(Path(run["root"]) / "out", f"{_EXCHANGE}\\out", False),
            folder(Path(run["root"]) / "work", f"{_EXCHANGE}\\work", False),
            folder(Path(run["root"]) / "control", f"{_EXCHANGE}\\control", False),
            folder(runtime, _RUNTIME, True),
        ]
        # 即使首次下载尚未完成也先映射空目录；宿主下载解压后，客户机可直接
        # 看到新增文件，无需重启虚拟机。该目录只包含公共工具链。
        self.runtime.root.mkdir(parents=True, exist_ok=True)
        mappings.append(folder(self.runtime.root, COMPUTER_TOOLS, True))
        command = f'{_RUNTIME}\\Nexus.exe --sandbox-agent {_EXCHANGE}'
        xml = f"""<?xml version="1.0" encoding="utf-8"?>
<Configuration>
  <vGPU>Enable</vGPU>
  <Networking>{'Enable' if run.get('network') else 'Disable'}</Networking>
  <MappedFolders>
{''.join(mappings)}  </MappedFolders>
  <LogonCommand>
    <Command>{escape(command)}</Command>
  </LogonCommand>
  <AudioInput>Disable</AudioInput>
  <VideoInput>Disable</VideoInput>
  <ProtectedClient>Enable</ProtectedClient>
  <PrinterRedirection>Disable</PrinterRedirection>
  <ClipboardRedirection>Disable</ClipboardRedirection>
  <MemoryInMB>{int(run.get('memory_mb') or 4096)}</MemoryInMB>
</Configuration>
"""
        path = Path(run["root"]) / "sandbox.wsb"
        path.write_text(xml, encoding="utf-8")
        return path

    def recover_running(self) -> dict | None:
        """Nexus 重启后重新接管仍有新鲜心跳的旧运行，不再启动第二个实例。"""
        candidates: list[tuple[float, Path, dict]] = []
        for root in self.root.glob("20*"):
            heartbeat_path = root / "control" / "heartbeat.json"
            try:
                heartbeat = read_json(heartbeat_path, limit=65536)
                if not heartbeat:
                    continue
                age = time.time() - float(heartbeat.get("time") or 0)
                if age < 30 and (root / "sandbox.wsb").is_file():
                    candidates.append((float(heartbeat.get("time") or 0), root, heartbeat))
            except (OSError, ValueError, TypeError):
                continue
        if not candidates:
            return None
        envs = self._sandbox_env_ids()
        if envs is not None and not envs:
            # 沙盒环境已经不存在：心跳可能来自正在消失的虚拟机，接管后只会
            # 得到一个无法抓屏的空壳，直接放弃恢复。
            log.info("发现心跳但沙盒环境已不存在，放弃恢复：%s",
                     [str(item[1].name) for item in candidates])
            return None
        _, root, heartbeat = max(candidates, key=lambda item: item[0])
        run = {
            "id": root.name,
            "root": str(root),
            "started_at": root.stat().st_mtime,
            "recovered": True,
            "network": False,
            "task": "",
        }
        saved = read_json(root / "run.json") or {}
        run["profile_id"] = str(saved.get("profile_id") or "")
        run["profile_name"] = str(saved.get("profile_name") or "")
        run["saved"] = False
        run["saved_at"] = 0.0
        run["discard"] = False
        with self._lock:
            self._run = run
            self._last_heartbeat = time.time()
            self._stop_requested = False
            display = heartbeat.get("display")
            if isinstance(display, dict):
                self._display = display
            self._session_known_pids.clear()
            self._session_baseline = None
        self._set_state("running", "已重新连接仍在运行的模型电脑")
        try:
            self.runtime.mirror_legacy_video()
        except Exception:
            log.debug("旧视频运行时兼容镜像未建立", exc_info=True)
        self._monitor = threading.Thread(
            target=self._monitor_loop, args=(run["id"],), daemon=True,
            name="nexus-computer-monitor")
        self._monitor.start()
        self._start_window_guard()
        log.info("已恢复模型电脑控制连接：%s", root)
        return {"ok": True, "recovered": True, **self.status(lightweight=True)}

    def start(self, files: list | None = None, task: str = "",
              network: bool = False, explicit: bool = False,
              directories: list | None = None, prepare_runtime: bool = True,
              profile: str = "") -> dict:
        with self._lock:
            if self._cleaning:
                return {"ok": False, "code": "cleaning", "cleaning": True,
                        "error": "上一次模型电脑正在清理临时文件，请稍候再启动。"}
            if self._run and self._state in ("starting", "running", "preparing"):
                return {"ok": False, "already_running": True,
                        "error": "已有一个隔离测试正在运行，请先结束当前测试。"}
        recovered = self.recover_running()
        if recovered:
            return recovered
        cap = self.capabilities(refresh=True)
        if not cap.get("enabled"):
            return {"ok": False, "code": cap.get("code"), "error": cap["message"],
                    "can_enable": cap.get("can_enable")}
        # 启动入口强制预检，不依赖模型或 UI 是否先调用 computer_preflight。
        check = self.preflight(files or [], directories or [])
        if check.get("blockers"):
            return {"ok": False, "code": "preflight_failed",
                    "error": "；".join(check["blockers"]),
                    "warnings": check.get("warnings") or [],
                    "files": check.get("files") or []}
        try:
            profile_rec = self.profiles.resolve(profile, role=agent_role())
        except Exception as exc:
            return {"ok": False, "error": f"无法准备电脑档案：{exc}"}
        baseline, baseline_complete = self._query_session_processes()
        with self._lock:
            self._session_baseline = set(baseline) if baseline_complete else set()
            self._session_known_pids.clear()
            self._session_pids.clear()
            self._display = {}
        self.stop_video()
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        root = self.root / run_id
        try:
            if root.exists():
                _remove_tree(root)
        except OSError:
            pass
        for name in ("payload", "out", "work", "control/requests",
                     "control/responses"):
            (root / name).mkdir(parents=True, exist_ok=True)
        run = {
            "id": run_id,
            "root": str(root),
            "task": str(task or "")[:4000],
            "network": bool(network),
            "started_at": time.time(),
            "memory_mb": cap.get("memory_mb") or 4096,
            "profile_id": profile_rec["id"],
            "profile_name": profile_rec["name"],
            "saved": False,
            "saved_at": 0.0,
            "discard": False,
        }
        with self._lock:
            self._run = run
            self._proc = None
            self._last_heartbeat = 0.0
            self._stop_requested = False
        self._start_at = time.time()
        self._set_state("preparing", "正在准备独立运行环境…")
        try:
            if profile_rec.get("saved_files"):
                self._start_progress(
                    "copy_files",
                    f"正在导入电脑档案「{profile_rec['name']}」的工作区…")
            else:
                self._start_progress("copy_files", "正在复制本次选择的文件与项目…")
            self.profiles.export_to_run(
                profile_rec["id"], root / "work", root / "out")
            inputs = self._copy_inputs(files or [], root / "payload", explicit)
            directories_copied = self._copy_directories(
                directories or [], root / "work", explicit)
            run["inputs"] = inputs
            run["directories"] = directories_copied
            self._start_progress("runtime", "正在准备客户机 Nexus 运行时…")
            runtime = self._prepare_runtime(root)
            wsb = self._write_wsb(run, runtime)
            atomic_json(root / "run.json", {
                "id": run_id, "started_at": run["started_at"],
                "network": run["network"], "task": run["task"],
                "profile_id": run["profile_id"],
                "profile_name": run["profile_name"],
                "inputs": [{"name": item["name"], "size": item["size"],
                            "sandbox_path": item["sandbox_path"]}
                           for item in inputs],
            })
            atomic_json(root / "payload" / "computer.json", {
                "task": run["task"],
                "network": run["network"],
                "inputs": [{"name": item["name"], "size": item["size"],
                            "path": item["sandbox_path"],
                            "work_path": item["work_path"]} for item in inputs],
                "directories": directories_copied,
                "tools": COMPUTER_TOOLS,
                "path": COMPUTER_PATH,
            })
            # 兼容旧代理读取 test-task.json；新代理优先读取 computer.json。
            atomic_json(root / "payload" / "test-task.json", {
                "task": run["task"],
                "network": run["network"],
                "inputs": [{"name": item["name"], "size": item["size"],
                            "path": item["sandbox_path"]} for item in inputs],
            })
            self.profiles.log(profile_rec["id"], "start", run_id=run_id,
                             network=bool(network))
        except Exception as exc:
            self._set_state("error", str(exc))
            return {"ok": False, "error": str(exc), "run_id": run_id,
                    "root": str(root), "diagnostic_retained": True}

        exe = cap.get("exe") or _sandbox_exe()
        # 从启动沙箱进程之前就开始高频守卫：窗口一出现立即 Cloak 并释放
        # 鼠标捕获，避免启动阶段闪现、抢焦点或把客户机指针回写到宿主。
        self._start_window_guard()
        try:
            # 必须通过 .wsb 的登录命令启动代理。实测 wsb start --config 虽然
            # 返回 ID，但不会执行该 LogonCommand，因此不能用于此处。
            proc = subprocess.Popen([exe, str(wsb)], close_fds=True)
            with self._lock:
                self._proc = proc
        except OSError as exc:
            self._stop_window_guard()
            self._set_state("error", f"启动 Windows 沙盒失败：{exc}")
            return {"ok": False, "error": f"启动 Windows 沙盒失败：{exc}"}
        self._set_state("starting", "正在启动 Windows 沙盒…")
        self._start_progress("windows", "正在启动 Windows 沙盒，等待系统登录…")
        # 保留上一次失败现场用于诊断；新的尝试使用独立 run_id，不覆盖证据。
        if prepare_runtime:
            threading.Thread(
                target=self.runtime.prepare,
                kwargs={"tools": ["node", "python"]},
                daemon=True, name="nexus-computer-runtime",
            ).start()
        self._monitor = threading.Thread(target=self._monitor_loop, args=(run_id,),
                                        daemon=True, name=f"nexus-computer-monitor")
        self._monitor.start()
        ready = self.wait_ready(timeout=100)
        if not ready.get("ok"):
            return {
                "ok": False,
                "code": ready.get("code", "start_timeout"),
                "error": ready.get("error", "沙盒代理尚未就绪。"),
                "run_id": run_id,
                "root": str(root),
                "hint": "可以调用 computer_status 查看状态；若长时间无响应，请关闭错误窗口后重试。诊断配置与运行目录会保留到下次成功启动或手动清理。",
                "wsb": str(root / "sandbox.wsb"),
            }
        # 就绪后自动套用客户机支持的最大分辨率。放在前端请求编码之前执行，
        # 避免先按小分辨率编码一次再重启。
        try:
            self.apply_max_resolution()
        except Exception:
            log.warning("自动套用最大分辨率失败", exc_info=True)
        return {
            "ok": True,
            "run_id": run_id,
            "root": str(root),
            "exchange": _EXCHANGE,
            "payload_dir": f"{_EXCHANGE}\\payload",
            "work_dir": f"{_EXCHANGE}\\work",
            "out_dir": f"{_EXCHANGE}\\out",
            "host_out": str(root / "out"),
            "persistent_output": bool(profile_rec),
            "profile": self._profile_info(run),
            "inputs": inputs,
            "directories": directories_copied,
            "runtime": self.runtime.status(),
            "network": run["network"],
            "output": (
                f"模型电脑「{profile_rec['name']}」已就绪，工作区已从档案导入。"
                "项目位于 work/projects，输入文件可从 payload 复制到 work；"
                "Node.js/Python 位于 C:\\NexusTools。完成后调用 computer_run_summary，"
                "再用 ask_user 询问是否保存，保存后本次工作区会保留到下次启动。"),
        }

    def wait_ready(self, timeout: float = 90) -> dict:
        deadline = time.time() + timeout
        last_error = ""
        while time.time() < deadline:
            run = self._run_snapshot()
            if not run:
                return {"ok": False, "error": "测试已结束。"}
            response = self.request("ping", {}, timeout=3, require_ready=False)
            if response.get("ok"):
                self._last_heartbeat = time.time()
                display = response.get("display")
                if isinstance(display, dict) and int(display.get("width") or 0) > 0:
                    with self._lock:
                        self._display = display
                self._set_state("running", "模型电脑已就绪")
                return response
            last_error = str(response.get("error") or "")
            if response.get("code") == "agent_error":
                return response
            elapsed = int(time.time() - float(run.get("started_at") or time.time()))
            hint = "正在等待 Windows 登录与 Nexus 代理启动"
            if elapsed >= 35:
                hint += "；若已有一个沙箱窗口或实例，Windows 通常不会启动第二个，请先关闭旧实例或重新连接"
            self._start_progress(
                "agent", f"{hint}（已等待 {elapsed} 秒，最长 100 秒）")
            # WindowsSandbox.exe 启动器可能在远程会话和代理就绪前就以 0 退出，
            # 不能据此判定客户机失败；继续等待心跳，直到真正超时或代理报错。
            time.sleep(1.0)
        return {"ok": False, "code": "not_ready",
                "error": "等待沙箱内 Nexus 代理启动超时。"}

    def _monitor_loop(self, run_id: str) -> None:
        stale_since = 0.0
        remote_seen = False
        while True:
            with self._lock:
                if not self._run or self._run.get("id") != run_id:
                    return
                run = dict(self._run)
                state = self._state
                stop_requested = self._stop_requested
            if state not in ("starting", "running"):
                if state in ("stopped", "error"):
                    return
            heartbeat = read_json(Path(run["root"]) / "control" / "heartbeat.json",
                                   limit=65536)
            video_status = read_json(
                Path(run["root"]) / "control" / "video" / "status.json", limit=65536)
            if video_status:
                with self._lock:
                    self._video_status = video_status
            if heartbeat:
                with self._lock:
                    self._last_heartbeat = time.time()
                    display = heartbeat.get("display")
                    if isinstance(display, dict) and int(display.get("width") or 0) > 0:
                        self._display = display
                if state == "starting":
                    self._set_state("running", "模型电脑已就绪")
                stale_since = 0.0
            elif state == "running":
                stale_since = stale_since or time.time()
                if time.time() - stale_since > 20 and not stop_requested:
                    self._set_state("disconnected", "沙箱代理心跳中断；沙箱可能已被手动关闭或正在重启。")
            # WindowsSandbox.exe 启动器可能提前退出，不能作为关闭依据。
            # 只有远程会话进程确实不存在时，才清理仍可能被映射的目录。
            remote_pids = self._remote_session_pids(
                str(Path(run["root"]) / "sandbox.wsb"))
            if remote_pids:
                # 不依赖右栏是否打开：新弹出的连接/错误窗口也立即隐藏。
                try:
                    from .sandbox_view import hide_windows_for_pids
                    launcher_pid = 0
                    with self._lock:
                        if self._proc is not None:
                            launcher_pid = int(self._proc.pid or 0)
                    hide_windows_for_pids(set(remote_pids) | ({launcher_pid} if launcher_pid else set()))
                except Exception:
                    pass
            remote_alive = bool(remote_pids)
            remote_seen = remote_seen or remote_alive or bool(heartbeat)
            if remote_pids is None:
                # 查询失败时不能把未知当成关闭；让目录占用探测决定能否清理。
                time.sleep(3.0)
                continue
            # 启动的前 120 秒允许远程会话尚未注册；之后也必须至少见过一次
            # 远程会话或心跳，才能认定沙盒确实已关闭。
            closing = (not remote_alive and remote_seen
                       and time.time() - float(run.get("started_at") or 0) > 120)
            if closing and not stop_requested:
                with self._lock:
                    current = dict(self._run or {})
                if current.get("id") == run_id:
                    cleaned = self._cleanup_run(current)
                    if cleaned:
                        with self._lock:
                            self._run = None
                        self._set_state("stopped", "模型电脑已关闭；本次系统修改、文件副本和输出均已清除。")
                    else:
                        self._set_state(
                            "error",
                            "沙盒窗口已关闭，但临时目录仍被占用；请手动关闭残留沙盒窗口后点击“结束并清除”重试。",
                        )
                return
            time.sleep(3.0)

    # ---------------- 请求 / 响应 ----------------
    def _take_response(self, resp_log: Path, request_id: str) -> dict | None:
        key = str(resp_log)
        with self._response_lock:
            tail = self._response_tails.get(key)
            if tail is None:
                tail = JsonlTail(resp_log)
                self._response_tails[key] = tail
            for response in tail.read_new():
                rid = str(response.get("id") or "")
                if rid:
                    self._response_cache[rid] = response
            if len(self._response_cache) > 2000:
                for old in list(self._response_cache)[:1000]:
                    self._response_cache.pop(old, None)
            return self._response_cache.pop(request_id, None)

    def request(self, action: str, params: dict | None = None,
                timeout: float = 90, require_ready: bool = True) -> dict:
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "当前没有隔离测试，请先调用 sandbox_start。"}
        if require_ready and self._state not in ("running", "starting"):
            return {"ok": False, "code": self._state,
                    "error": self._message or "隔离测试环境尚未就绪。"}
        request_id = uuid.uuid4().hex
        request_started = time.perf_counter()
        runtime_audit.event("sandbox_rpc", "request", request_id=request_id,
                             rpc_action=action, timeout=timeout,
                             param_keys=sorted((params or {}).keys()))
        control = Path(run["root"]) / "control"
        req_log = control / "requests.jsonl"
        resp_log = control / "responses.jsonl"
        try:
            # 多个 Agent 工具可能并行发请求；追加写必须在宿主进程内串行。
            with self._queue_lock:
                append_jsonl(req_log, {
                    "id": request_id, "action": action, "params": params or {},
                    "sent_at": time.time(),
                })
        except OSError as exc:
            return {"ok": False, "error": f"无法写入沙箱请求：{exc}"}
        deadline = time.time() + max(1.0, min(600.0, timeout))
        poll_sleep = 0.0015 if action in ("fast_step", "fast_frame") else 0.004
        try:
            while time.time() < deadline:
                response = self._take_response(resp_log, request_id)
                if response is not None:
                    result = response.get("result")
                    if not isinstance(result, dict):
                        result = {"ok": False, "error": "沙箱返回格式异常。"}
                    with self._lock:
                        self._last_heartbeat = time.time()
                    runtime_audit.event("sandbox_rpc", "response", request_id=request_id,
                                         rpc_action=action, ok=bool(result.get("ok")),
                                         code=result.get("code"),
                                         elapsed_ms=int((time.perf_counter() - request_started) * 1000))
                    return result
                time.sleep(poll_sleep)
            heartbeat = read_json(control / "heartbeat.json", limit=65536)
            diagnostics = {
                "request_id": request_id,
                "request_log": str(req_log),
                "response_log": str(resp_log),
                "request_records": len(read_jsonl(req_log)),
                "response_records": len(read_jsonl(resp_log)),
                "heartbeat": heartbeat,
                "agent_log": str(control / "agent.log"),
            }
            runtime_audit.event("sandbox_rpc", "timeout", request_id=request_id,
                                 rpc_action=action,
                                 elapsed_ms=int((time.perf_counter() - request_started) * 1000))
            return {"ok": False, "code": "sandbox_timeout",
                    "error": f"等待沙箱响应超时（{action}）。",
                    "diagnostics": diagnostics,
                    "hint": "长任务应在沙箱内后台运行；也可以先用 sandbox_ui_windows 检查是否有安装对话框阻塞。"}
        finally:
            # JSONL 是本次运行的诊断记录，随整个 control 目录在关闭时删除。
            pass

    def _request_video_start(self, params: dict) -> dict:
        """请求客户机开始编码，并立即读取一次状态以暴露初始化错误。"""
        result = self.request("video_start", params or {}, timeout=20)
        if result.get("ok"):
            time.sleep(1.2)
            status = self.request("video_status", {}, timeout=10, require_ready=False)
            if status.get("ok"):
                result = {**result, **status}
                if status.get("error"):
                    result["ok"] = False
                    result["error"] = status["error"]
        return result

    def start_video(self, params: dict | None = None) -> dict:
        run = self._run_snapshot()
        with self._lock:
            prepare_thread = self._video_prepare_thread
            prepare_result = dict(self._video_prepare_result)
            state = self._state
            state_message = self._message
        if not run:
            return {"ok": False, "error": "当前没有运行中的模型电脑。"}
        if state in ("preparing", "starting"):
            # 启动尚未完成时不缓存在失败的视频信息，否则前端挂载会被旧错误卡住。
            return {"ok": False, "code": "preparing", "preparing": True,
                    "progress": state_message or "正在准备模型电脑…", "error": ""}
        if state != "running":
            return {"ok": False, "code": state or "not_running",
                    "error": state_message or "模型电脑尚未就绪，请稍候。"}
        video_status = self.runtime.status().get("video", {})
        ready = bool(video_status.get("ready"))
        if prepare_result:
            with self._lock:
                self._video_prepare_result = {}
            if not prepare_result.get("ok"):
                return prepare_result
            # 后台准备刚完成：不要返回一个没有播放地址的“成功”，
            # 直接在本次调用中启动本地画面服务和客户机编码器。
            ready = True
        if not ready:
            if prepare_thread and prepare_thread.is_alive():
                return {"ok": False, "code": "video_preparing",
                        "preparing": True,
                        "progress": video_status.get("progress") or "正在准备视频组件…",
                        "error": ""}

            def prepare():
                try:
                    result = self.runtime.prepare(["video"])
                    if not result.get("ok"):
                        message = "；".join(result.get("errors") or []) or "视频组件准备失败。"
                        log.error("视频组件准备失败：%s", message)
                        payload = {"ok": False, "code": "video_runtime_prepare_failed",
                                   "error": message, "detail": result.get("video", {})}
                    else:
                        payload = {"ok": True}
                except Exception as exc:
                    log.exception("视频组件准备异常")
                    payload = {"ok": False, "code": "video_runtime_prepare_failed",
                               "error": f"{type(exc).__name__}: {exc}"}
                with self._lock:
                    self._video_prepare_result = payload

            thread = threading.Thread(target=prepare, daemon=True,
                                      name="nexus-video-runtime")
            with self._lock:
                self._video_prepare_thread = thread
                self._video_prepare_result = {}
            thread.start()
            return {"ok": False, "code": "video_preparing", "preparing": True,
                    "progress": "开始从 Nexus 官网获取视频组件…", "error": ""}
        try:
            if self._video_server is None:
                self._video_server = VideoStreamServer(Path(run["root"]))
            info = self._video_server.start()
        except OSError as exc:
            return {"ok": False, "error": f"本地画面服务启动失败：{exc}"}
        result = self._request_video_start(params or {})
        if not result.get("ok") and "screen grab failed" in str(result.get("error") or "").lower():
            # 远程会话被结束后客户机桌面会断开，抓屏随即失败。重新建立远程
            # 会话并隐藏窗口后重试一次，避免把问题丢给用户。
            if self._reconnect_sandbox_session():
                time.sleep(4.0)
                self._hide_sandbox_windows()
                result = self._request_video_start(params or {})
                if not result.get("ok"):
                    result["hint"] = "已尝试重新连接模型电脑的桌面会话但仍无法抓屏，请结束并清除后重新启动模型电脑。"
        with self._lock:
            self._video_info = {**info, **result} if result.get("ok") else {}
        if result.get("ok"):
            # 客户机需要约 2 秒才会写出第一个可用播放列表；等它出现再返回，
            # 否则前端首次拉取必然 404，而 hls.js 对 404 不做内部重试。
            playlist = Path(run["root"]) / "control" / "video" / "index.m3u8"
            deadline = time.time() + 10
            while time.time() < deadline and not playlist.is_file():
                time.sleep(0.25)
            if not playlist.is_file():
                return {"ok": False, "code": "video_starting", "preparing": True,
                        "progress": "正在等待模型电脑写出首个视频分片…",
                        "error": "", **info}
        if not result.get("ok"):
            server = self._video_server
            self._video_server = None
            if server is not None:
                server.stop()
            return {**result, **info}
        return {**result, **info}

    def stop_video(self) -> dict:
        with self._lock:
            self._video_prepare_result = {}
        result = {"ok": True}
        if self._run:
            result = self.request("video_stop", {}, timeout=10, require_ready=False)
        server = self._video_server
        self._video_server = None
        if server is not None:
            server.stop()
        with self._lock:
            self._video_info = {}
        return result

    def video_info(self) -> dict:
        with self._lock:
            return dict(self._video_info)

    # ---------------- 分辨率 ----------------
    def set_display_resolution(self, width: int, height: int) -> dict:
        try:
            width = max(800, min(7680, int(width)))
            height = max(600, min(4320, int(height)))
        except (TypeError, ValueError):
            return {"ok": False, "error": "分辨率参数无效。"}
        run = self._run_snapshot()
        # 先尝试调整隐藏的 RDP 主窗口；部分版本只有这条路径会更新客户机桌面尺寸。
        host_resize = {"ok": False, "resized": 0}
        before_display = {}
        try:
            heartbeat = read_json(Path(run["root"]) / "control" / "heartbeat.json",
                                   limit=65536) if run else None
            if isinstance(heartbeat, dict) and isinstance(heartbeat.get("display"), dict):
                before_display = heartbeat["display"]
        except Exception:
            pass
        try:
            from .sandbox_view import (discover_sandbox_pids,
                                       resize_windows_for_pids)
            with self._lock:
                pids = set(self._session_pids)
            if not pids:
                pids = set(discover_sandbox_pids())
            if pids:
                host_resize = resize_windows_for_pids(pids, width, height)
                time.sleep(2.0)
        except Exception as exc:
            host_resize = {"ok": False, "error": str(exc)}
        result = self.request("display_set", {"width": width, "height": height},
                              timeout=45, require_ready=False)
        result["host_resize"] = host_resize
        display = result.get("display") if isinstance(result.get("display"), dict) else {}
        if display:
            with self._lock:
                self._display = display
        actual_w = int(display.get("width") or 0)
        actual_h = int(display.get("height") or 0)
        original = before_display or result.get("before") or {}
        changed = bool(actual_w and actual_h and original) and (
            actual_w != int(original.get("width") or 0)
            or actual_h != int(original.get("height") or 0))
        if changed:
            # 编码器不允许中途改变帧尺寸；停止旧流并以新分辨率重新打开。
            self.stop_video()
            params = {"fps": 20,
                      "bit_rate": 12_000_000 if actual_w >= 3840 else 6_000_000}
            video = self.start_video(params)
            result["video"] = video
            if video.get("ok") and video.get("base_url"):
                result.update({key: video[key] for key in
                              ("base_url", "playlist", "port", "token")
                              if key in video})
            elif video.get("preparing"):
                result["preparing"] = True
        result["requested"] = {"width": width, "height": height}
        result["display"] = display or self.status(lightweight=True).get("display")
        result["is_4k"] = actual_w >= 3840 and actual_h >= 2160
        return result

    def disk_usage(self) -> dict:
        """通过客户机系统盘空闲空间变化估算本次会话写入。

        Windows Sandbox 的差异虚拟磁盘位于受保护的系统位置，宿主无法稳定
        取得其逻辑大小；因此这里不是精确的 VHDX 物理占用，也不包含宿主 VSS。
        """
        run = self._run_snapshot()
        with self._lock:
            baseline = run.get("disk_free")
        if not run:
            return {}
        result = self.request("disk_space", {}, timeout=12, require_ready=False)
        if not result.get("ok"):
            return {"used_gb": None, "source": "guest_unavailable"}
        free = float(result.get("free_gb") or 0)
        total = float(result.get("total_gb") or 0)
        if not baseline:
            with self._lock:
                if self._run and self._run.get("id") == run.get("id"):
                    self._run["disk_free"] = free
            baseline = free
        used = max(0.0, float(baseline) - free)
        return {
            "used_gb": round(used, 2),
            "free_gb": round(free, 2),
            "total_gb": round(total, 2),
            "baseline_free_gb": round(float(baseline), 2),
            "budget_gb": 5,
            "budget_exceeded": used > 5,
            "source": "guest_free_space_delta_estimate",
        }

    def apply_max_resolution(self) -> dict:
        """把客户机切换到显示适配器支持的最大分辨率。

        界面不再提供手动切换按钮；模型电脑就绪后自动套用一次，之后由 RDP 动态
        分辨率维持。切换会重启编码器，因此只在尚未开始编码时调用最划算。
        """
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "当前没有运行中的模型电脑。"}
        info = self.request("display_max", {}, timeout=20, require_ready=False)
        if not info.get("ok"):
            return info
        width = int(info.get("width") or 0)
        height = int(info.get("height") or 0)
        if width < 800 or height < 600:
            return {"ok": False, "error": str(info.get("error") or "客户机没有可用的显示模式。")}
        current = info.get("current") if isinstance(info.get("current"), dict) else {}
        if (int(current.get("width") or 0), int(current.get("height") or 0)) == (width, height):
            return {"ok": True, "changed": False, "width": width, "height": height}
        result = self.set_display_resolution(width, height)
        log.info("自动套用最大分辨率 %sx%s：%s", width, height,
                 {k: result.get(k) for k in ("ok", "applied", "host_resize")})
        return {**result, "changed": True, "max_width": width, "max_height": height}

    def screenshot(self, args: dict) -> dict:
        args = dict(args or {})
        inline = bool(args.pop("inline", True))
        try:
            max_width = max(320, min(1920, int(args.pop("max_width", 1568) or 1568)))
        except (TypeError, ValueError):
            max_width = 1568
        try:
            quality = max(30, min(95, int(args.pop("quality", 82) or 82)))
        except (TypeError, ValueError):
            quality = 82
        raw_region = args.pop("region", None)
        if raw_region is not None:
            region = None
            try:
                if isinstance(raw_region, dict):
                    rx = int(raw_region.get("x") or 0)
                    ry = int(raw_region.get("y") or 0)
                    rw = int(raw_region.get("w", raw_region.get("width")) or 0)
                    rh = int(raw_region.get("h", raw_region.get("height")) or 0)
                    values = [rx, ry, rw, rh]
                elif isinstance(raw_region, str):
                    parts = [p.strip() for p in raw_region.replace(";", ",").split(",")
                             if p.strip()]
                    values = [int(float(v)) for v in parts[:4]]
                else:
                    values = [int(float(v)) for v in list(raw_region)[:4]]
                if len(values) == 4 and values[2] > 0 and values[3] > 0:
                    region = [max(0, values[0]), max(0, values[1]),
                              values[2], values[3]]
            except (TypeError, ValueError):
                region = None
            if region:
                args["region"] = region
        # 让客户机直接按目标尺寸输出 JPEG，宿主只做读取，省掉 PNG 编解码与二次重编码。
        args["max_width"] = max_width
        args["quality"] = quality
        args["format"] = "jpeg"
        result = self.request("screenshot", args, timeout=45)
        if not result.get("ok"):
            return result
        rel = str(result.get("relative") or "")
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "测试已结束。"}
        out_dir = Path(run["root"]) / "out"
        path = (out_dir / rel).resolve()
        if not rel or not self._inside(path, out_dir.resolve()) or not path.is_file():
            return {"ok": False, "error": "截图回传路径无效。"}
        result["path"] = str(path)
        result["name"] = path.name
        if inline:
            try:
                import base64
                import io

                if (path.suffix.lower() in (".jpg", ".jpeg")
                        and str(result.get("format") or "") == "jpeg"):
                    result["image_base64"] = base64.b64encode(
                        path.read_bytes()).decode("ascii")
                    result["image_mime"] = "image/jpeg"
                else:
                    from PIL import Image

                    with Image.open(path) as img:
                        if img.mode != "RGB":
                            img = img.convert("RGB")
                        max_height = max(1, int(round(max_width * 980 / 1568)))
                        if img.width > max_width or img.height > max_height:
                            img.thumbnail((max_width, max_height))
                        buf = io.BytesIO()
                        img.save(buf, "JPEG", quality=quality)
                    result["image_base64"] = base64.b64encode(buf.getvalue()).decode("ascii")
                    result["image_mime"] = "image/jpeg"
            except Exception:
                # 截图文件仍可由用户预览；模型可继续依赖 UI 树文本。
                pass
        return result

    def _fast_call(self, action: str, params: dict) -> dict:
        result = self.request(action, params or {}, timeout=20)
        if not result.get("ok"):
            return result
        rel = str(result.get("relative") or "").replace("\\", "/")
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "模型电脑已关闭。"}
        out_dir = (Path(run["root"]) / "out").resolve()
        path = (out_dir / rel).resolve()
        if not rel or not self._inside(path, out_dir) or not path.is_file():
            return {"ok": False, "error": "极速画面路径无效。"}
        result["path"] = str(path)
        return result

    def fast_frame(self, params: dict) -> dict:
        return self._fast_call("fast_frame", params)

    def fast_step(self, params: dict) -> dict:
        return self._fast_call("fast_step", params)

    def _query_session_processes(self) -> tuple[dict[int, dict], bool]:
        """返回 {pid: {command, created}}；complete=False 表示查询不可信。"""
        names = ",".join("'" + name + "'" for name in _SESSION_PROCESS_NAMES)
        script = (
            "$ErrorActionPreference='Stop';"
            "Get-CimInstance Win32_Process | Where-Object { $_.Name -in @("
            + names + ") } | ForEach-Object {"
            "$created=0; if ($_.CreationDate) { "
            "try { $created=[DateTimeOffset]$_.CreationDate | "
            "ForEach-Object { $_.ToUnixTimeSeconds() } } catch { $created=0 } };"
            "[pscustomobject]@{ProcessId=$_.ProcessId;Name=$_.Name;"
            "CommandLine=$_.CommandLine;CreatedUnix=$created};"
            "} | ConvertTo-Json -Compress"
        )
        try:
            out = _run_hidden([
                "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script,
            ], timeout=12)
            if out.returncode != 0:
                return {}, False
            data = json.loads(out.stdout or "[]")
            if isinstance(data, dict):
                data = [data]
            result: dict[int, dict] = {}
            for item in data:
                pid = int(item.get("ProcessId") or 0)
                if pid:
                    result[pid] = {
                        "command": str(item.get("CommandLine") or ""),
                        "created": float(item.get("CreatedUnix") or 0),
                    }
            return result, True
        except (OSError, subprocess.SubprocessError, ValueError, TypeError):
            return {}, False

    def _remote_session_pids(self, wsb: str | None = None) -> list[int] | None:
        """返回当前仍存活的本 run 会话 PID；查询失败返回 None。

        新版沙箱客户端的命令行可能不包含 .wsb 路径。start 时记录已有进程基线，
        只接受不在基线且创建时间属于本次 run 的 PID；之后保留关联直到进程消失。
        """
        current, complete = self._query_session_processes()
        if not complete:
            return None
        target = os.path.normcase(os.path.abspath(wsb)) if wsb else None
        with self._lock:
            if self._session_baseline is None:
                self._session_baseline = set(current)
            baseline = set(self._session_baseline)
            known = set(self._session_known_pids)
            run = self._run_snapshot()
            run_wsb = os.path.normcase(str(Path(run["root"]) / "sandbox.wsb")) \
                if run.get("root") else target
            started = float(run.get("started_at") or 0)
        matched: set[int] = set()
        for pid, info in current.items():
            normalized = os.path.normcase(info["command"])
            explicit = bool(run_wsb and run_wsb in normalized)
            created = float(info.get("created") or 0)
            created_after_start = bool(
                started and created > 0 and created >= started - 10)
            if explicit or (pid not in baseline and created_after_start):
                matched.add(pid)
        # 已关联 PID 只要仍存在，就继续视为本次会话。
        matched.update(pid for pid in known if pid in current)
        with self._lock:
            self._session_known_pids.update(matched)
            self._session_pids = set(self._session_known_pids) & set(current)
        return sorted(self._session_pids)

    # ---------------- 电脑档案 ----------------
    def list_profiles(self) -> dict:
        return {"ok": True, "items": self.profiles.list()}

    def create_profile(self, name: str = "", roles: list | None = None) -> dict:
        record = self.profiles.create(name, roles)
        return {"ok": True, "profile": record, "items": self.profiles.list()}

    def update_profile(self, ident: str, name: str | None = None,
                       roles: list | None = None) -> dict:
        if not str(ident or "").strip():
            return {"ok": False, "error": "缺少电脑档案 ID 或名称。"}
        record = self.profiles.update(ident, name, roles)
        if not record:
            return {"ok": False, "error": f"找不到电脑档案：{ident}"}
        return {"ok": True, "profile": record, "items": self.profiles.list()}

    def delete_profile(self, ident: str) -> dict:
        record = self.profiles.get(ident)
        if record is None:
            return {"ok": False, "error": f"找不到电脑档案：{ident}"}
        run = self._run_snapshot()
        if run and run.get("profile_id") == record["id"]:
            return {"ok": False, "error": "这台电脑正在运行，请先关闭再删除档案。"}
        removed = self.profiles.delete(record["id"])
        return {"ok": True, "deleted": removed, "items": self.profiles.list()}

    def run_summary(self) -> dict:
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "当前没有运行中的模型电脑。"}
        ident = str(run.get("profile_id") or "")
        if not ident:
            return {"ok": False, "error": "当前电脑没有关联档案，无法保存。"}
        data = self.profiles.summary(ident, Path(run["root"]),
                                     float(run.get("started_at") or 0))
        data.update({"run_id": run.get("id"), "saved": bool(run.get("saved")),
                     "discarded": bool(run.get("discard"))})
        return data

    def save_run(self) -> dict:
        """把本次工作的 work/out 保存回档案，不关闭电脑。"""
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "当前没有运行中的模型电脑。"}
        if run.get("discard"):
            return {"ok": False, "error": "本次改动已被标记为丢弃；请重新启动电脑再保存。"}
        ident = str(run.get("profile_id") or "")
        if not ident:
            return {"ok": False, "error": "当前电脑没有关联档案，无法保存。"}
        result = self.profiles.import_run(ident, Path(run["root"]))
        if result.get("ok"):
            with self._lock:
                current = self._run or {}
                current["saved"] = True
                current["saved_at"] = time.time()
                current["discard"] = False
            result["profile_name"] = run.get("profile_name") or ""
            self._emit_state()
        return result

    def discard_run(self) -> dict:
        """标记本次改动不保存；关闭后档案保持上一次保存的状态。"""
        run = self._run_snapshot()
        if not run:
            return {"ok": False, "error": "当前没有运行中的模型电脑。"}
        if not run.get("profile_id"):
            return {"ok": False, "error": "当前电脑没有关联档案。"}
        with self._lock:
            current = self._run or {}
            current["discard"] = True
            current["saved"] = False
        self.profiles.log(str(run.get("profile_id")), "discard",
                          run_id=run.get("id"))
        self._emit_state()
        return {"ok": True, "discarded": True,
                "profile_name": run.get("profile_name") or "",
                "message": "已标记丢弃本次改动；关闭后档案保持上一次保存的内容。"}

    def _save_before_close(self, run: dict) -> dict:
        ident = str(run.get("profile_id") or "")
        if not ident or run.get("discard"):
            return {}
        if run.get("saved") and not self.profiles.has_changes_since(
                Path(run["root"]), float(run.get("saved_at") or 0)):
            return {}
        self._set_state(
            "cleaning",
            f"正在保存电脑档案「{run.get('profile_name') or ''}」…")
        result = self.profiles.import_run(ident, Path(run["root"]))
        if result.get("ok"):
            with self._lock:
                run["saved"] = True
                run["saved_at"] = time.time()
            result["profile_name"] = run.get("profile_name") or ""
        return result

    def stop(self, discard: bool = False) -> dict:
        """关闭模型电脑；目录仍被占用时转入后台自动清理，不要求用户再操作。"""
        run = self._run_snapshot()
        with self._lock:
            if self._cleaning:
                return {"ok": True, "cleaning": True, "state": "cleaning",
                        "message": "正在清理模型电脑的临时文件，无需手动操作。"}
            self._stop_requested = True
            if run and discard:
                current = self._run or {}
                current["discard"] = True
                current["saved"] = False
        if not run:
            stale = list(self.root.glob("20*"))
            for root in stale:
                self._cleanup_run({"root": str(root)})
            return {"ok": True, "already": True}
        with self._lock:
            self._cleaning = True
            self._cleanup_started_at = time.time()
        # 只停宿主画面服务；客户机可能正在关机，不再等待 video_stop 响应。
        server = self._video_server
        self._video_server = None
        if server is not None:
            try:
                server.stop()
            except Exception:
                pass
        with self._lock:
            self._video_info = {}
        self.request("shutdown", {}, timeout=4, require_ready=False)
        self._stop_sandbox_environment()
        wsb = str(Path(run["root"]) / "sandbox.wsb")
        for pid in (self._remote_session_pids(wsb) or []):
            self._kill_pid(pid, timeout=6)
        with self._lock:
            self._proc = None
        save_result: dict = {}
        try:
            save_result = self._save_before_close(run)
        except Exception as exc:
            log.warning("关闭前保存电脑档案失败：%s", exc)
            save_result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        saved = bool(save_result.get("ok"))
        profile_name = str(run.get("profile_name") or "")
        if saved:
            summary = f"模型电脑已关闭，电脑档案「{profile_name}」已保存。"
        elif run.get("discard"):
            summary = "模型电脑已关闭，本次改动已丢弃。"
        elif save_result.get("error"):
            summary = f"模型电脑已关闭，但保存失败：{save_result['error']}"
        else:
            summary = "模型电脑已关闭，本次临时文件已全部清除。"
        if self._cleanup_run(run):
            self._finish_cleanup(run)
            return {"ok": True, "persistent_output": saved, "state": "stopped",
                    "output": summary, "saved": saved, "save": save_result,
                    "discarded": bool(run.get("discard")),
                    "profile": self._profile_info(run)}
        # 系统释放映射目录通常需要几秒到几分钟；交给后台清理线程反复重试，
        # 期间界面保持“正在清理”，用户不需要再点任何按钮。
        self._set_state("cleaning", "模型电脑已关闭，正在自动清理临时文件…")
        thread = threading.Thread(target=self._cleanup_janitor, args=(run, wsb),
                                  daemon=True, name="nexus-sandbox-cleanup")
        with self._lock:
            self._cleanup_thread = thread
        thread.start()
        return {"ok": True, "cleaning": True, "state": "cleaning",
                "message": summary + "临时文件正在后台自动清理，无需手动操作。",
                "saved": saved, "save": save_result,
                "discarded": bool(run.get("discard")),
                "profile": self._profile_info(run)}

    @staticmethod
    def _sandbox_env_ids() -> list[str] | None:
        """返回当前运行中的 Windows 沙盒环境 ID；查询失败返回 None。"""
        try:
            out = _run_hidden(["wsb.exe", "list", "--raw"], timeout=10)
            data = json.loads(out.stdout or "{}")
        except Exception:
            return None
        envs = data.get("WindowsSandboxEnvironments") if isinstance(data, dict) else data
        ids: list[str] = []
        for item in envs or []:
            if isinstance(item, str) and item.strip():
                ids.append(item.strip())
            elif isinstance(item, dict):
                value = (item.get("Id") or item.get("id")
                         or item.get("EnvironmentId") or item.get("environmentId"))
                if value:
                    ids.append(str(value))
        return ids

    @classmethod
    def _stop_sandbox_environment(cls) -> bool:
        """用 Windows 沙盒官方 CLI 终止环境，让系统尽快释放映射目录。

        只在系统里恰好存在一个沙盒环境时执行：Nexus 运行时该环境就是本次
        模型电脑；存在多个时不猜测归属，交给后台清理与 vmwp 兜底。
        """
        ids = cls._sandbox_env_ids()
        if not ids or len(ids) != 1:
            return False
        try:
            _run_hidden(["wsb.exe", "stop", "--id", ids[0]], timeout=30)
        except Exception:
            return False
        log.info("已通过 wsb 终止沙箱环境：%s", ids[0])
        return True

    @classmethod
    def _reconnect_sandbox_session(cls) -> bool:
        """重新为沙盒环境建立远程会话。

        远程会话被结束后客户机的交互式桌面会断开，GDI 抓屏随即报
        screen grab failed；重新连接会话即可恢复画面采集能力。
        """
        ids = cls._sandbox_env_ids()
        if not ids or len(ids) != 1:
            return False
        try:
            _run_hidden(["wsb.exe", "connect", "--id", ids[0]], timeout=25)
        except Exception:
            return False
        log.info("已重新连接沙箱远程会话：%s", ids[0])
        return True

    def _hide_sandbox_windows(self) -> None:
        try:
            from .sandbox_view import discover_sandbox_pids, hide_windows_for_pids
            pids = discover_sandbox_pids()
            if pids:
                hide_windows_for_pids(set(pids))
        except Exception:
            log.debug("隐藏重新连接的沙箱窗口失败", exc_info=True)

    def _window_guard_pids(self) -> list[int]:
        with self._lock:
            proc = self._proc
        return [int(proc.pid)] if proc is not None and proc.pid else []

    def _start_window_guard(self) -> None:
        try:
            from .sandbox_view import SandboxWindowGuard
            with self._lock:
                guard = self._window_guard
                if guard is None:
                    guard = SandboxWindowGuard(self._window_guard_pids)
                    self._window_guard = guard
            guard.start()
        except Exception:
            log.debug("启动沙箱窗口守卫失败", exc_info=True)

    def _stop_window_guard(self) -> None:
        with self._lock:
            guard = self._window_guard
            self._window_guard = None
        if guard is not None:
            try:
                guard.stop()
            except Exception:
                log.debug("停止沙箱窗口守卫失败", exc_info=True)

    @staticmethod
    def _kill_pid(pid: int, timeout: float = 6) -> None:
        try:
            subprocess.run(
                ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
                capture_output=True, timeout=timeout,
                creationflags=_CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    def _finish_cleanup(self, run: dict) -> None:
        self._stop_window_guard()
        with self._lock:
            if not self._run or self._run.get("id") == run.get("id"):
                self._run = None
            self._session_pids.clear()
            self._session_known_pids.clear()
            self._cleaning = False
            self._cleanup_thread = None
            self._cleanup_started_at = 0.0
        self._set_state("stopped", "模型电脑已关闭；临时文件已清除，电脑档案仍保留。")
        log.info("模型电脑临时目录已清理：%s", run.get("root"))

    def _cleanup_janitor(self, run: dict, wsb: str) -> None:
        """后台等待系统释放映射目录，自动重试删除，不把问题丢给用户。"""
        started = time.time()
        deadline = started + 600
        vm_killed = False
        env_retried = False
        while time.time() < deadline:
            if self._cleanup_run(run):
                self._finish_cleanup(run)
                return
            elapsed = time.time() - started
            if elapsed > 8:
                pids = self._remote_session_pids(wsb) or []
                for pid in pids:
                    self._kill_pid(pid, timeout=5)
                if pids:
                    with self._lock:
                        self._session_pids.clear()
            if elapsed > 12 and not env_retried:
                env_retried = True
                self._stop_sandbox_environment()
            if elapsed > 45 and not vm_killed:
                # 沙箱窗口已关闭但虚拟机工作进程仍持有映射目录时，结束本次
                # 运行对应的 vmwp，让系统立即释放文件句柄。
                if self._terminate_sandbox_vm(run):
                    log.info("已结束占用临时目录的沙箱虚拟机进程")
                vm_killed = True
                self._set_state("cleaning", "正在等待系统释放临时目录…")
            time.sleep(2.0)
        with self._lock:
            self._cleaning = False
            self._cleanup_thread = None
        self._set_state("error", "临时目录仍被系统占用；稍后再次结束并清除会自动重试。")
        log.warning("自动清理超时：%s", run.get("root"))

    def _terminate_sandbox_vm(self, run: dict) -> bool:
        """结束本次运行留下的 Windows 沙箱虚拟机进程。

        只在 vmmemWindowsSandbox 存在时执行，并仅处理运行开始后创建的
        vmwp.exe，避免影响用户自己的其他 Hyper-V 虚拟机。
        """
        try:
            check = _run_hidden(
                ["tasklist.exe", "/fi", "IMAGENAME eq vmmemWindowsSandbox",
                 "/fo", "csv", "/nh"], timeout=8)
            if "vmmemwindowssandbox" not in (check.stdout or "").lower():
                return False
        except Exception:
            return False
        script = (
            "$ErrorActionPreference='SilentlyContinue';"
            "Get-CimInstance Win32_Process -Filter \"Name='vmwp.exe'\" | "
            "ForEach-Object { $c=0; try { $c=[DateTimeOffset]$_.CreationDate | "
            "ForEach-Object { $_.ToUnixTimeSeconds() } } catch {}; "
            "[pscustomobject]@{pid=$_.ProcessId; created=$c} } | ConvertTo-Json -Compress"
        )
        try:
            out = _run_hidden([
                "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script,
            ], timeout=15)
            data = json.loads(out.stdout or "[]")
        except Exception:
            return False
        if isinstance(data, dict):
            data = [data]
        started = float(run.get("started_at") or 0)
        victims: list[int] = []
        unknown: list[tuple[int, float]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                pid = int(item.get("pid") or 0)
                created = float(item.get("created") or 0)
            except (TypeError, ValueError):
                continue
            if not pid:
                continue
            if created and started and created >= started - 120:
                victims.append(pid)
            elif not created:
                unknown.append((pid, created))
        if not victims and len(unknown) == 1 and len(data) == 1:
            # 创建时间不可读但系统里只有一个 vmwp，且沙箱内存进程存在。
            victims.append(unknown[0][0])
        for pid in victims:
            self._kill_pid(pid, timeout=8)
        return bool(victims)


    def _cleanup_run(self, run: dict) -> bool:
        root = Path(run["root"])
        if not root.exists():
            return True
        # 先原子移出活动目录。若沙箱仍占用映射目录，Windows 通常会拒绝迁移，
        # 此时不能假装已清除并继续接受请求。
        trash = root.parent / (".trash-" + root.name)
        try:
            if trash.exists():
                _remove_tree(trash)
        except OSError:
            pass
        try:
            os.replace(str(root), str(trash))
        except OSError:
            return False
        try:
            _remove_tree(trash)
        except OSError:
            pass
        return not trash.exists()

    def shutdown(self) -> None:
        """Nexus 退出时一并关闭本次模型电脑，避免任务栏残留沙箱窗口。

        只结束远程会话会让客户机桌面断开、虚拟机继续空跑，下次启动时既会
        出现黑屏又无法抓屏。因此这里先请求客户机关机，再用 wsb 终止环境，
        最后兜底结束残留的远程会话进程；目录由下次启动的 cleanup_stale 清理。
        """
        run = self._run_snapshot()
        with self._lock:
            self._stop_requested = True
            pids = set(self._session_pids)
        # 先停本地画面服务，避免端口与文件句柄拖住退出流程。
        server = self._video_server
        self._video_server = None
        if server is not None:
            try:
                server.stop()
            except Exception:
                pass
        with self._lock:
            self._video_info = {}
        if not run:
            return
        try:
            self.request("shutdown", {}, timeout=3, require_ready=False)
        except Exception:
            pass
        self._stop_sandbox_environment()
        if not pids:
            try:
                from .sandbox_view import discover_sandbox_pids
                pids = set(discover_sandbox_pids())
            except Exception:
                pids = set()
        else:
            # 只结束仍是沙箱进程的 PID，避免进程号复用后误杀其他程序。
            try:
                from .sandbox_view import discover_sandbox_pids
                discovered = set(discover_sandbox_pids())
                if discovered:
                    pids = discovered
            except Exception:
                pass
        for pid in pids:
            try:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
                    capture_output=True, timeout=4,
                    creationflags=_CREATE_NO_WINDOW,
                )
            except (OSError, subprocess.SubprocessError):
                pass
        with self._lock:
            self._run = None
            self._session_pids.clear()
            self._session_known_pids.clear()
        self._stop_window_guard()
        self._set_state("stopped", "Nexus 已退出，模型电脑已一并关闭。")
        log.info("Nexus 退出：已结束模型电脑会话（%s 个进程）", len(pids))

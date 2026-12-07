"""模型电脑客户机的显示模式管理。

该模块运行在一次性 Windows 沙箱中，只负责枚举和切换客户机显示分辨率。
用户接管与输入队列已移除；AI 自身的鼠标、键盘操作由 sandbox_agent 的
pointer_act / keyboard_act 直接通过 user32 执行。
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

_CDS_UPDATEREGISTRY = 0x00000001
_DISP_CHANGE_SUCCESSFUL = 0
_ENUM_CURRENT_SETTINGS = 0xFFFFFFFF


class _POINTL(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _DEVMODE_DISPLAY(ctypes.Structure):
    _fields_ = [
        ("dmPosition", _POINTL),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
    ]


class _DEVMODE_UNION(ctypes.Union):
    _fields_ = [
        ("dmPrinterData", ctypes.c_short * 8),
        ("dmDisplay", _DEVMODE_DISPLAY),
    ]


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmUnion", _DEVMODE_UNION),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


def _display_settings(user32) -> tuple[int, int, int]:
    width = int(user32.GetSystemMetrics(0) or 0)
    height = int(user32.GetSystemMetrics(1) or 0)
    frequency = 0
    try:
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        if user32.EnumDisplaySettingsW(None, _ENUM_CURRENT_SETTINGS, ctypes.byref(mode)):
            frequency = int(mode.dmDisplayFrequency or 0)
    except Exception:
        pass
    return width, height, frequency


def max_display_mode() -> dict:
    """返回客户机显示适配器支持的最大分辨率。

    宿主在模型电脑就绪后自动套用这个尺寸，不再需要界面上的手动切换按钮。
    """
    user32 = ctypes.windll.user32
    user32.EnumDisplaySettingsW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DEVMODEW)]
    user32.EnumDisplaySettingsW.restype = wintypes.BOOL
    best: tuple[int, int] | None = None
    for index in range(512):
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        if not user32.EnumDisplaySettingsW(None, index, ctypes.byref(mode)):
            break
        width = int(mode.dmPelsWidth)
        height = int(mode.dmPelsHeight)
        if width < 800 or height < 600:
            continue
        if best is None or width * height > best[0] * best[1]:
            best = (width, height)
    current_w, current_h, hz = _display_settings(user32)
    return {
        "ok": best is not None,
        "width": best[0] if best else 0,
        "height": best[1] if best else 0,
        "current": {"width": current_w, "height": current_h, "frequency": hz},
        "error": "" if best else "客户机显示适配器没有可用模式。",
    }


def change_display_mode(width: int, height: int) -> dict:
    """尝试把客户机交互桌面切换到指定物理分辨率。

    Windows Sandbox 的动态分辨率通常由 RDP 窗口尺寸决定；这个 API 是补充路径，
    适用于客户机暴露了显式显示模式的情况。调用方必须以切换后的真实尺寸验收。
    """
    width = max(0, min(7680, int(width)))
    height = max(0, min(4320, int(height)))
    user32 = ctypes.windll.user32
    user32.EnumDisplaySettingsW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DEVMODEW)]
    user32.EnumDisplaySettingsW.restype = wintypes.BOOL
    user32.ChangeDisplaySettingsW.argtypes = [
        ctypes.POINTER(DEVMODEW), wintypes.DWORD]
    user32.ChangeDisplaySettingsW.restype = ctypes.c_long

    if not width or not height:
        result = int(user32.ChangeDisplaySettingsW(None, 0))
        current_w, current_h, hz = _display_settings(user32)
        return {"ok": result == _DISP_CHANGE_SUCCESSFUL, "code": result,
                "width": current_w, "height": current_h, "frequency": hz}

    current = DEVMODEW()
    current.dmSize = ctypes.sizeof(DEVMODEW)
    current_hz = 0
    if user32.EnumDisplaySettingsW(None, _ENUM_CURRENT_SETTINGS, ctypes.byref(current)):
        current_hz = int(current.dmDisplayFrequency or 0)

    candidates: list[DEVMODEW] = []
    unique: set[tuple[int, int, int, int]] = set()
    best: DEVMODEW | None = None
    best_score: tuple[int, int] | None = None
    for index in range(512):
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        if not user32.EnumDisplaySettingsW(None, index, ctypes.byref(mode)):
            break
        mw, mh = int(mode.dmPelsWidth), int(mode.dmPelsHeight)
        if mw < 800 or mh < 600:
            continue
        key = (mw, mh, int(mode.dmBitsPerPel), int(mode.dmDisplayFrequency))
        if key not in unique:
            unique.add(key)
            candidates.append(mode)
        if (mw, mh) != (width, height):
            continue
        bpp = int(mode.dmBitsPerPel or 0)
        hz = int(mode.dmDisplayFrequency or 0)
        score = (0 if bpp >= 32 else 1, abs(hz - current_hz) if current_hz else 0)
        if best_score is None or score < best_score:
            best_score = score
            best = DEVMODEW()
            ctypes.memmove(ctypes.byref(best), ctypes.byref(mode),
                           ctypes.sizeof(DEVMODEW))

    if best is None:
        sizes = sorted({(int(m.dmPelsWidth), int(m.dmPelsHeight))
                        for m in candidates})
        return {
            "ok": False, "code": "mode_unavailable",
            "error": f"客户机显示适配器未提供 {width}×{height} 模式。",
            "width": _display_settings(user32)[0],
            "height": _display_settings(user32)[1],
            "available_modes": [{"width": w, "height": h} for w, h in sizes[-60:]],
        }

    code = int(user32.ChangeDisplaySettingsW(ctypes.byref(best), _CDS_UPDATEREGISTRY))
    if code != _DISP_CHANGE_SUCCESSFUL:
        # 不写注册表的动态切换作为第二次尝试；沙箱本身是一次性的，是否持久化无关。
        code = int(user32.ChangeDisplaySettingsW(ctypes.byref(best), 0))
    time.sleep(1.2)
    actual_w, actual_h, actual_hz = _display_settings(user32)
    applied = (actual_w, actual_h) == (width, height)
    return {
        "ok": code == _DISP_CHANGE_SUCCESSFUL,
        "applied": applied,
        "code": code,
        "width": actual_w,
        "height": actual_h,
        "frequency": actual_hz,
        "requested_width": width,
        "requested_height": height,
    }

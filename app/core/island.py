"""Windows 顶部灵动岛：ios-27-web Siri ORB 液态外壳的 CPU 移植（语音控制外壳）。

- 外壳：圆角胶囊 ⇄ 2.4 次超椭圆，临界阻尼弹簧（stiffness 340 / damping 37 / mass 1）
- 液态：Snell 折射 + RGB 色散（后台线程 BitBlt 截取岛后方屏幕作为折射源）、玻璃纵向透光、
  底部弯液面高光、柔和投影
- 显示：6 路体积纺锤波（默认激活 4 路，Intelligence 配色）+ 热核增亮；无音量条
- 窗口：Win32 分层置顶窗口（UpdateLayeredWindow），不抢焦点、不占任务栏，按像素 alpha 命中；
  稳态按 90fps 节拍渲染，背景截取在独立线程（约 12fps）不阻塞动画帧
"""
from __future__ import annotations

import ctypes
import logging
import math
import threading
import time
from ctypes import wintypes

import numpy as np

from .glow import (
    AC_SRC_ALPHA,
    AC_SRC_OVER,
    BITMAPINFO,
    BITMAPINFOHEADER,
    BLENDFUNCTION,
    SW_HIDE,
    SW_SHOWNOACTIVATE,
    SWP_NOACTIVATE,
    SWP_SHOWWINDOW,
    WNDCLASSW,
    WNDPROC,
    WS_EX_LAYERED,
    WS_EX_TOOLWINDOW,
    WS_EX_TOPMOST,
    WS_POPUP,
    _make_surface,
    _paint,
)
from .win32util import set_window_pos
from .island_chat import (
    BubbleRenderer,
    CHAT_H,
    CHAT_TOP_COMPACT,
    CHAT_TOP_EXPANDED,
    WIN_W as CHAT_W,
    chat_animating,
)

log = logging.getLogger("nexus.island")

WS_EX_NOACTIVATE = 0x08000000
WM_LBUTTONUP = 0x0202
WM_NCHITTEST = 0x0084
IDC_HAND = 32649
SRCCOPY = 0x00CC0020

# 画布与外壳几何（CSS 像素）；实际窗口按系统 DPI 缩放
ISLAND_W = 280.0
ISLAND_H = 170.0
CX = 140.0
CY = 30.0
BOX_HALF = (72.0, 19.0)
BOX_RADIUS = 19.0
SIRI_HALF = (104.0, 68.0)
SQUIRCLE_EXP = 2.4
TOP_SHIFT = 44.0  # 展开时外壳中心下移：紧凑中心 30 → 展开中心 74（顶边上移 5px）

# 弹簧与波浪时序（与原版一致）
STIFFNESS = 340.0
DAMPING = 37.0
MASS = 1.0
WAVE_FADE_DURATION = 0.50
WAVE_INTRO_DURATION = 0.65
WAVE_SPEED = -2.7
FRAME_PERIOD = 1.0 / 120.0  # 稳态目标 120fps；渲染跟不上时自动按实际耗时连续出帧

# 光学参数（原版设计单位）
DESIGN_SCALE = SIRI_HALF[0] / 53.0
SCALE_RATIO = 3.80
BEZEL_WIDTH = 58.0
GLASS_THICKNESS = 31.0
IOR = 3.05
DISPERSION_SCALE = 2.00
SURFACE_CURVATURE = 8.0
SHADOW_OFFSET_Y = 5.0
SHADOW_BLUR = 10.0
SHADOW_OPACITY = 0.30
SHADOW_COLOR = (0.149, 0.149, 0.149)
RIM_INTENSITY = 0.97
RIM_WIDTH = 2.6

# Siri 体积纺锤波（6 路波色权重表，默认激活 4 路）
WAVE_AMP_W = (1.30, 0.70, 1.22, 0.72, 0.60, 0.60)
WAVE_THICK_W = (1.35, 0.72, 1.30, 0.75, 0.60, 0.60)
WAVE_PHASE_W = (0.00, 0.38, 0.75, 1.15, 1.50, 1.85)
WAVE_COLORS = (
    (0.0, 0.184, 1.0),        # #002fff
    (0.0, 1.0, 0.871),        # #00ffde
    (0.980, 0.122, 0.122),    # #fa1f1f
    (1.0, 0.576, 0.051),      # #ff930d
    (0.60, 0.0, 1.0),         # #9900ff
    (0.0, 1.0, 0.533),        # #00ff88
)
ACTIVE_WAVES = 4
WAVE_REFRACT = 6.30
WAVE_DISPERSION = 15.0
WAVE_EDGE_BAND = 4.5
WAVE_POWER = 1.55
X_SCALE = 1.6
Y_SCALE = 0.110
PHASE_DISTANCE = -4.1
LINE_THICKNESS = 0.056
PIN_TAPER = 2.8
SPINDLE_WIDTH = 2.30
GLOW_FALLOFF = 1.5
GLOW_INTENSITY = 1.15
EDGE_FADE = 0.42
HOT_CORE_THRESHOLD = 7.20
HOT_CORE_INTENSITY = 3.20

# 思考 / 操作状态的旋转小球（替代波浪显示）：6 颗白色小球沿椭圆轨道匀速旋转
BALL_COUNT = 6
BALL_RX = 48.0          # 轨道半宽（CSS）
BALL_RY = 30.0          # 轨道半高（CSS）
BALL_SPEED = 1.55       # 角速度 rad/s
BALL_RADIUS = 12.6      # 小球基准半径（CSS，4.2 的 3 倍）
BALL_COLOR = (1.0, 1.0, 1.0)
BALL_FADE_RATE = 3.2    # 波浪 ⇄ 小球 过渡速率（约 0.3s）

# 待命态（持续聆听、等待用户继续发指令）的呼吸光环：淡青白细环 + 柔和光晕
RING_RADIUS = 36.0      # 光环基准半径（CSS）：以展开胶囊内腔为参照取合适比例
RING_THICK = 3.2        # 细环线宽（CSS）
RING_COLOR = (0.84, 0.97, 1.0)
RING_FADE_RATE = 3.4    # 光环 ⇄ 其他动态 过渡速率

# 波浪配色方案：每套含 6 路波的 RGB 与待命呼吸环颜色（呼吸环与波浪主色同步换色，小球保持白色）
WAVE_PALETTES = {
    "classic": {
        "colors": WAVE_COLORS,
        "ring": RING_COLOR,
    },
    "blue": {
        "colors": ((0.0, 0.35, 1.0), (0.0, 0.85, 1.0), (0.20, 0.55, 1.0),
                   (0.45, 0.85, 1.0), (0.0, 0.5, 0.9), (0.35, 0.75, 1.0)),
        "ring": (0.72, 0.90, 1.0),
    },
    "green": {
        "colors": ((0.05, 0.9, 0.55), (0.3, 1.0, 0.65), (0.0, 0.75, 0.8),
                   (0.55, 1.0, 0.75), (0.1, 0.85, 0.4), (0.4, 1.0, 0.85)),
        "ring": (0.72, 1.0, 0.88),
    },
    "purple": {
        "colors": ((0.55, 0.2, 1.0), (0.8, 0.35, 1.0), (0.4, 0.3, 1.0),
                   (0.9, 0.45, 1.0), (0.65, 0.1, 0.95), (0.75, 0.55, 1.0)),
        "ring": (0.88, 0.78, 1.0),
    },
    "orange": {
        "colors": ((1.0, 0.5, 0.1), (1.0, 0.72, 0.15), (1.0, 0.35, 0.2),
                   (1.0, 0.82, 0.35), (0.95, 0.45, 0.05), (1.0, 0.62, 0.25)),
        "ring": (1.0, 0.86, 0.66),
    },
    "pink": {
        "colors": ((1.0, 0.3, 0.6), (1.0, 0.5, 0.75), (0.95, 0.25, 0.45),
                   (1.0, 0.68, 0.82), (0.9, 0.3, 0.8), (1.0, 0.55, 0.65)),
        "ring": (1.0, 0.82, 0.90),
    },
    "white": {
        "colors": ((0.85, 0.92, 1.0), (0.95, 0.98, 1.0), (0.75, 0.85, 1.0),
                   (1.0, 1.0, 1.0), (0.82, 0.9, 1.0), (0.92, 0.96, 1.0)),
        "ring": (0.92, 0.97, 1.0),
    },
}
DEFAULT_WAVE_PALETTE = "classic"


def _rgb_hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(round(max(0.0, min(1.0, c)) * 255)) for c in rgb[:3])


def wave_palette_list() -> list[dict]:
    """给界面用的配色方案列表：id、波浪预览色与呼吸环颜色（十六进制）。"""
    out = []
    for pid, item in WAVE_PALETTES.items():
        out.append({
            "id": pid,
            "colors": [_rgb_hex(c) for c in item["colors"]],
            "ring": _rgb_hex(item["ring"]),
        })
    return out


def normalize_wave_palette(name: str) -> str:
    key = str(name or DEFAULT_WAVE_PALETTE).strip().lower()
    return key if key in WAVE_PALETTES else DEFAULT_WAVE_PALETTE
FILL_OPACITY = 1.0
INTRO_START_AMP = 0.20
RIM_COLOR = np.array((0.96, 0.98, 1.0), dtype=np.float32) * RIM_INTENSITY
SHADOW_RGB = np.array(SHADOW_COLOR, dtype=np.float32)


def _smoothstep(e0, e1, x):
    denom = e1 - e0
    if np.isscalar(denom):
        if abs(denom) < 1e-9:
            denom = 1e-9
    else:
        denom = np.where(np.abs(denom) < 1e-9, 1e-9, denom)
    t = np.clip((x - e0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _sdf(dx, dy, prog):
    """胶囊圆角盒 ⇄ 2.4 次超椭圆的 SDF（CSS 像素），dx/dy 为相对坐标。"""
    px = np.abs(dx)
    py = np.abs(dy)
    r = BOX_RADIUS
    qx = px - BOX_HALF[0] + r
    qy = py - BOX_HALF[1] + r
    d1 = np.minimum(np.maximum(qx, qy), 0.0) + np.sqrt(
        np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2
    ) - r
    if prog <= 0.0005:
        return d1.astype(np.float32)
    n = SQUIRCLE_EXP
    e = (px / SIRI_HALF[0]) ** n + (py / SIRI_HALF[1]) ** n
    d2 = (e ** (1.0 / n) - 1.0) * min(SIRI_HALF)
    if prog >= 0.9995:
        return d2.astype(np.float32)
    return (d1 + (d2 - d1) * prog).astype(np.float32)


def _snell_rgb(db):
    """Snell 折射位移（设计单位）；R/B 色散按与 G 的固定比例缩放（误差 <0.1%）。"""
    u = np.clip(db * (1.0 / BEZEL_WIDTH), 0.0, 1.0)
    om = 1.0 - u
    om2 = om * om
    om4 = om2 * om2
    om8 = om4 * om4
    inner = 1.0 - om8
    np.clip(inner, 0.0, 1.0, out=inner)
    sq = np.sqrt(inner)
    h = GLASS_THICKNESS * sq
    denom = np.maximum(sq, 0.05)
    dh = (GLASS_THICKNESS / BEZEL_WIDTH) * ((om8 / np.maximum(om, 1e-6)) / denom)
    theta1 = np.arctan(dh)
    sin2 = np.clip(np.sin(theta1) / IOR, -0.999, 0.999)
    theta2 = np.arcsin(sin2)
    disp = np.where(db > 0.0, h * np.tan(theta1 - theta2), 0.0).astype(np.float32)
    return disp * np.float32(0.99805), disp, disp * np.float32(1.00337)


class _ScreenGrabber:
    """复用 DIB 的 BitBlt 截屏器（不含 CAPTUREBLT，自动排除分层窗口自身）。"""

    def __init__(self):
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        u, g = self.user32, self.gdi32
        u.GetDC.restype = wintypes.HDC
        u.GetDC.argtypes = [wintypes.HWND]
        u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateDIBSection.restype = wintypes.HBITMAP
        g.CreateDIBSection.argtypes = [
            wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
        ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.BitBlt.argtypes = [
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
        ]
        g.BitBlt.restype = wintypes.BOOL
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        g.DeleteDC.argtypes = [wintypes.HDC]
        self._sdc = u.GetDC(None)
        self._w = 0
        self._h = 0
        self._mdc = 0
        self._bmp = 0
        self._bits = None
        self._view = None

    def _ensure(self, w: int, h: int) -> bool:
        if w == self._w and h == self._h and self._bmp:
            return True
        self.close()
        self._sdc = self.user32.GetDC(None)
        self._mdc = self.gdi32.CreateCompatibleDC(self._sdc)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        bits = ctypes.c_void_p()
        bmp = self.gdi32.CreateDIBSection(self._mdc, ctypes.byref(bmi), 0,
                                          ctypes.byref(bits), None, 0)
        if not bmp or not bits:
            return False
        self.gdi32.SelectObject(self._mdc, bmp)
        self._bmp = bmp
        self._bits = bits
        self._w = w
        self._h = h
        self._view = np.ctypeslib.as_array(
            ctypes.cast(bits, ctypes.POINTER(ctypes.c_ubyte)),
            shape=(h * w * 4,),
        ).reshape(h, w, 4)
        return True

    def grab(self, x: int, y: int, w: int, h: int):
        if w <= 0 or h <= 0:
            return None
        try:
            if not self._ensure(w, h):
                return None
            ok = self.gdi32.BitBlt(self._mdc, 0, 0, w, h, self._sdc, x, y, SRCCOPY)
            if not ok:
                return None
            # 直接复制连续 uint8 RGB（渲染端采样后再转 float，避免后台线程长时间占 GIL）
            return np.array(self._view[..., :3][..., ::-1], dtype=np.uint8, order="C")
        except Exception:
            log.debug("BitBlt 截取失败", exc_info=True)
            return None

    def close(self) -> None:
        try:
            if self._bmp:
                self.gdi32.DeleteObject(self._bmp)
            if self._mdc:
                self.gdi32.DeleteDC(self._mdc)
            if self._sdc:
                self.user32.ReleaseDC(None, self._sdc)
        except Exception:
            pass
        self._bmp = 0
        self._mdc = 0
        self._sdc = 0
        self._w = self._h = 0
        self._bits = None
        self._view = None


class IslandRenderer:
    """逐像素渲染灵动岛帧，输出预乘 alpha 的 BGRA uint8 数组。

    几何（SDF、法线、Snell 色散、玻璃遮罩、高光）按进度缓存；波浪的几何场按几何版本
    缓存；稳态动画每帧只需重算 sin/距离/发光与最终合成。
    """

    def __init__(self, scale: float = 1.0):
        self.scale = max(0.5, float(scale))
        self.w = max(8, int(round(ISLAND_W * self.scale)))
        self.h = max(8, int(round(ISLAND_H * self.scale)))
        self.px = 1.0 / self.scale
        xs = ((np.arange(self.w, dtype=np.float32) + 0.5) * self.px).astype(np.float32)
        ys = ((np.arange(self.h, dtype=np.float32) + 0.5) * self.px).astype(np.float32)
        self.xs = xs
        self.ys = ys
        self.dx = (xs - CX)[None, :]
        self.dy0 = (ys - CY)[:, None]
        self._geo = None
        self._geo_key = None
        self._geo_version = 0
        self._ref = None
        self._ref_key = None
        self._ref_prog = 0.0
        self._idx_key = None
        self._idx = None
        self._glass_key = None
        self._glass = None
        self._wave_geo = None
        self._wave_geo_key = -1
        self._wave_geo_prog = -1.0
        self._wave_bbox = None
        self._last_prog = 0.0
        self._collapsing = False
        self._zero = np.zeros((self.h, self.w, 3), dtype=np.float32)
        self.wave_colors = WAVE_PALETTES[DEFAULT_WAVE_PALETTE]["colors"]
        self.ring_color = WAVE_PALETTES[DEFAULT_WAVE_PALETTE]["ring"]

    def set_palette(self, name: str) -> None:
        """切换波浪与呼吸环配色（小球保持白色）；只更新颜色缓存，不重建几何。"""
        item = WAVE_PALETTES[normalize_wave_palette(name)]
        self.wave_colors = item["colors"]
        self.ring_color = item["ring"]
        self._wave_geo = None
        self._wave_geo_key = -1
        self._wave_bbox = None

    # ---------------- 几何与光学缓存 ----------------
    def _geometry(self, prog):
        key = round(prog, 4)
        if self._geo_key == key and self._geo is not None:
            return self._geo
        px = self.px
        shift = TOP_SHIFT * prog
        center_y = CY + shift
        dx = self.dx
        dy = self.ys[:, None] - center_y
        d = _sdf(dx, dy, prog)
        edge = (1.0 - _smoothstep(-px, px, d)).astype(np.float32)
        d_border = np.maximum(0.0, -d)
        db = (d_border / DESIGN_SCALE).astype(np.float32)

        gy, gx = np.gradient(d)
        mag = np.sqrt(gx * gx + gy * gy)
        safe = mag > 1e-5
        nx = np.where(safe, gx / np.where(safe, mag, 1.0), 0.0).astype(np.float32)
        ny = np.where(safe, gy / np.where(safe, mag, 1.0), 0.0).astype(np.float32)

        # 投影 SDF = 主形状 SDF 向下平移（位移 ≤ 6px，模糊后误差不可见）
        off_px = int(round(SHADOW_OFFSET_Y * prog * self.scale))
        if off_px > 0:
            d_shadow = np.full_like(d, 40.0)
            d_shadow[off_px:, :] = d[:-off_px, :]
        else:
            d_shadow = d
        shadow_a = (
            (1.0 - _smoothstep(-SHADOW_BLUR, SHADOW_BLUR, d_shadow)) * SHADOW_OPACITY * prog
        ).astype(np.float32)
        shadow_mask = shadow_a * (1.0 - edge)
        out_a = (edge + shadow_mask).astype(np.float32)
        shadow_rgb = shadow_mask[..., None] * SHADOW_RGB

        current_h = BOX_HALF[1] * (1.0 - prog) + SIRI_HALF[1] * prog
        py = self.ys[:, None] - center_y
        y_ratio = np.clip((py + current_h * 0.10) / (current_h * 1.10), 0.0, 1.0)
        trans = (_smoothstep(0.18, 0.92, y_ratio) * prog).astype(np.float32)

        bottom_factor = np.clip((py + current_h * 0.25) / (current_h * 1.25), 0.0, 1.0)
        rim_strength = 0.55 + 0.45 * prog
        rim_glow = (
            (1.0 - _smoothstep(0.0, RIM_WIDTH, d_border)) * bottom_factor * rim_strength
        ).astype(np.float32)

        if prog > 0.001:
            disp_r, disp_g, disp_b = _snell_rgb(db)
            scale_mul = SCALE_RATIO * prog * DESIGN_SCALE
            bx = (nx * scale_mul).astype(np.float32)
            by = (ny * scale_mul).astype(np.float32)
        else:
            disp_r = disp_g = disp_b = bx = by = None

        current_w = 40.0 * (1.0 - prog) + 53.0 * prog
        # 外壳可见区域切片：波浪只在这块区域内计算（展开态约占全画布 60%）
        inside = edge > 0.001
        if inside.any():
            ys_idx = np.flatnonzero(inside.any(axis=1))
            xs_idx = np.flatnonzero(inside.any(axis=0))
            y0 = max(0, int(ys_idx[0]) - 1)
            y1 = min(self.h, int(ys_idx[-1]) + 2)
            x0 = max(0, int(xs_idx[0]) - 1)
            x1 = min(self.w, int(xs_idx[-1]) + 2)
        else:
            y0 = y1 = x0 = x1 = 0

        geo = {
            "prog": prog, "edge": edge, "shadow_a": shadow_a,
            "out_a": out_a, "shadow_rgb": shadow_rgb, "trans": trans,
            "rim_glow": rim_glow, "disp_r": disp_r, "disp_g": disp_g, "disp_b": disp_b,
            "bx": bx, "by": by, "nx": nx, "ny": ny,
            "current_w": current_w, "center_y": center_y, "db": db,
            "bbox": (slice(y0, y1), slice(x0, x1)),
        }
        self._geo = geo
        self._geo_key = key
        self._geo_version += 1
        self._ref_key = None
        self._wave_geo_key = -1
        return geo

    def _sample_indices(self, geo, backdrop, win_origin, cap_origin, dpi_scale):
        shape = backdrop.shape[:2]
        key = (self._geo_version, shape, cap_origin, win_origin,
               round(float(dpi_scale), 3))
        if self._idx_key == key and self._idx is not None:
            return self._idx
        xs = self.xs[None, :]
        ys = self.ys[:, None]
        bx, by = geo["bx"], geo["by"]
        wx, wy = win_origin
        cx0, cy0 = cap_origin
        out = []
        for disp in (geo["disp_r"], geo["disp_g"], geo["disp_b"]):
            ix = np.rint(wx + (xs - bx * disp) * dpi_scale - 0.5 - cx0).astype(np.int32)
            iy = np.rint(wy + (ys - by * disp) * dpi_scale - 0.5 - cy0).astype(np.int32)
            np.clip(ix, 0, shape[1] - 1, out=ix)
            np.clip(iy, 0, shape[0] - 1, out=iy)
            out.append((ix, iy))
        self._idx_key = key
        self._idx = out
        return out

    def _refracted_ref(self, geo, backdrop, backdrop_id, win_origin, cap_origin,
                       dpi_scale):
        prog = geo["prog"]
        key = (
            self._geo_version,
            backdrop_id if backdrop is not None else 0,
            cap_origin, win_origin, round(float(dpi_scale), 3),
            backdrop.shape[:2] if backdrop is not None else (),
        )
        if self._ref_key == key and self._ref is not None:
            return self._ref
        # 收起阶段复用展开态的折射背景：外壳只缩小约 0.25s，省掉每帧三通道重采样
        if self._collapsing and self._ref is not None and backdrop is not None:
            return self._ref
        ref = np.empty((self.h, self.w, 3), dtype=np.float32)
        if backdrop is not None:
            idx = self._sample_indices(geo, backdrop, win_origin, cap_origin, dpi_scale)
            for ch in range(3):
                ix, iy = idx[ch]
                ref[..., ch] = backdrop[iy, ix, ch]
            if backdrop.dtype == np.uint8:
                ref *= (1.0 / 255.0)
        else:
            xs = self.xs[None, :]
            ys = self.ys[:, None]
            bx, by = geo["bx"], geo["by"]
            for ch, disp in ((0, geo["disp_r"]), (1, geo["disp_g"]), (2, geo["disp_b"])):
                ref[..., ch] = self._env(xs - bx * disp, ys - by * disp, ch)
        self._ref = ref
        self._ref_key = key
        self._ref_prog = prog
        return ref

    def _glass_for(self, geo, ref):
        key = (self._geo_version, self._ref_key)
        if self._glass_key == key and self._glass is not None:
            return self._glass
        glass = ref * geo["trans"][..., None]
        self._glass = glass
        self._glass_key = key
        return glass

    def _wave_geo_fields(self, geo):
        key = self._geo_version
        if self._wave_geo_key == key and self._wave_geo is not None:
            return self._wave_geo
        prog = geo["prog"]
        # 收起阶段沿用展开态的波浪几何场（波浪同时淡出，位置差不可见）
        if self._collapsing and self._wave_geo is not None:
            return self._wave_geo
        sy, sx = geo["bbox"]
        db = geo["db"][sy, sx]
        p_x_d = (self.dx[:, sx] / DESIGN_SCALE).astype(np.float32)
        p_y_d = ((self.ys[sy, None] - geo["center_y"]) / DESIGN_SCALE).astype(np.float32)
        nx = geo["nx"][sy, sx]
        ny = geo["ny"][sy, sx]
        edge_zone = np.clip(1.0 - db / WAVE_EDGE_BAND, 0.0, 1.0).astype(np.float32)
        edge_mask = (edge_zone ** WAVE_POWER).astype(np.float32)
        current_w = geo["current_w"]
        waves = []
        for i in range(ACTIVE_WAVES):
            disp_mag = (edge_zone * WAVE_REFRACT * 4.0) + (
                (i - 1.5) * (WAVE_DISPERSION * 0.25) * edge_mask
            )
            scalar = disp_mag * edge_mask * prog
            pwave_x = p_x_d - nx * scalar
            pwave_y = p_y_d - ny * scalar
            wp_x = pwave_x / current_w
            wp_y = (pwave_y + 0.5 * prog) / current_w
            nx_coord = wp_x / SPINDLE_WIDTH + 0.5
            mask = (nx_coord > 0.0) & (nx_coord < 1.0)
            nx_c = np.clip(nx_coord, 0.0, 1.0)
            envelope = np.maximum(np.sin(nx_c * math.pi), 0.0) ** PIN_TAPER
            fade = (
                _smoothstep(0.0, EDGE_FADE, nx_c)
                * _smoothstep(1.0, 1.0 - EDGE_FADE, nx_c)
            )
            fade = np.where(mask, fade * FILL_OPACITY, 0.0).astype(np.float32)
            waves.append({
                "angle": (wp_x * X_SCALE).astype(np.float32),
                "wp_y": wp_y.astype(np.float32),
                "env": envelope.astype(np.float32),
                "fade": fade,
                "maskf": mask.astype(np.float32),
                "col": np.array(self.wave_colors[i % len(self.wave_colors)], dtype=np.float32),
            })
        self._wave_geo = waves
        self._wave_geo_key = key
        self._wave_geo_prog = prog
        self._wave_bbox = (sy, sx)
        return waves

    # ---------------- 主渲染 ----------------
    def render(self, prog: float, wave_fade: float, wave_intro: float,
               t: float, energy: float = 0.0, ball_mix: float = 0.0,
               ring_mix: float = 0.0, *,
               backdrop=None, backdrop_id: int = 0,
               win_origin=(0, 0), cap_origin=(0, 0), dpi_scale: float = 1.0):
        prog = float(np.clip(prog, 0.0, 1.0))
        # 起点/终点附近 1.5% 的形状差不足 1px，直接吸附到端点，避免弹簧尾段每帧重建几何
        if prog > 0.985:
            prog = 1.0
        elif prog < 0.012:
            prog = 0.0
        self._collapsing = prog < self._last_prog - 0.0005
        self._last_prog = prog
        wave_fade = float(np.clip(wave_fade, 0.0, 1.0))
        wave_intro = float(np.clip(wave_intro, 0.0, 1.0))
        energy = float(np.clip(energy, 0.0, 1.0))
        ball_mix = float(np.clip(ball_mix, 0.0, 1.0))
        ring_mix = float(np.clip(ring_mix, 0.0, 1.0))
        geo = self._geometry(prog)

        if prog > 0.001:
            ref = self._refracted_ref(geo, backdrop, backdrop_id,
                                      win_origin, cap_origin, dpi_scale)
            glass = self._glass_for(geo, ref)
        else:
            glass = self._zero

        wave_crop = None
        wsy = wsx = None
        wave_gain = wave_fade * (1.0 - ball_mix) * (1.0 - ring_mix)
        if prog > 0.05 and wave_gain > 0.001:
            waves = self._wave_geo_fields(geo)
            wsy, wsx = self._wave_bbox or geo["bbox"]
            bh = wsy.stop - wsy.start
            bw = wsx.stop - wsx.start
        else:
            waves = None
            bh = bw = 0
        if waves is not None and bh > 0 and bw > 0:
            wave_crop = np.zeros((bh, bw, 3), dtype=np.float32)
            density = np.zeros((bh, bw), dtype=np.float32)
            intersect = np.zeros((bh, bw), dtype=np.float32)
            energy_factor = 1.0 + 0.18 * energy
            num_w = float(max(ACTIVE_WAVES - 1, 1))
            for i, wg in enumerate(waves):
                raw = (wave_intro - (i / num_w) * 0.42) / 0.58
                raw = 0.0 if raw < 0.0 else (1.0 if raw > 1.0 else raw)
                wp_ = raw * raw * (3.0 - 2.0 * raw)
                dyn = (1.0 + 0.12 * math.sin(t * 1.5 + i * 1.3)) * energy_factor
                amp = ((INTRO_START_AMP + (WAVE_AMP_W[i] - INTRO_START_AMP) * wp_)
                       * (Y_SCALE * dyn))
                thick_scalar = LINE_THICKNESS * (
                    1.0 + (WAVE_THICK_W[i] - 1.0) * wp_)
                ph = PHASE_DISTANCE * WAVE_PHASE_W[i] * wp_
                env = wg["env"]
                wave_y = np.sin(wg["angle"] + (t + ph)) * (env * amp)
                dist = np.abs(wg["wp_y"] + wave_y)
                thick = env * thick_scalar
                r = np.clip(thick / (dist + thick * 0.32 + 1e-9), 0.0, 1.0)
                w = (r * np.sqrt(r)) * wg["fade"]
                col = wg["col"]
                wave_crop[..., 0] += w * col[0]
                wave_crop[..., 1] += w * col[1]
                wave_crop[..., 2] += w * col[2]
                density += w
                t2 = np.clip(dist / (thick * 2.2 + 1e-9), 0.0, 1.0)
                intersect += wg["maskf"] * (1.0 - t2 * (3.0 - 2.0 * t2) * t2)
            core = (density > HOT_CORE_THRESHOLD) & (intersect >= 2.6)
            if core.any():
                wf = np.where(
                    core,
                    _smoothstep(HOT_CORE_THRESHOLD, HOT_CORE_THRESHOLD + 3.0, density) * 0.85,
                    0.0,
                ).astype(np.float32)
                wave_crop = wave_crop * (1.0 - wf)[..., None] + (HOT_CORE_INTENSITY * wf)[..., None]
            wave_crop *= GLOW_INTENSITY * (1.0 + 0.45 * energy) * wave_gain

        final = glass.copy()
        if wave_crop is not None:
            final[wsy, wsx] += wave_crop
        # 思考 / 操作态：波浪淡出，中央改为 6 颗白色发光小球沿椭圆轨道旋转
        if prog > 0.05 and ball_mix > 0.001:
            self._add_balls(final, geo["center_y"], t, ball_mix)
        # 待命聆听态：中央显示会呼吸的淡青白发光细环，等待用户继续发指令
        if prog > 0.05 and ring_mix > 0.001:
            self._add_ring(final, geo["center_y"], t, ring_mix)
        rim_glow = geo["rim_glow"]
        if rim_glow.max() > 0.0:
            final = final + rim_glow[..., None] * RIM_COLOR
        np.clip(final, 0.0, 1.0, out=final)

        edge = geo["edge"][..., None]
        mixed = final * edge + geo["shadow_rgb"]
        bgra = np.empty((self.h, self.w, 4), dtype=np.uint8)
        np.clip(mixed * 255.0 + 0.5, 0.0, 255.0, out=mixed)
        bgra[..., 2] = mixed[..., 0]
        bgra[..., 1] = mixed[..., 1]
        bgra[..., 0] = mixed[..., 2]
        bgra[..., 3] = np.clip(geo["out_a"] * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
        return bgra

    def _add_ring(self, final, center_y: float, t: float, mix: float) -> None:
        """待命态呼吸光环：淡青白细环 + 内外柔和光晕，随呼吸缓慢缩放与明暗起伏。"""
        s = self.scale
        breath = 0.5 + 0.5 * math.sin(t * 1.85)      # 呼吸相位（约 3.4s 一个周期）
        rad = RING_RADIUS * (0.90 + 0.12 * breath)
        thick = RING_THICK * (0.85 + 0.30 * breath)
        bright = (0.68 + 0.32 * breath) * mix
        cx_css = CX
        cy_css = center_y
        half = rad + thick * 5.0 + 2.0
        x0 = max(0, int(math.floor((cx_css - half) * s)))
        x1 = min(self.w, int(math.ceil((cx_css + half) * s)) + 1)
        y0 = max(0, int(math.floor((cy_css - half) * s)))
        y1 = min(self.h, int(math.ceil((cy_css + half) * s)) + 1)
        if x1 <= x0 or y1 <= y0:
            return
        dx = self.xs[x0:x1][None, :] - cx_css
        dy = self.ys[y0:y1][:, None] - cy_css
        d = np.sqrt(dx * dx + dy * dy)
        delta = d - rad
        # 细环主体（平滑抗锯齿）+ 内外柔光晕
        core = np.clip(1.0 - np.abs(delta) / (thick * 0.62), 0.0, 1.0)
        core = core * core * (3.0 - 2.0 * core)
        glow = np.exp(-(delta / (thick * 2.1)) ** 2)
        bloom = np.exp(-(delta / (thick * 4.6)) ** 2)
        inten = (core * 1.15 + glow * 0.50 + bloom * 0.16) * bright
        col = np.array(self.ring_color, dtype=np.float32)
        region = final[y0:y1, x0:x1]
        region += inten[..., None] * col[None, None, :]
        hot = (core * core * 0.55 * bright)[..., None]
        region += hot * np.array((1.0, 1.0, 1.0), dtype=np.float32)[None, None, :]

    def _add_balls(self, final, center_y: float, t: float, mix: float) -> None:
        """在胶囊内部叠加 6 颗白色发光小球：沿椭圆轨道匀速旋转，带近大远小的景深。"""
        scale = self.scale
        white = np.array(BALL_COLOR, dtype=np.float32)
        # 白色微光：少量冷色偏移让边缘柔和，不抢主设计的黑白玻璃语言
        tint = np.array((0.94, 0.97, 1.0), dtype=np.float32)
        for i in range(BALL_COUNT):
            ang = t * BALL_SPEED + i * (math.tau / BALL_COUNT)
            sa = math.sin(ang)
            ca = math.cos(ang)
            x_css = CX + BALL_RX * ca
            y_css = center_y + BALL_RY * sa
            depth = 0.5 + 0.5 * sa                    # 0 远 → 1 近
            r = BALL_RADIUS * (0.78 + 0.34 * depth)   # 近大远小
            bright = (0.62 + 0.42 * depth) * mix      # 近亮远暗
            rad_css = r * 3.0
            x0 = max(0, int(math.floor((x_css - rad_css) * scale)))
            x1 = min(self.w, int(math.ceil((x_css + rad_css) * scale)) + 1)
            y0 = max(0, int(math.floor((y_css - rad_css) * scale)))
            y1 = min(self.h, int(math.ceil((y_css + rad_css) * scale)) + 1)
            if x1 <= x0 or y1 <= y0:
                continue
            dx = self.xs[x0:x1][None, :] - x_css
            dy = self.ys[y0:y1][:, None] - y_css
            d2 = dx * dx + dy * dy
            d = np.sqrt(d2)
            glow = np.exp(-d2 / (2.0 * (r * 1.05) ** 2))
            core = np.clip(1.0 - d / r, 0.0, 1.0)
            inten = (glow * 0.42 + core * core * 1.25) * bright
            region = final[y0:y1, x0:x1]
            region += inten[..., None] * tint[None, None, :]
            hot = (core ** 4 * 0.65 * bright)[..., None]
            region += hot * white[None, None, :]

    def _env(self, x_css, y_css, channel):
        """截屏不可用时的深色程序化背景（仍有柔光层次）。"""
        t = np.clip(y_css / ISLAND_H, 0.0, 1.0)
        glow = np.exp(
            -((x_css - 0.46 * ISLAND_W) / (0.34 * ISLAND_W)) ** 2
            - ((y_css - 0.34 * ISLAND_H) / (0.36 * ISLAND_H)) ** 2
        )
        base = (0.035, 0.048, 0.075)[channel] + (0.045, 0.070, 0.120)[channel] * t
        add = (0.10, 0.16, 0.28)[channel] * glow
        return (base + add).astype(np.float32)


class DynamicIslandWindow:
    """置顶分层窗口：独立线程渲染与交互，点击回调由外部注入。"""

    def __init__(self, on_click=None, chat=None):
        self.on_click = on_click
        self.chat = chat  # 气泡对话模型：与灵动岛共享同一张分层画布
        self._geo = (0, 0.0)  # 灵动岛本体在屏幕上的 (x, dpi_scale)，用于点击命中判定
        self._prog = 0.0
        self.recording_support = False  # 录屏支持：True 时关闭抓屏排除并停用实时背景折射，避免镜中镜
        self.capture_exclude = True  # 默认排除抓屏；与 recording_support 相反，调试时置 False 也可看到本体
        self.backdrop_enabled = True  # 是否实时截取桌面作为玻璃折射背景（录制演示时可关闭以走程序化背景）
        self._state = "idle"
        self._level = 0.0
        self._visible = True
        self._show_seq = 0  # 每次 show() 递增，强制渲染线程重新显示窗口（防止窗口被外部隐藏后状态不同步）
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._ready = threading.Event()
        self._bg_lock = threading.Lock()
        self._bg = None
        self._bg_serial = 0
        self._thread: threading.Thread | None = None
        self._cap_thread: threading.Thread | None = None
        self._hwnd = 0
        self._fps = 0.0
        self._palette = DEFAULT_WAVE_PALETTE  # 波浪/呼吸环配色方案（设置里可切换）
        if chat is not None:
            chat.bind_wake(self._wake)

    # ---------------- 对外 ----------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="nexus-island")
        self._thread.start()
        self._ready.wait(2.0)

    def hwnd(self) -> int:
        return self._hwnd

    def fps(self) -> float:
        return self._fps

    def set_state(self, state: str) -> None:
        if state not in ("idle", "listening", "thinking", "acting", "waiting"):
            state = "idle"
        with self._lock:
            self._state = state
        self._wake.set()

    def set_level(self, level: float) -> None:
        with self._lock:
            self._level = max(0.0, min(1.0, float(level or 0.0)))

    def set_wave_palette(self, name: str) -> None:
        """切换波浪与待命呼吸环配色（立即生效）。"""
        with self._lock:
            self._palette = normalize_wave_palette(name)
        self._wake.set()

    def set_recording_support(self, enabled: bool) -> None:
        """录屏支持：关闭 WDA 抓屏排除，让录屏/截图软件可以捕获灵动岛。

        开启时同时停用实时桌面背景抓取并清空缓存背景，避免灵动岛把自身抓进
        折射纹理形成镜中镜；渲染自动退回程序化深色背景。支持热切换，无需重建窗口。
        """
        enabled = bool(enabled)
        with self._lock:
            self.recording_support = enabled
            self.capture_exclude = not enabled
        if enabled:
            with self._bg_lock:
                self._bg = None
                self._bg_serial += 1
        self._wake.set()

    def hide(self) -> None:
        with self._lock:
            self._visible = False
        self._wake.set()

    def show(self) -> None:
        with self._lock:
            self._visible = True
            self._show_seq += 1
        self._wake.set()

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        for attr in ("_thread", "_cap_thread"):
            t = getattr(self, attr)
            if t:
                t.join(timeout=2.0)
                setattr(self, attr, None)

    # ---------------- 内部 ----------------
    def _capture_loop(self, sx0: int, sy0: int, cw: int, ch: int) -> None:
        grabber = _ScreenGrabber()
        failed = False
        try:
            while not self._stop.is_set():
                with self._lock:
                    active = self._visible and self._state != "idle" and not self.recording_support
                if not active or cw <= 0 or ch <= 0:
                    time.sleep(0.08)
                    continue
                arr = grabber.grab(sx0, sy0, cw, ch)
                if arr is not None:
                    # 抓取期间可能刚好打开录屏支持：丢弃这一帧，避免把灵动岛自身写入背景
                    with self._lock:
                        still_ok = (self._visible and self._state != "idle"
                                    and not self.recording_support)
                    if still_ok:
                        with self._bg_lock:
                            self._bg = (arr, (sx0, sy0))
                            self._bg_serial += 1
                elif not failed:
                    failed = True
                    log.debug("灵动岛背景截取不可用，使用程序化背景")
                # 约 60fps 采集：外壳底色/折射画面跟手，采集放后台线程不阻塞动画帧
                time.sleep(0.012)
        except Exception:
            log.debug("灵动岛背景采集线程异常", exc_info=True)
        finally:
            grabber.close()

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        gdi32 = ctypes.windll.gdi32
        hwnd = 0
        mem_dc = 0
        hbmp = 0
        screen_dc = 0
        try:
            kernel32.GetModuleHandleW.restype = ctypes.c_void_p
            hinst = kernel32.GetModuleHandleW(None)
            dpi = int(user32.GetDpiForSystem() or 96)
            dpi_scale = max(1.0, dpi / 96.0)
            # 组合窗口：灵动岛本体（280×170）居中置顶，下方延伸出气泡对话区域
            iw = int(round(ISLAND_W * dpi_scale))
            ih = int(round(ISLAND_H * dpi_scale))
            chat_renderer = BubbleRenderer(dpi_scale) if self.chat is not None else None
            cw = chat_renderer.W if chat_renderer is not None else 0
            ch = chat_renderer.H if chat_renderer is not None else 0
            width = max(iw, cw)
            height = ih
            if chat_renderer is not None:
                height = max(ih, int(round(CHAT_TOP_EXPANDED * dpi_scale)) + ch)
            island_dx = (width - iw) // 2
            screen_w = int(user32.GetSystemMetrics(0) or 1920)
            screen_h = int(user32.GetSystemMetrics(1) or 1080)
            x = max(0, (screen_w - width) // 2)
            y = 0
            island_x = x + island_dx
            self._geo = (island_x, float(y), float(dpi_scale))
            # 截取整个窗口背后的桌面：既供灵动岛玻璃折射，也供气泡霜化玻璃实时透出背景
            cap_x0 = max(0, x)
            cap_y0 = max(0, y)
            cap_x1 = min(screen_w, x + width)
            cap_y1 = min(screen_h, y + height)
            cap_w = max(0, cap_x1 - cap_x0)
            cap_h = max(0, cap_y1 - cap_y0)

            user32.DefWindowProcW.argtypes = [
                wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
            ]
            user32.DefWindowProcW.restype = ctypes.c_ssize_t
            user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.ShowWindow.restype = wintypes.BOOL
            user32.DestroyWindow.argtypes = [wintypes.HWND]
            user32.DestroyWindow.restype = wintypes.BOOL
            user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
            user32.LoadCursorW.restype = ctypes.c_void_p
            user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
            user32.GetCursorPos.restype = wintypes.BOOL

            def wndproc(h, msg, wparam, lparam):
                if msg == WM_LBUTTONUP:
                    # 只有点在灵动岛胶囊上才算点击；点在气泡上不触发语音切换
                    pt = wintypes.POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    if self._point_on_island(pt.x, pt.y):
                        cb = self.on_click
                        if cb:
                            try:
                                cb()
                            except Exception:
                                log.debug("灵动岛点击回调失败", exc_info=True)
                    return 0
                if msg == WM_NCHITTEST:
                    # 气泡区域点击穿透到下层窗口，胶囊区域保持可点击
                    v = lparam & 0xFFFFFFFF
                    sx = ctypes.c_short(v & 0xFFFF).value
                    sy = ctypes.c_short((v >> 16) & 0xFFFF).value
                    return 1 if self._point_on_island(sx, sy) else -1  # HTCLIENT / HTTRANSPARENT
                return user32.DefWindowProcW(h, msg, wparam, lparam)

            proc = WNDPROC(wndproc)
            class_name = "NexusIslandLayer"
            hand = user32.LoadCursorW(None, IDC_HAND)
            wc = WNDCLASSW(0, proc, 0, 0, hinst, None, hand, None, None, class_name)
            user32.RegisterClassW(ctypes.byref(wc))
            user32.CreateWindowExW.argtypes = [
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
            ]
            user32.CreateWindowExW.restype = wintypes.HWND
            ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE
            hwnd = user32.CreateWindowExW(
                ex, class_name, "NexusIslandLayer", WS_POPUP,
                x, y, width, height, None, None, hinst, None,
            )
            if not hwnd:
                return
            self._hwnd = int(hwnd)

            def apply_capture_affinity(exclude: bool) -> None:
                """设置 WDA 抓屏排除：默认排除防止折射截屏形成镜中镜；录屏支持时清除排除。"""
                try:
                    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
                    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
                    if exclude:
                        if not user32.SetWindowDisplayAffinity(hwnd, 0x00000011):  # WDA_EXCLUDEFROMCAPTURE
                            user32.SetWindowDisplayAffinity(hwnd, 0x00000001)      # 旧系统退回 WDA_MONITOR
                    else:
                        user32.SetWindowDisplayAffinity(hwnd, 0x00000000)          # WDA_NONE：允许录屏/截图
                except Exception:
                    log.debug("设置灵动岛抓屏排除失败", exc_info=True)

            with self._lock:
                affinity_exclude = bool(self.capture_exclude)
            apply_capture_affinity(affinity_exclude)
            screen_dc, mem_dc, hbmp, bits = _make_surface(gdi32, user32, width, height)
            if not hbmp or not bits:
                return
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
            renderer = IslandRenderer(dpi_scale)
            with self._lock:
                palette_drawn = self._palette
            renderer.set_palette(palette_drawn)
            combined = np.zeros((height, width, 4), dtype=np.uint8)
            set_window_pos(hwnd, -1, x, y, width, height, SWP_NOACTIVATE | SWP_SHOWWINDOW)
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            self._ready.set()
            if self.backdrop_enabled:
                self._cap_thread = threading.Thread(
                    target=self._capture_loop,
                    args=(cap_x0, cap_y0, cap_w, cap_h),
                    daemon=True, name="nexus-island-bg",
                )
                self._cap_thread.start()

            prog = 0.0
            vel = 0.0
            wave_fade = 0.0
            wave_intro = 0.0
            wave_time = 0.0
            energy = 0.0
            ball_mix = 0.0  # 波浪 ⇄ 旋转小球 混合度（思考/操作态趋近 1）
            ring_mix = 0.0  # 待命呼吸光环 混合度（持续聆听等待指令时趋近 1）
            last_t = time.perf_counter()
            next_tick = last_t
            shown = True
            shown_seq = 0
            drawn_once = False
            dirty = True
            frames = 0
            fps_at = last_t
            island_frame = None
            chat_frame = None
            chat_drawn_rev = -1
            chat_last = 0.0
            msg = wintypes.MSG()
            while not self._stop.is_set():
                with self._lock:
                    state = self._state
                    want_visible = self._visible
                    level = self._level
                    show_seq = self._show_seq
                    exclude = bool(self.capture_exclude)
                    recording = bool(self.recording_support)
                if exclude != affinity_exclude:
                    apply_capture_affinity(exclude)
                    affinity_exclude = exclude
                    dirty = True
                if not want_visible:
                    if shown:
                        user32.ShowWindow(hwnd, SW_HIDE)
                        shown = False
                    chat_drawn_rev = -1
                    self._pump(user32, msg)
                    self._wake.wait(0.06)
                    self._wake.clear()
                    last_t = time.perf_counter()
                    next_tick = last_t
                    continue
                # show() 每次递增 show_seq：即使本地认为已显示，也重新 ShowWindow，
                # 避免窗口被其他途径隐藏后无法再显示（隐藏/显示切换失效）。
                if not shown or show_seq != shown_seq:
                    set_window_pos(hwnd, -1, x, y, width, height,
                                   SWP_NOACTIVATE | SWP_SHOWWINDOW)
                    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                    shown = True
                    shown_seq = show_seq
                    dirty = True

                now = time.perf_counter()
                chat_visible = False
                chat_rev = 0
                chat_items: list = []
                if self.chat is not None:
                    chat_visible, chat_rev, chat_items = self.chat.state()
                chat_anim = chat_visible and chat_animating(chat_items, now)
                if not chat_visible and chat_frame is not None:
                    chat_frame = None
                    chat_drawn_rev = -1
                    dirty = True

                active = state != "idle"
                animating = active or abs(vel) > 0.0001 or abs(prog - (1.0 if active else 0.0)) > 0.0001 \
                    or wave_fade > 0.0001 or energy > 0.002 or ball_mix > 0.002 or ring_mix > 0.002
                chat_due = chat_visible and (
                    chat_rev != chat_drawn_rev
                    or (chat_anim and now - chat_last >= 0.033)
                )
                if not animating and not dirty and not chat_due:
                    self._pump(user32, msg)
                    self._wake.wait(0.02 if chat_anim else 0.03)
                    self._wake.clear()
                    last_t = time.perf_counter()
                    next_tick = last_t
                    continue

                # 帧节拍：到点才更新与绘制，睡眠交给系统，最后 1ms 自旋保证精度
                now = time.perf_counter()
                if now < next_tick:
                    wait = next_tick - now
                    if wait > 0.0015:
                        time.sleep(wait - 0.001)
                    while not self._stop.is_set() and time.perf_counter() < next_tick:
                        pass
                    now = time.perf_counter()
                dt = min(0.05, max(0.0, now - last_t))
                last_t = now
                with self._lock:
                    state = self._state
                    level = self._level
                    palette = self._palette
                if palette != palette_drawn:
                    renderer.set_palette(palette)
                    palette_drawn = palette
                    dirty = True
                active = state != "idle"
                target = 1.0 if active else 0.0

                if abs(vel) > 0.0001 or abs(prog - target) > 0.0001:
                    sub_dt = min(dt, 0.033) / 4.0
                    for _ in range(4):
                        displacement = prog - target
                        acc = (-STIFFNESS * displacement - DAMPING * vel) / max(MASS, 0.01)
                        vel += acc * sub_dt
                        prog += vel * sub_dt
                    if abs(vel) < 0.05 and abs(prog - target) < 0.012:
                        prog = target
                        vel = 0.0
                else:
                    prog = target
                    vel = 0.0

                if active:
                    if prog > 0.985:
                        wave_fade = min(1.0, wave_fade + dt / WAVE_FADE_DURATION)
                        wave_time += dt * WAVE_SPEED
                        if wave_fade >= 1.0:
                            wave_intro = min(1.0, wave_intro + dt / WAVE_INTRO_DURATION)
                elif wave_fade > 0.0001:
                    wave_fade = max(0.0, wave_fade - dt * (WAVE_FADE_DURATION / 0.16))
                else:
                    wave_fade = 0.0
                    wave_intro = 0.0
                    wave_time = 0.0
                target_energy = level if state == "listening" else 0.0
                energy += (target_energy - energy) * (
                    0.0 if dt <= 0 else 1.0 - math.exp(-dt * 16.0)
                )
                # 思考 / 操作态：中央波浪平滑切换为旋转小球
                target_ball = 1.0 if state in ("thinking", "acting") else 0.0
                step = dt * BALL_FADE_RATE
                if ball_mix < target_ball:
                    ball_mix = min(target_ball, ball_mix + step)
                else:
                    ball_mix = max(target_ball, ball_mix - step)
                # 待命聆听态：中央切换为呼吸光环（等待用户继续下达指令）
                target_ring = 1.0 if state == "waiting" else 0.0
                step_r = dt * RING_FADE_RATE
                if ring_mix < target_ring:
                    ring_mix = min(target_ring, ring_mix + step_r)
                else:
                    ring_mix = max(target_ring, ring_mix - step_r)

                with self._bg_lock:
                    bg = None if recording else self._bg
                    bg_serial = self._bg_serial
                if bg is not None:
                    backdrop, cap_origin = bg
                else:
                    backdrop, cap_origin = None, (0, 0)
                chat_y = int(round((CHAT_TOP_COMPACT
                                    + (CHAT_TOP_EXPANDED - CHAT_TOP_COMPACT) * prog) * dpi_scale))

                # 气泡帧：仅当事件变化或需要动画时重绘（约 30fps）；
                # 传入窗口区域桌面截图，让气泡以霜化后的真实背景作为液态玻璃底色
                if chat_renderer is not None:
                    if chat_visible:
                        if chat_frame is None or chat_rev != chat_drawn_rev or (
                                chat_anim and now - chat_last >= 0.033):
                            chat_bg = None
                            if backdrop is not None and self.backdrop_enabled:
                                chat_bg = backdrop[cap_origin[1]:cap_origin[1] + height,
                                                   cap_origin[0] - x:cap_origin[0] - x + width]
                            chat_frame = chat_renderer.compose(
                                chat_items, now, backdrop=chat_bg,
                                origin=(0, chat_y))
                            chat_drawn_rev = chat_rev
                            chat_last = now
                    elif chat_frame is not None:
                        chat_frame = None
                        chat_drawn_rev = -1
                # 灵动岛本体帧：仅在动画中或显隐变化时重算，气泡更新时复用上一帧
                if animating or dirty or island_frame is None:
                    island_frame = renderer.render(
                        prog, wave_fade, wave_intro, wave_time, energy, ball_mix, ring_mix,
                        backdrop=backdrop, backdrop_id=bg_serial,
                        win_origin=(island_x, y), cap_origin=cap_origin, dpi_scale=dpi_scale,
                    )
                self._prog = prog

                # 组合画布：气泡在下层，灵动岛本体叠在上层（重叠区域按预乘 alpha 合成）
                combined[:] = 0
                if chat_frame is not None:
                    combined[chat_y:chat_y + ch, 0:cw] = chat_frame
                if chat_frame is None or chat_y >= ih:
                    combined[0:ih, island_dx:island_dx + iw] = island_frame
                else:
                    if chat_y > 0:
                        combined[0:chat_y, island_dx:island_dx + iw] = island_frame[0:chat_y]
                    src = island_frame[chat_y:ih].astype(np.float32)
                    dst = combined[chat_y:ih, island_dx:island_dx + iw].astype(np.float32)
                    sa = src[..., 3:4] * (1.0 / 255.0)
                    mixed = src + dst * (1.0 - sa)
                    combined[chat_y:ih, island_dx:island_dx + iw] = np.clip(
                        mixed + 0.5, 0.0, 255.0).astype(np.uint8)
                ctypes.memmove(bits, combined.ctypes.data, combined.nbytes)
                _paint(user32, hwnd, screen_dc, mem_dc, x, y, width, height, blend)
                frames += 1
                drawn_once = True
                dirty = False
                self._pump(user32, msg)

                after = time.perf_counter()
                if after - fps_at >= 0.8:
                    self._fps = frames / (after - fps_at)
                    frames = 0
                    fps_at = after
                moving = abs(vel) > 0.0001 or abs(prog - target) > 0.0001
                animating = (active or moving or wave_fade > 0.0001 or energy > 0.002
                             or ball_mix > 0.002 or ring_mix > 0.002)
                if animating:
                    # 稳态待命呼吸环降到 60fps，长时间持续聆听更省电；过渡仍保持 120fps
                    period = FRAME_PERIOD
                    if state == "waiting" and ball_mix <= 0.002 and ring_mix >= 0.998:
                        period = FRAME_PERIOD * 2.0
                    next_tick += period
                    if next_tick < after - period:
                        next_tick = after
                elif chat_anim or chat_due:
                    next_tick = after + 0.033
                else:
                    next_tick = after + 0.04
        except Exception:
            log.exception("灵动岛线程异常")
        finally:
            self._ready.set()
            self._stop.set()
            cap = self._cap_thread
            if cap and cap.is_alive():
                try:
                    cap.join(timeout=1.0)
                except Exception:
                    pass
            try:
                if hwnd:
                    user32.DestroyWindow(hwnd)
                if hbmp:
                    gdi32.DeleteObject(hbmp)
                if mem_dc:
                    gdi32.DeleteDC(mem_dc)
                if screen_dc:
                    user32.ReleaseDC(None, screen_dc)
            except Exception:
                pass
            self._hwnd = 0

    def _point_on_island(self, sx: int, sy: int) -> bool:
        """屏幕坐标是否落在灵动岛胶囊（含展开态）范围内，气泡区域不参与点击。"""
        gx, gy, scale = self._geo
        if scale <= 0:
            return False
        cx = (sx - gx) / scale
        cy = (sy - gy) / scale
        prog = self._prog
        center_y = CY + TOP_SHIFT * prog
        half_w = BOX_HALF[0] + (SIRI_HALF[0] - BOX_HALF[0]) * prog
        half_h = BOX_HALF[1] + (SIRI_HALF[1] - BOX_HALF[1]) * prog
        return abs(cx - CX) <= half_w + 2.0 and abs(cy - center_y) <= half_h + 2.0

    @staticmethod
    def _pump(user32, msg) -> None:
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0x0001):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

"""灵动岛内置对话气泡：同一颗液态玻璃气泡轮流承载用户语音与模型回复。

交互形态（上下文记录感）：说话时用户的话实时出现在气泡里，停顿自动发送后用户的话
淡出、同一颗气泡接着显示思考/操作状态与模型流式回复，回复停留片刻后自动淡出。
材质：直接沿用灵动岛外壳的光学语言——黑色液态玻璃 + Snell 折射桌面背景 +
RGB 色散边缘 + 底部弯液面白色边光 + 柔和投影；气泡独立居中显示在灵动岛下方。
本模块只负责气泡内容模型与离屏渲染，气泡帧由灵动岛窗口在同一张分层画布里合成。
"""
from __future__ import annotations

import logging
import math
import os
import re
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

log = logging.getLogger("nexus.island-chat")

# 气泡画布（CSS 逻辑像素）：宽度与组合窗口一致，高度为气泡可用区域
WIN_W = 460.0
CHAT_H = 430.0
# 组合窗口里气泡画布起点：胶囊底部 + 间距 - 画布上边距（画布上边距 6px，间距 12px）
CHAT_TOP_COMPACT = 55.0    # 收起态胶囊底部 49 + 12 - 6
CHAT_TOP_EXPANDED = 148.0  # 展开态胶囊底部 142 + 12 - 6
EDGE_TOP = 6.0             # 画布内顶部留白
EDGE_BOTTOM = 14.0
BUBBLE_RADIUS = 24.0       # 气泡圆角（单行时收为胶囊）
SHADOW_PAD = 20.0          # 每个气泡外扩的投影画布
SHADOW_OFFSET_Y = 5.0      # 投影下移（同灵动岛）
SHADOW_BLUR = 10.0         # 投影模糊半径（同灵动岛）
FADE_IN = 0.26             # 新气泡入场时长（秒）
GHOST_TIME = 0.18          # 旧内容淡出时长（秒）
DONE_HOLD = 7.0            # 模型回复结束后停留时长（秒）
DONE_FADE = 0.55           # 结束后淡出时长（秒）
NOTICE_HOLD = 3.0          # 提示胶囊停留时长（秒）
ANIM_TAIL = 0.20           # 动画结束后多留一点时间用于收尾清屏

# 灵动岛同款光学参数（按气泡尺寸缩放）
REF_BEZEL_MIN = 14.0       # 折射带宽度下限（CSS）
REF_BEZEL_MAX = 26.0       # 折射带宽度上限（CSS）
REF_BEZEL_RATIO = 0.44     # 折射带宽度与气泡高度比例
REF_GAIN = 3.0             # 折射位移增益（贴合气泡尺寸）
REF_DISP_R = 0.92          # 红通道色散比例
REF_DISP_B = 1.08          # 蓝通道色散比例
RIM_WIDTH = 2.2            # 底部弯液面边光宽度（CSS）
RIM_COLOR = np.array((0.96, 0.98, 1.0), dtype=np.float32)

# 气泡视觉参数：与灵动岛一致的黑色液态玻璃。base_top/base_bottom 为玻璃本底渐变；
# refr_ring 为边缘折射带透出强度；refr_bottom 为底部内部透镜透出强度；
# refr_tint 为折射色偏；rim 为白色边光强度；rim_top 为顶部基础边光比例
_STYLES = {
    "user": {
        "base_top": (0.020, 0.023, 0.034), "base_bottom": (0.042, 0.056, 0.092),
        "refr_ring": 0.64, "refr_bottom": 0.15, "refr_tint": (0.96, 0.99, 1.06),
        "rim": 0.95, "rim_top": 0.16, "shadow_a": 0.34,
        "shadow_color": (0.05, 0.06, 0.09), "text": (246, 249, 255), "max_w": 360.0,
    },
    "assistant": {
        "base_top": (0.020, 0.022, 0.030), "base_bottom": (0.038, 0.048, 0.078),
        "refr_ring": 0.58, "refr_bottom": 0.12, "refr_tint": (1.0, 1.0, 1.0),
        "rim": 0.92, "rim_top": 0.16, "shadow_a": 0.36,
        "shadow_color": (0.05, 0.06, 0.09), "text": (240, 244, 254), "max_w": 360.0,
    },
    "status": {
        "base_top": (0.020, 0.022, 0.030), "base_bottom": (0.034, 0.042, 0.066),
        "refr_ring": 0.54, "refr_bottom": 0.09, "refr_tint": (1.0, 1.0, 1.0),
        "rim": 0.82, "rim_top": 0.16, "shadow_a": 0.30,
        "shadow_color": (0.05, 0.06, 0.09), "text": (218, 225, 240), "max_w": 360.0,
    },
    "notice": {
        "base_top": (0.020, 0.022, 0.030), "base_bottom": (0.032, 0.038, 0.058),
        "refr_ring": 0.48, "refr_bottom": 0.08, "refr_tint": (1.0, 1.0, 1.0),
        "rim": 0.78, "rim_top": 0.16, "shadow_a": 0.28,
        "shadow_color": (0.05, 0.06, 0.09), "text": (226, 232, 246), "max_w": 360.0,
    },
}

_FONT_SIZE = {"user": 15.0, "assistant": 15.0, "status": 12.5, "notice": 12.5}
_LINE_H = {"user": 23.0, "assistant": 23.0, "status": 18.0, "notice": 18.5}
_PAD = {"user": (18.0, 12.0), "assistant": (18.0, 12.0),
        "status": (15.0, 10.0), "notice": (15.0, 7.5)}

_INLINE_MD = re.compile(r"\*\*(.+?)\*\*|`([^`]+?)`")
_TOKEN = re.compile(r"[A-Za-z0-9_\-\./@:#%+=&?~]+|\s+|.", re.S)

_DOT_R = 2.1
_DOT_GAP = 6.2
_DOT_LABEL_GAP = 7.2
_DOT_COLOR = (0.80, 0.87, 1.0)   # 淡蓝白圆点，呼应灵动岛
_CODE_COLOR = (178, 208, 255)


def _smoothstep(e0: float, e1: float, x):
    denom = e1 - e0
    if abs(denom) < 1e-9:
        denom = 1e-9
    t = np.clip((x - e0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _rounded_sdf(w_css: float, h_css: float, radii: tuple[float, float, float, float],
                 xs_css: np.ndarray, ys_css: np.ndarray) -> np.ndarray:
    """圆角矩形有符号距离场（CSS 像素，内部为负），四角半径各自独立。"""
    tl, tr, br, bl = radii
    tl = min(max(0.0, tl), w_css / 2.0, h_css / 2.0)
    tr = min(max(0.0, tr), w_css / 2.0, h_css / 2.0)
    br = min(max(0.0, br), w_css / 2.0, h_css / 2.0)
    bl = min(max(0.0, bl), w_css / 2.0, h_css / 2.0)
    x = xs_css[None, :]
    y = ys_css[:, None]
    dl = x
    dr = w_css - x
    dt = y
    db = h_css - y
    sd = np.maximum(np.maximum(-dl, -dr), np.maximum(-dt, -db))

    def corner(cx: float, cy: float, r: float, cond: np.ndarray) -> None:
        nonlocal sd
        if r <= 0.0:
            return
        dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) - r
        sd = np.where(cond, np.maximum(sd, dist), sd)

    corner(tl, tl, tl, (dl < tl) & (dt < tl))
    corner(w_css - tr, tr, tr, (x > w_css - tr) & (dt < tr))
    corner(w_css - br, h_css - br, br, (x > w_css - br) & (y > h_css - br))
    corner(bl, h_css - bl, bl, (dl < bl) & (y > h_css - bl))
    return sd.astype(np.float32)


def _bubble_disp(db_css: np.ndarray, bezel_css: float) -> np.ndarray:
    """与灵动岛同源的 Snell 折射位移（CSS 像素）：边缘处形成液体透镜位移。"""
    u = np.clip(db_css / bezel_css, 0.0, 1.0)
    om = 1.0 - u
    om8 = om ** 8
    inner = np.clip(1.0 - om8, 0.0, 1.0)
    sq = np.sqrt(inner)
    h = 0.54 * bezel_css * sq
    dh = 0.54 * ((om8 / np.maximum(om, 1e-6)) / np.maximum(sq, 0.05))
    theta1 = np.arctan(dh)
    sin2 = np.clip(np.sin(theta1) / 3.05, -0.999, 0.999)
    theta2 = np.arcsin(sin2)
    disp = np.where(db_css > 0.0, h * np.tan(theta1 - theta2), 0.0)
    return (disp * REF_GAIN).astype(np.float32)


class BubbleItem:
    """气泡内容模型（渲染线程按快照绘制）。"""

    __slots__ = ("kind", "text", "partial", "born", "label", "ghost_until", "done_at")

    def __init__(self, kind: str, text: str = "", partial: bool = False,
                 born: float = 0.0, label: str = "", ghost_until: float = 0.0,
                 done_at: float = 0.0):
        self.kind = kind
        self.text = text
        self.partial = partial
        self.born = born
        self.label = label
        self.ghost_until = ghost_until  # >0 表示正在淡出的旧气泡
        self.done_at = done_at          # >0 表示内容已定稿，读完后自动淡出


def _font_paths() -> dict[str, str]:
    root = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

    def pick(*names: str) -> str:
        for name in names:
            path = root / name
            try:
                if path.is_file():
                    return str(path)
            except OSError:
                continue
        return ""

    return {
        "normal": pick("msyh.ttc", "msyh.ttf", "segoeui.ttf"),
        "bold": pick("msyhbd.ttc", "msyhbd.ttf", "seguisb.ttf", "segoeui.ttf"),
    }


def chat_animating(items: list[BubbleItem], now: float) -> bool:
    """是否存在需要逐帧重绘的动态元素（淡出/入场/思考圆点/输入光标/到期淡出）。"""
    for it in items:
        if it.ghost_until > 0:
            if now < it.ghost_until:
                return True
            continue
        if it.kind == "status" or it.partial or (now - it.born) < FADE_IN + 0.04:
            return True
        if it.done_at > 0:
            hold = NOTICE_HOLD if it.kind == "notice" else DONE_HOLD
            if now < it.done_at + hold + DONE_FADE + ANIM_TAIL:
                return True
    return False


class BubbleRenderer:
    """把单个气泡快照渲染成预乘 alpha 的 BGRA 帧（灵动岛同款黑色液态玻璃材质）。"""

    def __init__(self, scale: float = 1.0):
        self.scale = max(1.0, float(scale))
        self.W = max(8, int(round(WIN_W * self.scale)))
        self.H = max(8, int(round(CHAT_H * self.scale)))
        s = self.scale
        self._y_start = int(round(EDGE_TOP * s))
        self._bottom = int(round(EDGE_BOTTOM * s))
        self._pad_shadow = int(round(SHADOW_PAD * s))
        avail = self.H - self._y_start - self._bottom
        self._max_lines = {}
        for kind in ("user", "assistant", "notice"):
            pad_y = int(round(_PAD[kind][1] * s))
            line_h = max(1, int(round(_LINE_H[kind] * s)))
            self._max_lines[kind] = max(1, (avail - 2 * pad_y) // line_h)
        self._max_lines["status"] = 1
        self._font_files = _font_paths()
        self._fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
        self._geo_cache: dict[tuple, dict] = {}
        self._layout_cache: dict[tuple, dict] = {}
        self._flat_cache: dict[tuple, dict] = {}  # 无桌面背景时整颗气泡图像缓存

    # ---------------- 字体与排版 ----------------
    def _font(self, style: str, size: int) -> ImageFont.FreeTypeFont:
        key = (style, size)
        font = self._fonts.get(key)
        if font is None:
            path = self._font_files.get(style) or self._font_files.get("normal") or ""
            try:
                font = ImageFont.truetype(path, size) if path else ImageFont.load_default()
            except OSError:
                font = ImageFont.load_default()
            self._fonts[key] = font
        return font

    def _split_runs(self, text: str, markdown: bool) -> list[list[tuple[str, str]]]:
        """按行拆成 (文本, 样式) 片段；助手回复做轻量 Markdown 清理。"""
        text = (text or "").replace("\r\n", "\n").strip()
        if not markdown:
            return [[(line, "normal")] for line in text.split("\n")]
        out: list[list[tuple[str, str]]] = []
        for raw in text.split("\n"):
            line = raw.rstrip()
            if line.lstrip().startswith("```"):
                line = ""
            else:
                line = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)
                line = re.sub(r"^(\s*)[-*+]\s+", r"\1• ", line)
            runs: list[tuple[str, str]] = []
            pos = 0
            for m in _INLINE_MD.finditer(line):
                if m.start() > pos:
                    runs.append((line[pos:m.start()], "normal"))
                if m.group(1) is not None:
                    runs.append((m.group(1), "bold"))
                else:
                    runs.append((m.group(2), "code"))
                pos = m.end()
            if pos < len(line):
                runs.append((line[pos:], "normal"))
            if not runs:
                runs = [("", "normal")]
            out.append(runs)
        return out

    def _merge(self, tokens: list[list]) -> tuple[float, list[tuple[str, str]]]:
        runs: list[list] = []
        width = 0.0
        for tok, style, w in tokens:
            width += w
            if runs and runs[-1][1] == style:
                runs[-1][0] += tok
            else:
                runs.append([tok, style])
        return width, [(t, s) for t, s in runs]

    def _wrap(self, text: str, max_w: float, font_size: int,
              markdown: bool) -> list[tuple[float, list[tuple[str, str]]]]:
        """按像素宽度折行：中文按字、英文按词，超长词按字符拆分。"""
        raw_lines = self._split_runs(text, markdown)
        lines: list[tuple[float, list[tuple[str, str]]]] = []
        for runs in raw_lines:
            tokens: list[tuple[str, str, float]] = []
            for rtext, rstyle in runs:
                font = self._font(rstyle, font_size)
                for m in _TOKEN.finditer(rtext):
                    tok = m.group(0)
                    tokens.append((tok, rstyle, font.getlength(tok)))
            if not tokens:
                lines.append((0.0, []))
                continue
            cur: list[list] = []
            cur_w = 0.0
            for tok, st, w in tokens:
                if not tok.strip():
                    # 空格：行内保留，行首丢弃
                    if cur:
                        cur.append([tok, st, w])
                        cur_w += w
                    continue
                if cur and cur_w + w > max_w:
                    while cur and not cur[-1][0].strip():
                        cur_w -= cur[-1][2]
                        cur.pop()
                    lines.append(self._merge(cur))
                    cur = []
                    cur_w = 0.0
                if w > max_w:
                    font = self._font(st, font_size)
                    for ch in tok:
                        cw = font.getlength(ch)
                        if cur and cur_w + cw > max_w:
                            lines.append(self._merge(cur))
                            cur = []
                            cur_w = 0.0
                        cur.append([ch, st, cw])
                        cur_w += cw
                else:
                    cur.append([tok, st, w])
                    cur_w += w
            while cur and not cur[-1][0].strip():
                cur_w -= cur[-1][2]
                cur.pop()
            lines.append(self._merge(cur))
        return lines or [(0.0, [(text or "", "normal")])]

    def _ellipsis_last(self, lines: list, font_size: int, max_w: float) -> None:
        """超长截断时给最后一行补省略号，避免溢出气泡宽度。"""
        font = self._font("normal", font_size)
        ew = font.getlength("…")
        width, runs = lines[-1]
        tokens: list[list] = []
        for rtext, rstyle in runs:
            f = self._font(rstyle, font_size)
            for m in _TOKEN.finditer(rtext):
                tokens.append([m.group(0), rstyle, f.getlength(m.group(0))])
        while tokens and width + ew > max_w:
            width -= tokens.pop()[2]
        while tokens and not tokens[-1][0].strip():
            width -= tokens.pop()[2]
        merged_runs: list[list] = []
        for tok, st, _ in tokens:
            if merged_runs and merged_runs[-1][1] == st:
                merged_runs[-1][0] += tok
            else:
                merged_runs.append([tok, st])
        if merged_runs and merged_runs[-1][1] == "normal":
            merged_runs[-1][0] += "…"
        else:
            merged_runs.append(["…", "normal"])
        lines[-1] = (width + ew, [(t, s) for t, s in merged_runs])

    # ---------------- 气泡几何与光学场（按尺寸缓存） ----------------
    def _geo(self, kind: str, w: int, h: int,
             radii: tuple[float, float, float, float]) -> dict:
        """缓存与桌面背景无关的光学场：SDF、投影模板、折射采样索引、透射/边光图。"""
        key = (kind, w, h, radii)
        hit = self._geo_cache.get(key)
        if hit is not None:
            return hit
        s = self.scale
        style = _STYLES[kind]
        pad = self._pad_shadow
        H2, W2 = h + 2 * pad, w + 2 * pad
        w_css, h_css = w / s, h / s
        radii_css = tuple(r / s for r in radii)

        # 1) 气泡本体的圆角 SDF（物理像素内以 CSS 计量）
        xs_i = (np.arange(w, dtype=np.float32) + 0.5) / s
        ys_i = (np.arange(h, dtype=np.float32) + 0.5) / s
        sd = _rounded_sdf(w_css, h_css, radii_css, xs_i, ys_i)
        db_css = np.maximum(0.0, -sd)
        edge_i = np.clip(0.5 - sd * s, 0.0, 1.0).astype(np.float32)

        # 2) 法线（SDF 梯度）
        gy, gx = np.gradient(sd)
        mag = np.sqrt(gx * gx + gy * gy)
        safe = mag > 1e-5
        nx = np.where(safe, gx / np.where(safe, mag, 1.0), 0.0).astype(np.float32)
        ny = np.where(safe, gy / np.where(safe, mag, 1.0), 0.0).astype(np.float32)

        # 3) 折射采样索引：G 通道标准位移，R/B 分别缩小/放大形成色散边缘
        bezel = float(np.clip(REF_BEZEL_RATIO * h_css, REF_BEZEL_MIN, REF_BEZEL_MAX))
        disp = _bubble_disp(db_css, bezel)
        xs_idx = np.arange(w, dtype=np.float32)[None, :] + pad
        ys_idx = np.arange(h, dtype=np.float32)[:, None] + pad
        refr_idx = []
        for mul in (REF_DISP_R, 1.0, REF_DISP_B):
            ix = np.rint(xs_idx - nx * disp * mul * s).astype(np.int32)
            iy = np.rint(ys_idx - ny * disp * mul * s).astype(np.int32)
            np.clip(ix, 0, W2 - 1, out=ix)
            np.clip(iy, 0, H2 - 1, out=iy)
            refr_idx.append((iy, ix))

        # 4) 玻璃本底渐变（接近纯黑的深蓝黑，底部略偏蓝，呼应灵动岛）
        top = np.array(style["base_top"], dtype=np.float32)
        bot = np.array(style["base_bottom"], dtype=np.float32)
        ys_n = (np.arange(h, dtype=np.float32) + 0.5) / h
        base = top[None, :] * (1.0 - ys_n)[:, None] + bot[None, :] * ys_n[:, None]
        base = np.broadcast_to(base[:, None, :], (h, w, 3)).astype(np.float32).copy()

        # 5) 背景透射强度：外缘折射带 + 底部内部透镜（顶部纯黑，与灵动岛一致）
        ring = np.clip(1.0 - db_css / (bezel * 1.05), 0.0, 1.0) ** 1.25
        bot_f = _smoothstep(0.34, 0.94, ys_n)
        trans = np.clip(np.maximum(ring * style["refr_ring"],
                                   0.02 + bot_f[:, None] * style["refr_bottom"]),
                        0.0, 0.92).astype(np.float32)

        # 6) 白色边光：底部弯液面最强，顶部保留一层微弱轮廓光
        py = ys_i - h_css * 0.5
        bottom_factor = np.clip((py + h_css * 0.5 * 0.25) / (h_css * 0.5 * 1.25), 0.0, 1.0)
        rim = ((1.0 - _smoothstep(0.0, RIM_WIDTH, db_css))
               * (style["rim_top"] + (1.0 - style["rim_top"]) * bottom_factor[:, None])
               * style["rim"]).astype(np.float32)

        # 7) 投影模板（同灵动岛：SDF 下移 + 平滑衰减）
        xs_p = (np.arange(W2, dtype=np.float32) + 0.5 - pad) / s
        ys_p = (np.arange(H2, dtype=np.float32) + 0.5 - pad) / s
        sd_p = _rounded_sdf(w_css, h_css, radii_css, xs_p, ys_p)
        edge_p = np.clip(0.5 - sd_p * s, 0.0, 1.0).astype(np.float32)
        off_px = int(round(SHADOW_OFFSET_Y * s))
        if off_px > 0:
            sd_shadow = np.full_like(sd_p, 40.0)
            sd_shadow[off_px:, :] = sd_p[:-off_px, :]
        else:
            sd_shadow = sd_p
        blur_css = SHADOW_BLUR * 0.55
        shadow_a = ((1.0 - _smoothstep(-blur_css, blur_css, sd_shadow))
                    * style["shadow_a"]).astype(np.float32)
        shadow_mask = shadow_a * (1.0 - edge_p)
        template = np.zeros((H2, W2, 4), dtype=np.float32)
        sh_col = np.array(style["shadow_color"], dtype=np.float32)
        template[..., :3] = shadow_mask[..., None] * sh_col
        template[..., 3] = np.clip(edge_p + shadow_mask, 0.0, 1.0)

        geo = {
            "pad": pad, "mask": edge_i, "refr_idx": refr_idx, "base": base,
            "trans": trans, "rim": rim, "template": template,
            "tint": np.array(style["refr_tint"], dtype=np.float32),
            "edge_slice": (slice(pad, pad + h), slice(pad, pad + w)),
        }
        self._geo_cache[key] = geo
        if len(self._geo_cache) > 48:
            self._geo_cache.pop(next(iter(self._geo_cache)))
        return geo

    def _env_patch(self, w: int, h: int) -> np.ndarray:
        """截屏不可用时的深蓝程序化环境（与灵动岛 _env 同色系），供折射采样。"""
        ys = (np.arange(h, dtype=np.float32) + 0.5) / h
        xs = (np.arange(w, dtype=np.float32) + 0.5) / w
        glow = np.exp(-((xs[None, :] - 0.46) / 0.34) ** 2 - ((ys[:, None] - 0.34) / 0.36) ** 2)
        env = np.empty((h, w, 3), dtype=np.float32)
        for ch in range(3):
            base = (0.035, 0.048, 0.075)[ch] + (0.045, 0.070, 0.120)[ch] * ys[:, None]
            env[..., ch] = base + (0.10, 0.16, 0.28)[ch] * glow
        return env

    # ---------------- 气泡外框（灵动岛同款液态玻璃） ----------------
    def _chrome(self, layout: dict, src: np.ndarray) -> np.ndarray:
        """由背景块 src（H2×W2×3 float）经 Snell 折射 + 色散 + 边光构建整块气泡。"""
        kind = layout["kind"]
        w, h, radii = layout["bw"], layout["bh"], layout["radii"]
        style = _STYLES[kind]
        g = self._geo(kind, w, h, radii)
        out = g["template"].copy()

        # 1) Snell 折射采样（RGB 分别取不同位移形成色散）
        refr = np.empty((h, w, 3), dtype=np.float32)
        for ch, (iy, ix) in enumerate(g["refr_idx"]):
            refr[..., ch] = src[iy, ix, ch]

        # 2) 玻璃色彩：本底 × (1-T) + 折射背景 × T（带轻微色偏；整体压暗保证白色文字可读）
        t = g["trans"][..., None]
        body_rgb = g["base"] * (1.0 - t) + refr * g["tint"][None, None, :] * (t * 0.78)

        # 3) 白色边光（底部弯液面最强）
        rim = g["rim"][..., None] * RIM_COLOR[None, None, :]
        body_rgb = body_rgb + rim

        # 4) 写入主体（预乘 alpha = 主遮罩）
        mask = g["mask"]
        sl = out[g["edge_slice"]]
        sl[..., :3] = body_rgb * mask[..., None]
        sl[..., 3] = mask
        return out

    # ---------------- 单条气泡排版 ----------------
    def _layout(self, item: BubbleItem) -> dict:
        key = (item.kind, item.text, item.partial, item.label)
        hit = self._layout_cache.get(key)
        if hit is not None:
            return hit
        if item.kind == "status":
            meta = self._layout_status(item.label or "")
        else:
            meta = self._layout_bubble(item.kind, item.text or "", item.partial)
        meta["key"] = key
        self._layout_cache[key] = meta
        if len(self._layout_cache) > 96:
            self._layout_cache.pop(next(iter(self._layout_cache)))
        return meta

    def _text_layer(self, bw: int, bh: int, draw_fn) -> np.ndarray:
        """在透明图层上绘制文字并返回预乘 alpha 的 float RGBA（形状 bh×bw×4）。"""
        layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(layer))
        arr = np.asarray(layer, dtype=np.float32) * (1.0 / 255.0)
        a = arr[..., 3:4]
        arr[..., :3] *= a
        return arr

    def _layout_bubble(self, kind: str, text: str, partial: bool) -> dict:
        s = self.scale
        style = _STYLES[kind]
        pad_x_css, pad_y_css = _PAD[kind]
        pad_x = int(round(pad_x_css * s))
        pad_y = int(round(pad_y_css * s))
        font_size = max(10, int(round(_FONT_SIZE[kind] * s)))
        line_h = max(1, int(round(_LINE_H[kind] * s)))
        max_w_css = style["max_w"]
        max_text_w = int(round((max_w_css - pad_x_css * 2) * s))
        lines = self._wrap(text, max_text_w, font_size, markdown=(kind == "assistant"))
        max_lines = self._max_lines.get(kind, 1)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            self._ellipsis_last(lines, font_size, max_text_w)

        font = self._font("normal", font_size)
        asc, desc = font.getmetrics()
        line_h = max(line_h, asc + desc)
        text_w = max((lw for lw, _ in lines), default=0.0)
        min_w = int(round((64.0 if kind == "user" else 72.0) * s))
        bw = max(min_w, int(math.ceil(text_w)) + pad_x * 2)
        bh = len(lines) * line_h + pad_y * 2
        radius = min(int(round(BUBBLE_RADIUS * s)), bh // 2)
        radii = (radius, radius, radius, radius)

        off = max(0, (line_h - (asc + desc)) // 2)
        text_color = style["text"]
        last_x = float(pad_x)

        def draw(d: ImageDraw.ImageDraw) -> None:
            nonlocal last_x
            for i, (_, runs) in enumerate(lines):
                x = float(pad_x)
                base = pad_y + i * line_h + off + asc
                for rtext, rstyle in runs:
                    if not rtext:
                        continue
                    f = self._font(rstyle, font_size)
                    col = _CODE_COLOR if rstyle == "code" else text_color
                    d.text((x, base), rtext, font=f, fill=col + (255,), anchor="ls")
                    x += f.getlength(rtext)
                last_x = x

        text_np = self._text_layer(bw, bh, draw)

        caret = None
        if kind == "user" and partial:
            cw = max(2, int(round(1.8 * s)))
            ch = int(round(16.0 * s))
            cx = int(round(last_x + 2.0 * s))
            cy = pad_y + (len(lines) - 1) * line_h + max(0, (line_h - ch) // 2)
            caret = (cx, cy, cw, ch)
        return {"kind": kind, "bw": bw, "bh": bh, "radii": radii,
                "pad": self._pad_shadow, "text_np": text_np,
                "caret": caret, "dots": None}

    def _layout_status(self, label: str) -> dict:
        """思考 / 操作状态胶囊：三颗呼吸圆点 + 状态文字（尺寸同灵动岛紧凑胶囊）。"""
        s = self.scale
        style = _STYLES["status"]
        pad_x = int(round(_PAD["status"][0] * s))
        pad_y = int(round(_PAD["status"][1] * s))
        font_size = max(10, int(round(_FONT_SIZE["status"] * s)))
        line_h = max(1, int(round(_LINE_H["status"] * s)))
        dot_r = _DOT_R * s
        dot_step = dot_r * 2 + _DOT_GAP * s
        dots_w = dot_r * 2 + dot_step * 2
        label_gap = _DOT_LABEL_GAP * s
        font = self._font("normal", font_size)
        asc, desc = font.getmetrics()
        line_h = max(line_h, asc + desc)
        label = (label or "").strip()
        max_text_w = int(round((style["max_w"] - 2 * _PAD["status"][0] - 120.0) * s))
        if label and font.getlength(label) > max_text_w:
            while len(label) > 1 and font.getlength(label + "…") > max_text_w:
                label = label[:-1]
            label = label + "…"
        text_w = font.getlength(label) if label else 0.0
        bw = int(math.ceil(pad_x * 2 + dots_w + (label_gap + text_w if label else 0.0)))
        bh = pad_y * 2 + line_h
        radius = bh / 2.0
        radii = (radius, radius, radius, radius)

        def draw(d: ImageDraw.ImageDraw) -> None:
            if label:
                base = pad_y + max(0, (line_h - (asc + desc)) // 2) + asc
                d.text((pad_x + dots_w + label_gap, base), label, font=font,
                       fill=style["text"] + (255,), anchor="ls")

        text_np = self._text_layer(bw, bh, draw)
        dots = (pad_x + dot_r, bh / 2.0, dot_r, dot_step)
        return {"kind": "status", "bw": bw, "bh": bh, "radii": radii,
                "pad": self._pad_shadow, "text_np": text_np,
                "caret": None, "dots": dots}

    def _src_patch(self, layout: dict, backdrop: np.ndarray | None,
                   origin: tuple[int, int], x: int, y: int) -> np.ndarray | None:
        """截取气泡外扩区域背后的桌面截图，返回 float RGB；无截图返回 None。"""
        if backdrop is None:
            return None
        pad = layout["pad"]
        w2 = layout["bw"] + 2 * pad
        h2 = layout["bh"] + 2 * pad
        bh, bw = backdrop.shape[:2]
        ix = np.clip(origin[0] + x - pad + np.arange(w2), 0, bw - 1)
        iy = np.clip(origin[1] + y - pad + np.arange(h2), 0, bh - 1)
        patch = backdrop[np.ix_(iy, ix)]
        return patch.astype(np.float32) * (1.0 / 255.0)

    def _render_item(self, layout: dict, backdrop: np.ndarray | None,
                     origin: tuple[int, int], x: int, y: int) -> np.ndarray:
        """按当前位置生成整块气泡图像：优先用真实桌面截图做 Snell 折射玻璃。"""
        src = self._src_patch(layout, backdrop, origin, x, y)
        if src is None:
            flat = self._flat_cache.get(layout["key"])
            if flat is not None:
                return flat
            w2 = layout["bw"] + 2 * layout["pad"]
            h2 = layout["bh"] + 2 * layout["pad"]
            img = self._chrome(layout, self._env_patch(w2, h2))
            self._apply_text(img, layout)
            self._flat_cache[layout["key"]] = img
            if len(self._flat_cache) > 32:
                self._flat_cache.pop(next(iter(self._flat_cache)))
            return img
        img = self._chrome(layout, src)
        self._apply_text(img, layout)
        return img

    def _apply_text(self, img: np.ndarray, layout: dict) -> None:
        tn = layout["text_np"]
        if tn is None:
            return
        pad = layout["pad"]
        bw, bh = layout["bw"], layout["bh"]
        dst = img[pad:pad + bh, pad:pad + bw]
        ta = tn[..., 3:4]
        dst[..., :3] = tn[..., :3] + dst[..., :3] * (1.0 - ta)
        dst[..., 3:4] = ta + dst[..., 3:4] * (1.0 - ta)

    # ---------------- 合成 ----------------
    def _over(self, canvas: np.ndarray, img: np.ndarray, x: int, y: int,
              alpha: float = 1.0) -> None:
        if alpha <= 0.001:
            return
        h, w = img.shape[:2]
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.W, x + w)
        y1 = min(self.H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        src = img[y0 - y:y1 - y, x0 - x:x1 - x]
        dst = canvas[y0:y1, x0:x1]
        if alpha >= 0.999:
            sa = src[..., 3:4]
            dst[..., :3] = src[..., :3] + dst[..., :3] * (1.0 - sa)
            dst[..., 3:4] = sa + dst[..., 3:4] * (1.0 - sa)
        else:
            sa = src[..., 3:4] * alpha
            dst[..., :3] = src[..., :3] * alpha + dst[..., :3] * (1.0 - sa)
            dst[..., 3:4] = sa + dst[..., 3:4] * (1.0 - sa)

    def _draw_caret(self, canvas: np.ndarray, x: int, y: int,
                    cw: int, ch: int, alpha: float) -> None:
        x0 = max(0, x)
        x1 = min(self.W, x + cw)
        y0 = max(0, y)
        y1 = min(self.H, y + ch)
        if x1 <= x0 or y1 <= y0 or alpha <= 0.001:
            return
        a = np.float32(alpha)
        dst = canvas[y0:y1, x0:x1]
        dst[..., :3] = a + dst[..., :3] * (1.0 - a)
        dst[..., 3] = a + dst[..., 3] * (1.0 - a)

    def _draw_dots(self, canvas: np.ndarray, bx: int, by: int,
                   dots: tuple[float, float, float, float], now: float) -> None:
        cx0, cy, r, step = dots
        rgb = np.array(_DOT_COLOR, dtype=np.float32)
        for i in range(3):
            v = 0.5 + 0.5 * math.sin(now * 5.0 - i * 0.85)
            alpha = 0.30 + 0.70 * v
            oy = -1.6 * self.scale * v
            cx = bx + cx0 + i * step
            cyy = by + cy + oy
            x0 = max(0, int(math.floor(cx - r - 1)))
            x1 = min(self.W, int(math.ceil(cx + r + 1)))
            y0 = max(0, int(math.floor(cyy - r - 1)))
            y1 = min(self.H, int(math.ceil(cyy + r + 1)))
            if x1 <= x0 or y1 <= y0:
                continue
            xs = np.arange(x0, x1, dtype=np.float32) + 0.5
            ys = np.arange(y0, y1, dtype=np.float32) + 0.5
            dist = np.sqrt((xs[None, :] - cx) ** 2 + (ys[:, None] - cyy) ** 2)
            a = (np.clip(r + 0.5 - dist, 0.0, 1.0) * alpha).astype(np.float32)
            dst = canvas[y0:y1, x0:x1]
            dst[..., :3] = rgb[None, None, :] * a[..., None] + dst[..., :3] * (1.0 - a[..., None])
            dst[..., 3] = a + dst[..., 3] * (1.0 - a)

    def compose(self, items: list[BubbleItem], now: float,
                backdrop: np.ndarray | None = None,
                origin: tuple[int, int] = (0, 0)) -> np.ndarray:
        """渲染一帧：同一时刻只有一颗气泡（正在淡出的旧内容 + 当前内容）。

        backdrop 为灵动岛窗口区域的实时屏幕截图（uint8 RGB，窗口物理像素坐标），
        origin 为气泡画布左上角在窗口中的物理像素位置；缺失时用程序化深蓝环境折射。
        """
        canvas = np.zeros((self.H, self.W, 4), dtype=np.float32)
        ghost = None
        active = None
        for it in items:
            if it.ghost_until > 0:
                if now < it.ghost_until:
                    ghost = it
            else:
                active = it

        # 1) 旧内容：在同一个位置快速淡出并微微上飘
        if ghost is not None:
            meta = self._layout(ghost)
            alpha = max(0.0, min(1.0, (ghost.ghost_until - now) / GHOST_TIME))
            fade = alpha * alpha
            dy = -int(round((1.0 - fade) * 6.0 * self.scale))
            x = (self.W - meta["bw"]) // 2
            y = self._y_start + dy
            img = self._render_item(meta, backdrop, origin, x, y)
            self._over(canvas, img, x - meta["pad"], y - meta["pad"], fade)

        # 2) 当前内容：从胶囊方向滑出淡入；回复/提示停留后自动淡出
        if active is not None:
            alpha = 1.0
            if active.done_at > 0:
                hold = NOTICE_HOLD if active.kind == "notice" else DONE_HOLD
                t = now - active.done_at
                if t >= hold + DONE_FADE:
                    alpha = 0.0
                elif t > hold:
                    alpha = max(0.0, 1.0 - (t - hold) / DONE_FADE)
            if alpha > 0.001:
                meta = self._layout(active)
                age = now - active.born
                p = 1.0 if age >= FADE_IN else max(0.0, age / FADE_IN)
                ease = 1.0 - (1.0 - p) ** 3
                dy = -int(round((1.0 - ease) * 8.0 * self.scale))
                if alpha < 1.0:
                    dy -= int(round((1.0 - alpha) * 7.0 * self.scale))
                x = (self.W - meta["bw"]) // 2
                y = self._y_start + dy
                img = self._render_item(meta, backdrop, origin, x, y)
                a = ease * alpha
                self._over(canvas, img, x - meta["pad"], y - meta["pad"], a)
                caret = meta.get("caret")
                if caret is not None and active.partial:
                    cx, cy, cw, ch = caret
                    blink = 0.35 + 0.65 * (0.5 + 0.5 * math.cos(now * 4.6))
                    self._draw_caret(canvas, x + cx, y + cy, cw, ch, blink * a)
                dots = meta.get("dots")
                if dots is not None:
                    self._draw_dots(canvas, x, y, dots, now)
        return self._to_bgra(canvas)

    def _to_bgra(self, canvas: np.ndarray) -> np.ndarray:
        arr = canvas * 255.0
        np.clip(arr, 0.0, 255.0, out=arr)
        arr = arr + 0.5
        out = np.empty((self.H, self.W, 4), dtype=np.uint8)
        out[..., 0] = arr[..., 2].astype(np.uint8)
        out[..., 1] = arr[..., 1].astype(np.uint8)
        out[..., 2] = arr[..., 0].astype(np.uint8)
        out[..., 3] = arr[..., 3].astype(np.uint8)
        return out


class IslandChatModel:
    """单气泡对话模型：同一颗气泡依次承载 用户输入 → 思考 → 模型回复 → 自动淡出。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._active: BubbleItem | None = None
        self._ghost: BubbleItem | None = None
        self._assist_id = ""
        self._visible = False
        self._rev = 0
        self._wake: threading.Event | None = None

    def bind_wake(self, wake: threading.Event) -> None:
        """绑定灵动岛渲染线程的唤醒事件。"""
        self._wake = wake

    def _notify(self) -> None:
        wake = self._wake
        if wake is not None:
            wake.set()

    # ---------------- 状态读取 ----------------
    def visible(self) -> bool:
        with self._lock:
            return self._visible

    def state(self) -> tuple[bool, int, list[BubbleItem]]:
        """返回 (是否可见, 版本号, 气泡快照)，供渲染线程逐帧读取。"""
        with self._lock:
            items: list[BubbleItem] = []
            if self._ghost is not None:
                g = self._ghost
                items.append(BubbleItem(g.kind, g.text, g.partial, g.born, g.label,
                                        ghost_until=g.ghost_until))
            if self._active is not None:
                a = self._active
                items.append(BubbleItem(a.kind, a.text, a.partial, a.born, a.label,
                                        done_at=a.done_at))
            return self._visible, self._rev, items

    def clear(self) -> None:
        with self._lock:
            self._active = None
            self._ghost = None
            self._assist_id = ""
            self._rev += 1
        self._notify()

    # ---------------- 显隐 ----------------
    def show(self) -> None:
        with self._lock:
            if self._visible:
                return
            self._visible = True
            self._rev += 1
        self._notify()

    def hide(self) -> None:
        with self._lock:
            if not self._visible:
                return
            self._visible = False
            self._rev += 1
        self._notify()

    # ---------------- 事件模型 ----------------
    def _ghost_active(self, now: float) -> None:
        """把当前气泡转成短暂淡出的旧内容（在同一位置让位给新内容）。"""
        if self._active is not None:
            old = self._active
            self._ghost = BubbleItem(old.kind, old.text, old.partial, old.born, old.label,
                                     ghost_until=now + GHOST_TIME)
            self._active = None

    def _apply_delta(self, msg_id: str, text: str, now: float) -> None:
        if not text:
            return
        key = msg_id or "stream"
        if self._active is None or (self._active.kind == "assistant" and self._assist_id != key):
            if self._active is not None and self._active.kind in ("user", "assistant"):
                self._ghost_active(now)
            elif self._active is not None and self._active.kind != "status":
                self._ghost_active(now)
            self._assist_id = key
            self._active = BubbleItem("assistant", text="", born=now)
        elif self._active.kind == "status":
            # 思考胶囊直接演变为回复，不额外淡出
            self._assist_id = key
            self._active = BubbleItem("assistant", text="", born=now)
        elif self._active.kind != "assistant":
            self._ghost_active(now)
            self._assist_id = key
            self._active = BubbleItem("assistant", text="", born=now)
        self._active.text += text
        self._active.done_at = 0.0

    def on_event(self, payload: dict) -> None:
        if not isinstance(payload, dict):
            return
        typ = payload.get("type")
        now = time.perf_counter()
        with self._lock:
            if typ == "island_state":
                state = payload.get("state") or "idle"
                if state == "listening":
                    # 新一轮说话：丢弃未完成的输入，旧对话气泡快速淡出
                    if self._active is not None:
                        if self._active.kind == "user" and self._active.partial:
                            self._active = None
                        else:
                            self._ghost_active(now)
                    self._assist_id = ""
                elif state == "idle":
                    if self._active is not None:
                        if self._active.kind == "user" and self._active.partial:
                            self._active = None
                        elif self._active.kind == "status":
                            self._ghost_active(now)
            elif typ == "island_chat_delta":
                self._apply_delta(str(payload.get("id") or ""), str(payload.get("text") or ""), now)
            elif typ == "island_chat":
                self._apply_phase(payload, now)
            self._rev += 1
        self._notify()

    def _apply_phase(self, payload: dict, now: float) -> None:
        phase = payload.get("phase")
        text = str(payload.get("text") or "")
        if phase == "clear":
            self._active = None
            self._ghost = None
            self._assist_id = ""
        elif phase == "partial":
            if text:
                if self._active is not None and self._active.kind == "user" and self._active.partial:
                    self._active.text = text
                else:
                    if self._active is not None:
                        self._ghost_active(now)
                    self._active = BubbleItem("user", text=text, partial=True, born=now)
        elif phase == "user":
            if self._active is not None and self._active.kind == "user":
                self._active.text = text
                self._active.partial = False
            else:
                if self._active is not None:
                    self._ghost_active(now)
                self._active = BubbleItem("user", text=text, born=now)
        elif phase in ("thinking", "status"):
            if self._active is not None and self._active.kind == "status":
                self._active.label = text
            else:
                if self._active is not None:
                    self._ghost_active(now)
                self._active = BubbleItem("status", born=now, label=text)
                self._assist_id = ""
        elif phase == "assistant":
            msg_id = str(payload.get("id") or "")
            if (self._active is not None and self._active.kind == "assistant"
                    and self._assist_id == msg_id):
                self._active.text = text
            else:
                if self._active is not None and self._active.kind != "status":
                    self._ghost_active(now)
                self._assist_id = msg_id
                self._active = BubbleItem("assistant", text=text, born=now)
            self._active.done_at = 0.0
        elif phase == "notice":
            if self._active is not None and self._active.kind != "notice":
                self._ghost_active(now)
            self._active = BubbleItem("notice", text=text, born=now, done_at=now)
        elif phase == "done":
            if self._active is not None:
                if self._active.kind == "status":
                    self._ghost_active(now)
                else:
                    if self._active.kind == "user" and self._active.partial:
                        self._active.partial = False
                    self._active.done_at = now

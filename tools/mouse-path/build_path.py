"""根据鼠标绘制的线头轨迹，生成平滑的入场 + 向下拐弯 + 正圆路径，并导出给 Remotion。"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC_JSON = os.path.join(HERE, "head-path.json")
OUT_TS = os.path.join(ROOT, "build", "remotion", "src", "promo", "scenes", "line-head-path.ts")
DEBUG_PNG = os.path.join(HERE, "overlay.png")

# ---- 目标几何参数：左侧均匀入场 → 向下拐弯 → 绕大圆一整圈 ----
CX, CY = 960.0, 548.0
R = 233.3  # 在 175 的基础上再扩大 1/3
ENTRY_Y = 540.0
X_START = 16.5
BEND_X = 600.0  # 水平段开始向下拐弯的位置
THETA_E = math.radians(150.0)  # 进入圆的切入角（屏幕坐标，y 向下）
BEZ_A = 110.0  # 贝塞尔起点控制柄长度（水平）
BEZ_B = 95.0  # 贝塞尔终点控制柄长度（沿圆切线）
DS = 2.0

# ---- 节奏：入场匀速，随后拐弯成圆阶段逐渐加速 ----
LOCK_FRAME = 48  # 成圆锁定帧（15.6s 拍点）
ENTRY_FRAMES = 16  # 入场水平段匀速时长
VEL_POW = 2  # 加速曲线：v(u)=v0+(v1-v0)*u^VEL_POW


def cubic(p0, p1, p2, p3, t):
    mt = 1 - t
    a = mt * mt * mt
    b = 3 * mt * mt * t
    c = 3 * mt * t * t
    d = t * t * t
    return (
        a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
        a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1],
    )


def build_clean_path():
    """从 s=0（屏幕左侧入场点）开始的等弧长采样点列表，以及拐弯起点弧长。"""
    ex = CX + R * math.cos(THETA_E)
    ey = CY + R * math.sin(THETA_E)
    tx, ty = math.sin(THETA_E), -math.cos(THETA_E)  # 运动方向单位切向量

    p0 = (BEND_X, ENTRY_Y)
    p1 = (BEND_X + BEZ_A, ENTRY_Y)
    p2 = (ex - BEZ_B * tx, ey - BEZ_B * ty)
    p3 = (ex, ey)

    pts = []
    x = X_START
    while x < BEND_X:
        pts.append((x, ENTRY_Y))
        x += DS
    pts.append(p0)

    bez = [cubic(p0, p1, p2, p3, i / 1200.0) for i in range(1, 1201)]
    pts.extend(bez)

    arc_len = 2 * math.pi * R
    n_arc = int(round(arc_len / DS))
    for i in range(1, n_arc + 1):
        th = THETA_E - 2 * math.pi * (i / n_arc)
        pts.append((CX + R * math.cos(th), CY + R * math.sin(th)))

    # 按弧长均匀重采样
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    total = cum[-1]
    n = int(round(total / DS))
    out = []
    j = 0
    for k in range(n + 1):
        target = total * k / n
        while j < len(cum) - 2 and cum[j + 1] < target:
            j += 1
        seg = cum[j + 1] - cum[j]
        u = 0.0 if seg <= 1e-9 else (target - cum[j]) / seg
        out.append((pts[j][0] + (pts[j + 1][0] - pts[j][0]) * u,
                    pts[j][1] + (pts[j + 1][1] - pts[j][1]) * u))
    bend_s = BEND_X - X_START
    return out, total, (ex, ey), p1, p2, bend_s


def main():
    clean, s_end, entry, p1, p2, bend_s = build_clean_path()
    line_len = 2 * math.pi * R
    print("clean: len=%.1f circle_len=%.1f bend_s=%.1f entry=(%.1f,%.1f) p1=(%.1f,%.1f) p2=(%.1f,%.1f)" % (
        s_end, line_len, bend_s, entry[0], entry[1], p1[0], p1[1], p2[0], p2[1]))

    # 节奏表：入场 0..ENTRY_FRAMES 匀速（速度 v0），之后 D 段以 v(u)=v0+(v1-v0)u^p 加速到 LOCK_FRAME
    n_frames = LOCK_FRAME - ENTRY_FRAMES
    v0 = bend_s / ENTRY_FRAMES
    D = s_end - bend_s
    avg = D / n_frames
    # 距离 = n*(v0 + (v1-v0)/(VEL_POW+1))  -> 解 v1
    v1 = v0 + (avg - v0) * (VEL_POW + 1)
    print("speed: v0=%.1f px/f, v1=%.1f px/f, avg=%.1f px/f" % (v0, v1, avg))

    head_s = []
    for f in range(LOCK_FRAME + 1):
        if f <= ENTRY_FRAMES:
            s = v0 * f
        else:
            u = (f - ENTRY_FRAMES) / n_frames
            r = v1 / v0
            p = (u + (r - 1) * (u ** (VEL_POW + 1)) / (VEL_POW + 1)) / (1 + (r - 1) / (VEL_POW + 1))
            s = bend_s + D * p
        head_s.append(round(min(s, s_end), 2))

    # 入场左侧画外延长段（长度 = 线段总长）
    n_ext = int(round(line_len / DS))
    ext = [(clean[0][0] - (n_ext - i) * DS, clean[0][1]) for i in range(n_ext)]
    full = ext + clean
    s_min = -line_len
    print("full points=%d s_range=[%.1f, %.1f]" % (len(full), s_min, s_end))

    flat = []
    for x, y in full:
        flat.append("%.2f" % x)
        flat.append("%.2f" % y)
    lines = []
    lines.append("/* 由 tools/mouse-path/build_path.py 生成（根据手绘轨迹整理出的线头路径与节奏，勿手改）。 */")
    lines.append("export const PATH_S_MIN = %s;" % ("%.2f" % s_min))
    lines.append("export const PATH_DS = %s;" % ("%.2f" % DS))
    lines.append("export const LINE_LEN = %s;" % ("%.2f" % line_len))
    lines.append("export const LOCK_FRAME = %d;" % LOCK_FRAME)
    lines.append("export const CIRCLE_CX = %s;" % ("%.2f" % CX))
    lines.append("export const CIRCLE_CY = %s;" % ("%.2f" % CY))
    lines.append("export const CIRCLE_R = %s;" % ("%.2f" % R))
    lines.append("export const HEAD_S: number[] = [%s];" % ", ".join(str(v) for v in head_s))
    lines.append("export const PATH_PTS: number[] = [")
    for i in range(0, len(flat), 20):
        lines.append("  " + ", ".join(flat[i:i + 20]) + ",")
    lines.append("];")
    with open(OUT_TS, "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines) + "\n")
    print("wrote", OUT_TS)

    # 调试图：叠加手绘轨迹与生成路径
    try:
        from PIL import Image, ImageDraw
        data = json.load(open(SRC_JSON, encoding="utf-8"))
        raw = data["strokes"][0]["points"]
        im = Image.new("RGB", (1920, 1080), "white")
        dr = ImageDraw.Draw(im)
        dr.ellipse((CX - R, CY - R, CX + R, CY + R), outline=(220, 228, 245), width=2)
        dr.line([(p[0], p[1]) for p in raw], fill=(165, 165, 165), width=3)
        dr.line(clean, fill=(37, 99, 235), width=3)
        dr.line(full, fill=(210, 140, 210), width=2)
        im = im.resize((1100, 620))
        im.save(DEBUG_PNG)
        print("debug overlay saved", DEBUG_PNG)
    except Exception as exc:  # noqa: BLE001
        print("skip overlay:", exc)


if __name__ == "__main__":
    main()

"""采样参考帧文字的渐变颜色（沿水平方向分位取中位色）。"""
import cv2
import numpy as np

cap = cv2.VideoCapture("ref/ref.mp4")


def get(i):
    cap.set(cv2.CAP_PROP_POS_FRAMES, i)
    ok, f = cap.read()
    return f


def probe(fi, x0, x1, y0, y1, label, dark=False, n=5):
    f = get(fi)
    reg = f[y0:y1, x0:x1]
    b, g, r = [reg[:, :, k].astype(int) for k in range(3)]
    lum = (r + g + b) // 3
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    if dark:
        m = lum < 150
    else:
        m = (lum < 215) & (sat > 22) | (lum < 120)
    xs = np.where(m.any(axis=0))[0]
    if len(xs) == 0:
        print(label, fi, "no ink")
        return
    xa, xb = xs.min(), xs.max()
    out = []
    for k in range(n):
        c = int(xa + (xb - xa) * k / (n - 1))
        sl = slice(max(0, c - 3), c + 4)
        sel = m[:, sl]
        if sel.sum() > 2:
            rr = int(np.median(r[:, sl][sel]))
            gg = int(np.median(g[:, sl][sel]))
            bb = int(np.median(b[:, sl][sel]))
            out.append(f"#{rr:02x}{gg:02x}{bb:02x}")
    print(f"{label} f{fi} x={x0+xa}..{x0+xb}: " + " ".join(out))


print("== Bard ==")
for fi in [64, 68, 72, 76, 79, 81, 83]:
    probe(fi, 420, 600, 250, 325, "Bard", n=5)
print("== typed Write gradient ==")
for fi in [108, 114, 119, 121]:
    probe(fi, 440, 590, 250, 315, "Write", n=5)
print("== the next chapter ==")
for fi in [324, 330, 336, 342, 348]:
    probe(fi, 355, 670, 258, 305, "next", n=5)
print("== Today big ==")
for fi in [374, 378, 382, 386]:
    probe(fi, 370, 660, 230, 345, "Today", n=5)
print("== Today, Bard is becoming ==")
for fi in [397, 405, 412]:
    probe(fi, 280, 745, 260, 312, "line", dark=True, n=8)
print("== cloud words f225 (sample individual boxes) ==")
for (x0, x1, y0, y1, lab) in [(50, 175, 250, 300, "left ideas"), (400, 625, 160, 215, "top Brainstorm"), (670, 770, 200, 245, "right ideas"), (435, 585, 320, 385, "center ideas"), (690, 925, 335, 400, "right Brainstorm"), (370, 540, 490, 540, "bottom word")]:
    probe(225, x0, x1, y0, y1, lab, n=4)

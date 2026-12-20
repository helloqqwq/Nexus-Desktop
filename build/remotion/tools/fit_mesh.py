"""拟合浅色动态网格背景的生成式模型参数（少量全局参数，非逐帧像素数据）。

模型:
  color(x,y,t) = base + gx*X + gy*Y + Σ_k amp_k * exp(-0.5*((X-cx_k(t))/sx_k)^2 -0.5*((Y-cy_k(t))/sy_k)^2)
  cx_k(t) = cx0 + ax*sin(wx*t + px), cy_k(t) = cy0 + ay*sin(wx*t + py)

坐标 X,Y ∈ [-1,1]；输出 src/gemini/meshparams.ts
"""
import json
import os
import sys

import cv2
import numpy as np
from scipy.optimize import least_squares

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K = int(sys.argv[1]) if len(sys.argv) > 1 else 5

cap = cv2.VideoCapture(os.path.join(ROOT, "ref", "ref.mp4"))
frames = []
while True:
    ok, f = cap.read()
    if not ok:
        break
    frames.append(f)
cap.release()
print("frames", len(frames))

GX, GY = 21, 12
xs = np.linspace(0, 1023, GX)
ys = np.linspace(0, 575, GY)
Xn, Yn = np.meshgrid(xs / 1023 * 2 - 1, ys / 575 * 2 - 1)
# 采样帧（覆盖 S1 全段，包含缓慢运动）
frame_ids = list(range(0, 353, 8))
X_list, Y_list, T_list, C_list = [], [], [], []
for fi in frame_ids:
    f = frames[fi]
    b, g, r = [f[:, :, k].astype(np.float32) for k in range(3)]
    lum = (r + g + b) / 3
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    bad = ((lum < 214) | (sat > 28)).astype(np.uint8)
    bad = cv2.dilate(bad, np.ones((21, 21), np.uint8)).astype(bool)
    for iy, y in enumerate(ys):
        yy = int(round(y))
        for ix, x in enumerate(xs):
            xx = int(round(x))
            if not bad[yy, xx]:
                X_list.append(Xn[iy, ix])
                Y_list.append(Yn[iy, ix])
                T_list.append(fi / 30.0)
                C_list.append([r[yy, xx], g[yy, xx], b[yy, xx]])
X = np.array(X_list)
Y = np.array(Y_list)
T = np.array(T_list)
C = np.array(C_list)
print("samples", len(X))

# 参数布局: base(3), gx(3), gy(3), 每个 blob: amp(3), cx0,cy0, ax,ay, wx, px,py, sx,sy  (共 12)
NB = K
N_BASE = 9
PER = 12
# 初始参数
p0 = np.zeros(N_BASE + NB * PER)
p0[0:3] = [243, 242, 248]  # base RGB
# 初始 blob 猜测: 淡蓝、淡粉、淡紫、白、淡桃
init_colors = [
    [-9, -7, 1],    # periwinkle
    [2, -9, -6],    # pink
    [-5, -4, 3],    # lavender
    [4, 4, 3],      # white
    [2, -3, -2],    # peach
    [-8, -5, 4],    # blue
]
init_centers = [
    (-0.45, -0.35), (0.55, 0.35), (0.35, -0.45), (-0.35, 0.45), (0.75, -0.25), (-0.8, 0.2),
]
rng = np.random.default_rng(7)
for k in range(NB):
    o = N_BASE + k * PER
    c = init_colors[k % len(init_colors)]
    p0[o:o + 3] = c
    p0[o + 3] = init_centers[k % len(init_centers)][0]
    p0[o + 4] = init_centers[k % len(init_centers)][1]
    p0[o + 5] = 0.22
    p0[o + 6] = 0.22
    p0[o + 7] = 1.0 + 0.35 * k
    p0[o + 8] = rng.uniform(0, 6.28)
    p0[o + 9] = rng.uniform(0, 6.28)
    p0[o + 10] = 0.55
    p0[o + 11] = 0.45


def model(p):
    base = p[0:3]
    gx = p[3:6]
    gy = p[6:9]
    out = base[None, :] + X[:, None] * gx[None, :] + Y[:, None] * gy[None, :]
    for k in range(NB):
        o = N_BASE + k * PER
        amp = p[o:o + 3]
        cx0, cy0, ax, ay, wx, px, py, sx, sy = p[o + 3:o + 12]
        cx = cx0 + ax * np.sin(wx * T + px)
        cy = cy0 + ay * np.sin(wx * T + py)
        d = ((X - cx) / sx) ** 2 + ((Y - cy) / sy) ** 2
        gmask = np.exp(-0.5 * d)
        out += gmask[:, None] * amp[None, :]
    return out


def resid(p):
    return (model(p) - C).ravel()


lo = np.full(len(p0), -np.inf)
hi = np.full(len(p0), np.inf)
for k in range(NB):
    o = N_BASE + k * PER
    hi[o:o + 3] = 20.0
    lo[o:o + 3] = -20.0
    hi[o + 3:o + 5] = 1.1
    lo[o + 3:o + 5] = -1.1
    hi[o + 5:o + 7] = 0.6
    lo[o + 5:o + 7] = 0.0
    hi[o + 7] = 3.5
    lo[o + 7] = 0.2
    hi[o + 10] = 1.5
    lo[o + 10] = 0.2
    hi[o + 11] = 1.3
    lo[o + 11] = 0.15

res = least_squares(resid, p0, bounds=(lo, hi), max_nfev=400, verbose=1, x_scale="jac")
p = res.x
err = np.abs(resid(p))
print("abs err mean", err.mean(), "p95", np.percentile(err, 95), "p99", np.percentile(err, 99), "max", err.max())

# 转换为 TS 常量
blobs = []
for k in range(NB):
    o = N_BASE + k * PER
    blobs.append({
        "amp": [round(float(v), 3) for v in p[o:o + 3]],
        "cx": round(float(p[o + 3]), 4), "cy": round(float(p[o + 4]), 4),
        "ax": round(float(p[o + 5]), 4), "ay": round(float(p[o + 6]), 4),
        "w": round(float(p[o + 7]), 4),
        "px": round(float(p[o + 8]), 4), "py": round(float(p[o + 9]), 4),
        "sx": round(float(p[o + 10]), 4), "sy": round(float(p[o + 11]), 4),
    })
ts = "// 生成式动态网格背景的全局参数（%d 个漂移色斑 + 线性基底），实现见 meshbg.tsx\nexport const MESH_BASE = %s;\nexport const MESH_GX = %s;\nexport const MESH_GY = %s;\nexport const MESH_BLOBS = %s;\n" % (NB,
    json.dumps([round(float(v), 3) for v in p[0:3]]),
    json.dumps([round(float(v), 3) for v in p[3:6]]),
    json.dumps([round(float(v), 3) for v in p[6:9]]),
    json.dumps(blobs, indent=2),
)
outp = os.path.join(ROOT, "src", "gemini", "meshparams.ts")
with open(outp, "w") as fp:
    fp.write(ts)
print("wrote", outp)

"""逐帧像素一致率检查：参考片 vs 复刻成片。

用法:
  python tools/pixelcheck.py                 # 汇总报告
  python tools/pixelcheck.py --list 40       # 额外列出最差帧
  python tools/pixelcheck.py --sheet 2 5 9   # 导出指定秒数的对比图到 out/pc/
"""
from __future__ import annotations

import argparse
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "ref", "ref.mp4")
CUR = os.path.join(ROOT, "out", "gemini-launch-replica.mp4")
OUT_DIR = os.path.join(ROOT, "out", "pc")

# 用户指定不纳入像素一致率检查的区间（真实界面模仿段），单位秒
EXCLUDED = [
    (17.0, 20.0),
    (25.0, 27.0),
    (30.0, 35.0),
    (36.0, 45.0),
    (50.0, 55.0),
    (57.0, 58.0),
    (60.0, 61.0),
]

# 逐像素一致判定阈值：单通道绝对差 <= TOL 视为一致
TOL = 16


def is_excluded(t: float, pad: float = 0.0) -> bool:
    for a, b in EXCLUDED:
        if a - pad <= t < b + pad:
            return True
    return False


def read_all(path: str):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    return frames, fps


def match_ratio(a: np.ndarray, b: np.ndarray, tol: int = TOL) -> float:
    d = cv2.absdiff(a, b).max(axis=2)
    return float((d <= tol).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", type=int, default=25, help="列出最差帧数量")
    ap.add_argument("--tol", type=int, default=TOL)
    ap.add_argument("--sheet", type=float, nargs="*", default=None)
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    ref, fps_r = read_all(REF)
    cur, fps_c = read_all(CUR)
    print(f"ref: {len(ref)} frames @ {fps_r:.3f}fps | cur: {len(cur)} frames @ {fps_c:.3f}fps")
    n = min(len(ref), len(cur))
    fps = fps_c or 30.0

    ratios = np.zeros(n, dtype=np.float64)
    for i in range(n):
        ratios[i] = match_ratio(ref[i], cur[i], args.tol)

    # 逐秒聚合（仅未排除区间计入）
    print("\n== 逐秒一致率（* 标记排除区间）==")
    sec_means = []
    for sec in range(int(np.ceil(n / fps))):
        f0, f1 = int(sec * fps), min(int((sec + 1) * fps), n)
        if f0 >= f1:
            break
        m = ratios[f0:f1].mean()
        t = sec + 0.5
        ex = is_excluded(t)
        flag = "*" if ex else " "
        if not ex:
            sec_means.append((sec, m))
        print(f"{flag} {sec:02d}s {m*100:6.2f}%  " + "#" * int(m * 40))

    checked = [(i, ratios[i]) for i in range(n) if not is_excluded((i + 0.0) / fps)]
    overall = float(np.mean([r for _, r in checked]))
    below = [(i, r) for i, r in checked if r < 0.95]
    print(f"\n纳入检查帧数: {len(checked)} / {n}")
    print(f"整体平均像素一致率(容差 {args.tol}/255): {overall*100:.2f}%")
    print(f"低于 95% 的帧数: {len(below)} ({len(below)/max(1,len(checked))*100:.1f}%)")

    print(f"\n== 最差 {args.list} 帧（仅纳入区间）==")
    worst = sorted(checked, key=lambda x: x[1])[: args.list]
    for i, r in worst:
        print(f"  f{i:4d} t={i/fps:6.2f}s  {r*100:6.2f}%")

    # 连续低帧段
    segs = []
    start = None
    for i in range(n):
        bad = (not is_excluded(i / fps)) and ratios[i] < 0.95
        if bad and start is None:
            start = i
        if not bad and start is not None:
            segs.append((start, i - 1))
            start = None
    if start is not None:
        segs.append((start, n - 1))
    segs = [(a, b) for a, b in segs if b - a >= 2]
    print("\n== 连续低于 95% 的区段(>=3帧) ==")
    for a, b in segs:
        print(f"  {a/fps:6.2f}s - {b/fps:6.2f}s  (f{a}-f{b}, {b-a+1}帧)  min={ratios[a:b+1].min()*100:.2f}% mean={ratios[a:b+1].mean()*100:.2f}%")

    if args.sheet is not None:
        for t in args.sheet:
            i = int(round(t * fps))
            i = max(0, min(n - 1, i))
            r = ref[i].copy()
            c = cur[i].copy()
            d = cv2.absdiff(r, c)
            d = cv2.convertScaleAbs(d, alpha=2.5)
            top = np.hstack([r, c])
            bar = np.zeros((40, top.shape[1], 3), dtype=np.uint8)
            bar[:] = (255, 255, 255)
            cv2.putText(bar, f"t={t:.2f}s f={i} ref | cur | diff x2.5  match={match_ratio(ref[i], cur[i])*100:.2f}%", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2, cv2.LINE_AA)
            img = np.vstack([bar, top, np.hstack([d, np.zeros_like(d)])])
            p = os.path.join(OUT_DIR, f"cmp_{t:06.2f}.jpg")
            cv2.imwrite(p, img, [cv2.IMWRITE_JPEG_QUALITY, 88])
            print("sheet ->", p)


if __name__ == "__main__":
    main()

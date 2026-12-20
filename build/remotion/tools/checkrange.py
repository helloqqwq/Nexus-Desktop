"""对比指定帧区间的像素一致率。
用法: python tools/checkrange.py --cur out/tmp.mp4 --start 0 --end 352 [--tol 16] [--details]
cur 文件从 start 帧开始（remotion render --frames=start-end）。
"""
import argparse
import os

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default=os.path.join(ROOT, "ref", "ref.mp4"))
    ap.add_argument("--cur", default=os.path.join(ROOT, "out", "gemini-launch-replica.mp4"))
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=2214)
    ap.add_argument("--cur-start", type=int, default=-1, help="cur 文件第 0 帧对应的全局帧（默认=start）")
    ap.add_argument("--tol", type=int, default=16)
    ap.add_argument("--details", action="store_true")
    args = ap.parse_args()
    cur_start = args.cur_start if args.cur_start >= 0 else args.start

    ref_cap = cv2.VideoCapture(args.ref)
    cur_cap = cv2.VideoCapture(args.cur)
    ratios = []
    for gf in range(args.start, args.end + 1):
        ref_cap.set(cv2.CAP_PROP_POS_FRAMES, gf)
        ok1, rf = ref_cap.read()
        cur_cap.set(cv2.CAP_PROP_POS_FRAMES, gf - cur_start)
        ok2, cf = cur_cap.read()
        if not (ok1 and ok2):
            print("decode end at", gf, ok1, ok2)
            break
        d = cv2.absdiff(rf, cf).max(axis=2)
        ratios.append((gf, float((d <= args.tol).mean())))
    ref_cap.release()
    cur_cap.release()
    rs = np.array([r for _, r in ratios])
    print(f"frames {args.start}-{args.end} n={len(rs)} mean={rs.mean()*100:.2f}% min={rs.min()*100:.2f}% below95={int((rs<0.95).sum())}")
    if args.details:
        # 每秒聚合
        for sec in range(args.start // 30, args.end // 30 + 1):
            vals = [r for gf, r in ratios if gf // 30 == sec]
            if vals:
                print(f"  {sec:02d}s {np.mean(vals)*100:6.2f}% min {np.min(vals)*100:6.2f}%")
        worst = sorted(ratios, key=lambda x: x[1])[:12]
        print("  worst:", " ".join(f"f{gf}:{r*100:.1f}%" for gf, r in worst))


if __name__ == "__main__":
    main()

"""导出参考/成片并排对比图：python tools/cmpframes.py --cur out/s1_test.mp4 --start 0 169 225"""
import argparse
import os

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default=os.path.join(ROOT, "ref", "ref.mp4"))
    ap.add_argument("--cur", required=True)
    ap.add_argument("--cur-start", type=int, default=0)
    ap.add_argument("--tag", default="cmp")
    ap.add_argument("frames", nargs="+", type=int)
    args = ap.parse_args()
    ref_cap = cv2.VideoCapture(args.ref)
    cur_cap = cv2.VideoCapture(args.cur)
    for gf in args.frames:
        ref_cap.set(cv2.CAP_PROP_POS_FRAMES, gf)
        ok1, rf = ref_cap.read()
        cur_cap.set(cv2.CAP_PROP_POS_FRAMES, gf - args.cur_start)
        ok2, cf = cur_cap.read()
        if not (ok1 and ok2):
            print("read fail", gf)
            continue
        d = cv2.absdiff(rf, cf).max(axis=2)
        mr = (d <= 16).mean() * 100
        top = np.hstack([rf, cf])
        vis = np.zeros_like(rf)
        vis[d > 16] = (0, 0, 255)
        vis2 = np.zeros_like(rf)
        vis2[d > 16] = (0, 0, 255)
        vis2[d > 8] = (0, 150, 0)
        bottom = np.hstack([cv2.resize(vis, (1024, 576)), cv2.resize(rf, (1024, 576))])
        sheet = np.vstack([top, bottom])
        out = os.path.join(ROOT, "out", "pc", f"{args.tag}_{gf:04d}.jpg")
        cv2.imwrite(out, sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
        print(f"f{gf} match={mr:.2f}% -> {out}")


if __name__ == "__main__":
    main()

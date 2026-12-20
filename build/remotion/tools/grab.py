"""抓取参考片/成片指定帧，可裁剪放大并叠加坐标网格。
用法: python tools/grab.py --t 2.5 --src ref --zoom 2 --crop 312,188,400,200 --grid 20
"""
import argparse
import os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--t", type=float, required=True)
    ap.add_argument("--src", default="ref", choices=["ref", "cur"])
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--crop", default="", help="x,y,w,h in 1024x576 coords")
    ap.add_argument("--zoom", type=float, default=1.0)
    ap.add_argument("--grid", type=int, default=0, help="grid step in source px")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    path = os.path.join(ROOT, "ref", "ref.mp4") if args.src == "ref" else os.path.join(ROOT, "out", "gemini-launch-replica.mp4")
    cap = cv2.VideoCapture(path)
    idx = int(round(args.t * args.fps))
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, img = cap.read()
    cap.release()
    if not ok:
        raise SystemExit("frame read failed")

    if args.crop:
        x, y, w, h = [int(v) for v in args.crop.split(",")]
        img = img[y:y + h, x:x + w].copy()
        ox, oy = x, y
    else:
        ox, oy = 0, 0
    if args.grid > 0:
        gh, gw = img.shape[:2]
        for gx in range(0, 1024, args.grid):
            lx = gx - ox
            if 0 <= lx < gw:
                cv2.line(img, (lx, 0), (lx, gh - 1), (0, 200, 255) if gx % 100 == 0 else (200, 200, 200), 1)
                if gx % 100 == 0:
                    cv2.putText(img, str(gx), (lx + 2, 10), cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 0, 255), 1)
        for gy in range(0, 576, args.grid):
            ly = gy - oy
            if 0 <= ly < gh:
                cv2.line(img, (0, ly), (gw - 1, ly), (0, 200, 255) if gy % 100 == 0 else (200, 200, 200), 1)
                if gy % 100 == 0:
                    cv2.putText(img, str(gy), (2, ly - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 0, 255), 1)
    if args.zoom != 1.0:
        img = cv2.resize(img, None, fx=args.zoom, fy=args.zoom, interpolation=cv2.INTER_NEAREST)
    out = args.out or os.path.join(ROOT, "out", "pc", f"{args.src}_{args.t:06.2f}.png")
    cv2.imwrite(out, img)
    print(out, img.shape[1], "x", img.shape[0])


if __name__ == "__main__":
    main()

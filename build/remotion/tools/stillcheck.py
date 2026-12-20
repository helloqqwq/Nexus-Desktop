"""对比单帧静帧与参考帧：python tools/stillcheck.py out/pc/s1_48.png 48 [x0,x1,y0,y1]"""
import sys

import cv2
import numpy as np

still = sys.argv[1]
gf = int(sys.argv[2])
cap = cv2.VideoCapture("ref/ref.mp4")
cap.set(cv2.CAP_PROP_POS_FRAMES, gf)
ok, ref = cap.read()
cur = cv2.imread(still)
if cur is None or not ok:
    raise SystemExit("read fail")
if cur.shape[:2] != ref.shape[:2]:
    cur = cv2.resize(cur, (ref.shape[1], ref.shape[0]))
d = cv2.absdiff(ref, cur).max(axis=2)
print(f"frame {gf}: match(<=16)={(d <= 16).mean()*100:.2f}%  <=8={(d <= 8).mean()*100:.2f}%  p50={np.median(d):.0f} p90={np.percentile(d,90):.0f}")

if len(sys.argv) > 3:
    x0, x1, y0, y1 = [int(v) for v in sys.argv[3].split(",")]
else:
    x0, x1, y0, y1 = 0, 1024, 0, 576


def ink_bbox(img, label, light_bg=True):
    reg = img[y0:y1, x0:x1]
    b, g, r = [reg[:, :, k].astype(int) for k in range(3)]
    lum = (r + g + b) // 3
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    m = (lum < 190) | (sat > 42) if light_bg else (lum > 70)
    ys, xs = np.where(m)
    if len(xs) == 0:
        print(f"  {label}: no ink")
        return
    print(f"  {label}: x={x0+xs.min()}..{x0+xs.max()} (w={xs.max()-xs.min()+1}) y={y0+ys.min()}..{y0+ys.max()} (h={ys.max()-ys.min()+1}) n={len(xs)}")


ink_bbox(ref, "REF")
ink_bbox(cur, "CUR")

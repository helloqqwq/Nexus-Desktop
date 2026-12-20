import cv2, os, numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(ROOT, "out", "ref3s")
cap = cv2.VideoCapture(os.path.join(ROOT, "ref", "ref.mp4"))
frames = {}
for i in range(0, 100):
    ok, f = cap.read()
    if not ok:
        break
    frames[i] = f
cap.release()

for i in [0, 12, 20, 23, 24, 25, 26, 27, 28, 30, 32, 34, 36, 38, 40, 42, 44, 46, 48, 52, 56, 59, 60, 61, 62, 63, 64, 66, 70, 76, 82, 84, 85, 86, 87, 88, 90]:
    cv2.imwrite(os.path.join(out, f"ref_{i:03d}.png"), frames[i])

# Crop bbox of non-background pixels for several frames
for i in [0, 12, 23, 26, 30, 36, 40, 48, 56, 59, 61, 66, 76, 85, 88]:
    fr = frames[i].astype(np.float32)
    # background estimate: use blurred large median via corner-ish; compute diff from heavy blur
    bg = cv2.GaussianBlur(fr, (0, 0), 40)
    d = np.abs(fr - bg).max(axis=2)
    mask = d > 14
    ys, xs = np.where(mask)
    if len(xs):
        print(i, 'bbox', xs.min(), ys.min(), xs.max(), ys.max(), 'n', len(xs))
    else:
        print(i, 'empty')

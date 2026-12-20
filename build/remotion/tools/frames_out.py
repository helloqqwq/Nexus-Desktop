"""导出参考片/成片指定帧为 PNG：python tools/frames_out.py 169 225 259"""
import os
import sys

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = "ref" if "--cur" not in sys.argv else "cur"
args = [a for a in sys.argv[1:] if not a.startswith("--")]
path = os.path.join(ROOT, "ref", "ref.mp4") if src == "ref" else os.path.join(ROOT, "out", "gemini-launch-replica.mp4")
cap = cv2.VideoCapture(path)
for a in args:
    i = int(a)
    cap.set(cv2.CAP_PROP_POS_FRAMES, i)
    ok, f = cap.read()
    if ok:
        out = os.path.join(ROOT, "out", "pc", f"{src}_{i}.png")
        cv2.imwrite(out, f)
        print(out)
cap.release()

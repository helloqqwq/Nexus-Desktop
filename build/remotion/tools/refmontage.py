"""从参考片/成片按步长导出带时间戳的联络表，便于精确对齐时间线。"""
import argparse
import os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def grab(path, times, fps=30.0):
    cap = cv2.VideoCapture(path)
    out = []
    for t in times:
        idx = int(round(t * fps))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, f = cap.read()
        if not ok:
            f = np.zeros((576, 1024, 3), np.uint8)
        out.append((t, f))
    cap.release()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "ref", "ref.mp4"))
    ap.add_argument("--tag", default="ref")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=74.0)
    ap.add_argument("--step", type=float, default=0.5)
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--rows", type=int, default=4)
    ap.add_argument("--tw", type=int, default=320)
    args = ap.parse_args()

    times = []
    t = args.start
    while t < args.end - 1e-6:
        times.append(round(t, 3))
        t += args.step
    frames = grab(args.src, times)
    th = int(args.tw * 576 / 1024)
    per = args.cols * args.rows
    os.makedirs(os.path.join(ROOT, "out", "pc"), exist_ok=True)
    for si in range(0, len(frames), per):
        chunk = frames[si:si + per]
        sheet = np.zeros((args.rows * th, args.cols * args.tw, 3), np.uint8)
        for i, (tt, f) in enumerate(chunk):
            r, c = divmod(i, args.cols)
            small = cv2.resize(f, (args.tw, th), interpolation=cv2.INTER_AREA)
            cv2.rectangle(small, (0, 0), (74, 20), (0, 0, 0), -1)
            cv2.putText(small, f"{tt:6.2f}s", (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 255, 80), 1, cv2.LINE_AA)
            sheet[r * th:(r + 1) * th, c * args.tw:(c + 1) * args.tw] = small
        p = os.path.join(ROOT, "out", "pc", f"{args.tag}_{si//per+1:02d}.jpg")
        cv2.imwrite(p, sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
        print("sheet ->", p, f"({chunk[0][0]:.2f}s - {chunk[-1][0]:.2f}s)")


if __name__ == "__main__":
    main()

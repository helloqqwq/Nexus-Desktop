import cv2, os, numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(ROOT, "out", "ref3s")
os.makedirs(out, exist_ok=True)
cap = cv2.VideoCapture(os.path.join(ROOT, "ref", "ref.mp4"))
frames = {}
for i in range(0, 100):
    ok, f = cap.read()
    if not ok:
        break
    frames[i] = f
cap.release()
print("read", len(frames), "size", frames[0].shape)

sel = list(range(0, 96, 3))
tiles = []
for i in sel:
    fr = frames[i].copy()
    fr = cv2.resize(fr, (512, 288))
    cv2.rectangle(fr, (0, 0), (74, 24), (0, 0, 0), -1)
    cv2.putText(fr, str(i), (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 255, 255), 2)
    tiles.append(fr)
while len(tiles) % 4 != 0:
    tiles.append(np.zeros_like(tiles[0]))
for s in range(0, len(tiles), 16):
    chunk = tiles[s:s + 16]
    rows = [np.hstack(chunk[j:j + 4]) for j in range(0, len(chunk), 4)]
    cv2.imwrite(os.path.join(out, f"sheet_{s//16+1}.jpg"), np.vstack(rows))
    print("sheet", s // 16 + 1)

# frame-difference energy to find motion phases
prev = None
for i in range(0, len(frames)):
    if prev is not None:
        d = np.abs(frames[i].astype(np.float32) - prev.astype(np.float32)).mean()
        if i % 1 == 0:
            print(f"{i:3d} diff={d:.2f}")
    prev = frames[i]

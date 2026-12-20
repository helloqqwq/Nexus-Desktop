"""Guest-side millisecond barcode clock overlay used as ground truth for frame age.

Top-left 448x64 borderless topmost window: 7 data bits + 1 even-parity cell.
Each bit cell (56x64 px, white=1 / black=0) shows a 50 ms tick counter modulo 128.
"""
import ctypes
import json
import os
import sys
import time

os.environ["TCL_LIBRARY"] = r"C:\NexusTools\python\tcl\tcl8.6"
os.environ["TK_LIBRARY"] = r"C:\NexusTools\python\tcl\tk8.6"
import tkinter as tk

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

TICK = 0.05
CELL_W = 56
CELL_H = 64
CELLS = 8
W = CELL_W * CELLS
H = CELL_H
STOP_DIR = r"C:\NexusExchange\out\_bench_clock"
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0


def main():
    os.makedirs(STOP_DIR, exist_ok=True)
    stop_file = os.path.join(STOP_DIR, "STOP")
    try:
        os.unlink(stop_file)
    except OSError:
        pass
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.geometry(f"{W}x{H}+0+0")
    canvas = tk.Canvas(root, width=W, height=H, highlightthickness=0,
                       bd=0, bg="black")
    canvas.pack()
    rects = []
    for i in range(CELLS):
        rects.append(canvas.create_rectangle(
            i * CELL_W, 0, (i + 1) * CELL_W, H, width=0, fill="black"))
    canvas.itemconfig(rects[7], fill="white")
    state = {"tick": -1}
    started = time.time()

    def paint(tick):
        for i in range(7):
            canvas.itemconfig(rects[i], fill="white" if (tick >> i) & 1 else "black")
        # cell 7 = even parity: white when popcount(tick) is even
        canvas.itemconfig(rects[7], fill="white" if bin(tick).count("1") % 2 == 0 else "black")

    def loop():
        if time.time() - started > DURATION or os.path.exists(stop_file):
            root.destroy()
            return
        tick = int(time.time() / TICK) % 128
        if tick != state["tick"]:
            state["tick"] = tick
            paint(tick)
        root.after(8, loop)

    root.update_idletasks()
    root.update()
    loop()
    with open(os.path.join(STOP_DIR, "status.json"), "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "started": started, "w": W, "h": H}, f)
    try:
        root.mainloop()
    except Exception:
        pass


if __name__ == "__main__":
    import traceback
    try:
        main()
    except Exception:
        try:
            os.makedirs(r"C:\NexusExchange\work\_bench_shot", exist_ok=True)
            with open(r"C:\NexusExchange\work\_bench_shot\clockwin.log", "a", encoding="utf-8") as f:
                f.write(time.strftime("%H:%M:%S ") + traceback.format_exc() + "\n")
        except Exception:
            pass

"""Guest-side continuous screen capture -> latest JPEG publisher (experiment prototype).

Mirrors GuestAgent._fast_frame's GDI BitBlt capture and Pillow JPEG encoding, but
publishes every frame to the shared out directory instead of answering RPC requests.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes

sys.path.insert(0, r"C:\NexusExchange\work\_bench_shot\pylib")

OUT = r"C:\NexusExchange\out\_bench_live"
LOG = r"C:\NexusExchange\work\_bench_shot\livepub.log"


class _FastBmiHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _FastBmi(ctypes.Structure):
    _fields_ = [("bmiHeader", _FastBmiHeader), ("bmiColors", wintypes.DWORD * 3)]


class _FastGrabber:
    def __init__(self):
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        self._lock = threading.Lock()
        self._size = (0, 0)
        self._mem = 0
        self._bmp = 0
        self._bits = ctypes.c_void_p()
        u = self.user32
        g = self.gdi32
        u.GetDC.argtypes = [wintypes.HWND]
        u.GetDC.restype = wintypes.HDC
        u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        u.ReleaseDC.restype = ctypes.c_int
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        u.GetSystemMetrics.restype = ctypes.c_int
        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.CreateDIBSection.argtypes = [
            wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
        ]
        g.CreateDIBSection.restype = wintypes.HBITMAP
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.BitBlt.argtypes = [
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
        ]
        g.BitBlt.restype = wintypes.BOOL
        g.StretchBlt.argtypes = [
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.DWORD,
        ]
        g.StretchBlt.restype = wintypes.BOOL
        g.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
        g.SetStretchBltMode.restype = ctypes.c_int
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        g.DeleteObject.restype = wintypes.BOOL
        g.DeleteDC.argtypes = [wintypes.HDC]
        g.DeleteDC.restype = wintypes.BOOL

    def _release(self):
        try:
            if self._bmp:
                self.gdi32.DeleteObject(self._bmp)
            if self._mem:
                self.gdi32.DeleteDC(self._mem)
        except Exception:
            pass
        self._size = (0, 0)
        self._mem = 0
        self._bmp = 0
        self._bits = ctypes.c_void_p()

    def _surface(self, hdc, w, h):
        if self._size == (w, h) and self._mem and self._bmp and self._bits:
            return True
        self._release()
        mem = self.gdi32.CreateCompatibleDC(hdc)
        if not mem:
            return False
        bmi = _FastBmi()
        head = bmi.bmiHeader
        head.biSize = ctypes.sizeof(_FastBmiHeader)
        head.biWidth = w
        head.biHeight = -h
        head.biPlanes = 1
        head.biBitCount = 32
        bits = ctypes.c_void_p()
        bmp = self.gdi32.CreateDIBSection(
            hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        if not bmp or not bits:
            self.gdi32.DeleteDC(mem)
            return False
        self.gdi32.SelectObject(mem, bmp)
        self._size = (w, h)
        self._mem = mem
        self._bmp = bmp
        self._bits = bits
        return True

    def screen_size(self):
        return (int(self.user32.GetSystemMetrics(0) or 0),
                int(self.user32.GetSystemMetrics(1) or 0))

    def grab(self, out_width=0):
        from PIL import Image
        sw, sh = self.screen_size()
        if sw <= 0 or sh <= 0:
            return None
        w, h = sw, sh
        dst_w, dst_h = w, h
        if out_width and int(out_width) < w:
            dst_w = max(1, int(out_width))
            dst_h = max(1, int(round(h * dst_w / float(w))))
        with self._lock:
            hdc = self.user32.GetDC(0)
            if not hdc:
                return None
            try:
                if not self._surface(hdc, dst_w, dst_h):
                    return None
                if dst_w == w and dst_h == h:
                    ok = self.gdi32.BitBlt(
                        self._mem, 0, 0, w, h, hdc, 0, 0, 0x00CC0020)
                else:
                    self.gdi32.SetStretchBltMode(self._mem, 3)  # COLORONCOLOR
                    ok = self.gdi32.StretchBlt(
                        self._mem, 0, 0, dst_w, dst_h,
                        hdc, 0, 0, w, h, 0x00CC0020)
                if not ok:
                    return None
                raw = ctypes.string_at(self._bits, dst_w * dst_h * 4)
            finally:
                try:
                    self.user32.ReleaseDC(0, hdc)
                except Exception:
                    pass
            image = Image.frombuffer(
                "RGB", (dst_w, dst_h), raw, "raw", "BGRX", 0, 1)
            return image


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except OSError:
        pass


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, default=384)
    ap.add_argument("--quality", type=int, default=65)
    ap.add_argument("--fps", type=float, default=15.0)
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--keep", type=int, default=4)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    stop_file = os.path.join(a.out, "STOP")
    try:
        os.unlink(stop_file)
    except OSError:
        pass
    grabber = _FastGrabber()
    sw, sh = grabber.screen_size()
    period = 1.0 / a.fps if a.fps > 0 else 0.0
    started = time.time()
    next_at = time.perf_counter()
    seq = 0
    log(f"start pid={os.getpid()} screen={sw}x{sh} width={a.width} q={a.quality} fps={a.fps}")
    while time.time() - started < a.duration and not os.path.exists(stop_file):
        t_cap0 = time.time()
        p0 = time.perf_counter()
        img = grabber.grab(a.width)
        if img is not None and a.width and img.width > a.width:
            from PIL import Image
            nh = max(1, int(round(img.height * a.width / float(img.width))))
            img = img.resize((a.width, nh), Image.BILINEAR)
        p1 = time.perf_counter()
        if img is not None:
            seq += 1
            frame_name = f"f{seq:06d}.jpg"
            frame_path = os.path.join(a.out, frame_name)
            img.save(frame_path, "JPEG", quality=a.quality)
        p2 = time.perf_counter()
        t_written = time.time()
        meta = {
            "seq": seq,
            "pid": os.getpid(),
            "frame": frame_name,
            "width": img.width if img is not None else 0,
            "height": img.height if img is not None else 0,
            "bytes": os.path.getsize(frame_path) if img is not None else 0,
            "t_cap_start": t_cap0,
            "t_grab_end": t_cap0 + (p1 - p0),
            "t_encode_end": t_cap0 + (p2 - p0),
            "t_write_end": t_written,
            "grab_ms": round((p1 - p0) * 1000, 2),
            "encode_ms": round((p2 - p1) * 1000, 2),
            "width_req": a.width,
            "quality": a.quality,
        }
        meta_name = f"m{seq:06d}.json"
        tmp = os.path.join(a.out, meta_name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        os.replace(tmp, os.path.join(a.out, meta_name))
        # keep only the newest --keep frames so the shared folder stays small
        for old in (seq - a.keep - 1, seq - a.keep):
            if old > 0:
                try:
                    os.unlink(os.path.join(a.out, f"f{old:06d}.jpg"))
                    os.unlink(os.path.join(a.out, f"m{old:06d}.json"))
                except OSError:
                    pass
        next_at += period
        delay = next_at - time.perf_counter()
        if delay > 0:
            time.sleep(min(delay, 0.2))
        elif delay < -0.3:
            next_at = time.perf_counter()
        if seq % 30 == 0:
            log(f"seq={seq} elapsed={time.time()-started:.1f}s grab={meta['grab_ms']} enc={meta['encode_ms']}")
    log(f"done seq={seq} elapsed={time.time()-started:.1f}s")


if __name__ == "__main__":
    import traceback
    try:
        main()
    except Exception:
        log("fatal: " + traceback.format_exc()[-2000:])

"""Screenshot latency experiment against the live Nexus sandbox.

Compares three ways of obtaining a fresh screen image for the model / host:
  1. on-demand RPC: guest fast_frame (384/q65) and screenshot (1568/q82)
  2. frame pulled from the already-running HLS video stream (newest published segment)
  3. always-running latest-JPEG publisher read directly by host (no RPC on request)

A 50 ms barcode clock overlay (top-left of the guest screen) is visible to every capture
path, so each delivered image's real content age is decoded from its own pixels.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import random
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from benchlib import Client, CONTROL, OUT, WORK, BENCH_DIR, stats

import av
import numpy as np
from PIL import Image

VIDEO = CONTROL / "video"
LIVE = OUT / "_bench_live"
CLOCK_DIR = OUT / "_bench_clock"
RESULTS = Path(__file__).parent / "results"
SEED = 20261220
CELL_W, CELL_H, TICK = 56, 64, 0.05
PERIOD = 128 * TICK


# ---------------------------------------------------------------- barcode clock
def tick_mid_time(tick: int, near: float) -> float:
    t = int((near - PERIOD) // PERIOD) * PERIOD + tick * TICK
    while t > near:
        t -= PERIOD
    while t + PERIOD <= near:
        t += PERIOD
    return t + TICK / 2


def decode_barcode(img: Image.Image, sw: int, sh: int, near: float) -> dict | None:
    sx = img.width / float(sw)
    sy = img.height / float(sh)
    if sx < 0.12:
        return None
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    vals = []
    for i in range(8):
        cx = (i + 0.5) * CELL_W * sx
        cy = 0.5 * CELL_H * sy
        rx = max(1, int(round(2.5 * sx)))
        ry = max(1, int(round(4 * sy)))
        x0, x1 = int(cx) - rx, int(cx) + rx + 1
        y0, y1 = int(cy) - ry, int(cy) + ry + 1
        if y0 < 0 or x0 < 0 or y1 > arr.shape[0] or x1 > arr.shape[1]:
            return None
        vals.append(float(arr[y0:y1, x0:x1, :].mean()))
    if not all(v < 60 or v > 200 for v in vals):
        return None
    bits = [1 if v > 128 else 0 for v in vals]
    tick = sum(bits[i] << i for i in range(7))
    parity_ok = bits[7] == (1 if bin(tick).count("1") % 2 == 0 else 0)
    if not parity_ok:
        return None
    mid = tick_mid_time(tick, near)
    age = (near - mid) * 1000.0
    if age < -40 or age > 5000:
        return None
    return {"tick": tick, "age_ms": round(age, 1)}


def valid_bc(bc):
    return bc is not None


# ---------------------------------------------------------------- environment
def video_snapshot() -> dict:
    try:
        text = (VIDEO / "index.m3u8").read_text(encoding="utf-8", errors="ignore")
        names = [ln.strip() for ln in text.splitlines() if ln.strip().endswith(".ts")]
        info = {"playlist_mtime": (VIDEO / "index.m3u8").stat().st_mtime,
                "listing": names[-3:], "segments": len(names)}
        if names:
            st = (VIDEO / names[-1]).stat()
            info["latest_mtime"] = st.st_mtime
            info["latest_size"] = st.st_size
        return info
    except OSError as exc:
        return {"error": str(exc)}


def read_playlist_names(retries=8):
    for _ in range(retries):
        try:
            text = (VIDEO / "index.m3u8").read_text(encoding="utf-8", errors="ignore")
            if text.lstrip("\ufeff").startswith("#EXTM3U") and text.endswith("\n"):
                names = [ln.strip() for ln in text.splitlines() if ln.strip().endswith(".ts")]
                if len(names) >= 2:
                    return names
        except OSError:
            pass
        time.sleep(0.01)
    raise RuntimeError("playlist not ready")


# ---------------------------------------------------------------- on-demand RPC
def measure_rpc(c: Client, action: str, params: dict, sw: int, sh: int) -> dict:
    rid, t0w, p0 = c.send(action, params)
    got, arrived = c.wait(rid, timeout=45)
    p_arr = time.perf_counter()
    res = got.get("result") or {}
    rec = {
        "action": action,
        "rpc_ms": round((p_arr - p0) * 1000.0, 2),
        "guest_total_ms": res.get("total_ms"),
        "guest_capture_ms": res.get("capture_ms"),
        "guest_encode_ms": res.get("encode_ms"),
        "guest_finished_at": got.get("finished_at"),
        "ok": bool(res.get("ok")),
        "method": res.get("method"),
        "width": res.get("width"),
        "height": res.get("height"),
        "error": res.get("error"),
    }
    if res.get("ok") and res.get("relative"):
        path = OUT / res["relative"]
        p_r0 = time.perf_counter()
        data = path.read_bytes()
        p_r1 = time.perf_counter()
        b64 = base64.b64encode(data)
        p_b1 = time.perf_counter()
        t_deliver_w = t0w + (p_r1 - p0)
        rec.update({
            "file_read_ms": round((p_r1 - p_r0) * 1000.0, 2),
            "b64_ms": round((p_b1 - p_r1) * 1000.0, 2),
            "delivery_ms": round((p_r1 - p0) * 1000.0, 2),
            "b64_ready_ms": round((p_r1 - p0 + (p_b1 - p_r1)) * 1000.0, 2),
            "bytes": len(data),
        })
        try:
            img = Image.open(io.BytesIO(data))
            rec["barcode"] = decode_barcode(img, sw, sh, t_deliver_w)
        except Exception as exc:
            rec["barcode"] = None
            rec["decode_error"] = str(exc)
        # guest-clock consistency check: finished_at vs host delivery
        if got.get("finished_at"):
            rec["clock_skew_ms"] = round((got["finished_at"] - t_deliver_w) * 1000.0, 1)
    return rec


# ---------------------------------------------------------------- HLS pull
def pull_hls(sw: int, sh: int) -> dict:
    t0w = time.time()
    p0 = time.perf_counter()
    names = read_playlist_names()
    p_list = time.perf_counter()
    name = names[-1]
    seg_path = VIDEO / name
    st = seg_path.stat()
    data = seg_path.read_bytes()
    p_seg = time.perf_counter()
    container = av.open(io.BytesIO(data), format="mpegts")
    frames = list(container.decode(video=0))
    last = frames[-1]
    img = last.to_image()
    container.close()
    t_dec = time.time()
    p_dec = time.perf_counter()
    bc = decode_barcode(img, sw, sh, t_dec)

    w, h = img.size
    im384 = img.resize((384, max(1, round(h * 384 / w))), Image.BILINEAR) if w > 384 else img
    buf1 = io.BytesIO()
    im384.save(buf1, "JPEG", quality=65)
    p_enc1 = time.perf_counter()
    im1568 = img.resize((1568, max(1, round(h * 1568 / w))), Image.BILINEAR) if w > 1568 else img
    buf2 = io.BytesIO()
    im1568.save(buf2, "JPEG", quality=82)
    p_enc2 = time.perf_counter()

    enc1_ms = (p_enc1 - p_dec) * 1000
    enc2_ms = (p_enc2 - p_enc1) * 1000
    rec = {
        "seg": name,
        "frames": len(frames),
        "seg_bytes": len(data),
        "deliver384_ms": round((p_enc1 - p0) * 1000, 2),
        "deliver1568_ms": round((p_enc2 - p0) * 1000, 2),
        "playlist_ms": round((p_list - p0) * 1000, 2),
        "seg_read_ms": round((p_seg - p_list) * 1000, 2),
        "decode_ms": round((p_dec - p_seg) * 1000, 2),
        "enc384_ms": round(enc1_ms, 2),
        "enc1568_ms": round(enc2_ms, 2),
        "jpeg384_bytes": len(buf1.getvalue()),
        "jpeg1568_bytes": len(buf2.getvalue()),
        "mtime_age_req_ms": round((t0w - st.st_mtime) * 1000, 1),
        "mtime_age_deliver384_ms": round((t0w + (p_enc1 - p0) - st.st_mtime) * 1000, 1),
        "barcode": bc,
        "ok": True,
    }
    if bc:
        rec["content_age_at_decode_ms"] = bc["age_ms"]
        rec["content_age_deliver384_ms"] = round(bc["age_ms"] + enc1_ms, 1)
        rec["content_age_deliver1568_ms"] = round(bc["age_ms"] + enc1_ms + enc2_ms, 1)
    return rec


# ---------------------------------------------------------------- live publisher
def clear_live():
    LIVE.mkdir(parents=True, exist_ok=True)
    for p in LIVE.iterdir():
        try:
            p.unlink()
        except OSError:
            pass


def start_publisher(c: Client, width: int, quality: int, fps: float,
                    duration: float, keep: int = 4):
    clear_live()
    shutil.copyfile(Path(__file__).parent / "livepub.py", BENCH_DIR / "livepub.py")
    try:
        (BENCH_DIR / "livepub.log").unlink()
    except OSError:
        pass
    args = [r"C:\NexusExchange\work\_bench_shot\livepub.py",
            "--width", str(width), "--quality", str(quality),
            "--fps", str(fps), "--duration", str(duration), "--keep", str(keep)]
    r, _, ms = c.rpc("exec", {"program": "pythonw", "args": args,
                               "timeout": int(duration) + 30, "wait": False}, timeout=15)
    res = r.get("result") or {}
    pid = res.get("pid")
    t_wait = time.time()
    while time.time() - t_wait < 8:
        files = [p.name for p in LIVE.iterdir()] if LIVE.exists() else []
        if any(n.startswith("m") and n.endswith(".json") for n in files):
            break
        time.sleep(0.05)
    return pid


def stop_publisher(c: Client, pid: int | None, wait_max: float = 0.9):
    try:
        (LIVE / "STOP").write_text("stop", encoding="utf-8")
    except OSError:
        pass
    time.sleep(wait_max)
    if pid:
        try:
            c.rpc("exec", {"program": "taskkill", "args": ["/PID", str(pid), "/F"],
                           "timeout": 10}, timeout=20)
        except Exception:
            pass


def sample_live(prev_seq: int | None, sw: int, sh: int) -> dict | None:
    p0 = time.perf_counter()
    t0w = time.time()
    try:
        files = [p.name for p in LIVE.iterdir()]
    except OSError:
        return None
    metas = sorted(n for n in files if n.startswith("m") and n.endswith(".json"))
    if not metas:
        return None
    meta = None
    data = None
    for _ in range(4):
        try:
            meta = json.loads((LIVE / metas[-1]).read_text(encoding="utf-8"))
            data = (LIVE / meta["frame"]).read_bytes()
            break
        except (OSError, ValueError):
            time.sleep(0.002)
    if meta is None or data is None:
        return None
    p1 = time.perf_counter()
    t1w = time.time()
    bc = None
    try:
        bc = decode_barcode(Image.open(io.BytesIO(data)), sw, sh, t1w)
    except Exception:
        bc = None
    return {
        "response_ms": round((p1 - p0) * 1000.0, 2),
        "seq": meta["seq"],
        "seq_delta": (meta["seq"] - prev_seq) if prev_seq is not None else None,
        "bytes": len(data),
        "width": meta["width"],
        "height": meta["height"],
        "grab_ms": meta.get("grab_ms"),
        "encode_ms": meta.get("encode_ms"),
        "meta_age_at_req_ms": round((t0w - meta["t_grab_end"]) * 1000.0, 1),
        "meta_age_at_delivery_ms": round((t1w - meta["t_grab_end"]) * 1000.0, 1),
        "response_plus_meta_staleness_ms": round((p1 - p0) * 1000.0 + (t0w - meta["t_grab_end"]) * 1000.0, 1),
        "barcode": bc,
        "t_cap_start": meta["t_cap_start"],
        "t_grab_end": meta["t_grab_end"],
    }


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    quick = a.quick
    rng = random.Random(SEED)
    RESULTS.mkdir(parents=True, exist_ok=True)
    result = {"started_at": time.time(), "quick": quick, "seed": SEED,
              "env": {}, "phases": {}, "barcode_spec": {"cell_px": [CELL_W, CELL_H], "tick_ms": TICK * 1000, "period_ms": PERIOD * 1000}}

    hb_path = CONTROL / "heartbeat.json"
    c = Client()
    active_pids: list[int] = []

    # 0. environment snapshot
    result["env"]["heartbeat_before"] = json.loads(hb_path.read_text(encoding="utf-8"))
    result["env"]["video_before"] = video_snapshot()
    req_path = CONTROL / "requests.jsonl"
    req_offset = req_path.stat().st_size
    sw = int(result["env"]["heartbeat_before"]["display"]["width"])
    sh = int(result["env"]["heartbeat_before"]["display"]["height"])

    # start barcode clock overlay (ground truth)
    try:
        CLOCK_DIR.mkdir(parents=True, exist_ok=True)
        for p in CLOCK_DIR.iterdir():
            p.unlink()
    except OSError:
        pass
    shutil.copyfile(Path(__file__).parent / "clockwin.py", BENCH_DIR / "clockwin.py")
    clock_dur = 300
    r, _, _ = c.rpc("exec", {"program": "pythonw", "args": [
        r"C:\NexusExchange\work\_bench_shot\clockwin.py", str(clock_dur)],
        "timeout": clock_dur + 20, "wait": False}, timeout=15)
    clock_pid = (r.get("result") or {}).get("pid")
    if clock_pid:
        active_pids.append(clock_pid)
    t_clk = time.time()
    while time.time() - t_clk < 8 and not (CLOCK_DIR / "status.json").is_file():
        time.sleep(0.05)
    result["env"]["clock_pid"] = clock_pid
    result["env"]["clock_status_seen"] = (CLOCK_DIR / "status.json").is_file()
    time.sleep(1.6)

    # verify barcode visible & compute its display latency with a few on-demand probes
    probes = []
    for _ in range(10):
        rec = measure_rpc(c, "fast_frame", {}, sw, sh)
        probes.append({"delivery_ms": rec.get("delivery_ms"), "bc": rec.get("barcode")})
        if rec.get("barcode"):
            break
        time.sleep(0.2)
    result["env"]["barcode_probes"] = probes
    print("barcode probe:", probes[-1], flush=True)

    # 0b. ping baseline
    n_ping = 6 if quick else 16
    pings = []
    for _ in range(n_ping):
        r, _, ms = c.rpc("ping", {})
        pings.append(round(ms, 2))
        time.sleep(0.02)
    result["phases"]["ping_ms"] = {"stats": stats(pings), "samples": pings}
    print("ping p50/p95:", stats(pings)["p50"], stats(pings)["p95"], flush=True)

    def run_rpc_phase(name, action, params, n, gap_lo, gap_hi):
        out = []
        for i in range(n):
            time.sleep(rng.uniform(gap_lo, gap_hi))
            out.append(measure_rpc(c, action, params, sw, sh))
        result["phases"][name] = out
        vals = [x["delivery_ms"] for x in out if x.get("delivery_ms")]
        ages = [x["barcode"]["age_ms"] for x in out if x.get("barcode")]
        valid = len(ages)
        print(f"{name}: n={n} delivery p50/p95={stats(vals).get('p50')}/{stats(vals).get('p95')} "
              f"content_age p50/p95={stats(ages).get('p50')}/{stats(ages).get('p95')} "
              f"barcode_valid={valid}/{n}", flush=True)
        return out

    # 1. on-demand fast_frame (384/q65 defaults, as used by computer_reflex path)
    run_rpc_phase("fast_frame", "fast_frame", {}, 10 if quick else 60, 0.04, 0.18)

    # 2. on-demand screenshot (1568/q82, computer_screenshot defaults)
    run_rpc_phase("screenshot", "screenshot",
                  {"max_width": 1568, "quality": 82, "format": "jpeg"},
                  6 if quick else 30, 0.06, 0.22)

    # 3. HLS pull (clean, no publisher)
    hls = []
    for i in range(10 if quick else 60):
        time.sleep(rng.uniform(0.08, 0.55))
        try:
            hls.append(pull_hls(sw, sh))
        except Exception as exc:
            hls.append({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
    result["phases"]["hls_pull"] = hls
    ok_h = [x for x in hls if x.get("ok")]
    deliv = [x["deliver384_ms"] for x in ok_h]
    ages = [x["content_age_deliver384_ms"] for x in ok_h if x.get("content_age_deliver384_ms") is not None]
    mt = [x["mtime_age_deliver384_ms"] for x in ok_h]
    print(f"hls_pull: n={len(ok_h)} deliver384 p50/p95={stats(deliv).get('p50')}/{stats(deliv).get('p95')} "
          f"content_age p50/p95={stats(ages).get('p50')}/{stats(ages).get('p95')} "
          f"mtime_age p50={stats(mt).get('p50')} barcode_valid={len(ages)}/{len(ok_h)}", flush=True)

    # 4/5. live publisher variants
    live_runs = {}
    for tag, width, quality, fps in (("live_384_q65", 384, 65, 15.0),
                                     ("live_1568_q82", 1568, 82, 15.0)):
        n_live = 14 if quick else 70
        hold = 6.0 if quick else max(14.0, n_live * 0.20 + 3.5)
        pid = start_publisher(c, width, quality, fps, hold + 2.0, keep=4)
        if pid:
            active_pids.append(pid)
        samples = []
        prev = None
        t_start = time.time()
        while time.time() - t_start < hold and len(samples) < n_live:
            time.sleep(rng.uniform(0.11, 0.27))
            rec = sample_live(prev, sw, sh)
            if rec:
                prev = rec["seq"]
                samples.append(rec)
        log_text = ""
        try:
            log_text = (BENCH_DIR / "livepub.log").read_text(encoding="utf-8", errors="replace")[-1500:]
        except OSError:
            pass
        stop_publisher(c, pid)
        achieved = None
        if len(samples) >= 2:
            seq_span = samples[-1]["seq"] - samples[0]["seq"]
            dt = samples[-1]["t_grab_end"] - samples[0]["t_grab_end"]
            if dt > 0:
                achieved = seq_span / dt
        live_runs[tag] = {"samples": samples, "pid": pid, "log_tail": log_text,
                          "achieved_fps": achieved,
                          "params": {"width": width, "quality": quality, "fps_target": fps}}
        resp = [x["response_ms"] for x in samples]
        ages = [x["barcode"]["age_ms"] for x in samples if x.get("barcode")]
        meta_age = [x["meta_age_at_delivery_ms"] for x in samples]
        print(f"{tag}: n={len(samples)} resp p50/p95={stats(resp).get('p50')}/{stats(resp).get('p95')} "
              f"content_age p50/p95={stats(ages).get('p50')}/{stats(ages).get('p95')} "
              f"meta_age p50={stats(meta_age).get('p50')} fps={round(achieved, 1) if achieved else None} "
              f"barcode_valid={len(ages)}/{len(samples)}", flush=True)
    result["phases"]["live_runs"] = live_runs

    # 6. post-baseline on-demand fast_frame
    run_rpc_phase("fast_frame_post", "fast_frame", {}, 5 if quick else 24, 0.04, 0.18)

    # ---------------- teardown ----------------
    time.sleep(0.2)
    try:
        (CLOCK_DIR / "STOP").write_text("stop", encoding="utf-8")
    except OSError:
        pass
    time.sleep(0.4)
    for pid in active_pids:
        try:
            c.rpc("exec", {"program": "taskkill", "args": ["/PID", str(pid), "/F"],
                           "timeout": 10}, timeout=20)
        except Exception:
            pass

    result["env"]["heartbeat_after"] = json.loads(hb_path.read_text(encoding="utf-8"))
    result["env"]["video_after"] = video_snapshot()
    # external host requests during the run
    try:
        with req_path.open("rb") as f:
            f.seek(req_offset)
            new_raw = f.read()
        foreign = []
        for raw in new_raw.splitlines():
            try:
                obj = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if obj.get("id") not in c.sent_ids:
                foreign.append({"action": obj.get("action"), "id": obj.get("id")})
        result["env"]["foreign_requests_during_run"] = foreign
    except OSError:
        pass

    # skew stats from on-demand responses (guest finished_at vs host delivery wall)
    skews = []
    for phase in ("fast_frame", "screenshot", "fast_frame_post"):
        for x in result["phases"].get(phase) or []:
            if x.get("clock_skew_ms") is not None:
                skews.append(x["clock_skew_ms"])
    result["env"]["guest_finished_vs_host_delivery_ms"] = stats(skews)

    # cleanup sandbox-visible artifacts
    try:
        (CLOCK_DIR / "STOP").write_text("stop", encoding="utf-8")
    except OSError:
        pass
    clear_live()
    try:
        (LIVE / "STOP").unlink()
    except OSError:
        pass
    extras = [OUT / "_bench_live", OUT / "_bench_clock", OUT / "_bench_shot"]
    if not quick:
        extras.append(WORK / "_bench_shot")
    for extra in extras:
        try:
            if extra.is_dir():
                shutil.rmtree(extra, ignore_errors=True)
        except OSError:
            pass
    c.close()
    result["finished_at"] = time.time()

    out_path = Path(a.out) if a.out else RESULTS / ("quick.json" if quick else "full.json")
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved:", out_path)


if __name__ == "__main__":
    main()

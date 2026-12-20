import json
from pathlib import Path
import numpy as np

P = Path(__file__).parent / "results" / "full.json"
d = json.loads(P.read_text(encoding="utf-8"))


def st(vals, label=""):
    xs = np.array([float(v) for v in vals if v is not None])
    if xs.size == 0:
        return f"{label}: (none)"
    p = lambda q: round(float(np.percentile(xs, q)), 1)
    return (f"{label}: n={xs.size} min={xs.min():.1f} p50={p(50)} p90={p(90)} p95={p(95)} "
            f"max={xs.max():.1f} mean={xs.mean():.1f}")


def vals(rows, key):
    out = []
    for r in rows:
        v = r.get(key)
        if v is not None:
            out.append(v)
    return out


def bc_vals(rows, key="age_ms"):
    return [r["barcode"][key] for r in rows if r.get("barcode")]


print("=== ENV ===")
env = d["env"]
hb0, hb1 = env["heartbeat_before"]["display"], env["heartbeat_after"]["display"]
print("display before/after:", hb0, hb1)
print("video before latest:", env["video_before"].get("listing"), "after:", env["video_after"].get("listing"))
print("foreign requests during run:", env.get("foreign_requests_during_run"))
print("guest finished vs host delivery:", env.get("guest_finished_vs_host_delivery_ms"))
print("clock probe:", env.get("barcode_probes"))
print("duration s:", round(d["finished_at"] - d["started_at"], 1))

ph = d["phases"]
print("\n=== PING ===")
print(st(ph["ping_ms"]["samples"], "ping rtt ms"))

print("\n=== ON-DEMAND fast_frame (384/q65) ===")
ff = ph["fast_frame"]
for k in ("rpc_ms", "delivery_ms", "b64_ready_ms", "guest_total_ms", "guest_capture_ms", "guest_encode_ms", "file_read_ms", "b64_ms", "bytes"):
    print(st(vals(ff, k), k))
print(st(bc_vals(ff), "barcode content age ms"))
# transport overhead = delivery - guest_total (response visibility + file read + poll)
tr = [x["delivery_ms"] - x["guest_total_ms"] for x in ff if x.get("guest_total_ms") is not None]
print(st(tr, "delivery - guest_total ms"))

print("\n=== ON-DEMAND screenshot (1568/q82) ===")
sc = ph["screenshot"]
for k in ("rpc_ms", "delivery_ms", "b64_ready_ms", "guest_total_ms", "file_read_ms", "b64_ms", "bytes"):
    print(st(vals(sc, k), k))
print(st(bc_vals(sc), "barcode content age ms"))

print("\n=== HLS pull ===")
hls = [x for x in ph["hls_pull"] if x.get("ok")]
for k in ("deliver384_ms", "deliver1568_ms", "playlist_ms", "seg_read_ms", "decode_ms", "enc384_ms", "enc1568_ms",
          "content_age_at_decode_ms", "content_age_deliver384_ms", "content_age_deliver1568_ms",
          "mtime_age_req_ms", "mtime_age_deliver384_ms", "jpeg384_bytes", "frames", "seg_bytes"):
    print(st(vals(hls, k), k))
# mtime age range and content age range
ca = vals(hls, "content_age_deliver384_ms")
import statistics
print("HLS content age histogram(ms buckets 0-1s,1-1.5,1.5-2,2-2.5,2.5-3,3+):",
      [sum(1 for x in ca if lo <= x < hi) for lo, hi in ((0, 1000), (1000, 1500), (1500, 2000), (2000, 2500), (2500, 3000), (3000, 99999))])
mt = vals(hls, "mtime_age_deliver384_ms")
print("mtime age histogram(<200,200-400,400-600,600-800,800+):",
      [sum(1 for x in mt if lo <= x < hi) for lo, hi in ((0, 200), (200, 400), (400, 600), (600, 800), (800, 99999))])

print("\n=== LIVE publisher ===")
lr = ph["live_runs"]
for tag, run in lr.items():
    s = run["samples"]
    print(f"-- {tag} n={len(s)} achieved_fps={run.get('achieved_fps'):.2f} params={run['params']}")
    print(run["log_tail"].strip().splitlines()[0] if run["log_tail"] else "")
    for k in ("response_ms", "bytes", "grab_ms", "encode_ms", "meta_age_at_req_ms", "meta_age_at_delivery_ms",
              "response_plus_meta_staleness_ms", "seq_delta"):
        print("  ", st(vals(s, k), k))
    print("  ", st(bc_vals(s), "barcode content age ms"))

print("\n=== POST fast_frame ===")
pf = ph["fast_frame_post"]
print(st(vals(pf, "delivery_ms"), "delivery_ms"))
print(st(bc_vals(pf), "barcode content age ms"))
print(st(vals(pf, "guest_total_ms"), "guest_total_ms"))

# sample seq/deltas for live
for tag, run in lr.items():
    s = run["samples"]
    print(tag, "first seqs:", [(x["seq"], x["seq_delta"], x["response_ms"], x["barcode"]["age_ms"] if x.get("barcode") else None) for x in s[:8]])

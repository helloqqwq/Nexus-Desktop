"""Shared helpers for the Nexus sandbox screenshot-latency experiment (host side)."""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(r"F:\nexus\release\Nexus-Portable-0.5.0\data\sandbox-tmp\20261219-223612-fa58f2")
CONTROL = ROOT / "control"
REQ = CONTROL / "requests.jsonl"
RESP = CONTROL / "responses.jsonl"
OUT = ROOT / "out"
WORK = ROOT / "work"
BENCH_DIR = WORK / "_bench_shot"


class Client:
    def __init__(self):
        self.offset = RESP.stat().st_size
        self.lock = threading.Lock()
        self.cache: dict[str, dict] = {}
        self.arrival: dict[str, float] = {}
        self.arrival_perf: dict[str, float] = {}
        self.sent_ids: set[str] = set()
        self.stop = False
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()

    def _pump(self):
        while not self.stop:
            try:
                size = RESP.stat().st_size
                if size < self.offset:
                    self.offset = 0
                if size > self.offset:
                    with RESP.open("rb") as f:
                        f.seek(self.offset)
                        data = f.read(size - self.offset)
                    end = data.rfind(b"\n")
                    if end >= 0:
                        chunk = data[: end + 1]
                        self.offset += end + 1
                        now = time.time()
                        perf = time.perf_counter()
                        with self.lock:
                            for raw in chunk.splitlines():
                                try:
                                    obj = json.loads(raw.decode("utf-8", "replace"))
                                except ValueError:
                                    continue
                                rid = obj.get("id") if isinstance(obj, dict) else None
                                if rid:
                                    self.cache[rid] = obj
                                    self.arrival[rid] = now
                                    self.arrival_perf[rid] = perf
            except OSError:
                pass
            time.sleep(0.001)

    def send(self, action, params=None):
        rid = uuid.uuid4().hex
        self.sent_ids.add(rid)
        rec = {"id": rid, "action": action, "params": params or {},
               "sent_at": time.time()}
        line = (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8")
        t0 = time.time()
        p0 = time.perf_counter()
        for _ in range(20):
            try:
                with REQ.open("ab") as f:
                    f.write(line)
                    f.flush()
                break
            except OSError:
                time.sleep(0.02)
        return rid, t0, p0

    def wait(self, rid, timeout=30.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self.lock:
                got = self.cache.pop(rid, None)
                arrived = self.arrival.pop(rid, None)
                arrived_perf = self.arrival_perf.pop(rid, None)
            if got is not None:
                self.last_arrival_perf = arrived_perf
                return got, arrived
            time.sleep(0.001)
        raise TimeoutError(rid)

    def rpc(self, action, params=None, timeout=30.0):
        rid, t0, p0 = self.send(action, params)
        got, arrived = self.wait(rid, timeout)
        return got, arrived, (time.perf_counter() - p0) * 1000.0

    def close(self):
        self.stop = True


def stats(values):
    xs = sorted(float(v) for v in values)
    if not xs:
        return {}
    n = len(xs)

    def pct(p):
        idx = min(n - 1, max(0, int(round((n - 1) * p))))
        return xs[idx]

    return {
        "n": n, "min": round(xs[0], 1), "p50": round(pct(0.5), 1),
        "p90": round(pct(0.9), 1), "p95": round(pct(0.95), 1),
        "max": round(xs[-1], 1), "mean": round(sum(xs) / n, 1),
    }

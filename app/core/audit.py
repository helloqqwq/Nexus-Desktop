"""Development/runtime evidence: bounded structured events, no message bodies."""
from __future__ import annotations

import atexit
import contextvars
import faulthandler
import json
import logging
import os
import sys
import threading
import time
import traceback
import uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .. import __version__

_run_id: contextvars.ContextVar[str] = contextvars.ContextVar("nexus_run_id", default="")
_session_id: contextvars.ContextVar[str] = contextvars.ContextVar("nexus_session_id", default="")
_lock = threading.Lock()
_logger: logging.Logger | None = None
_started_at = time.time()
_pid = os.getpid()


def bind(*, run_id: str | int | None = None, session_id: str | int | None = None):
    """Bind correlation IDs to the current worker thread/context.

    ``None`` leaves an existing value untouched; an empty string explicitly clears it.
    """
    run_value = _run_id.get() if run_id is None else str(run_id)
    session_value = _session_id.get() if session_id is None else str(session_id)
    return _Bound(_run_id.set(run_value), _session_id.set(session_value))


class _Bound:
    def __init__(self, run_token, session_token):
        self.run_token = run_token
        self.session_token = session_token

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        _run_id.reset(self.run_token)
        _session_id.reset(self.session_token)


def _safe(value, depth: int = 0):
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        # Evidence fields are identifiers/statuses/errors, never user text. Keep
        # arbitrary exception strings bounded and strip likely secret assignments.
        text = value.replace("\r", " ").replace("\n", " ")[:800]
        for marker in ("api_key=", "authorization:", "bearer ", "password=", "secret="):
            lower = text.lower()
            at = lower.find(marker)
            if at >= 0:
                text = text[:at + len(marker)] + "<redacted>"
        return text
    if isinstance(value, (Path,)):
        return str(value)
    if isinstance(value, dict):
        if depth >= 2:
            return "<dict>"
        blocked = {"key", "api_key", "apikey", "authorization", "password",
                   "passwd", "secret", "token", "image_base64", "data", "base64",
                   "text", "content", "arguments", "args", "messages"}
        out = {}
        for key, item in list(value.items())[:60]:
            name = str(key).lower()
            if name in blocked or any(part in name for part in ("password", "secret", "api_key")):
                out[str(key)] = "<redacted>"
            elif name in ("args", "arguments") and isinstance(item, dict):
                out[str(key)] = {"keys": sorted(str(k) for k in item)[:40]}
            else:
                out[str(key)] = _safe(item, depth + 1)
        return out
    if isinstance(value, (list, tuple, set)):
        if depth >= 2:
            return f"<{type(value).__name__}:{len(value)}>"
        return [_safe(item, depth + 1) for item in list(value)[:30]]
    return str(value)[:300]


def event(area: str, action: str, /, **fields) -> None:
    logger = _logger
    if logger is None:
        return
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "mono_ms": int((time.perf_counter()) * 1000),
        "pid": _pid,
        "version": __version__,
        "area": str(area)[:40],
        "action": str(action)[:80],
        "run_id": _run_id.get(),
        "session_id": _session_id.get(),
        "thread": threading.current_thread().name[:60],
    }
    for key, value in fields.items():
        if key in ("run_id", "session_id") and value:
            record[key] = str(value)[:100]
            continue
        if key in record:
            continue
        record[key] = _safe(value)
    try:
        logger.info(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
    except (OSError, ValueError, TypeError):
        pass


def init(data_dir: Path | str, role: str = "main") -> Path | None:
    """Initialize the JSONL sink once per process and install exception hooks."""
    global _logger
    with _lock:
        if _logger is not None:
            return None
        folder = Path(data_dir) / "logs"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "runtime-events.jsonl"
            logger = logging.getLogger("nexus.audit")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            handler = RotatingFileHandler(path, maxBytes=4 * 1024 * 1024,
                                          backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(handler)
            _logger = logger
        except OSError:
            return None

    event("process", "start", role=role, exe=sys.executable,
          frozen=bool(getattr(sys, "frozen", False)), cpu=os.cpu_count())

    previous_excepthook = sys.excepthook

    def excepthook(exc_type, exc, tb):
        event("process", "uncaught_exception", error_type=exc_type.__name__,
              error=str(exc), stack="".join(traceback.format_exception(exc_type, exc, tb))[-6000:])
        previous_excepthook(exc_type, exc, tb)

    sys.excepthook = excepthook

    previous_thread_hook = threading.excepthook

    def thread_hook(args):
        event("process", "thread_exception", thread=args.thread.name,
              error_type=args.exc_type.__name__, error=str(args.exc_value),
              stack="".join(traceback.format_exception(
                  args.exc_type, args.exc_value, args.exc_traceback))[-6000:])
        previous_thread_hook(args)

    threading.excepthook = thread_hook

    try:
        crash_path = folder / "faulthandler.log"
        stream = crash_path.open("a", encoding="utf-8")
        faulthandler.enable(file=stream, all_threads=True)
        atexit.register(lambda: event("process", "exit", uptime_s=round(time.time() - _started_at, 1)))
    except OSError:
        pass
    return path


def correlation() -> dict:
    return {"run_id": _run_id.get(), "session_id": _session_id.get()}


def new_request_id(prefix: str = "req") -> str:
    return prefix + "-" + uuid.uuid4().hex[:12]

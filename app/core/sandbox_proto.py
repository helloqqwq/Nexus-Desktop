"""宿主与客户机共享的 JSON/JSONL 控制目录读写。

映射目录由 Windows Sandbox 虚拟网络重定向实现，可能短暂拒绝读写或读到
正在追加的半行；这里统一重试与容错，避免两端各写一份逐渐分叉的实现。
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path


def now() -> float:
    return time.time()


def atomic_json(path: Path, data: dict, attempts: int = 12) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    last_error: OSError | None = None
    for attempt in range(max(1, attempts)):
        tmp = path.with_name(
            f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(str(tmp), str(path))
            return
        except OSError as exc:
            last_error = exc
            try:
                tmp.unlink()
            except OSError:
                pass
            if attempt + 1 < attempts:
                time.sleep(min(0.5, 0.05 * (attempt + 1)))
    if last_error is not None:
        raise last_error


def append_jsonl(path: Path, record: dict, attempts: int = 20) -> None:
    """追加一条完整记录；重连失败时先换行，隔离可能的半行。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    last_error: OSError | None = None
    for attempt in range(max(1, attempts)):
        try:
            with path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(line)
                stream.flush()
            return
        except OSError as exc:
            last_error = exc
            try:
                with path.open("a", encoding="utf-8", newline="\n") as stream:
                    stream.write("\n")
                    stream.flush()
            except OSError:
                pass
            if attempt + 1 < attempts:
                time.sleep(min(0.5, 0.05 * (attempt + 1)))
    if last_error is not None:
        raise last_error


def read_jsonl(path: Path) -> list[dict]:
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    records = []
    for line in text.splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            # 最后一行可能正在追加，下一轮会读到完整内容。
            continue
        if isinstance(item, dict):
            records.append(item)
    return records


class JsonlTail:
    """增量读取只追加的 JSONL 日志，避免高频轮询时反复解析整个文件。

    每次只消费以换行结束的完整行；文件被截断或替换时自动从头重读。
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self._offset = 0
        self._lock = threading.Lock()

    def read_new(self, max_bytes: int = 4 * 1024 * 1024) -> list[dict]:
        with self._lock:
            try:
                size = self.path.stat().st_size
            except OSError:
                return []
            if size < self._offset:
                self._offset = 0
            if size == self._offset:
                return []
            try:
                with self.path.open("rb") as stream:
                    stream.seek(self._offset)
                    data = stream.read(min(max_bytes, size - self._offset))
            except OSError:
                return []
            end = data.rfind(b"\n")
            if end < 0:
                return []
            chunk = data[: end + 1]
            self._offset += end + 1
            records = []
            for raw in chunk.splitlines():
                if not raw.strip():
                    continue
                try:
                    item = json.loads(raw.decode("utf-8-sig", "replace"))
                except ValueError:
                    continue
                if isinstance(item, dict):
                    records.append(item)
            return records


def read_json(path: Path, limit: int = 2 * 1024 * 1024,
              attempts: int = 4) -> dict | None:
    for attempt in range(max(1, attempts)):
        try:
            if path.stat().st_size > limit:
                return None
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            return data if isinstance(data, dict) else None
        except (OSError, ValueError, TypeError):
            if attempt + 1 < attempts:
                time.sleep(0.08 * (attempt + 1))
    return None

"""模型电脑档案：可命名、可绑定 Agent、可持久保存的多台电脑。

Windows 沙盒的系统盘每次启动都会还原，因此持久化只覆盖映射出来的
工作区与产物目录：每次启动把档案里的 work/out 复制进本次一次性运行，
保存时再复制回档案目录。系统层的安装、注册表与桌面设置不在持久化范围内。
"""
from __future__ import annotations

import contextvars
import os
import shutil
import stat
import threading
import time
import uuid
from pathlib import Path

from .sandbox_proto import append_jsonl, atomic_json, read_json

# 可绑定模型电脑的 Agent 角色；main 是主代理，其余是 V4 子代理类型。
ROLES = ("main", "explore", "plan", "query", "review", "general", "build")

_AGENT_ROLE: contextvars.ContextVar[str] = contextvars.ContextVar(
    "nexus_agent_role", default="main")


def set_agent_role(role: str):
    value = str(role or "main").strip().lower()
    return _AGENT_ROLE.set(value if value in ROLES else "main")


def reset_agent_role(token) -> None:
    try:
        _AGENT_ROLE.reset(token)
    except (ValueError, RuntimeError):
        pass


def agent_role() -> str:
    value = _AGENT_ROLE.get()
    return value if value in ROLES else "main"


def _remove_tree(path: Path) -> None:
    def onerror(func, target, exc_info):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass

    shutil.rmtree(str(path), onerror=onerror)


def _is_reparse(entry: Path) -> bool:
    try:
        info = entry.stat(follow_symlinks=False)
    except OSError:
        return True
    if stat.S_ISLNK(info.st_mode):
        return True
    return bool(getattr(info, "st_file_attributes", 0) & 0x0400)


def _walk_stats(root: Path) -> tuple[int, int]:
    """返回 (字节数, 文件数)，跳过链接与联接，避免把宿主其它目录算进来。"""
    total = 0
    count = 0
    try:
        entries = os.walk(str(root), followlinks=False)
        for current, dirnames, filenames in entries:
            dirnames[:] = [
                name for name in dirnames
                if not _is_reparse(Path(current) / name)
            ]
            for name in filenames:
                entry = Path(current) / name
                if _is_reparse(entry):
                    continue
                try:
                    total += entry.stat().st_size
                    count += 1
                except OSError:
                    continue
    except OSError:
        pass
    return total, count


def _copy_tree(src: Path, dest: Path) -> int:
    """复制目录内容，返回跳过的链接/联接数量。

    必须逐文件真实复制：硬链接会让沙盒里的写入直接改到档案文件，
    从而无法区分“保存”和“丢弃”。
    """
    skipped = 0
    dest.mkdir(parents=True, exist_ok=True)
    for current, dirnames, filenames in os.walk(str(src), followlinks=False):
        base = Path(current)
        target = dest / base.relative_to(src)
        target.mkdir(parents=True, exist_ok=True)
        kept = []
        for name in dirnames:
            if _is_reparse(base / name):
                skipped += 1
            else:
                kept.append(name)
        dirnames[:] = kept
        for name in filenames:
            entry = base / name
            if _is_reparse(entry):
                skipped += 1
                continue
            try:
                shutil.copy2(str(entry), str(target / name))
            except OSError:
                skipped += 1
    return skipped


class ComputerProfiles:
    """档案索引与工作区目录的唯一管理者。"""

    def __init__(self, config):
        self.config = config
        self.root = Path(config.dir) / "computers"
        self.index_path = self.root / "index.json"
        self._lock = threading.RLock()
        self._cache: list[dict] | None = None

    # ---------------- 索引 ----------------
    def _language_en(self) -> bool:
        try:
            return str(self.config.get("ui.language") or "zh").lower().startswith("en")
        except Exception:
            return False

    def _default_name(self, number: int = 1) -> str:
        if self._language_en():
            return "Default PC" if number <= 1 else f"PC {number}"
        return "默认电脑" if number <= 1 else f"电脑 {number}"

    def _normalize(self, raw: dict) -> dict:
        roles = [str(item) for item in (raw.get("roles") or [])
                 if str(item) in ROLES]
        return {
            "id": str(raw.get("id") or ""),
            "name": str(raw.get("name") or ""),
            "roles": roles or ["main"],
            "created_at": float(raw.get("created_at") or 0),
            "updated_at": float(raw.get("updated_at") or 0),
            "last_used_at": float(raw.get("last_used_at") or 0),
            "last_saved_at": float(raw.get("last_saved_at") or 0),
            "saved_bytes": int(raw.get("saved_bytes") or 0),
            "saved_files": int(raw.get("saved_files") or 0),
        }

    def _items(self) -> list[dict]:
        with self._lock:
            if self._cache is not None:
                return self._cache
            data = read_json(self.index_path) or {}
            items = []
            for raw in data.get("items") or []:
                if isinstance(raw, dict) and raw.get("id"):
                    item = self._normalize(raw)
                    if item["id"]:
                        items.append(item)
            self._cache = items
            return items

    def _persist(self, items: list[dict]) -> None:
        with self._lock:
            self._cache = items
            atomic_json(self.index_path, {"version": 1, "items": items})

    def list(self) -> list[dict]:
        with self._lock:
            return [dict(item, roles=list(item["roles"])) for item in self._items()]

    def get(self, ident: str) -> dict | None:
        text = str(ident or "").strip()
        if not text:
            return None
        low = text.lower()
        with self._lock:
            for item in self._items():
                if item["id"] == text or item["name"].lower() == low:
                    return dict(item, roles=list(item["roles"]))
        return None

    def _profile_dir(self, profile_id: str) -> Path:
        return self.root / str(profile_id)

    def work_dir(self, profile_id: str) -> Path:
        return self._profile_dir(profile_id) / "work"

    def out_dir(self, profile_id: str) -> Path:
        return self._profile_dir(profile_id) / "out"

    def _unique_name(self, wanted: str, skip_id: str = "") -> str:
        base = " ".join(str(wanted or "").split())[:40] or self._default_name(
            len(self._items()) + 1)
        names = {
            item["name"].lower() for item in self._items()
            if item["id"] != skip_id
        }
        candidate = base
        index = 2
        while candidate.lower() in names:
            suffix = f" {index}"
            candidate = base[:40 - len(suffix)] + suffix
            index += 1
        return candidate

    # ---------------- 增删改 ----------------
    def create(self, name: str = "", roles: list | None = None) -> dict:
        with self._lock:
            now = time.time()
            profile_id = "pc-" + uuid.uuid4().hex[:10]
            record = self._normalize({
                "id": profile_id,
                "name": self._unique_name(name),
                "roles": roles or [agent_role()],
                "created_at": now,
                "updated_at": now,
            })
            work = self.work_dir(profile_id)
            out = self.out_dir(profile_id)
            work.mkdir(parents=True, exist_ok=True)
            out.mkdir(parents=True, exist_ok=True)
            items = self._items() + [record]
            self._persist(items)
            self.log(profile_id, "create", name=record["name"],
                     roles=record["roles"])
            return dict(record, roles=list(record["roles"]))

    def update(self, ident: str, name: str | None = None,
               roles: list | None = None) -> dict:
        with self._lock:
            items = self._items()
            for index, item in enumerate(items):
                if item["id"] != ident and item["name"].lower() != str(ident).lower():
                    continue
                updated = dict(item)
                if name is not None:
                    updated["name"] = self._unique_name(name, skip_id=item["id"])
                if roles is not None:
                    picked = [str(role) for role in roles if str(role) in ROLES]
                    updated["roles"] = picked or ["main"]
                updated["updated_at"] = time.time()
                items[index] = updated
                self._persist(items)
                self.log(updated["id"], "update", name=updated["name"],
                         roles=updated["roles"])
                return dict(updated, roles=list(updated["roles"]))
        return {}

    def delete(self, ident: str) -> dict:
        with self._lock:
            items = self._items()
            for index, item in enumerate(items):
                if item["id"] != ident and item["name"].lower() != str(ident).lower():
                    continue
                removed = items.pop(index)
                self._persist(items)
                try:
                    _remove_tree(self._profile_dir(removed["id"]))
                except OSError:
                    pass
                return removed
        return {}

    def resolve(self, ident: str = "", role: str = "") -> dict:
        """按显式名称/ID、角色绑定、最近使用的顺序选择档案；没有则新建。"""
        role = role if role in ROLES else agent_role()
        record = self.get(ident) if str(ident or "").strip() else None
        if record is None and str(ident or "").strip():
            # 模型显式写了一个新名字：直接按该名字建一台电脑。
            record = self.create(str(ident), [role])
            return record
        if record is None:
            items = self.list()
            bound = [item for item in items if role in item["roles"]]
            pool = bound or items
            if pool:
                record = max(pool, key=lambda item: item["last_used_at"] or 0)
        if record is None:
            return self.create("", [role])
        with self._lock:
            items = self._items()
            for index, item in enumerate(items):
                if item["id"] == record["id"]:
                    items[index] = dict(item, last_used_at=time.time())
                    self._persist(items)
                    break
        return record

    def touch_saved(self, profile_id: str, size: int, files: int) -> dict:
        with self._lock:
            items = self._items()
            for index, item in enumerate(items):
                if item["id"] != profile_id:
                    continue
                now = time.time()
                updated = dict(item, last_saved_at=now, updated_at=now,
                               saved_bytes=int(size), saved_files=int(files))
                items[index] = updated
                self._persist(items)
                return dict(updated, roles=list(updated["roles"]))
        return {}

    # ---------------- 工作区同步 ----------------
    def export_to_run(self, profile_id: str, work: Path, out: Path) -> dict:
        """把档案的已保存内容导入本次运行目录。"""
        saved_work = self.work_dir(profile_id)
        saved_out = self.out_dir(profile_id)
        size, files = _walk_stats(saved_work)
        if size:
            try:
                free = shutil.disk_usage(str(work.parent)).free
            except OSError:
                free = 0
            if free and size * 2 > free:
                raise RuntimeError(
                    f"电脑档案需要 {size / (1024 ** 3):.1f} GB，"
                    f"当前磁盘仅剩 {free / (1024 ** 3):.1f} GB，"
                    "请清理档案或磁盘后再启动。")
        skipped = 0
        if saved_work.is_dir():
            skipped += _copy_tree(saved_work, work)
        if saved_out.is_dir():
            skipped += _copy_tree(saved_out, out)
        return {"ok": True, "bytes": size, "files": files, "skipped": skipped}

    def import_run(self, profile_id: str, run_root: Path) -> dict:
        """把本次运行的 work/out 保存回档案；work 整体替换，out 合并。"""
        work_src = Path(run_root) / "work"
        out_src = Path(run_root) / "out"
        size, files = _walk_stats(work_src)
        out_size, out_files = _walk_stats(out_src)
        total = size + out_size
        profile_dir = self._profile_dir(profile_id)
        try:
            free = shutil.disk_usage(str(profile_dir)).free
        except OSError:
            free = 0
        if free and total + 256 * 1024 * 1024 > free:
            return {"ok": False, "error": (
                f"保存需要约 {total / (1024 ** 3):.1f} GB，"
                f"磁盘仅剩 {free / (1024 ** 3):.1f} GB。请先清理磁盘。")}
        temp = profile_dir / ".work-new"
        previous = profile_dir / ".work-old"
        try:
            profile_dir.mkdir(parents=True, exist_ok=True)
            for leftover in (temp, previous):
                if leftover.exists():
                    _remove_tree(leftover)
            skipped = _copy_tree(work_src, temp) if work_src.is_dir() else 0
            target = profile_dir / "work"
            if target.exists():
                target.rename(previous)
            temp.rename(target)
            if previous.exists():
                _remove_tree(previous)
            if out_src.is_dir():
                out_target = profile_dir / "out"
                out_target.mkdir(parents=True, exist_ok=True)
                skipped += _copy_tree(out_src, out_target)
        except OSError as exc:
            if not (profile_dir / "work").exists() and previous.exists():
                try:
                    previous.rename(profile_dir / "work")
                except OSError:
                    pass
            return {"ok": False, "error": f"保存电脑档案失败：{exc}"}
        total_size, total_files = _walk_stats(profile_dir / "work")
        total_size += out_size
        total_files += out_files
        record = self.touch_saved(profile_id, total_size, total_files)
        self.log(profile_id, "save", bytes=total_size, files=total_files,
                 skipped=skipped)
        return {"ok": True, "profile": record, "bytes": total_size,
                "files": total_files, "skipped": skipped}

    # ---------------- 状态与摘要 ----------------
    def summary(self, profile_id: str, run_root: Path, started_at: float) -> dict:
        record = self.get(profile_id) or {}
        work = Path(run_root) / "work"
        out = Path(run_root) / "out"
        size, files = _walk_stats(work)
        out_size, out_files = _walk_stats(out)
        changed = 0
        try:
            threshold = float(started_at or 0) - 2
            for root in (work, out):
                for current, dirnames, filenames in os.walk(str(root),
                                                           followlinks=False):
                    base = Path(current)
                    dirnames[:] = [
                        name for name in dirnames
                        if not _is_reparse(base / name)
                    ]
                    for name in filenames:
                        entry = base / name
                        if _is_reparse(entry):
                            continue
                        try:
                            if entry.stat().st_mtime >= threshold:
                                changed += 1
                        except OSError:
                            continue
        except OSError:
            pass
        return {
            "ok": True,
            "profile_id": profile_id,
            "profile_name": record.get("name") or "",
            "bytes": size + out_size,
            "files": files + out_files,
            "changed_files": changed,
            "saved_bytes": int(record.get("saved_bytes") or 0),
            "saved_files": int(record.get("saved_files") or 0),
            "last_saved_at": float(record.get("last_saved_at") or 0),
            "work_bytes": size,
            "out_bytes": out_size,
        }

    def has_changes_since(self, run_root: Path, since: float) -> bool:
        threshold = float(since or 0) - 2
        for root in (Path(run_root) / "work", Path(run_root) / "out"):
            try:
                for current, dirnames, filenames in os.walk(str(root),
                                                           followlinks=False):
                    base = Path(current)
                    dirnames[:] = [
                        name for name in dirnames
                        if not _is_reparse(base / name)
                    ]
                    for name in filenames:
                        entry = base / name
                        if _is_reparse(entry):
                            continue
                        try:
                            if entry.stat().st_mtime >= threshold:
                                return True
                        except OSError:
                            continue
            except OSError:
                continue
        return False

    # ---------------- 日志 ----------------
    def log(self, profile_id: str, event: str, **fields) -> None:
        if not profile_id:
            return
        record = {"time": time.time(), "event": str(event)}
        record.update({key: value for key, value in fields.items()
                       if isinstance(value, (str, int, float, bool, list))})
        try:
            append_jsonl(self._profile_dir(profile_id) / "sessions.jsonl", record)
        except OSError:
            pass

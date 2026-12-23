"""插件生命周期：发现、校验、启停、重载、安装与贡献回滚。"""
from __future__ import annotations

import inspect
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from dataclasses import dataclass, field
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from ... import __version__ as NEXUS_VERSION
from ..config import Config
from ..safety import Safety
from ..store import Store
from ..tools.registry import Registry, Tool
from .manifest import (
    HOOK_EVENTS,
    PluginError,
    PluginManifest,
    empty_manifest,
    folder_id,
    load_manifest,
    version_satisfies,
)

log = logging.getLogger("nexus.plugins")

MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_ZIP_FILES = 2000


@dataclass
class PluginRecord:
    manifest: PluginManifest
    source: str                       # builtin | user
    enabled: bool = False
    state: str = "disabled"           # disabled / ready / running / stopped / failed / waiting
    error: str = ""
    installed_at: float = 0.0
    last_used: float = 0.0
    declared_error: str = ""
    static_registered: bool = False
    loaded: bool = False
    module: Any = None
    ctx: Any = None
    worker: Any = None
    logger: Any = None
    active_context: dict | None = None
    hook_failures: int = 0
    hooks_disabled: bool = False
    service_hooks: dict = field(default_factory=dict)
    contributions: dict = field(default_factory=lambda: {
        "tools": {}, "skills": {}, "prompts": {}, "commands": {},
        "panels": {}, "ui": {}, "hooks": [],
        "surfaces": {}, "settings": {}, "composer_actions": {}, "island_actions": {},
        "right_tabs": {}, "team_presets": {}, "tool_groups": {},
    })

    @property
    def id(self) -> str:
        return self.manifest.id


class PluginManager:
    """一个 Registry 对应一个管理器；内核服务按需注入。"""

    def __init__(self, config: Config, safety: Safety, store: Store | None,
                 registry: Registry):
        self.config = config
        self.safety = safety
        self.store = store
        self.registry = registry
        self._lock = threading.RLock()
        self._records: dict[str, PluginRecord] = {}
        self._services: dict[str, Any] = {
            "config": config,
            "safety": safety,
            "store": store,
            "registry": registry,
            "plugin_manager": self,
        }
        self._ui = {"emit": None, "notify": None, "control": None}
        self._state_path = Path(config.dir) / "plugins_state.json"
        self._state = self._load_state()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._panels: dict[str, tuple[str, str, float]] = {}
        self._depth = threading.local()
        self._discovered = False
        self._hot_sig: dict[str, tuple] | None = None
        # 让 Skills / 其他组件可以从 config 上取到插件技能
        try:
            config.plugin_manager = self
        except Exception:
            pass
        registry.plugins = self

    # ---------------- 路径 ----------------
    @property
    def builtin_dir(self) -> Path:
        return Path(__file__).resolve().parents[2] / "plugins"

    @staticmethod
    def _mkdir(path: Path) -> Path | None:
        try:
            path.mkdir(parents=True, exist_ok=True)
            return path
        except OSError:
            return None

    PLUGIN_ROOT_NAME = "Plugins"

    @property
    def portable_dir(self) -> Path | None:
        """便携版 exe 同级的 Plugins；安装版或源码运行返回 None。"""
        try:
            exe = Path(sys.executable).resolve().parent
        except OSError:
            return None
        if not (exe / "portable.flag").is_file():
            return None
        return self._mkdir(exe / self.PLUGIN_ROOT_NAME)

    @property
    def user_dirs(self) -> list[Path]:
        """插件根目录，放入即扫描；旧 plugins / GameData 目录只读兼容。"""
        paths: list[Path] = []
        portable = self.portable_dir
        if portable is not None:
            paths.append(portable)
        else:
            data_root = self._mkdir(Path(self.config.dir) / self.PLUGIN_ROOT_NAME)
            if data_root is not None:
                paths.append(data_root)
        legacy = self._mkdir(Path(self.config.dir) / "plugins")
        if legacy is not None:
            paths.append(legacy)
        # 兼容早期版本创建过的 GameData，只在已存在时扫描，不再新建。
        try:
            exe_dir = Path(sys.executable).resolve().parent
        except OSError:
            exe_dir = None
        old_dirs = [Path(self.config.dir) / "GameData"]
        if exe_dir is not None:
            old_dirs.append(exe_dir / "GameData")
        for old in old_dirs:
            if old.is_dir():
                paths.append(old)
        out: list[Path] = []
        seen: set[str] = set()
        for path in paths:
            key = os.path.normcase(os.path.abspath(str(path)))
            if key in seen:
                continue
            seen.add(key)
            out.append(path)
        return out

    @property
    def user_dir(self) -> Path:
        """主插件目录（Plugins）。"""
        dirs = self.user_dirs
        if dirs:
            return dirs[0]
        return Path(self.config.dir) / self.PLUGIN_ROOT_NAME

    def data_dir_for(self, pid: str) -> Path:
        path = Path(self.config.dir) / "plugin_data" / pid
        path.mkdir(parents=True, exist_ok=True)
        return path

    # ---------------- 状态 ----------------
    def _load_state(self) -> dict:
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("plugins"), dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {"version": 1, "plugins": {}}

    def _save_state(self) -> None:
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._state, ensure_ascii=False, indent=2),
                           encoding="utf-8")
            os.replace(tmp, self._state_path)
        except OSError:
            log.debug("保存插件状态失败", exc_info=True)

    def _state_item(self, pid: str) -> dict:
        items = self._state.setdefault("plugins", {})
        item = items.get(pid)
        if not isinstance(item, dict):
            item = {}
            items[pid] = item
        return item

    def _is_enabled(self, manifest: PluginManifest) -> bool:
        if manifest.protected:
            return True
        item = self._state_item(manifest.id)
        if "enabled" in item:
            return bool(item.get("enabled"))
        if manifest.builtin:
            return True
        if not self.config.get("plugins.enabled", True):
            return False
        if not self.config.get("plugins.allow_user", True):
            return False
        # 直接放进插件文件夹的第三方插件默认自动加载。
        return bool(self.config.get("plugins.autoload", True))

    # ---------------- 发现 ----------------
    def discover(self, force: bool = False) -> None:
        with self._lock:
            if self._discovered and not force:
                return
            seen: dict[str, PluginRecord] = {}
            for root, source, builtin in self._scan_roots():
                for entry in self._iter_plugin_dirs(root):
                    record = self._load_record(entry, builtin)
                    if record is None:
                        continue
                    old = seen.get(record.id)
                    if old is not None:
                        record.state = "failed"
                        record.error = f"插件 id 重复，已忽略：{entry}"
                        continue
                    existing = self._records.get(record.id)
                    if existing is not None:
                        # 保留运行态，只更新清单与启用状态；reload 会先 deactivate。
                        existing.manifest = record.manifest
                        existing.source = record.source
                        existing.declared_error = record.declared_error
                        was_enabled = existing.enabled
                        existing.enabled = self._is_enabled(record.manifest)
                        existing.installed_at = float(
                            self._state_item(record.id).get("installed_at") or 0)
                        if was_enabled and not existing.enabled and existing.loaded:
                            try:
                                self._deactivate(existing)
                            except Exception:
                                log.debug("停用已移除的插件失败：%s",
                                          record.id, exc_info=True)
                        if record.declared_error and not existing.loaded:
                            existing.state = "failed"
                            existing.error = record.declared_error
                        seen[record.id] = existing
                    else:
                        record.enabled = self._is_enabled(record.manifest)
                        record.installed_at = float(
                            self._state_item(record.id).get("installed_at") or 0)
                        if record.declared_error:
                            record.state = "failed"
                            record.error = record.declared_error
                        seen[record.id] = record
            # 删除已经被移除的用户插件，并停止它的 worker、注销工具
            for pid in list(self._records):
                if pid not in seen:
                    record = self._records.pop(pid, None)
                    if record is not None and (record.loaded or record.worker is not None):
                        try:
                            self._deactivate(record)
                        except Exception:
                            log.debug("移除插件失败：%s", pid, exc_info=True)
            for pid, record in seen.items():
                record.enabled = self._is_enabled(record.manifest)
                self._records[pid] = record
            self._discovered = True

    def _scan_roots(self):
        roots = []
        if self.builtin_dir.is_dir():
            roots.append((self.builtin_dir, "builtin", True))
        for user in self.user_dirs:
            roots.append((user, "user", False))
        return roots

    _SCAN_SKIP = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".idea"}
    _SCAN_DEPTH = 3

    @classmethod
    def _iter_plugin_dirs(cls, root: Path):
        """在插件根下最多 3 层寻找 plugin.json，命中目录即停止下钻。"""
        out: list[Path] = []

        def walk(path: Path, depth: int) -> None:
            try:
                entries = sorted(path.iterdir(), key=lambda p: p.name.lower())
            except OSError:
                return
            for entry in entries:
                if not entry.is_dir():
                    continue
                name = entry.name
                if name.startswith((".", "_")) or name in cls._SCAN_SKIP:
                    continue
                if (entry / "plugin.json").is_file():
                    out.append(entry)
                    continue
                if depth < cls._SCAN_DEPTH:
                    walk(entry, depth + 1)

        walk(root, 1)
        return out

    def _load_record(self, root: Path, builtin: bool) -> PluginRecord | None:
        source = "builtin" if builtin else "user"
        try:
            manifest = load_manifest(root, builtin=builtin)
            record = PluginRecord(manifest=manifest, source=source)
            record.declared_error = ""
            return record
        except PluginError as exc:
            pid = root.name
            manifest = empty_manifest(root, pid, str(exc))
            record = PluginRecord(manifest=manifest, source=source,
                                  declared_error=str(exc))
            return record

    def rescan(self) -> list[dict]:
        self.discover(force=True)
        self.ensure_ready()
        return self.summary()

    # ---------------- 服务注入 ----------------
    def attach_service(self, name: str, service: Any) -> None:
        name = str(name)
        with self._lock:
            self._services[name] = service
        self.ensure_ready()
        with self._lock:
            records = list(self._records.values())
        for record in records:
            for callback in record.service_hooks.pop(name, []):
                try:
                    callback(service)
                except Exception as exc:
                    record.error = f"{type(exc).__name__}: {exc}"
                    log.warning("插件服务回调失败：%s / %s（%s）",
                                record.id, name, exc)

    def set_ui(self, emit=None, notify=None, control=None) -> None:
        self._ui["emit"] = emit
        self._ui["notify"] = notify
        self._ui["control"] = control

    # ---------------- 启动与停止 ----------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._idle_loop, daemon=True,
                                        name="nexus-plugins")
        self._thread.start()

    def shutdown(self) -> None:
        self._stop.set()
        for record in list(self._records.values()):
            try:
                self._deactivate(record)
            except Exception:
                log.debug("停止插件失败：%s", record.id, exc_info=True)

    def ensure_ready(self) -> None:
        """Agent 每轮开始前调用：装配内核插件，启动需要的 worker。"""
        master = bool(self.config.get("plugins.enabled", True))
        self.discover()
        with self._lock:
            records = list(self._records.values())
        for record in self._dependency_order(records):
            if not record.enabled:
                continue
            if record.source == "user" and not master:
                continue
            if record.state == "failed" and record.declared_error:
                continue
            try:
                self._activate(record)
            except Exception as exc:
                try:
                    self._deactivate(record)
                except Exception:
                    pass
                record.state = "failed"
                record.error = f"{type(exc).__name__}: {exc}"
                log.warning("插件装配失败：%s（%s）", record.id, exc)
            if record.manifest.runtime == "subprocess" and record.manifest.activation == "startup":
                try:
                    self._ensure_worker(record)
                except Exception as exc:
                    record.state = "failed"
                    record.error = f"{type(exc).__name__}: {exc}"

    # ---------------- 依赖解析（0.5.0） ----------------
    @staticmethod
    def _version_ok(expr: str, version: str) -> bool:
        if not expr:
            return True
        try:
            return version_satisfies(expr, version)
        except PluginError:
            return False

    def _dep_problems(self, pid: str) -> list[dict]:
        """检查 pid 及其传递依赖：缺失、版本不满足、循环。"""
        problems: list[dict] = []
        seen: set[str] = set()

        def walk(cur: str, chain: list[str]) -> bool:
            rec = self._records.get(cur)
            if rec is None:
                return False
            ok = True
            for dep in rec.manifest.requires_plugins:
                expr = rec.manifest.requires_plugin_versions.get(dep, "")
                target = self._records.get(dep)
                if target is None:
                    problems.append({"id": dep, "plugin": cur, "code": "missing",
                                     "version": expr,
                                     "error": f"缺少依赖插件：{dep}"})
                    ok = False
                    continue
                if expr and not self._version_ok(expr, target.manifest.version):
                    problems.append({"id": dep, "plugin": cur, "code": "version",
                                     "version": expr,
                                     "error": (f"依赖插件 {dep} 版本不满足：需要 {expr}"
                                               f"（当前 {target.manifest.version}）")})
                    ok = False
                if dep in chain:
                    problems.append({"id": dep, "plugin": cur, "code": "cycle",
                                     "version": expr,
                                     "error": f"插件依赖存在循环：{dep}"})
                    ok = False
                    continue
                if dep in seen:
                    continue
                seen.add(dep)
                if not walk(dep, chain + [dep]):
                    ok = False
            return ok

        walk(pid, [pid])
        return problems

    def _topo_deps(self, pid: str) -> list[str]:
        """返回 pid 及全部传递依赖的启用顺序（依赖在前，自身在最后）。"""
        out: list[str] = []
        seen: set[str] = set()

        def visit(cur: str) -> None:
            rec = self._records.get(cur)
            if rec is None or cur in seen:
                return
            seen.add(cur)
            for dep in rec.manifest.requires_plugins:
                visit(dep)
            out.append(cur)

        visit(pid)
        return out

    def _dependent_closure(self, pid: str) -> list[str]:
        """所有（直接或间接）依赖 pid 的插件，最深层在前。"""
        out: list[str] = []
        seen: set[str] = set()

        def walk(cur: str) -> None:
            for rec in self._records.values():
                if rec.id == pid or rec.id in seen:
                    continue
                if cur in rec.manifest.requires_plugins:
                    seen.add(rec.id)
                    walk(rec.id)
                    out.append(rec.id)

        walk(pid)
        return out

    def dependents(self, pid: str) -> list[str]:
        """直接依赖 pid 的已安装插件 id 列表。"""
        self.discover()
        return sorted(r.id for r in self._records.values()
                      if pid in r.manifest.requires_plugins)

    def tree(self) -> dict:
        """以「原版」为根的插件依赖树。"""
        self.discover()
        records = sorted(self._records.values(),
                         key=lambda r: (0 if r.source == "builtin" else 1, r.id))
        by_id = {r.id: r for r in records}
        nodes: dict[str, dict] = {}
        for r in records:
            nodes[r.id] = {**self._summary(r), "kind": "plugin", "children": []}

        def has_cycle(child_id: str, parent_id: str) -> bool:
            cur = parent_id
            seen = {child_id}
            while cur and cur in by_id:
                if cur in seen:
                    return True
                seen.add(cur)
                nxt = None
                for dep in by_id[cur].manifest.requires_plugins:
                    if dep in by_id and dep != cur:
                        nxt = dep
                        break
                cur = nxt
            return False

        root_children: list[dict] = []
        missing_count = 0
        for r in records:
            parent = None
            for dep in r.manifest.requires_plugins:
                if dep in by_id and dep != r.id and not has_cycle(r.id, dep):
                    parent = dep
                    break
            if parent:
                nodes[parent]["children"].append(nodes[r.id])
            else:
                root_children.append(nodes[r.id])

        for r in records:
            for dep in r.manifest.requires_plugins:
                if dep in by_id:
                    continue
                missing_count += 1
                nodes[r.id]["children"].append({
                    "id": dep,
                    "name": dep,
                    "version": r.manifest.requires_plugin_versions.get(dep, ""),
                    "description": "缺少前置依赖插件，尚未安装",
                    "source": "missing",
                    "kind": "missing",
                    "enabled": False,
                    "protected": False,
                    "state": "missing",
                    "depends": [],
                    "dependents": [r.id],
                    "children": [],
                })

        def sort_children(items: list[dict]) -> None:
            items.sort(key=lambda n: (1 if n.get("kind") == "missing" else 0,
                                      0 if n.get("source") == "builtin" else 1,
                                      str(n.get("id") or "")))
            for n in items:
                sort_children(n["children"])

        sort_children(root_children)
        return {
            "ok": True,
            "root": {
                "id": "nexus",
                "kind": "root",
                "name": "原版",
                "version": NEXUS_VERSION,
                "description": "Nexus 内核与内置基础能力",
                "children": root_children,
            },
            "counts": {
                "total": len(records),
                "builtin": sum(1 for r in records if r.source == "builtin"),
                "user": sum(1 for r in records if r.source == "user"),
                "missing": missing_count,
            },
            "dir": str(self.user_dir),
        }

    def _dep_info(self, record: PluginRecord) -> list[dict]:
        out: list[dict] = []
        for dep in record.manifest.requires_plugins:
            expr = record.manifest.requires_plugin_versions.get(dep, "")
            target = self._records.get(dep)
            reason = ""
            if target is None:
                reason = "missing"
            elif not self._version_ok(expr, target.manifest.version):
                reason = "version"
            out.append({
                "id": dep,
                "version": expr,
                "name": target.manifest.name if target is not None else dep,
                "installed": target is not None,
                "enabled": bool(target is not None and target.enabled),
                "satisfied": not reason,
                "reason": reason,
            })
        return out

    def _dependency_order(self, records: list[PluginRecord]) -> list[PluginRecord]:
        by_id = {r.id: r for r in records}
        out: list[PluginRecord] = []
        seen: set[str] = set()
        visiting: set[str] = set()

        def visit(record: PluginRecord) -> None:
            if record.id in seen:
                return
            if record.id in visiting:
                record.state = "failed"
                record.error = "插件依赖存在循环"
                return
            visiting.add(record.id)
            for dep in record.manifest.requires_plugins:
                target = by_id.get(dep)
                if target is None:
                    record.state = "failed"
                    record.error = f"缺少依赖插件：{dep}"
                    continue
                visit(target)
            visiting.discard(record.id)
            seen.add(record.id)
            out.append(record)

        for record in sorted(records, key=lambda r: r.id):
            visit(record)
        return out

    def _activate(self, record: PluginRecord) -> None:
        if not record.enabled:
            return
        if record.state in ("running",) or (record.loaded and record.static_registered):
            if record.manifest.runtime == "subprocess" and record.manifest.activation == "startup":
                worker = record.worker
                if worker is None or not getattr(worker, "alive", lambda: False)():
                    self._ensure_worker(record)
            return
        if not version_satisfies(record.manifest.requires_nexus, NEXUS_VERSION):
            record.state = "failed"
            record.error = (f"需要 Nexus {record.manifest.requires_nexus}，"
                            f"当前 {NEXUS_VERSION}")
            return
        for dep in record.manifest.requires_plugins:
            target = self._records.get(dep)
            if target is None:
                record.state = "failed"
                record.error = f"缺少依赖插件：{dep}"
                return
            expr = record.manifest.requires_plugin_versions.get(dep, "")
            if expr and not self._version_ok(expr, target.manifest.version):
                record.state = "failed"
                record.error = (f"依赖插件 {dep} 版本不满足：需要 {expr}"
                                f"（当前 {target.manifest.version}）")
                return
            if not target.enabled:
                record.state = "failed"
                record.error = f"依赖插件未启用：{dep}"
                return
        for service in record.manifest.requires_services:
            if self._services.get(service) is None:
                record.state = "waiting"
                record.error = f"等待内核服务：{service}"
                return

        record.error = ""
        if not record.static_registered:
            self._register_static(record)
            record.static_registered = True
        if record.manifest.runtime == "inproc":
            self._load_inproc(record)
        record.state = "ready"
        if record.manifest.runtime == "subprocess" and record.manifest.activation == "startup":
            self._ensure_worker(record)
        if record.worker is not None and getattr(record.worker, "alive", lambda: False)():
            record.state = "running"
        log.info("插件已装配：%s（%s，%d 个工具）",
                 record.id, record.manifest.runtime,
                 len(record.contributions.get("tools") or {}))

    def _deactivate(self, record: PluginRecord) -> None:
        worker = record.worker
        record.worker = None
        if worker is not None:
            try:
                worker.stop()
            except Exception:
                log.debug("停止插件进程失败：%s", record.id, exc_info=True)
        module = record.module
        ctx = record.ctx
        if module is not None:
            teardown = getattr(module, "teardown", None)
            if callable(teardown):
                try:
                    teardown(ctx)
                except Exception:
                    log.debug("插件 teardown 失败：%s", record.id, exc_info=True)
        self.registry.remove_origin(record.id)
        record.contributions = {
            "tools": {}, "skills": {}, "prompts": {}, "commands": {},
            "panels": {}, "ui": {}, "hooks": [],
            "surfaces": {}, "settings": {}, "composer_actions": {}, "island_actions": {},
            "right_tabs": {}, "team_presets": {}, "tool_groups": {},
        }
        record.declared_error = ""
        record.service_hooks.clear()
        record.static_registered = False
        record.loaded = False
        record.ctx = None
        record.module = None
        record.state = "disabled" if not record.enabled else "ready"
        self._remove_module(record.id)
        if self._ui.get("emit"):
            try:
                self._ui["emit"]({"type": "plugins_changed", "plugin": record.id})
            except Exception:
                pass

    def _remove_module(self, pid: str) -> None:
        prefix = "nexus_plugin_" + pid.replace(".", "_")
        for name in [n for n in list(sys.modules) if n == prefix or n.startswith(prefix + ".")]:
            sys.modules.pop(name, None)

    # ---------------- 启停 / 重载 ----------------
    def enable(self, pid: str, auto_deps: bool = True) -> dict:
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": "插件不存在"}
        if record.source == "user" and not self.config.get("plugins.enabled", True):
            return {"ok": False, "error": "第三方插件总开关已关闭，请先在设置中开启"}
        if not self.config.get("plugins.allow_user", True) and record.source == "user":
            return {"ok": False, "error": "设置中已禁止第三方插件"}
        self.discover()
        problems = self._dep_problems(pid)
        hard = [p for p in problems if p.get("code") in ("missing", "version", "cycle")]
        if hard:
            return {"ok": False, "error": hard[0]["error"], "problems": problems}
        auto: list[str] = []
        if auto_deps:
            for dep_id in self._topo_deps(pid):
                if dep_id == pid:
                    continue
                dep_rec = self._records.get(dep_id)
                if dep_rec is not None and not dep_rec.enabled:
                    dep_rec.enabled = True
                    state = self._state_item(dep_id)
                    state["enabled"] = True
                    state.pop("error", None)
                    auto.append(dep_id)
        record.enabled = True
        self._state_item(pid)["enabled"] = True
        self._state_item(pid).pop("error", None)
        self._save_state()
        self.ensure_ready()
        return {"ok": True, "plugin": self._summary(record), "auto_enabled": auto}

    def disable(self, pid: str, cascade: bool = False) -> dict:
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": "插件不存在"}
        if record.manifest.protected:
            return {"ok": False, "error": "默认插件不能停用"}
        self.discover()
        blocked = [d for d in self.dependents(pid)
                   if d in self._records and self._records[d].enabled]
        if blocked and not cascade:
            names = [f"{self._records[d].manifest.name}（{d}）" for d in blocked]
            return {"ok": False,
                    "error": "以下插件依赖它，无法直接停用：" + "、".join(names),
                    "dependents": blocked, "needs_cascade": True}
        cascaded: list[str] = []
        if cascade:
            for other in self._dependent_closure(pid):
                other_rec = self._records.get(other)
                if other_rec is None or not other_rec.enabled or other_rec.manifest.protected:
                    continue
                other_rec.enabled = False
                self._state_item(other)["enabled"] = False
                self._deactivate(other_rec)
                other_rec.state = "disabled"
                cascaded.append(other)
        record.enabled = False
        self._state_item(pid)["enabled"] = False
        self._save_state()
        self._deactivate(record)
        record.state = "disabled"
        return {"ok": True, "plugin": self._summary(record),
                "disabled_dependents": cascaded}

    def reload(self, pid: str) -> dict:
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": "插件不存在"}
        was_enabled = record.enabled
        self._deactivate(record)
        self._clear_plugin_bytecode(record)
        self.discover(force=True)
        record = self._record(pid) or record
        record.enabled = was_enabled
        if was_enabled:
            self.ensure_ready()
        return {"ok": True, "plugin": self._summary(record)}

    def _clear_plugin_bytecode(self, record: PluginRecord) -> None:
        """清掉插件目录里的字节码缓存，避免同尺寸改动被旧 .pyc 覆盖。"""
        if record.manifest.runtime != "subprocess":
            return
        root = Path(record.manifest.root)
        if not root.is_dir():
            return
        try:
            caches = list(root.rglob("__pycache__"))
        except OSError:
            return
        for path in caches:
            shutil.rmtree(path, ignore_errors=True)

    def _record(self, pid: str) -> PluginRecord | None:
        self.discover()
        return self._records.get(str(pid))

    # ---------------- 注册 ----------------
    def _register_static(self, record: PluginRecord) -> None:
        manifest = record.manifest
        for spec in manifest.tools:
            self._register_tool(record, dict(spec), handler=None)
        for spec in manifest.skills:
            self._register_skill(record, dict(spec))
        for spec in manifest.prompts:
            self._register_prompt(record, dict(spec))
        for spec in manifest.commands:
            self._register_command(record, dict(spec), handler=None)
        for spec in manifest.panels:
            self._register_panel(record, dict(spec))
        for spec in manifest.ui:
            self._register_ui(record, dict(spec))
        for event in manifest.hooks:
            self._register_hook(record, event, handler=None)
        self._register_contributions(record)

    def _register_contributions(self, record: PluginRecord) -> None:
        """登记声明式贡献（表面挂载 / 设置页 / 输入框动作 / 右侧标签 / 团队预设 / 工具组）。

        第三方插件必须在 permissions 里声明对应权限；replace / hide 内置表面还需在条目里
        显式写 override=true。不合法的条目由 manifest 归一化时跳过并写入 declared_error。
        """
        contrib = record.manifest.contributions or {}
        issues = list(contrib.get("issues") or [])
        perms = set(record.manifest.permissions or [])
        builtin = record.manifest.builtin

        def allow(perm: str) -> bool:
            if builtin or perm in perms:
                return True
            issues.append(f"缺少权限声明 {perm}，已忽略该组贡献")
            return False

        ui_ok = allow("surfaces")
        if ui_ok:
            for item in contrib.get("surfaces") or []:
                key = f"{item['surface']}:{item['id']}"
                record.contributions["surfaces"][key] = dict(item)
            for item in contrib.get("settings") or []:
                record.contributions["settings"][item["id"]] = dict(item)
            for item in contrib.get("composer_actions") or []:
                record.contributions["composer_actions"][f"{item.get('surface', 'composer')}:{item['id']}"] = dict(item)
            for item in contrib.get("island_actions") or []:
                record.contributions["island_actions"][item["id"]] = dict(item)
            for item in contrib.get("right_tabs") or []:
                record.contributions["right_tabs"][item["id"]] = dict(item)
        if allow("team"):
            for item in contrib.get("team_presets") or []:
                record.contributions["team_presets"][item["id"]] = dict(item)
        if allow("tools"):
            for item in contrib.get("tool_groups") or []:
                for tool in item.get("tools") or []:
                    record.contributions["tool_groups"].setdefault(item["surface"], [])
                    if tool not in record.contributions["tool_groups"][item["surface"]]:
                        record.contributions["tool_groups"][item["surface"]].append(tool)
        if issues:
            record.declared_error = "；".join(issues)[:800]
            log.info("插件 %s 的贡献声明有被忽略的条目：%s", record.id, record.declared_error)

    def _load_inproc(self, record: PluginRecord) -> None:
        if record.loaded:
            return
        from .context import PluginContext

        module = self._load_module(record)
        record.module = module
        ctx = PluginContext(self, record)
        record.ctx = ctx
        setup = getattr(module, "setup", None)
        if callable(setup):
            setup(ctx)
        record.loaded = True

    def _load_module(self, record: PluginRecord):
        import importlib.util
        from importlib.machinery import SourcelessFileLoader

        path = record.manifest.entry_path
        name = "nexus_plugin_" + record.id.replace(".", "_")
        self._remove_module(record.id)
        root = str(record.manifest.root)
        added = root not in sys.path
        if added:
            sys.path.insert(0, root)
        try:
            if path.suffix.lower() == ".pyc":
                loader = SourcelessFileLoader(name, str(path))
                spec = importlib.util.spec_from_loader(name, loader, origin=str(path))
            else:
                spec = importlib.util.spec_from_file_location(
                    name, str(path), submodule_search_locations=[root])
            if spec is None or spec.loader is None:
                raise PluginError(f"无法加载插件入口：{path}")
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            return module
        finally:
            if added:
                try:
                    sys.path.remove(root)
                except ValueError:
                    pass

    def register_dynamic_tool(self, record: PluginRecord, name: str, description: str,
                              parameters: dict | None, handler=None,
                              *, needs_confirm: bool = False, tag: str = "plugin",
                              read_only: bool = False, control: bool = False,
                              interactive: bool = False, timeout: float = 0.0,
                              activity: str = ""):
        spec = {
            "name": str(name or "").strip().lower(),
            "description": str(description or "")[:4000],
            "parameters": parameters or {"type": "object", "properties": {}},
            "needs_confirm": bool(needs_confirm),
            "read_only": bool(read_only),
            "control": bool(control),
            "interactive": bool(interactive),
            "timeout": float(timeout or 0),
            "activity": str(activity or "")[:40],
        }
        self._register_tool(record, spec, handler=handler, tag=tag)
        return ("tool", spec["name"])

    def _register_tool(self, record: PluginRecord, spec: dict, handler=None,
                       tag: str = "plugin") -> str:
        name = str(spec.get("name") or "").strip().lower()
        if not name:
            raise PluginError("工具缺少 name")
        timeout = float(spec.get("timeout") or 0)
        if handler is None:
            def proxy(args: dict, _pid=record.id, _name=name, _timeout=timeout) -> dict:
                return self.call_tool(_pid, _name, args)
            handler = proxy
        tool = Tool(
            name=name,
            description=str(spec.get("description") or ""),
            parameters=spec.get("parameters") or {"type": "object", "properties": {}},
            handler=handler,
            needs_confirm=bool(spec.get("needs_confirm")),
            tag=tag,
            origin=record.id,
            read_only=bool(spec.get("read_only")),
            control=bool(spec.get("control")),
            interactive=bool(spec.get("interactive")),
            timeout=timeout,
            activity=str(spec.get("activity") or "")[:40],
        )
        self.registry.add(tool)
        record.contributions["tools"][name] = {"spec": spec, "handler": handler}
        return name

    def register_dynamic_skill(self, record: PluginRecord, sid: str, name: str,
                               description: str = "", when_to_use: str = "",
                               body: str = ""):
        full = self._register_skill(record, {
            "id": sid, "name": name, "description": description,
            "when_to_use": when_to_use, "body": body,
        })
        return ("skill", full) if full else None

    def _register_skill(self, record: PluginRecord, spec: dict) -> str:
        sid = str(spec.get("id") or "").strip().lower()
        if not sid:
            return ""
        full = f"{record.id}:{sid}"
        record.contributions["skills"][full] = {
            "id": full,
            "name": str(spec.get("name") or sid)[:40] or sid,
            "description": str(spec.get("description") or "")[:300],
            "when_to_use": str(spec.get("when_to_use") or "")[:300],
            "body": str(spec.get("body") or "")[:20000],
            "plugin_id": record.id,
            "plugin_name": record.manifest.name,
        }
        return full

    def register_dynamic_prompt(self, record: PluginRecord, name: str, body: str):
        key = self._register_prompt(record, {"name": name, "body": body})
        return ("prompt", key) if key else None

    def _register_prompt(self, record: PluginRecord, spec: dict) -> str:
        body = str(spec.get("body") or "").strip()
        if not body:
            return ""
        key = str(spec.get("name") or "rules")
        record.contributions["prompts"][key] = {
            "name": f"{record.manifest.name} / {key}"[:80],
            "body": body[:20000],
            "plugin_id": record.id,
            "plugin_name": record.manifest.name,
        }
        return key

    def register_dynamic_command(self, record: PluginRecord, name: str,
                                 description: str = "", parameters: dict | None = None,
                                 handler=None):
        key = self._register_command(record, {
            "name": name, "description": description,
            "parameters": parameters or {"type": "object", "properties": {}},
        }, handler=handler)
        return ("command", key) if key else None

    def _register_command(self, record: PluginRecord, spec: dict, handler=None) -> str:
        name = str(spec.get("name") or "").strip().lower()
        if not name:
            return ""
        if handler is None:
            def proxy(args: dict, _pid=record.id, _name=name) -> dict:
                return self.run_command(_pid, _name, args)
            handler = proxy
        record.contributions["commands"][name] = {
            "plugin_id": record.id,
            "plugin_name": record.manifest.name,
            "name": name,
            "description": str(spec.get("description") or "")[:600],
            "parameters": spec.get("parameters") or {"type": "object", "properties": {}},
            "handler": handler,
        }
        return name

    def register_dynamic_panel(self, record: PluginRecord, panel_id: str, title: str,
                               path: str, height: int = 640):
        key = self._register_panel(record, {
            "id": panel_id, "title": title, "path": path, "height": height,
        })
        return ("panel", key) if key else None

    def register_dynamic_ui(self, record: PluginRecord, ui_id: str, label: str = "",
                            css: str = "", js: str = ""):
        key = self._register_ui(record, {
            "id": ui_id, "label": label, "css": css, "js": js,
        })
        return ("ui", key) if key else None

    def _register_ui(self, record: PluginRecord, spec: dict) -> str:
        ui_id = str(spec.get("id") or "main").strip().lower()
        if not re.match(r"^[a-z][a-z0-9_-]{0,48}$", ui_id):
            return ""
        css = str(spec.get("css") or "")
        js = str(spec.get("js") or "")
        if len(css) > 512 * 1024 or len(js) > 512 * 1024:
            return ""
        if not css.strip() and not js.strip():
            return ""
        record.contributions["ui"][ui_id] = {
            "plugin_id": record.id,
            "plugin_name": record.manifest.name,
            "id": ui_id,
            "label": str(spec.get("label") or ui_id)[:60] or ui_id,
            "css": css,
            "js": js,
        }
        return ui_id

    def _register_panel(self, record: PluginRecord, spec: dict) -> str:
        panel_id = str(spec.get("id") or "main").strip().lower()
        if not panel_id:
            return ""
        path = spec.get("path")
        if isinstance(path, str):
            from .manifest import _safe_path
            try:
                path = _safe_path(record.manifest.root, path)
            except PluginError:
                path = None
        if path is None or not Path(path).is_file():
            return ""
        record.contributions["panels"][panel_id] = {
            "plugin_id": record.id,
            "plugin_name": record.manifest.name,
            "id": panel_id,
            "title": str(spec.get("title") or "Plugin panel")[:60],
            "path": Path(path),
            "width": max(360, min(1600, int(spec.get("width") or 860))),
            "height": max(320, min(1200, int(spec.get("height") or 640))),
            "toolbar": bool(spec.get("toolbar")),
            "icon": str(spec.get("icon") or "")[:8],
        }
        return panel_id

    def register_dynamic_hook(self, record: PluginRecord, event: str, handler):
        key = self._register_hook(record, event, handler=handler)
        return ("hook", key) if key is not None else None

    def _register_hook(self, record: PluginRecord, event: str, handler=None):
        event = str(event or "").strip().lower()
        if event not in HOOK_EVENTS:
            return None
        if handler is None:
            def proxy(payload: dict, _pid=record.id, _event=event) -> dict | None:
                return self._invoke_worker_hook(_pid, _event, payload)
            handler = proxy
        index = len(record.contributions["hooks"])
        record.contributions["hooks"].append({
            "event": event, "handler": handler, "plugin_id": record.id,
        })
        return index

    def revoke(self, record: PluginRecord, token) -> bool:
        """撤销一个动态贡献；插件卸载时仍会按 origin 整体回滚。"""
        if not token:
            return False
        kind, key = token
        if kind == "tool":
            record.contributions["tools"].pop(key, None)
            return self.registry.remove(key)
        if kind == "skill":
            return record.contributions["skills"].pop(key, None) is not None
        if kind == "prompt":
            return record.contributions["prompts"].pop(key, None) is not None
        if kind == "command":
            return record.contributions["commands"].pop(key, None) is not None
        if kind == "panel":
            return record.contributions["panels"].pop(key, None) is not None
        if kind == "ui":
            return record.contributions["ui"].pop(key, None) is not None
        if kind in ("surface", "settings", "composer_action", "island_action",
                    "right_tab", "team_preset", "tool_group"):
            bucket = {
                "surface": "surfaces", "settings": "settings",
                "composer_action": "composer_actions", "island_action": "island_actions",
                "right_tab": "right_tabs", "team_preset": "team_presets",
                "tool_group": "tool_groups",
            }[kind]
            return record.contributions[bucket].pop(key, None) is not None
        return False

    # ---------------- 对外查询 ----------------
    def summary(self) -> list[dict]:
        self.discover()
        records = sorted(self._records.values(),
                         key=lambda r: (0 if r.source == "builtin" else 1, r.id))
        return [self._summary(r) for r in records]

    def _summary(self, record: PluginRecord) -> dict:
        contrib = record.contributions
        declared = record.manifest.contribution_count
        state = record.state
        if not record.enabled:
            state = "disabled"
        elif record.error and state != "waiting":
            state = "failed"
        elif record.worker is not None and getattr(record.worker, "alive", lambda: False)():
            state = "running"
        return {
            "id": record.id,
            "name": record.manifest.name,
            "version": record.manifest.version,
            "description": record.manifest.description,
            "author": record.manifest.author,
            "source": record.source,
            "builtin": record.manifest.builtin,
            "protected": record.manifest.protected,
            "enabled": record.enabled,
            "state": state,
            "error": record.error,
            "activation": record.manifest.activation,
            "runtime": record.manifest.runtime,
            "permissions": list(record.manifest.permissions),
            "requires": {
                "nexus": record.manifest.requires_nexus,
                "plugins": list(record.manifest.requires_plugins),
                "plugin_versions": dict(record.manifest.requires_plugin_versions),
                "services": list(record.manifest.requires_services),
            },
            "depends": self._dep_info(record),
            "dependents": sorted(
                r.id for r in self._records.values()
                if record.id in r.manifest.requires_plugins
            ),
            "contributions": {
                "tools": len(contrib["tools"]) or declared["tools"],
                "skills": len(contrib["skills"]) or declared["skills"],
                "prompts": len(contrib["prompts"]) or declared["prompts"],
                "commands": len(contrib["commands"]) or declared["commands"],
                "panels": len(contrib["panels"]) or declared["panels"],
                "ui": len(contrib["ui"]) or declared["ui"],
                "hooks": len([h for h in contrib["hooks"] if h.get("event")]) or declared["hooks"],
                "surfaces": len(contrib.get("surfaces") or {}) + len(contrib.get("settings") or {})
                + len(contrib.get("composer_actions") or {}) + len(contrib.get("island_actions") or {})
                + len(contrib.get("right_tabs") or {}),
                "team_presets": len(contrib.get("team_presets") or {}),
                "tool_groups": sum(len(v) for v in (contrib.get("tool_groups") or {}).values()),
            },
            "has_panel": bool(contrib["panels"]) or bool(declared["panels"]),
            "has_ui": bool(contrib["ui"]) or bool(declared["ui"]) or bool(contrib.get("surfaces")),
            "declared_error": record.declared_error,
            "path": str(record.manifest.root),
            "data_dir": str(Path(self.config.dir) / "plugin_data" / record.id),
            "installed_at": record.installed_at,
            "last_used": record.last_used,
        }

    def detail(self, pid: str) -> dict:
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": "插件不存在"}
        contrib = record.contributions
        return {
            "ok": True,
            "plugin": self._summary(record),
            "manifest": record.manifest.raw,
            "tools": [
                {"name": name, **{k: v for k, v in item["spec"].items()
                                  if k in ("description", "needs_confirm", "read_only",
                                           "control", "timeout")}}
                for name, item in contrib["tools"].items()
            ],
            "skills": [dict(item) for item in contrib["skills"].values()],
            "prompts": [{"name": item["name"]} for item in contrib["prompts"].values()],
            "commands": [{"name": item["name"], "description": item["description"]}
                         for item in contrib["commands"].values()],
            "panels": [{"id": item["id"], "title": item["title"],
                        "toolbar": bool(item.get("toolbar")),
                        "icon": item.get("icon") or ""}
                       for item in contrib["panels"].values()],
            "ui": [{"id": item["id"], "label": item["label"]}
                   for item in contrib["ui"].values()],
            "hooks": [h["event"] for h in contrib["hooks"] if h.get("event")],
            "contribution_summary": {
                "surfaces": [
                    {"surface": item["surface"], "id": item["id"], "action": item["action"],
                     "title": item.get("title") or ""}
                    for item in (contrib.get("surfaces") or {}).values()
                ],
                "settings": [{"id": item["id"], "title": item["title"]}
                             for item in (contrib.get("settings") or {}).values()],
                "composer_actions": [
                    {"surface": item.get("surface", "composer"), "id": item["id"],
                     "label": item["label"], "action": item["action"]}
                    for item in (contrib.get("composer_actions") or {}).values()
                ],
                "island_actions": [{"id": item["id"], "label": item["label"]}
                                   for item in (contrib.get("island_actions") or {}).values()],
                "right_tabs": [{"id": item["id"], "title": item["title"]}
                               for item in (contrib.get("right_tabs") or {}).values()],
                "team_presets": [{"id": item["id"], "name": item["name"], "kind": item["kind"]}
                                 for item in (contrib.get("team_presets") or {}).values()],
                "tool_groups": dict(contrib.get("tool_groups") or {}),
                "issues": list((record.manifest.contributions or {}).get("issues") or []),
            },
        }

    def skills(self) -> list[dict]:
        self.discover()
        out: list[dict] = []
        for record in self._records.values():
            if not record.enabled or record.state == "failed":
                continue
            for item in record.contributions["skills"].values():
                row = dict(item)
                row.update({
                    "enabled": True,
                    "source": "plugin",
                    "format": "plugin",
                    "path": "",
                    "version": 1,
                })
                out.append(row)
        return sorted(out, key=lambda i: (i.get("plugin_id", ""), i["id"]))

    def prompts(self) -> list[dict]:
        self.discover()
        out: list[dict] = []
        for record in self._records.values():
            if not record.enabled or record.state == "failed":
                continue
            out.extend(dict(item) for item in record.contributions["prompts"].values())
        return sorted(out, key=lambda i: (i.get("plugin_id", ""), i.get("name", "")))

    def commands(self) -> list[dict]:
        self.discover()
        out: list[dict] = []
        for record in self._records.values():
            if not record.enabled or record.state == "failed":
                continue
            for item in record.contributions["commands"].values():
                out.append({
                    "plugin_id": item["plugin_id"],
                    "plugin_name": item["plugin_name"],
                    "name": item["name"],
                    "description": item["description"],
                })
        return sorted(out, key=lambda i: (i["plugin_name"], i["name"]))

    def panels(self, pid: str | None = None) -> list[dict]:
        self.discover()
        out: list[dict] = []
        for record in self._records.values():
            if not record.enabled or record.state == "failed":
                continue
            if pid and record.id != pid:
                continue
            for item in record.contributions["panels"].values():
                out.append({
                    "plugin_id": item["plugin_id"],
                    "plugin_name": item["plugin_name"],
                    "id": item["id"],
                    "title": item["title"],
                    "width": item["width"],
                    "height": item["height"],
                    "toolbar": bool(item.get("toolbar")),
                    "icon": item.get("icon") or "",
                })
        return out

    def panel_meta(self, pid: str, panel_id: str) -> dict | None:
        """返回可在独立窗口打开的面板信息；不可用时返回 None。"""
        record = self._record(pid)
        if record is None or not record.enabled:
            return None
        if record.source == "user" and not self.config.get("plugins.enabled", True):
            return None
        item = record.contributions["panels"].get(panel_id)
        if item is None:
            return None
        return {
            "plugin_id": item["plugin_id"],
            "plugin_name": item["plugin_name"],
            "id": item["id"],
            "title": item["title"],
            "width": item["width"],
            "height": item["height"],
            "toolbar": bool(item.get("toolbar")),
            "icon": item.get("icon") or "",
        }

    def ui_assets(self) -> list[dict]:
        """返回已启用插件对主界面的注入项；第三方插件受总开关约束。"""
        self.discover()
        master = bool(self.config.get("plugins.enabled", True))
        allow_user = bool(self.config.get("plugins.allow_ui", True))
        out: list[dict] = []
        records = sorted(self._records.values(),
                         key=lambda r: (0 if r.source == "builtin" else 1, r.id))
        for record in records:
            if not record.enabled or record.state == "failed":
                continue
            if record.source == "user" and (not master or not allow_user):
                continue
            for item in record.contributions["ui"].values():
                out.append({
                    "plugin_id": item["plugin_id"],
                    "plugin_name": item["plugin_name"],
                    "id": item["id"],
                    "label": item["label"],
                    "css": item["css"],
                    "js": item["js"],
                })
        return out

    def contributions(self) -> dict:
        """聚合已启用插件的声明式贡献（供前端 NexusSlots 挂载与回滚）。"""
        self.discover()
        master = bool(self.config.get("plugins.enabled", True))
        allow_ui = bool(self.config.get("plugins.allow_ui", True))
        out: dict[str, list] = {
            "surfaces": [], "settings": [], "composer_actions": [], "island_actions": [],
            "right_tabs": [], "team_presets": [], "tool_groups": [],
        }
        records = sorted(self._records.values(),
                         key=lambda r: (0 if r.source == "builtin" else 1, r.id))
        for record in records:
            if not record.enabled or record.state == "failed":
                continue
            user = record.source == "user"
            if user and not master:
                continue
            ui_blocked = user and not allow_ui
            meta = {
                "plugin_id": record.id,
                "plugin_name": record.manifest.name,
                "builtin": record.manifest.builtin,
            }
            contrib = record.contributions
            if not ui_blocked:
                for item in (contrib.get("surfaces") or {}).values():
                    out["surfaces"].append({**item, **meta})
                for item in (contrib.get("settings") or {}).values():
                    out["settings"].append({**item, **meta})
                for item in (contrib.get("composer_actions") or {}).values():
                    out["composer_actions"].append({**item, **meta})
                for item in (contrib.get("island_actions") or {}).values():
                    out["island_actions"].append({**item, **meta})
                for item in (contrib.get("right_tabs") or {}).values():
                    out["right_tabs"].append({**item, **meta})
            for item in (contrib.get("team_presets") or {}).values():
                out["team_presets"].append({**item, **meta})
            for surface, tools in (contrib.get("tool_groups") or {}).items():
                out["tool_groups"].append({"surface": surface, "tools": list(tools), **meta})
        return out

    def surface_usage(self) -> dict[str, list[dict]]:
        """统计每个表面当前被哪些插件的贡献占用，用于 plugin_surface 查询与冲突排查。"""
        self.discover()
        usage: dict[str, list[dict]] = {}

        def add(sid: str, row: dict) -> None:
            usage.setdefault(sid, []).append(row)

        for record in sorted(self._records.values(),
                             key=lambda r: (0 if r.source == "builtin" else 1, r.id)):
            if not record.enabled or record.state == "failed":
                continue
            contrib = record.contributions
            base = {"plugin_id": record.id, "plugin_name": record.manifest.name}
            for item in (contrib.get("surfaces") or {}).values():
                add(item["surface"], {**base, "id": item["id"], "action": item["action"],
                                      "title": item.get("title") or ""})
            for item in (contrib.get("settings") or {}).values():
                add("settings.nav", {**base, "id": item["id"], "action": "append",
                                     "title": item.get("title") or ""})
                add("settings.body", {**base, "id": item["id"], "action": "append",
                                      "title": item.get("title") or ""})
            for item in (contrib.get("composer_actions") or {}).values():
                surf = item.get("surface") or "composer"
                add(surf, {**base, "id": item["id"], "action": "append",
                           "title": item.get("label") or ""})
                add(surf + ".actions", {**base, "id": item["id"], "action": "append",
                                        "title": item.get("label") or ""})
            for item in (contrib.get("island_actions") or {}).values():
                add("computer.island", {**base, "id": item["id"], "action": "append",
                                        "title": item.get("label") or ""})
            for item in (contrib.get("right_tabs") or {}).values():
                add("right.tabs", {**base, "id": item["id"], "action": "append",
                                   "title": item.get("title") or ""})
            for item in (contrib.get("team_presets") or {}).values():
                add("team.agent-presets", {**base, "id": item["id"], "action": "append",
                                           "title": item.get("name") or ""})
            for surface, tools in (contrib.get("tool_groups") or {}).items():
                for tool in tools:
                    add(surface, {**base, "id": tool, "action": "append", "title": tool})
        return usage

    def team_presets(self) -> list[dict]:
        """已启用插件提供的团队角色预设。"""
        self.discover()
        if not self.config.get("plugins.enabled", True):
            return []
        out: list[dict] = []
        for record in sorted(self._records.values(),
                             key=lambda r: (0 if r.source == "builtin" else 1, r.id)):
            if not record.enabled or record.state == "failed":
                continue
            for item in (record.contributions.get("team_presets") or {}).values():
                out.append({**item, "plugin_id": record.id, "plugin_name": record.manifest.name})
        return out

    def team_tool_extras(self) -> list[str]:
        """插件追加到团队 Agent 基础工具集的工具名。"""
        self.discover()
        if not self.config.get("plugins.enabled", True):
            return []
        names: list[str] = []
        for record in sorted(self._records.values(),
                             key=lambda r: (0 if r.source == "builtin" else 1, r.id)):
            if not record.enabled or record.state == "failed":
                continue
            for tool in (record.contributions.get("tool_groups") or {}).get("team.tools") or []:
                if tool not in names:
                    names.append(tool)
        return names

    def safe_exclude(self) -> set[str]:
        """安全模式下第三方插件的非只读工具全部隐藏。"""
        out: set[str] = set()
        for record in self._records.values():
            if not record.enabled or record.source != "user":
                continue
            for name, item in record.contributions["tools"].items():
                if not item["spec"].get("read_only"):
                    out.add(name)
        return out

    # ---------------- 调用 ----------------
    def call_tool(self, pid: str, name: str, args: dict | None) -> dict:
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": f"插件不存在：{pid}"}
        if not record.enabled:
            return {"ok": False, "error": f"插件已停用：{record.manifest.name}"}
        item = record.contributions["tools"].get(name)
        if item is None:
            return {"ok": False, "error": f"插件没有这个工具：{name}"}
        if record.manifest.runtime == "inproc":
            handler = item.get("handler")
            if not callable(handler):
                return {"ok": False, "error": "插件工具没有处理函数"}
            record.last_used = time.time()
            try:
                result = handler(args or {})
            except Exception as exc:
                return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            return result if isinstance(result, dict) else {"ok": True, "output": str(result or "")}
        timeout = float(item["spec"].get("timeout") or 120)
        return self._invoke_worker(record, "tool", name, args or {}, timeout)

    def run_command(self, pid: str, name: str, args: dict | None) -> dict:
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": f"插件不存在：{pid}"}
        if not record.enabled:
            return {"ok": False, "error": f"插件已停用：{record.manifest.name}"}
        item = record.contributions["commands"].get(name)
        if item is None:
            return {"ok": False, "error": f"插件没有这个命令：{name}"}
        if record.manifest.runtime == "inproc":
            handler = item.get("handler")
            try:
                result = handler(args or {}) if callable(handler) else None
            except Exception as exc:
                return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            return result if isinstance(result, dict) else {"ok": True, "output": str(result or "")}
        return self._invoke_worker(record, "command", name, args or {}, 60)

    def _invoke_worker(self, record: PluginRecord, kind: str, name: str,
                       args: dict, timeout: float) -> dict:
        depth = int(getattr(self._depth, "value", 0))
        if depth >= 8:
            return {"ok": False, "error": "插件工具调用层级过深（可能存在循环调用）"}
        self._depth.value = depth + 1
        context = self.registry.current_context()
        record.active_context = context
        record.last_used = time.time()
        try:
            worker = self._ensure_worker(record)
            result = worker.invoke(kind, name, args, timeout=timeout)
            if not isinstance(result, dict):
                return {"ok": False, "error": "插件返回格式异常"}
            return result
        except Exception as exc:
            record.error = f"{type(exc).__name__}: {exc}"
            if record.state not in ("waiting",):
                record.state = "failed"
            self._drop_worker(record)
            log.warning("插件调用失败：%s / %s（%s）", record.id, name, exc)
            return {"ok": False, "error": record.error}
        finally:
            record.active_context = None
            self._depth.value = depth

    def _ensure_worker(self, record: PluginRecord):
        if record.manifest.runtime != "subprocess":
            raise PluginError("内置插件不使用子进程")
        worker = record.worker
        if worker is not None and getattr(worker, "alive", lambda: False)():
            return worker
        from .worker_host import PluginWorker

        worker = PluginWorker(self, record)
        record.worker = worker
        worker.start()
        record.state = "running"
        record.error = ""
        return worker

    def _invoke_worker_hook(self, pid: str, event: str, payload: dict) -> dict | None:
        record = self._record(pid)
        if record is None or not record.enabled or record.hooks_disabled:
            return None
        try:
            worker = self._ensure_worker(record)
            result = worker.invoke("hook", event, payload, timeout=1.5)
            return result if isinstance(result, dict) else None
        except Exception:
            self._drop_worker(record)
            return None

    def _drop_worker(self, record: PluginRecord) -> None:
        worker = record.worker
        record.worker = None
        if record.enabled and record.state != "failed":
            record.state = "stopped"
        if worker is not None:
            try:
                worker.stop()
            except Exception:
                log.debug("停止异常插件进程失败：%s", record.id, exc_info=True)

    # ---------------- 钩子 ----------------
    def hook(self, event: str, payload: dict | None = None) -> dict | None:
        if event not in HOOK_EVENTS:
            return None
        self.discover()
        bindings = []
        for record in self._records.values():
            if not record.enabled or record.state == "failed" or record.hooks_disabled:
                continue
            for item in record.contributions["hooks"]:
                if item.get("event") == event:
                    bindings.append((record, item["handler"]))
        if not bindings:
            return None
        current = dict(payload or {})
        changed = False
        context = self.registry.current_context()
        for record, handler in bindings:
            record.active_context = context
            try:
                result = self._call_hook_handler(record, handler, current)
                record.hook_failures = 0
            except Exception:
                record.hook_failures += 1
                if record.hook_failures >= 3:
                    record.hooks_disabled = True
                    log.warning("插件钩子连续失败，本会话停用：%s", record.id)
                continue
            finally:
                record.active_context = None
            if not isinstance(result, dict):
                continue
            if event == "tool_pre":
                if result.get("deny"):
                    return {"deny": True,
                            "reason": str(result.get("reason") or "插件拒绝了这次调用")}
                if isinstance(result.get("args"), dict):
                    current["args"] = result["args"]
                    changed = True
            elif event == "tool_post":
                if isinstance(result.get("result"), dict):
                    current["result"] = result["result"]
                    changed = True
            else:
                # 观察型钩子允许附加字段，但不改变主流程
                continue
        return current if changed else None

    @staticmethod
    def _call_hook_handler(record: PluginRecord, handler, payload: dict):
        if record.manifest.runtime == "subprocess":
            return handler(payload)
        try:
            signature = inspect.signature(handler)
            if len(signature.parameters) >= 2:
                return handler(payload, record.ctx)
        except (TypeError, ValueError):
            pass
        return handler(payload)

    # ---------------- 核心服务桥 ----------------
    def core_call(self, record: PluginRecord, op: str, payload: dict | None) -> dict:
        op = str(op or "")
        payload = payload or {}
        try:
            if op == "config.get":
                return {"ok": True, "value": self._get_plugin_json(
                    record, "config.json", payload.get("key"), payload.get("default"))}
            if op == "config.set":
                self._set_plugin_json(record, "config.json", payload.get("key"),
                                      payload.get("value"))
                return {"ok": True}
            if op == "storage.get":
                return {"ok": True, "value": self._get_plugin_json(
                    record, "storage.json", payload.get("key"), payload.get("default"))}
            if op == "storage.set":
                self._set_plugin_json(record, "storage.json", payload.get("key"),
                                      payload.get("value"))
                return {"ok": True}
            if op == "storage.delete":
                self._delete_plugin_json(record, "storage.json", payload.get("key"))
                return {"ok": True}
            if op == "storage.keys":
                data = self._read_plugin_json(record, "storage.json")
                return {"ok": True, "keys": list(data.keys())}
            if op == "notify":
                title = str(payload.get("title") or record.manifest.name)[:60]
                message = str(payload.get("message") or "")[:500]
                context = record.active_context or {}
                notify = context.get("notify") or self._ui.get("notify")
                if callable(notify):
                    try:
                        notify(title, message)
                    except Exception:
                        pass
                if self._ui.get("emit"):
                    try:
                        self._ui["emit"]({"type": "notify", "title": title,
                                          "message": message})
                    except Exception:
                        pass
                return {"ok": True}
            if op == "ask":
                context = record.active_context or {}
                ask = context.get("ask")
                if not callable(ask):
                    return {"ok": False, "error": "当前环境不支持插件提问"}
                req = {
                    "type": "ask_request",
                    "id": "p" + os.urandom(5).hex(),
                    "question": str(payload.get("question") or "")[:500],
                    "options": [str(x)[:120] for x in (payload.get("options") or [])][:6],
                    "allow_text": bool(payload.get("allow_text", True)),
                }
                context_emit = context.get("emit")
                if callable(context_emit):
                    try:
                        context_emit(req)
                    except Exception:
                        pass
                reply = ask(req)
                if not isinstance(reply, dict) or reply.get("cancelled"):
                    return {"ok": False, "error": "用户没有回答"}
                answer = str(reply.get("answer") or "").strip()
                if not answer and req["options"]:
                    try:
                        answer = req["options"][int(reply.get("option"))]
                    except (TypeError, ValueError, IndexError):
                        pass
                return {"ok": bool(answer), "answer": answer,
                        "error": "" if answer else "用户没有回答"}
            if op == "call_tool":
                name = str(payload.get("name") or "")
                if not name:
                    return {"ok": False, "error": "缺少工具名"}
                tool = self.registry.get(name)
                if tool is None:
                    return {"ok": False, "error": f"未知工具：{name}"}
                if tool.origin == record.id:
                    return {"ok": False,
                            "error": "插件不能在自己的工具里再次调用自己，请直接调用本地函数"}
                if tool.needs_confirm:
                    return {"ok": False,
                            "error": "插件不能调用需要用户确认的工具"}
                context = record.active_context
                token = self.registry.use_context(context) if context else None
                try:
                    return self.registry.dispatch(name, payload.get("args") or {})
                finally:
                    if token is not None:
                        self.registry.reset_context(token)
            if op == "resolve_path":
                path = self.safety.resolve(str(payload.get("path") or ""),
                                           for_write=bool(payload.get("for_write")),
                                           action=str(payload.get("action") or ""))
                return {"ok": True, "path": str(path)}
            if op == "set_control":
                active = bool(payload.get("active"))
                context = record.active_context or {}
                control = context.get("on_control") or self._ui.get("control")
                if callable(control):
                    control(active)
                return {"ok": True}
            if op == "emit":
                data = payload.get("payload")
                if not isinstance(data, dict):
                    return {"ok": False, "error": "事件必须是对象"}
                if data.get("type") not in ("plugin_toast", "plugin_panel_event",
                                            "notify"):
                    return {"ok": False, "error": "不允许的事件类型"}
                if self._ui.get("emit"):
                    data = dict(data)
                    data.setdefault("plugin_id", record.id)
                    self._ui["emit"](data)
                return {"ok": True}
            if op == "log":
                self._logger(record).info("%s", str(payload.get("message") or "")[:2000])
                return {"ok": True}
            if op == "plugin":
                return {"ok": True, "plugin": self._summary(record)}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        return {"ok": False, "error": f"未知核心操作：{op}"}

    def _logger(self, record: PluginRecord):
        if record.logger is not None:
            return record.logger
        logger = logging.getLogger(f"nexus.plugin.{record.id}")
        logger.setLevel(logging.INFO)
        try:
            folder = Path(self.config.log_dir) / "plugins"
            folder.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(folder / f"{record.id}.log",
                                          maxBytes=512 * 1024, backupCount=2,
                                          encoding="utf-8")
            handler.setFormatter(logging.Formatter(
                "%(asctime)s %(levelname)s %(message)s"))
            logger.addHandler(handler)
        except OSError:
            pass
        record.logger = logger
        return logger

    # ---------------- 插件 JSON 存储 ----------------
    def _plugin_json_path(self, record: PluginRecord, name: str) -> Path:
        return self.data_dir_for(record.id) / name

    def _read_plugin_json(self, record: PluginRecord, name: str) -> dict:
        path = self._plugin_json_path(record, name)
        try:
            raw = path.read_text(encoding="utf-8")
            if raw.startswith("enc:v1:"):
                raw = self.config.box.decrypt_text(raw) or ""
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_plugin_json(self, record: PluginRecord, name: str, data: dict) -> None:
        path = self._plugin_json_path(record, name)
        try:
            text = json.dumps(data, ensure_ascii=False, indent=2)
            try:
                text = self.config.box.encrypt_text(text) or text
            except Exception:
                log.warning("插件数据加密失败，写入明文：%s", path)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            log.debug("写入插件数据失败：%s", path, exc_info=True)

    def _get_plugin_json(self, record: PluginRecord, name: str, key, default=None):
        data = self._read_plugin_json(record, name)
        if key in (None, ""):
            return data
        return data.get(str(key), default)

    def _set_plugin_json(self, record: PluginRecord, name: str, key, value) -> None:
        if key in (None, ""):
            return
        data = self._read_plugin_json(record, name)
        data[str(key)] = value
        self._write_plugin_json(record, name, data)

    def _delete_plugin_json(self, record: PluginRecord, name: str, key) -> None:
        data = self._read_plugin_json(record, name)
        data.pop(str(key), None)
        self._write_plugin_json(record, name, data)

    # ---------------- 安装 / 卸载 ----------------
    def install(self, path: str | Path, enable: bool = False,
                target_root: str | Path | None = None,
                resolve_deps: bool = True) -> dict:
        if not self.config.get("plugins.allow_user", True):
            return {"ok": False, "error": "设置中已禁止安装第三方插件"}
        result = self._install_single(path, enable, target_root)
        if not result.get("ok") or not resolve_deps:
            return result
        auto: list[str] = []
        missing: list[str] = []
        self._install_deps_for(Path(path), str(result.get("id") or ""), bool(enable),
                               target_root, auto, missing, set())
        result["auto_installed"] = auto
        result["missing_dependencies"] = missing
        if auto:
            self.discover(force=True)
            if enable:
                self.ensure_ready()
            record = self._records.get(str(result.get("id") or ""))
            if record is not None:
                result["plugin"] = self._summary(record)
        return result

    def _install_single(self, path: str | Path, enable: bool = False,
                        target_root: str | Path | None = None) -> dict:
        self.discover()
        source = Path(path)
        if not source.exists():
            return {"ok": False, "error": f"路径不存在：{source}"}
        tmp = None
        try:
            if source.is_file() and source.suffix.lower() == ".zip":
                tmp = Path(tempfile.mkdtemp(prefix=".nexus-plugin-",
                                            dir=str(self.config.dir)))
                root = self._extract_zip(source, tmp)
            elif source.is_dir():
                root = self._find_plugin_root(source)
            else:
                return {"ok": False, "error": "请选择插件文件夹或 .zip 文件"}
            if root is None:
                return {"ok": False, "error": "没有找到 plugin.json"}
            manifest = load_manifest(root, builtin=False)
            if manifest.id in {r.id for r in self._records.values()
                               if r.source == "builtin"}:
                return {"ok": False, "error": f"不能覆盖内置插件：{manifest.id}"}
            if manifest.id in {r.id for r in self._records.values()
                               if r.source == "user"}:
                return {"ok": False, "error": f"插件已安装：{manifest.id}"}
            dest_root = Path(target_root) if target_root else self.user_dir
            try:
                dest_root.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                return {"ok": False, "error": f"插件目录不可写：{exc}"}
            target = dest_root / manifest.id
            if target.exists():
                return {"ok": False, "error": f"插件目录已存在：{target}"}
            total = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
            if total > MAX_ZIP_BYTES:
                return {"ok": False, "error": "插件目录过大（最多 50MB）"}
            shutil.copytree(
                root, target,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv",
                                              "venv", "node_modules", ".idea"),
            )
            item = self._state_item(manifest.id)
            item["enabled"] = bool(enable)
            item["installed_at"] = time.time()
            item.pop("error", None)
            self._save_state()
            self.discover(force=True)
            self._sync_hot_sig()
            record = self._records.get(manifest.id)
            if enable and record:
                self.ensure_ready()
            return {"ok": True, "id": manifest.id, "name": manifest.name,
                    "enabled": bool(enable),
                    "plugin": self._summary(record) if record else None}
        except (PluginError, OSError, zipfile.BadZipFile) as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)

    # ---------------- 依赖自动安装（同级下载目录 / 插件包目录） ----------------
    def _peek_package_id(self, candidate: Path) -> str:
        try:
            if candidate.is_dir():
                manifest_path = candidate / "plugin.json"
                if not manifest_path.is_file():
                    return ""
                data = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
                folder = candidate.name
            elif candidate.is_file() and candidate.suffix.lower() == ".zip":
                data = None
                folder = candidate.stem
                names: list[str] = []
                with zipfile.ZipFile(candidate) as zf:
                    for name in zf.namelist():
                        clean = name.replace("\\", "/")
                        if clean.endswith("plugin.json") and clean.count("/") <= 3:
                            names.append(clean)
                    names.sort(key=lambda item: item.count("/"))
                    for name in names:
                        try:
                            data = json.loads(zf.read(name).decode("utf-8-sig"))
                        except Exception:
                            continue
                        parts = [p for p in name.split("/") if p]
                        if len(parts) >= 2:
                            folder = parts[-2] or folder
                        break
            else:
                return ""
            if not isinstance(data, dict):
                return ""
            raw_id = str(data.get("id") or "").strip().lower()
            return raw_id or folder_id(folder)
        except Exception:
            return ""

    def _dep_package_candidates(self, source: Path) -> list[Path]:
        parent = source.parent
        out: list[Path] = []
        try:
            for entry in sorted(parent.iterdir(), key=lambda p: p.name.lower()):
                try:
                    if entry.resolve() == source.resolve():
                        continue
                except OSError:
                    continue
                if entry.is_dir() and (entry / "plugin.json").is_file():
                    out.append(entry)
                elif entry.is_file() and entry.suffix.lower() == ".zip":
                    out.append(entry)
        except OSError:
            return out
        return out

    def _install_deps_for(self, source: Path, pid: str, enable: bool,
                          target_root: str | Path | None, auto: list[str],
                          missing: list[str], visited: set[str]) -> None:
        if pid in visited:
            return
        visited.add(pid)
        self.discover()
        record = self._records.get(pid)
        if record is None:
            return
        wanted = list(record.manifest.requires_plugins)
        if not wanted:
            return
        candidates = self._dep_package_candidates(source)
        for dep in wanted:
            if dep in self._records:
                self._install_deps_for(source, dep, enable, target_root,
                                       auto, missing, visited)
                continue
            found: Path | None = None
            for cand in candidates:
                if self._peek_package_id(cand) == dep:
                    found = cand
                    break
            if found is None:
                if dep not in missing:
                    missing.append(dep)
                continue
            res = self._install_single(found, enable, target_root)
            if res.get("ok"):
                dep_id = str(res.get("id") or dep)
                if dep_id not in auto:
                    auto.append(dep_id)
                self._install_deps_for(found, dep_id, enable, target_root,
                                       auto, missing, visited)
            elif dep not in missing:
                missing.append(dep)

    def _find_plugin_root(self, root: Path) -> Path | None:
        if (root / "plugin.json").is_file():
            return root
        for depth in (1, 2):
            matches = list(root.glob("/".join(["*"] * depth) + "/plugin.json"))
            if len(matches) == 1:
                return matches[0].parent
            if len(matches) > 1:
                raise PluginError("压缩包内包含多个插件，请只保留一个")
        return None

    def _extract_zip(self, path: Path, target: Path) -> Path | None:
        total = 0
        count = 0
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    raise PluginError(f"压缩包包含不安全路径：{info.filename}")
                if info.is_dir():
                    continue
                count += 1
                total += int(info.file_size or 0)
                if count > MAX_ZIP_FILES or total > MAX_ZIP_BYTES:
                    raise PluginError("插件压缩包过大（最多 50MB / 2000 个文件）")
                dest = (target / name).resolve()
                try:
                    dest.relative_to(target.resolve())
                except ValueError as exc:
                    raise PluginError(f"压缩包路径越界：{name}") from exc
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
        return self._find_plugin_root(target)

    def uninstall(self, pid: str, keep_data: bool = False,
                  cascade: bool = False) -> dict:
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": "插件不存在"}
        if record.manifest.protected:
            return {"ok": False, "error": "默认插件不能删除"}
        if record.source != "user":
            return {"ok": False, "error": "内置插件不能卸载，可以停用"}
        self.discover()
        users = self.dependents(pid)
        if users and not cascade:
            names = [
                f"{self._records[d].manifest.name}（{d}）" if d in self._records else d
                for d in users
            ]
            return {"ok": False,
                    "error": "以下插件依赖它，请先卸载或停用：" + "、".join(names),
                    "dependents": users, "needs_cascade": True}
        cascaded: list[str] = []
        if cascade:
            for other in self._dependent_closure(pid):
                other_rec = self._records.get(other)
                if other_rec is None or not other_rec.enabled:
                    continue
                other_rec.enabled = False
                self._state_item(other)["enabled"] = False
                self._deactivate(other_rec)
                other_rec.state = "disabled"
                cascaded.append(other)
        record.enabled = False
        self._deactivate(record)
        try:
            shutil.rmtree(record.manifest.root, ignore_errors=True)
            if not keep_data:
                shutil.rmtree(self.data_dir_for(pid), ignore_errors=True)
        except OSError as exc:
            return {"ok": False, "error": f"删除插件失败：{exc}"}
        self._state.setdefault("plugins", {}).pop(pid, None)
        self._save_state()
        self._records.pop(pid, None)
        self._sync_hot_sig()
        return {"ok": True, "disabled_dependents": cascaded}

    # ---------------- 面板 ----------------
    def panel(self, pid: str, panel_id: str) -> dict:
        record = self._record(pid)
        if record is None or not record.enabled:
            return {"ok": False, "error": "插件未启用"}
        if record.source == "user" and not self.config.get("plugins.enabled", True):
            return {"ok": False, "error": "第三方插件总开关已关闭"}
        item = record.contributions["panels"].get(panel_id)
        if item is None:
            return {"ok": False, "error": "面板不存在"}
        try:
            html = Path(item["path"]).read_text(encoding="utf-8-sig")
        except OSError as exc:
            return {"ok": False, "error": f"读取面板失败：{exc}"}
        html = self._inline_panel_assets(record, Path(item["path"]), html)
        token = os.urandom(18).hex()
        self._panels[token] = (pid, panel_id, time.time() + 12 * 3600)
        bridge = self._panel_bridge(token, pid, panel_id)
        root_url = Path(item["path"]).parent.resolve().as_uri() + "/"
        head = f'<base href="{root_url}">'
        import re as _re

        opened = _re.search(r"<head\b[^>]*>", html, _re.I)
        if opened:
            html = html[:opened.end()] + head + bridge + html[opened.end():]
        elif "</head>" in html.lower():
            html = html.replace("</head>", head + bridge + "</head>", 1)
        else:
            html = head + bridge + html
        cache = Path(self.config.dir) / "plugin_panels"
        cache.mkdir(parents=True, exist_ok=True)
        out = cache / f"{pid}-{panel_id}.html"
        try:
            out.write_text(html, encoding="utf-8")
        except OSError as exc:
            return {"ok": False, "error": f"生成面板失败：{exc}"}
        return {"ok": True, "url": out.as_uri(), "html": html, "token": token,
                "title": item["title"], "panel_id": panel_id,
                "width": item["width"], "height": item["height"],
                "icon": item.get("icon") or "",
                "plugin_id": record.id, "plugin_name": record.manifest.name}

    def _inline_panel_assets(self, record: PluginRecord, panel: Path,
                             html: str) -> str:
        """把面板引用的本地 CSS/JS 内联，srcdoc 里也能正常显示。"""
        import re as _re

        root = Path(record.manifest.root).resolve()
        budget = [1024 * 1024]

        def read_asset(raw: str) -> str:
            text = str(raw or "").strip()
            if not text or text.startswith(("http:", "https:", "//", "data:")):
                return ""
            path = (panel.parent / text).resolve()
            try:
                path.relative_to(root)
            except ValueError:
                return ""
            if not path.is_file():
                return ""
            try:
                data = path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                return ""
            budget[0] -= len(data)
            return data if budget[0] >= 0 else ""

        def link(match) -> str:
            tag = match.group(0)
            if "stylesheet" not in tag.lower():
                return tag
            data = read_asset(match.group(1))
            return f"<style>\n{data}\n</style>" if data else tag

        def script(match) -> str:
            data = read_asset(match.group(1))
            return f"<script>\n{data}\n</script>" if data else match.group(0)

        html = _re.sub(
            r'<link\b[^>]*href=["\']([^"\']+)["\'][^>]*>', link, html,
            flags=_re.I)
        html = _re.sub(
            r'<script\b[^>]*src=["\']([^"\']+)["\'][^>]*>\s*</script>', script,
            html, flags=_re.I)
        return html

    @staticmethod
    def _panel_bridge(token: str, pid: str, panel_id: str) -> str:
        return f"""
<script>
(function() {{
  var token = "{token}";
  var seq = 0;
  var pending = {{}};
  function call(action, payload) {{
    return new Promise(function(resolve, reject) {{
      var id = String(++seq) + "-" + Math.random().toString(36).slice(2);
      pending[id] = {{ resolve: resolve, reject: reject }};
      parent.postMessage({{ source: "nexus-plugin", token: token, id: id,
                           action: action, payload: payload || {{}} }}, "*");
      setTimeout(function() {{
        if (pending[id]) {{ delete pending[id]; reject(new Error("timeout")); }}
      }}, 30000);
    }});
  }}
  window.NexusPlugin = {{
    pluginId: "{pid}", panelId: "{panel_id}",
    call: call,
    config: {{
      get: function(k, d) {{ return call("config.get", {{ key: k, default: d }})
        .then(function(r) {{ return r.value; }}); }},
      set: function(k, v) {{ return call("config.set", {{ key: k, value: v }}); }}
    }},
    storage: {{
      get: function(k, d) {{ return call("storage.get", {{ key: k, default: d }})
        .then(function(r) {{ return r.value; }}); }},
      set: function(k, v) {{ return call("storage.set", {{ key: k, value: v }}); }},
      delete: function(k) {{ return call("storage.delete", {{ key: k }}); }}
    }},
    callTool: function(name, args) {{ return call("call_tool", {{ name: name, args: args || {{}} }}); }},
    activity: function(text) {{ return call("activity", {{ text: text }}); }},
    notify: function(title, message) {{ return call("notify", {{ title: title, message: message }}); }}
  }};
  window.addEventListener("message", function(e) {{
    var d = e.data || {{}};
    if (d.source !== "nexus-host") return;
    var slot = pending[d.id];
    if (!slot) return;
    delete pending[d.id];
    if (d.error) slot.reject(new Error(d.error)); else slot.resolve(d.result);
  }});
}})();
</script>
"""

    def panel_call(self, token: str, action: str, payload: dict | None) -> dict:
        item = self._panels.get(str(token))
        if not item or item[2] < time.time():
            return {"ok": False, "error": "面板会话已过期，请重新打开"}
        pid, panel_id, _ = item
        return self._panel_action(pid, panel_id, action, payload)

    def ui_call(self, pid: str, action: str, payload: dict | None) -> dict:
        """主界面注入脚本的调用入口：只允许访问本插件自己的配置与工具。"""
        record = self._record(pid)
        if record is None:
            return {"ok": False, "error": "插件不存在"}
        if not record.enabled:
            return {"ok": False, "error": "插件未启用"}
        if record.source == "user" and (
                not self.config.get("plugins.enabled", True)
                or not self.config.get("plugins.allow_ui", True)):
            return {"ok": False, "error": "设置中已禁止第三方插件修改界面"}
        return self._panel_action(pid, "", action, payload, allow_ready=False)

    def _panel_action(self, pid: str, panel_id: str, action: str,
                      payload: dict | None, allow_ready: bool = True) -> dict:
        record = self._record(pid)
        if record is None or not record.enabled:
            return {"ok": False, "error": "插件未启用"}
        action = str(action or "")
        payload = payload or {}
        if action == "activity":
            text = " ".join(str(payload.get("text") or "").split())[:40]
            if not text:
                return {"ok": False, "error": "缺少 text"}
            emitter = self._ui.get("emit")
            if callable(emitter):
                try:
                    emitter({"type": "activity", "text": text, "plugin": record.id})
                except Exception:
                    log.debug("推送插件活动失败", exc_info=True)
            return {"ok": True}
        if action in ("config.get", "config.set", "storage.get", "storage.set",
                      "storage.delete", "storage.keys", "notify", "log", "plugin"):
            return self.core_call(record, action, payload)
        if action == "call_tool":
            name = str(payload.get("name") or "")
            item_tool = record.contributions["tools"].get(name)
            if item_tool is None:
                return {"ok": False, "error": "只能调用本插件自己的工具"}
            return self.call_tool(pid, name, payload.get("args") or {})
        if action == "ready" and allow_ready:
            return {"ok": True, "plugin": self._summary(record),
                    "panel": panel_id}
        return {"ok": False, "error": f"面板不支持该操作：{action}"}

    # ---------------- 空闲回收 ----------------
    def _reap_idle(self, idle_seconds: int | None = None,
                   now: float | None = None) -> int:
        if not self.config.get("plugins.enabled", True):
            return 0
        if idle_seconds is None:
            try:
                idle_seconds = max(30, int(self.config.get("plugins.idle_seconds") or 180))
            except (TypeError, ValueError):
                idle_seconds = 180
        now = time.time() if now is None else now
        stopped = 0
        for record in list(self._records.values()):
            worker = record.worker
            if worker is None:
                continue
            try:
                busy = bool(getattr(worker, "busy", False))
                alive = bool(getattr(worker, "alive", lambda: False)())
            except Exception:
                continue
            if not alive:
                record.worker = None
                if record.enabled:
                    record.state = "stopped"
                continue
            if busy:
                continue
            last = max(float(record.last_used or 0),
                       float(getattr(worker, "started_at", 0) or 0))
            if now - last < idle_seconds:
                continue
            try:
                worker.stop()
            except Exception:
                log.debug("空闲停止插件失败：%s", record.id, exc_info=True)
            record.worker = None
            if record.enabled:
                record.state = "stopped"
            stopped += 1
            log.info("插件空闲退出：%s", record.id)
        return stopped

    def _idle_loop(self) -> None:
        tick = 0
        while not self._stop.wait(2):
            tick += 1
            if tick % 8 == 0:
                self._reap_idle()
            if tick % 2 == 0 and self.config.get("plugins.hot_reload", True):
                try:
                    self._hot_reload_tick()
                except Exception:
                    log.debug("插件热加载检查失败", exc_info=True)

    # ---------------- 热加载 ----------------
    _HOT_SUFFIXES = {".py", ".json", ".html", ".htm", ".css", ".js", ".md", ".txt"}
    _HOT_SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".idea"}

    def _plugin_files_sig(self) -> dict[str, tuple]:
        """所有插件根目录的轻量指纹：插件目录 + 顶层 zip。"""
        sig: dict[str, tuple] = {}
        for root in self.user_dirs:
            for entry in self._iter_plugin_dirs(root):
                key = os.path.normcase(os.path.abspath(str(entry)))
                files = []
                try:
                    paths = list(entry.rglob("*"))
                except OSError:
                    continue
                for path in paths:
                    if not path.is_file() or path.suffix.lower() not in self._HOT_SUFFIXES:
                        continue
                    parts = set(path.relative_to(entry).parts[:-1])
                    if parts & self._HOT_SKIP_DIRS:
                        continue
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    files.append((str(path.relative_to(entry)),
                                  stat.st_mtime_ns, stat.st_size))
                sig[key] = tuple(sorted(files))
            try:
                zips = list(root.glob("*.zip"))
            except OSError:
                zips = []
            for zpath in zips:
                try:
                    stat = zpath.stat()
                except OSError:
                    continue
                key = os.path.normcase(os.path.abspath(str(zpath)))
                sig[key] = ("zip", stat.st_mtime_ns, stat.st_size)
        return sig

    def _record_by_root(self, path: str | Path) -> PluginRecord | None:
        target = os.path.normcase(os.path.abspath(str(path)))
        for record in list(self._records.values()):
            if os.path.normcase(os.path.abspath(str(record.manifest.root))) == target:
                return record
        return None

    def _emit_plugins_changed(self) -> None:
        emit = self._ui.get("emit")
        if not emit:
            return
        try:
            emit({"type": "plugins_changed"})
        except Exception:
            pass

    def _notify_ui(self, title: str, message: str = "") -> None:
        emit = self._ui.get("emit")
        if not emit:
            return
        try:
            emit({"type": "notify", "title": title, "message": message})
        except Exception:
            pass

    def _install_dropped_zips(self, zips: list[Path]) -> None:
        """插件文件夹顶层的 zip 自动安装并归档，做到放入即用。"""
        for zpath in zips:
            root = zpath.parent
            try:
                result = self.install(zpath, enable=True, target_root=root)
            except Exception as exc:
                result = {"ok": False, "error": str(exc)}
            if not result.get("ok"):
                log.warning("自动安装插件失败：%s（%s）", zpath, result.get("error"))
                self._notify_ui("插件自动安装失败",
                                f"{zpath.name}：{result.get('error') or '未知错误'}")
                continue
            done = root / ".installed"
            try:
                done.mkdir(parents=True, exist_ok=True)
                shutil.move(str(zpath),
                            str(done / f"{zpath.stem}-{int(time.time())}.zip"))
            except OSError:
                log.debug("归档插件压缩包失败：%s", zpath, exc_info=True)
            self._notify_ui("插件已自动安装",
                            str(result.get("name") or zpath.stem))

    def _hot_reload_tick(self) -> None:
        """插件文件夹变化后自动加载、启用、重载；正在调用时顺延。"""
        current = self._plugin_files_sig()
        if self._hot_sig is None:
            self._hot_sig = current
            return
        last = self._hot_sig
        changed = [key for key in set(current) | set(last)
                   if last.get(key) != current.get(key)]
        if not changed:
            self._hot_sig = current
            return
        for key in changed:
            if key.lower().endswith(".zip"):
                continue
            record = self._record_by_root(key)
            if record is None or not record.enabled:
                continue
            worker = record.worker
            if worker is not None and getattr(worker, "busy", False):
                # 有调用正在执行，保留旧指纹，下一轮再处理
                return
        self._hot_sig = current
        autoload = (bool(self.config.get("plugins.autoload", True))
                    and bool(self.config.get("plugins.enabled", True))
                    and bool(self.config.get("plugins.allow_user", True)))
        new_zips = [Path(key) for key in changed
                    if key.lower().endswith(".zip")
                    and key in current and key not in last]
        if new_zips and autoload:
            self._install_dropped_zips(new_zips)
        added = [key for key in changed
                 if key in current and key not in last
                 and not key.lower().endswith(".zip")]
        removed = [key for key in changed
                   if key in last and key not in current
                   and not key.lower().endswith(".zip")]
        content_changed = [key for key in changed
                           if key in current and key in last
                           and not key.lower().endswith(".zip")]
        if added or removed or new_zips:
            self.discover(force=True)
        for key in content_changed:
            record = self._record_by_root(key)
            if record is None or record.source != "user" or not record.enabled:
                continue
            try:
                self.reload(record.id)
                log.info("插件文件变化，已热加载：%s", record.id)
            except Exception:
                log.warning("插件热加载失败：%s", record.id, exc_info=True)
                self.discover(force=True)
        if added:
            names = []
            for key in added:
                record = self._record_by_root(key)
                if record is not None and record.source == "user":
                    names.append(record.manifest.name)
            if names:
                self._notify_ui("插件已自动加载", "、".join(names[:5]))
        self.ensure_ready()
        self._sync_hot_sig()
        self._emit_plugins_changed()

    def _sync_hot_sig(self) -> None:
        try:
            self._hot_sig = self._plugin_files_sig()
        except Exception:
            pass

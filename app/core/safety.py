"""安全策略：路径沙箱、危险动作确认令牌、审计。"""
from __future__ import annotations

import contextvars
import os
import secrets
import threading
import time
from pathlib import Path

from .config import Config

# 当前会话的工作区：相对路径、命令目录与文件默认位置都以它为准。
_WORKSPACE: contextvars.ContextVar[str] = contextvars.ContextVar(
    "nexus_workspace", default="")

# 禁止读取的敏感位置（按小写片段匹配）
DENY_READ_PARTS = (
    "\\.ssh", "\\id_rsa", "\\id_ed25519", "\\cookies", "\\login data",
    "\\web data", "\\local state", "\\microsoft\\credentials",
    "\\microsoft\\protect", "\\ntuser.dat",
)


def set_workspace(path: str | None):
    """在工具执行上下文内设置工作区，返回可用于复位的 token。"""
    text = str(path or "").strip()
    if not text:
        return _WORKSPACE.set("")
    try:
        return _WORKSPACE.set(str(Path(text).expanduser().resolve()))
    except OSError:
        return _WORKSPACE.set("")


def reset_workspace(token) -> None:
    try:
        _WORKSPACE.reset(token)
    except (ValueError, RuntimeError):
        pass


def workspace_root() -> Path | None:
    raw = _WORKSPACE.get()
    if not raw:
        return None
    try:
        path = Path(raw)
    except OSError:
        return None
    return path if path.is_dir() else None


class ConfirmDenied(Exception):
    pass


class Safety:
    def __init__(self, config: Config, store=None):
        self.config = config
        self.store = store
        self.home = Path.home().resolve()
        self._tokens: dict[str, tuple[float, str, dict]] = {}
        self._lock = threading.Lock()

    # ---------------- 路径沙箱 ----------------
    def default_dir(self) -> Path:
        """模型未指定路径时的默认目录：优先当前会话工作区。"""
        return workspace_root() or self.config.output_dir

    @staticmethod
    def _workspace_path(workspace: str | None) -> Path | None:
        if workspace is None:
            return workspace_root()
        text = str(workspace or "").strip()
        if not text:
            return None
        try:
            path = Path(text).expanduser().resolve()
        except OSError:
            return None
        return path if path.is_dir() else None

    def write_roots(self, workspace: str | None = None) -> list[Path]:
        roots: list[Path] = []
        ws = self._workspace_path(workspace)
        if ws is not None:
            roots.append(ws)
        roots.extend([
            self.home / "Desktop",
            self.home / "Documents",
            self.home / "Downloads",
            self.home / "Pictures",
            self.config.output_dir,
        ])
        for p in self.config.get("paths.extra_dirs") or []:
            try:
                roots.append(Path(p).expanduser().resolve())
            except OSError:
                continue
        return [r for r in roots if r.exists() or r == self.config.output_dir]

    def read_roots(self, workspace: str | None = None) -> list[Path]:
        roots: list[Path] = []
        ws = self._workspace_path(workspace)
        if ws is not None:
            roots.append(ws)
        roots.extend([self.home, self.config.dir])
        for p in self.config.get("paths.extra_dirs") or []:
            try:
                roots.append(Path(p).expanduser().resolve())
            except OSError:
                continue
        return roots

    @staticmethod
    def _inside(child: Path, parent: Path) -> bool:
        try:
            child.relative_to(parent)
            return True
        except ValueError:
            return False

    def resolve(self, raw: str, for_write: bool = False, action: str = "") -> Path:
        """把用户/模型给的路径变成绝对路径，并做沙箱校验。"""
        text = str(raw or "").strip().strip('"')
        if not text:
            raise PermissionError("路径为空")
        p = Path(os.path.expandvars(os.path.expanduser(text)))
        if not p.is_absolute():
            if for_write:
                p = self.default_dir() / p
            else:
                p = (workspace_root() or self.home) / p
        try:
            p = p.resolve()
        except OSError as e:
            raise PermissionError(f"路径无法解析：{e}") from e

        low = str(p).lower()
        if not for_write and any(part in low for part in DENY_READ_PARTS):
            raise PermissionError("该位置包含敏感凭据，Nexus 不会读取。")

        # 完全访问：文件读写不再限制在固定目录内。读取仍保留凭据目录护栏。
        if str(self.config.get("mode") or "supervised").lower() == "full":
            return p

        roots = self.write_roots() if for_write else self.read_roots()
        target = p if for_write else p
        if not any(self._inside(target, r) or target == r for r in roots):
            allowed = "、".join(str(r) for r in self.write_roots()[:4])
            if for_write:
                label = "允许删除的位置" if action == "delete" else "允许写入的位置"
            else:
                label = "允许读取的位置"
            raise PermissionError(
                f"路径不在允许范围内：{p}\n{label}：{allowed} 等。可在设置中添加目录。"
            )
        return p

    # ---------------- 确认令牌 ----------------
    def issue_confirm(self, action: str, detail: str, payload: dict | None = None, ttl: int = 60) -> dict:
        token = secrets.token_urlsafe(16)
        with self._lock:
            self._tokens[token] = (time.time() + ttl, action, payload or {})
        self.audit("confirm_request", {"action": action, "detail": detail, "ttl": ttl})
        return {"token": token, "action": action, "detail": detail, "ttl": ttl}

    def consume(self, token: str) -> dict | None:
        with self._lock:
            item = self._tokens.pop(token, None)
        if not item:
            return None
        expire, action, payload = item
        if time.time() > expire:
            return None
        return {"action": action, "payload": payload}

    def purge(self) -> None:
        now = time.time()
        with self._lock:
            for k in [k for k, v in self._tokens.items() if v[0] < now]:
                self._tokens.pop(k, None)

    # ---------------- 审计 ----------------
    def audit(self, action: str, detail=None, ok: bool = True) -> None:
        if self.store:
            try:
                self.store.audit(action, detail, ok)
            except Exception:
                pass

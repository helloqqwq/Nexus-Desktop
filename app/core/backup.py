"""密码加密的用户数据备份与恢复。

ZIP 中只有一个随机命名的加密数据条目；目录、文件名和内容都在密文内。
外层使用 Argon2id 派生密钥和 AES-256-GCM 认证加密，不使用传统 ZIP 加密。
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
import sqlite3
import stat
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import Config

FORMAT = "NEXUS-VAULT-1"
_ZIP_COMMENT_PREFIX = b"NXV1:"
_ARGON_TIME = 4
_ARGON_MEMORY = 256 * 1024
_ARGON_PARALLELISM = 4
_SALT_BYTES = 16
_NONCE_BYTES = 12
_MAX_PASSWORD = 256
_MAX_PACKAGE = 200 * 1024 * 1024
_MAX_ARCHIVE_FILES = 50000
_MAX_ARCHIVE_ENTRY = 512 * 1024 * 1024
_PENDING_DIR = ".import-pending"
_BACKUP_PREFIX = "pre-import-"
_TRANSACTION_FILE = ".import-transaction.json"
_LAST_IMPORT_FILE = ".import-last.json"
_CORE_NAMES = ("secret.key", "config.dat", "nexus.db", "nexus.db-wal",
               "nexus.db-shm", "memory.dat", "skills_state.json",
               "plugins_state.json", "avatar.png")
_DIR_NAMES = ("skills", "prompts", "plugins", "Plugins", "plugin_data", "files")
_FORBIDDEN_PARTS = {
    "", ".", "..", "logs", "webview", "cache", "caches", "gpucache",
    "code cache", "cache_data", "crashpad", "temp", "tmp",
}


class BackupError(Exception):
    """可直接展示给用户的备份/恢复错误。"""


class PasswordError(BackupError):
    """密码错误或备份已被篡改；两者不向调用方作进一步区分。"""


def check_password(password: str, confirm: str | None = None) -> str:
    value = str(password or "")
    if len(value) < 12:
        raise BackupError("密码至少需要 12 个字符，建议使用更长的随机密码")
    if len(value) > _MAX_PASSWORD:
        raise BackupError(f"密码不能超过 {_MAX_PASSWORD} 个字符")
    if confirm is not None and value != str(confirm or ""):
        raise BackupError("两次输入的密码不一致")
    return value


def _derive(password: str, salt: bytes, params: dict) -> bytes:
    from argon2.low_level import Type, hash_secret_raw

    try:
        return hash_secret_raw(
            secret=password.encode("utf-8"),
            salt=salt,
            time_cost=int(params["time"]),
            memory_cost=int(params["memory"]),
            parallelism=int(params["parallelism"]),
            hash_len=32,
            type=Type.ID,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise BackupError("备份包的密钥参数无效") from exc


def _params(raw: bytes) -> tuple[dict, bytes]:
    if not raw.startswith(_ZIP_COMMENT_PREFIX):
        raise BackupError("这不是 Nexus 加密数据备份，或备份头已损坏")
    try:
        data = json.loads(raw[len(_ZIP_COMMENT_PREFIX):].decode("utf-8"))
        params = {
            "time": int(data["t"]), "memory": int(data["m"]),
            "parallelism": int(data["p"]), "salt": str(data["salt"]),
            "entry": str(data["entry"]),
        }
        if data.get("format") != FORMAT:
            raise ValueError("format")
        # 在认证解密前不接受调用方任意提高内存/轮数，避免恶意头部造成 KDF 资源耗尽。
        if (params["time"] != _ARGON_TIME or params["memory"] != _ARGON_MEMORY
                or params["parallelism"] != _ARGON_PARALLELISM):
            raise ValueError("unsupported kdf")
        salt = base64.b64decode(params["salt"], validate=True)
        if len(salt) != _SALT_BYTES:
            raise ValueError("salt")
        entry = params["entry"]
        if not entry.startswith("payload-") or not entry.endswith(".bin"):
            raise ValueError("entry")
        return params, salt
    except BackupError:
        raise
    except Exception as exc:
        raise BackupError("备份包格式无效或已损坏") from exc


def _allowed_rel(rel: PurePosixPath) -> bool:
    parts = [part.lower() for part in rel.parts]
    if not parts or any(part in _FORBIDDEN_PARTS for part in parts[:-1]):
        return False
    name = rel.name.lower()
    if name.startswith((".import-pending", "pre-import-", "backup-", ".")):
        return False
    if name.endswith(("-wal", "-shm", "-journal", ".tmp", ".pyc", ".pyo")):
        return False
    if name in {"nexus.db", "secret.key", "config.dat", "memory.dat",
                "avatar.png", "skills_state.json", "plugins_state.json"}:
        return True
    if parts[0] in {"skills", "prompts", "plugins", "plugins_state.json",
                    "plugin_data", "files", "ui", "data"}:
        return True
    return False


def _allowed_file(root: Path, path: Path) -> bool:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return False
    return _allowed_rel(PurePosixPath(rel.as_posix()))


def _database_snapshot(db_path: Path) -> bytes:
    """使用 SQLite 在线备份接口取得一致性快照，包含已提交的 WAL 内容。"""
    if not db_path.is_file():
        raise BackupError("找不到对话数据库")
    source = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True,
                             timeout=15)
    target = sqlite3.connect(":memory:")
    try:
        source.backup(target)
        rows = target.execute("PRAGMA integrity_check").fetchone()
        if not rows or rows[0] != "ok":
            raise BackupError("对话数据库完整性检查失败，请先修复数据库再导出")
        return target.serialize()
    except sqlite3.Error as exc:
        raise BackupError(f"无法读取对话数据库：{exc}") from exc
    finally:
        target.close()
        source.close()


def collect_user_files(data_dir: Path) -> tuple[dict[str, bytes], dict]:
    """收集可迁移的用户文件；不复制 WebView 缓存、日志、模型和运行时。"""
    root = Path(data_dir).resolve()
    files: dict[str, bytes] = {}
    total = 0
    for base, dirs, names in os.walk(root):
        current = Path(base)
        dirs[:] = [d for d in dirs
                   if not d.startswith((_BACKUP_PREFIX, "backup-", "failed-import-",
                                        ".import-staging-")) and
                   not (current == root and d == _PENDING_DIR) and
                   not (current == root and d.startswith(".")) and
                   d.lower() not in _FORBIDDEN_PARTS and
                   (current != root or d.lower() not in {
                       "logs", "webview", "models", "computer-tools", "cache",
                       "plugin_panels", "__pycache__", "crashpad",
                   })]
        for name in names:
            if name.lower() in {"nexus.db", "secret.key"}:
                continue
            path = current / name
            if not path.is_file() or path.is_symlink() or not _allowed_file(root, path):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            total += size
            if total > _MAX_PACKAGE:
                raise BackupError("用户文件超过 200MB；请先清理输出目录中的大文件后再导出")
            try:
                files[path.relative_to(root).as_posix()] = path.read_bytes()
            except OSError as exc:
                raise BackupError(f"无法读取 {path.name}：{exc}") from exc
    files["nexus.db"] = _database_snapshot(root / "nexus.db")
    return files, {"file_count": len(files), "source_bytes": sum(map(len, files.values()))}


def _safe_rel(name: str) -> PurePosixPath:
    path = PurePosixPath(str(name or "").replace("\\", "/"))
    if (path.is_absolute() or not path.parts or ".." in path.parts or
            any(not part or part in {".", ".."} for part in path.parts)):
        raise BackupError("备份包含不安全的文件路径")
    if len(path.parts) > 20 or len(str(path)) > 500:
        raise BackupError("备份包含过长的文件路径")
    return path


def create_backup(data_dir: Path, destination: Path, password: str,
                  config=None) -> dict:
    password = check_password(password)
    root = Path(data_dir)
    if config is None:
        config = Config(root)
    cfg = config
    files, info = collect_user_files(root)

    # 数据库字段仍用原主密钥加密；主密钥只放在密码加密的清单中。
    master = cfg.box._key
    if not files.get("config.dat"):
        raise BackupError("找不到加密配置")
    providers = (cfg.get("llm.providers") or {})
    portable_keys: dict[str, str] = {}
    try:
        for pid, item in providers.items():
            if not isinstance(item, dict) or not item.get("key"):
                continue
            # 只导出配置中明确保存的 Key，不能把 NEXUS_API_KEY 环境变量
            # 或当前进程临时覆盖的凭据写进备份。
            key = Config._decode_key(str(item["key"]))
            if key:
                portable_keys[str(pid)] = key
    except Exception as exc:
        raise BackupError("无法解密模型 API Key，已取消导出") from exc

    manifest = {
        "format": FORMAT,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "app": "Nexus",
        "master_key": base64.b64encode(master).decode("ascii"),
        "provider_keys": portable_keys,
        "files": {name: base64.b64encode(raw).decode("ascii")
                  for name, raw in files.items()},
    }
    plain = json.dumps(manifest, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    del manifest
    salt = secrets.token_bytes(_SALT_BYTES)
    nonce = secrets.token_bytes(_NONCE_BYTES)
    key = _derive(password, salt, {
        "time": _ARGON_TIME, "memory": _ARGON_MEMORY,
        "parallelism": _ARGON_PARALLELISM,
    })
    aad = json.dumps({
        "format": FORMAT, "t": _ARGON_TIME, "m": _ARGON_MEMORY,
        "p": _ARGON_PARALLELISM, "salt": base64.b64encode(salt).decode("ascii"),
    }, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plain, aad)
    del plain, key

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    entry = "payload-" + secrets.token_hex(12) + ".bin"
    meta = {
        "format": FORMAT, "t": _ARGON_TIME, "m": _ARGON_MEMORY,
        "p": _ARGON_PARALLELISM, "salt": base64.b64encode(salt).decode("ascii"),
        "entry": entry,
    }
    fd, tmp_name = tempfile.mkstemp(dir=str(destination.parent), prefix=".nexus-backup-",
                                    suffix=".tmp")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED,
                             compresslevel=6) as archive:
            info_obj = zipfile.ZipInfo(entry, date_time=time.localtime()[:6])
            info_obj.compress_type = zipfile.ZIP_DEFLATED
            info_obj.external_attr = 0o600 << 16
            archive.writestr(info_obj, nonce + ciphertext)
            archive.comment = _ZIP_COMMENT_PREFIX + json.dumps(
                meta, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        os.replace(tmp, destination)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return {
        "ok": True, "path": str(destination), "size": destination.stat().st_size,
        "files": info["file_count"], "source_bytes": info["source_bytes"],
    }


def inspect_backup(path: Path, password: str) -> dict:
    """只解密和校验清单，不写用户目录；错误密码与篡改统一拒绝。"""
    path = Path(path)
    if not path.is_file():
        raise BackupError("备份文件不存在")
    if path.stat().st_size > _MAX_PACKAGE + 64 * 1024 * 1024:
        raise BackupError("备份文件超过允许的大小")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            params, salt = _params(archive.comment)
            infos = archive.infolist()
            if len(infos) != 1 or infos[0].filename != params["entry"]:
                raise BackupError("备份包含意外条目，已拒绝导入")
            info = infos[0]
            if info.file_size > _MAX_ARCHIVE_ENTRY or info.compress_size > _MAX_PACKAGE:
                raise BackupError("备份条目过大")
            blob = archive.read(info)
    except PasswordError:
        raise
    except BackupError:
        raise
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise BackupError("无法读取备份压缩包，文件可能已损坏") from exc
    if len(blob) <= _NONCE_BYTES + 16:
        raise BackupError("备份数据不完整")
    key = _derive(password, salt, params)
    nonce, ciphertext = blob[:_NONCE_BYTES], blob[_NONCE_BYTES:]
    aad = json.dumps({
        "format": FORMAT, "t": params["time"], "m": params["memory"],
        "p": params["parallelism"], "salt": params["salt"],
    }, separators=(",", ":"), sort_keys=True).encode("utf-8")
    try:
        plain = AESGCM(key).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise PasswordError("密码错误，或备份内容已被修改/损坏") from exc
    finally:
        del key
    try:
        manifest = json.loads(plain.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError("备份清单无效") from exc
    finally:
        del plain
    if manifest.get("format") != FORMAT or not isinstance(manifest.get("files"), dict):
        raise BackupError("不支持的备份版本")
    files = manifest["files"]
    if not (1 <= len(files) <= _MAX_ARCHIVE_FILES):
        raise BackupError("备份文件数量异常")
    total = 0
    for name, encoded in files.items():
        rel = _safe_rel(name)
        if not _allowed_rel(rel):
            raise BackupError(f"备份包含不允许恢复的文件：{rel}")
        if not isinstance(encoded, str):
            raise BackupError("备份文件内容无效")
        total += len(encoded)
        if total > _MAX_PACKAGE * 2:
            raise BackupError("备份解压后过大")
    if "nexus.db" not in files or "config.dat" not in files or "master_key" not in manifest:
        raise BackupError("备份缺少对话数据库、配置或主密钥")
    return manifest


def prepare_import(data_dir: Path, package: Path, password: str) -> dict:
    """验证备份并写入待恢复目录；下次启动、打开数据库前应用。"""
    root = Path(data_dir)
    manifest = inspect_backup(package, password)
    pending = root / _PENDING_DIR
    staging = root / (".import-staging-" + secrets.token_hex(6))
    if pending.exists():
        raise BackupError("已有待导入的数据包，请重启 Nexus 完成导入后再试")
    staging.mkdir(parents=True, exist_ok=False)
    try:
        for name, encoded in manifest["files"].items():
            rel = _safe_rel(name)
            raw = base64.b64decode(encoded, validate=True)
            if len(raw) > _MAX_ARCHIVE_ENTRY:
                raise BackupError("备份中的单个文件过大")
            target = staging.joinpath(*rel.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        master = base64.b64decode(str(manifest["master_key"]), validate=True)
        if len(master) != 32:
            raise BackupError("备份主密钥长度无效")
        provider_keys = manifest.get("provider_keys") or {}
        if not isinstance(provider_keys, dict):
            raise BackupError("备份的 API Key 清单无效")
        _validate_staged_import(staging, master)
        # 直接用当前 Windows 账户的 DPAPI 保护暂存凭据，不依赖可能来自
        # 其他电脑/账户的旧 Nexus secret.key，也不在磁盘保存明文。
        from .secret import dpapi_encrypt

        recovery = dpapi_encrypt(json.dumps({
            "master_key": base64.b64encode(master).decode("ascii"),
            "provider_keys": provider_keys,
        }, ensure_ascii=False).encode("utf-8"))
        (staging / ".recovery").write_bytes(recovery)
        marker = {
            "format": FORMAT,
            "prepared_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "source": Path(package).name,
        }
        (staging / ".import-manifest.json").write_text(
            json.dumps(marker, ensure_ascii=False), encoding="utf-8")
        os.replace(staging, pending)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    count = len(manifest["files"])
    del manifest
    return {"ok": True, "files": count, "restart_required": True,
            "message": "备份验证成功。Nexus 将退出，下次启动时自动恢复数据。"}


def _dpapi_secret_key(master: bytes) -> bytes:
    from .secret import KEY_MAGIC, dpapi_encrypt

    return KEY_MAGIC + dpapi_encrypt(master)


def _validate_staged_import(staging: Path, master: bytes) -> None:
    """在替换真实数据前，验证主密钥、配置和数据库可完成启动迁移。"""
    from .secret import SecretBox

    (staging / "secret.key").write_bytes(_dpapi_secret_key(master))
    box = SecretBox(staging)
    try:
        raw = box.decrypt_bytes((staging / "config.dat").read_bytes())
        config_raw = json.loads(raw.decode("utf-8"))
        if not isinstance(config_raw, dict) or not isinstance(config_raw.get("llm"), dict):
            raise BackupError("备份配置缺少必要结构")
    except BackupError:
        raise
    except Exception as exc:
        raise BackupError("备份配置无法用其主密钥解密") from exc

    db_path = staging / "nexus.db"
    conn = None
    try:
        conn = sqlite3.connect(str(db_path), timeout=15)
        row = conn.execute("PRAGMA integrity_check").fetchone()
        if not row or row[0] != "ok":
            raise BackupError("备份数据库完整性检查失败")
        tables = {str(r[0]) for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        required = {"sessions", "messages", "tool_runs", "files", "meta"}
        if not required.issubset(tables):
            raise BackupError("备份数据库缺少必要的数据表，可能来自不兼容版本")
        if "sessions" in tables:
            cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(sessions)")}
            if not {"id", "title", "created_at", "updated_at"}.issubset(cols):
                raise BackupError("备份数据库的 sessions 表结构不兼容")
        if "messages" in tables:
            cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(messages)")}
            if not {"id", "session_id", "role", "content", "created_at"}.issubset(cols):
                raise BackupError("备份数据库的 messages 表结构不兼容")
    except sqlite3.Error as exc:
        raise BackupError(f"备份数据库无法读取：{exc}") from exc
    finally:
        if conn is not None:
            conn.close()

    # 使用临时副本执行与真实启动相同的 Store 建列和迁移；失败时只影响暂存目录。
    from .config import Config
    from .store import Store

    cfg = Config(staging)
    store = None
    try:
        store = Store(cfg.db_path, cfg.box)
        store.data_stats()
        store.usage_summary()
    except Exception as exc:
        raise BackupError(f"备份数据库与当前版本不兼容：{exc}") from exc
    finally:
        if store is not None:
            store.close()
    # 迁移可能产生 WAL；先 checkpoint，确保单独复制 nexus.db 不丢已提交数据。
    conn = sqlite3.connect(str(db_path), timeout=15)
    try:
        result = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if not result or int(result[0]) != 0:
            raise BackupError("备份数据库的 WAL 检查点未完成")
    except sqlite3.Error as exc:
        raise BackupError(f"备份数据库检查点失败：{exc}") from exc
    finally:
        conn.close()
    wal = staging / "nexus.db-wal"
    if wal.exists() and wal.stat().st_size:
        raise BackupError("备份数据库仍有未合并的 WAL 数据，已停止导入")
    for suffix in ("-wal", "-shm"):
        try:
            (staging / ("nexus.db" + suffix)).unlink()
        except FileNotFoundError:
            pass


def commit_import(data_dir: Path) -> None:
    """Store 已成功打开后，本次导入的自动回滚窗口结束。

    不能永久保留 .import-last.json：否则数周后一次无关的配置/数据库故障，
    可能用导入前的旧副本覆盖用户后来产生的新数据。pre-import 目录仍由用户
    自行保留或清理，这里只删除“允许自动回滚”的记录。
    """
    try:
        (Path(data_dir) / _LAST_IMPORT_FILE).unlink(missing_ok=True)
    except OSError:
        pass


def rollback_last_import(data_dir: Path) -> dict:
    """仅在本次导入后的首次启动中，按事务记录恢复旧数据。"""
    root = Path(data_dir)
    path = root / _LAST_IMPORT_FILE
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not record.get("pending_once"):
            # 旧版本遗留的记录没有一次性窗口标记，禁止用于以后的自动回滚。
            path.unlink(missing_ok=True)
            return {"ok": False, "ignored": True, "error": "没有本次启动可回滚的导入"}
        backup = Path(str(record["rollback"]))
        if not backup.is_dir():
            raise BackupError(f"回滚副本不存在：{backup}")
        roots = record.get("roots") if isinstance(record.get("roots"), dict) else {}
        replace_roots = {name for name, state in roots.items()
                         if state in ("moved", "absent")}
        failed = _restore_backup_files(root, backup, replace_roots)
        if failed:
            return {"ok": False, "backup": str(backup), "failed": failed,
                    "error": "；".join(failed[:8])}
        path.unlink(missing_ok=True)
        return {"ok": True, "backup": str(backup)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _remove_managed_path(path: Path) -> None:
    """删除导入产生的文件/目录；目录联接只删除链接，绝不递归目标。"""
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return
    is_reparse = bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x0400)
    if stat.S_ISDIR(mode):
        if is_reparse:
            os.rmdir(path)
        else:
            shutil.rmtree(path)
    else:
        path.unlink()


def _restore_backup_files(root: Path, backup: Path,
                          replace_roots: set[str] | None = None) -> list[str]:
    """尽力还原托管数据；先清除本次导入已替换/新建的根，避免残留新文件。

    replace_roots 只能包含事务中已成功移走或原本不存在的顶层项。移动失败
    的现有目录不在集合中，不能删除，以免毁掉尚未进入备份的旧数据。
    """
    failed: list[str] = []
    if not backup.is_dir():
        return failed
    for name in sorted(replace_roots or ()):
        if name not in _CORE_NAMES + _DIR_NAMES:
            continue
        target = root / name
        try:
            _remove_managed_path(target)
        except OSError as exc:
            failed.append(f"{name}: {exc}")
    for path in sorted(backup.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if not path.is_file():
            continue
        rel = path.relative_to(backup)
        target = root / rel
        tmp: Path | None = None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                if target.is_dir() and not target.is_symlink():
                    raise OSError(f"目标路径是目录：{target}")
                target.unlink()
            # 从完整备份复制，而不是移动。若恢复中途失败，pre-import 副本
            # 仍然完整，下次启动可以清理半成品后重试。
            tmp = target.with_name(f".nexus-restore-{os.getpid()}-{secrets.token_hex(5)}.tmp")
            shutil.copy2(path, tmp)
            os.replace(tmp, target)
            tmp = None
        except OSError as exc:
            failed.append(f"{rel.as_posix()}: {exc}")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink()
                except OSError:
                    pass
    return failed


def _write_transaction(path: Path, record: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _transaction_roots(tx: dict, backup: Path) -> set[str]:
    roots = tx.get("roots")
    if isinstance(roots, dict):
        return {name for name, state in roots.items()
                if state in ("moved", "absent")}
    # 兼容旧事务：只能清理已经进入备份的顶层项；未移动的现有目录不能删。
    try:
        return {path.name for path in backup.iterdir()}
    except OSError:
        return set()


def _recover_interrupted_import(root: Path) -> dict | None:
    """进程在上次替换途中退出时，先把旧数据从备份目录归位。"""
    path = root / _TRANSACTION_FILE
    if not path.is_file():
        return None
    try:
        tx = json.loads(path.read_text(encoding="utf-8"))
        backup = Path(str(tx["backup"]))
        if not backup.is_dir():
            raise BackupError(f"导入事务备份不存在：{backup}")
        failed = _restore_backup_files(root, backup, _transaction_roots(tx, backup))
        if failed:
            return {"ok": False, "rollback_incomplete": True,
                    "backup": str(backup), "error": "；".join(failed[:8]),
                    "failed": failed}
        path.unlink(missing_ok=True)
        return {"ok": False, "rolled_back": True, "backup": str(backup),
                "error": "检测到上次导入中断，已恢复原有数据；请重新选择备份导入。"}
    except Exception as exc:
        return {"ok": False, "rollback_incomplete": True,
                "error": str(exc), "transaction": str(path)}


def apply_pending_import(data_dir: Path) -> dict | None:
    """在 Config/Store 初始化前调用；成功或失败都不会删除旧数据唯一副本。"""
    root = Path(data_dir)
    interrupted = _recover_interrupted_import(root)
    if interrupted is not None:
        return interrupted
    pending = root / _PENDING_DIR
    marker_path = pending / ".import-manifest.json"
    if not pending.is_dir() or not marker_path.is_file():
        return None
    backup = root / (_BACKUP_PREFIX + time.strftime("%Y%m%d-%H%M%S"))
    transaction = root / _TRANSACTION_FILE
    roots: dict[str, str] = {}
    try:
        # 新一轮导入会取代此前的一次性回滚窗口。
        (root / _LAST_IMPORT_FILE).unlink(missing_ok=True)
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        if marker.get("format") != FORMAT:
            raise BackupError("待导入数据格式无效")
        recovery_path = pending / ".recovery"
        if not recovery_path.is_file():
            raise BackupError("待导入的恢复凭据缺失")
        try:
            from .secret import dpapi_decrypt

            recovery = json.loads(dpapi_decrypt(
                recovery_path.read_bytes()).decode("utf-8"))
            master = base64.b64decode(str(recovery.get("master_key") or ""), validate=True)
            provider_keys = recovery.get("provider_keys") or {}
        except Exception as exc:
            raise BackupError("恢复密码错误或待导入凭据已损坏") from exc
        if len(master) != 32 or not isinstance(provider_keys, dict):
            raise BackupError("待导入恢复凭据无效")

        # 先把现有核心状态移动到可回滚副本，再替换用户目录。即使旧
        # secret.key 无法被当前 DPAPI 解开，也不能在此之前构造 Config。
        backup.mkdir(parents=True, exist_ok=False)
        tx = {"format": FORMAT, "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "backup": str(backup), "roots": roots}
        _write_transaction(transaction, tx)
        for name in _CORE_NAMES + _DIR_NAMES:
            src = root / name
            exists = src.exists() or src.is_symlink()
            if exists and src.is_dir() and not src.is_symlink():
                shutil.move(str(src), str(backup / name))
            elif exists and not src.is_dir():
                shutil.move(str(src), str(backup / name))
            else:
                roots[name] = "absent"
            if name not in roots:
                roots[name] = "moved"
            _write_transaction(transaction, tx)

        for path in pending.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(pending)
            if rel.as_posix() in {".recovery", ".import-manifest.json"}:
                continue
            safe = _safe_rel(rel.as_posix())
            if not _allowed_rel(safe):
                raise BackupError(f"待导入文件不安全：{safe}")
            target = root.joinpath(*safe.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(path, target)

        # 主密钥转由当前 Windows 账户的 DPAPI 保护。
        (root / "secret.key").write_bytes(_dpapi_secret_key(master))
        from .config import Config

        cfg = Config(root)
        for pid, key in provider_keys.items():
            if isinstance(pid, str) and isinstance(key, str) and key:
                cfg.set_provider_key(pid, key, save=False)
        # 备份中的输出目录可能属于另一台电脑或另一个绿色包；不可写时
        # 回到当前数据目录，避免恢复后文件工具全部指向失效路径。
        output = Path(str(cfg.get("paths.output_dir") or ""))
        output_ok = False
        try:
            output.mkdir(parents=True, exist_ok=True)
            probe = output / f".nexus-write-test-{os.getpid()}"
            probe.write_bytes(b"ok")
            probe.unlink()
            output_ok = True
        except OSError:
            output_ok = False
        if not output_ok:
            cfg.set("paths.output_dir", str(root / "files"))
        cfg.save()
        shutil.rmtree(pending, ignore_errors=True)
        transaction.unlink(missing_ok=True)
        (root / _LAST_IMPORT_FILE).write_text(json.dumps({
            "ok": True, "pending_once": True,
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "rollback": str(backup), "roots": roots,
        }, ensure_ascii=False), encoding="utf-8")
        return {"ok": True, "backup": str(backup)}
    except Exception as exc:
        # 未完成的导入包不能在下次启动被自动重试；移到 failed-import 保留。
        failed = root / ("failed-import-" + time.strftime("%Y%m%d-%H%M%S"))
        try:
            if pending.exists():
                os.replace(pending, failed)
        except OSError:
            pass
        replace_roots = {name for name, state in roots.items()
                         if state in ("moved", "absent")}
        restore_failed = (_restore_backup_files(root, backup, replace_roots)
                          if backup.is_dir() else [])
        if restore_failed:
            # 旧文件仍有一部分只存在于 pre-import 目录。绝不能删除该目录或事务标记。
            return {"ok": False, "rollback_incomplete": True,
                    "error": str(exc), "failed_dir": str(failed),
                    "backup": str(backup), "failed": restore_failed}
        if backup.is_dir():
            _remove_managed_path(backup)
        transaction.unlink(missing_ok=True)
        return {"ok": False, "rolled_back": True, "error": str(exc),
                "failed_dir": str(failed)}

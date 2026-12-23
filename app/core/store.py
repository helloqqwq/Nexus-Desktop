"""SQLite 本地历史：会话、消息、工具执行、生成文件、审计。

敏感字段（标题、正文、工具参数、文件路径、审计详情、定时任务）在写入前
用 AES-256-GCM 加密，读取时透明解密；首次启动会把旧的明文记录原地加密，
并通过 VACUUM 重写数据库文件，避免明文残留在空闲页。
"""
from __future__ import annotations

import copy
import json
import logging
import sqlite3
import threading
import time
from pathlib import Path

from .secret import SecretBox

log = logging.getLogger("nexus.store")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT '新对话',
    mode TEXT NOT NULL DEFAULT 'supervised',
    workspace TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    meta TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
CREATE TABLE IF NOT EXISTS tool_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    tool TEXT NOT NULL,
    args TEXT,
    ok INTEGER NOT NULL DEFAULT 0,
    summary TEXT,
    ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    path TEXT NOT NULL,
    name TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT,
    ok INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit(ts);
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    prompt TEXT NOT NULL,
    interval_minutes INTEGER NOT NULL,
    next_run TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_run TEXT,
    last_result TEXT,
    created_at TEXT NOT NULL,
    once INTEGER NOT NULL DEFAULT 0,
    session_id INTEGER
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS file_diffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL DEFAULT 0,
    path TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    before_content TEXT NOT NULL DEFAULT '',
    after_content TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_file_diffs_session ON file_diffs(session_id, message_id, path);
CREATE TABLE IF NOT EXISTS turn_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_turn_summaries_session ON turn_summaries(session_id, message_id, id);
CREATE TABLE IF NOT EXISTS context_recalls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    user_text TEXT NOT NULL DEFAULT '',
    assistant_text TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_context_recalls_session ON context_recalls(session_id, id);
CREATE TABLE IF NOT EXISTS usage_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    message_id INTEGER,
    kind TEXT NOT NULL DEFAULT 'aux',
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    input INTEGER NOT NULL DEFAULT 0,
    output INTEGER NOT NULL DEFAULT 0,
    cache_read INTEGER NOT NULL DEFAULT 0,
    cache_write INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_events_ts ON usage_events(created_at);
"""

# 需要加密的字段：表名 -> 列
_SENSITIVE_COLUMNS = {
    "sessions": ("title", "summary"),
    "messages": ("content", "meta"),
    "tool_runs": ("args", "summary"),
    "files": ("path", "name"),
    "audit": ("detail",),
    "schedules": ("title", "prompt", "last_result"),
    "file_diffs": ("path", "name", "before_content", "after_content"),
    "turn_summaries": ("text",),
    "context_recalls": ("user_text", "assistant_text"),
}
_CRYPTO_VERSION = "1"


class Store:
    def __init__(self, db_path: Path, box: SecretBox):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(db_path)
        self._box = box
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._usage_cache_key = None
        self._usage_cache = None
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA secure_delete=ON")
            self._conn.executescript(SCHEMA)
            self._conn.commit()
            self._ensure_columns()
            self._migrate_plaintext()
            self._migrate_memories()
            self._migrate_usage_ledger()

    def _ensure_columns(self) -> None:
        """为旧数据库补上后加的字段。"""
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(sessions)")}
        if "summary" not in cols:
            self._conn.execute("ALTER TABLE sessions ADD COLUMN summary TEXT DEFAULT ''")
        if "summary_upto" not in cols:
            self._conn.execute("ALTER TABLE sessions ADD COLUMN summary_upto INTEGER DEFAULT 0")
        if "workspace" not in cols:
            self._conn.execute("ALTER TABLE sessions ADD COLUMN workspace TEXT NOT NULL DEFAULT ''")
        if "kind" not in cols:
            # 内部工作区会话（如电脑控制工作区）不计入主对话/历史列表
            self._conn.execute("ALTER TABLE sessions ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
        usage_cols = {row[1] for row in self._conn.execute("PRAGMA table_info(usage_events)")}
        if usage_cols and "message_id" not in usage_cols:
            self._conn.execute("ALTER TABLE usage_events ADD COLUMN message_id INTEGER")
        schedule_cols = {row[1] for row in self._conn.execute("PRAGMA table_info(schedules)")}
        if "once" not in schedule_cols:
            self._conn.execute("ALTER TABLE schedules ADD COLUMN once INTEGER NOT NULL DEFAULT 0")
        if "session_id" not in schedule_cols:
            self._conn.execute("ALTER TABLE schedules ADD COLUMN session_id INTEGER")
        # 旧版本的回滚日志表已废弃，启动时清理。
        self._conn.execute("DROP TABLE IF EXISTS file_journal")
        self._conn.commit()

    def _migrate_plaintext(self) -> None:
        """把旧版本遗留的明文记录加密，并在完成后重写数据库文件。"""
        row = self._conn.execute(
            "SELECT value FROM meta WHERE key='crypto_version'"
        ).fetchone()
        if row and str(row["value"]) == _CRYPTO_VERSION:
            return
        changed = 0
        with self._conn:
            for table, columns in _SENSITIVE_COLUMNS.items():
                rows = self._conn.execute(
                    f"SELECT id,{','.join(columns)} FROM {table}"
                ).fetchall()
                for item in rows:
                    sets, values = [], []
                    for col in columns:
                        value = item[col]
                        if value and not self._box.is_encrypted(value):
                            sets.append(f"{col}=?")
                            values.append(self._box.encrypt_text(value))
                    if sets:
                        values.append(item["id"])
                        self._conn.execute(
                            f"UPDATE {table} SET {','.join(sets)} WHERE id=?", values
                        )
                        changed += 1
            self._conn.execute(
                "INSERT OR REPLACE INTO meta(key,value) VALUES('crypto_version',?)",
                (_CRYPTO_VERSION,),
            )
        if changed:
            try:
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                self._conn.execute("VACUUM")
            except sqlite3.Error:
                pass

    def _migrate_memories(self) -> None:
        """旧版逐条记忆先迁移到 MemoryBook，成功后才删除旧表。"""
        row = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memories'"
        ).fetchone()
        if row is None:
            return
        # 新安装的 SCHEMA 已不再创建该表；只有旧库升级会走到这里。
        from .memory import MemoryBook

        rows = self._conn.execute(
            "SELECT id, text, category FROM memories ORDER BY id ASC"
        ).fetchall()
        book = MemoryBook(Path(self._box.dir), self._box)
        existing = book.read()
        if not existing:
            legacy = []
            for item in rows:
                value = dict(item)
                value["text"] = self._box.decrypt_text(item["text"])
                legacy.append(value)
            book.migrate_legacy(legacy)
        else:
            for item in rows:
                text = self._box.decrypt_text(item["text"]) or ""
                if text and text not in existing:
                    book.append(text, str(item["category"] or "preference"))
                    existing = book.read()
        self._conn.execute("DROP TABLE memories")
        self._conn.commit()

    def _migrate_usage_ledger(self) -> None:
        """把旧版只存在助手消息 meta 中的真实用量复制到独立累计账本。

        仅迁移一次；之后主请求在消息落库时同步写 usage_events。删除会话
        不会删除这份账本，因此“工作以来的总量”不随历史清理而归零。
        """
        row = self._conn.execute(
            "SELECT value FROM meta WHERE key='usage_ledger_version'").fetchone()
        if row and str(row["value"]) == "1":
            return
        rows = self._conn.execute(
            "SELECT id,session_id,meta,created_at FROM messages "
            "WHERE role='assistant' AND meta IS NOT NULL ORDER BY id ASC").fetchall()
        with self._conn:
            for item in rows:
                exists = self._conn.execute(
                    "SELECT 1 FROM usage_events WHERE kind='chat' AND message_id=? LIMIT 1",
                    (item["id"],)).fetchone()
                if exists:
                    continue
                meta_text = self._box.decrypt_text(item["meta"])
                try:
                    meta = json.loads(meta_text) if meta_text else {}
                except json.JSONDecodeError:
                    continue
                usage = meta.get("usage") if isinstance(meta, dict) else None
                if not isinstance(usage, dict):
                    continue
                values = {key: max(0, int(usage.get(key) or 0))
                           for key in ("input", "output", "cache_read", "cache_write")}
                if sum(values.values()) <= 0:
                    continue
                self._conn.execute(
                    "INSERT INTO usage_events(session_id,message_id,kind,provider,model,"
                    "input,output,cache_read,cache_write,total,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (item["session_id"], item["id"], "chat",
                     str(meta.get("provider") or ""), str(meta.get("model") or ""),
                     values["input"], values["output"], values["cache_read"],
                     values["cache_write"], sum(values.values()), item["created_at"]),
                )
            self._conn.execute(
                "INSERT OR REPLACE INTO meta(key,value) VALUES('usage_ledger_version','1')")
        self._usage_cache_key = None

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---------- sessions ----------
    def create_session(self, title: str = "新对话", mode: str = "supervised",
                       workspace: str = "", kind: str = "") -> int:
        now = _now()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO sessions(title, mode, workspace, kind, created_at, updated_at) "
                "VALUES(?,?,?,?,?,?)",
                (self._box.encrypt_text(title or "新对话"), mode,
                 str(workspace or ""), str(kind or ""), now, now),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_internal_session(self, kind: str) -> dict | None:
        """按类型读取内部工作区会话（如 computer），不存在返回 None。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM sessions WHERE kind=? ORDER BY id ASC LIMIT 1",
                (str(kind or ""),),
            ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["title"] = self._box.decrypt_text(item.get("title"))
        return item

    def set_session_workspace(self, session_id: int, workspace: str) -> bool:
        """为还没有工作区的会话补选工作区；已设置过的会话不可更改。"""
        text = str(workspace or "").strip()
        if not text:
            return False
        with self._lock:
            row = self._conn.execute(
                "SELECT workspace FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if row is None or str(row["workspace"] or "").strip():
                return False
            self._conn.execute(
                "UPDATE sessions SET workspace=? WHERE id=?", (text, session_id)
            )
            self._conn.commit()
            return True

    def touch_session(self, session_id: int, title: str | None = None) -> None:
        with self._lock:
            if title:
                self._conn.execute(
                    "UPDATE sessions SET updated_at=?, title=? WHERE id=?",
                    (_now(), self._box.encrypt_text(title), session_id),
                )
            else:
                self._conn.execute("UPDATE sessions SET updated_at=? WHERE id=?", (_now(), session_id))
            self._conn.commit()

    def get_session(self, session_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item["title"] = self._box.decrypt_text(item.get("title"))
        return item

    def get_session_summary(self, session_id: int) -> tuple[str, int]:
        """读取已持久化的上下文摘要与摘要覆盖到的消息 id。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT summary, summary_upto FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
        if not row:
            return "", 0
        return self._box.decrypt_text(row["summary"]) or "", int(row["summary_upto"] or 0)

    def set_session_summary(self, session_id: int, summary: str, upto: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET summary=?, summary_upto=? WHERE id=?",
                (self._box.encrypt_text(summary or ""), int(upto or 0), session_id),
            )
            self._conn.commit()

    def add_turn_summary(self, session_id: int, message_id: int, text: str) -> int:
        """保存一轮对话的一句话摘要，关联该轮最终助手消息 id。"""
        clean = str(text or "").strip()
        if not session_id or not clean:
            return 0
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO turn_summaries(session_id, message_id, text, created_at) "
                "VALUES(?,?,?,?)",
                (int(session_id), int(message_id or 0),
                 self._box.encrypt_text(clean[:240]), _now()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_turn_summaries(self, session_id: int) -> list[dict]:
        """按消息顺序返回该会话每轮的一句话摘要。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, session_id, message_id, text, created_at FROM turn_summaries "
                "WHERE session_id=? ORDER BY message_id ASC, id ASC",
                (int(session_id),),
            ).fetchall()
        out = []
        for row in rows:
            out.append({
                "id": int(row["id"]),
                "session_id": int(row["session_id"]),
                "message_id": int(row["message_id"] or 0),
                "text": self._box.decrypt_text(row["text"]) or "",
                "created_at": row["created_at"],
            })
        return out

    def has_turn_summary(self, session_id: int, message_id: int) -> bool:
        """判断某一轮是否已经生成过摘要。"""
        if not session_id or not message_id:
            return False
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM turn_summaries WHERE session_id=? AND message_id=? LIMIT 1",
                (int(session_id), int(message_id)),
            ).fetchone()
        return row is not None

    def pending_turn_summaries(self, session_id: int, limit: int = 200) -> list[dict]:
        """扫描会话中缺少摘要的完整轮次。

        先只查 id/role 找出没有摘要的助手消息，全部已有摘要时不触发任何解密；
        只取最终助手回答：跳过工具调用中间消息（meta 带 tool_calls 或后紧跟 tool 结果）
        和没有用户提问的孤立消息。
        """
        sid = int(session_id or 0)
        if not sid:
            return []
        with self._lock:
            brief = self._conn.execute(
                "SELECT id, role FROM messages WHERE session_id=? ORDER BY id ASC", (sid,)
            ).fetchall()
            done = {int(r["message_id"] or 0) for r in self._conn.execute(
                "SELECT message_id FROM turn_summaries WHERE session_id=?", (sid,)
            ).fetchall()}
            candidates = [
                int(r["id"]) for idx, r in enumerate(brief)
                if r["role"] == "assistant"
                and int(r["id"]) not in done
                and not (idx + 1 < len(brief) and brief[idx + 1]["role"] == "tool")
            ]
            if not candidates:
                return []
            out: list[dict] = []
            for mid in candidates:
                row = self._conn.execute(
                    "SELECT id, content, meta, created_at FROM messages WHERE id=?", (mid,)
                ).fetchone()
                if row is None:
                    continue
                meta_text = self._box.decrypt_text(row["meta"])
                meta = None
                if meta_text:
                    try:
                        meta = json.loads(meta_text)
                    except json.JSONDecodeError:
                        meta = None
                if isinstance(meta, dict) and (meta.get("tool_calls") or meta.get("system")):
                    continue
                text = (self._box.decrypt_text(row["content"]) or "").strip()
                if not text:
                    continue
                prev = self._conn.execute(
                    "SELECT content FROM messages WHERE session_id=? AND role='user' "
                    "AND id<? ORDER BY id DESC LIMIT 8",
                    (sid, mid),
                ).fetchall()
                last_user = ""
                for item in prev:
                    last_user = (self._box.decrypt_text(item["content"]) or "").strip()
                    if last_user:
                        break
                if not last_user:
                    continue
                out.append({
                    "message_id": mid,
                    "user_text": last_user,
                    "assistant_text": text,
                    "created_at": row["created_at"],
                })
                if len(out) >= int(limit):
                    break
        return out

    def has_context_recall(self, session_id: int, message_id: int) -> bool:
        """该轮原文是否已被手动加入上下文。"""
        if not session_id or not message_id:
            return False
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM context_recalls WHERE session_id=? AND message_id=? LIMIT 1",
                (int(session_id), int(message_id)),
            ).fetchone()
        return row is not None

    def add_context_recall(self, session_id: int, message_id: int,
                           user_text: str, assistant_text: str,
                           created_at: str = "") -> bool:
        """记录一段手动加入上下文的原始对话；已存在时返回 False。"""
        if not session_id or not message_id:
            return False
        if self.has_context_recall(session_id, message_id):
            return False
        stamp = str(created_at or "").strip() or _now()
        with self._lock:
            self._conn.execute(
                "INSERT INTO context_recalls(session_id, message_id, user_text, "
                "assistant_text, created_at) VALUES(?,?,?,?,?)",
                (int(session_id), int(message_id),
                 self._box.encrypt_text(str(user_text or "")),
                 self._box.encrypt_text(str(assistant_text or "")), stamp),
            )
            self._conn.commit()
        return True

    def get_turn_summary(self, session_id: int, message_id: int) -> str:
        """取某一轮的一句话摘要，用于历史对话信息的任务摘要展示。"""
        if not session_id or not message_id:
            return ""
        with self._lock:
            row = self._conn.execute(
                "SELECT text FROM turn_summaries WHERE session_id=? AND message_id=? "
                "ORDER BY id DESC LIMIT 1",
                (int(session_id), int(message_id)),
            ).fetchone()
        return (self._box.decrypt_text(row["text"]) or "") if row else ""

    def list_context_recalls(self, session_id: int) -> list[dict]:
        """按加入顺序返回该会话已手动加入上下文的原文片段。"""
        if not session_id:
            return []
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, session_id, message_id, user_text, assistant_text, created_at "
                "FROM context_recalls WHERE session_id=? ORDER BY id ASC",
                (int(session_id),),
            ).fetchall()
        out = []
        for row in rows:
            out.append({
                "id": int(row["id"]),
                "session_id": int(row["session_id"]),
                "message_id": int(row["message_id"] or 0),
                "user_text": self._box.decrypt_text(row["user_text"]) or "",
                "assistant_text": self._box.decrypt_text(row["assistant_text"]) or "",
                "created_at": row["created_at"],
            })
        return out

    def get_turn_original(self, session_id: int, message_id: int) -> dict | None:
        """取出某轮（以最终助手消息为锚点）的用户提问与助手原文。"""
        sid = int(session_id or 0)
        mid = int(message_id or 0)
        if not sid or not mid:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT id, content, created_at FROM messages "
                "WHERE id=? AND session_id=? AND role='assistant'",
                (mid, sid),
            ).fetchone()
            if row is None:
                return None
            prev = self._conn.execute(
                "SELECT content FROM messages WHERE session_id=? AND role='user' AND id<? "
                "ORDER BY id DESC LIMIT 8",
                (sid, mid),
            ).fetchall()
        assistant_text = (self._box.decrypt_text(row["content"]) or "").strip()
        user_text = ""
        for item in prev:
            text = (self._box.decrypt_text(item["content"]) or "").strip()
            if text:
                user_text = text
                break
        return {
            "message_id": mid,
            "user_text": user_text,
            "assistant_text": assistant_text,
            "created_at": row["created_at"],
        }

    def clear_all_sessions(self) -> int:
        """清空对话、工具和文件记录；独立 Token 累计账本保留。"""
        with self._lock:
            count = int(self._conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])
            with self._conn:
                for table in ("messages", "tool_runs", "files", "file_diffs",
                              "turn_summaries", "context_recalls", "sessions"):
                    self._conn.execute(f"DELETE FROM {table}")
            self._usage_cache_key = None
            return count

    def list_sessions(self, limit: int | None = None, include_internal: bool = False) -> list[dict]:
        sql = ("SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id=s.id) AS msg_count "
               "FROM sessions s ")
        if not include_internal:
            # 内部工作区会话（电脑控制工作区）与主对话隔离，不进入最近对话/历史列表
            sql += "WHERE (s.kind IS NULL OR s.kind = '') "
        sql += "ORDER BY s.updated_at DESC, s.id DESC"
        params: tuple = ()
        if limit is not None and int(limit) > 0:
            sql += " LIMIT ?"
            params = (int(limit),)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["title"] = self._box.decrypt_text(item.get("title"))
            out.append(item)
        return out

    # ---------- messages ----------
    def add_message(self, session_id: int, role: str, content: str, meta: dict | None = None) -> int:
        meta_text = json.dumps(meta, ensure_ascii=False) if meta else None
        created = _now()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO messages(session_id, role, content, meta, created_at) VALUES(?,?,?,?,?)",
                (session_id, role, self._box.encrypt_text(content or ""),
                 self._box.encrypt_text(meta_text), created),
            )
            msg_id = int(cur.lastrowid)
            if role == "assistant" and isinstance(meta, dict):
                usage = meta.get("usage")
                if isinstance(usage, dict):
                    self._insert_usage_event(session_id, usage, kind="chat",
                                             provider=str(meta.get("provider") or ""),
                                             model=str(meta.get("model") or ""),
                                             message_id=msg_id, created=created)
            self._conn.commit()
            self._usage_cache_key = None
        log.info("消息落库：会话 %s，%s，id=%s", session_id, role, msg_id)
        return msg_id

    def _merge_last_assistant_meta(self, session_id: int, patch: dict) -> bool:
        """合并更新该会话最后一条助手消息的 meta，供历史回放还原过程信息。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT id, meta FROM messages WHERE session_id=? AND role='assistant' "
                "ORDER BY id DESC LIMIT 1",
                (int(session_id),),
            ).fetchone()
            if row is None:
                return False
            meta_text = self._box.decrypt_text(row["meta"])
            try:
                meta = json.loads(meta_text) if meta_text else {}
            except json.JSONDecodeError:
                meta = {}
            if not isinstance(meta, dict):
                meta = {}
            meta.update(patch)
            self._conn.execute(
                "UPDATE messages SET meta=? WHERE id=?",
                (self._box.encrypt_text(json.dumps(meta, ensure_ascii=False)), int(row["id"])),
            )
            self._conn.commit()
            return True

    def set_last_assistant_thinking(self, session_id: int, seconds: float) -> bool:
        """把本轮思考秒数写入该会话最后一条助手消息的 meta，供历史回放还原思考记录。"""
        return self._merge_last_assistant_meta(
            session_id, {"thinking_seconds": round(max(0.0, float(seconds)), 1)})

    def set_last_assistant_changes(self, session_id: int, changes: dict) -> bool:
        """把本轮文件改动汇总写入该会话最后一条助手消息的 meta，供历史回放还原改动卡片。"""
        if not isinstance(changes, dict):
            return False
        items = changes.get("items")
        if not isinstance(items, list):
            return False
        clean = []
        for item in items[:500]:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "").strip()
            if not path:
                continue
            clean.append({
                "path": path,
                "name": str(item.get("name") or Path(path).name),
                "added": max(0, int(item.get("added") or 0)),
                "removed": max(0, int(item.get("removed") or 0)),
            })
        if not clean:
            return False
        payload = {
            "items": clean,
            "total": max(len(clean), int(changes.get("total") or len(clean))),
            "more": 0,
            "added": max(0, int(changes.get("added")
                               or sum(it["added"] for it in clean))),
            "removed": max(0, int(changes.get("removed")
                                 or sum(it["removed"] for it in clean))),
        }
        mid = int(changes.get("message_id") or 0)
        if mid > 0:
            payload["message_id"] = mid
        return self._merge_last_assistant_meta(session_id, {"changes": payload})

    def last_assistant_message_id(self, session_id: int) -> int:
        """返回该会话最后一条助手消息 id；没有时返回 0。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM messages WHERE session_id=? AND role='assistant' "
                "ORDER BY id DESC LIMIT 1",
                (int(session_id),),
            ).fetchone()
        return int(row["id"]) if row else 0

    def save_turn_diffs(self, session_id: int, message_id: int, snapshots: dict) -> None:
        """保存本轮每个改动文件的改动前/后内容快照（加密），供字符级对比预览。"""
        if not session_id or not message_id or not isinstance(snapshots, dict):
            return
        rows = []
        for path, item in list(snapshots.items())[:200]:
            if not isinstance(item, dict):
                continue
            key = str(path or "").strip()
            before = item.get("before")
            after = item.get("after")
            if not key or before is None or after is None:
                continue
            name = str(item.get("name") or Path(key).name)
            rows.append((key, name, str(before), str(after)))
        if not rows:
            return
        with self._lock:
            self._conn.execute(
                "DELETE FROM file_diffs WHERE session_id=? AND message_id=?",
                (int(session_id), int(message_id)),
            )
            for key, name, before, after in rows:
                self._conn.execute(
                    "INSERT INTO file_diffs(session_id,message_id,path,name,"
                    "before_content,after_content,created_at) VALUES(?,?,?,?,?,?,?)",
                    (int(session_id), int(message_id),
                     self._box.encrypt_text(key), self._box.encrypt_text(name),
                     self._box.encrypt_text(before), self._box.encrypt_text(after),
                     _now()),
                )
            self._conn.commit()

    def get_file_diff(self, session_id: int, path: str,
                      message_id: int = 0) -> dict | None:
        """读取某文件本轮改动的旧/新内容快照；优先匹配指定助手消息，其次最新一轮。"""
        target = str(path or "").strip()
        if not session_id or not target:
            return None
        with self._lock:
            if message_id:
                rows = self._conn.execute(
                    "SELECT * FROM file_diffs WHERE session_id=? AND message_id=? "
                    "ORDER BY id DESC",
                    (int(session_id), int(message_id)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM file_diffs WHERE session_id=? "
                    "ORDER BY message_id DESC, id DESC",
                    (int(session_id),),
                ).fetchall()
        norm = target.replace("\\", "/").lower()
        loose = None
        for row in rows:
            item_path = self._box.decrypt_text(row["path"]) or ""
            if item_path == target:
                return self._decrypt_diff_row(row)
            if loose is None and item_path.replace("\\", "/").lower() == norm:
                loose = row
        if loose is not None:
            return self._decrypt_diff_row(loose)
        return None

    def _decrypt_diff_row(self, row) -> dict:
        return {
            "id": int(row["id"]),
            "session_id": int(row["session_id"]),
            "message_id": int(row["message_id"]),
            "path": self._box.decrypt_text(row["path"]) or "",
            "name": self._box.decrypt_text(row["name"]) or "",
            "before": self._box.decrypt_text(row["before_content"]) or "",
            "after": self._box.decrypt_text(row["after_content"]) or "",
            "created_at": row["created_at"],
        }

    def messages(self, session_id: int, limit: int = 200) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE session_id=? ORDER BY id ASC LIMIT ?",
                (session_id, int(limit)),
            ).fetchall()
        return self._decrypt_messages(rows)

    def tail_messages(self, session_id: int, limit: int = 400) -> list[dict]:
        """返回最近 N 条消息，仍按时间正序排列。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
                (session_id, int(limit)),
            ).fetchall()
        return self._decrypt_messages(reversed(rows))

    def messages_before(self, session_id: int, before_id: int,
                        limit: int = 200) -> list[dict]:
        """返回指定消息 id 之前的一页消息，仍按时间正序；用于分段提取全部历史。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE session_id=? AND id<? "
                "ORDER BY id DESC LIMIT ?",
                (session_id, int(before_id), int(limit)),
            ).fetchall()
        return self._decrypt_messages(reversed(rows))

    def get_message(self, session_id: int, message_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM messages WHERE session_id=? AND id=?",
                (int(session_id), int(message_id)),
            ).fetchone()
        if row is None:
            return None
        return self._decrypt_messages([row])[0]

    def has_messages_before(self, session_id: int, before_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM messages WHERE session_id=? AND id<? LIMIT 1",
                (session_id, int(before_id)),
            ).fetchone()
        return row is not None

    def count_messages(self, session_id: int) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM messages WHERE session_id=?", (session_id,),
            ).fetchone()
        return int(row[0]) if row else 0

    def messages_after(self, session_id: int, after_id: int = 0,
                       limit: int | None = None) -> list[dict]:
        """返回指定 id 之后的全部消息，按时间正序；用于全量上下文压缩。"""
        sql = "SELECT * FROM messages WHERE session_id=? AND id>? ORDER BY id ASC"
        params: list = [session_id, int(after_id or 0)]
        if limit is not None and int(limit) > 0:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return self._decrypt_messages(rows)

    def last_usage(self, session_id: int, scan: int = 30) -> dict | None:
        """最近一次带真实用量的助手消息，用作上下文计量的锚点。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE session_id=? AND role='assistant' "
                "ORDER BY id DESC LIMIT ?",
                (int(session_id), int(scan)),
            ).fetchall()
        for row in self._decrypt_messages(rows):
            meta = row.get("meta") or {}
            usage = meta.get("usage")
            if isinstance(usage, dict) and usage.get("input") is not None:
                return {
                    "usage": usage,
                    "envelope": str(meta.get("envelope") or ""),
                    "core": str(meta.get("core") or ""),
                    "surface": int(meta.get("surface") or 0),
                    "tools": int(meta.get("tools") or 0),
                    "estimate": int(meta.get("estimate") or 0),
                }
        return None

    def usage_summary(self, limit: int | None = None) -> dict:
        """汇总独立用量账本中的全部真实 usage，按会话、模型、日期与小时分桶。

        limit 仅保留给旧调用方的抽样兼容；数据页和用量插件默认传 None。
        账本不随会话删除，保证“工作以来”的累计值不被历史清理归零。
        """
        if limit is not None:
            limit = max(1, int(limit))
        with self._lock:
            if self._conn.execute(
                    "SELECT 1 FROM meta WHERE key='usage_ledger_version' AND value='1'"
            ).fetchone() is None:
                self._migrate_usage_ledger()
            event_stat = self._conn.execute(
                "SELECT COUNT(*) AS total, MAX(id) AS last_id FROM usage_events"
            ).fetchone()
            key = (int(event_stat["total"] or 0), int(event_stat["last_id"] or 0), limit)
            if self._usage_cache_key == key and self._usage_cache is not None:
                return copy.deepcopy(self._usage_cache)
            sql = "SELECT * FROM usage_events ORDER BY id ASC"
            params: tuple = ()
            if limit is not None:
                sql += " LIMIT ?"
                params = (limit,)
            events = self._conn.execute(sql, params).fetchall()
        buckets: dict[tuple, dict] = {}
        scanned = 0
        first_at = ""
        last_at = ""
        for event in events:
            created = str(event["created_at"] or "")
            if created:
                if not last_at or created > last_at:
                    last_at = created
                if not first_at or created < first_at:
                    first_at = created
            input_tokens = max(0, int(event["input"] or 0))
            output_tokens = max(0, int(event["output"] or 0))
            cache_read = max(0, int(event["cache_read"] or 0))
            cache_write = max(0, int(event["cache_write"] or 0))
            total = input_tokens + output_tokens + cache_read + cache_write
            if total <= 0:
                continue
            scanned += 1
            try:
                parsed = time.strptime(created, "%Y-%m-%d %H:%M:%S")
                weekday, hour = int(parsed.tm_wday), int(parsed.tm_hour)
            except (ValueError, TypeError):
                now = time.localtime()
                weekday, hour = int(now.tm_wday), int(now.tm_hour)
            day = created[:10] if len(created) >= 10 else time.strftime("%Y-%m-%d")
            prompt = input_tokens + cache_read + cache_write
            bucket = (32768 if prompt <= 32768 else 131072 if prompt <= 131072 else
                      262144 if prompt <= 262144 else 524288 if prompt <= 524288 else
                      1048576 if prompt <= 1048576 else 0)
            provider = str(event["provider"] or "")
            model = str(event["model"] or "")
            group_key = (int(event["session_id"] or 0), provider, model, day,
                         weekday, hour, bucket, output_tokens >= 200)
            item = buckets.get(group_key)
            if item is None:
                item = {
                    "session_id": int(event["session_id"] or 0),
                    "provider": provider, "model": model, "day": day,
                    "weekday": weekday, "hour": hour, "input_bucket": bucket,
                    "output_ge_200": output_tokens >= 200,
                    "input": 0, "output": 0, "cache_read": 0,
                    "cache_write": 0, "total": 0, "messages": 0,
                    "requests": 0,
                }
                buckets[group_key] = item
            item["input"] += input_tokens
            item["output"] += output_tokens
            item["cache_read"] += cache_read
            item["cache_write"] += cache_write
            item["total"] += total
            item["requests"] = int(item.get("requests") or 0) + 1
            if str(event["kind"] or "") == "chat":
                item["messages"] += 1
        result = {
            "ok": True,
            "scanned": scanned,
            "truncated": limit is not None and len(events) >= limit,
            "first_at": first_at,
            "last_at": last_at,
            "groups": sorted(buckets.values(), key=lambda x: (
                x["session_id"], x["provider"], x["model"], x["day"], x["hour"])),
        }
        with self._lock:
            self._usage_cache_key = key
            self._usage_cache = result
        return copy.deepcopy(result)

    def _insert_usage_event(self, session_id: int | None, usage: dict, *,
                            kind: str, provider: str, model: str,
                            message_id: int | None = None,
                            created: str | None = None) -> bool:
        values = {key: max(0, int(usage.get(key) or 0))
                  for key in ("input", "output", "cache_read", "cache_write")}
        total = sum(values.values())
        if total <= 0:
            return False
        self._conn.execute(
            "INSERT INTO usage_events(session_id,message_id,kind,provider,model,input,output,"
            "cache_read,cache_write,total,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (session_id, message_id, str(kind or "aux")[:40],
             str(provider or "")[:120], str(model or "")[:160], values["input"],
             values["output"], values["cache_read"], values["cache_write"], total,
             created or _now()),
        )
        return True

    def add_usage_event(self, usage: dict | None, *, session_id: int | None = None,
                        kind: str = "aux", provider: str = "", model: str = "") -> None:
        """记录不形成助手消息的模型请求，如上下文交接、子代理和自动命名。"""
        if not isinstance(usage, dict):
            return
        with self._lock:
            if self._insert_usage_event(session_id, usage, kind=kind,
                                        provider=provider, model=model):
                self._conn.commit()
                self._usage_cache_key = None

    def data_stats(self) -> dict:
        """数据页的全量计数；不读取或解密正文。"""
        with self._lock:
            counts = {}
            for table in ("sessions", "messages", "tool_runs", "files", "audit",
                          "schedules", "usage_events"):
                counts[table] = int(self._conn.execute(
                    f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            first = self._conn.execute(
                "SELECT MIN(created_at) FROM messages").fetchone()[0]
            last = self._conn.execute(
                "SELECT MAX(created_at) FROM messages").fetchone()[0]
            db_bytes = 0
            for suffix in ("", "-wal", "-shm"):
                try:
                    db_bytes += Path(str(self.db_path) + suffix).stat().st_size
                except OSError:
                    pass
        return {"ok": True, "counts": counts, "first_at": first or "",
                "last_at": last or "", "database_bytes": db_bytes}

    def _decrypt_messages(self, rows) -> list[dict]:
        out = []
        for r in rows:
            item = dict(r)
            item["content"] = self._box.decrypt_text(item.get("content")) or ""
            meta_text = self._box.decrypt_text(item.get("meta"))
            try:
                item["meta"] = json.loads(meta_text) if meta_text else None
            except json.JSONDecodeError:
                item["meta"] = None
            out.append(item)
        return out

    def delete_session(self, session_id: int) -> None:
        with self._lock:
            for table in ("messages", "tool_runs", "files", "file_diffs",
                          "turn_summaries", "context_recalls", "sessions"):
                self._conn.execute(f"DELETE FROM {table} WHERE {'id' if table == 'sessions' else 'session_id'}=?",
                                   (session_id,))
            self._conn.commit()
            self._usage_cache_key = None

    def clear_session(self, session_id: int) -> None:
        """清空会话内容但保留会话本身（用于内部工作区“清空记录”）。"""
        with self._lock:
            for table in ("messages", "tool_runs", "files", "file_diffs",
                          "turn_summaries", "context_recalls"):
                self._conn.execute(f"DELETE FROM {table} WHERE session_id=?", (session_id,))
            # 清空消息时一并清掉已生成的上下文摘要，避免旧摘要继续被带入后续对话
            self._conn.execute(
                "UPDATE sessions SET summary='', summary_upto=0 WHERE id=?", (session_id,))
            self._conn.commit()
            self._usage_cache_key = None

    # ---------- tool runs ----------
    def add_tool_run(self, session_id: int | None, tool: str, args: dict | None,
                     ok: bool, summary: str, ms: int) -> None:
        args_text = json.dumps(args or {}, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                "INSERT INTO tool_runs(session_id, tool, args, ok, summary, ms, created_at) VALUES(?,?,?,?,?,?,?)",
                (session_id, tool,
                 self._box.encrypt_text(args_text),
                 1 if ok else 0, self._box.encrypt_text(summary or ""),
                 int(ms), _now()),
            )
            self._conn.commit()

    def list_tool_runs(self, limit: int | None = None) -> list[dict]:
        sql = "SELECT * FROM tool_runs ORDER BY id DESC"
        params: tuple = ()
        if limit is not None and int(limit) > 0:
            sql += " LIMIT ?"
            params = (int(limit),)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._decrypt_run(r) for r in rows]

    def _decrypt_run(self, row) -> dict:
        item = dict(row)
        item["args"] = self._box.decrypt_text(item.get("args"))
        item["summary"] = self._box.decrypt_text(item.get("summary"))
        return item

    # ---------- files ----------
    def add_file(self, session_id: int | None, path: str, name: str, size: int) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO files(session_id, path, name, size, created_at) VALUES(?,?,?,?,?)",
                (session_id, self._box.encrypt_text(path),
                 self._box.encrypt_text(name), int(size), _now()),
            )
            self._conn.commit()

    def _decrypt_file(self, row) -> dict:
        item = dict(row)
        item["path"] = self._box.decrypt_text(item.get("path"))
        item["name"] = self._box.decrypt_text(item.get("name"))
        return item

    def list_files(self, limit: int | None = None) -> list[dict]:
        sql = "SELECT * FROM files ORDER BY id DESC"
        params: tuple = ()
        if limit is not None and int(limit) > 0:
            sql += " LIMIT ?"
            params = (int(limit),)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._decrypt_file(r) for r in rows]

    def session_files(self, session_id: int, limit: int | None = None) -> list[dict]:
        sql = "SELECT * FROM files WHERE session_id=? ORDER BY id ASC"
        params: list = [int(session_id)]
        if limit is not None and int(limit) > 0:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._decrypt_file(r) for r in rows]

    def session_tool_runs(self, session_id: int, limit: int | None = None) -> list[dict]:
        sql = "SELECT * FROM tool_runs WHERE session_id=? ORDER BY id ASC"
        params: list = [int(session_id)]
        if limit is not None and int(limit) > 0:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._decrypt_run(r) for r in rows]

    # ---------- audit ----------
    def audit(self, action: str, detail: dict | str | None = None, ok: bool = True) -> None:
        if isinstance(detail, (dict, list)):
            detail = json.dumps(detail, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit(ts, action, detail, ok) VALUES(?,?,?,?)",
                (_now(), action, self._box.encrypt_text(detail or ""),
                 1 if ok else 0),
            )
            self._conn.commit()

    def list_audit(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["detail"] = self._box.decrypt_text(item.get("detail"))
            out.append(item)
        return out

    # ---------- schedules ----------
    def add_schedule(self, title: str, prompt: str, interval_minutes: int,
                     next_run: str, once: int = 0, session_id: int | None = None) -> int:
        now = _now()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO schedules(title, prompt, interval_minutes, next_run, created_at, once, session_id) "
                "VALUES(?,?,?,?,?,?,?)",
                (self._box.encrypt_text(title[:80] or "定时任务"),
                 self._box.encrypt_text(prompt[:4000]), int(interval_minutes),
                 next_run, now, 1 if once else 0,
                 int(session_id) if session_id else None),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def _decrypt_schedule(self, row) -> dict:
        item = dict(row)
        for key in ("title", "prompt", "last_result"):
            item[key] = self._box.decrypt_text(item.get(key))
        return item

    def list_schedules(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM schedules ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [self._decrypt_schedule(r) for r in rows]

    def due_schedules(self, now: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM schedules WHERE enabled=1 AND next_run <= ? "
                "ORDER BY next_run LIMIT 5",
                (now,),
            ).fetchall()
        return [self._decrypt_schedule(r) for r in rows]

    def mark_schedule_run(self, schedule_id: int, next_run: str, result: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE schedules SET last_run=?, last_result=?, next_run=? WHERE id=?",
                (_now(), self._box.encrypt_text((result or "")[:1000]),
                 next_run, int(schedule_id)),
            )
            self._conn.commit()

    def set_schedule_enabled(self, schedule_id: int, enabled: bool) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE schedules SET enabled=? WHERE id=?",
                (1 if enabled else 0, int(schedule_id)),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def delete_schedule(self, schedule_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM schedules WHERE id=?", (int(schedule_id),))
            self._conn.commit()
            return cur.rowcount > 0

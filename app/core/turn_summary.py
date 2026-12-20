"""每轮对话的一句话摘要：确定的后台队列。

不依赖模型主动调用工具，也不依赖模型在回答里“记得”写摘要：
- 每轮主流程收尾与 Agent.run 的 finally 都会扫描并把缺失轮次提交到这里；
- 单 worker 串行处理，避免快速连续发消息时并发摘要请求互相挤占；
- 失败自动重试，重试耗尽后下一轮结束或下次打开会话时会重新扫描补齐；
- 成功后加密写入 turn_summaries 并推送 turn_summary 事件给前端。
"""
from __future__ import annotations

import logging
import queue
import threading
import time

from .i18n import get_language
from .llm import LLMClient

log = logging.getLogger("nexus.turn_summary")

_RETRY_DELAYS = (1.5, 4.0, 8.0)


class TurnSummarizer:
    def __init__(self, config, store, emit=None):
        self.config = config
        self.store = store
        self._emit = emit
        self._queue: "queue.Queue[tuple]" = queue.Queue()
        self._pending: set[tuple[int, int]] = set()
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None

    # ---------- 对外 ----------
    def set_emitter(self, emit) -> None:
        self._emit = emit

    def submit(self, session_id: int, message_id: int, user_text: str,
               assistant_text: str, created_at: str = "", retries: int = 3,
               backfill: bool = False) -> bool:
        """提交一轮摘要；同一轮已在队列或已生成时直接返回 False。"""
        try:
            sid = int(session_id or 0)
            mid = int(message_id or 0)
        except (TypeError, ValueError):
            return False
        if not sid or not mid:
            return False
        user_text = str(user_text or "").strip()
        assistant_text = str(assistant_text or "").strip()
        if not user_text or not assistant_text:
            return False
        if not self._available():
            return False
        if self.store.has_turn_summary(sid, mid):
            return False
        key = (sid, mid)
        with self._lock:
            if key in self._pending:
                return False
            self._pending.add(key)
        self._queue.put((key, user_text, assistant_text,
                         str(created_at or ""), max(0, int(retries)), bool(backfill)))
        self._ensure_worker()
        return True

    def submit_missing(self, session_id: int, backfill: bool = True) -> int:
        """扫描会话里还没有摘要的轮次并入队；返回新入队的数量。"""
        try:
            sid = int(session_id or 0)
        except (TypeError, ValueError):
            return 0
        if not sid or not self._available():
            return 0
        try:
            items = self.store.pending_turn_summaries(sid)
        except Exception:
            log.debug("扫描缺失摘要失败", exc_info=True)
            return 0
        count = 0
        for item in items:
            if self.submit(sid, item["message_id"], item["user_text"],
                           item["assistant_text"], item.get("created_at") or "",
                           backfill=backfill):
                count += 1
        return count

    # ---------- 内部 ----------
    def _available(self) -> bool:
        try:
            return bool(self.config.api_key)
        except Exception:
            return False

    def _ensure_worker(self) -> None:
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                return
            self._worker = threading.Thread(
                target=self._loop, daemon=True, name="nexus-turn-summary")
            self._worker.start()

    def _loop(self) -> None:
        while True:
            key, user_text, assistant_text, created_at, retries, backfill = self._queue.get()
            retry = False
            try:
                retry = self._handle(key, user_text, assistant_text, created_at, retries,
                                     backfill)
            except Exception:
                log.debug("本轮会话摘要生成失败", exc_info=True)
                retry = retries > 0
            if retry:
                delay = _RETRY_DELAYS[min(max(0, 3 - retries), len(_RETRY_DELAYS) - 1)]
                item = (key, user_text, assistant_text, created_at, retries - 1, backfill)
                timer = threading.Timer(delay, self._queue.put, args=(item,))
                timer.daemon = True
                timer.start()
            else:
                with self._lock:
                    self._pending.discard(key)
            self._queue.task_done()

    def _handle(self, key, user_text, assistant_text, created_at, retries,
                backfill) -> bool:
        sid, mid = key
        if self.store.has_turn_summary(sid, mid):
            return False
        if not self._available():
            return False
        summary, usage = self._request(user_text, assistant_text)
        if not summary:
            return retries > 0
        try:
            self.store.add_usage_event(
                usage, session_id=sid, kind="turn_summary",
                provider=str(self.config.active_provider()),
                model=str(self.config.active_model()),
            )
        except Exception:
            log.debug("摘要用量记录失败", exc_info=True)
        item_id = self.store.add_turn_summary(sid, mid, summary)
        if not item_id:
            return False
        evt = {
            "type": "turn_summary",
            "session_id": sid,
            "summary": {
                "id": item_id,
                "message_id": mid,
                "text": summary,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            },
        }
        if backfill:
            evt["backfill"] = True
        emit = self._emit
        if emit is not None:
            try:
                emit(evt)
            except Exception:
                log.debug("推送本轮摘要失败", exc_info=True)
        return False

    def _request(self, user_text: str, assistant_text: str) -> tuple[str, dict | None]:
        zh = get_language() != "en"
        if zh:
            system = ("用一句话总结这一轮对话：用户提出了什么、最终完成了什么。"
                      "只输出这一句话，不超过 60 个汉字，不要编号、引号或换行。")
            user = f"用户：{user_text[:1200]}\n\n助手：{assistant_text[:2000]}"
        else:
            system = ("Summarize this conversation turn in one sentence: what the user "
                      "asked and what was accomplished. Output only that sentence, at most "
                      "20 words, without numbering, quotes, or line breaks.")
            user = f"User: {user_text[:1200]}\n\nAssistant: {assistant_text[:2000]}"
        llm = LLMClient(self.config)
        result = llm.complete([
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ], max_tokens=160, temperature=0.2, with_usage=True)
        text, usage = result if isinstance(result, tuple) else (result, None)
        summary = " ".join(str(text or "").split())
        for prefix in ("总结：", "总结:", "摘要：", "摘要:", "Summary:", "summary:"):
            if summary.startswith(prefix):
                summary = summary[len(prefix):].strip()
                break
        summary = summary.strip().strip('"“”\'`').strip()[:120]
        return summary, usage if isinstance(usage, dict) else None

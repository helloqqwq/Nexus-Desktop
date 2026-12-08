"""长工具结果的可回读分页。

工具完整结果已由 Agent 写入当前会话的加密消息表。这里只负责构造有界首页，
以及按消息 id + 字符 offset 回读。分页是上下文传输控制，不是数据截断：
total_chars 始终给出完整长度，has_more/next_offset 明确告知还有后文。
"""
from __future__ import annotations

import json

PAGE_CHARS = 4000      # 单页字符数：超过它的工具结果只送回首页，其余分段读取
MAX_PAGE_CHARS = 30000


def page_payload(result: dict, message_id: int, limit: int = PAGE_CHARS) -> str:
    raw = json.dumps(result, ensure_ascii=False)
    if len(raw) <= limit:
        tagged = dict(result)
        tagged["result_ref"] = str(message_id)
        tagged["total_chars"] = len(raw)
        return json.dumps(tagged, ensure_ascii=False)
    head = {
        "ok": bool(result.get("ok")),
        "paged": True,
        "result_ref": str(message_id),
        "total_chars": len(raw),
        "offset": 0,
        "returned_chars": min(len(raw), limit),
        "has_more": len(raw) > limit,
        "next_offset": limit if len(raw) > limit else None,
        "hint": "结果较长，首页只包含开头。调用 tool_output_read，传入 result_ref、"
                "offset=next_offset 分段读取；在 has_more=false 前不要假设已看到全文。",
    }
    if result.get("error"):
        head["error"] = result["error"]
    if result.get("hint"):
        head["hint_detail"] = result["hint"]
    head["chunk"] = raw[:limit]
    return json.dumps(head, ensure_ascii=False)


def register(reg, store) -> None:
    from .tools.registry import Registry, Tool

    def tool_output_read(args: dict) -> dict:
        try:
            session_id = int(args.get("session_id") or 0)
            message_id = int(args.get("message_id") or args.get("result_ref") or 0)
            offset = max(0, int(args.get("offset") or 0))
            limit = max(500, min(MAX_PAGE_CHARS, int(args.get("limit") or PAGE_CHARS)))
        except (TypeError, ValueError):
            return {"ok": False, "error": "result_ref、offset、limit 必须是整数",
                    "hint": "result_ref 使用首页返回的字符串；offset 使用 next_offset；"
                            "limit 可省略或取 500-30000。"}
        if not session_id or not message_id:
            return {"ok": False, "error": "缺少 session_id / result_ref"}
        row = store.get_message(session_id, message_id)
        if row is None or row.get("role") != "tool":
            return {"ok": False, "error": "找不到当前会话中的这条工具结果"}
        text = str(row.get("content") or "")
        total = len(text)
        end = min(total, offset + limit)
        return {
            "ok": True,
            "result_ref": str(message_id),
            "offset": offset,
            "end": end,
            "total_chars": total,
            "returned_chars": max(0, end - offset),
            "has_more": end < total,
            "next_offset": end if end < total else None,
            "chunk": text[offset:end],
        }

    reg.add(Tool(
        name="tool_output_read",
        description=(
            "按 offset 分页读取一条较长的工具结果全文。result_ref 来自被分页结果；"
            "持续传入 next_offset，直到 has_more=false。不得把未读部分当作不存在。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "result_ref": {"type": "string", "description": "工具结果消息 id"},
                "offset": {"type": "integer", "description": "起始字符位置，默认 0"},
                "limit": {"type": "integer", "description": "本页字符数，500-30000"},
            },
            "required": ["result_ref"],
        },
        handler=lambda args: tool_output_read({
            **args,
            # 当前 Agent 会话优先；不能通过伪造 session_id 读取其他会话。
            "session_id": int((Registry.current_context() or {}).get("session_id")
                              or args.get("session_id") or 0),
        }),
        read_only=True,
        tag="general",
    ))

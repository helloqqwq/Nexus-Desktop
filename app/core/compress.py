"""上下文压缩：提示词、token 估算与摘要合并。

压缩不是在本地做关键词抽取，而是把较早的完整对话交给模型总结。
到达阈值后，将全部上下文一次性交给模型生成工作交接提示词，并用它整体替换
后续请求中的旧消息；数据库中的原始历史不受影响。
"""
from __future__ import annotations

import json

from .i18n import get_language

# 工作交接文档的最大输出 tokens；不按固定字数限制需要保留的信息量。
SUMMARY_MAX_TOKENS = 16384
# 达到上下文档位的 50% 时自动触发全量摘要压缩。
COMPRESS_RATIO = 0.5

# 结构开销：与 deepseek-harness 的 token-meter 保持一致。
BLOCK_OVERHEAD = 4   # 每个内容块的结构与类型标签
ROLE_OVERHEAD = 4    # 每条消息的角色与信封开销
# 图片按固定值估算；base64 长度没有参考价值，精确价格由厂商决定。
IMAGE_TOKENS = 1200

PROMPT_ZH = """你是 Nexus 的工作上下文交接器，不负责回答用户，也不是在写普通聊天摘要。
输入包含【已有工作上下文】和【新增工作记录】。请让模型总结当前自己工作的所有信息，
生成一份可直接作为后续操作提示词使用的完整交接文档；再把这份模型输出并入上下文，
替代被覆盖的旧消息，成为新的工作上下文。

必须按以下结构输出；没有内容的小节写“无”：
# 当前任务
用户的核心目标、当前这一轮的最新要求、完成标准。
# 必须遵守
用户明确给出的全部长期约束、禁止事项、纠正、偏好，以及不能静默省略的信息。
# 工作状态
正在执行到哪一步、当前工具链/子任务状态、是否有后台任务、是否等待用户确认。
# 已完成与证据
已完成的操作、生成或修改的文件绝对路径、关键结果、测试状态和证据。
# 关键数据与决定
重要数值、接口、字段、函数、命令、错误码、报错原文、已确认方案及选择原因。
# 未完成与下一步
按执行顺序列出尚未完成的动作、下一步要调用的工具和预期结果；不要把计划写成已完成。
# 待用户处理
需要用户回答、手动操作、授权或确认的事项；没有写“无”。
# 可回读资料
被压缩工具结果的 result_ref、文件路径、offset/next_offset、日志位置；后续需要细节时从这里回读。

要求：
- 输出的是给后续执行模型看的操作上下文与行动提示词，用祈使句明确接下来怎么做；
- 完整保留仍然有效的用户指令，尤其是最近指令和纠正，不得因为“摘要”而弱化或遗漏；
- 不要编造输入中不存在的信息，不要把尝试过但失败的操作写成成功；
- 信息冲突时以较新的用户指令和真实工具结果为准，并明确旧决定已被替换；
- 保留准确的路径、命令、参数、错误码、id、数值和结果句柄；
- 按任务实际复杂度决定长度，不设字数上限；优先完整、可执行，而不是简短；
- 不要输出“以下是摘要”等前缀，不要解释你正在做总结。
"""

PROMPT_EN = """You are Nexus's working-context handoff compiler. Do not answer the user and do not write an ordinary chat summary.
The input contains [Previous working context] and [New work record]. Summarize all information needed to continue the work and produce a complete operational prompt. This model output will replace the covered old messages and become the new working context.

Use exactly this structure; write "none" for an empty section:
# Current task
The user's core goal, latest request in this turn, and definition of done.
# Must follow
Every still-valid standing constraint, prohibition, correction, preference, and anything that must not be silently omitted.
# Execution state
The current step, tool-chain/subtask state, background jobs, and whether user confirmation is pending.
# Completed with evidence
Completed actions, absolute paths of generated or modified files, key results, test status, and evidence.
# Key data and decisions
Important values, APIs, fields, functions, commands, exact errors, error codes, confirmed plans, and reasons for decisions.
# Unfinished and next actions
Remaining actions in execution order, the next tools to call, and expected results. Never describe plans as completed.
# Needs user
Questions, manual steps, authorization, or confirmation required from the user; write "none" if none.
# Retrievable evidence
Result refs, file paths, offsets/next offsets, and log locations for compressed tool results. Use these to recover details later.

Requirements:
- Write operational instructions for the next model, including imperative next actions;
- Preserve all valid user instructions, especially recent requests and corrections; never weaken or omit them as part of summarization;
- Do not invent facts or describe failed attempts as successes;
- When information conflicts, prefer newer user instructions and real tool results, and identify replaced decisions explicitly;
- Preserve exact paths, commands, arguments, error codes, ids, numbers, and result refs;
- Length follows task complexity. There is no word-count limit: completeness and executability take priority;
- Do not add a prefix such as "Here is the summary" or explain that you are summarizing.
"""


def estimate_tokens(text: str) -> int:
    """与前端一致的粗略 token 估算：ASCII 4 字符 1 token，其余 1.6 字符 1 token。

    逐字符遍历在长上下文里会明显拖慢每一轮请求，这里用 C 层的编码过滤计数。
    """
    s = str(text or "")
    if not s:
        return 1
    try:
        ascii_count = len(s.encode("ascii", "ignore"))
    except (UnicodeError, LookupError):
        ascii_count = sum(1 for ch in s if ord(ch) < 128)
    other = len(s) - ascii_count
    return max(1, int(round(ascii_count / 4 + other / 1.6)))


def estimate_attachments(attachments) -> int:
    total = 0
    for item in attachments or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "file":
            total += estimate_tokens(item.get("text") or "") + 16
        else:
            total += IMAGE_TOKENS
    return total


def estimate_rows(rows: list[dict]) -> int:
    total = 0
    for row in rows:
        total += estimate_tokens(row.get("content") or "") + 6
        meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
        total += estimate_attachments(meta.get("attachments"))
    return total


def estimate_block(block) -> int:
    """给一个内容块定价：文本按密度，图片按固定值，其余按 JSON 结构。"""
    if not isinstance(block, dict):
        return BLOCK_OVERHEAD + estimate_tokens(str(block))
    kind = str(block.get("type") or "")
    if kind == "image_url":
        return IMAGE_TOKENS
    if kind == "text":
        return BLOCK_OVERHEAD + estimate_tokens(block.get("text") or "")
    return BLOCK_OVERHEAD + estimate_tokens(json.dumps(block, ensure_ascii=False))


def estimate_system(text: str) -> int:
    """系统提示词按纯文本计价，不加内容块开销。"""
    s = str(text or "")
    if not s.strip():
        return 0
    return estimate_tokens(s) + ROLE_OVERHEAD


def estimate_message(message: dict) -> int:
    """按真正发送出去的消息计价，包含角色与内容块的结构开销。"""
    role = str(message.get("role") or "")
    content = message.get("content")
    if role == "system":
        if isinstance(content, list):
            return sum(estimate_block(b) for b in content) + ROLE_OVERHEAD
        return estimate_system(content)
    tokens = ROLE_OVERHEAD
    if isinstance(content, str):
        if content:
            tokens += BLOCK_OVERHEAD + estimate_tokens(content)
    elif isinstance(content, list):
        for block in content:
            tokens += estimate_block(block)
    calls = message.get("tool_calls")
    if calls:
        tokens += BLOCK_OVERHEAD + estimate_tokens(json.dumps(calls, ensure_ascii=False))
    return tokens


def estimate_messages(messages: list[dict]) -> int:
    return sum(estimate_message(msg) for msg in messages)


def estimate_tools(tools: list[dict] | None) -> int:
    """工具 schema 本身也占上下文，按 JSON 长度计价。"""
    if not tools:
        return 0
    return BLOCK_OVERHEAD + estimate_tokens(json.dumps(tools, ensure_ascii=False))


def message_text(row: dict) -> str:
    """把请求消息转成摘要用文本，避免把图片 Base64 灌入摘要请求。"""
    content = row.get("content")
    if isinstance(content, str):
        text = content.strip()
    elif isinstance(content, list):
        parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                parts.append(str(block.get("text") or ""))
            elif block.get("type") == "image_url":
                parts.append("[图片：像素数据不进入文本交接；原始消息仍保存在数据库]")
        text = "\n".join(parts).strip()
    else:
        text = str(content or "").strip()
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    attachments = meta.get("attachments") or []
    attachment_text = []
    for item in attachments:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "file":
            attachment_text.append(
                f"[附件 {item.get('name') or '文件'} 完整内容]\n{item.get('text') or ''}"
            )
        else:
            attachment_text.append("[用户附带了一张图片；像素不进入文本交接，原图仍保存在数据库]")
    if row.get("tool_calls"):
        attachment_text.append(
            "[工具调用]\n" + json.dumps(row["tool_calls"], ensure_ascii=False)
        )
    if attachment_text:
        text += ("\n\n" if text else "") + "\n\n".join(attachment_text)
    return text


def format_rows(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        raw_role = str(row.get("role") or "assistant")
        if get_language() == "en":
            role = {"user": "User", "assistant": "Assistant", "tool": "Tool result",
                    "system": "System/context"}.get(raw_role, raw_role)
        else:
            role = {"user": "用户", "assistant": "助手", "tool": "工具结果",
                    "system": "系统/上下文"}.get(raw_role, raw_role)
        content = message_text(row)
        if content:
            lines.append(f"[{role}]\n{content}")
    return "\n\n".join(lines)


def summary_prompt(previous: str, rows: list[dict]) -> list[dict]:
    system = PROMPT_EN if get_language() == "en" else PROMPT_ZH
    conversation = format_rows(rows)
    if get_language() == "en":
        user = (
            "[Previous working context]\n" + (previous.strip() or "(none)") +
            "\n\n[New conversation]\n" + conversation
        )
    else:
        user = (
            "【已有工作上下文】\n" + (previous.strip() or "（无）") +
            "\n\n【新增对话】\n" + conversation
        )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

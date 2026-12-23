"""对话编排：系统提示、工具循环、事件推送、离线诊断。"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from pathlib import Path

from . import audit as runtime_audit
from . import diag
from .compress import (
    BLOCK_OVERHEAD,
    COMPRESS_RATIO,
    IMAGE_TOKENS,
    ROLE_OVERHEAD,
    SUMMARY_MAX_TOKENS,
    estimate_message,
    estimate_messages,
    estimate_rows,
    estimate_system,
    estimate_tokens,
    estimate_tools,
    summary_prompt,
)
from .config import Config
from .i18n import t
from .llm import Cancelled, LLMClient, LLMError
from .loop_guard import LoopGuard, READ_TOOLS, tool_signature
from .prompts import build_system_prompt, build_voice_system_prompt
from .prompt_library import PromptBook
from .skills import Skills
from .safety import Safety, reset_workspace, set_workspace
from .store import Store
from .turn_summary import TurnSummarizer
from .tools import (
    CONTROL_READONLY_TOOLS,
    CONTROL_TOOLS,
    VOICE_CONTROL_TOOLS,
    Registry,
    exclude_for,
    permission_excludes,
)
from .loop_v4 import V4State, enabled as v4_enabled, prompt_suffix as v4_prompt_suffix
from .loop_v4.state import is_simple_task as v4_is_simple_task
from .loop_v4.state import register_tools as v4_register_tools
from .loop_v4.state import tool_schemas as v4_tool_schemas
from .loop_v4.state import user_override as v4_user_override

TOOL_RESULT_CHARS = 4000  # 普通工具结果首页字符数；超过就分页，全文按 result_ref 回读
DOC_RESULT_CHARS = 20000  # 技能正文、插件 API 等指令类文档保持整段，避免模型漏读步骤
NET_KEYS = ("网", "wifi", "wlan", "dns", "ping", "路由器", "代理", "连不上",
            "打不开", "掉线", "延迟", "丢包", "宽带", "光猫")
log = logging.getLogger("nexus.agent")

# 上下文卡片固定划分为五类：文件、对话、工具、提示词、摘要。
CONTEXT_KEYS = ("files", "conversation", "tools", "prompt", "summary")
_ATTACH_MARK = "\n\n【附件 "
_SUMMARY_PREFIXES = (
    "以下是模型生成的工作上下文交接文档",
    "Below is model-generated working-context handoff",
)
_RECALL_PREFIXES = ("【历史对话信息】", "[Historical conversation]")


def _text_tokens(text) -> int:
    s = str(text or "")
    return estimate_tokens(s) if s else 0


def _split_user_text_tokens(text: str) -> tuple[int, int]:
    """把用户文本拆成（对话, 文件）token：文本附件以「【附件 …】」拼在末尾。"""
    s = str(text or "")
    if not s:
        return 0, 0
    total = estimate_tokens(s)
    idx = s.find(_ATTACH_MARK)
    if idx < 0:
        return total, 0
    files = min(total, _text_tokens(s[idx:]))
    return max(0, total - files), files


def _content_tokens(message: dict) -> tuple[int, int]:
    """按实际发送结构把非 system/tool 消息拆成（对话, 文件）token。

    合计与 estimate_message(message) 一致，保证五类之和等于上下文估算总量。
    """
    content = message.get("content")
    total = estimate_message(message)
    if isinstance(content, list):
        conv = ROLE_OVERHEAD
        files = 0
        for block in content:
            if isinstance(block, dict) and str(block.get("type") or "") == "image_url":
                files += BLOCK_OVERHEAD + IMAGE_TOKENS
            elif isinstance(block, dict) and str(block.get("type") or "") == "text":
                text = str(block.get("text") or "")
                block_tokens = BLOCK_OVERHEAD + estimate_tokens(text)
                _conv, file_tokens = _split_user_text_tokens(text)
                file_tokens = min(block_tokens, file_tokens)
                files += file_tokens
                conv += max(0, block_tokens - file_tokens)
            elif isinstance(block, dict):
                conv += BLOCK_OVERHEAD + estimate_tokens(json.dumps(block, ensure_ascii=False))
            else:
                conv += BLOCK_OVERHEAD + estimate_tokens(str(block))
        extra = total - conv - files
        if extra > 0:
            conv += extra
        elif extra < 0:
            take = min(files, -extra)
            files -= take
            conv = max(0, conv + extra + take)
        return conv, files
    if isinstance(content, str):
        _conv, files = _split_user_text_tokens(content)
        files = min(total, files)
        return max(0, total - files), files
    return total, 0


def add_message_breakdown(out: dict, message: dict) -> None:
    """把一条真正发送的消息计入五类之一，保持与 estimate_message 总和一致。"""
    if not isinstance(message, dict):
        return
    role = str(message.get("role") or "")
    content = message.get("content")
    if role == "system":
        head = (content if isinstance(content, str) else str(content or "")).lstrip()
        tokens = estimate_message(message)
        if head.startswith(_SUMMARY_PREFIXES):
            out["summary"] += tokens
        elif head.startswith(_RECALL_PREFIXES):
            out["conversation"] += tokens
        else:
            out["prompt"] += tokens
        return
    if role == "tool":
        out["tools"] += estimate_message(message)
        return
    if role == "assistant":
        calls = message.get("tool_calls")
        tokens = estimate_message(message)
        if not calls:
            out["conversation"] += tokens
            return
        calls_tokens = BLOCK_OVERHEAD + estimate_tokens(json.dumps(calls, ensure_ascii=False))
        calls_tokens = min(tokens, max(0, calls_tokens))
        out["tools"] += calls_tokens
        out["conversation"] += max(0, tokens - calls_tokens)
        return
    conv, files = _content_tokens(message)
    out["conversation"] += conv
    out["files"] += files


def breakdown_messages(messages: list[dict], tools_tokens: int) -> dict:
    """把真正发送的消息与工具 schema 拆分为五类上下文存量（未按真实用量校准）。"""
    out = {key: 0 for key in CONTEXT_KEYS}
    out["tools"] = max(0, int(tools_tokens or 0))
    for message in messages or []:
        add_message_breakdown(out, message)
    return out


def scale_breakdown(raw: dict, used: int) -> dict:
    """按真实总用量等比校准五类存量，并保证五类之和严格等于 used。"""
    clean = {key: max(0, int((raw or {}).get(key) or 0)) for key in CONTEXT_KEYS}
    target = max(0, int(used or 0))
    if target <= 0:
        return {key: 0 for key in CONTEXT_KEYS}
    total = sum(clean.values())
    if total <= 0:
        clean["conversation"] = target
        return clean
    if total == target:
        return clean
    scaled = {key: int(round(clean[key] * target / total)) for key in CONTEXT_KEYS}
    diff = target - sum(scaled.values())
    if diff:
        order = sorted(CONTEXT_KEYS, key=lambda k: (scaled[k], clean[k]), reverse=True)
        remaining = diff
        for key in order:
            if remaining == 0:
                break
            if remaining > 0:
                scaled[key] += remaining
                remaining = 0
            else:
                take = min(scaled[key], -remaining)
                scaled[key] -= take
                remaining += take
        if remaining > 0:
            scaled[order[0]] += remaining
    return scaled


def _strip_sandbox_images(messages: list[dict], text: str) -> None:
    """把早期模型电脑截图替换成文字，避免同一轮堆积多帧 Base64。"""
    for message in messages:
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        is_sandbox_shot = any(
            isinstance(part, dict) and part.get("type") == "text"
            and ("沙箱截图" in str(part.get("text") or "")
                 or "模型电脑截图" in str(part.get("text") or "")
                 or "当前屏幕截图" in str(part.get("text") or ""))
            for part in content
        )
        if is_sandbox_shot and any(
            isinstance(part, dict) and part.get("type") == "image_url"
            for part in content
        ):
            message["content"] = text


def _assistant_text(text: str, reasoning) -> dict:
    """构造只有文字的 assistant 消息，有思考内容时一并回传。"""
    msg = {"role": "assistant", "content": text}
    if reasoning:
        msg["reasoning_content"] = str(reasoning)
    return msg


def _short(value, limit: int = 400) -> str:
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    text = str(value or "").replace("\n", " ")
    return text[:limit]


def _usage_payload(usage) -> dict | None:
    """把供应商回传的 usage 转成前端可读的精简结构。"""
    if not isinstance(usage, dict):
        return None
    return {
        "input": int(usage.get("input") or 0),
        "output": int(usage.get("output") or 0),
        "cache_read": int(usage.get("cache_read") or usage.get("cache_hit") or 0),
        "cache_write": int(usage.get("cache_write") or 0),
        "total": int(usage.get("total") or 0),
    }


def _loop_nudge(info: dict) -> str:
    reason = str(info.get("reason") or "")
    name = str(info.get("name") or "")
    count = int(info.get("count") or 0)
    error = str(info.get("error") or "")[:160]
    if reason == "repeat":
        return t(
            f"（系统提醒，不用回复这条）你已连续 {count} 次用相同参数调用「{name}」，"
            "结果没有变化。不要重复这次调用：换一种方法，或先总结现状再决定下一步。",
            f"(System note, no need to reply.) You called {name} with the same arguments "
            f"{count} times in a row and got the same result. Do not repeat it; change "
            "approach or summarize before continuing.",
        )
    if reason == "same_error":
        return t(
            f"（系统提醒）「{name}」已连续 {count} 次返回同样的错误：{error}。"
            "停止重试，修正参数或换一个工具。",
            f"(System note.) {name} failed with the same error {count} times in a row: "
            f"{error}. Stop retrying; fix the arguments or use another tool.",
        )
    if reason == "soft_budget":
        return t(
            f"（系统提醒）本轮已执行 {count} 步。先用一两句话总结已完成和待办，"
            "确认没有重复劳动，再继续；能收尾就直接收尾。",
            f"(System note.) You have made {count} tool calls this turn. Briefly summarize "
            "what is done and what remains, avoid duplicate work, and wrap up if possible.",
        )
    if reason == "read_streak":
        return t(
            f"（系统提醒）最近 {count} 次都是只读操作。信息够用就动手；"
            "需要精确内容请用 offset 或搜索，不要整文件反复读。",
            f"(System note.) The last {count} calls were read-only. Act on what you have; "
            "for precise content use offset or search instead of re-reading whole files.",
        )
    return t(
        f"（系统提醒）本轮已有 {count} 次工具失败。先读一遍错误信息，换一种做法，"
        "不要重复同样的调用。",
        f"(System note.) {count} tool calls failed this turn. Read the errors, change "
        "approach, and do not repeat the same call.",
    )


def _loop_block(info: dict) -> str:
    """同一个错误出现两次或命令超时：停用这个调用，不再重试。"""
    name = str(info.get("name") or "")
    error = str(info.get("error") or "")[:160]
    if str(info.get("reason") or "") == "timeout":
        return t(
            f"（系统提醒）「{name}」的这条命令已经超时（{error}）。"
            "本轮已熔断：不要用更大的 timeout 再次执行同一条命令，也不要把超时当成新命令重试。"
            "请换一种方式完成同一目标，例如改用应用自带 API/界面操作、先验证该命令是否可用，"
            "或把长任务改成后台运行并写日志后分段读取。",
            f"(System note.) This {name} command timed out ({error}). It is now "
            "circuit-broken for this turn: do not retry the same command with a larger "
            "timeout. Change approach (app API/UI, verify the command works, or run a "
            "background task that writes a log you read in segments).",
        )
    return t(
        f"（系统提醒）「{name}」连续两次返回同样的错误：{error}。"
        "本轮已停用这个调用，不要再原样重试。改参数、换工具，或换一种方式继续；"
        "如果需要再次读取同一内容，可换 offset/范围，不要放弃任务。",
        f"(System note.) {name} returned the same error twice: {error}. This call is "
        "disabled for this turn. Change the arguments or tool instead of retrying "
        "unchanged; re-read with a different offset or range if you need the same data.",
    )


def _v4_verify_notice(state) -> str:
    """V4 交付前验证门禁：把"没验证就想交付"的回答打回一次。"""
    files = "、".join(list(state.mutated)[:4]) or "产物"
    return t(
        "（系统检查）你已经修改了文件（" + files + "），但本轮还没有运行过任何验证命令，"
        "现在不能直接交付。请先实际运行验证：跑测试、执行脚本或对比产物内容，"
        "把命令与结果作为证据；确认通过后再给出最终回答。",
        "(System check.) You modified files (" + files + ") but have not run any "
        "verification this turn. Run tests or the script and report the actual output "
        "before delivering the final answer.",
    )


def _v4_zero_write_notice(state) -> str:
    """V4 零改动交付门禁：读了很多东西却一行没改就收尾，打回一次。"""
    return t(
        "（系统检查）你在本轮执行了 " + str(state.observations) + " 次工具调用，"
        "但没有产生任何文件修改，就要直接给出最终回答。如果任务确实需要改动代码或产物，"
        "请现在开始动手；如果确认不需要任何改动，请在回答里明确说明依据。",
        "(System check.) You made " + str(state.observations) + " tool calls this turn "
        "without modifying any file, yet you are about to deliver. If the task requires "
        "changes, start making them now; if no change is truly needed, state the evidence "
        "explicitly.",
    )


def _v4_stage_notice(state, missing: list[str]) -> str:
    """V4 五阶段门禁：还没走完的阶段不能直接交付，打回补齐。"""
    labels = {
        "think": "think（理解：重申需求并请用户确认）",
        "plan": "plan（规划：方案、三份文档与二次对齐）",
        "build": "build（构建：实际完成改动/产物）",
        "review": "review（审查：自检、验证与独立审查）",
    }
    names = "、".join(labels.get(key, key) for key in missing)
    return t(
        "（系统检查）当前任务需要按完整五阶段流程完成，但还缺少这些阶段："
        + names + "。现在不要交付最终答复，也不要转去处理用户附带的其他指令；"
        "请按顺序补齐缺少的阶段（声明阶段并完成对应实际动作），全部完成后再交付。"
        "不要用一句口头声明代替实际工作，也不要把开发构建任务自行降级为轻量任务。",
        "(System check.) This task requires the complete five-stage flow, but these stages are "
        "still missing: " + names + ". Do not deliver the final answer or switch to other "
        "attached instructions yet. Complete the missing stages in order (declare each phase "
        "and do the real work for it), then deliver.",
    )


def _v4_review_notice(state) -> str:
    """V4 审查门禁：改过产物但没有独立审查（含安全审查）就交付。"""
    files = "、".join(list(state.mutated)[:4] or list(state.agent_writes)[:4]) or "产物"
    return t(
        "（系统检查）本轮已经修改了产物（" + files + "），但还没有完成独立审查。"
        "V4 固定流程要求：先自己初审（对照用户需求逐条核对、跑检查），"
        "再调用 subagent 派一个 agent=review 子代理做深度审核，"
        "并检查凭据硬编码、路径越界、危险命令等安全风险；"
        "blocker/major 修完并重新验证后再交付。",
        "(System check.) You changed artifacts (" + files + ") but no independent review "
        "has completed. First self-review against the user's requirements, then spawn "
        "agent=review for a deep and security review. Fix blocker/major findings and "
        "re-verify before delivering.",
    )


def _loop_stop(info: dict) -> str:
    reason = str(info.get("reason") or "")
    name = str(info.get("name") or "")
    count = int(info.get("count") or 0)
    if reason == "repeat":
        why_zh = f"连续 {count} 次重复同一调用「{name}」"
        why_en = f"the same call to {name} repeated {count} times"
    elif reason == "same_error":
        why_zh = f"「{name}」连续 {count} 次报同样的错误"
        why_en = f"{name} failed with the same error {count} times"
    else:
        why_zh = f"「{name}」已连续调用 {count} 次"
        why_en = f"{name} was called {count} times in a row"
    return t(
        f"（系统提醒）本轮已停止工具调用：{why_zh}。不要再调用任何工具，"
        "立刻用已有信息给出结论，并说明哪些部分还没完成、需要用户补充什么。",
        f"(System note.) Tool use stopped because {why_en}. Do not call more tools; "
        "answer with what you have and list what is unfinished or still needs the user.",
    )


def _tool_content(result: dict, limit: int = TOOL_RESULT_CHARS,
                  keep: dict[str, int] | tuple[str, ...] = ()) -> str:
    """把工具结果转成模型可读的 JSON；超长时压缩字段而不是截断 JSON 本身。

    keep 指定需要保留更长内容的字段：dict 形式为 {字段: 上限}，tuple 形式用默认 4000。
    技能正文、插件 API 这类文档必须整段送达，否则模型只看到开头会乱猜。
    """
    caps = keep if isinstance(keep, dict) else {key: 4000 for key in keep}
    payload = json.dumps(result, ensure_ascii=False)
    if len(payload) <= limit:
        return payload
    slim = dict(result)
    slim["truncated"] = True
    # 结构化列表已经能表达内容时，先丢掉重复的纯文本 output，避免被二次压缩
    if any(isinstance(v, list) and len(v) > 20 for v in slim.values()):
        slim.pop("output", None)
        slim.pop("output_text", None)
    for key, value in list(slim.items()):
        if isinstance(value, str) and len(value) > 1200:
            cap = caps.get(key, 1200)
            slim[key] = value[:cap] + ("…" if len(value) > cap else "")
        elif isinstance(value, list) and len(value) > 60:
            slim[key] = value[:60]
    payload = json.dumps(slim, ensure_ascii=False)
    if len(payload) <= limit:
        return payload
    return json.dumps({
        "ok": bool(result.get("ok")),
        "error": result.get("error") or "",
        "hint": result.get("hint") or "",
        "truncated": True,
        "note": "工具返回内容过大，已省略明细；请缩小查询范围或调小 limit 后重试。",
    }, ensure_ascii=False)


class _Emitter:
    def __init__(self, on_event):
        self.on_event = on_event

    def __call__(self, payload: dict) -> None:
        if not self.on_event:
            return
        try:
            self.on_event(payload)
        except Exception:
            pass


class Agent:
    def __init__(self, config: Config, store: Store, safety: Safety, registry: Registry,
                 summarizer: TurnSummarizer | None = None):
        self.config = config
        self.store = store
        self.safety = safety
        self.registry = registry
        self._summarizer = summarizer
        self._own_summarizer: TurnSummarizer | None = None
        self._changes: dict[str, dict] = {}
        # 本轮每个文件最早改动前 / 最新改动后的全文快照，用于点击改动卡片查看字符级对比。
        self._file_snapshots: dict[str, dict] = {}
        # 电脑控制模式：接管屏幕期间只暴露桌面控制工具，交还后才恢复其他工具。
        self._control_mode = False
        self._voice_mode = False
        # 本轮是否已写入最终助手回复；中断/异常退出时用于补一条结案说明
        self._turn_finalized = False
        self._takeover = threading.Event()
        self._takeover_lock = False
        self._v4: V4State | None = None

    # ---------------- 对外入口 ----------------
    def set_summarizer(self, summarizer: TurnSummarizer | None) -> None:
        """注入应用级共享摘要队列（NexusApp 启动时设置）。"""
        self._summarizer = summarizer

    def _v4_recent_context(self, session_id: int, limit: int = 8) -> str:
        """读取当前请求之前的最近对话，供任务分级判断：闲聊中突然切入工作不能只看最后一句。"""
        if not session_id:
            return ""
        try:
            rows = self.store.tail_messages(int(session_id), limit)
        except Exception:
            return ""
        parts: list[str] = []
        for row in reversed(rows):
            if row.get("role") not in ("user", "assistant"):
                continue
            content = str(row.get("content") or "").strip()
            if content:
                parts.append(content[:800])
        return "\n".join(parts)

    def run(self, session_id: int, text: str, on_event=None, confirm=None,
            cancel=None, attachments: list | None = None,
            ask=None, notify=None, on_control=None, skill_id: str | None = None,
            voice_mode: bool = False) -> None:
        self.registry.cancel_event = cancel
        self._changes = {}
        self._file_snapshots = {}
        self._turn_finalized = False
        self._control_mode = False
        self._voice_mode = bool(voice_mode)
        self._takeover.clear()
        self._takeover_lock = False
        # 语音控制追求低延迟：不走 V4 五阶段与声明工具，直接执行桌面操作。
        # 终端评测环境（harness.profile=terminal）没有可交互用户，同样不走五阶段门禁。
        terminal = (str(self.config.get("harness.profile") or "").strip().lower()
                    == "terminal")
        self._v4 = (None if self._voice_mode or terminal or not v4_enabled(self.config)
                    else V4State(self.config))
        if self._v4 is not None:
            self._v4.simple = v4_is_simple_task(text, self._v4_recent_context(session_id))
            self._v4.override = v4_user_override(text)
            v4_register_tools(self.registry, self._v4)
        started = time.perf_counter()
        runtime_audit.event("agent", "turn_begin", attachment_count=len(attachments or []),
                             skill=bool(skill_id), voice_mode=self._voice_mode)
        try:
            return self._run_impl(session_id, text, on_event, confirm, cancel,
                                  attachments, ask, notify, on_control, skill_id)
        except Exception as exc:
            runtime_audit.event("agent", "turn_error", error_type=type(exc).__name__,
                                 error=str(exc), elapsed_ms=int((time.perf_counter() - started) * 1000))
            raise
        finally:
            runtime_audit.event("agent", "turn_end",
                                 elapsed_ms=int((time.perf_counter() - started) * 1000),
                                 takeover=self._takeover.is_set())
            self._flush_changes(_Emitter(on_event), session_id)
            # 中断/异常导致没有最终回复时补一条结案说明，避免下次对话把旧请求当待办继续执行
            if not self._turn_finalized:
                self._close_unfinished_turn(session_id, cancel)
            # 摘要必须由代码强制生成：无论本轮正常收尾、取消、报错还是离线，
            # 都在这里兜底扫描一次，把尚无摘要的轮次重新交给后台队列。
            self._kick_turn_summary(session_id, on_event)
            try:
                from .tools import agent_tools as _agent_tools
                _agent_tools.cancel_session_operators(session_id)
            except Exception:
                pass
            self._control_mode = False
            self._voice_mode = False
            if on_control:
                try:
                    on_control(False)
                except Exception:
                    pass
            self.registry.cancel_event = None
            self._plugin_hook("turn_end", {"session_id": session_id})
            self._v4 = None

    def _close_unfinished_turn(self, session_id: int, cancel=None) -> None:
        """为本轮没有最终回复（被停止/中断/报错）的请求补一条结案说明。

        历史只回放 user/assistant 文本；若旧请求没有得到答复，下一次对话的模型会把它
        当成尚未完成的待办继续执行（例如旧 C 盘分析卡住新邮件任务），必须显式结案。
        """
        if cancel is not None and cancel.is_set():
            note = t("（已停止：上一项请求被用户中断，没有完成；除非用户之后明确要求，否则不要继续执行。）",
                     "(Stopped: the previous request was interrupted and left unfinished. "
                     "Do not continue it unless the user asks again.)")
        else:
            note = t("（本轮已中止，没有完成；除非用户之后重新要求，否则不要继续执行这项旧请求。）",
                     "(This turn was aborted without finishing. "
                     "Do not continue the old request unless the user asks again.)")
        try:
            self.store.add_message(session_id, "assistant", note,
                                   {"stopped": True, "cancelled": bool(
                                       cancel is not None and cancel.is_set())})
            self._turn_finalized = True
        except Exception:
            log.debug("写入结案说明失败", exc_info=True)

    def user_takeover(self) -> None:
        """用户按 ESC 主动接管屏幕：退出电脑控制模式，并在下一轮告知模型。

        只交还控制权，不取消当前对话；通知以系统工具结果的形式送达模型，
        不是用户消息。本轮内不再允许模型重新接管，避免刚拿回控制权又被夺走。
        """
        self._control_mode = False
        self._takeover_lock = True
        self._takeover.set()
        log.info("用户接管电脑控制权：已退出电脑控制模式")

    def _control_names(self) -> set[str]:
        names = {tool.name for tool in self.registry.tools() if tool.control}
        for name in CONTROL_TOOLS:
            if self.registry.get(name) is not None:
                names.add(name)
        return names

    @staticmethod
    def _takeover_result() -> dict:
        return {
            "ok": True,
            "user_takeover": True,
            "control_released": True,
            "output": ("用户已主动接管电脑控制权（按下 ESC），屏幕接管结束，键盘鼠标已归还用户。"
                       "这不是停止回答或取消任务。"),
            "hint": ("用户现在要用电脑的控制功能，控制权已交给用户。不要再尝试重新控制屏幕，"
                     "也不要继续发送鼠标、键盘或界面点击操作；改用文件读写、命令、网页、"
                     "搜索等不占用屏幕的方式继续完成剩余任务，或先说明当前进度与需要用户"
                     "手动完成的步骤。只有用户之后明确要求你再次接管电脑时才重新控制。"),
        }

    def _consume_takeover(self, messages: list[dict], session_id: int, emit) -> bool:
        """把“用户已接管”作为一次系统工具调用写进对话，让模型看到真实状态。"""
        if not self._takeover.is_set():
            return False
        self._takeover.clear()
        call_id = "call_" + uuid.uuid4().hex[:8]
        messages.append({
            "role": "assistant", "content": "",
            # 思考模式要求带 tool_calls 的 assistant 消息必须回传 reasoning_content
            "reasoning_content": "用户按下 ESC 主动接管电脑控制权，应停止桌面操作并说明当前进度。",
            "tool_calls": [{
                "id": call_id, "type": "function",
                "function": {"name": "release_control", "arguments": "{}"},
            }],
        })
        payload = json.dumps(self._takeover_result(), ensure_ascii=False)
        messages.append({"role": "tool", "tool_call_id": call_id, "content": payload})
        emit({"type": "tool_start", "id": call_id, "name": "release_control",
              "args": {"source": "user_escape"}, "activity": "用户接管",
              "origin": "system"})
        emit({"type": "tool_end", "id": call_id, "name": "release_control",
              "ok": True, "summary": "用户已接管电脑控制权", "ms": 0})
        try:
            self.store.add_message(session_id, "tool", payload, {
                "tool": "release_control", "ok": True, "ms": 0,
                "args": json.dumps({"source": "user_escape"}, ensure_ascii=False),
                "system": True,
            })
        except Exception:
            log.debug("接管记录落库失败", exc_info=True)
        return True

    def _plugin_hook(self, event: str, payload: dict) -> dict | None:
        plugins = getattr(self.registry, "plugins", None)
        if plugins is None:
            return None
        try:
            return plugins.hook(event, payload)
        except Exception:
            log.debug("插件钩子失败：%s", event, exc_info=True)
            return None

    def _record_change(self, result: dict) -> None:
        """按文件累计本轮改动的行数，供前端展示改动最大的几个文件。"""
        path = str(result.get("path") or "")
        added = int(result.get("lines_added") or 0)
        removed = int(result.get("lines_removed") or 0)
        if not path or (added == 0 and removed == 0):
            return
        entry = self._changes.get(path)
        if entry:
            entry["added"] += added
            entry["removed"] += removed
            return
        self._changes[path] = {
            "path": path,
            "name": str(result.get("name") or Path(path).name),
            "added": added,
            "removed": removed,
        }

    def _merge_file_snapshots(self, items) -> None:
        """合并文件快照：同一文件保留最早改动前与最新改动后的内容。"""
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "")
            before = item.get("before")
            after = item.get("after")
            if not path or before is None or after is None:
                continue
            entry = self._file_snapshots.get(path)
            if entry is None:
                self._file_snapshots[path] = {
                    "path": path,
                    "name": str(item.get("name") or Path(path).name),
                    "before": str(before),
                    "after": str(after),
                }
            else:
                entry["after"] = str(after)
                if item.get("name"):
                    entry["name"] = str(item.get("name"))

    def _capture_file_diff(self, result: dict) -> None:
        """从文件工具结果里取出私有前后文快照并立刻移除，避免进入模型上下文与历史。"""
        if not isinstance(result, dict):
            return
        before = result.pop("__diff_before", None)
        after = result.pop("__diff_after", None)
        if before is None or after is None:
            return
        path = str(result.get("path") or "")
        if not path:
            return
        self._merge_file_snapshots([{
            "path": path,
            "name": str(result.get("name") or Path(path).name),
            "before": before,
            "after": after,
        }])

    def _flush_changes(self, emit, session_id: int = 0) -> None:
        """一轮结束后推送全部改动文件，并保存本轮文件内容快照供对比预览。"""
        changes = getattr(self, "_changes", None) or {}
        if not changes:
            self._file_snapshots = {}
            return
        items = sorted(changes.values(), key=lambda it: it["added"] + it["removed"],
                       reverse=True)
        log.info("本轮改动汇总：%d 个文件", len(items))
        payload = {
            "items": items,
            "total": len(items),
            "more": 0,
            "added": sum(it["added"] for it in items),
            "removed": sum(it["removed"] for it in items),
        }
        mid = 0
        if session_id:
            try:
                mid = int(self.store.last_assistant_message_id(session_id) or 0)
            except Exception:
                mid = 0
        if mid:
            payload["message_id"] = mid
        if session_id:
            try:
                self.store.set_last_assistant_changes(session_id, payload)
                if mid and self._file_snapshots:
                    self.store.save_turn_diffs(session_id, mid, self._file_snapshots)
            except Exception:
                log.debug("改动汇总落库失败", exc_info=True)
        event = {"type": "changes", **payload}
        if session_id:
            event["session_id"] = session_id
        emit(event)
        self._changes = {}
        self._file_snapshots = {}

    def _run_impl(self, session_id: int, text: str, on_event=None, confirm=None,
                  cancel=None, attachments: list | None = None,
                  ask=None, notify=None, on_control=None,
                  skill_id: str | None = None) -> None:
        emit = _Emitter(on_event)
        plugins = getattr(self.registry, "plugins", None)
        if plugins is not None:
            try:
                plugins.ensure_ready()
            except Exception:
                log.debug("插件装配失败", exc_info=True)
        mode = str(self.config.get("mode") or "supervised").lower()
        text = (text or "").strip()
        attachments = attachments or []
        skills = Skills(self.config, plugins)
        catalog = skills.catalog()
        active_skill = self._active_skill(skills, skill_id or "")
        meta: dict = {"attachments": attachments}
        if active_skill:
            meta["skill"] = active_skill["id"]
            meta["skill_name"] = active_skill["name"]
        if self._v4 is not None:
            meta["v4_simple"] = bool(self._v4.simple)
            meta["v4_override"] = bool(self._v4.override)
        user_message_id = self.store.add_message(session_id, "user", text, meta)
        runtime_audit.event("context", "user_saved", message_id=user_message_id,
                             text_chars=len(text), attachments=len(attachments))
        session = self.store.get_session(session_id)
        workspace = str((session or {}).get("workspace") or "").strip()
        if session and session.get("title") == "新对话" and text:
            self.store.touch_session(session_id, title=text[:18])

        self._plugin_hook("turn_start", {
            "session_id": session_id, "text": text, "mode": mode,
            "skill": (active_skill or {}).get("id", ""),
        })
        emit({"type": "state", "status": "thinking"})
        if not self.config.api_key:
            self._offline(session_id, text, emit, cancel)
            return

        custom_prompts = PromptBook(self.config).enabled()
        plugin_prompts = plugins.prompts() if plugins is not None else []
        if self._voice_mode:
            # 语音控制：精简系统提示 + 内嵌「语音极速版」桌面控制手册，
            # 避免完整手册里逐步深挖/逐控件探测拖慢口语指令响应。
            system_prompt = build_voice_system_prompt(config=self.config)
        else:
            system_prompt = build_system_prompt(
                self.config, catalog, None, active_skill, custom_prompts,
                plugin_prompts=plugin_prompts, workspace=workspace,
                allowed=self._allowed_paths(workspace))
        if self._v4 is not None:
            system_prompt += v4_prompt_suffix(simple=self._v4.simple,
                                              override=self._v4.override)
        messages = [{"role": "system", "content": system_prompt}]
        base_exclude = exclude_for(mode, self.registry) | permission_excludes(self.config, self.registry)
        if self._v4 is not None and self._v4.simple:
            # 轻量任务硬约束：不提供子代理与五阶段声明工具，避免简单任务被复杂编排。
            base_exclude = set(base_exclude) | {
                "subagent", "declare_intent", "phase_advance"}
        voice_include = VOICE_CONTROL_TOOLS if self._voice_mode else None
        tools = self.registry.schemas(exclude=base_exclude, include=voice_include)
        if self._voice_mode:
            # 语音控制固定使用 high 思考档位（按厂商协议归一化），保证复杂口语指令的判断质量；
            # 延迟通过 desktop_cli 批量命令行与精简手册控制，而不是压低思考强度。
            llm = LLMClient(self.config, {"level": "high"})
        else:
            llm = LLMClient(self.config)
        core_envelope = llm.envelope([])
        provider = str(self.config.active_provider() or "")
        model = str(self.config.active_model() or "")
        system_tokens = estimate_system(system_prompt)
        tools_tokens = estimate_tools(tools)
        envelope = llm.envelope(tools)
        messages.extend(self._history(session_id, emit, system_tokens + tools_tokens))
        if attachments:
            messages[-1] = {"role": "user", "content": self._user_content(text, attachments)}

        vision_stripped = not attachments

        # 不设整轮工具调用上限；重复调用只提醒，同一工具连续达到配置上限才停止。
        # 终端评测等长任务可通过 loop.max_tool_streak / loop.block_timeout 放宽守卫。
        try:
            streak = int(self.config.get("loop.max_tool_streak") or 0)
        except (TypeError, ValueError):
            streak = 0
        block_timeout = self.config.get("loop.block_timeout", True)
        guard = (LoopGuard(max_tool_streak=streak, block_timeout=bool(block_timeout))
                 if streak > 0 else LoopGuard(block_timeout=bool(block_timeout)))
        seen_observations: dict[str, tuple[int, str, str, str]] = {}
        force_final = False
        step_index = 0
        round_idx = 0
        # 可选时间预算：达到 72% 时提醒一次，优先把答案落盘到任务要求的输出文件。
        turn_started = time.monotonic()
        try:
            time_budget = float(self.config.get("loop.time_budget_seconds") or 0)
        except (TypeError, ValueError):
            time_budget = 0.0
        deadline_nudged = False
        while True:
            if cancel is not None and cancel.is_set():
                emit({"type": "state", "status": "idle"})
                return
            if time_budget > 0 and not deadline_nudged:
                elapsed = time.monotonic() - turn_started
                if elapsed >= time_budget * 0.72:
                    deadline_nudged = True
                    remaining = max(0, int(time_budget - elapsed))
                    messages.append({"role": "user", "content": (
                        f"Time check: about {remaining} seconds remain for this task. "
                        "If you already know or can derive the required answer, immediately "
                        "write it to the exact output file required by the task before "
                        "continuing. Never end without the required deliverable on disk; "
                        "then verify and finish quickly."
                    )})
                    emit({"type": "state", "status": "working"})
                    emit({"type": "notice", "kind": "time_budget",
                          "remaining": remaining})
            round_idx += 1
            # 用户按下 ESC 接管后，先以系统工具调用的形式把状态告诉模型。
            self._consume_takeover(messages, session_id, emit)
            # 电脑控制模式内普通对话只暴露桌面控制工具；语音模式允许桌面与文件/shell/联网工具混用。
            if self._control_mode and not self._voice_mode:
                loop_include = self._control_names() | CONTROL_READONLY_TOOLS
            else:
                loop_include = voice_include
            tools = self.registry.schemas(exclude=base_exclude, include=loop_include)
            tools_tokens = estimate_tools(tools)
            envelope = llm.envelope(tools)
            self._fit_messages(messages, tools_tokens, session_id, emit)
            surface_tokens = estimate_messages(messages)
            raw_breakdown = breakdown_messages(messages, tools_tokens)
            self._emit_usage(emit, session_id, surface_tokens, system_tokens, tools_tokens,
                             envelope, raw_breakdown, core_envelope)
            msg_id = "m" + uuid.uuid4().hex[:10]
            runtime_audit.event("llm", "round_begin", round=round_idx,
                                 message_count=len(messages),
                                 roles={role: sum(1 for item in messages if item.get("role") == role)
                                        for role in ("system", "user", "assistant", "tool")},
                                 control_mode=self._control_mode,
                                 force_final=force_final)
            emit({"type": "state", "status": "thinking"})
            try:
                result = llm.chat(
                    messages, tools=([] if force_final else tools), cancel=cancel,
                    on_delta=lambda d, mid=msg_id: emit({"type": "assistant_delta", "id": mid, "text": d}),
                    on_reasoning=lambda d, mid=msg_id: emit({"type": "reasoning_delta", "id": mid, "text": d}),
                    on_retry=lambda attempt, total, delay, reason: emit({
                        "type": "notify",
                        "title": t("网络重试", "Network retry"),
                        "message": t(
                            f"连接不稳定，第 {attempt}/{total} 次重试（{delay}s）…",
                            f"Unstable connection, retry {attempt}/{total} in {delay}s…",
                        ),
                    }),
                )
            except Cancelled as e:
                runtime_audit.event("llm", "cancelled", round=round_idx,
                                     partial_chars=len(e.partial or ""))
                if e.partial:
                    emit({"type": "assistant_done", "id": msg_id, "text": e.partial, "stopped": True})
                    self.store.add_message(session_id, "assistant", e.partial, {"stopped": True})
                    self._turn_finalized = True
                emit({"type": "state", "status": "idle"})
                return
            except LLMError as e:
                runtime_audit.event("llm", "error", round=round_idx,
                                     error_type=type(e).__name__, error=str(e),
                                     status=getattr(e, "status", 0),
                                     partial_chars=len(getattr(e, "partial", "") or ""))
                partial = (getattr(e, "partial", "") or "").strip()
                if partial:
                    # 流式回答中途断网：保留已生成内容，避免用户白等一场。
                    emit({"type": "assistant_done", "id": msg_id, "text": partial,
                          "stopped": True, "network_error": True})
                    self.store.add_message(session_id, "assistant", partial,
                                           {"stopped": True, "network_error": True})
                    self._turn_finalized = True
                    emit({"type": "error", "message": e.message,
                          "hint": e.hint or t("网络中断，已保留部分回答",
                                              "The connection dropped; partial answer kept"),
                          "detail": e.detail, "status": e.status})
                    emit({"type": "state", "status": "error"})
                    return
                if not vision_stripped:
                    vision_stripped = True
                    # 先移除本轮所有临时图像，避免重试时再次发送同样的图像块。
                    _strip_sandbox_images(
                        messages,
                        "（当前模型不支持图片，沙箱截图已忽略；请依据 UI 树与日志判断。）",
                    )
                    messages[-1] = {
                        "role": "user",
                        "content": (text or t("请看截图", "Please look at the screenshot")) +
                        t("\n（当前模型不支持图片，截图已忽略）",
                          "\n(The current model does not support images; the screenshot was ignored.)"),
                    }
                    emit({"type": "error",
                          "message": t("当前模型不支持图片，已改为文字对话",
                                       "The current model does not support images; switched to text."),
                          "hint": t("可在设置中换用支持图片的模型",
                                    "Choose an image-capable model in Settings")})
                    continue
                if round_idx == 0:
                    answer = offline_answer(text, self.registry, emit, cancel)
                    answer = (t("（模型连接失败，已切换为离线诊断）",
                                "(Model connection failed; switched to offline diagnostics)") +
                              "\n\n" + answer)
                    self._stream_answer(session_id, answer, emit)
                    emit({"type": "error", "message": e.message,
                          "hint": e.hint or t("检查设置中的接口地址与密钥",
                                              "Check the API URL and key in Settings"),
                          "detail": e.detail, "status": e.status})
                else:
                    emit({"type": "error", "message": e.message, "hint": e.hint,
                          "detail": e.detail, "status": e.status})
                    emit({"type": "state", "status": "error"})
                return

            usage = result.get("usage")
            usage_meta = self._usage_meta(usage, envelope, surface_tokens,
                                          tools_tokens, provider, model, core_envelope)
            usage_payload = _usage_payload(usage)
            text_out = result.get("text") or ""
            calls = result.get("tool_calls") or []
            # 保证每个调用都有 id，否则 assistant(tool_calls) 与 tool 结果无法配对
            for call in calls:
                if isinstance(call, dict) and not call.get("id"):
                    call["id"] = "call_" + uuid.uuid4().hex[:12]
            runtime_audit.event("llm", "round_end", round=round_idx,
                                 text_chars=len(text_out), tool_calls=len(calls),
                                 usage=usage if isinstance(usage, dict) else {})
            if force_final and calls:
                # 已要求收尾，忽略模型继续发出的工具调用
                calls = []
            if text_out:
                done_evt = {"type": "assistant_done", "id": msg_id, "text": text_out}
                if usage_payload:
                    done_evt["usage"] = usage_payload
                emit(done_evt)
            self._plugin_hook("assistant_done", {
                "session_id": session_id, "text": text_out,
                "tool_calls": len(calls),
                "usage": usage_payload or {},
                "provider": provider, "model": model,
            })

            final_meta = dict(usage_meta or {})
            if self._v4 is not None:
                final_meta["v4_simple"] = bool(self._v4.simple)
            if result.get("reasoning"):
                final_meta["reasoning"] = str(result["reasoning"])
            if self._v4 is not None and text_out:
                # STEP 声明写在回答文本里：零额外轮次，不占用工具调用。
                declared = self._v4.note_text(text_out)
                if declared:
                    emit({"type": "step", "phase": declared,
                          "goal": str((self._v4.intent or {}).get("goal") or "")[:300],
                          "done_when": str((self._v4.intent or {}).get("done_when") or "")[:300]})
            if not calls:
                if self._v4 is not None:
                    missing = self._v4.missing_stages()
                    if missing and self._v4.stage_nudged < 4:
                        self._v4.stage_nudged += 1
                        if text_out:
                            messages.append(_assistant_text(text_out, result.get("reasoning")))
                        messages.append({"role": "user",
                                         "content": _v4_stage_notice(self._v4, missing)})
                        emit({"type": "state", "status": "working"})
                        emit({"type": "phase", "phase": self._v4.phase, "blocked": True,
                              "reason": "stages_missing", "missing": missing})
                        continue
                if (self._v4 is not None and not self._v4.simple
                        and not self._v4.override
                        and self._v4.mutations_total == 0
                        and not self._v4.agent_writes
                        and self._v4.observations > 0
                        and not self._v4.zero_write_nudged):
                    # 查了一堆文件却一行没改就交付：这是"没动手"最常见的形态，打回一次。
                    self._v4.zero_write_nudged = True
                    if text_out:
                        messages.append(_assistant_text(text_out, result.get("reasoning")))
                    messages.append({"role": "user", "content": _v4_zero_write_notice(self._v4)})
                    emit({"type": "state", "status": "working"})
                    emit({"type": "phase", "phase": self._v4.phase, "blocked": True,
                          "reason": "zero_write"})
                    continue
                if (self._v4 is not None and self._v4.verification_required()
                        and not self._v4.verify_forced):
                    # 改过产物却没有验证：打回一次，要求先实际运行，再交付。
                    self._v4.verify_forced = True
                    if text_out:
                        messages.append(_assistant_text(text_out, result.get("reasoning")))
                    messages.append({"role": "user", "content": _v4_verify_notice(self._v4)})
                    emit({"type": "state", "status": "working"})
                    emit({"type": "phase", "phase": self._v4.phase, "blocked": True,
                          "reason": "verify_required"})
                    continue
                if self._v4 is not None and self._v4.review_required():
                    # build 子代理改过文件却没有独立审查：打回一次，要求派 review。
                    self._v4.review_nudged = True
                    if text_out:
                        messages.append(_assistant_text(text_out, result.get("reasoning")))
                    messages.append({"role": "user", "content": _v4_review_notice(self._v4)})
                    emit({"type": "state", "status": "working"})
                    emit({"type": "phase", "phase": self._v4.phase, "blocked": True,
                          "reason": "review_required"})
                    continue
                assistant_msg_id = 0
                if text_out:
                    assistant_msg_id = self.store.add_message(
                        session_id, "assistant", text_out, final_meta)
                    self._turn_finalized = True
                elif final_meta:
                    # 没有文字但有用量时也要落库，否则锚点会丢。
                    self.store.add_message(session_id, "assistant", "", final_meta)
                # 用户恰好在生成回答时按了 ESC：把接管通知补进上下文，再让模型回应一次。
                if self._consume_takeover(messages, session_id, emit):
                    continue
                if assistant_msg_id and text_out:
                    self._spawn_turn_summary(session_id, text, text_out,
                                             assistant_msg_id, emit)
                idle_evt = {"type": "state", "status": "idle"}
                if assistant_msg_id:
                    idle_evt["assistant_message_id"] = assistant_msg_id
                emit(idle_evt)
                return

            message_meta = dict(final_meta)
            message_meta["tool_calls"] = [c["function"]["name"] for c in calls]
            self.store.add_message(session_id, "assistant", text_out, message_meta)
            assistant_msg = {"role": "assistant", "content": text_out, "tool_calls": calls}
            pending_image_observations = []
            pending_notices = []
            if result.get("reasoning"):
                # 思考模式下发生工具调用时，reasoning_content 必须原样回传
                assistant_msg["reasoning_content"] = str(result["reasoning"])
            messages.append(assistant_msg)
            stopped = False
            for tc in calls:
                emit({"type": "state", "status": "working"})
                call_id = tc.get("id") or ("call_" + uuid.uuid4().hex[:8])
                if stopped:
                    # 已决定收尾：为剩余调用补占位结果，保持 tool_call 配对
                    messages.append({
                        "role": "tool", "tool_call_id": call_id,
                        "content": json.dumps({
                            "ok": False,
                            "error": "已停止：本轮检测到重复调用或超过预算",
                        }, ensure_ascii=False),
                    })
                    continue
                name = (tc.get("function") or {}).get("name") or ""
                raw_args = (tc.get("function") or {}).get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                    if not isinstance(args, dict):
                        args = {}
                except json.JSONDecodeError:
                    args = {}
                blocked_call = guard.is_blocked(name, args)
                if blocked_call:
                    # 同一个调用已连续两次报同样的错：本轮不再执行，只提醒换方法。
                    emit({"type": "tool_start", "id": call_id, "name": name,
                          "args": args, "activity": "", "origin": ""})
                    emit({"type": "tool_end", "id": call_id, "name": name,
                          "ok": False, "summary": "已停用：连续两次相同错误", "ms": 0})
                    tool_msg = {
                        "role": "tool", "tool_call_id": call_id,
                        "content": json.dumps({
                            "ok": False, "blocked": True,
                            "error": f"「{name}」连续两次相同错误，本轮已停用；请换参数或工具。",
                        }, ensure_ascii=False),
                    }
                else:
                    tool_msg = self._exec_tool(session_id, tc, emit, confirm, cancel, ask,
                                               notify, on_control, workspace)
                step_index += 1
                image_observation = tool_msg.pop("_image_observation", None)
                try:
                    tool_result = json.loads(tool_msg.get("content") or "{}")
                except (TypeError, ValueError):
                    tool_result = {}
                decision = ({"action": "continue"} if blocked_call
                            else guard.record(name, args, tool_result))

                # 只读工具：相同参数 + 完全相同的结果，引用上一条完整结果。
                # 指纹排除每次不同的 result_ref，避免分页句柄破坏去重。
                if (name in READ_TOOLS and isinstance(tool_result, dict)
                        and tool_result.get("ok")):
                    sig = tool_signature(name, args)
                    try:
                        fingerprint_payload = json.loads(tool_msg.get("content") or "{}")
                        current_ref = str(fingerprint_payload.get("result_ref") or "")
                        fingerprint_payload.pop("result_ref", None)
                        digest_source = json.dumps(fingerprint_payload, sort_keys=True,
                                                   ensure_ascii=False)
                    except (TypeError, ValueError):
                        digest_source = str(tool_msg.get("content") or "")
                        current_ref = ""
                    digest = hashlib.sha1(digest_source.encode("utf-8", "replace")).hexdigest()
                    previous = seen_observations.get(sig)
                    if previous and previous[1] == digest:
                        # 重复读取不拒绝：回放上次内容，让模型可以回忆；
                        # 需要更多内容仍可换 offset 分段读。
                        previous_content = previous[3]
                        try:
                            replay = json.loads(previous_content)
                        except (TypeError, ValueError):
                            replay = None
                        if isinstance(replay, dict):
                            replay["deduplicated"] = True
                            replay["repeated_of_call"] = previous[0]
                            replay["note"] = (
                                f"与第 {previous[0]} 次调用结果相同，已回放同一内容；"
                                "需要更多内容请换 offset/范围分段读取。")
                            content = json.dumps(replay, ensure_ascii=False)
                        else:
                            content = previous_content
                        tool_msg = {
                            "role": "tool",
                            "tool_call_id": tool_msg.get("tool_call_id") or call_id,
                            "content": content,
                        }
                    else:
                        seen_observations[sig] = (
                            step_index, digest, current_ref,
                            str(tool_msg.get("content") or ""))
                messages.append(tool_msg)
                if image_observation is not None:
                    # 先收齐整批 tool 结果，再追加用户图像观察；并行工具调用时
                    # 不能在 assistant(tool_calls) 与其余 tool 消息之间插入 user。
                    pending_image_observations.append(image_observation)

                action = decision.get("action")
                if action == "nudge":
                    pending_notices.append({"role": "user", "content": _loop_nudge(decision)})
                elif action == "block":
                    pending_notices.append({"role": "user", "content": _loop_block(decision)})
                elif action == "stop":
                    pending_notices.append({"role": "user", "content": _loop_stop(decision)})
                    stopped = True
                    force_final = True
            # 守卫提醒必须等本轮全部 tool 消息补齐后再追加：并行工具调用期间把
            # user 消息插在 assistant(tool_calls) 与 tool 结果之间会被接口拒绝
            # （insufficient tool messages following tool_calls message）。
            if pending_notices:
                messages.extend(pending_notices)
            # 同一轮只保留最新一帧；所有 tool 消息已经按调用顺序补齐。
            if pending_image_observations:
                _strip_sandbox_images(
                    messages, "（较早的沙箱截图已省略，以最新画面为准。）")
                messages.append(pending_image_observations[-1])

    @staticmethod
    def _digest(messages: list[dict], cap: int = 160, limit: int = 60) -> str:
        """模型摘要不可用时的机械摘要：只保留角色、开头片段与工具名。"""
        lines = ["（模型摘要失败，以下为机械兜底摘要；完整内容仍在数据库，"
                 "需要原文时用 tool_output_read 回读。）"]
        for item in messages[-limit:]:
            role = str(item.get("role") or "?")
            text = str(item.get("content") or "").replace("\n", " ")[:cap]
            names = [str((call.get("function") or {}).get("name") or "")
                     for call in (item.get("tool_calls") or [])]
            suffix = f" | tools={','.join(names)}" if names else ""
            lines.append(f"- {role}: {text}{suffix}")
        return "\n".join(lines)

    @staticmethod
    def _tail_groups(messages: list[dict], groups: int = 2) -> list[dict]:
        """取最近若干个完整工具回合的起点，保证 assistant(tool_calls)/tool 成对。"""
        starts = [i for i, item in enumerate(messages)
                  if item.get("role") == "assistant" and item.get("tool_calls")]
        if not starts:
            return messages[-4:] if groups else []
        index = starts[-groups] if len(starts) >= groups else starts[0]
        return messages[index:]

    def _apply_mechanical_handoff(self, messages: list[dict], old: list[dict],
                                 base_tokens: int, session_id: int, emit=None) -> None:
        """把当前轮上下文换成机械摘要 + 最近完整工具回合，逐级收紧直到低于容量。"""
        limit = self._context_limit()
        handoff = self._digest(old)
        for groups in (2, 1, 0):
            tail = self._tail_groups(old, groups) if groups else []
            candidate = [{"role": "system",
                          "content": self._summary_header() + handoff}, *tail]
            after = estimate_messages(candidate) + base_tokens
            if after < limit or groups == 0:
                messages[1:] = candidate
                break
        runtime_audit.event("context", "turn_fit_mechanical", old_messages=len(old),
                            after=after, limit=limit, session_id=session_id)
        if emit:
            emit({"type": "context", "action": "compressed", "session_id": session_id,
                  "before": estimate_messages(old) + base_tokens, "after": after,
                  "used": after, "limit": limit,
                  "percent": self._percent(after, limit),
                  "preview": handoff[:240], "summarized": False,
                  "fallback": "mechanical", "scope": "current_turn"})

    def _fit_messages(self, messages: list[dict], base_tokens: int = 0,
                      session_id: int = 0, emit=None) -> None:
        """把当前轮较早的完整工具工作段编译为交接提示词。

        与轮初历史压缩使用同一套模型总结机制；不是按字符截断。为保持
        assistant(tool_calls)/tool 配对，只在完整工具回合边界切分。最近两组
        工具交互保留原文。数据库消息不变，交接文档记录 result_ref 供回读。
        """
        limit = self._context_limit()
        threshold = max(512, int(limit * COMPRESS_RATIO))
        total = estimate_messages(messages) + base_tokens
        if total < threshold:
            return
        # messages[0] 是系统提示词。一次性总结除此之外的全部当前工作上下文，
        # 然后整体替换；不按最近 N 条或工具组分别压缩。
        old = messages[1:]
        if not old:
            return
        if emit:
            emit({"type": "context", "action": "compressing", "session_id": session_id,
                  "before": total, "limit": limit, "threshold": threshold,
                  "scope": "all"})
        runtime_audit.event("context", "turn_fit_begin", messages=len(messages),
                             old_messages=len(old), estimated=total, threshold=threshold)
        try:
            handoff = self._summarize("", old, session_id)
        except Exception as exc:
            runtime_audit.event("context", "turn_fit_error", error_type=type(exc).__name__,
                                 error=str(exc), old_messages=len(old))
            log.warning("当前轮工作上下文压缩失败：%s", exc)
            if emit:
                emit({"type": "context", "action": "compress_failed",
                      "session_id": session_id, "message": str(exc),
                      "scope": "all"})
            # V4：模型摘要失败不终止本轮，退回机械摘要 + 保留最近完整工具回合。
            self._apply_mechanical_handoff(messages, old, base_tokens, session_id, emit)
            return
        messages[1:] = [{
            "role": "system",
            "content": self._summary_header() + handoff,
        }]
        after = estimate_messages(messages) + base_tokens
        runtime_audit.event("context", "turn_fit_compressed", old_messages=len(old),
                             before=total, after=after, handoff_chars=len(handoff))
        if emit:
            emit({"type": "context", "action": "compressed", "session_id": session_id,
                  "before": total, "after": after, "used": after,
                  "limit": limit, "percent": self._percent(after, limit),
                  "threshold": threshold, "preview": handoff[:240],
                  "summarized": True, "scope": "current_turn"})
        if after >= limit:
            raise LLMError(
                "本轮工作上下文交接后仍超过模型容量",
                "完整历史和工具结果已保留在数据库。请新建会话或把超大附件改为"
                "文件路径分段读取后继续。",
            )

    @staticmethod
    def _usage_meta(usage, envelope: str, surface: int, tools_tokens: int,
                    provider: str = "", model: str = "", core_envelope: str = "") -> dict | None:
        """把真实用量与当次请求信封一起记录，供下次计量复用。"""
        if not isinstance(usage, dict):
            return None
        return {
            "usage": usage,
            "provider": str(provider or ""),
            "model": str(model or ""),
            "envelope": envelope,
            "core": str(core_envelope or ""),
            "surface": int(surface),
            "tools": int(tools_tokens),
            "estimate": int(tools_tokens) + int(surface),
        }

    def _pressure(self, session_id: int, surface: int, system_tokens: int,
                  tools_tokens: int, envelope: str,
                  core_envelope: str = "") -> tuple[int, str]:
        """上下文压力：优先复用真实 prompt 用量，否则用本地估算。

        工具集变化（如 V4 轻量任务、电脑控制切换）只改变工具 schema，
        同一模型/思考档位下按本地差值平移真实用量，避免数值从真实用量跳回估算。
        """
        used = tools_tokens + surface
        source = "estimate"
        anchor = self.store.last_usage(session_id)
        if anchor and isinstance(anchor.get("usage"), dict):
            u = anchor["usage"]
            ctx = anchor.get("context_usage")
            if isinstance(ctx, dict):
                u = ctx
            prompt = (int(u.get("input") or 0) + int(u.get("cache_read") or 0)
                      + int(u.get("cache_write") or 0))
            if prompt > 0:
                anchor_surface = int(anchor.get("surface") or 0)
                same_env = anchor.get("envelope") == envelope
                anchor_core = str(anchor.get("core") or "")
                same_core = bool(core_envelope and anchor_core and anchor_core == core_envelope)
                if same_env:
                    anchor_estimate = tools_tokens + anchor_surface
                    # 和参考实现一致：供应商少报时退回估算，避免环图偏低。
                    used = max(prompt, anchor_estimate) + (surface - anchor_surface)
                    if prompt >= anchor_estimate:
                        source = "usage"
                elif same_core:
                    anchor_tools = int(anchor.get("tools") or 0)
                    if anchor_tools <= 0:
                        anchor_tools = max(0, int(anchor.get("estimate") or 0) - anchor_surface)
                    anchor_estimate = anchor_tools + anchor_surface
                    used = max(prompt, anchor_estimate) + (
                        tools_tokens + surface - anchor_estimate)
                    if prompt >= anchor_estimate:
                        source = "usage"
        return max(0, used), source

    def _emit_usage(self, emit, session_id: int, surface: int, system_tokens: int,
                    tools_tokens: int, envelope: str, breakdown: dict | None = None,
                    core_envelope: str = "") -> None:
        used, source = self._pressure(session_id, surface, system_tokens,
                                      tools_tokens, envelope, core_envelope)
        limit = self._context_limit()
        raw = breakdown or {
            "files": 0,
            "conversation": max(0, surface - system_tokens),
            "tools": tools_tokens,
            "prompt": system_tokens,
            "summary": 0,
        }
        emit({
            "type": "context", "action": "usage", "session_id": session_id,
            "used": used, "limit": limit, "percent": self._percent(used, limit),
            "threshold": max(512, int(limit * COMPRESS_RATIO)),
            "source": source,
            "breakdown": scale_breakdown(raw, used),
        })

    # ---------------- 历史 ----------------
    def _history(self, session_id: int, emit=None, base_tokens: int = 0) -> list[dict]:
        summary, upto_before = self.store.get_session_summary(session_id)
        all_rows = self._session_rows(session_id, upto_before)
        recall_msgs, recall_tokens = self._context_recalls(session_id)
        limit = self._context_limit()
        threshold = max(512, int(limit * COMPRESS_RATIO))
        total = (estimate_rows(all_rows) + estimate_tokens(summary)
                 + recall_tokens + base_tokens)
        summary_upto = upto_before
        runtime_audit.event("context", "history_begin", rows=len(all_rows),
                             first_id=all_rows[0].get("id") if all_rows else 0,
                             last_id=all_rows[-1].get("id") if all_rows else 0,
                             last_role=all_rows[-1].get("role") if all_rows else "",
                             summary_upto=upto_before, summary_chars=len(summary or ""),
                             estimated=total, threshold=threshold)
        # 在达到 50% 时一次性总结，不保留最近 N 条原文。
        current = all_rows[-1] if all_rows and all_rows[-1].get("role") == "user" else None
        current_id = int(current.get("id") or 0) if current else 0
        # 最新 user 行是本轮输入，只能在交接文档之后出现一次。压缩范围也
        # 必须排除它，避免摘要与原文同时携带当前指令。
        rows = all_rows[:-1] if current is not None else list(all_rows)
        should_compress = (
            total >= threshold and self.config.get("ui.context_compress", True)
        ) or total >= limit
        if should_compress and (rows or summary):
            if emit:
                emit({"type": "context", "action": "compressing", "session_id": session_id,
                      "before": total, "limit": limit, "threshold": threshold,
                      "scope": "all"})
            try:
                summary = self._summarize(summary, rows, session_id)
                upto = int(rows[-1].get("id") or 0) if rows else 0
                if upto:
                    self.store.set_session_summary(session_id, summary, upto)
                runtime_audit.event("context", "history_compressed", upto=upto,
                                     current_message_id=current_id,
                                     before=total, summary_chars=len(summary),
                                     overlap_current=bool(current and upto >= int(current.get("id") or 0)))
                rows = []
                after = (estimate_rows([current] if current is not None else [])
                         + estimate_tokens(summary) + recall_tokens + base_tokens)
                if emit:
                    emit({"type": "context", "action": "compressed",
                          "session_id": session_id,
                          "before": total, "after": after, "used": after,
                          "limit": limit, "percent": self._percent(after, limit),
                          "threshold": threshold, "preview": summary[:240],
                          "summarized": True, "manual": False, "scope": "all"})
            except Cancelled:
                runtime_audit.event("context", "history_compress_cancelled",
                                     session_id=session_id, upto=upto_before)
                raise
            except Exception as e:
                log.warning("上下文压缩失败：%s", e)
                if emit:
                    emit({"type": "context", "action": "compress_failed",
                          "session_id": session_id,
                          "before": total, "limit": limit, "threshold": threshold,
                          "message": str(e), "manual": False})
                # V4：模型摘要失败不终止本轮，退回机械摘要；不推进交接游标，
                # 下一轮仍会重试模型摘要，完整原文保留在数据库。
                if rows:
                    digest = self._digest(rows)
                    summary = (summary + "\n\n" + digest) if summary else digest
                    rows = []
                runtime_audit.event("context", "history_mechanical",
                                    session_id=session_id, rows=len(all_rows))
                if emit:
                    emit({"type": "context", "action": "compressed",
                          "session_id": session_id, "before": total,
                          "after": estimate_tokens(summary) + recall_tokens + base_tokens,
                          "limit": limit, "summarized": False,
                          "fallback": "mechanical", "scope": "all"})

        remaining = rows + ([current] if current is not None else [])
        after = (estimate_rows(remaining) + estimate_tokens(summary)
                 + recall_tokens + base_tokens)
        repeated_current = bool(current_id and sum(
            1 for row in remaining if int(row.get("id") or 0) == current_id) > 1)
        runtime_audit.event("context", "history_built", messages=len(remaining),
                             current_message_id=current_id,
                             repeated_current=repeated_current,
                             summary_upto=summary_upto, summary_chars=len(summary or ""),
                             estimated=after, limit=limit)
        if after >= limit:
            raise LLMError(
                "交接文档与当前输入仍超过模型上下文容量",
                "完整历史未删除；请新建会话，或把大附件改为文件路径分段读取后重试。",
            )

        out: list[dict] = []
        if summary:
            out.append({"role": "system", "content": self._summary_header() + summary})
        if recall_msgs:
            out.extend(recall_msgs)
        prev_role = ""
        for row in remaining:
            content = str(row.get("content") or "")
            role = row.get("role")
            if role == "user" and prev_role == "user":
                # 上一条用户请求没有助手答复就来了新请求：旧请求已被中断/作废，
                # 补一条结案说明，避免模型把历史遗留请求当成待办继续执行。
                out.append({"role": "assistant", "content": self._superseded_note()})
            if role == "user":
                saved_attachments = (row.get("meta") or {}).get("attachments") or []
                if saved_attachments:
                    content = self._user_content(content, saved_attachments)
            out.append({"role": role, "content": content})
            prev_role = role
        return out

    # ---------------- 上下文统计与压缩 ----------------
    def _context_limit(self) -> int:
        return int(self.config.get("ui.context_limit") or 131072)

    @staticmethod
    def _percent(used: int, limit: int) -> float:
        return round(used / limit * 100, 1) if limit else 0.0

    def _session_rows(self, session_id: int, upto: int = 0,
                      limit: int | None = None) -> list[dict]:
        rows = self.store.messages_after(session_id, upto, limit)
        rows = [
            row for row in rows
            if row.get("role") in ("user", "assistant")
            and str(row.get("content") or "").strip()
        ]
        return rows

    def _session_context(self, session_id: int) -> tuple[list[dict], str]:
        summary, upto = self.store.get_session_summary(session_id)
        return self._session_rows(session_id, upto), summary

    @staticmethod
    def _summary_header() -> str:
        return t(
            "以下是模型生成的工作上下文交接文档，用来替代已覆盖的旧消息并继续执行。"
            "必须保留其中的用户指令、当前任务、约束、证据、未完成事项和下一步；"
            "需要原始细节时按 result_ref 或文件路径回读。最近消息仍保留原文：\n",
            "Below is model-generated working-context handoff material that replaces covered "
            "earlier messages for continued execution. Preserve its user instructions, task, "
            "constraints, evidence, unfinished work, and next actions. Read result refs or file "
            "paths when exact details are needed. Recent messages remain verbatim:\n",
        )

    @staticmethod
    def _superseded_note() -> str:
        """连续两条用户消息之间补的作废说明，_history 与上下文统计共用。"""
        return t(
            "（上一条用户请求还没有答复就开始了新请求，它已被停止或作废；"
            "不要再执行旧请求，只处理最新一条用户请求。）",
            "(The previous user request was superseded by a newer request without an answer; "
            "it was stopped or abandoned. Do not act on the old request; only handle the latest one.)")

    @staticmethod
    def _active_skill(skills: Skills, skill_id: str) -> dict | None:
        """读取当前轮启用的技能正文，运行时与固定开销估算共用。"""
        if not skill_id:
            return None
        active = skills.get(skill_id)
        if active and active.get("enabled"):
            return {
                "id": active["id"],
                "name": active["name"],
                "body": skills.render(active["body"]),
            }
        return None

    def _fixed_cost(self, workspace: str = "", voice_mode: bool = False,
                    simple: bool = False, skill_id: str = "",
                    override: bool = False) -> tuple[int, int, str, str]:
        """固定开销：系统提示词、工具 schema、请求信封与模型核心信封。

        voice_mode：电脑控制（灵动岛语音）会话使用精简语音提示与桌面工具集；
        simple：V4 轻量任务不提供子代理/团队与阶段声明工具。
        与运行时实际拼装逻辑保持一致，避免运行中与结束后上下文卡片数值跳变。
        """
        plugins = getattr(self.registry, "plugins", None)
        if plugins is not None:
            try:
                plugins.ensure_ready()
            except Exception:
                log.debug("插件装配失败", exc_info=True)
        mode = str(self.config.get("mode") or "supervised").lower()
        base_exclude = set(exclude_for(mode, self.registry)
                           | permission_excludes(self.config, self.registry))
        v4_on = (not voice_mode) and v4_enabled(self.config)
        if voice_mode:
            system_prompt = build_voice_system_prompt(config=self.config)
            tools = list(self.registry.schemas(exclude=base_exclude,
                                               include=VOICE_CONTROL_TOOLS))
            llm = LLMClient(self.config, {"level": "high"})
        else:
            if v4_on and simple:
                base_exclude |= {"subagent", "declare_intent", "phase_advance"}
            tools = list(self.registry.schemas(exclude=base_exclude))
            if v4_on and not simple:
                # 首次运行前 V4 声明工具尚未注册进注册表；补齐同一份 schema，
                # 让空会话与运行后的工具存量保持一致。
                have = {str((item.get("function") or {}).get("name") or "") for item in tools}
                for schema in v4_tool_schemas():
                    name = str((schema.get("function") or {}).get("name") or "")
                    if name and name not in have:
                        tools.append(schema)
            skills = Skills(self.config, plugins)
            prompts = PromptBook(self.config).enabled()
            plugin_prompts = plugins.prompts() if plugins is not None else []
            system_prompt = build_system_prompt(
                self.config, skills.catalog(), None, self._active_skill(skills, skill_id),
                prompts, plugin_prompts=plugin_prompts, workspace=workspace,
                allowed=self._allowed_paths(workspace))
            if v4_on:
                system_prompt += v4_prompt_suffix(simple=simple, override=override)
            llm = LLMClient(self.config)
        tools_tokens = estimate_tools(tools)
        return (estimate_system(system_prompt), tools_tokens,
                llm.envelope(tools), llm.envelope([]))

    def _last_turn_flags(self, session_id: int) -> tuple[bool, bool, str]:
        """读取最近一轮用户消息的分级、流程覆盖与技能选择，让空闲估算与运行时一致。"""
        try:
            rows = self.store.tail_messages(int(session_id), 12)
        except Exception:
            return False, False, ""
        for row in reversed(rows):
            if row.get("role") != "user":
                continue
            meta = row.get("meta") or {}
            return (bool(meta.get("v4_simple")), bool(meta.get("v4_override")),
                    str(meta.get("skill") or ""))
        return False, False, ""

    def _context_breakdown_rows(self, rows, summary, recall_msgs,
                                system_tokens: int, tools_tokens: int) -> dict:
        """按与 _history 相同的回放结构统计空闲时的五类上下文存量。"""
        raw = {key: 0 for key in CONTEXT_KEYS}
        raw["prompt"] = max(0, int(system_tokens or 0))
        raw["tools"] = max(0, int(tools_tokens or 0))
        if summary:
            raw["summary"] += estimate_system(self._summary_header() + summary)
        for message in recall_msgs or []:
            add_message_breakdown(raw, message)
        prev_role = ""
        for row in rows or []:
            role = row.get("role")
            content = str(row.get("content") or "")
            if role == "user" and prev_role == "user":
                add_message_breakdown(raw, {"role": "assistant", "content": self._superseded_note()})
            if role == "user":
                saved_attachments = (row.get("meta") or {}).get("attachments") or []
                if saved_attachments:
                    content = self._user_content(content, saved_attachments)
            add_message_breakdown(raw, {"role": role, "content": content})
            prev_role = role
        return raw

    def _allowed_paths(self, workspace: str = "") -> dict:
        """把沙箱的真实读写根目录整理进系统提示，避免模型靠试错发现边界。"""
        if str(self.config.get("mode") or "supervised").lower() == "full":
            # 完全访问：文件读写不再受固定目录限制，提示词直接说明而不是
            # 继续列出一组会被模型误当作边界的目录。
            return {"full": True, "write": [], "read": []}
        try:
            return {
                "write": [str(p) for p in self.safety.write_roots(workspace)],
                "read": [str(p) for p in self.safety.read_roots(workspace)],
            }
        except Exception:
            log.debug("读取沙箱路径失败", exc_info=True)
            return {}

    @staticmethod
    def _fmt_recall_stamp(stamp: str) -> tuple[str, str]:
        """把消息时间拆成日期与时间（时:分）。"""
        text = str(stamp or "").strip()
        if not text:
            return "", ""
        parts = text.split()
        date_text = parts[0]
        time_text = parts[1] if len(parts) > 1 else ""
        if ":" in time_text:
            time_text = ":".join(time_text.split(":")[:2])
        return date_text, time_text

    def _context_recalls(self, session_id: int) -> tuple[list[dict], int]:
        """把用户手动加入上下文的历史对话整理为完整消息。

        每条消息都标明是历史对话信息、发生日期与时间、当时的任务摘要，
        并在同一条消息内载入完整的原始对话，避免模型把它当成突兀的新指令。
        """
        try:
            recalls = self.store.list_context_recalls(session_id)
        except Exception:
            recalls = []
        out: list[dict] = []
        for item in recalls:
            mid = int(item.get("message_id") or 0)
            summary = ""
            if mid:
                try:
                    summary = str(self.store.get_turn_summary(session_id, mid) or "").strip()
                except Exception:
                    summary = ""
            date_text, time_text = self._fmt_recall_stamp(item.get("created_at") or "")
            lines = [
                t("【历史对话信息】", "[Historical conversation]"),
                t("以下是用户主动加入上下文的历史对话记录，不是新的指令。",
                  "The following is a historical conversation record the user added to "
                  "context; it is not a new instruction."),
            ]
            if date_text:
                lines.append(t(f"日期：{date_text}", f"Date: {date_text}"))
            if time_text:
                lines.append(t(f"时间：{time_text}", f"Time: {time_text}"))
            if summary:
                lines.append(t(f"当时的任务摘要：{summary}",
                               f"Task summary at the time: {summary}"))
            lines.append(t("完整对话原文：", "Full original conversation:"))
            lines.append(t(f"用户：{item.get('user_text') or ''}",
                           f"User: {item.get('user_text') or ''}"))
            lines.append(t(f"助手：{item.get('assistant_text') or ''}",
                           f"Assistant: {item.get('assistant_text') or ''}"))
            out.append({"role": "system", "content": "\n".join(lines)})
        tokens = sum(estimate_message(msg) for msg in out) if out else 0
        return out, tokens

    def context_usage(self, session_id: int, voice_mode: bool = False) -> dict:
        """返回当前会话的上下文占用，供界面实时展示。"""
        rows, summary = self._session_context(session_id)
        recall_msgs, recall_tokens = self._context_recalls(session_id)
        session = self.store.get_session(session_id)
        workspace = str((session or {}).get("workspace") or "").strip()
        simple, override, skill_id = self._last_turn_flags(session_id)
        system_tokens, tools_tokens, envelope, core_envelope = self._fixed_cost(
            workspace, voice_mode, simple=simple, skill_id=skill_id, override=override)
        raw = self._context_breakdown_rows(rows, summary, recall_msgs,
                                           system_tokens, tools_tokens)
        surface = sum(raw[key] for key in CONTEXT_KEYS if key != "tools")
        used, source = self._pressure(session_id, surface, system_tokens,
                                      tools_tokens, envelope, core_envelope)
        limit = self._context_limit()
        threshold = max(512, int(limit * COMPRESS_RATIO))
        return {
            "used": used,
            "limit": limit,
            "percent": self._percent(used, limit),
            "threshold": threshold,
            "summary_tokens": estimate_tokens(summary) if summary else 0,
            "recall_tokens": recall_tokens,
            "recalls": len(recall_msgs),
            "messages": len(rows),
            "summarized": bool(summary),
            "source": source,
            "breakdown": scale_breakdown(raw, used),
        }

    def compress_session(self, session_id: int, emit=None) -> dict:
        """手动压缩：不受 50% 阈值限制，一次性总结全部未压缩上下文。"""
        rows, summary = self._session_context(session_id)
        _recall_msgs, recall_tokens = self._context_recalls(session_id)
        session = self.store.get_session(session_id)
        workspace = str((session or {}).get("workspace") or "").strip()
        voice_mode = str((session or {}).get("kind") or "") == "computer"
        simple, override, skill_id = self._last_turn_flags(session_id)
        system_tokens, tools_tokens, _, _ = self._fixed_cost(
            workspace, voice_mode, simple=simple, skill_id=skill_id, override=override)
        base = system_tokens + tools_tokens
        if not rows:
            used = estimate_tokens(summary) + recall_tokens + base
            return {"ok": True, "skipped": True, "reason": "empty",
                    "used": used,
                    "limit": self._context_limit(),
                    "percent": self._percent(used, self._context_limit())}

        before = estimate_rows(rows) + estimate_tokens(summary) + recall_tokens + base
        limit = self._context_limit()
        threshold = max(512, int(limit * COMPRESS_RATIO))
        if emit:
            emit({"type": "context", "action": "compressing", "session_id": session_id,
                  "before": before, "limit": limit, "threshold": threshold,
                  "manual": True})

        try:
            compressed = self._summarize(summary, rows, session_id)
        except Exception as exc:
            log.warning("手动压缩失败：%s", exc)
            if emit:
                emit({"type": "context", "action": "compress_failed",
                      "session_id": session_id, "before": before, "limit": limit,
                      "threshold": threshold, "message": str(exc), "manual": True})
            return {"ok": False, "error": str(exc),
                    "hint": "模型没有返回可用的交接文档；历史未做任何改动，可稍后重试。",
                    "before": before, "limit": limit}
        upto_id = int(rows[-1].get("id") or 0)
        self.store.set_session_summary(session_id, compressed, upto_id)
        keep = []

        after = estimate_tokens(compressed) + recall_tokens + base
        result = {
            "ok": True,
            "skipped": False,
            "before": before,
            "after": after,
            "used": after,
            "limit": limit,
            "percent": self._percent(after, limit),
            "threshold": threshold,
            "summarized_count": len(rows) - len(keep),
            "summary_tokens": estimate_tokens(compressed),
            "recall_tokens": recall_tokens,
            "messages": len(keep),
        }
        if emit:
            emit({"type": "context", "action": "compressed",
                  "session_id": session_id,
                  "before": before, "after": after, "used": after,
                  "limit": limit, "threshold": threshold,
                  "percent": result["percent"], "preview": compressed[:240],
                  "summarized": True, "manual": True,
                  "summary_tokens": result["summary_tokens"],
                  "summarized_count": result["summarized_count"]})
        return result

    def _get_summarizer(self, emit=None) -> TurnSummarizer:
        if self._summarizer is not None:
            return self._summarizer
        if self._own_summarizer is None:
            self._own_summarizer = TurnSummarizer(self.config, self.store, emit)
        elif emit is not None:
            self._own_summarizer.set_emitter(emit)
        return self._own_summarizer

    def _spawn_turn_summary(self, session_id: int, user_text: str,
                            assistant_text: str, message_id: int, emit) -> None:
        """每轮正常收尾时把摘要任务交给后台队列（串行、失败重试、缺漏补齐）。"""
        if not session_id or not message_id or not str(user_text or "").strip():
            return
        try:
            self._get_summarizer(emit).submit(
                int(session_id), int(message_id), str(user_text or ""),
                str(assistant_text or ""))
        except Exception:
            log.debug("提交本轮摘要任务失败", exc_info=True)

    def _kick_turn_summary(self, session_id: int, on_event) -> None:
        """兜底扫描放在独立线程，避免拖慢 run_end。"""
        if not session_id:
            return
        try:
            threading.Thread(
                target=self._ensure_turn_summary,
                args=(int(session_id), on_event),
                daemon=True, name="nexus-turn-summary-scan",
            ).start()
        except Exception:
            log.debug("启动摘要兜底扫描失败", exc_info=True)

    def _ensure_turn_summary(self, session_id: int, on_event) -> None:
        try:
            self._get_summarizer(_Emitter(on_event)).submit_missing(session_id)
        except Exception:
            log.debug("兜底提交摘要任务失败", exc_info=True)

    def _summarize(self, previous: str, rows: list[dict], session_id: int = 0) -> str:
        """一次性把已有交接文档和全部上下文交给模型，生成新的工作提示词。"""
        if not rows:
            return (previous or "").strip()
        llm = LLMClient(self.config)
        result = llm.complete(
            summary_prompt(previous, rows),
            max_tokens=SUMMARY_MAX_TOKENS,
            temperature=0.2,
            with_usage=True,
        )
        text, usage = result if isinstance(result, tuple) else (result, None)
        self.store.add_usage_event(
            usage, session_id=session_id or None, kind="compaction",
            provider=str(self.config.active_provider()),
            model=str(self.config.active_model()),
        )
        text = str(text or "").strip()
        if not text:
            # 空白交接不能覆盖游标，否则下一轮会把尚未摘要的旧消息排除。
            runtime_audit.event("context", "empty_handoff_rejected", session_id=session_id)
            raise LLMError(t("模型返回了空交接文档", "The model returned an empty handoff document"))
        return text

    @staticmethod
    def _user_content(text: str, attachments: list) -> list:
        head = text or "请看看这张截图"
        files = []
        images = []
        for item in attachments:
            if str(item.get("type") or "") == "file":
                name = str(item.get("name") or "附件")
                body = str(item.get("text") or "")
                if body:
                    files.append(f"\n\n【附件 {name}】\n```\n{body}\n```")
                continue
            if len(images) >= 4:
                continue
            data = str(item.get("data") or item.get("base64") or "")
            if not data:
                continue
            url = data if data.startswith("data:") else "data:image/png;base64," + data
            images.append({"type": "image_url", "image_url": {"url": url}})
        parts = [{"type": "text", "text": head + "".join(files)}]
        parts.extend(images)
        return parts

    # ---------------- 工具执行 ----------------
    def _exec_tool(self, session_id: int, tc: dict, emit, confirm, cancel,
                   ask=None, notify=None, on_control=None,
                   workspace: str = "") -> dict:
        call_id = tc.get("id") or ("call_" + uuid.uuid4().hex[:8])
        name = (tc.get("function") or {}).get("name") or ""
        tool = self.registry.get(name)
        # 电脑控制模式：桌面工具进入，release_control 退出，期间其它工具一律拒绝。
        control_names = self._control_names()
        is_control = name in control_names
        # 只读回读工具不算控制操作：控制模式期间可用，也不会触发屏幕接管。
        passive_control = name in CONTROL_READONLY_TOOLS
        blocked: dict | None = None
        if name == "release_control":
            self._control_mode = False
        elif is_control and self._takeover_lock:
            blocked = {
                "ok": False, "user_takeover": True,
                "error": "用户已接管电脑控制权，本轮不能再次操作电脑；对话未取消。",
                "hint": "停止桌面操作，继续完成不需要屏幕控制的任务或直接回复用户。",
            }
        elif (not is_control and not passive_control and self._control_mode
              and not self._voice_mode):
            # 语音控制模式已由语音指令整体授权，允许桌面控制与文件/联网工具混用；
            # 普通对话进入电脑控制模式后仍要求先 release_control 再用其他工具。
            blocked = {
                "ok": False, "control_mode": True,
                "error": "当前处于电脑控制模式，只能使用电脑控制工具。",
                "hint": "先调用 release_control 交还控制权，再使用文件写入、命令等其他工具。",
            }
        # 需要用户确认的桌面操作，在确认通过后才接管屏幕，避免确认框刚出现就屏蔽键鼠。
        enter_control = bool(is_control and name != "release_control" and blocked is None)

        def activate_control() -> None:
            if not enter_control:
                return
            self._control_mode = True
            if on_control:
                try:
                    on_control(True)
                except Exception:
                    pass

        raw_args = (tc.get("function") or {}).get("arguments") or "{}"
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
            if not isinstance(args, dict):
                args = {}
        except json.JSONDecodeError:
            args = {}
        # 语音控制追求即时响应：限制命令类工具的等待时长，避免长时间递归扫描把整轮卡死
        if self._voice_mode and name in ("shell_exec", "shell_run"):
            cap = 20 if name == "shell_exec" else 15
            try:
                requested = int(args.get("timeout") or 0)
            except (TypeError, ValueError):
                requested = 0
            args = dict(args)
            args["timeout"] = min(requested, cap) if requested > 0 else cap
        emit({"type": "tool_start", "id": call_id, "name": name, "args": args,
              "activity": tool.activity if tool is not None else "",
              "origin": tool.origin if tool is not None else ""})
        runtime_audit.event("tool", "start", call_id=call_id, name=name,
                             arg_keys=sorted(args.keys()),
                             control=is_control, blocked=blocked is not None,
                             needs_confirm=bool(tool and tool.needs_confirm))
        started = time.perf_counter()

        context = {
            "emit": emit, "confirm": confirm, "ask": ask, "notify": notify,
            "on_control": on_control, "session_id": session_id,
            "workspace": workspace, "cancel": cancel, "store": self.store,
        }
        token = self.registry.use_context(context)
        ws_token = set_workspace(workspace)
        try:
            self._plugin_hook("tool_start", {
                "name": name, "args": args, "session_id": session_id,
                "origin": tool.origin if tool is not None else "",
            })
            verdict = self._plugin_hook("tool_pre", {
                "name": name, "args": args, "session_id": session_id,
                "origin": tool.origin if tool is not None else "",
            })
            denied = isinstance(verdict, dict) and bool(verdict.get("deny"))
            if isinstance(verdict, dict) and isinstance(verdict.get("args"), dict):
                args = verdict["args"]
            allowed = True
            if denied:
                result = {"ok": False, "plugin_denied": True,
                          "error": str(verdict.get("reason") or "插件拒绝了这次调用")}
            elif blocked is not None:
                result = blocked
            elif tool is None:
                result = {"ok": False, "error": f"未知工具：{name}"}
            elif name == "ask_user":
                result = self._ask_user(args, emit, ask, cancel)
            elif tool.needs_confirm and self._confirm_required():
                allowed = self._ask_confirm(tool, args, emit, confirm, cancel)
                if allowed:
                    activate_control()
                result = (self.registry.dispatch(name, args) if allowed
                          else {"ok": False, "error": "用户取消了这次操作", "cancelled": True})
            else:
                activate_control()
                result = self.registry.dispatch(name, args)
            post = self._plugin_hook("tool_post", {
                "name": name, "args": args, "result": result,
                "session_id": session_id,
            })
            if isinstance(post, dict) and isinstance(post.get("result"), dict):
                result = post["result"]
            self._capture_file_diff(result)
            if name == "subagent" and isinstance(result, dict):
                self._merge_file_snapshots(result.pop("_file_snapshots", None))
            if self._v4 is not None:
                self._v4.observe(name, args, result)
                if name == "subagent":
                    self._v4.note_subagent(result)
                if name in ("declare_intent", "phase_advance") and result.get("ok"):
                    emit({"type": "step" if name == "declare_intent" else "phase",
                          "phase": self._v4.phase,
                          "goal": str((self._v4.intent or {}).get("goal") or "")[:300]})
        except Exception as exc:
            runtime_audit.event("tool", "exception", call_id=call_id, name=name,
                                 error_type=type(exc).__name__, error=str(exc),
                                 elapsed_ms=int((time.perf_counter() - started) * 1000))
            raise
        finally:
            self.registry.reset_context(token)
            reset_workspace(ws_token)

        if cancel is not None and cancel.is_set() and not result.get("ok"):
            result = {"ok": False, "error": "已停止", "cancelled": True}
        if result.get("code") == "user_takeover":
            result["hint"] = (
                "用户已接管屏幕，但没有取消对话。不要重试鼠标、键盘或控件点击；"
                "继续完成不需要屏幕控制的工作，并明确回应用户。"
            )

        ms = int((time.perf_counter() - started) * 1000)
        runtime_audit.event("tool", "end", call_id=call_id, name=name,
                             ok=bool(result.get("ok")), code=result.get("code"),
                             elapsed_ms=ms, result_keys=sorted(result.keys())[:40],
                             cancelled=bool(result.get("cancelled")))
        summary = str(
            result.get("output") or result.get("content") or result.get("path")
            or result.get("answer") or result.get("error")
            or ("完成" if result.get("ok") else "失败")
        )
        emit({
            "type": "tool_end", "id": call_id, "name": name, "ok": bool(result.get("ok")),
            "summary": _short(summary), "ms": ms,
        })
        self._plugin_hook("tool_end", {
            "name": name, "args": args, "ok": bool(result.get("ok")),
            "summary": summary, "ms": ms, "session_id": session_id,
        })
        self.store.add_tool_run(session_id, name, args, bool(result.get("ok")), summary, ms)
        # 历史里保留一条加密的工具记录，刷新/重开会话后仍能看到这次调用。
        # 沙箱截图 Base64 只在当前模型请求中存在，不写入数据库；
        # pointer_trace 只用于前端模拟光标动画，不进入模型上下文和历史记录。
        history_result = result
        if isinstance(result, dict):
            internal = set()
            if result.get("image_base64"):
                internal.add("image_base64")
            if name.startswith("computer_") or name.startswith("sandbox_"):
                internal.add("pointer_trace")
            if internal:
                history_result = {k: v for k, v in result.items() if k not in internal}
        try:
            tool_content = json.dumps(history_result, ensure_ascii=False)
        except (TypeError, ValueError):
            tool_content = str(history_result)
        try:
            tool_args = json.dumps(args, ensure_ascii=False)
        except (TypeError, ValueError):
            tool_args = str(args)
        tool_message_id = self.store.add_message(session_id, "tool", tool_content, {
            "tool": name,
            "ok": bool(result.get("ok")),
            "ms": ms,
            "args": tool_args,
        })

        if name == "notify_user" and result.get("ok"):
            title = str(result.get("title") or "Nexus")
            message = str(result.get("message") or "")
            if notify:
                try:
                    notify(title, message)
                except Exception:
                    pass
            emit({"type": "notify", "title": title, "message": message})

        pointer_trace = []
        if isinstance(result, dict) and isinstance(result.get("pointer_trace"), list):
            for step in result["pointer_trace"][:160]:
                if not isinstance(step, dict):
                    continue
                try:
                    px = int(round(float(step.get("x"))))
                    py = int(round(float(step.get("y"))))
                except (TypeError, ValueError):
                    continue
                pointer_trace.append({
                    "x": px, "y": py,
                    "label": str(step.get("label") or "")[:60],
                    "action": str(step.get("action") or ""),
                })
        if name in ("computer_ui_act", "computer_pointer", "computer_keyboard",
                    "computer_browser", "sandbox_ui_act") \
                and result.get("ok") and (result.get("pointer") or pointer_trace):
            emit({
                "type": "computer_action",
                "name": name,
                "action": str(args.get("action") or ""),
                "control": (result.get("control") or {}).get("control") or "",
                "window": (result.get("control") or {}).get("window") or "",
                "pointer": result.get("pointer"),
                "pointer_trace": pointer_trace,
            })
        if name == "todo_write" and result.get("ok"):
            emit({"type": "todo", "items": result.get("items") or []})
        if name in ("fs_write", "fs_edit") and result.get("ok"):
            self._record_change(result)
            if name == "fs_write" and result.get("path"):
                # 只记录到会话文件列表；单个文件的卡片改成轮末的改动汇总，避免刷屏
                self.store.add_file(session_id, result["path"], result.get("name") or "",
                                    result.get("bytes") or 0)
        if name in ("docx_write", "xlsx_write", "pptx_write", "html_to_pptx",
                    "office_edit") and result.get("ok") and result.get("path"):
            self.store.add_file(session_id, result["path"], result.get("name") or "",
                                result.get("bytes") or 0)
            emit({"type": "files", "items": [{
                "path": result["path"], "name": result.get("name") or "",
                "size": result.get("bytes") or 0,
            }]})
        image_observation = None
        if result.get("ok") and (
                name in ("computer_screenshot", "sandbox_screenshot", "screenshot_capture",
                         "view_image")
                or name.startswith("computer_") or name.startswith("sandbox_")):
            # 图片作为 tool 结果之后的 user 观察发送，兼容 OpenAI 工具消息只接受
            # 字符串 content 的实现；不写长期文件，也不加入文件卡片。
            # 同一轮只保留最新一帧；旧图像在整批工具调用结束后统一降级。
            image_data = str(result.get("image_base64") or "")
            if image_data:
                mime = str(result.get("image_mime") or "image/jpeg")
                if name == "view_image":
                    obs_text = (f"Image attached from {result.get('path') or 'the file'} "
                                "for visual inspection.")
                elif name == "screenshot_capture":
                    obs_text = "这是当前屏幕截图，仅用于分析界面。"
                else:
                    obs_text = "这是刚才模型电脑的画面，仅用于当前工作观察。"
                image_observation = {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": obs_text},
                        {"type": "image_url",
                         "image_url": {"url": f"data:{mime};base64,{image_data}"}},
                    ],
                }
        if name == "app_focus_capture" and result.get("ok") and result.get("path"):
            self.store.add_file(session_id, result["path"], result.get("name") or "窗口截图", 0)
            emit({"type": "files", "items": [{
                "path": result["path"], "name": result.get("name") or "窗口截图", "size": 0,
            }]})
        if name == "screenshot_capture" and result.get("ok"):
            self.store.add_file(session_id, result.get("path", ""), "截图", 0)
            emit({"type": "files", "items": [{
                "path": result.get("path", ""), "name": "屏幕截图", "size": 0,
            }]})
        if name == "subagent" and result.get("ok"):
            for change in result.get("changes") or []:
                if isinstance(change, dict):
                    self._record_change(change)
            new_files = [item for item in (result.get("files") or [])
                         if isinstance(item, dict) and item.get("path")]
            if new_files:
                for item in new_files:
                    self.store.add_file(session_id, item["path"],
                                        item.get("name") or "", item.get("size") or 0)
                emit({"type": "files", "items": [{
                    "path": item["path"], "name": item.get("name") or "",
                    "size": item.get("size") or 0,
                } for item in new_files]})
            if (name != "subagent" and isinstance(result.get("usage"), dict)):
                self.store.add_usage_event(
                    result["usage"], session_id=session_id, kind=f"tool:{name}",
                    provider=str(self.config.active_provider()),
                    model=str(self.config.active_model()),
                )

        payload_result = result
        if isinstance(result, dict):
            internal = set()
            if result.get("image_base64"):
                internal.add("image_base64")
            if name.startswith("computer_") or name.startswith("sandbox_"):
                internal.add("pointer_trace")
            if internal:
                payload_result = {k: v for k, v in result.items() if k not in internal}
        from .tool_results import PAGE_CHARS, page_payload
        page_chars = int(self.config.get("tools.result_page_chars") or 0) or PAGE_CHARS
        if name in ("skill_use", "plugin_api"):
            # 文档类工具保留较大的首页，但仍可通过 result_ref 读取全文。
            payload = page_payload(payload_result, tool_message_id,
                                   max(DOC_RESULT_CHARS, page_chars))
        else:
            payload = page_payload(payload_result, tool_message_id, page_chars)
        tool_message = {"role": "tool", "tool_call_id": call_id, "content": payload}
        if image_observation is not None:
            # 由调用方在 tool 消息后追加，保持 tool_call_id 配对和消息顺序。
            tool_message["_image_observation"] = image_observation
        return tool_message

    def _ask_user(self, args: dict, emit, ask, cancel) -> dict:
        if self._voice_mode:
            return {"ok": False, "error": "语音控制模式不能向用户提问，请直接完成或简短回复"}
        question = str(args.get("question") or "").strip()
        if not question:
            return {"ok": False, "error": "缺少 question"}
        options = [str(o).strip()[:120] for o in (args.get("options") or []) if str(o).strip()][:6]
        allow_text = bool(args.get("allow_text", True))
        req = {
            "type": "ask_request",
            "id": "a" + uuid.uuid4().hex[:10],
            "question": question[:500],
            "options": options,
            "allow_text": allow_text,
        }
        emit(req)
        if ask is None:
            return {"ok": False, "error": "当前环境不支持提问，请直接用文字询问用户"}
        if cancel is not None and cancel.is_set():
            return {"ok": False, "cancelled": True, "error": "已停止"}
        try:
            reply = ask(req)
        except Exception:
            reply = None
        if not isinstance(reply, dict) or reply.get("cancelled"):
            return {"ok": False, "cancelled": True, "error": "用户没有回答"}
        answer = str(reply.get("answer") or "").strip()[:2000]
        if not answer and options:
            try:
                idx = int(reply.get("option"))
                if 0 <= idx < len(options):
                    answer = options[idx]
            except (TypeError, ValueError):
                pass
        if not answer:
            return {"ok": False, "error": "用户没有回答"}
        return {"ok": True, "answer": answer, "output": answer}

    def _confirm_required(self) -> bool:
        """完全访问模式与语音控制模式下不再逐条确认，其余模式沿用工具自身的确认标记。"""
        if self._voice_mode:
            return False
        return str(self.config.get("mode") or "supervised").lower() != "full"

    def _ask_confirm(self, tool, args: dict, emit, confirm, cancel) -> bool:
        if confirm is None:
            return False
        command = ""
        title = "需要你确认"
        detail = "这个操作会修改系统或打开外部程序。"
        if tool.name == "shell_run":
            command = " ".join([str(args.get("program") or "")] + [str(a) for a in (args.get("args") or [])])
            title = "要执行这条命令吗？"
            detail = "只读诊断命令，结果会返回给我分析。"
        elif tool.name == "desktop_cli":
            script = str(args.get("script") or "")
            if not script and isinstance(args.get("commands"), list):
                script = "\n".join(str(x) for x in args.get("commands"))
            command = script[:600]
            title = "要执行桌面控制脚本吗？"
            detail = "会在你的桌面上按脚本依次操作窗口与界面控件。"
        elif tool.name == "app_open":
            command = str(args.get("path") or "")
            title = "要打开这个位置吗？"
            detail = "会用系统默认程序打开。"
        elif tool.name == "app_launch":
            from .tools.app_tools import APPS

            name = str(args.get("app") or "").lower()
            label = APPS.get(name, (name, []))[0]
            command = name
            title = f"要打开{label}吗？"
            detail = "会在你的桌面上启动这个程序。"
        elif tool.name == "fs_delete":
            paths = [str(p) for p in (args.get("paths") or []) if str(p).strip()]
            command = "\n".join(paths[:20])
            title = f"要删除这 {len(paths)} 个文件吗？"
            detail = "文件会移到回收站，不会直接永久删除。"
        elif tool.name == "shell_exec":
            command = str(args.get("command") or "")
            title = "要执行这条命令吗？"
            detail = "命令会以 PowerShell 运行，可能修改系统或文件。"
        elif tool.name == "schedule_task":
            interval = args.get("interval_minutes")
            command = str(args.get("prompt") or "")
            title = "要创建定时任务吗？"
            detail = (f"每 {interval} 分钟自动执行：{command}\n"
                      "定时运行不会弹确认，只能使用不需要确认的工具。")
        elif tool.name == "plugin_create":
            title = "要创建这个插件吗？"
            files = args.get("files") if isinstance(args.get("files"), dict) else {}
            detail = (f"插件：{args.get('name') or args.get('id')}（{args.get('id')}）\n"
                      f"文件：{'、'.join(list(files)[:8]) or 'main.py'}\n"
                      "创建后默认停用；请在 设置 → 插件 中确认来源后再启用。")
            command = str(args.get("id") or "")
        elif tool.name in ("computer_start", "sandbox_start"):
            files = args.get("files") or ([] if not args.get("path") else [args["path"]])
            directories = args.get("directories") or []
            names = []
            for item in list(files[:8]) + list(directories[:8]):
                if isinstance(item, dict):
                    item = item.get("path") or item.get("name") or ""
                names.append(str(item))
            command = "\n".join(names)
            title = "要启动模型电脑吗？"
            detail = (
                "模型电脑拥有独立的临时 Windows 文件系统和注册表，不会接管你的鼠标键盘。\n"
                "所选文件和项目会复制到本次工作区，不直接修改宿主原文件；默认断网。"
                "关闭后电脑内的安装、修改和本次副本全部删除，只有主动导出的文件会保留。"
            )
        elif tool.name in ("computer_stop", "sandbox_stop"):
            title = "要关闭并清除模型电脑吗？"
            detail = "未导出的安装、项目修改、文件、截图和输出将立即删除，且无法恢复。"
        elif tool.name in ("computer_enable", "sandbox_enable"):
            title = "要请求管理员授权启用 Windows 沙盒吗？"
            detail = "这是 Windows 可选功能，启用后通常需要手动重启电脑；Nexus 不会自动重启。"
        elif tool.name == "ui_act":
            from .tools import desktop_tools

            info = desktop_tools.describe(args)
            action = str(args.get("action") or "click")
            action_text = {
                "click": "单击", "double_click": "双击", "right_click": "右键",
                "focus": "聚焦", "invoke": "触发", "set_text": "写入文字",
                "send_keys": "发送按键", "click_many": "批量点击",
            }.get(action, action)
            if info.get("error"):
                title = "这个操作无法执行"
                detail = f"{info['error']}\n你可以取消，或让我重新查找窗口和元素。"
            else:
                target = info.get("control") or info.get("type") or "元素"
                title = f"要在「{info.get('window') or '窗口'}」上{action_text}吗？"
                detail = f"目标：{target}（{info.get('type') or '控件'}）"
                if info.get("text"):
                    detail += f"\n内容：{info['text']}"
                command = f"{args.get('path') or ''}  {action}"
        else:
            title = f"要执行「{tool.name}」吗？"
            detail = (str(getattr(tool, "description", "") or "插件工具")[:300] +
                      "\n这个操作由插件提供，结果会返回给我。")
            try:
                command = json.dumps(args, ensure_ascii=False)[:500]
            except (TypeError, ValueError):
                command = str(args)[:500]
        req = {
            "type": "confirm_request",
            "id": "c" + uuid.uuid4().hex[:10],
            "title": title,
            "detail": detail,
            "command": command,
            "tool": tool.name,
        }
        emit(req)
        try:
            return bool(confirm(req))
        except Exception:
            return False

    # ---------------- 离线 ----------------
    def _offline(self, session_id: int, text: str, emit, cancel) -> None:
        emit({"type": "state", "status": "working"})
        answer = offline_answer(text, self.registry, emit, cancel)
        try:
            # 绿色版与安装版使用各自独立的 data 目录；把实际路径写进回复，
            # 避免用户已在另一个版本填过 Key 却以为当前版本也应自动生效。
            answer = (
                f"当前配置目录：{self.config.dir}\n"
                "（绿色版与安装版分别保存配置与 API Key，换版本后需要重新填写一次。）\n\n"
                + answer
            )
        except Exception:
            pass
        self._stream_answer(session_id, answer, emit)

    def _stream_answer(self, session_id: int, answer: str, emit) -> None:
        msg_id = "m" + uuid.uuid4().hex[:10]
        for i in range(0, len(answer), 60):
            emit({"type": "assistant_delta", "id": msg_id, "text": answer[i:i + 60]})
        emit({"type": "assistant_done", "id": msg_id, "text": answer})
        saved_id = self.store.add_message(session_id, "assistant", answer, {"offline": True})
        self._turn_finalized = True
        idle_evt = {"type": "state", "status": "idle"}
        if saved_id:
            idle_evt["assistant_message_id"] = int(saved_id)
        emit(idle_evt)


# ---------------- 离线诊断（无模型也可用） ----------------
def _tool_call(registry: Registry, name: str, args: dict, emit, cancel) -> dict:
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    call_id = "t" + uuid.uuid4().hex[:8]
    tool = registry.get(name)
    emit({"type": "tool_start", "id": call_id, "name": name, "args": args,
          "activity": tool.activity if tool is not None else "",
          "origin": tool.origin if tool is not None else ""})
    started = time.perf_counter()
    result = registry.dispatch(name, args)
    ms = int((time.perf_counter() - started) * 1000)
    emit({
        "type": "tool_end", "id": call_id, "name": name, "ok": bool(result.get("ok")),
        "summary": _short(result.get("output") or result.get("error") or "完成"), "ms": ms,
    })
    return result


def offline_answer(text: str, registry: Registry, emit=None, cancel=None) -> str:
    """不依赖模型的规则式排查，断网时仍可给出可用结论。"""
    emit = _Emitter(emit)
    raw = text or ""
    low = raw.lower()

    def call(name: str, args: dict) -> dict:
        return _tool_call(registry, name, args, emit, cancel)

    if any(k in raw for k in NET_KEYS):
        ping = call("net_diag", {"action": "ping", "target": "223.5.5.5"})
        ping_ok = bool(ping.get("ok"))
        conf = call("net_diag", {"action": "ipconfig"})
        summary = conf.get("summary") or {}
        gateways = summary.get("gateway") or []
        proxy = call("net_diag", {"action": "proxy"}).get("proxy") or {}
        dns_ok = None
        dns_res = {}
        if ping_ok:
            dns_res = call("net_diag", {"action": "dns", "target": "www.baidu.com"})
            dns_ok = bool(dns_res.get("ok"))

        lines = ["我按顺序检查了这台电脑的网络："]
        lines.append(f"- 外网连通：{'正常' if ping_ok else '失败（ping 223.5.5.5 不通）'}")
        if gateways:
            lines.append(f"- 默认网关：{gateways[0]}")
        else:
            lines.append("- 默认网关：没有获取到")
        if summary.get("ipv4"):
            lines.append(f"- 本机 IP：{summary['ipv4'][0]}")
        if dns_ok is not None:
            lines.append(f"- 域名解析：{'正常' if dns_ok else '失败（nslookup 查不到）'}")
        if proxy.get("enabled"):
            lines.append(f"- 系统代理：已开启（{proxy.get('server') or '未填写地址'}）")

        lines.append("")
        lines.append("判断和建议：")
        if not ping_ok and not gateways:
            lines.append("1. 电脑没有连上路由器，属于本地网络断开。")
            lines.append("2. 检查 Wi-Fi 是否连上、网线是否插好，笔记本确认没开飞行模式。")
            lines.append("3. 如果 Wi-Fi 列表里看不到家里的网络，重启一下路由器。")
        elif not ping_ok:
            lines.append("1. 电脑连上了路由器，但出不了外网，问题多半在路由器或宽带。")
            lines.append("2. 把路由器/光猫断电 30 秒再通电，等 2 分钟重试。")
            lines.append("3. 用手机连同一个 Wi-Fi 试试：手机也不行就是宽带问题，联系运营商。")
        elif dns_ok is False:
            lines.append("1. 能连外网，但域名解析失败，这是 DNS 问题。")
            lines.append("2. 可以先清空 DNS 缓存（在对话里说「清一下 DNS 缓存」，确认后我执行）。")
            lines.append("3. 还不行就把 DNS 改成 223.5.5.5 和 119.29.29.29。")
        elif proxy.get("enabled"):
            lines.append("1. 基础网络正常，但系统代理开着，部分软件可能因此打不开网页。")
            lines.append("2. 关掉代理软件，或在 Windows 设置里关闭代理后重试。")
        else:
            lines.append("1. 基础网络正常，问题可能在目标网站或具体应用。")
            lines.append("2. 换个浏览器/重启应用再试；如果是某个网站，可能它自己故障了。")
            lines.append("3. 需要我进一步检查某个网站或端口，直接告诉我地址。")
        return "\n".join(lines)

    if any(k in raw for k in ("进程", "卡", "内存", "cpu", "占用", "风扇")):
        res = call("proc_list", {"sort": "mem", "limit": 10})
        return (
            "我看了下当前占用内存最多的程序：\n\n"
            f"{res.get('output') or res.get('error')}\n\n"
            "如果电脑卡：\n"
            "1. 优先关掉占用最高的程序（在任务管理器里结束）。\n"
            "2. 浏览器标签页太多也会很占内存，关掉不用的。\n"
            "3. 重启一次电脑能释放大部分占用。"
        )

    if any(k in raw for k in ("配置", "电脑信息", "系统信息", "什么系统", "内存多大", "磁盘")):
        res = call("sys_info", {})
        return f"这台电脑的基本情况：\n\n{res.get('output') or res.get('error')}"

    if any(k in raw for k in ("端口", "占用端口", "监听")):
        m = re.search(r"(\d{2,5})", raw)
        args = {"action": "ports"}
        if m:
            args["port"] = int(m.group(1))
        res = call("net_diag", args)
        return f"端口检查结果：\n\n{res.get('output') or res.get('error')}\n\n需要结束占用端口的程序时，告诉我程序名。"

    if any(k in raw for k in ("服务", "service")):
        res = call("service_list", {"limit": 30})
        return f"当前服务状态（节选）：\n\n{res.get('output') or res.get('error')}"

    if any(k in raw for k in ("下载", "文件", "目录", "文件夹")):
        target = str(Path.home() / "Downloads")
        res = call("fs_list", {"dir": target})
        return f"这是下载文件夹的内容：\n\n{res.get('output') or res.get('error')}"

    return (
        "现在还没有配置 AI 模型，我先用离线模式帮你。\n\n"
        "离线可以直接做的事：\n"
        "1. 网络排查：说「我上不了网」「帮我 ping 一下 xxx」「查一下 DNS」。\n"
        "2. 电脑状态：说「电脑好卡」「看看配置」「哪个程序占内存」。\n"
        "3. 文件相关：说「看看下载文件夹」（只能读，写文件请先配置模型或在设置里操作）。\n\n"
        "想要完整对话、写文档、做网页，点右上角设置填一个模型密钥即可。"
    )

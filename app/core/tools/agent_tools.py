"""Agent 级工具：把任务交给独立上下文的子代理，只把结论带回主循环。"""
from __future__ import annotations

import json
import threading
import time
import uuid

from .. import audit as runtime_audit
from .. import thinking
from ..config import Config
from ..llm import Cancelled, LLMClient, LLMError
from ..safety import Safety
from . import exclude_for
from .registry import Registry, Tool

# 只读子代理（explore / plan）能看到的工具。
READONLY_TOOLS = frozenset({
    "fs_read", "fs_list", "fs_search", "fs_glob",
    "web_search", "web_fetch",
    "sys_info", "proc_list", "service_list", "net_diag", "office_read",
})

# 通用子代理也不能碰的能力：命令、桌面控制、删除、用户交互、递归与插件开发。
SUBAGENT_BLOCKED = frozenset({
    "subagent", "operator_wait", "operator_status", "operator_stop",
    "ask_user", "notify_user", "todo_write",
    "memory_save", "memory_forget", "skill_use",
    "shell_run", "shell_exec",
    "app_open", "app_launch",
    "fs_delete",
    "ui_act", "release_control",
    "screenshot_capture", "app_focus_capture",
    "schedule_task", "cancel_schedule",
    "plugin_create", "plugin_reload", "plugin_list",
    "computer_reflex",
})

SUBAGENT_KINDS = ("explore", "plan", "general", "computer")
SUBAGENT_DEFAULT_STEPS = {"explore": 8, "plan": 6, "general": 12,
                          "query": 8, "review": 10, "build": 14}
SUBAGENT_MAX_STEPS = {"explore": 10, "plan": 8, "general": 16,
                      "query": 12, "review": 14, "build": 18}
SUBAGENT_RESULT_CHARS = 4000
SUBAGENT_TOOL_CHARS = 4000
COMPUTER_BLOCKED = frozenset({
    "computer_start", "computer_stop", "computer_enable", "computer_export",
})
COMPUTER_HISTORY_GROUPS = 10
# 电脑子代理每步都要上传画面：限制默认分辨率与质量，避免大图拖慢推理往返。
COMPUTER_FRAME_WIDTH = 960
COMPUTER_FRAME_QUALITY = 70
COMPUTER_FRAME_TOOLS = frozenset({
    "computer_screenshot", "computer_keyboard", "computer_pointer",
    "computer_ui_act", "computer_browser",
})
COMPUTER_MAX_FRAME_WIDTH = 1024
COMPUTER_MAX_FRAME_QUALITY = 80

# 后台电脑操作代理：主代理启动后立即拿回 task_id，通过 operator_wait/status/stop 监督。
_OPERATORS_LOCK = threading.Lock()
_OPERATORS: dict[str, dict] = {}
_OPERATOR_KEEP = 24


class _CancelLink:
    """同时响应自身停止按钮与主对话的取消事件。"""

    def __init__(self, own: threading.Event, parent=None):
        self.own = own
        self.parent = parent

    def is_set(self) -> bool:
        if self.own.is_set():
            return True
        return bool(self.parent is not None and self.parent.is_set())

# 同批次子代理互发消息用的本地工具：只注入给带 mailbox 的子代理，不进入主注册表。
PEER_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "agent_message",
        "description": ("给同一批次里的另一个子代理发一条简短消息，不等待回复。"
                        "只发必要事实（路径、行号、失败用例）。"),
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "目标代理 id（如 A2），或 main"},
                "content": {"type": "string", "description": "不超过 400 字"},
            },
            "required": ["to", "content"],
        },
    },
}

_KIND_LABELS = {
    "explore": ("只读调研", "read-only research"),
    "plan": ("制定计划", "planning"),
    "general": ("通用任务", "general-purpose"),
    "query": ("联网查询", "web research"),
    "review": ("独立审查", "independent review"),
    "build": ("构建实现", "build"),
    "computer": ("电脑操作", "computer operation"),
}


def _brief(result: dict, limit: int = SUBAGENT_TOOL_CHARS) -> str:
    """子代理看到的工具结果：保留结构，超长时按字段压缩。"""
    if isinstance(result, dict):
        # 图片与模拟指针轨迹只作为内部观察/前端动画，不进入子代理文本历史。
        result = {key: value for key, value in result.items()
                  if key not in ("image_base64", "pointer_trace")}
    payload = json.dumps(result, ensure_ascii=False)
    if len(payload) <= limit:
        return payload
    slim = dict(result)
    slim["truncated"] = True
    for key, value in list(slim.items()):
        if isinstance(value, str) and len(value) > 1000:
            slim[key] = value[:1000] + "…"
        elif isinstance(value, list) and len(value) > 40:
            slim[key] = value[:40]
    payload = json.dumps(slim, ensure_ascii=False)
    if len(payload) <= limit:
        return payload
    return json.dumps({
        "ok": bool(result.get("ok")),
        "error": result.get("error") or "",
        "truncated": True,
        "note": "结果过大，请缩小查询范围或调小 limit 后再试。",
    }, ensure_ascii=False)


def build_computer_prompt(max_steps: int = 0) -> str:
    """专用电脑操作代理的极简系统提示：只管快速、通用地操作模型电脑。"""
    return (
        "You are Nexus Computer Operator, a dedicated agent that operates the guest "
        "Model Computer through computer_* tools only.\n"
        "You run in their own short context in the background; the main agent supervises you "
        "and only receives your final report.\n\n"
        "Rules:\n"
        "- Work only inside the model computer; never touch the host desktop, files or shell.\n"
        "- Do not narrate each step. Call tools until the task is done, then report briefly.\n"
        "- There is no fixed step limit. If the same action keeps producing no progress, stop "
        "looping and report the blocker clearly; the main agent can stop you at any time.\n"
        "- If a tool fails twice, change approach or stop.\n"
        "- Never ask the user; report a blocker instead.\n"
        "- Verify the real result once after a batch or important change; do not re-read state "
        "that has not changed.\n"
        f"- Supported tools are computer_* only; computer_start/stop/export are handled by the "
        "main agent.\n\n"
        "Speed protocol (mandatory for continuous work):\n"
        "1. Semantic first: computer_ui_find labels=true / computer_ui_tree for native windows; "
        "computer_browser snapshot detail=full read_text=true for pages; computer_browser eval "
        "to read compact DOM state on web apps or games.\n"
        "2. One call = act + observe: set capture=true on computer_keyboard / computer_pointer / "
        "computer_ui_act / computer_browser actions to receive the post-action frame in the SAME "
        "tool call. Never pair one input call with a separate computer_screenshot call per step.\n"
        "3. For canvas/self-drawn UI, pass capture=true with a compact region=[x,y,w,h] (and "
        "max_width=640-900, quality=70-80). Use computer_keyboard keys such as left/up/space; "
        "tune hold_ms/interval_ms for fast key input. For sequential clicks that need fresh "
        "screen feedback each step, prefer computer_reflex; if the user explicitly wants "
        "manual step-by-step clicks, one computer_pointer(action=click, x, y, capture=true) "
        "per step (no move+wait sequence) and no commentary.\n"
        "4. Batch flat static siblings with click_many / batch_click only when targets are known "
        "and do not change during the batch; for targets that change after each click use "
        "computer_reflex instead of pre-reading DOM/coordinates and batch-clicking. Use "
        "keyboard shortcuts and computer_keyboard action=type instead of clicking characters "
        "one by one. Use computer_wait instead of polling sleeps.\n"
        "5. For repeated native-app operations use computer_exec only when the task permits "
        "commands; for GUI-only tasks stay on window, pointer and keyboard tools.\n"
        "6. Keep observations small: crop to the relevant area, avoid full-screen images, and "
        "trust the latest frame after an action.\n"
        "7. Output only the next tool call. Do not write analysis text or step commentary "
        "alongside the call.\n"
        "8. High-frequency interaction: for batches of clicks or screens with many targets that "
        "need the latest frame each step, call computer_reflex once with a short goal and "
        "duration_ms=15000-60000. It runs a multi-wave wheel-battle loop (16 requests per wave "
        "every 15 ms up to 32) to hide slow first-token latency and returns the final frame; "
        "each step is still your decision from the latest frame. control=grid with rows/cols for "
        "regular grids (tables, icon arrays, keypads, boards), control=click for 0-1000 "
        "normalized coordinates, control=keys with single-character choices for key streams. "
        "Use region=[x,y,w,h], max_width=320-512, max_steps/stall_steps when known; set "
        "ahead=2-8 when several next targets are predictable from the current frame (one "
        "response lists several actions; the tool executes them step by step and re-plans if "
        "the screen does not change), keep ahead=1 when the next target depends on random "
        "screen changes. Do not call computer_screenshot between reflex steps.\n\n"
        "App locating: if the target app is not in computer_ui_windows, do not rescan the same "
        "list. Check minimized windows first; minimize blocking windows via their title-bar "
        "minimize button, or show the desktop with computer_keyboard keys=\"win+d\", screenshot "
        "it and open the desktop icon; or press keys=\"win\" / \"win+s\", type the app name with "
        "computer_keyboard action=\"type\" submit=true, then computer_wait(title=...). Verify the "
        "window is foreground before acting.\n\n"
        "Final report format:\n"
        "## Result\n"
        "...\n"
        "## Evidence\n"
        "- what tool/result proved it (or screen/file state)\n"
        "## Remaining\n"
        "- ... (or \"none\")\n"
    )


def _tune_computer_args(name: str, args: dict) -> dict:
    """收敛电脑子代理的截图参数，避免每步上传超大的整屏画面。"""
    if not isinstance(args, dict) or name not in COMPUTER_FRAME_TOOLS:
        return args
    if name != "computer_screenshot" and not args.get("capture"):
        return args
    tuned = dict(args)
    try:
        width = int(tuned.get("max_width") or 0)
    except (TypeError, ValueError):
        width = 0
    if width <= 0 or width > COMPUTER_MAX_FRAME_WIDTH:
        width = COMPUTER_FRAME_WIDTH
    try:
        quality = int(tuned.get("quality") or 0)
    except (TypeError, ValueError):
        quality = 0
    if quality <= 0 or quality > COMPUTER_MAX_FRAME_QUALITY:
        quality = COMPUTER_FRAME_QUALITY
    tuned["max_width"] = width
    tuned["quality"] = quality
    return tuned


def _strip_computer_images(messages: list[dict]) -> None:
    """电脑操作代理每轮只保留最新一帧，旧画面降级为文字。"""
    for message in messages:
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        if any(isinstance(part, dict) and part.get("type") == "image_url"
               for part in content):
            message["content"] = "（较早的模型电脑画面已省略，以最新画面为准。）"


def _trim_computer_history(messages: list[dict], keep: int = COMPUTER_HISTORY_GROUPS) -> None:
    """只保留最近若干轮完整工具回合，防止连续操作上下文越滚越大。"""
    starts = [index for index, item in enumerate(messages)
              if index >= 2 and item.get("role") == "assistant" and item.get("tool_calls")]
    if len(starts) <= keep:
        return
    cut = starts[-keep]
    if cut <= 2:
        return
    dropped = cut - 2
    del messages[2:cut]
    messages.insert(2, {
        "role": "user",
        "content": f"（较早的 {dropped} 条电脑操作记录已省略，以当前画面与最新结果为准。）",
    })


def build_subagent_prompt(kind: str, safety: Safety, workspace: str = "",
                          max_steps: int = 8) -> str:
    """子代理系统提示：只读调研、只读计划、通用任务与专用电脑操作。"""
    if kind == "computer":
        return build_computer_prompt(max_steps)
    read_roots = "; ".join(str(p) for p in safety.read_roots(workspace)[:6]) or "(none)"
    write_roots = "; ".join(str(p) for p in safety.write_roots(workspace)[:6]) or "(none)"
    common = (
        "You are a sub-agent of Nexus. You work in your own context; the main agent "
        "will only see your final report.\n\n"
        "Rules:\n"
        "- Do only the assigned task; do not expand scope.\n"
        "- Read before concluding; never guess. Report exact paths, line numbers, "
        "symbols, commands, and errors.\n"
        "- Separate facts from inferences. Say \"not found\" when evidence is missing.\n"
        "- Never repeat the same call. If a tool fails twice, change approach or stop.\n"
        f"- Finish within {max_steps} tool calls, then return the report.\n"
        "- Return at most 800 words. No greetings, praise, or filler.\n"
        "- Write the report in the interface language.\n"
        f"- Readable roots: {read_roots}\n"
    )
    if kind == "explore":
        return common + (
            "- You are read-only: you cannot modify files, run commands, launch programs, "
            "or ask the user.\n\n"
            "Output format:\n"
            "## Findings\n"
            "…\n"
            "## Evidence\n"
            "- path:line — what it shows\n"
            "## Open questions\n"
            "- … (or \"none\")\n"
        )
    if kind == "plan":
        return common + (
            "- You are read-only: you cannot modify files, run commands, launch programs, "
            "or ask the user. Investigate first, then return a concrete plan.\n\n"
            "Output format:\n"
            "## Goal\n"
            "…\n"
            "## Steps\n"
            "1. …\n"
            "## Files\n"
            "- path — what to change\n"
            "## Risks\n"
            "- … (or \"none\")\n"
            "## Verification\n"
            "- how to prove the change works\n"
        )
    return common + (
        "- You can read and write files, use web and office tools, and inspect system "
        "state.\n"
        "- You cannot run commands, launch programs, control the desktop, delete files, "
        "ask the user, or call other sub-agents.\n"
        "- Read a file before editing it; verify after writing.\n"
        f"- Writable roots: {write_roots}\n\n"
        "Output format:\n"
        "## Result\n"
        "…\n"
        "## Changes\n"
        "- path — what changed (or \"none\")\n"
        "## Evidence\n"
        "- command/result/path:line — how it was verified\n"
        "## Remaining\n"
        "- … (or \"none\")\n"
    )


def _tools_for(kind: str, registry: Registry, mode: str) -> tuple[list[dict], set[str]]:
    """按子代理类型筛工具，并返回允许的工具名集合。"""
    if kind == "computer":
        excluded = exclude_for(mode, registry)
        names: set[str] = set()
        for tool in registry.tools():
            if tool.origin != "core-default":
                continue
            if not tool.name.startswith("computer_"):
                continue
            if tool.name in COMPUTER_BLOCKED or tool.name in excluded:
                continue
            if tool.needs_confirm or tool.control or tool.interactive or tool.hidden:
                continue
            names.add(tool.name)
        tools = registry.schemas(include=names) if names else []
        return tools, names
    if kind in ("explore", "plan"):
        tools = registry.schemas(include=READONLY_TOOLS)
        names = {str((item.get("function") or {}).get("name") or "") for item in tools}
        return tools, names
    excluded = exclude_for(mode, registry)
    names: set[str] = set()
    for tool in registry.tools():
        if tool.origin != "core-default":
            continue
        if tool.name in SUBAGENT_BLOCKED or tool.name in excluded:
            continue
        if tool.needs_confirm or tool.control:
            continue
        names.add(tool.name)
    if not names:
        return [], set()
    return registry.schemas(include=names), names


def _collect_artifacts(kind: str, name: str, result: dict,
                       changes: dict[str, dict], files: dict[str, dict]) -> None:
    """记录通用子代理写过的文件，供主循环展示本轮改动。"""
    if kind not in ("general", "build") or not result.get("ok"):
        return
    path = str(result.get("path") or "")
    if not path:
        return
    label = str(result.get("name") or path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1])
    if name in ("fs_write", "fs_edit"):
        added = int(result.get("lines_added") or 0)
        removed = int(result.get("lines_removed") or 0)
        if added or removed:
            entry = changes.setdefault(path, {
                "path": path, "name": label,
                "lines_added": 0, "lines_removed": 0,
            })
            entry["lines_added"] += added
            entry["lines_removed"] += removed
        if name == "fs_write":
            files[path] = {
                "path": path, "name": label,
                "size": int(result.get("bytes") or 0),
            }
    elif name in ("docx_write", "xlsx_write", "pptx_write", "html_to_pptx",
                  "office_edit"):
        files[path] = {
            "path": path, "name": label,
            "size": int(result.get("bytes") or 0),
        }


def _add_usage(total: dict, usage) -> None:
    if not isinstance(usage, dict):
        return
    for key in ("input", "output", "cache_read", "cache_write", "total"):
        total[key] += int(usage.get(key) or 0)


def _run_subagent(config: Config, safety: Safety, registry: Registry, args: dict,
                  cancel=None, workspace: str = "", session_id: int = 0,
                  store=None, prompt: str | None = None,
                  tools_override: tuple[list[dict], set[str]] | None = None,
                  kinds: tuple[str, ...] = SUBAGENT_KINDS,
                  mailbox=None, agent_id: str = "",
                  command_guard=None, preserve_task: bool = False,
                  emit=None) -> dict:
    """子代理执行引擎。

    V3 只用默认参数；V4 通过 prompt / tools_override / kinds / mailbox 复用同一套循环，
    避免两套实现漂移。mailbox 与 command_guard 都是鸭子类型，由调用方定义。
    """
    kind = str(args.get("agent") or "explore").strip().lower()
    if kind not in kinds:
        return {"ok": False, "error": f"未知子代理类型：{kind}"}
    task = str(args.get("task") or "")
    task = task.strip() if preserve_task else " ".join(task.split())
    if not task:
        return {"ok": False, "error": "缺少 task：请写清目标、范围与期望输出"}
    if not config.api_key:
        return {"ok": False, "error": "还没有配置模型，无法启动子代理"}
    mode = str(config.get("mode") or "supervised").lower()
    if kind == "computer" and mode == "safe":
        return {"ok": False, "error": "安全模式不能使用电脑控制子代理，请切换到监管或完全访问模式"}
    if kind in ("general", "build") and mode == "safe":
        return {"ok": False, "error": "安全模式只能使用只读子代理（explore / plan / query / review）"}

    default_steps = SUBAGENT_DEFAULT_STEPS.get(kind, 8)
    try:
        max_steps = int(args.get("max_steps") or default_steps)
    except (TypeError, ValueError):
        max_steps = default_steps
    if kind == "computer":
        # 电脑操作不设步数上限；由主代理通过 operator_stop 或用户停止取消。
        max_steps = 0
    else:
        max_steps = max(3, min(SUBAGENT_MAX_STEPS.get(kind, 16), max_steps))

    if tools_override is not None:
        tools, allowed = list(tools_override[0]), set(tools_override[1])
    else:
        tools, allowed = _tools_for(kind, registry, mode)
    if mailbox is not None:
        tools = list(tools) + [PEER_TOOL_SCHEMA]
        allowed = set(allowed) | {"agent_message"}
    if not tools or not allowed:
        return {"ok": False, "error": "没有可用的子代理工具"}

    computer_mode = kind == "computer"
    fast_level = ""
    if computer_mode:
        provider = str(config.active_provider())
        kind_name = str(config.provider_kind(provider) or "openai")
        fast_level = thinking.fastest_level(
            provider, str(config.active_model()), kind_name)
        # 电脑操作代理按最低延迟档位运行：每步只做一个动作，长思考是主要延迟来源。
        llm = LLMClient(config, {"level": fast_level})
    else:
        llm = LLMClient(config)
    messages: list[dict] = [
        {"role": "system",
         "content": prompt or build_subagent_prompt(kind, safety, workspace, max_steps)},
        {"role": "user", "content": task},
    ]
    steps = 0
    last_text = ""
    seen_calls: set[str] = set()
    # 只读调用的上次返回内容：重复读取时回放，让子代理可以回忆而不是被拒绝。
    replay: dict[str, str] = {}
    changes: dict[str, dict] = {}
    files: dict[str, dict] = {}
    snapshots: dict[str, dict] = {}
    usage_total = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "total": 0}
    zh_label, en_label = _KIND_LABELS.get(kind, (kind, kind))
    if emit is None:
        ctx = Registry.current_context() or {}
        emit = ctx.get("emit") if computer_mode else None

    while True:
        if cancel is not None and cancel.is_set():
            return {"ok": False, "cancelled": True, "error": "已停止"}
        if mailbox is not None:
            # 对等消息：只在下一次请求前投递，不阻塞、不等待回复。
            for sender, note in mailbox.drain(agent_id):
                messages.append({"role": "user", "content": f"[peer:{sender}] {note}"})
        force = (not computer_mode) and max_steps > 0 and steps >= max_steps
        llm_started = time.perf_counter()
        try:
            result = llm.chat(messages, tools=([] if force else tools),
                              cancel=cancel, temperature=0.2)
        except Cancelled:
            if store is not None and any(usage_total.values()):
                store.add_usage_event(
                    usage_total, session_id=session_id or None,
                    kind=f"subagent:{kind}", provider=str(config.active_provider()),
                    model=str(config.active_model()),
                )
            return {"ok": False, "cancelled": True, "error": "已停止"}
        except LLMError as e:
            if store is not None and any(usage_total.values()):
                store.add_usage_event(
                    usage_total, session_id=session_id or None,
                    kind=f"subagent:{kind}", provider=str(config.active_provider()),
                    model=str(config.active_model()),
                )
            return {"ok": False, "error": e.message, "hint": e.hint}
        if computer_mode:
            usage_now = result.get("usage") or {}
            runtime_audit.event(
                "computer_agent", "llm", step=steps + 1,
                ms=int(round((time.perf_counter() - llm_started) * 1000)),
                level=fast_level,
                output=int(usage_now.get("output") or 0),
                input=int(usage_now.get("input") or 0),
                cache_read=int(usage_now.get("cache_read") or 0),
                calls=len(result.get("tool_calls") or []),
            )
        _add_usage(usage_total, result.get("usage"))
        text = str(result.get("text") or "").strip()
        if text:
            last_text = text
        calls = result.get("tool_calls") or []
        if force or not calls:
            summary = (text or last_text).strip()
            if not summary:
                return {"ok": False, "error": "子代理没有给出结论"}
            payload = {
                "ok": True,
                "agent": kind,
                "summary": summary[:SUBAGENT_RESULT_CHARS],
                "output": f"{zh_label}完成：{steps} 步",
                "steps": steps,
                "changes": list(changes.values()),
                "files": list(files.values()),
            }
            if snapshots:
                payload["_file_snapshots"] = list(snapshots.values())
            if agent_id:
                payload["id"] = agent_id
            if store is not None and any(usage_total.values()):
                store.add_usage_event(
                    usage_total, session_id=session_id or None,
                    kind=f"subagent:{kind}", provider=str(config.active_provider()),
                    model=str(config.active_model()),
                )
            if any(usage_total.values()):
                payload["usage"] = usage_total
            return payload

        assistant_msg = {"role": "assistant", "content": text, "tool_calls": calls}
        if result.get("reasoning"):
            # 思考模式下带工具调用的 assistant 消息必须回传 reasoning_content
            assistant_msg["reasoning_content"] = str(result["reasoning"])
        messages.append(assistant_msg)
        pending_images: list[dict] = []
        for index, tc in enumerate(calls):
            call_id = tc.get("id") or f"subagent_{steps + 1}"
            name = (tc.get("function") or {}).get("name") or ""
            raw = (tc.get("function") or {}).get("arguments") or "{}"
            try:
                call_args = json.loads(raw) if isinstance(raw, str) else (raw or {})
                if not isinstance(call_args, dict):
                    call_args = {}
            except json.JSONDecodeError:
                call_args = {}
            if computer_mode:
                call_args = _tune_computer_args(name, call_args)
            if name not in allowed:
                messages.append({
                    "role": "tool", "tool_call_id": call_id,
                    "content": json.dumps({
                        "ok": False,
                        "error": f"子代理不能使用「{name}」",
                    }, ensure_ascii=False),
                })
                continue
            signature = name + "|" + json.dumps(
                call_args, ensure_ascii=False, sort_keys=True, default=str)
            if not computer_mode and signature in seen_calls:
                if name in READONLY_TOOLS and signature in replay:
                    # 只读重复：回放上次内容，不拒绝；需要更多请换 offset/范围。
                    try:
                        payload = json.loads(replay[signature])
                    except (TypeError, ValueError):
                        payload = None
                    if isinstance(payload, dict):
                        payload["deduplicated"] = True
                        payload["note"] = ("与上次读取相同，已回放同一内容；"
                                           "需要更多请换 offset/范围分段读取。")
                        content = json.dumps(payload, ensure_ascii=False)
                    else:
                        content = replay[signature]
                else:
                    content = json.dumps({
                        "ok": True, "deduplicated": True,
                        "note": "相同参数的调用已完成过，结果没有变化；"
                                "请换一种方法或直接收尾。",
                    }, ensure_ascii=False)
                messages.append({
                    "role": "tool", "tool_call_id": call_id, "content": content,
                })
                continue
            if name == "agent_message":
                if mailbox is None:
                    delivered = {"ok": False, "error": "当前没有可通信的同伴代理"}
                else:
                    delivered = mailbox.send(
                        agent_id,
                        str(call_args.get("to") or "").strip(),
                        str(call_args.get("content") or ""),
                    )
                seen_calls.add(signature)
                steps += 1
                messages.append({
                    "role": "tool", "tool_call_id": call_id,
                    "content": json.dumps(delivered, ensure_ascii=False),
                })
                continue
            if command_guard is not None:
                denied = command_guard(name, call_args)
                if denied:
                    seen_calls.add(signature)
                    messages.append({
                        "role": "tool", "tool_call_id": call_id,
                        "content": json.dumps(
                            {"ok": False, "error": denied}, ensure_ascii=False),
                    })
                    continue
            plugins = getattr(registry, "plugins", None)
            verdict = None
            if plugins is not None:
                try:
                    verdict = plugins.hook("tool_pre", {
                        "name": name, "args": call_args, "session_id": session_id,
                        "origin": f"subagent:{kind}",
                    })
                except Exception:
                    verdict = None
            if isinstance(verdict, dict) and verdict.get("deny"):
                messages.append({
                    "role": "tool", "tool_call_id": call_id,
                    "content": json.dumps({
                        "ok": False,
                        "error": str(verdict.get("reason") or "插件拒绝了这次调用"),
                    }, ensure_ascii=False),
                })
                continue
            if isinstance(verdict, dict) and isinstance(verdict.get("args"), dict):
                call_args = verdict["args"]
            seen_calls.add(signature)
            started_at = time.perf_counter()
            if computer_mode and emit:
                emit({"type": "tool_start", "id": "cs-" + call_id, "name": name,
                      "args": call_args, "activity": "", "origin": "computer-agent"})
            dispatch_token = None
            if computer_mode:
                dispatch_token = registry.use_context({
                    "emit": emit, "cancel": cancel, "session_id": session_id,
                    "workspace": workspace, "store": store,
                })
            try:
                tool_result = registry.dispatch(name, call_args)
            finally:
                if dispatch_token is not None:
                    registry.reset_context(dispatch_token)
            if plugins is not None:
                try:
                    post = plugins.hook("tool_post", {
                        "name": name, "args": call_args, "result": tool_result,
                        "session_id": session_id,
                    })
                    if isinstance(post, dict) and isinstance(post.get("result"), dict):
                        tool_result = post["result"]
                except Exception:
                    pass
            if computer_mode and emit:
                ok = bool(isinstance(tool_result, dict) and tool_result.get("ok"))
                result_text = ""
                if isinstance(tool_result, dict):
                    result_text = str(tool_result.get("output")
                                      or tool_result.get("error")
                                      or ("完成" if ok else "失败"))
                tool_ms = int(round((time.perf_counter() - started_at) * 1000))
                shot = str(tool_result.get("image_base64") or "") if isinstance(tool_result, dict) else ""
                runtime_audit.event(
                    "computer_agent", "tool", step=steps + 1, name=name,
                    ok=ok, ms=tool_ms, capture=bool(call_args.get("capture")),
                    image_kb=int(len(shot) * 3 / 4 / 1024) if shot else 0,
                )
                emit({"type": "tool_end", "id": "cs-" + call_id, "name": name,
                      "ok": ok, "summary": result_text[:400],
                      "ms": tool_ms})
                if (ok and isinstance(tool_result, dict)
                        and (tool_result.get("pointer")
                             or isinstance(tool_result.get("pointer_trace"), list))):
                    trace = []
                    for step in (tool_result.get("pointer_trace") or [])[:160]:
                        if not isinstance(step, dict):
                            continue
                        try:
                            px = int(round(float(step.get("x"))))
                            py = int(round(float(step.get("y"))))
                        except (TypeError, ValueError):
                            continue
                        trace.append({
                            "x": px, "y": py,
                            "label": str(step.get("label") or "")[:60],
                            "action": str(step.get("action") or ""),
                        })
                    emit({
                        "type": "computer_action", "name": name,
                        "action": str(call_args.get("action") or ""),
                        "control": "", "window": "",
                        "pointer": tool_result.get("pointer"),
                        "pointer_trace": trace,
                    })
            if isinstance(tool_result, dict):
                before = tool_result.pop("__diff_before", None)
                after = tool_result.pop("__diff_after", None)
                diff_path = str(tool_result.get("path") or "")
                if diff_path and before is not None and after is not None:
                    entry = snapshots.get(diff_path)
                    if entry is None:
                        snapshots[diff_path] = {
                            "path": diff_path,
                            "name": str(tool_result.get("name")
                                        or diff_path.replace("\\", "/").rsplit("/", 1)[-1]),
                            "before": str(before),
                            "after": str(after),
                        }
                    else:
                        entry["after"] = str(after)
            if (computer_mode and isinstance(tool_result, dict)
                    and tool_result.get("ok") and tool_result.get("image_base64")):
                mime = str(tool_result.get("image_mime") or "image/jpeg")
                pending_images.append({
                    "role": "user",
                    "content": [
                        {"type": "text",
                         "text": "这是刚才模型电脑的画面，仅用于当前工作观察。"},
                        {"type": "image_url",
                         "image_url": {
                             "url": f"data:{mime};base64,{tool_result['image_base64']}"}},
                    ],
                })
            _collect_artifacts(kind, name, tool_result, changes, files)
            steps += 1
            brief = _brief(tool_result)
            if name in READONLY_TOOLS:
                replay[signature] = brief
            messages.append({
                "role": "tool", "tool_call_id": call_id,
                "content": brief,
            })
            if not computer_mode and steps >= max_steps:
                # 同一轮里剩余的调用也要补占位结果，保持 tool_call 配对。
                for rest in calls[index + 1:]:
                    rest_id = rest.get("id") or f"subagent_skip_{steps}"
                    messages.append({
                        "role": "tool", "tool_call_id": rest_id,
                        "content": json.dumps({
                            "ok": False, "error": "已达到子代理步数上限，未执行",
                        }, ensure_ascii=False),
                    })
                break
        if pending_images:
            _strip_computer_images(messages)
            messages.append(pending_images[-1])
        if computer_mode:
            _trim_computer_history(messages)

    # 兜底：达到上限后强制模型用现有信息收尾。
    messages.append({
        "role": "user",
        "content": "Stop using tools now. Return the report with what you already found.",
    })
    try:
        result = llm.chat(messages, tools=[], cancel=cancel, temperature=0.2)
        _add_usage(usage_total, result.get("usage"))
        summary = str(result.get("text") or last_text or "").strip()
    except (Cancelled, LLMError) as e:
        return {"ok": False, "error": str(e)}
    if not summary:
        return {"ok": False, "error": "子代理没有给出结论"}
    payload = {
        "ok": True,
        "agent": kind,
        "summary": summary[:SUBAGENT_RESULT_CHARS],
        "output": f"{zh_label}完成：{steps} 步",
        "steps": steps,
        "changes": list(changes.values()),
        "files": list(files.values()),
    }
    if snapshots:
        payload["_file_snapshots"] = list(snapshots.values())
    if agent_id:
        payload["id"] = agent_id
    if store is not None and any(usage_total.values()):
        store.add_usage_event(
            usage_total, session_id=session_id or None,
            kind=f"subagent:{kind}", provider=str(config.active_provider()),
            model=str(config.active_model()),
        )
    if any(usage_total.values()):
        payload["usage"] = usage_total
    return payload


def _operator_snapshot(tid: str) -> dict | None:
    with _OPERATORS_LOCK:
        state = _OPERATORS.get(tid)
        if not state:
            return None
        finished = state["status"] != "running"
        return {
            "task_id": tid,
            "agent": "computer",
            "task": state.get("task") or "",
            "status": state["status"],
            "steps": int(state.get("steps") or 0),
            "repeat_count": int(state.get("repeat_count") or 0),
            "last_action": str(state.get("last_action") or ""),
            "recent_actions": [dict(item) for item in (state.get("recent") or [])],
            "started_at": float(state.get("started_at") or 0),
            "finished_at": float(state.get("finished_at") or 0),
            "elapsed": round((state.get("finished_at") or time.time())
                             - float(state.get("started_at") or time.time()), 1),
            "result": dict(state["result"]) if finished and state.get("result") else None,
        }


def _prune_operators() -> None:
    finished = [tid for tid, state in _OPERATORS.items()
                if state.get("status") != "running"]
    for old in finished[:max(0, len(finished) - _OPERATOR_KEEP)]:
        _OPERATORS.pop(old, None)


def start_computer_operator(config: Config, safety: Safety, registry: Registry,
                            args: dict, ctx: dict | None = None) -> dict:
    """后台启动无步数上限的电脑控制代理，立即返回 task_id 供主代理监督。"""
    ctx = ctx or {}
    args = args or {}
    task = str(args.get("task") or "").strip()
    if not task:
        return {"ok": False, "error": "缺少 task：请写清电脑操作目标、范围与验收标准"}
    mode = str(config.get("mode") or "supervised").lower()
    if mode == "safe":
        return {"ok": False, "error": "安全模式不能使用电脑控制子代理，请切换到监管或完全访问模式"}
    tools, allowed = _tools_for("computer", registry, mode)
    if not tools or not allowed:
        return {"ok": False, "error": "没有可用的电脑控制工具"}
    with _OPERATORS_LOCK:
        for existing_id, existing in _OPERATORS.items():
            if existing.get("status") == "running":
                return {
                    "ok": False,
                    "error": f"已有一个电脑操作代理正在运行（{existing_id}），请先等待完成或停止它",
                    "active_task_id": existing_id,
                    "hint": "调用 operator_wait 等待，或 operator_stop 关闭现有代理后再启动。",
                }
        tid = "op-" + uuid.uuid4().hex[:8]
        cancel = threading.Event()
        done = threading.Event()
        state = {
            "id": tid, "task": task[:800], "status": "running",
            "started_at": time.time(), "finished_at": 0.0,
            "steps": 0, "repeat_signature": "", "repeat_count": 0,
            "last_action": "", "recent": [], "pending": {},
            "cancel": cancel, "done": done, "result": None,
            "session_id": int(ctx.get("session_id") or 0),
        }
        _OPERATORS[tid] = state
        _prune_operators()

    parent_cancel = ctx.get("cancel")
    parent_emit = ctx.get("emit")
    linked_cancel = _CancelLink(cancel, parent_cancel)

    def emit_proxy(event: dict) -> None:
        if isinstance(event, dict):
            kind = str(event.get("type") or "")
            with _OPERATORS_LOCK:
                state = _OPERATORS.get(tid)
                if state is not None:
                    now = time.time()
                    if kind == "tool_start":
                        state["steps"] = int(state.get("steps") or 0) + 1
                        args_data = event.get("args") or {}
                        try:
                            sig = str(event.get("name") or "") + "|" + json.dumps(
                                args_data, ensure_ascii=False, sort_keys=True, default=str)
                        except (TypeError, ValueError):
                            sig = str(event.get("name") or "") + "|" + str(args_data)
                        if sig == state.get("repeat_signature"):
                            state["repeat_count"] = int(state.get("repeat_count") or 0) + 1
                        else:
                            state["repeat_signature"] = sig
                            state["repeat_count"] = 1
                        state.setdefault("pending", {})[str(event.get("id") or "")] = {
                            "name": str(event.get("name") or ""),
                            "args": args_data,
                        }
                    elif kind == "tool_end":
                        pending = state.setdefault("pending", {}).pop(
                            str(event.get("id") or ""), {})
                        name = str(event.get("name") or pending.get("name") or "")
                        summary = str(event.get("summary") or "")[:240]
                        action_args = pending.get("args") or {}
                        action = str(action_args.get("action") or "")
                        state["last_action"] = (
                            f"{name}" + (f"[{action}]" if action else "")
                            + ("：" + summary if summary else ""))
                        recent = state.setdefault("recent", [])
                        recent.append({
                            "at": round(now, 1),
                            "name": name, "action": action,
                            "ok": bool(event.get("ok")),
                            "ms": int(event.get("ms") or 0),
                            "summary": summary,
                            "repeat_count": int(state.get("repeat_count") or 0),
                        })
                        if len(recent) > 12:
                            del recent[:-12]
        if parent_emit is not None:
            try:
                parent_emit(event)
            except Exception:
                pass

    def worker() -> None:
        result: dict
        try:
            result = _run_subagent(
                config, safety, registry,
                {"agent": "computer", "task": task},
                cancel=linked_cancel,
                workspace=str(ctx.get("workspace") or ""),
                session_id=int(ctx.get("session_id") or 0),
                store=ctx.get("store"),
                prompt=build_computer_prompt(),
                tools_override=(tools, allowed),
                kinds=("computer",),
                emit=emit_proxy,
                preserve_task=True,
            )
        except Exception as exc:
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if not isinstance(result, dict):
            result = {"ok": False, "error": "电脑操作代理返回格式异常"}
        result = dict(result)
        if result.get("cancelled"):
            status = "cancelled"
        elif result.get("ok"):
            status = "done"
        else:
            status = "error"
        result["task_id"] = tid
        result["status"] = status
        result["background"] = True
        with _OPERATORS_LOCK:
            state = _OPERATORS.get(tid)
            if state is not None:
                state["result"] = result
                state["status"] = status
                state["finished_at"] = time.time()
                state["done"].set()
            else:
                done.set()

    threading.Thread(target=worker, daemon=True,
                     name=f"nexus-computer-operator-{tid}").start()
    return {
        "ok": True,
        "background": True,
        "task_id": tid,
        "agent": "computer",
        "status": "running",
        "output": "电脑操作代理已在后台启动（无步数上限）",
        "hint": ("用 operator_wait(task_id, timeout=20~30) 等待并监督；"
                 "若 same action 重复次数很高或长时间无进展，用 operator_stop 关闭。"),
    }


def _operator_completed_payload(snapshot: dict) -> dict:
    result = dict(snapshot.get("result") or {})
    status = snapshot.get("status") or "error"
    result.setdefault("ok", status == "done")
    result["task_id"] = snapshot["task_id"]
    result["status"] = status
    result["background"] = True
    result.setdefault("steps", snapshot.get("steps") or 0)
    if not result.get("output"):
        label = "完成" if status == "done" else ("已停止" if status == "cancelled" else "失败")
        result["output"] = f"电脑操作代理{label}：{snapshot.get('steps') or 0} 步"
    return result


def operator_wait(args: dict | None = None) -> dict:
    data = args or {}
    tid = str(data.get("task_id") or "").strip()
    with _OPERATORS_LOCK:
        state = _OPERATORS.get(tid)
        if not state:
            active = [key for key, item in _OPERATORS.items()
                      if item.get("status") == "running"]
            return {"ok": False, "error": f"找不到电脑操作代理任务：{tid or '(空)'}",
                    "active": active}
        done_event = state["done"]
    try:
        timeout = max(1.0, min(120.0, float(data.get("timeout") or 30)))
    except (TypeError, ValueError):
        timeout = 30.0
    finished = done_event.wait(timeout)
    snapshot = _operator_snapshot(tid)
    if not snapshot:
        return {"ok": False, "error": "电脑操作代理状态已丢失"}
    if finished:
        return _operator_completed_payload(snapshot)
    last = snapshot.get("last_action") or "准备中"
    return {
        "ok": True,
        "task_id": tid,
        "agent": "computer",
        "status": "running",
        "steps": snapshot["steps"],
        "elapsed": snapshot["elapsed"],
        "repeat_count": snapshot["repeat_count"],
        "last_action": snapshot["last_action"],
        "recent_actions": snapshot["recent_actions"],
        "output": f"电脑操作代理仍在运行：已执行 {snapshot['steps']} 步，最近：{last}",
        "hint": ("如 repeat_count 很高或连续多次无进展，调用 operator_stop 关闭；"
                 "否则继续 operator_wait。"),
    }


def operator_status(args: dict | None = None) -> dict:
    data = args or {}
    tid = str(data.get("task_id") or "").strip()
    if not tid:
        tasks = []
        with _OPERATORS_LOCK:
            for key, state in list(_OPERATORS.items())[-_OPERATOR_KEEP:]:
                tasks.append({
                    "task_id": key,
                    "status": state.get("status"),
                    "steps": int(state.get("steps") or 0),
                    "last_action": state.get("last_action") or "",
                    "repeat_count": int(state.get("repeat_count") or 0),
                })
        return {"ok": True, "tasks": tasks,
                "output": f"当前记录 {len(tasks)} 个电脑操作代理任务"}
    snapshot = _operator_snapshot(tid)
    if not snapshot:
        return {"ok": False, "error": f"找不到电脑操作代理任务：{tid}"}
    if snapshot["status"] != "running":
        return _operator_completed_payload(snapshot)
    snapshot["ok"] = True
    snapshot["output"] = (
        f"电脑操作代理运行中：{snapshot['steps']} 步，最近：{snapshot['last_action'] or '准备中'}")
    return snapshot


def operator_stop(args: dict | None = None) -> dict:
    data = args or {}
    tid = str(data.get("task_id") or "").strip()
    with _OPERATORS_LOCK:
        state = _OPERATORS.get(tid)
        if not state:
            return {"ok": False, "error": f"找不到电脑操作代理任务：{tid or '(空)'}"}
        cancel = state["cancel"]
        done_event = state["done"]
    cancel.set()
    finished = done_event.wait(3.0)
    snapshot = _operator_snapshot(tid)
    if not snapshot:
        return {"ok": False, "error": "电脑操作代理状态已丢失"}
    if finished:
        result = snapshot.get("result") or {}
        return {
            "ok": True,
            "task_id": tid,
            "status": snapshot["status"],
            "stopped": snapshot["status"] == "cancelled",
            "steps": snapshot["steps"],
            "elapsed": snapshot["elapsed"],
            "summary": str(result.get("summary") or result.get("error") or ""),
            "usage": result.get("usage"),
            "output": f"电脑操作代理已关闭（停止前共 {snapshot['steps']} 步）",
        }
    return {
        "ok": True,
        "task_id": tid,
        "status": "stopping",
        "stopped": True,
        "steps": snapshot["steps"],
        "elapsed": snapshot["elapsed"],
        "output": "已向电脑操作代理发送停止信号，它会在当前调用结束后退出",
        "hint": "稍后再调用 operator_status 确认；若模型电脑也被卡住，可调用 computer_stop。",
    }


def cancel_session_operators(session_id: int) -> None:
    """主对话本轮结束时兜底停止仍在后台运行的电脑代理，防止失控空转。"""
    sid = int(session_id or 0)
    with _OPERATORS_LOCK:
        states = list(_OPERATORS.values())
    for state in states:
        if int(state.get("session_id") or 0) == sid and state.get("status") == "running":
            try:
                state["cancel"].set()
            except Exception:
                pass


def register(reg, config: Config, safety: Safety, registry: Registry, store=None) -> None:
    def subagent(args: dict) -> dict:
        ctx = Registry.current_context() or {}
        if str(args.get("agent") or "").strip().lower() == "computer":
            ctx = dict(ctx)
            ctx.setdefault("store", store)
            return start_computer_operator(config, safety, registry, args, ctx)
        return _run_subagent(
            config, safety, registry, args,
            cancel=ctx.get("cancel"),
            workspace=str(ctx.get("workspace") or ""),
            session_id=int(ctx.get("session_id") or 0),
            store=store,
        )

    reg.add(Tool(
        name="subagent",
        description=(
            "把一个自包含的任务交给独立上下文的子代理，只把结论带回主循环。"
            "agent=explore：大范围只读调研；agent=plan：只读制定实施计划；"
            "agent=general：在沙箱内读写文件、使用网页与办公工具完成一个限定任务"
            "（不能执行命令、控制桌面、删除文件、询问用户或再调用子代理）；"
            "agent=computer：专用电脑操作代理，极简提示词、仅 computer_* 工具、"
            "逐轮保留最新画面并自动合并动作与观察，用于模型电脑里的连续/批量/游戏操作；"
            "它在后台运行且不设步数上限，立即返回 task_id，之后用 operator_wait 等待、"
            "operator_status 查看进度、operator_stop 关闭。"
            "task 要写清目标、范围、路径和期望输出；独立任务可以在一轮里多次调用。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "agent": {
                    "type": "string",
                    "enum": list(SUBAGENT_KINDS),
                    "description": "子代理类型，默认 explore",
                },
                "task": {
                    "type": "string",
                    "description": "任务目标、范围、路径与期望输出",
                },
                "max_steps": {
                    "type": "integer",
                    "description": "其他子代理的步数上限；computer 不设步数上限，此参数忽略",
                },
            },
            "required": ["task"],
        },
        handler=subagent,
        tag="agent",
    ))

    reg.add(Tool(
        name="operator_wait",
        description=(
            "等待后台电脑操作代理完成（最多 timeout 秒，默认 30，最大 120）。"
            "完成时直接返回它的最终报告与用量；超时仍运行时返回 steps、last_action、"
            "repeat_count 与最近动作，供主代理判断是否继续等待或停止。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "subagent(agent=computer) 返回的 task_id"},
                "timeout": {"type": "number", "minimum": 1, "maximum": 120},
            },
            "required": ["task_id"],
        },
        handler=operator_wait, tag="agent",
    ))

    reg.add(Tool(
        name="operator_status",
        description=(
            "查看电脑操作代理状态；不传 task_id 时列出最近任务。完成的任务返回其最终报告。"
        ),
        parameters={
            "type": "object",
            "properties": {"task_id": {"type": "string"}},
        },
        handler=operator_status, read_only=True, tag="agent",
    ))

    reg.add(Tool(
        name="operator_stop",
        description=(
            "停止仍在后台运行的电脑操作代理并释放控制。若代理正卡在重复循环，主代理用它关闭；"
            "如需连模型电脑一起关闭，再调用 computer_stop。"
        ),
        parameters={
            "type": "object",
            "properties": {"task_id": {"type": "string"}},
            "required": ["task_id"],
        },
        handler=operator_stop, tag="agent",
    ))

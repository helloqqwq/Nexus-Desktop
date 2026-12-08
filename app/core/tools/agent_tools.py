"""Agent 级工具：把任务交给独立上下文的子代理，只把结论带回主循环。"""
from __future__ import annotations

import json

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
    "subagent",
    "ask_user", "notify_user", "todo_write",
    "memory_save", "memory_forget", "skill_use",
    "shell_run", "shell_exec",
    "app_open", "app_launch",
    "fs_delete",
    "ui_act", "release_control",
    "screenshot_capture", "app_focus_capture",
    "schedule_task", "cancel_schedule",
    "plugin_create", "plugin_reload", "plugin_list",
})

SUBAGENT_KINDS = ("explore", "plan", "general")
SUBAGENT_DEFAULT_STEPS = {"explore": 8, "plan": 6, "general": 12,
                          "query": 8, "review": 10, "build": 14}
SUBAGENT_MAX_STEPS = {"explore": 10, "plan": 8, "general": 16,
                      "query": 12, "review": 14, "build": 18}
SUBAGENT_RESULT_CHARS = 4000
SUBAGENT_TOOL_CHARS = 4000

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
}


def _brief(result: dict, limit: int = SUBAGENT_TOOL_CHARS) -> str:
    """子代理看到的工具结果：保留结构，超长时按字段压缩。"""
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


def build_subagent_prompt(kind: str, safety: Safety, workspace: str = "",
                          max_steps: int = 8) -> str:
    """三种子代理的系统提示：只读调研、只读计划、通用任务。"""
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
                  command_guard=None, preserve_task: bool = False) -> dict:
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
    if kind in ("general", "build") and mode == "safe":
        return {"ok": False, "error": "安全模式只能使用只读子代理（explore / plan / query / review）"}

    default_steps = SUBAGENT_DEFAULT_STEPS.get(kind, 8)
    try:
        max_steps = int(args.get("max_steps") or default_steps)
    except (TypeError, ValueError):
        max_steps = default_steps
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
    usage_total = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "total": 0}
    zh_label, en_label = _KIND_LABELS.get(kind, (kind, kind))

    for _ in range(max_steps + 1):
        if cancel is not None and cancel.is_set():
            return {"ok": False, "cancelled": True, "error": "已停止"}
        if mailbox is not None:
            # 对等消息：只在下一次请求前投递，不阻塞、不等待回复。
            for sender, note in mailbox.drain(agent_id):
                messages.append({"role": "user", "content": f"[peer:{sender}] {note}"})
        force = steps >= max_steps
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

        messages.append({"role": "assistant", "content": text, "tool_calls": calls})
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
            if signature in seen_calls:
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
            tool_result = registry.dispatch(name, call_args)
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
            _collect_artifacts(kind, name, tool_result, changes, files)
            steps += 1
            brief = _brief(tool_result)
            if name in READONLY_TOOLS:
                replay[signature] = brief
            messages.append({
                "role": "tool", "tool_call_id": call_id,
                "content": brief,
            })
            if steps >= max_steps:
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


def register(reg, config: Config, safety: Safety, registry: Registry, store=None) -> None:
    def subagent(args: dict) -> dict:
        ctx = Registry.current_context() or {}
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
            "（不能执行命令、控制桌面、删除文件、询问用户或再调用子代理）。"
            "task 要写清目标、范围、路径和期望输出；独立任务可以在一轮里多次调用。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "agent": {
                    "type": "string",
                    "enum": ["explore", "plan", "general"],
                    "description": "子代理类型，默认 explore",
                },
                "task": {
                    "type": "string",
                    "description": "任务目标、范围、路径与期望输出",
                },
                "max_steps": {
                    "type": "integer",
                    "description": "最多工具步数；explore 默认 8/最大 10，plan 6/8，general 12/16",
                },
            },
            "required": ["task"],
        },
        handler=subagent,
        tag="agent",
    ))

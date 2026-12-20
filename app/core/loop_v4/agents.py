"""V4 多 Agent 编排：并行派发、对等通信、独立审查角色。

与 V3 的差别只在编排层：单代理循环复用 `agent_tools._run_subagent`，
V4 额外提供

- 新角色：query（联网查询）、review（独立代码审查）、build（构建实现）；
- 并行派发：一次 `subagent` 调用带 `tasks` 数组，按 `after` 分波次执行；
- 对等通信：同批次代理用 `agent_message` 互发短消息，只投递不等待，
  并有条数与长度上限，避免多个代理互相聊天陷入死循环；
- 独立审查：review 代理只读文件、不改产物，命令限定为测试/lint/类型检查。
"""
from __future__ import annotations

import re
import threading
from concurrent.futures import ThreadPoolExecutor

from ..config import Config
from ..safety import Safety, reset_workspace, set_workspace
from ..tools import agent_tools, exclude_for
from ..tools.registry import Registry, Tool

KINDS = ("explore", "plan", "query", "review", "general", "build", "computer")
DEFAULT_STEPS = {"explore": 8, "plan": 6, "query": 8,
                 "review": 10, "general": 12, "build": 14, "computer": 30}
MAX_STEPS = {"explore": 10, "plan": 8, "query": 12,
             "review": 14, "general": 16, "build": 18, "computer": 80}

MAX_PARALLEL = 4
MAX_TASKS = 6
MAX_MESSAGES = 3
MAX_MESSAGE_CHARS = 400
MAX_MAILBOX_TOTAL = 40

QUERY_TOOLS = frozenset({"web_search", "web_fetch"})
REVIEW_TOOLS = frozenset({"fs_read", "fs_list", "fs_search", "fs_glob", "office_read"})

# build 子代理永远不能碰的能力：删除、用户交互、递归、桌面/沙盒生命周期、插件开发。
BUILD_BLOCKED = (agent_tools.SUBAGENT_BLOCKED - {"shell_run", "shell_exec"}) | {
    "computer_enable", "computer_prepare_runtime", "computer_start", "computer_exec",
    "computer_files", "computer_pointer", "computer_keyboard", "computer_ui_act",
    "computer_browser",
    "computer_write_output", "computer_export", "computer_stop",
    "sandbox_enable", "sandbox_start", "sandbox_exec", "sandbox_write_report",
    "sandbox_export", "sandbox_stop",
}

# 审查代理只允许运行验证类命令，且不能包含写操作或版本库回滚。
_REVIEW_ALLOW = re.compile(
    r"(pytest|unittest|compileall|mypy|ruff|flake8|pylint|pyright|eslint|"
    r"\btsc\b|npm\s+(test|run\s+(test|lint|build))|pnpm\s+(test|lint|build)|"
    r"yarn\s+(test|lint|build)|cargo\s+(test|check|clippy)|go\s+(test|vet|build)|"
    r"mvn\s+\S*(test|verify)|gradle\s+\S*(test|check)|"
    r"(python|python3|py)\s+-m\s+(pytest|unittest|compileall|mypy))",
    re.IGNORECASE,
)
_REVIEW_FORBID = re.compile(
    r"(^|[;&|\n]\s*)(rm|del|erase|rmdir|mv|move|cp|copy|sed\s+-i|tee|touch|"
    r"git\s+(reset|checkout|clean|commit|apply)|format)\b|>>?\s*[^&\s]|\$\(|`",
    re.IGNORECASE,
)
# 复合命令按分隔符拆开逐段校验，避免 "pytest\nrm -rf x" 这类绕过。
_COMMAND_SPLIT = re.compile(r"&&|\|\||[;\n|]")


class Mailbox:
    """同批次子代理之间的消息箱：只投递、不阻塞，条数与长度都有硬上限。"""

    def __init__(self, agent_ids):
        self._lock = threading.Lock()
        self._boxes: dict[str, list[dict]] = {str(i): [] for i in agent_ids}
        self._main: list[dict] = []
        self._sent: dict[str, int] = {str(i): 0 for i in agent_ids}
        self._total = 0

    def send(self, sender: str, to: str, text: str) -> dict:
        body = " ".join(str(text or "").split())[:MAX_MESSAGE_CHARS]
        with self._lock:
            if to == sender:
                return {"ok": False, "error": "不能给自己发消息"}
            if to != "main" and to not in self._boxes:
                return {"ok": False, "error": f"未知目标代理：{to}",
                        "valid": sorted(self._boxes) + ["main"]}
            if not body:
                return {"ok": False, "error": "消息内容不能为空"}
            if self._sent.get(sender, 0) >= MAX_MESSAGES:
                return {"ok": False, "error": f"每个代理最多发 {MAX_MESSAGES} 条消息"}
            if self._total >= MAX_MAILBOX_TOTAL:
                return {"ok": False, "error": "本批次消息过多，已停止投递"}
            entry = {"from": sender, "text": body}
            if to == "main":
                self._main.append(entry)
            else:
                self._boxes[to].append(entry)
            self._sent[sender] = self._sent.get(sender, 0) + 1
            self._total += 1
            return {"ok": True, "delivered_to": to,
                    "note": "已投递，对方不会立即回复；继续自己的工作。"}

    def drain(self, agent_id: str) -> list[tuple[str, str]]:
        with self._lock:
            box = self._boxes.get(str(agent_id)) or []
            self._boxes[str(agent_id)] = []
            return [(entry["from"], entry["text"]) for entry in box]

    def main_messages(self) -> list[dict]:
        with self._lock:
            return list(self._main)

    def leftovers(self) -> list[dict]:
        """目标代理已结束、消息没被取走：交给主代理，避免信息静默丢失。"""
        with self._lock:
            out = []
            for to, box in self._boxes.items():
                for entry in box:
                    out.append({"from": entry["from"], "to": to,
                                "text": entry["text"], "undelivered": True})
                self._boxes[to] = []
            return out


def _peer_note(peers) -> str:
    if not peers:
        return ""
    return (
        "\n## Peer agents\n"
        f"- You can call agent_message to send a short note to: {', '.join(peers)}.\n"
        f"- At most {MAX_MESSAGES} messages, each under {MAX_MESSAGE_CHARS} characters, "
        "facts only (paths, line numbers, failing cases).\n"
        "- Never wait for a reply and never ask a question; continue your own task.\n"
        "- Do not edit a file another agent may be editing; keep write scopes disjoint.\n"
    )


def _prompt(kind: str, safety: Safety, workspace: str, max_steps: int, peers) -> str:
    if kind == "computer":
        return agent_tools.build_subagent_prompt(kind, safety, workspace, max_steps)
    if kind in ("explore", "plan", "general"):
        base = agent_tools.build_subagent_prompt(kind, safety, workspace, max_steps)
        return base + _peer_note(peers)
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
    ) + _peer_note(peers)
    if kind == "query":
        return common + (
            "- You research the web. You cannot modify files, run commands, or ask the user.\n"
            "- Prefer primary and official sources; give the URL and, when visible, the date.\n"
            "- Separate what the source states from your own inference.\n\n"
            "Output format:\n"
            "## Answer\n"
            "… (direct answer, 3-8 bullets)\n"
            "## Sources\n"
            "- URL — what it says\n"
            "## Uncertain\n"
            "- … (or \"none\")\n"
        )
    if kind == "review":
        return common + (
            "- You are an independent reviewer. You did not write this code and you do "
            "not fix it. Never modify files.\n"
            "- Check the real files yourself; do not trust the build report without verifying.\n"
            "- Only test/lint/type-check commands are allowed, and only in full-access mode.\n"
            "- Every finding needs evidence: path:line, what is wrong, and why it matters.\n"
            "- If you cannot verify something, say so; do not guess.\n\n"
            "Output format:\n"
            "## Verdict\n"
            "pass / fail\n"
            "## Blockers\n"
            "- path:line — issue — impact (or \"none\")\n"
            "## Major\n"
            "- … (or \"none\")\n"
            "## Minor\n"
            "- … (or \"none\")\n"
            "## Evidence checked\n"
            "- path:line — what you verified\n"
            "## Not covered\n"
            "- … (or \"none\")\n"
        )
    return common + (
        "- You implement the assigned change. You may read and write files, use web and "
        "office tools, and (only in full-access mode) run commands.\n"
        "- You cannot delete files, launch programs, control the desktop, ask the user, "
        "or call other sub-agents.\n"
        "- Read a file before editing it; after writing, read it back or run the project "
        "check and report the real output.\n"
        "- Keep changes inside the given paths; do not refactor unrelated code.\n"
        f"- Writable roots: {write_roots}\n\n"
        "Output format:\n"
        "## Result\n"
        "…\n"
        "## Changes\n"
        "- path — what changed (or \"none\")\n"
        "## Verification\n"
        "- command/result or read-back evidence\n"
        "## Remaining\n"
        "- … (or \"none\")\n"
    )


def _tools_for(kind: str, registry: Registry, mode: str) -> tuple[list[dict], set[str]]:
    if kind == "computer":
        return agent_tools._tools_for("computer", registry, mode)
    if kind == "query":
        tools = registry.schemas(include=QUERY_TOOLS)
    elif kind == "review":
        names = set(REVIEW_TOOLS)
        if mode == "full":
            names |= {"shell_exec", "shell_run"}
        tools = registry.schemas(include=names)
    elif kind == "build":
        excluded = exclude_for(mode, registry)
        names = set()
        for tool in registry.tools():
            if tool.origin != "core-default":
                continue
            if tool.name in BUILD_BLOCKED or tool.name in excluded:
                continue
            if tool.control or tool.interactive:
                continue
            if tool.needs_confirm and mode != "full":
                continue
            names.add(tool.name)
        tools = registry.schemas(include=names) if names else []
    else:
        return agent_tools._tools_for(kind, registry, mode)
    allowed = {str((item.get("function") or {}).get("name") or "") for item in tools}
    return tools, allowed


def _steps(kind: str, value) -> int:
    default = DEFAULT_STEPS.get(kind, 8)
    try:
        steps = int(value or default)
    except (TypeError, ValueError):
        steps = default
    return max(3, min(MAX_STEPS.get(kind, 12), steps))


def _review_guard(name: str, args: dict) -> str | None:
    """审查代理的命令白名单：只允许验证类命令，禁止任何写操作。"""
    if name not in ("shell_exec", "shell_run"):
        return None
    if name == "shell_run":
        return None  # shell_run 自身只放行只读诊断程序
    command = str(args.get("command") or "")
    for segment in _COMMAND_SPLIT.split(command):
        part = segment.strip()
        if not part:
            continue
        if _REVIEW_FORBID.search(part) or not _REVIEW_ALLOW.search(part):
            return "审查代理只能运行测试/lint/类型检查，不能写文件、删除或回滚版本库。"
    return None


def _compose(task: str, shared: str, upstream: str) -> str:
    parts = []
    if shared:
        parts.append("共享背景：\n" + shared)
    if upstream:
        parts.append(upstream)
    parts.append(task)
    return "\n\n".join(parts)


def _one(config: Config, safety: Safety, registry: Registry, args: dict, *,
         cancel, workspace: str, session_id: int, store) -> dict:
    kind = str(args.get("agent") or "explore").strip().lower()
    if kind not in KINDS:
        return {"ok": False, "error": f"未知子代理类型：{kind}（可选 {', '.join(KINDS)}）"}
    task = _compose(str(args.get("task") or "").strip(),
                    str(args.get("context") or "").strip(), "")
    if not task:
        return {"ok": False, "error": "缺少 task：请写清目标、范围与期望输出"}
    mode = str(config.get("mode") or "supervised").lower()
    steps = _steps(kind, args.get("max_steps"))
    tools, allowed = _tools_for(kind, registry, mode)
    if not tools:
        return {"ok": False, "error": f"{kind} 子代理在当前模式下没有可用工具"}
    return agent_tools._run_subagent(
        config, safety, registry,
        {"agent": kind, "task": task, "max_steps": steps},
        cancel=cancel, workspace=workspace, session_id=session_id, store=store,
        prompt=_prompt(kind, safety, workspace, steps, ()),
        tools_override=(tools, allowed), kinds=KINDS,
        command_guard=_review_guard if kind == "review" else None,
        preserve_task=True,
    )


def _worker(config: Config, safety: Safety, registry: Registry, spec: dict,
            shared: str, upstream: str, peers, cancel, workspace: str,
            session_id: int, store, mailbox: Mailbox) -> dict:
    token = set_workspace(workspace) if workspace else None
    try:
        mode = str(config.get("mode") or "supervised").lower()
        tools, allowed = _tools_for(spec["agent"], registry, mode)
        if not tools:
            return {"ok": False, "id": spec["id"], "agent": spec["agent"],
                    "error": "当前模式下没有可用工具"}
        return agent_tools._run_subagent(
            config, safety, registry,
            {"agent": spec["agent"], "task": _compose(spec["task"], shared, upstream),
             "max_steps": spec["max_steps"]},
            cancel=cancel, workspace=workspace, session_id=session_id, store=store,
            prompt=_prompt(spec["agent"], safety, workspace, spec["max_steps"], peers),
            tools_override=(tools, allowed), kinds=KINDS,
            mailbox=mailbox, agent_id=spec["id"],
            command_guard=_review_guard if spec["agent"] == "review" else None,
            preserve_task=True,
        )
    except Exception as exc:  # 单个代理失败不能拖垮整批
        return {"ok": False, "id": spec["id"], "agent": spec["agent"],
                "error": f"{type(exc).__name__}: {exc}"}
    finally:
        if token is not None:
            reset_workspace(token)


def _parallel(config: Config, safety: Safety, registry: Registry, args: dict, *,
              cancel, workspace: str, session_id: int, store) -> dict:
    raw = args.get("tasks") or []
    if len(raw) > MAX_TASKS:
        return {"ok": False,
                "error": f"tasks 最多 {MAX_TASKS} 个，本次给了 {len(raw)} 个；请拆成多次调用"}
    specs: list[dict] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            return {"ok": False, "error": f"第 {index + 1} 个任务不是对象"}
        kind = str(item.get("agent") or "explore").strip().lower()
        if kind not in KINDS:
            return {"ok": False, "error": f"第 {index + 1} 个任务类型未知：{kind}"}
        task = str(item.get("task") or "").strip()
        if not task:
            return {"ok": False, "error": f"第 {index + 1} 个任务缺少 task"}
        after = item.get("after")
        if after is not None:
            try:
                after = int(after)
            except (TypeError, ValueError):
                return {"ok": False,
                        "error": f"第 {index + 1} 个任务的 after 必须是整数索引"}
            if not 0 <= after < index:
                return {"ok": False,
                        "error": (f"第 {index + 1} 个任务的 after={after} 无效："
                                  f"只能指向本批次中更早的任务（0..{index - 1}）")}
        specs.append({"index": index, "id": f"A{index + 1}", "agent": kind,
                      "task": task, "after": after,
                      "max_steps": _steps(kind, item.get("max_steps"))})
    if not specs:
        return {"ok": False, "error": "tasks 为空"}
    if sum(1 for spec in specs if spec["agent"] == "computer") > 1:
        return {"ok": False,
                "error": "电脑控制代理一次只能派发一个，避免多个代理同时争抢同一台模型电脑"}

    shared = str(args.get("context") or "").strip()
    if len(specs) == 1:
        spec = specs[0]
        return _one(config, safety, registry,
                    {"agent": spec["agent"], "task": spec["task"],
                     "max_steps": spec["max_steps"], "context": shared},
                    cancel=cancel, workspace=workspace,
                    session_id=session_id, store=store)

    ids = [spec["id"] for spec in specs]
    mailbox = Mailbox(ids)
    results: dict[str, dict] = {}
    done: set[int] = set()
    while len(done) < len(specs):
        ready = [spec for spec in specs
                 if spec["index"] not in done
                 and (spec["after"] is None or spec["after"] in done)]
        if not ready:
            return {"ok": False, "error": "任务依赖成环或指向了不存在的上游"}
        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(ready))) as pool:
            futures = {}
            for spec in ready:
                peers = [i for i in ids if i != spec["id"]]
                upstream = ""
                if spec["after"] is not None:
                    parent = results.get(f"A{spec['after'] + 1}") or {}
                    upstream = (f"上游代理 A{spec['after'] + 1}（agent="
                                f"{parent.get('agent')}）的报告：\n"
                                f"{str(parent.get('summary') or '')}\n")
                futures[pool.submit(
                    _worker, config, safety, registry, spec, shared, upstream,
                    peers, cancel, workspace, session_id, store, mailbox,
                )] = spec
            for future, spec in futures.items():
                result = future.result()
                result.setdefault("id", spec["id"])
                result.setdefault("agent", spec["agent"])
                result.setdefault("after", spec["after"])
                results[spec["id"]] = result
        done.update(spec["index"] for spec in ready)

    agents = [results[spec["id"]] for spec in specs]
    merged_changes: list[dict] = []
    merged_files: list[dict] = []
    merged_snapshots: list[dict] = []
    usage_total = {"input": 0, "output": 0, "cache_read": 0,
                   "cache_write": 0, "total": 0}
    for result in agents:
        merged_changes.extend(
            item for item in (result.get("changes") or []) if isinstance(item, dict))
        merged_files.extend(
            item for item in (result.get("files") or []) if isinstance(item, dict))
        merged_snapshots.extend(
            item for item in (result.pop("_file_snapshots", None) or [])
            if isinstance(item, dict))
        agent_tools._add_usage(usage_total, result.get("usage"))
    failed = [result["id"] for result in agents if not result.get("ok")]
    summary = "\n\n".join(
        f"[{result['id']} {result['agent']}] {str(result.get('summary') or result.get('error') or '')}"
        for result in agents
    )[:agent_tools.SUBAGENT_RESULT_CHARS]
    payload = {
        "ok": len(failed) < len(agents),
        "mode": "parallel",
        "agents": agents,
        "summary": summary,
        "steps": sum(int(result.get("steps") or 0) for result in agents),
        "changes": merged_changes,
        "files": merged_files,
        "messages": mailbox.main_messages() + mailbox.leftovers(),
    }
    if failed:
        payload["failed"] = failed
    if merged_snapshots:
        payload["_file_snapshots"] = merged_snapshots
    if any(usage_total.values()):
        payload["usage"] = usage_total
    return payload


def run(config: Config, safety: Safety, registry: Registry, args: dict, *,
        cancel=None, workspace: str = "", session_id: int = 0, store=None) -> dict:
    raw = args.get("tasks")
    if isinstance(raw, list) and raw:
        if any(isinstance(item, dict) and str(item.get("agent") or "").strip().lower() == "computer"
               for item in raw):
            return {"ok": False,
                    "error": "电脑操作代理请单独在后台启动：subagent(agent=\"computer\", task=...)，"
                             "不要放进 tasks 并行批次；启动后用 operator_wait/stop 监督。"}
        return _parallel(config, safety, registry, args, cancel=cancel,
                         workspace=workspace, session_id=session_id, store=store)
    if str(args.get("agent") or "").strip().lower() == "computer":
        ctx = dict(Registry.current_context() or {})
        ctx["cancel"] = cancel
        ctx["workspace"] = workspace
        ctx["session_id"] = session_id
        ctx["store"] = store
        return agent_tools.start_computer_operator(config, safety, registry, args, ctx)
    return _one(config, safety, registry, args, cancel=cancel,
                workspace=workspace, session_id=session_id, store=store)


_DESCRIPTION = (
    "把一个自包含任务交给独立上下文的子代理，只把结论带回主循环。"
    "agent 选型：explore 只读调研；plan 只读制定方案；query 联网检索（结论带来源）；"
    "review 独立代码审查（不改文件，只报问题与证据）；general 沙盒内读写文件、网页与办公；"
    "build 在沙盒内构建或改动代码与产物（完全访问模式下可用命令）；"
    "computer 专用电脑操作代理，只操作模型电脑，极简上下文、按最新画面与语义树高速执行连续/批量/游戏操作；"
    "它在后台运行、不设步数上限并立即返回 task_id，随后用 operator_wait 等待、operator_status 查看、operator_stop 关闭。"
    "需要并行时用 tasks 数组一次派发多个任务，用 after 指定依赖；"
    "同一批次的子代理可以用 agent_message 互发短消息。"
    "子代理看不到当前对话，task 里要写清目标、路径、约束与验收标准。"
)

_PARAMETERS = {
    "type": "object",
    "properties": {
        "agent": {"type": "string", "enum": list(KINDS),
                  "description": "单个任务的子代理类型，默认 explore"},
        "task": {"type": "string", "description": "单个任务：目标、范围、路径与期望输出"},
        "max_steps": {"type": "integer",
                      "description": "单个任务最多工具步数；按角色默认 6-14，最大 18（computer 不设步数上限）"},
        "tasks": {
            "type": "array",
            "description": f"并行派发，最多 {MAX_TASKS} 个；给了 tasks 就忽略 agent/task",
            "items": {
                "type": "object",
                "properties": {
                    "agent": {"type": "string", "enum": list(KINDS)},
                    "task": {"type": "string"},
                    "max_steps": {"type": "integer"},
                    "after": {"type": "integer",
                              "description": "依赖本批次中第几个任务（从 0 开始），会收到上游报告"},
                },
                "required": ["task"],
            },
        },
        "context": {"type": "string", "description": "给本批次所有子代理的共享背景"},
    },
    "required": [],
}


def register(reg, config: Config, safety: Safety, registry: Registry,
             store=None) -> None:
    """在 V4 下覆盖 `subagent`：保留 V3 调用方式，增加并行与对等通信。"""

    def subagent(args: dict) -> dict:
        ctx = Registry.current_context() or {}
        return run(config, safety, registry, args,
                   cancel=ctx.get("cancel"),
                   workspace=str(ctx.get("workspace") or ""),
                   session_id=int(ctx.get("session_id") or 0),
                   store=store)

    reg.add(Tool(
        name="subagent",
        description=_DESCRIPTION,
        parameters=_PARAMETERS,
        handler=subagent,
        tag="agent",
    ))

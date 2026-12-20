"""Agent Team：公司式多 Agent 协作团队（0.5.0）。

- 一个团队 = 主 Agent（Lead）+ 若干群组（如地图组 / 内核组 / 前端组 / 玩法设计组），
  每个群组可以有多名副 Agent；
- 每个 Agent 都会持久缓存身份信息、上下文消息记录、工具轨迹、用量与最近汇报
  （保存在数据目录 teams/<team_id>.json）；
- 运行团队时各组/成员并行工作，同批次成员可用 agent_message 互发简短消息；
- 全部成员结束后由主 Agent 汇总各组报告，给出团队级结论与下一步建议；
- 用户可在右侧 Agent Team 面板手动创建/运行，也可由主对话 Agent 通过
  `agent_team` 工具创建并运行。
"""
from __future__ import annotations

import copy
import json
import logging
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import __version__ as NEXUS_VERSION
from .config import Config
from .llm import Cancelled, LLMClient, LLMError
from .loop_v4 import agents as v4_agents
from .safety import Safety, reset_workspace, set_workspace
from .store import Store
from .tools import agent_tools
from .tools.registry import Registry, Tool

log = logging.getLogger("nexus.team")

KINDS = v4_agents.KINDS
DEFAULT_STEPS = {"explore": 8, "plan": 6, "query": 8, "review": 10,
                 "general": 10, "build": 12}
MAX_STEPS = {"explore": 10, "plan": 8, "query": 12, "review": 14,
             "general": 14, "build": 16}

MAX_PARALLEL = 6
MAX_GROUPS = 12
MAX_MEMBERS_PER_GROUP = 8
MAX_TEAMS = 100
MAX_CONTEXT_MESSAGES = 40
MAX_CONTEXT_CHARS = 24000
MAX_REPORT_CHARS = 6000
MAX_MESSAGE_CHARS = 400
MAX_MESSAGES_PER_AGENT_RUN = 3
MAX_MAILBOX_TOTAL = 60
MAX_TRACE_ITEMS = 24
MAX_TEAM_LOG = 160

KIND_LABELS = {
    "explore": "只读调研",
    "plan": "制定计划",
    "query": "联网查询",
    "review": "独立审查",
    "general": "通用任务",
    "build": "构建实现",
}

PEER_TOOL_SCHEMA = agent_tools.PEER_TOOL_SCHEMA


def _now() -> float:
    return time.time()


def _text(value, limit: int = 400) -> str:
    return str(value or "").strip()[:limit]


def _clip(value, limit: int) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[:limit] + "\n…（已截断）"


def _trim_context(context: list[dict]) -> list[dict]:
    """控制单个 Agent 的上下文缓存体积，保留最近的记录。"""
    if len(context) > MAX_CONTEXT_MESSAGES:
        del context[: len(context) - MAX_CONTEXT_MESSAGES]
    while len(context) > 2:
        total = sum(len(str(item.get("content") or "")) for item in context)
        if total <= MAX_CONTEXT_CHARS:
            break
        context.pop(0)
    return context


def _append_context(agent: dict, entry: dict) -> None:
    context = agent.setdefault("context", [])
    context.append(entry)
    _trim_context(context)


def _history_messages(context: list[dict]) -> list[dict]:
    """把持久化上下文转成 LLM 消息，合并连续同角色消息以兼容各厂商接口。"""
    out: list[dict] = []
    for item in context:
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        if out and out[-1]["role"] == role and role == "user":
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": role, "content": content})
    return out


def _compose_task(group: dict, member: dict, team: dict) -> str:
    parts = []
    task = str(member.get("task") or "").strip() or str(group.get("task") or "").strip()
    if task:
        parts.append("## 你本次的任务\n" + task)
    goal = str(team.get("goal") or "").strip()
    if goal:
        parts.append("## 团队总目标\n" + goal)
    if not parts:
        return ""
    return "\n\n".join(parts)


def _agent_system_prompt(team: dict, group: dict, member: dict,
                         peers: list[tuple[str, str]]) -> str:
    lead = team.get("lead") or {}
    read_roots = "; ".join(str(p) for p in team.get("_read_roots", [])[:6]) or "(none)"
    write_roots = "; ".join(str(p) for p in team.get("_write_roots", [])[:6]) or "(none)"
    lines = [
        f'You are {member.get("name")} ({member.get("role") or "团队成员"}), a member of the '
        f'Agent Team "{team.get("name")}".',
        "The team works like a small company: one lead agent coordinates several groups, "
        "and groups work in parallel with clear ownership.",
        "",
        "## Team",
        f'- Team: {team.get("name")}',
        f'- Overall goal: {team.get("goal") or "(see task)"}',
        f'- Lead agent: {lead.get("name") or "主 Agent"} ({lead.get("role") or "Team Lead"})',
        f'- Your group: {group.get("name")}',
        f'- Your identity: {member.get("name")} — {member.get("role") or "团队成员"}',
        f'- Your role type: {member.get("kind")} ({KIND_LABELS.get(member.get("kind"), "")})',
        "",
        "## Rules",
        "- Do only your assigned task; do not expand scope or redo other groups' work.",
        "- Read before concluding; never guess. Report exact paths, line numbers, symbols and errors.",
        "- Never repeat the same tool call with the same arguments. If a tool fails twice, change approach.",
        "- Keep changes inside your ownership; never overwrite files another group may edit.",
        "- Your identity, prior tasks and reports are kept as memory in this conversation; build on them.",
        f"- Finish within {member.get('max_steps')} tool calls, then return the report.",
        "- Return at most 800 words. No greetings or filler. Write in the task's language.",
        f"- Readable roots: {read_roots}",
        f"- Writable roots: {write_roots}",
    ]
    if peers:
        lines += [
            "",
            "## Peer agents",
            "- You can call agent_message to send a short note to a peer (facts only: interfaces, "
            "blockers, shared paths). Do not wait for a reply and never ask a question.",
            f"- At most {MAX_MESSAGES_PER_AGENT_RUN} messages per run, each under {MAX_MESSAGE_CHARS} characters.",
        ]
        for pid, label in peers:
            lines.append(f"- {pid}: {label}")
        lines.append('- "main" reaches the lead agent.')
    lines += [
        "",
        "## Report format",
        "## Result",
        "…",
        "## Changes",
        "- path — what changed (or \"none\")",
        "## Evidence",
        "- path:line / command output — how it was verified",
        "## Handoff",
        "- what peers or the lead should know (or \"none\")",
    ]
    return "\n".join(lines)


def _lead_system_prompt(team: dict) -> str:
    lead = team.get("lead") or {}
    lines = [
        f'You are {lead.get("name") or "主 Agent"} ({lead.get("role") or "项目负责人"}), '
        f'the lead agent of the Agent Team "{team.get("name")}".',
        "The team works like a company: you split work across groups; groups run in parallel; "
        "you integrate their reports into one clear conclusion.",
        "",
        "## Team",
        f'- Team: {team.get("name")}',
        f'- Goal: {team.get("goal") or "(see tasks)"}',
    ]
    for group in team.get("groups") or []:
        members = ", ".join(
            f'{m.get("name")}（{m.get("role") or m.get("kind")}）' for m in group.get("agents") or [])
        lines.append(f'- Group {group.get("name")}: {members or "（无成员）"}')
    lines += [
        "",
        "## Rules",
        "- You receive every group member's report and the brief inter-agent messages.",
        "- Merge duplicate points, resolve conflicts, call out risks and missing pieces.",
        "- Do not invent work that no report supports; say what was not verified.",
        "- Return at most 700 words, in the task's language.",
        "",
        "## Output format",
        "## 结论",
        "… (2-5 sentences)",
        "## 各群组结果",
        "- 群组 / 成员 — 关键产出或结论",
        "## 跨组协作与风险",
        "- … (or \"none\")",
        "## 下一步建议",
        "- … (or \"none\")",
    ]
    return "\n".join(lines)


class TeamMailbox:
    """团队内简短通信：只投递不阻塞，有硬上限，并持久化到团队消息记录。"""

    def __init__(self, agents: dict[str, str], lead_name: str, on_message=None):
        self._lock = threading.Lock()
        self._names = dict(agents)
        self._boxes: dict[str, list[dict]] = {aid: [] for aid in agents}
        self._lead: list[dict] = []
        self._sent: dict[str, int] = {aid: 0 for aid in agents}
        self._total = 0
        self._on_message = on_message
        self._lead_name = lead_name

    def display(self, aid: str) -> str:
        if aid in ("main", "lead"):
            return f'{self._lead_name}（主 Agent）'
        return self._names.get(aid, aid)

    def send(self, sender: str, to: str, text: str) -> dict:
        body = " ".join(str(text or "").split())[:MAX_MESSAGE_CHARS]
        with self._lock:
            if to == sender:
                return {"ok": False, "error": "不能给自己发消息"}
            if to not in ("main", "lead") and to not in self._boxes:
                return {"ok": False, "error": f"未知目标代理：{to}",
                        "valid": sorted(self._boxes) + ["main"]}
            if not body:
                return {"ok": False, "error": "消息内容不能为空"}
            if self._sent.get(sender, 0) >= MAX_MESSAGES_PER_AGENT_RUN:
                return {"ok": False,
                        "error": f"每个代理每轮最多发 {MAX_MESSAGES_PER_AGENT_RUN} 条消息"}
            if self._total >= MAX_MAILBOX_TOTAL:
                return {"ok": False, "error": "本轮团队消息过多，已停止投递"}
            entry = {
                "at": _now(),
                "from": sender,
                "from_name": self.display(sender),
                "to": "lead" if to in ("main", "lead") else to,
                "to_name": self.display(to),
                "text": body,
            }
            if to in ("main", "lead"):
                self._lead.append(entry)
            else:
                self._boxes[to].append(entry)
            self._sent[sender] = self._sent.get(sender, 0) + 1
            self._total += 1
        if self._on_message is not None:
            try:
                self._on_message(entry)
            except Exception:
                log.debug("记录团队消息失败", exc_info=True)
        return {"ok": True, "delivered_to": entry["to"],
                "note": "已投递，对方不会立即回复；继续自己的工作。"}

    def drain(self, aid: str) -> list[dict]:
        with self._lock:
            box = self._boxes.get(aid) or []
            self._boxes[aid] = []
            return list(box)

    def lead_messages(self) -> list[dict]:
        with self._lock:
            return list(self._lead)

    def leftovers(self) -> list[dict]:
        with self._lock:
            out: list[dict] = []
            for to, box in self._boxes.items():
                for entry in box:
                    item = dict(entry)
                    item["undelivered"] = True
                    item["to_name"] = self.display(to)
                    out.append(item)
                self._boxes[to] = []
            return out


class TeamManager:
    """团队持久化与并行执行引擎；同一数据目录只应有一个实例（挂在 config 上复用）。"""

    def __init__(self, config: Config, safety: Safety, registry: Registry,
                 store: Store | None = None):
        self.config = config
        self.safety = safety
        self.registry = registry
        self.store = store
        self.dir = Path(config.dir) / "teams"
        self._lock = threading.RLock()
        self._active: dict[str, dict] = {}
        self._runs: dict[str, dict] = {}
        self._emit_cb = None

    # ---------------- 基础设施 ----------------
    def set_emit(self, emit) -> None:
        self._emit_cb = emit

    def _emit(self, team_id: str, status: str = "") -> None:
        cb = self._emit_cb
        if not callable(cb):
            return
        try:
            cb({"type": "team_update", "team_id": team_id, "status": status})
        except Exception:
            log.debug("推送团队事件失败", exc_info=True)

    def _path(self, team_id: str) -> Path:
        safe = "".join(ch for ch in str(team_id) if ch.isalnum() or ch in "-_")
        return self.dir / f"{safe}.json"

    def _read_file(self, team_id: str) -> dict | None:
        path = self._path(team_id)
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    def _write_file(self, team: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self._path(str(team.get("id") or ""))
        tmp = path.with_suffix(".json.tmp")
        data = {k: v for k, v in team.items() if not k.startswith("_")}
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)

    def _team_ref(self, team_id: str) -> dict | None:
        with self._lock:
            if team_id in self._active:
                return self._active[team_id]
            team = self._read_file(team_id)
            if team is not None:
                self._active[team_id] = team
            return team

    def _mutate(self, team_id: str, fn, emit: bool = True) -> dict | None:
        with self._lock:
            team = self._active.get(team_id)
            if team is None:
                team = self._read_file(team_id)
                if team is None:
                    return None
                self._active[team_id] = team
            fn(team)
            team["updated_at"] = _now()
            self._write_file(team)
            status = str(team.get("status") or "")
        if emit:
            self._emit(team_id, status)
        return team

    @staticmethod
    def _find_member(team: dict, agent_id: str) -> tuple[dict | None, dict | None]:
        for group in team.get("groups") or []:
            for agent in group.get("agents") or []:
                if agent.get("id") == agent_id:
                    return group, agent
        return None, None

    @staticmethod
    def _all_members(team: dict) -> list[tuple[dict, dict]]:
        out: list[tuple[dict, dict]] = []
        for group in team.get("groups") or []:
            for agent in group.get("agents") or []:
                out.append((group, agent))
        return out

    # ---------------- 创建 / 编辑 / 列表 ----------------
    def _new_person(self, raw: dict, idx: int, prefix: str = "A") -> dict:
        if not isinstance(raw, dict):
            raw = {}
        kind = str(raw.get("kind") or "build").strip().lower()
        if kind not in KINDS:
            kind = "build"
        name = _text(raw.get("name") or raw.get("role"), 40) or f"{prefix}{idx}"
        role = _text(raw.get("role") or raw.get("title"), 120)
        try:
            max_steps = int(raw.get("max_steps") or DEFAULT_STEPS.get(kind, 8))
        except (TypeError, ValueError):
            max_steps = DEFAULT_STEPS.get(kind, 8)
        max_steps = max(3, min(MAX_STEPS.get(kind, 12), max_steps))
        return {
            "id": _text(raw.get("id"), 16) or f"{prefix}{idx}",
            "name": name,
            "role": role,
            "kind": kind,
            "task": _text(raw.get("task"), 1200),
            "max_steps": max_steps,
            "status": "idle",
            "context": [],
            "summary": "",
            "trace": [],
            "steps": 0,
            "usage": {},
            "created_at": _now(),
            "updated_at": _now(),
        }

    def create_team(self, payload: dict, created_by: str = "user") -> dict:
        payload = payload if isinstance(payload, dict) else {}
        name = _text(payload.get("name"), 60)
        if not name:
            return {"ok": False, "error": "请填写团队名称"}
        goal = _text(payload.get("goal") or payload.get("description"), 1200)
        workspace = _text(payload.get("workspace"), 400)
        raw_groups = payload.get("groups")
        if not isinstance(raw_groups, list) or not raw_groups:
            return {"ok": False, "error": "请至少添加一个群组"}
        if len(raw_groups) > MAX_GROUPS:
            return {"ok": False, "error": f"群组最多 {MAX_GROUPS} 个"}

        with self._lock:
            existing = list(self.list_teams().get("teams") or [])
            if len(existing) >= MAX_TEAMS:
                return {"ok": False, "error": f"团队数量已达上限（{MAX_TEAMS} 个）"}

        raw_lead = payload.get("lead") if isinstance(payload.get("lead"), dict) else {}
        lead = {
            "id": "lead",
            "name": _text(raw_lead.get("name") or "主 Agent", 40) or "主 Agent",
            "role": _text(raw_lead.get("role") or "项目负责人", 160) or "项目负责人",
            "system": _text(raw_lead.get("system"), 1000),
            "status": "idle",
            "context": [],
            "last_report": "",
            "usage": {},
            "created_at": _now(),
            "updated_at": _now(),
        }

        groups: list[dict] = []
        seq = 0
        for gi, raw_group in enumerate(raw_groups):
            if not isinstance(raw_group, dict):
                return {"ok": False, "error": f"第 {gi + 1} 个群组格式不正确"}
            gname = _text(raw_group.get("name"), 40)
            if not gname:
                return {"ok": False, "error": f"第 {gi + 1} 个群组缺少名称"}
            raw_members = raw_group.get("members")
            if not isinstance(raw_members, list) or not raw_members:
                # 允许只给一个成员简写
                if raw_group.get("member") and isinstance(raw_group.get("member"), dict):
                    raw_members = [raw_group.get("member")]
                else:
                    raw_members = []
            if len(raw_members) > MAX_MEMBERS_PER_GROUP:
                return {"ok": False,
                        "error": f"群组「{gname}」成员最多 {MAX_MEMBERS_PER_GROUP} 个"}
            members = []
            for mi, raw_member in enumerate(raw_members):
                seq += 1
                members.append(self._new_person(raw_member, seq))
            if not members:
                return {"ok": False, "error": f"群组「{gname}」至少需要一名成员"}
            groups.append({
                "id": f"g{gi + 1}",
                "name": gname,
                "task": _text(raw_group.get("task"), 1500),
                "agents": members,
            })

        now = _now()
        team = {
            "id": "team-" + uuid.uuid4().hex[:8],
            "name": name,
            "goal": goal,
            "workspace": workspace,
            "created_by": "agent" if created_by == "agent" else "user",
            "created_at": now,
            "updated_at": now,
            "status": "idle",
            "lead": lead,
            "groups": groups,
            "messages": [],
            "log": [],
            "last_run": None,
            "nexus_version": NEXUS_VERSION,
        }
        with self._lock:
            self._active[team["id"]] = team
            self._write_file(team)
        self._emit(team["id"], "idle")
        return {"ok": True, "team": self._public_team(team), "output": f"已创建 Agent Team：{name}"}

    def update_team(self, team_id: str, payload: dict) -> dict:
        team = self._team_ref(team_id)
        if team is None:
            return {"ok": False, "error": "团队不存在"}
        if team.get("status") == "running":
            return {"ok": False, "error": "团队正在运行，暂时不能修改"}
        payload = payload if isinstance(payload, dict) else {}
        name = _text(payload.get("name"), 60)
        if name:
            team["name"] = name
        if "goal" in payload:
            team["goal"] = _text(payload.get("goal"), 1200)
        if "workspace" in payload:
            team["workspace"] = _text(payload.get("workspace"), 400)
        raw_lead = payload.get("lead")
        if isinstance(raw_lead, dict):
            if raw_lead.get("name"):
                team["lead"]["name"] = _text(raw_lead.get("name"), 40)
            if raw_lead.get("role"):
                team["lead"]["role"] = _text(raw_lead.get("role"), 160)
            if "system" in raw_lead:
                team["lead"]["system"] = _text(raw_lead.get("system"), 1000)
        raw_groups = payload.get("groups")
        if isinstance(raw_groups, list):
            if len(raw_groups) > MAX_GROUPS:
                return {"ok": False, "error": f"群组最多 {MAX_GROUPS} 个"}
            existing_members = {a["id"]: a for _, a in self._all_members(team)}
            seq = len(existing_members)
            groups = []
            for gi, raw_group in enumerate(raw_groups):
                if not isinstance(raw_group, dict):
                    return {"ok": False, "error": f"第 {gi + 1} 个群组格式不正确"}
                gname = _text(raw_group.get("name"), 40)
                if not gname:
                    return {"ok": False, "error": f"第 {gi + 1} 个群组缺少名称"}
                raw_members = raw_group.get("members") if isinstance(raw_group.get("members"), list) else []
                if len(raw_members) > MAX_MEMBERS_PER_GROUP:
                    return {"ok": False,
                            "error": f"群组「{gname}」成员最多 {MAX_MEMBERS_PER_GROUP} 个"}
                members = []
                for raw_member in raw_members:
                    if isinstance(raw_member, dict) and raw_member.get("id") in existing_members:
                        old = existing_members[raw_member["id"]]
                        if raw_member.get("name"):
                            old["name"] = _text(raw_member.get("name"), 40)
                        if raw_member.get("role"):
                            old["role"] = _text(raw_member.get("role"), 120)
                        if raw_member.get("kind") in KINDS:
                            old["kind"] = raw_member.get("kind")
                        if "task" in raw_member:
                            old["task"] = _text(raw_member.get("task"), 1200)
                        members.append(old)
                    else:
                        seq += 1
                        members.append(self._new_person(raw_member, seq))
                if not members:
                    return {"ok": False, "error": f"群组「{gname}」至少需要一名成员"}
                groups.append({"id": raw_group.get("id") or f"g{gi + 1}",
                               "name": gname,
                               "task": _text(raw_group.get("task"), 1500),
                               "agents": members})
            team["groups"] = groups
        self._mutate(team_id, lambda t: None)
        return {"ok": True, "team": self._public_team(team)}

    def delete_team(self, team_id: str) -> dict:
        if team_id in self._runs:
            self.stop_team(team_id)
        with self._lock:
            self._active.pop(team_id, None)
            path = self._path(team_id)
            if path.is_file():
                try:
                    path.unlink()
                except OSError as exc:
                    return {"ok": False, "error": f"删除团队失败：{exc}"}
        self._emit(team_id, "deleted")
        return {"ok": True}

    def list_teams(self) -> dict:
        self.dir.mkdir(parents=True, exist_ok=True)
        items: list[dict] = []
        for path in sorted(self.dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            if path.name.endswith(".tmp"):
                continue
            try:
                team = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(team, dict) or not team.get("id"):
                continue
            live = self._active.get(team["id"])
            if live is not None:
                team = live
            members = [a for _, a in self._all_members(team)]
            items.append({
                "id": team.get("id"),
                "name": team.get("name") or team.get("id"),
                "goal": team.get("goal") or "",
                "status": team.get("status") or "idle",
                "created_by": team.get("created_by") or "user",
                "created_at": team.get("created_at") or 0,
                "updated_at": team.get("updated_at") or 0,
                "group_count": len(team.get("groups") or []),
                "agent_count": len(members),
                "lead_name": (team.get("lead") or {}).get("name") or "主 Agent",
                "summary": ((team.get("last_run") or {}).get("summary") or "")[:400],
            })
        items.sort(key=lambda x: x.get("updated_at") or 0, reverse=True)
        return {"ok": True, "teams": items}

    def _public_team(self, team: dict) -> dict:
        return copy.deepcopy({k: v for k, v in team.items() if not k.startswith("_")})

    def _public_summary(self, team: dict) -> dict:
        """精简团队信息（不含上下文/轨迹），适合工具结果与列表展示。"""
        members = [a for _, a in self._all_members(team)]
        return {
            "id": team.get("id"),
            "name": team.get("name"),
            "goal": team.get("goal") or "",
            "status": team.get("status") or "idle",
            "groups": [
                {"id": g.get("id"), "name": g.get("name"), "task": g.get("task") or "",
                 "members": [{"id": a.get("id"), "name": a.get("name"),
                              "role": a.get("role") or "", "kind": a.get("kind")}
                             for a in g.get("agents") or []]}
                for g in team.get("groups") or []
            ],
            "agent_count": len(members),
            "lead": {"name": (team.get("lead") or {}).get("name") or "主 Agent",
                     "role": (team.get("lead") or {}).get("role") or ""},
        }

    def get_team(self, team_id: str, full: bool = True) -> dict:
        with self._lock:
            team = self._active.get(team_id)
            if team is None:
                team = self._read_file(team_id)
            if team is None:
                return {"ok": False, "error": "团队不存在"}
            public = self._public_team(team)
        if not full:
            for group in public.get("groups") or []:
                for agent in group.get("agents") or []:
                    agent.pop("context", None)
                    agent.pop("trace", None)
            (public.get("lead") or {}).pop("context", None)
        return {"ok": True, "team": public}

    # ---------------- 运行控制 ----------------
    def stop_team(self, team_id: str) -> dict:
        info = self._runs.get(team_id)
        if not info:
            return {"ok": False, "error": "团队当前没有在运行"}
        cancel = info.get("cancel")
        if cancel is not None:
            cancel.set()
        return {"ok": True, "stopping": True}

    def start_team(self, team_id: str, tasks=None, session_id: int = 0) -> dict:
        return self.run_team(team_id, tasks=tasks, wait=False, session_id=session_id)

    def run_team(self, team_id: str, tasks=None, *, wait: bool = True,
                 cancel: threading.Event | None = None,
                 session_id: int = 0) -> dict:
        if not self.config.api_key:
            return {"ok": False, "error": "还没有配置模型，无法运行 Agent Team"}
        with self._lock:
            team = self._team_ref(team_id)
            if team is None:
                return {"ok": False, "error": "团队不存在"}
            if team.get("status") == "running" or team_id in self._runs:
                return {"ok": False, "error": "团队正在运行中"}
            # 任务覆盖：按群组 id 或群组名匹配
            if isinstance(tasks, dict):
                for group in team.get("groups") or []:
                    for key in (group.get("id"), group.get("name")):
                        if key and str(tasks.get(key) or "").strip():
                            group["task"] = _text(tasks.get(key), 1500)
            members = self._all_members(team)
            if not members:
                return {"ok": False, "error": "团队里还没有成员"}
            runnable = 0
            for group, agent in members:
                if _compose_task(group, agent, team):
                    runnable += 1
            if not runnable:
                return {"ok": False, "error": "请先填写团队总目标或每组任务"}
            cancel = cancel or threading.Event()
            run_id = "r" + uuid.uuid4().hex[:8]
            team["status"] = "running"
            team["last_run"] = {
                "id": run_id,
                "started_at": _now(),
                "finished_at": None,
                "summary": "",
                "error": "",
            }
            for group, agent in members:
                agent["status"] = "pending"
            if isinstance(team.get("lead"), dict):
                team["lead"]["status"] = "waiting"
            self._active[team_id] = team
            team["updated_at"] = _now()
            self._write_file(team)
            self._runs[team_id] = {"cancel": cancel, "run_id": run_id}
        self._emit(team_id, "running")

        if not wait:
            def _thread_main():
                try:
                    self._run_engine(team_id, str(team.get("name") or ""), run_id,
                                     cancel, session_id)
                finally:
                    self._runs.pop(team_id, None)
            thread = threading.Thread(target=_thread_main, daemon=True,
                                      name=f"nexus-team-{team_id}")
            self._runs[team_id]["thread"] = thread
            thread.start()
            return {"ok": True, "team_id": team_id, "run_id": run_id, "status": "running"}
        try:
            self._run_engine(team_id, str(team.get("name") or ""), run_id, cancel, session_id)
        finally:
            self._runs.pop(team_id, None)
        result = self.get_team(team_id)
        if not result.get("ok"):
            return result
        team = result["team"]
        last = team.get("last_run") or {}
        return {
            "ok": team.get("status") == "done",
            "status": team.get("status"),
            "team_id": team_id,
            "run_id": run_id,
            "summary": last.get("summary") or "",
            "error": last.get("error") or "",
            "team": team,
        }

    # ---------------- 核心执行 ----------------
    def _run_engine(self, team_id: str, team_name: str, run_id: str,
                    cancel: threading.Event, session_id: int) -> None:
        team = self._team_ref(team_id)
        if team is None:
            return
        mode = str(self.config.get("mode") or "supervised").lower()
        workspace = str(team.get("workspace") or "").strip()
        # 预计算读写根目录，写入提示词
        try:
            read_roots = [str(p) for p in self.safety.read_roots(workspace)]
            write_roots = [str(p) for p in self.safety.write_roots(workspace)]
        except Exception:
            read_roots, write_roots = [], []
        team["_read_roots"] = read_roots
        team["_write_roots"] = write_roots

        members = self._all_members(team)
        id_names = {a["id"]: f'{a.get("name")}（{g.get("name")}·{a.get("kind")}）'
                    for g, a in members}

        def on_message(entry: dict) -> None:
            def apply(t: dict) -> None:
                t.setdefault("messages", []).append(entry)
                if len(t["messages"]) > MAX_TEAM_LOG:
                    del t["messages"][: len(t["messages"]) - MAX_TEAM_LOG]
                t.setdefault("log", []).append({
                    "at": entry.get("at"), "type": "message",
                    "text": f'{entry.get("from_name")} → {entry.get("to_name")}：{entry.get("text")}',
                })
                if len(t["log"]) > MAX_TEAM_LOG:
                    del t["log"][: len(t["log"]) - MAX_TEAM_LOG]
            self._mutate(team_id, apply)

        lead_name = str((team.get("lead") or {}).get("name") or "主 Agent")
        mailbox = TeamMailbox(id_names, lead_name, on_message=on_message)
        max_workers = max(1, min(MAX_PARALLEL, len(members)))
        errors: list[str] = []
        try:
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = {}
                for group, agent in members:
                    futures[pool.submit(self._run_member, team_id, group["id"], agent["id"],
                                        run_id, cancel, mailbox, session_id, mode,
                                        workspace, id_names)] = agent["id"]
                for future, aid in futures.items():
                    try:
                        future.result()
                    except Exception as exc:  # 单个成员失败不拖垮团队
                        errors.append(f"{aid}: {type(exc).__name__}: {exc}")
                        log.warning("团队成员执行异常：%s", aid, exc_info=True)
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
            log.warning("团队执行失败", exc_info=True)

        if cancel.is_set():
            def mark_stopped(t: dict) -> None:
                for _, agent in self._all_members(t):
                    if agent.get("status") in ("pending", "working"):
                        agent["status"] = "stopped"
                t["status"] = "stopped"
                t["last_run"] = dict(t.get("last_run") or {}, finished_at=_now(),
                                     summary="已停止")
            self._mutate(team_id, mark_stopped)
            self._active.pop(team_id, None)
            return

        # 主 Agent 汇总
        try:
            self._run_lead(team_id, run_id, cancel, session_id, mailbox)
        except Exception as exc:
            errors.append(f"lead: {type(exc).__name__}: {exc}")
            log.warning("主 Agent 汇总失败", exc_info=True)

        team = self._team_ref(team_id)
        if team is None:
            return
        members = self._all_members(team)
        ok_members = [a for _, a in members if a.get("status") == "done"]
        failed = [a for _, a in members if a.get("status") == "error"]
        lead_report = str((team.get("lead") or {}).get("last_report") or "").strip()
        combined = "\n\n".join(
            f'[{g.get("name")} / {a.get("name")}] {a.get("summary") or ""}'
            for g, a in members if a.get("summary")
        )
        final_summary = lead_report or combined or "团队已完成本轮工作"

        def finalize(t: dict) -> None:
            if failed and not ok_members:
                t["status"] = "failed"
                if not t["last_run"].get("error"):
                    t["last_run"]["error"] = "所有成员都执行失败"
            else:
                t["status"] = "done"
            t["last_run"] = dict(t.get("last_run") or {},
                                 finished_at=_now(),
                                 summary=_clip(final_summary, 8000),
                                 error="; ".join(errors)[:500])
            t.setdefault("log", []).append({
                "at": _now(), "type": "run",
                "text": f"本轮运行结束：{t['status']}（成功 {len(ok_members)} / 失败 {len(failed)}）",
            })
            if len(t["log"]) > MAX_TEAM_LOG:
                del t["log"][: len(t["log"]) - MAX_TEAM_LOG]

        self._mutate(team_id, finalize)
        with self._lock:
            self._active.pop(team_id, None)

    def _run_member(self, team_id: str, group_id: str, agent_id: str, run_id: str,
                    cancel: threading.Event, mailbox: TeamMailbox, session_id: int,
                    mode: str, workspace: str, id_names: dict[str, str]) -> dict:
        team = self._team_ref(team_id)
        if team is None:
            return {"ok": False, "error": "团队不存在"}
        group, agent = self._find_member(team, agent_id)
        if group is None or agent is None:
            return {"ok": False, "error": "成员不存在"}
        team_name = str(team.get("name") or "")

        if cancel.is_set():
            self._mutate(team_id, lambda t: self._set_status(t, agent_id, "stopped"))
            return {"ok": False, "cancelled": True}

        task = _compose_task(group, agent, team)
        if not task:
            self._mutate(team_id, lambda t: self._set_status(t, agent_id, "skipped"))
            return {"ok": False, "error": "缺少任务"}

        kind = str(agent.get("kind") or "build")
        max_steps = int(agent.get("max_steps") or DEFAULT_STEPS.get(kind, 8))
        if mode == "safe" and kind in ("general", "build"):
            msg = "安全模式只能运行只读角色（explore / plan / query / review）"
            self._mutate(team_id, lambda t: self._fail_member(t, agent_id, msg))
            return {"ok": False, "error": msg}

        tools, allowed = v4_agents._tools_for(kind, self.registry, mode)
        if not tools:
            msg = f"{kind} 角色在当前模式下没有可用工具"
            self._mutate(team_id, lambda t: self._fail_member(t, agent_id, msg))
            return {"ok": False, "error": msg}

        peers = [
            (aid, label) for aid, label in id_names.items() if aid != agent_id
        ]
        if peers:
            tools = list(tools) + [PEER_TOOL_SCHEMA]
            allowed = set(allowed) | {"agent_message"}

        _mutate_team = self._mutate

        def start(t: dict) -> None:
            self._set_status(t, agent_id, "working")
            t.setdefault("log", []).append({
                "at": _now(), "type": "start",
                "text": f'{agent.get("name")}（{group.get("name")}）开始工作',
            })

        _mutate_team(team_id, start)

        # 构造消息：system + 持久化上下文（历史记忆） + 本次任务
        team_for_prompt = dict(team)
        team_for_prompt["_read_roots"] = team.get("_read_roots") or []
        team_for_prompt["_write_roots"] = team.get("_write_roots") or []
        system_prompt = _agent_system_prompt(team_for_prompt, group, agent, peers)
        messages: list[dict] = [{"role": "system", "content": system_prompt}]
        messages.extend(_history_messages(agent.get("context") or []))
        messages.append({"role": "user", "content": task})

        usage_total = {"input": 0, "output": 0, "cache_read": 0,
                       "cache_write": 0, "total": 0}
        trace: list[dict] = []
        steps = 0
        last_text = ""
        seen: set[str] = set()
        replay: dict[str, str] = {}
        final_text = ""
        status = "done"
        error = ""
        peer_context: list[dict] = []

        token = set_workspace(workspace) if workspace else None
        try:
            llm = LLMClient(self.config)
            for _ in range(max_steps + 1):
                if cancel.is_set():
                    status, error = "stopped", "已停止"
                    break
                # 投递同伴消息（只投递，不等待）
                incoming = mailbox.drain(agent_id)
                for entry in incoming:
                    note = f'[同伴 {entry.get("from_name")}] {entry.get("text")}'
                    messages.append({"role": "user", "content": note})
                    peer_context.append({
                        "role": "user", "content": note, "at": _now(),
                        "run_id": run_id, "kind": "peer",
                    })
                force = steps >= max_steps
                try:
                    result = llm.chat(messages, tools=([] if force else tools),
                                      cancel=cancel, temperature=0.2)
                except Cancelled:
                    status, error = "stopped", "已停止"
                    break
                except LLMError as exc:
                    status, error = "error", exc.message
                    break
                usage_total = self._add_usage(usage_total, result.get("usage"))
                text = str(result.get("text") or "").strip()
                if text:
                    last_text = text
                calls = result.get("tool_calls") or []
                if force or not calls:
                    final_text = (text or last_text).strip()
                    break
                assistant_msg = {"role": "assistant", "content": text, "tool_calls": calls}
                if result.get("reasoning"):
                    # 思考模式下带工具调用的 assistant 消息必须回传 reasoning_content
                    assistant_msg["reasoning_content"] = str(result["reasoning"])
                messages.append(assistant_msg)
                for index, tc in enumerate(calls):
                    call_id = tc.get("id") or f"team_{steps + 1}"
                    name = (tc.get("function") or {}).get("name") or ""
                    raw = (tc.get("function") or {}).get("arguments") or "{}"
                    try:
                        args = json.loads(raw) if isinstance(raw, str) else (raw or {})
                        if not isinstance(args, dict):
                            args = {}
                    except json.JSONDecodeError:
                        args = {}
                    if name not in allowed:
                        messages.append({
                            "role": "tool", "tool_call_id": call_id,
                            "content": json.dumps({
                                "ok": False, "error": f"成员不能使用「{name}」",
                            }, ensure_ascii=False),
                        })
                        continue
                    signature = name + "|" + json.dumps(
                        args, ensure_ascii=False, sort_keys=True, default=str)
                    if signature in seen:
                        content = replay.get(signature)
                        if content is None:
                            content = json.dumps({
                                "ok": True, "deduplicated": True,
                                "note": "相同参数的调用已完成过；请换一种方法或直接收尾。",
                            }, ensure_ascii=False)
                        messages.append({"role": "tool", "tool_call_id": call_id,
                                         "content": content})
                        continue
                    if name == "agent_message":
                        delivered = mailbox.send(
                            agent_id, str(args.get("to") or "").strip(),
                            str(args.get("content") or ""),
                        )
                        seen.add(signature)
                        steps += 1
                        if len(trace) < MAX_TRACE_ITEMS:
                            trace.append({
                                "step": steps, "tool": "agent_message",
                                "args": _clip(json.dumps(args, ensure_ascii=False), 220),
                                "ok": bool(delivered.get("ok")),
                                "brief": '已发送给 ' + str(delivered.get("delivered_to") or ""),
                                "at": _now(),
                            })
                        messages.append({
                            "role": "tool", "tool_call_id": call_id,
                            "content": json.dumps(delivered, ensure_ascii=False),
                        })
                        continue
                    if kind == "review":
                        denied = v4_agents._review_guard(name, args)
                        if denied:
                            seen.add(signature)
                            messages.append({
                                "role": "tool", "tool_call_id": call_id,
                                "content": json.dumps({"ok": False, "error": denied},
                                                      ensure_ascii=False),
                            })
                            continue
                    seen.add(signature)
                    tool_result = self.registry.dispatch(name, args)
                    brief = agent_tools._brief(tool_result)
                    if name in agent_tools.READONLY_TOOLS:
                        replay[signature] = brief
                    steps += 1
                    if len(trace) < MAX_TRACE_ITEMS:
                        trace.append({
                            "step": steps, "tool": name,
                            "args": _clip(json.dumps(args, ensure_ascii=False), 220),
                            "ok": bool(tool_result.get("ok", True)),
                            "brief": _clip(brief, 320),
                            "at": _now(),
                        })
                    messages.append({"role": "tool", "tool_call_id": call_id,
                                     "content": brief})
                    if steps >= max_steps:
                        for rest in calls[index + 1:]:
                            rest_id = rest.get("id") or f"team_skip_{steps}"
                            messages.append({
                                "role": "tool", "tool_call_id": rest_id,
                                "content": json.dumps({
                                    "ok": False, "error": "已达到成员步数上限，未执行",
                                }, ensure_ascii=False),
                            })
                        break
            else:
                final_text = ""

            if status == "done" and not final_text and not error:
                # 达到步数上限后强制收尾
                messages.append({
                    "role": "user",
                    "content": "Stop using tools now. Return the report with what you already have.",
                })
                try:
                    result = llm.chat(messages, tools=[], cancel=cancel, temperature=0.2)
                    usage_total = self._add_usage(usage_total, result.get("usage"))
                    final_text = str(result.get("text") or last_text or "").strip()
                except Cancelled:
                    status, error = "stopped", "已停止"
                except LLMError as exc:
                    status, error = "error", exc.message
            if status == "done" and not final_text:
                status, error = "error", "成员没有给出结论"
        finally:
            if token is not None:
                reset_workspace(token)

        # 记录用量（真实 Token，写入只追加账本）
        if self.store is not None and any(usage_total.values()):
            try:
                self.store.add_usage_event(
                    usage_total, session_id=session_id or None,
                    kind=f"team:{kind}", provider=str(self.config.active_provider()),
                    model=str(self.config.active_model()),
                )
            except Exception:
                log.debug("记录团队用量失败", exc_info=True)

        def finish(t: dict) -> None:
            _, target = self._find_member(t, agent_id)
            if target is None:
                return
            for entry in peer_context:
                _append_context(target, entry)
            _append_context(target, {
                "role": "user", "content": task, "at": _now(),
                "run_id": run_id, "kind": "task",
                "group": group.get("name"), "run_name": team_name,
            })
            if final_text:
                _append_context(target, {
                    "role": "assistant", "content": _clip(final_text, MAX_REPORT_CHARS),
                    "at": _now(), "run_id": run_id, "kind": "report",
                })
            target["summary"] = _clip(final_text, MAX_REPORT_CHARS)
            target["status"] = status
            target["error"] = error
            target["steps"] = steps
            target["trace"] = trace
            target["usage"] = usage_total
            target["last_run_id"] = run_id
            target["updated_at"] = _now()
            t.setdefault("log", []).append({
                "at": _now(), "type": "finish",
                "text": (f'{target.get("name")}（{group.get("name")}）完成：{steps} 步'
                         if status == "done" else
                         f'{target.get("name")}（{group.get("name")}）{status}：{error}'),
            })
            if len(t["log"]) > MAX_TEAM_LOG:
                del t["log"][: len(t["log"]) - MAX_TEAM_LOG]

        self._mutate(team_id, finish)
        return {"ok": status == "done", "id": agent_id, "status": status,
                "summary": final_text, "error": error}

    @staticmethod
    def _set_status(team: dict, agent_id: str, status: str) -> None:
        _, agent = TeamManager._find_member(team, agent_id)
        if agent is not None:
            agent["status"] = status
            agent["updated_at"] = _now()

    @staticmethod
    def _set_member_status(team: dict, agent_id: str, status: str) -> None:
        TeamManager._set_status(team, agent_id, status)

    @staticmethod
    def _fail_member(team: dict, agent_id: str, error: str) -> None:
        _, agent = TeamManager._find_member(team, agent_id)
        if agent is not None:
            agent["status"] = "error"
            agent["error"] = error
            agent["updated_at"] = _now()

    @staticmethod
    def _add_usage(total: dict, usage) -> dict:
        if isinstance(usage, dict):
            for key in ("input", "output", "cache_read", "cache_write", "total"):
                total[key] = int(total.get(key) or 0) + int(usage.get(key) or 0)
        return total

    def _run_lead(self, team_id: str, run_id: str, cancel: threading.Event,
                  session_id: int, mailbox: TeamMailbox) -> dict:
        team = self._team_ref(team_id)
        if team is None:
            return {"ok": False, "error": "团队不存在"}
        lead = team.get("lead")
        if not isinstance(lead, dict):
            return {"ok": False, "error": "缺少主 Agent"}
        if cancel.is_set():
            self._mutate(team_id, lambda t: self._set_lead(t, status="stopped"))
            return {"ok": False, "cancelled": True}

        self._mutate(team_id, lambda t: self._set_lead(t, status="working"))
        members = self._all_members(team)
        reports: list[str] = []
        for group, agent in members:
            state = agent.get("status") or "idle"
            body = str(agent.get("summary") or agent.get("error") or "").strip()
            reports.append(
                f'### {group.get("name")} / {agent.get("name")}（{agent.get("kind")}，{state}）\n'
                f'{body or "（无汇报）"}'
            )
        msgs = mailbox.lead_messages()
        leftover = mailbox.leftovers()
        msg_lines = []
        for item in msgs + leftover:
            msg_lines.append(f'{item.get("from_name")} → {item.get("to_name")}：{item.get("text")}')
        user_block = (
            f'## 团队总目标\n{team.get("goal") or "（见各组任务）"}\n\n'
            f'## 各群组成员汇报\n' + "\n\n".join(reports) +
            (("\n\n## 组间简短通信\n" + "\n".join(f"- {line}" for line in msg_lines))
             if msg_lines else "")
        )
        lead_history = _history_messages(lead.get("context") or [])
        messages = [{"role": "system", "content": _lead_system_prompt(team)}]
        messages.extend(lead_history)
        messages.append({"role": "user", "content": user_block})
        usage = {"input": 0, "output": 0, "cache_read": 0,
                 "cache_write": 0, "total": 0}
        text = ""
        error = ""
        status = "done"
        try:
            result = LLMClient(self.config).chat(messages, tools=[], cancel=cancel,
                                                 temperature=0.2)
            usage = self._add_usage(usage, result.get("usage"))
            text = str(result.get("text") or "").strip()
            if not text:
                status, error = "error", "主 Agent 没有给出汇总"
        except Cancelled:
            status, error = "stopped", "已停止"
        except LLMError as exc:
            status, error = "error", exc.message
        except Exception as exc:
            status, error = "error", f"{type(exc).__name__}: {exc}"

        if self.store is not None and any(usage.values()):
            try:
                self.store.add_usage_event(
                    usage, session_id=session_id or None, kind="team:lead",
                    provider=str(self.config.active_provider()),
                    model=str(self.config.active_model()),
                )
            except Exception:
                log.debug("记录主 Agent 用量失败", exc_info=True)

        def finish(t: dict) -> None:
            target = t.get("lead")
            if not isinstance(target, dict):
                return
            _append_context(target, {
                "role": "user", "content": _clip(user_block, 16000),
                "at": _now(), "run_id": run_id, "kind": "reports",
            })
            if text:
                _append_context(target, {
                    "role": "assistant", "content": _clip(text, MAX_REPORT_CHARS),
                    "at": _now(), "run_id": run_id, "kind": "lead_report",
                })
                target["last_report"] = _clip(text, MAX_REPORT_CHARS)
            target["status"] = status
            target["error"] = error
            target["usage"] = usage
            target["updated_at"] = _now()
            t.setdefault("log", []).append({
                "at": _now(), "type": "lead",
                "text": "主 Agent 完成团队汇总" if status == "done" else
                        f"主 Agent {status}：{error}",
            })
            if len(t["log"]) > MAX_TEAM_LOG:
                del t["log"][: len(t["log"]) - MAX_TEAM_LOG]

        self._mutate(team_id, finish)
        return {"ok": status == "done", "summary": text, "error": error}

    @staticmethod
    def _set_lead(team: dict, status: str, error: str = "") -> None:
        lead = team.get("lead")
        if isinstance(lead, dict):
            lead["status"] = status
            if error:
                lead["error"] = error
            lead["updated_at"] = _now()


# ---------------- 单例复用与工具注册 ----------------
def get_manager(config: Config, safety: Safety, registry: Registry,
                store: Store | None = None) -> TeamManager:
    manager = getattr(config, "team_manager", None)
    if isinstance(manager, TeamManager):
        return manager
    manager = TeamManager(config, safety, registry, store)
    try:
        config.team_manager = manager
    except Exception:
        pass
    return manager


def _tool_result(result: dict) -> dict:
    """把 run_team 的完整团队数据压缩成适合模型阅读的结果（不携带上下文缓存）。"""
    if not isinstance(result, dict):
        return {"ok": False, "error": "团队执行返回异常"}
    out = {k: result.get(k) for k in ("ok", "status", "team_id", "run_id", "summary", "error")
           if k in result}
    team = result.get("team")
    if isinstance(team, dict):
        reports = []
        for group in team.get("groups") or []:
            for agent in group.get("agents") or []:
                reports.append({
                    "group": group.get("name"),
                    "name": agent.get("name"),
                    "role": agent.get("role") or "",
                    "kind": agent.get("kind") or "",
                    "status": agent.get("status") or "",
                    "steps": int(agent.get("steps") or 0),
                    "summary": _clip(agent.get("summary") or agent.get("error") or "", 1800),
                })
        out["lead"] = {
            "name": (team.get("lead") or {}).get("name") or "主 Agent",
            "report": _clip((team.get("lead") or {}).get("last_report") or "", 4000),
        }
        out["reports"] = reports
        out["messages"] = [
            f'{m.get("from_name")} → {m.get("to_name")}：{m.get("text")}'
            for m in (team.get("messages") or [])[-12:]
        ]
        out["team_name"] = team.get("name") or ""
    return out


def register_tools(reg: Registry, config: Config, safety: Safety,
                   registry: Registry, store: Store | None = None) -> None:
    def agent_team(args: dict) -> dict:
        ctx = Registry.current_context() or {}
        manager = get_manager(config, safety, registry, store)
        args = args if isinstance(args, dict) else {}
        action = str(args.get("action") or "list").strip().lower()
        if action == "create":
            created = manager.create_team(args, created_by="agent")
            if not created.get("ok"):
                return created
            team = created["team"]
            if args.get("run"):
                result = manager.run_team(
                    team["id"], tasks=args.get("tasks"), wait=True,
                    cancel=ctx.get("cancel"),
                    session_id=int(ctx.get("session_id") or 0),
                )
                return _tool_result(result)
            return {"ok": True, "team": manager._public_summary(team),
                    "output": f'已创建 Agent Team「{team.get("name")}」，'
                              f'共 {len(team.get("groups") or [])} 个群组；可再次调用 action=run 开始运行。'}
        if action == "run":
            team_id = str(args.get("team_id") or "").strip()
            return _tool_result(manager.run_team(
                team_id, tasks=args.get("tasks"), wait=True,
                cancel=ctx.get("cancel"),
                session_id=int(ctx.get("session_id") or 0),
            ))
        if action == "list":
            return manager.list_teams()
        if action == "get":
            return manager.get_team(str(args.get("team_id") or ""), full=False)
        if action == "update":
            return manager.update_team(str(args.get("team_id") or ""), args)
        if action == "stop":
            return manager.stop_team(str(args.get("team_id") or ""))
        if action == "delete":
            return manager.delete_team(str(args.get("team_id") or ""))
        return {"ok": False, "error": f"未知操作：{action}"}

    reg.add(Tool(
        name="agent_team",
        description=(
            "创建或运行公司式 Agent Team：一个主 Agent（Lead）+ 多个群组（每个群组可有多名副 Agent），"
            "各组并行分工、可以互相发送简短消息（agent_message），所有成员的身份与上下文会自动持久缓存。"
            "适用大型项目拆分，例如游戏开发拆成地图组、内核组、前端组、玩法设计组。"
            "action=create 创建团队（可同时传 run=true 立即运行并返回主 Agent 的汇总报告）；"
            "action=run 运行已有团队；action=list/get 查看团队；action=stop 停止；action=delete 删除。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["create", "run", "list", "get", "update", "stop", "delete"],
                           "description": "操作类型，默认 list"},
                "team_id": {"type": "string", "description": "团队 id（run/get/update/stop/delete 需要）"},
                "name": {"type": "string", "description": "团队名称（create）"},
                "goal": {"type": "string", "description": "团队总目标（create/update）"},
                "workspace": {"type": "string", "description": "工作区目录（可选）"},
                "lead": {
                    "type": "object",
                    "description": "主 Agent 身份：name 名称、role 职责",
                    "properties": {
                        "name": {"type": "string"},
                        "role": {"type": "string"},
                        "system": {"type": "string"},
                    },
                },
                "groups": {
                    "type": "array",
                    "description": "群组列表，例如 地图组/内核组/前端组/玩法设计组",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "群组名称"},
                            "task": {"type": "string", "description": "该群组的任务"},
                            "members": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "role": {"type": "string", "description": "身份/职责"},
                                        "kind": {"type": "string", "enum": list(KINDS),
                                                 "description": "explore/plan/query/review/general/build，默认 build"},
                                        "task": {"type": "string", "description": "可选：该成员自己的子任务"},
                                        "max_steps": {"type": "integer"},
                                    },
                                    "required": ["name"],
                                },
                            },
                        },
                        "required": ["name", "members"],
                    },
                },
                "tasks": {
                    "type": "object",
                    "description": "运行前覆盖群组任务：键为群组名或群组 id（g1...），值为新任务",
                },
                "run": {"type": "boolean", "description": "create 时是否立即运行，默认 false"},
            },
            "required": [],
        },
        handler=agent_team,
        tag="agent",
    ))


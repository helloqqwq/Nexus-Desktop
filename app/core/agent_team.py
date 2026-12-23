"""Agent Team：公司式多 Agent 协作团队（0.5.0）。

- 一个团队 = 主 Agent（Lead）+ 若干群组（如地图组 / 内核组 / 前端组 / 玩法设计组），
  每个群组可以有多名副 Agent；
- 每个 Agent 都会持久缓存身份信息、上下文消息记录、工具轨迹、用量与最近汇报
  （保存在数据目录 teams/<team_id>.json）；
- 运行团队时各组/成员并行工作，同批次成员可用 agent_message 互发简短消息；
- 全部成员结束后由主 Agent 汇总各组报告，给出团队级结论与下一步建议；
- 用户可在独立的 Agent Team 工作区通过队长访谈组建并运行单个团队。
"""
from __future__ import annotations

import copy
import json
import logging
import os
import re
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
from .tools import agent_tools, exclude_for, permission_excludes
from .tools.registry import Registry

log = logging.getLogger("nexus.team")

KINDS = v4_agents.KINDS
DEFAULT_STEPS = {"explore": 8, "plan": 6, "query": 8, "review": 10,
                 "general": 10, "build": 12}
MAX_STEPS = {"explore": 10, "plan": 8, "query": 12, "review": 14,
             "general": 14, "build": 16}

MAX_PARALLEL = 6
MAX_GROUPS = 12
MAX_MEMBERS_PER_GROUP = 8
MAX_TEAMS = 1
MAX_CONTEXT_MESSAGES = 40
MAX_CONTEXT_CHARS = 24000
MAX_REPORT_CHARS = 6000
MAX_MESSAGE_CHARS = 400
MAX_MESSAGES_PER_AGENT_RUN = 3
MAX_MAILBOX_TOTAL = 60
MAX_TRACE_ITEMS = 24
MAX_TEAM_LOG = 160

# 任何团队成员都必须具备的最基础能力：读/写/改/查文件与 shell。
TEAM_BASELINE_TOOLS = frozenset({
    "fs_read", "fs_write", "fs_edit", "fs_list", "fs_search", "fs_glob",
    "shell_run", "shell_exec",
})

KIND_LABELS = {
    "explore": "只读调研",
    "plan": "制定计划",
    "query": "联网查询",
    "review": "独立审查",
    "general": "通用任务",
    "build": "构建实现",
}

PEER_TOOL_SCHEMA = agent_tools.PEER_TOOL_SCHEMA


def _extract_json(text: str):
    """从模型回复中提取 JSON 对象，容忍 ```json 代码块与前后说明文字。"""
    raw = str(text or "").strip()
    if not raw:
        return None
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw.strip())
    try:
        return json.loads(raw)
    except Exception:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start:end + 1])
        except Exception:
            return None
    return None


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
    instruction = str(team.get("_instruction") or "").strip()
    if instruction:
        parts.append("## 用户最新指令（优先响应）\n" + instruction)
    task = str(member.get("task") or "").strip() or str(group.get("task") or "").strip()
    if task:
        parts.append("## 你本次的任务\n" + task)
    goal = str(team.get("goal") or "").strip()
    if goal:
        parts.append("## 团队总目标\n" + goal)
    onboarding = team.get("onboarding") if isinstance(team.get("onboarding"), dict) else {}
    if onboarding:
        bits = []
        if onboarding.get("repo_type") or onboarding.get("repo_value"):
            bits.append(f'代码仓库：{onboarding.get("repo_type") or ""} '
                        f'{onboarding.get("repo_value") or ""}'.strip())
        if onboarding.get("project_type"):
            bits.append(f'项目类型：{onboarding.get("project_type")}')
        if onboarding.get("focus"):
            bits.append(f'团队关注重点：{onboarding.get("focus")}')
        if bits:
            parts.append("## 项目背景\n" + "\n".join(bits))
    if not parts:
        return ""
    return "\n\n".join(parts)


def _agent_system_prompt(team: dict, group: dict, member: dict,
                         peers: list[tuple[str, str]], skills_block: str = "") -> str:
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
    ]
    custom = str(member.get("system") or "").strip()
    if custom:
        lines += ["", "## 你的身份与工作提示（队长配置）", custom]
    model = str(member.get("model") or "").strip()
    if model:
        lines.append(f"- Prefer model: {model}")
    if skills_block:
        lines += ["", "## 已加载技能（按需遵守）", skills_block]
    lines += [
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


def _lead_system_prompt(team: dict, skills_block: str = "") -> str:
    lead = team.get("lead") or {}
    onboarding = team.get("onboarding") if isinstance(team.get("onboarding"), dict) else {}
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
    if onboarding:
        lines.append(f'- Project background: {json.dumps(onboarding, ensure_ascii=False)[:1500]}')
    for group in team.get("groups") or []:
        members = ", ".join(
            f'{m.get("name")}（{m.get("role") or m.get("kind")}）' for m in group.get("agents") or [])
        lines.append(f'- Group {group.get("name")}: {members or "（无成员）"}')
    custom = str(lead.get("system") or "").strip()
    if custom:
        lines += ["", "## 你的身份与工作提示（队长配置）", custom]
    if skills_block:
        lines += ["", "## 已加载技能（按需遵守）", skills_block]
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
    @staticmethod
    def _clean_skills(raw) -> list[str]:
        if not isinstance(raw, list):
            return []
        out: list[str] = []
        for item in raw:
            name = _text(item, 80)
            if name and name not in out:
                out.append(name)
            if len(out) >= 8:
                break
        return out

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
            "system": str(raw.get("system") or raw.get("prompt") or "").strip()[:4000],
            "skills": self._clean_skills(raw.get("skills")),
            "model": _text(raw.get("model"), 80),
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
                return {"ok": False, "error": "只能创建一个 Agent Team，当前已存在一个团队"}

        raw_lead = payload.get("lead") if isinstance(payload.get("lead"), dict) else {}
        lead = {
            "id": "lead",
            "name": _text(raw_lead.get("name") or "主 Agent", 40) or "主 Agent",
            "role": _text(raw_lead.get("role") or "项目负责人", 160) or "项目负责人",
            "system": str(raw_lead.get("system") or raw_lead.get("prompt") or "").strip()[:4000],
            "skills": self._clean_skills(raw_lead.get("skills")),
            "model": _text(raw_lead.get("model"), 80),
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
        onboarding = payload.get("onboarding") if isinstance(payload.get("onboarding"), dict) else {}
        team = {
            "id": "team-" + uuid.uuid4().hex[:8],
            "name": name,
            "goal": goal,
            "workspace": workspace,
            "mode": _text(payload.get("mode"), 24) or ("captain" if onboarding else "classic"),
            "focus": _text(payload.get("focus") or onboarding.get("focus"), 40),
            "repo": _text(payload.get("repo") or onboarding.get("repo_value"), 400),
            "onboarding": copy.deepcopy(onboarding),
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
                team["lead"]["system"] = str(raw_lead.get("system") or "").strip()[:4000]
            if "skills" in raw_lead:
                team["lead"]["skills"] = self._clean_skills(raw_lead.get("skills"))
            if "model" in raw_lead:
                team["lead"]["model"] = _text(raw_lead.get("model"), 80)
        if "focus" in payload:
            team["focus"] = _text(payload.get("focus"), 40)
        if "onboarding" in payload and isinstance(payload.get("onboarding"), dict):
            team["onboarding"] = copy.deepcopy(payload.get("onboarding") or {})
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
                        if "system" in raw_member:
                            old["system"] = str(raw_member.get("system") or "").strip()[:4000]
                        if "skills" in raw_member:
                            old["skills"] = self._clean_skills(raw_member.get("skills"))
                        if "model" in raw_member:
                            old["model"] = _text(raw_member.get("model"), 80)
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

    # ---------------- 队长组建 / 单 Agent 对话 ----------------
    def _model_client(self, model: str = ""):
        target = str(model or "").strip()
        if target:
            try:
                return LLMClient(self.config, {"model": target})
            except Exception:
                log.debug("指定模型客户端创建失败，回退默认模型：%s", target, exc_info=True)
        return LLMClient(self.config)

    def _skill_block(self, names) -> str:
        """把 Agent 选中的技能正文整理成提示词片段（技能不存在时只列名称）。"""
        wanted = self._clean_skills(names)
        if not wanted:
            return ""
        try:
            from .skills import Skills

            items = {item["id"]: item for item in Skills(self.config).list()}
            blocks: list[str] = []
            for name in wanted[:6]:
                skill = items.get(name) or next(
                    (v for v in items.values() if v.get("name") == name), None)
                if not skill:
                    blocks.append(f"- {name}（未找到对应技能，按通用最佳实践执行）")
                    continue
                body = str(skill.get("body") or "").strip()[:1600]
                blocks.append(f'### 技能：{skill.get("name") or name}\n{body}')
            return "\n\n".join(blocks)
        except Exception:
            log.debug("装载 Agent 技能失败", exc_info=True)
            return ""

    def _team_tools(self, kind: str, mode: str) -> tuple[list[dict], set[str]]:
        """按角色取工具后，为任何角色补齐基础文件读写/检索与 shell 工具。"""
        tools, allowed = v4_agents._tools_for(kind, self.registry, mode)
        excluded: set[str] = set()
        try:
            excluded = exclude_for(mode, self.registry) | permission_excludes(self.config, self.registry)
        except Exception:
            log.debug("计算团队基础工具排除集失败", exc_info=True)
        if excluded:
            have_excluded = {str((item.get("function") or {}).get("name") or "") for item in tools} & excluded
            if have_excluded:
                tools = [item for item in tools
                         if str((item.get("function") or {}).get("name") or "") not in excluded]
                allowed = {name for name in allowed if name not in excluded}
        baseline = {
            name for name in TEAM_BASELINE_TOOLS
            if name not in excluded and self.registry.get(name) is not None
        }
        # 插件通过 contributions.toolGroups 追加到 team.tools 的工具
        try:
            plugin_manager = getattr(self.registry, "plugins", None)
            extras = plugin_manager.team_tool_extras() if plugin_manager is not None else []
        except Exception:
            extras = []
        for name in extras:
            if name not in excluded and self.registry.get(name) is not None:
                baseline.add(name)
        missing = baseline - set(allowed)
        if missing:
            have = {str((item.get("function") or {}).get("name") or "") for item in tools}
            for schema in self.registry.schemas(include=missing):
                name = str((schema.get("function") or {}).get("name") or "")
                if name and name not in have:
                    tools.append(schema)
                    allowed.add(name)
                    have.add(name)
        return tools, allowed

    def _available_skills(self) -> list[dict]:
        try:
            from .skills import Skills

            return Skills(self.config).catalog()
        except Exception:
            return []

    def _fallback_plan(self, answers: dict) -> dict:
        """模型不可用时的确定性团队模板，保证队长仍能完成组建。"""
        goal = answers.get("goal") or "完成团队目标"
        lead_name = "队长"
        lead = {
            "name": lead_name,
            "role": "Agent Team 队长，与用户直接交接，拆解目标、分配任务并汇总进展",
            "system": "你是团队的队长，负责与用户沟通需求、拆解任务、协调各群组并汇总结果；"
                      "每次回复给出清晰的下一步计划，推进开发落地。",
            "skills": [],
            "model": "",
        }
        specs = {
            "product": (
                ("产品规划组", "分析需求与产品迭代方向，输出优先级与验收标准",
                 [("产品经理 agent", "需求分析与迭代规划", "plan", "拆解产品需求与迭代计划，输出优先级与验收标准"),
                  ("交互设计师 agent", "交互流程与界面体验", "plan", "梳理关键交互流程与界面结构，给出可执行的设计说明")]),
                ("研发实现组", "按产品优先级实现功能并自测",
                 [("前端工程师 agent", "界面与交互实现", "build", "实现界面、交互与前后端联调"),
                  ("后端工程师 agent", "接口与核心逻辑实现", "build", "实现接口、数据与核心业务逻辑")]),
                ("质量保障组", "验证功能与回归风险",
                 [("测试员 agent", "功能与回归测试", "review", "设计并执行测试用例，报告问题与回归风险")]),
            ),
            "quality": (
                ("质量架构组", "梳理质量标准、测试策略与关键风险",
                 [("质量架构师 agent", "质量策略与风险分析", "plan", "制定质量目标、测试策略与风险评估")]),
                ("自动化测试组", "编写自动化测试并持续验证",
                 [("自动化测试工程师 agent", "自动化测试与回归", "build", "搭建或完善自动化测试，覆盖核心流程")]),
                ("发布审查组", "发布前审查与交付检查",
                 [("代码审查员 agent", "代码审查与发布检查", "review", "检查变更、依赖与发布风险，给出结论")]),
            ),
            "from_zero": (
                ("架构设计组", "确定技术选型、目录结构与模块边界",
                 [("架构师 agent", "架构与技术选型", "plan", "给出架构设计、目录结构与模块接口约定")]),
                ("核心研发组", "实现核心功能模块",
                 [("核心工程师 agent", "核心功能实现", "build", "按架构实现核心逻辑并保持可测试")]),
                ("界面体验组", "实现界面与交互流程",
                 [("界面工程师 agent", "界面与交互实现", "build", "实现界面、交互与状态联动")]),
                ("质量保障组", "建立验证与回归机制",
                 [("测试员 agent", "验证与回归测试", "review", "验证核心功能并报告问题")]),
            ),
            "renovation": (
                ("代码勘察组", "摸清存量代码结构、依赖与约束",
                 [("代码勘察员 agent", "存量代码与依赖分析", "explore", "阅读存量代码，列出结构、接口、依赖与风险点")]),
                ("改造实施组", "在保持兼容前提下实施改造",
                 [("改造工程师 agent", "存量改造与兼容实现", "build", "按勘察结论改造目标模块并保持接口兼容")]),
                ("回归验证组", "验证改造结果与回归风险",
                 [("回归工程师 agent", "回归验证", "review", "验证改造功能与关键回归路径")]),
            ),
        }
        selected = specs.get(str(answers.get("focus") or "from_zero"), specs["from_zero"])
        groups = []
        for gname, gtask, members in selected:
            groups.append({
                "name": gname,
                "task": gtask,
                "members": [
                    {"name": name, "role": role, "kind": kind, "task": task,
                     "system": f"你是{name}，负责{role}。围绕团队目标“{goal}”完成分配的任务并汇报结果。",
                     "skills": [], "model": ""}
                    for name, role, kind, task in members
                ],
            })
        return {
            "name": _text(goal, 24) or "Agent Team",
            "goal": goal,
            "lead": lead,
            "groups": groups,
        }

    @staticmethod
    def _normalize_plan(raw: dict, answers: dict) -> dict | None:
        if not isinstance(raw, dict):
            return None
        goal = _text(raw.get("goal") or answers.get("goal"), 1200) or _text(answers.get("goal"), 1200)
        lead_raw = raw.get("lead") if isinstance(raw.get("lead"), dict) else {}
        lead = {
            "name": _text(lead_raw.get("name") or "队长", 40) or "队长",
            "role": _text(lead_raw.get("role") or "Agent Team 队长，负责与用户交接并推进团队开发", 160),
            "system": str(lead_raw.get("system") or lead_raw.get("prompt") or "").strip()[:4000],
            "skills": lead_raw.get("skills") if isinstance(lead_raw.get("skills"), list) else [],
            "model": _text(lead_raw.get("model"), 80),
        }
        groups = []
        for raw_group in (raw.get("groups") if isinstance(raw.get("groups"), list) else [])[:MAX_GROUPS]:
            if not isinstance(raw_group, dict):
                continue
            gname = _text(raw_group.get("name"), 40)
            if not gname:
                continue
            members = []
            raw_members = raw_group.get("members") if isinstance(raw_group.get("members"), list) else []
            for raw_member in raw_members[:MAX_MEMBERS_PER_GROUP]:
                if not isinstance(raw_member, dict):
                    continue
                mname = _text(raw_member.get("name") or raw_member.get("role"), 40)
                if not mname:
                    continue
                kind = str(raw_member.get("kind") or "build").strip().lower()
                if kind not in KINDS:
                    kind = "build"
                members.append({
                    "name": mname,
                    "role": _text(raw_member.get("role") or mname, 120),
                    "kind": kind,
                    "task": _text(raw_member.get("task"), 1000),
                    "system": str(raw_member.get("system") or raw_member.get("prompt") or "").strip()[:3000],
                    "skills": raw_member.get("skills") if isinstance(raw_member.get("skills"), list) else [],
                    "model": _text(raw_member.get("model"), 80),
                })
            if not members:
                members = [{
                    "name": gname + "负责人 agent", "role": gname, "kind": "build",
                    "task": _text(raw_group.get("task"), 1000),
                }]
            groups.append({
                "name": gname,
                "task": _text(raw_group.get("task"), 1000),
                "members": members,
            })
        if not groups:
            return None
        return {
            "name": _text(raw.get("name"), 60) or (_text(goal, 24) or "Agent Team"),
            "goal": goal,
            "lead": lead,
            "groups": groups,
        }

    # 组队访谈各阶段：告诉模型这一步要接住什么、推进到哪个问题
    _ONBOARD_STAGE_HINTS = {
        "start": "先自我介绍是队长，再提出第一个问题：有没有 GitHub 关联仓库、本地代码仓库，还是暂时没有仓库。界面上会同时给出三个选项，语气自然即可。",
        "repo_value": "用户刚选了仓库类型（GitHub 或本地）。请确认并请他把具体地址或路径发给你，只问这一件事。",
        "project": "用户刚给出了仓库信息或确认暂无仓库。请接住这点，再问团队主要做什么、有没有前置项目或规划文档可以导入（界面上会有「导入规划工作区的数据」和「帮你一步步规划」两个选项，可以顺势提一下）。",
        "goal": "用户刚回答了项目情况或选择一步步规划。请简短确认，然后请他只用一句话说出团队的第一个主要目标。",
        "project_type": "用户刚说出了第一个主要目标。请复述目标的关键点，再问这个项目属于哪种情况：从零搭建、已有前置项目，还是已有规划文档（界面上会给出三个选项）。",
        "focus": "用户刚确认了项目类型。请接住，再问团队更需要关注什么方向：产品迭代、质量保证、从零搭建、存量改造（界面上会给出四个选项）。",
        "building": "用户刚确认了关注重点。请用一两句话总结目前收集到的信息（仓库、目标、项目类型、关注重点），并告诉用户你现在开始组建团队、请稍等；不要提问。",
    }

    def onboard_reply(self, payload: dict) -> dict:
        """组队访谈：由队长用自然语言接住用户回答，并只推进下一个问题。"""
        if not self.config.api_key:
            return {"ok": False, "error": "还没有配置模型"}
        payload = payload if isinstance(payload, dict) else {}
        stage = _text(payload.get("stage"), 24) or "start"
        if stage not in self._ONBOARD_STAGE_HINTS:
            stage = "start"
        answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}
        repo_type = _text(answers.get("repo_type"), 20) or "none"
        repo_value = _text(answers.get("repo_value"), 400)
        project_type = _text(answers.get("project_type"), 40) or "from_zero"
        focus = _text(answers.get("focus"), 40) or "from_zero"
        goal = _text(answers.get("goal"), 1000)
        plan_imported = bool(answers.get("plan_imported"))
        plan_count = answers.get("plan_count") or 0
        raw_transcript = payload.get("transcript") if isinstance(payload.get("transcript"), list) else []
        history: list[dict] = []
        for item in raw_transcript[-16:]:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").strip()
            content = str(item.get("content") or "").strip()
            if role not in ("user", "assistant") or not content:
                continue
            history.append({"role": role, "content": content[:1200]})
        system = "\n".join([
            "你是 Nexus 桌面助手的 Agent Team 队长，正在通过聊天访谈了解用户，准备组建一支 AI 团队。",
            "说话风格：自然、简短、像真人同事；先接住并复述用户刚说的关键信息（不要编造用户没说的内容），再只提出下一个问题。",
            "访谈参考顺序（不要机械追问已知信息，可按用户回答灵活跳过）：仓库情况 → 团队主要做什么 → 第一个主要目标 → 项目类型 → 关注重点 → 开始组建团队。",
            "如果用户已经给出完整需求，或明确说「直接组建 / 跳过 / 你来定 / 开始吧」，就不要再追问，简短确认并告知马上开始组建。",
            "硬性要求：简体中文；2–4 句；不要 Markdown 列表、标题或表情；一次只问一个问题；不要声称团队已经建好或正在执行任务（除非本步是 building）；",
            "如果本步对应界面上有选项，可以自然地提到可以点选项或直接回答。",
            f"当前阶段：{stage}",
            f"本步要做的事：{self._ONBOARD_STAGE_HINTS[stage]}",
            "当前已知信息：",
            f"- 代码仓库：{repo_type} {repo_value}".strip(),
            f"- 项目类型：{project_type}",
            f"- 关注重点：{focus}",
            f"- 主要目标：{goal or '（还没说）'}",
            f"- 规划工作区：{'已导入 ' + str(plan_count) + ' 份文档' if plan_imported else '未导入'}",
        ])
        messages = [{"role": "system", "content": system}]
        messages.extend(history)
        if not history:
            messages.append({"role": "user", "content": "（对话刚开始）请向用户打招呼并自然提出第一个问题。"})
        try:
            result = self._model_client().chat(messages, tools=[], temperature=0.5)
            reply = str(result.get("text") or "").strip()
        except LLMError as exc:
            return {"ok": False, "error": exc.message or "模型调用失败"}
        except Exception as exc:
            log.info("Agent Team 访谈回复生成失败", exc_info=True)
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if not reply:
            return {"ok": False, "error": "模型没有返回内容"}
        return {"ok": True, "stage": stage, "reply": reply[:1200]}

    def bootstrap_team(self, payload: dict) -> dict:
        """队长按用户回答自动设计团队：划分群组、设计 Agent、装载技能、选模型、写提示词与身份。"""
        payload = payload if isinstance(payload, dict) else {}
        answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else payload
        repo_type = _text(answers.get("repo_type"), 20) or "none"
        repo_value = _text(answers.get("repo_value"), 400)
        project_type = _text(answers.get("project_type"), 40) or "from_zero"
        focus = _text(answers.get("focus"), 40) or "from_zero"
        goal = _text(answers.get("goal"), 2000)
        plan_docs = str(answers.get("plan_docs") or "").strip()[:24000]
        # 组队访谈的问答记录：写入队长上下文，切换回队长时能看到完整交接过程
        raw_transcript = answers.get("transcript") if isinstance(answers.get("transcript"), list) else []
        if not goal:
            # 用户选择跳过访谈直接组建时，从对话里提取有信息量的回答作为目标，不强制填完所有问题
            chip_labels = {
                "GitHub 仓库", "本地代码仓库", "暂无仓库", "导入规划工作区的数据", "帮你一步步规划",
                "从零搭建", "已有前置项目", "已有规划文档", "产品迭代", "质量保证", "存量改造",
            }
            skip_words = ("直接组建", "直接开始", "开始组建", "开始建队", "不用问了", "别问了",
                          "跳过", "你来定", "你看着办", "自动安排", "就这样", "够了")
            for item in reversed(raw_transcript[-60:]):
                if not isinstance(item, dict) or str(item.get("role") or "") != "user":
                    continue
                content = _text(item.get("content"), 2000)
                if not content or content in chip_labels or any(w in content for w in skip_words):
                    continue
                goal = content
                break
            goal = goal or "按访谈对话信息推进团队目标"
        transcript: list[dict] = []
        transcript_chars = 0
        for item in reversed(raw_transcript[-60:]):
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").strip()
            content = str(item.get("content") or "").strip()
            if role not in ("user", "assistant") or not content:
                continue
            content = content[:2000]
            if transcript_chars + len(content) > 12000 and transcript:
                break
            transcript.append({"role": role, "content": content})
            transcript_chars += len(content)
        transcript.reverse()
        onboarding = {
            "repo_type": repo_type,
            "repo_value": repo_value,
            "project_type": project_type,
            "focus": focus,
            "goal": goal,
            "plan_docs": plan_docs[:12000],
            "transcript": transcript,
        }
        skills = self._available_skills()
        skill_lines = "\n".join(
            f'- {s.get("id")} | {s.get("name")} | {s.get("description") or ""}' for s in skills[:40]
        ) or "（当前没有启用技能）"
        provider = str(self.config.active_provider() or "")
        try:
            models = [str(m) for m in (self.config.provider_models(provider) or []) if str(m).strip()][:16]
        except Exception:
            models = []
        active_model = str(self.config.active_model() or "")
        if active_model and active_model not in models:
            models.insert(0, active_model)
        # 插件声明的团队角色预设：作为可选模板写入队长提示词
        preset_lines = ""
        try:
            plugin_manager = getattr(self.registry, "plugins", None)
            presets = plugin_manager.team_presets() if plugin_manager is not None else []
        except Exception:
            presets = []
        if presets:
            preset_rows = []
            for item in presets[:20]:
                desc = item.get("description") or item.get("task") or ""
                row = (f'- {item.get("name")}（kind={item.get("kind") or "general"}，'
                       f'{item.get("role") or "成员"}）：{desc}')
                if item.get("system"):
                    row += f'；提示词要点：{str(item.get("system"))[:300]}'
                preset_rows.append(row)
            preset_lines = "可用角色预设（来自插件，可优先选用，也可按目标调整）：\n" + "\n".join(preset_rows)
        plan = None
        source = "template"
        if self.config.api_key:
            prompt = "\n".join([
                "你是 Agent Team 的队长兼团队架构师。请根据下面的用户回答，自动设计一个公司式多 Agent 团队：",
                "1. 一个队长（lead），直接与用户交接，负责拆解目标、分配任务、汇总进展；lead 的 name 固定写「队长」；",
                "2. 若干群组（groups），每个群组 1–3 名员工 Agent，共 2–5 个群组；",
                "3. 命名规则（必须严格遵守）：每个员工 Agent 的 name 一律使用「职能/岗位 + agent」的格式，直接体现职责，例如「前端工程师 agent」「后端工程师 agent」「测试员 agent」「产品经理 agent」「UI 设计师 agent」「代码审查员 agent」「运维工程师 agent」；严禁使用中文人名、姓氏、昵称或拟人名字（如 苏兰、何野、小明、阿杰 等一律禁止）；同一团队内 name 不能重复；选用可用角色预设时，name 也要按「职能 + agent」格式重写，不要直接照搬预设名或另取人名；",
                "4. 每个员工 Agent 的信息包括：name、role（职责）、kind（explore/plan/query/review/general/build 之一）、task（持续负责的工作）、system（写给该 Agent 的身份与工作提示词，具体可执行）、skills（从下方可用技能 id 中按需选择 0-3 个）、model（从下方模型列表选一个，或留空表示跟随默认）；",
                "5. 若提供了规划工作区资料，团队拆分要与规划文档一致；若仓库信息存在，要考虑现有代码结构。",
                "",
                "可用技能：",
                skill_lines,
                "",
                "可用模型（可留空）：",
                ", ".join(models) or "（跟随默认模型）",
                preset_lines,
                "",
                "用户回答：",
                f"- 代码仓库：{repo_type} {repo_value}".strip(),
                f"- 项目类型：{project_type}",
                f"- 关注重点：{focus}",
                f"- 主要目标：{goal}",
                (f"- 规划工作区资料：\n{plan_docs[:8000]}" if plan_docs else "- 规划工作区资料：无"),
                "",
                "只输出一个 JSON 对象，不要解释，格式：",
                '{"name":"团队名称","goal":"团队目标","lead":{"name":"队长","role":"职责","system":"提示词","skills":[],"model":""},"groups":[{"name":"群组名","task":"群组任务","members":[{"name":"前端工程师 agent","role":"职责","kind":"build","task":"成员任务","system":"提示词","skills":[],"model":""},{"name":"测试员 agent","role":"职责","kind":"review","task":"成员任务","system":"提示词","skills":[],"model":""}]}]}',
            ])
            try:
                raw = LLMClient(self.config, {"timeout": 90}).complete(
                    [{"role": "system", "content": "你只输出严格合法的 JSON，不要代码块或额外解释；员工成员的 name 必须是「职能/岗位 + agent」格式，不能使用中文人名、姓氏或昵称。"},
                     {"role": "user", "content": prompt}],
                    max_tokens=3000,
                    temperature=0.35,
                )
                parsed = _extract_json(raw)
                normalized = self._normalize_plan(parsed, answers) if parsed else None
                if normalized:
                    plan = normalized
                    source = "llm"
            except Exception:
                log.info("Agent Team 自动组建调用模型失败，使用模板回退", exc_info=True)
        if plan is None:
            plan = self._fallback_plan(answers)
        workspace = ""
        if repo_type == "local" and repo_value:
            workspace = repo_value
        team_payload = {
            "name": plan.get("name") or _text(goal, 24) or "Agent Team",
            "goal": plan.get("goal") or goal,
            "workspace": workspace,
            "mode": "captain",
            "focus": focus,
            "repo": repo_value,
            "onboarding": onboarding,
            "lead": plan.get("lead") or {},
            "groups": plan.get("groups") or [],
        }
        created = self.create_team(team_payload, created_by="user")
        if not created.get("ok"):
            return created
        team_id = str((created.get("team") or {}).get("id") or "")
        if team_id:
            def seed(t: dict) -> None:
                lead = t.get("lead")
                if not isinstance(lead, dict):
                    return
                now = _now()
                for item in transcript:
                    _append_context(lead, {
                        "role": item["role"],
                        "content": _clip(item["content"], 2000),
                        "at": now,
                        "kind": "chat" if item["role"] == "user" else "chat_reply",
                    })
                lines = [f'团队已经组建完成：{t.get("name") or "Agent Team"}。']
                for group in t.get("groups") or []:
                    members = "、".join(
                        f'{m.get("name") or "Agent"}（{m.get("role") or m.get("kind") or "成员"}）'
                        for m in group.get("agents") or []
                    )
                    lines.append(f'· {group.get("name") or "群组"}：{members or "暂无成员"}')
                lines.append('左侧可以直接切换队长和每位成员的上下文。接下来告诉我第一个任务，或者点「让团队执行」。')
                welcome = "\n".join(lines)
                _append_context(lead, {
                    "role": "assistant", "content": welcome,
                    "at": now, "kind": "chat_reply",
                })
                lead["last_report"] = _clip(welcome, MAX_REPORT_CHARS)
                t.setdefault("log", []).append({
                    "at": now, "type": "bootstrap",
                    "text": f'队长完成组队访谈并组建团队：{t.get("name") or ""}',
                })
                if len(t["log"]) > MAX_TEAM_LOG:
                    del t["log"][: len(t["log"]) - MAX_TEAM_LOG]

            self._mutate(team_id, seed)
        fresh = self.get_team(team_id) if team_id else {}
        team = (fresh.get("team") if fresh.get("ok") else None) or created.get("team")
        return {"ok": True, "team": team, "source": source}

    def agent_chat(self, team_id: str, agent_id: str, text: str,
                   brainstorm: bool = False, session_id: int = 0,
                   attachments: list | None = None) -> dict:
        """用户与队长或指定员工 Agent 单独对话；上下文持久缓存到该 Agent 的 context。"""
        if not self.config.api_key:
            return {"ok": False, "error": "还没有配置模型，无法对话"}
        team_id = str(team_id or "").strip()
        agent_id = str(agent_id or "lead").strip() or "lead"
        message = str(text or "").strip()
        if len(message) > 4000:
            return {"ok": False, "error": "消息最多 4000 字"}
        files_text: list[str] = []
        images: list[dict] = []
        attach_meta: list[dict] = []
        for item in (attachments if isinstance(attachments, list) else [])[:12]:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("type") or "").strip().lower()
            if kind == "file":
                name = _text(item.get("name"), 120) or "附件"
                body = str(item.get("text") or "").strip()
                if not body:
                    continue
                files_text.append(f"\n\n【附件 {name}】\n```\n{body[:8000]}\n```")
                attach_meta.append({"type": "file", "name": name})
            elif kind == "image":
                if len(images) >= 4:
                    continue
                data = str(item.get("data") or item.get("base64")
                           or item.get("data_url") or "").strip()
                if not data:
                    continue
                url = data if data.startswith("data:") else "data:image/png;base64," + data
                images.append({"type": "image_url", "image_url": {"url": url}})
                attach_meta.append({"type": "image"})
        if not message and not images and not files_text:
            return {"ok": False, "error": "内容为空"}
        full_text = (message or "请看看附件") + "".join(files_text)
        with self._lock:
            team = self._team_ref(team_id)
            if team is None:
                return {"ok": False, "error": "团队不存在"}
            group = None
            if agent_id in ("lead", "main"):
                agent_id = "lead"
                agent = team.get("lead")
            else:
                group, agent = self._find_member(team, agent_id)
            if not isinstance(agent, dict):
                return {"ok": False, "error": "Agent 不存在"}
            history = _history_messages(agent.get("context") or [])
            skills_block = self._skill_block(agent.get("skills"))
            if group is None:
                system = _lead_system_prompt(team, skills_block)
                onboarding = team.get("onboarding") or {}
                docs = str(onboarding.get("plan_docs") or "").strip()
                repo = str(onboarding.get("repo_value") or team.get("repo") or "").strip()
                system += (
                    "\n\n## 主对话模式（与用户交接）\n"
                    "你是团队队长，直接与用户对话：理解需求、给出判断与下一步计划，必要时把任务拆给各群组。"
                    + (f"\n代码仓库：{repo}" if repo else "")
                    + (f"\n规划工作区资料（摘要）：\n{docs[:4000]}" if docs else "")
                )
            else:
                system = _agent_system_prompt(team, group, agent, [], skills_block=skills_block)
            if brainstorm:
                system += (
                    "\n\n## 头脑风暴模式（规划模式）\n"
                    "当前开启头脑风暴：不执行修改、不操作电脑。请针对用户需求深入思考，"
                    "提出多个可行方案与利弊取舍，列出关键问题，逐步逼近可落地的最佳方案；"
                    "不要重复上一轮结论，每次都要推进一层。"
                )
            else:
                system += (
                    "\n\n## 对话要求\n"
                    "直接以当前身份回复用户，简洁清晰、可执行；不要声称已经执行了实际未执行的操作。"
                )
            messages = [{"role": "system", "content": system}]
            messages.extend(history[-16:])
            if images:
                messages.append({
                    "role": "user",
                    "content": [{"type": "text", "text": full_text}] + images,
                })
            else:
                messages.append({"role": "user", "content": full_text})
            model = agent.get("model")
            try:
                result = self._model_client(model).chat(messages, tools=[], temperature=0.35)
                reply = str(result.get("text") or "").strip()
                usage = result.get("usage")
            except LLMError as exc:
                return {"ok": False, "error": exc.message or "模型调用失败"}
            except Exception as exc:
                log.warning("Agent Team 对话失败", exc_info=True)
                return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            if not reply:
                return {"ok": False, "error": "模型没有返回内容"}

            def apply(t: dict) -> None:
                target = t.get("lead") if agent_id == "lead" else self._find_member(t, agent_id)[1]
                if not isinstance(target, dict):
                    return
                stored = (message or "请看看附件") + "".join(files_text)
                if images:
                    stored += f"\n[图片附件 {len(images)} 张]"
                user_entry = {
                    "role": "user", "content": _clip(stored, 4000),
                    "at": _now(), "kind": "chat", "brainstorm": bool(brainstorm),
                }
                if attach_meta:
                    user_entry["attachments"] = attach_meta
                _append_context(target, user_entry)
                _append_context(target, {
                    "role": "assistant", "content": _clip(reply, 8000),
                    "at": _now(), "kind": "chat_reply", "brainstorm": bool(brainstorm),
                })
                if agent_id == "lead":
                    target["last_report"] = _clip(reply, MAX_REPORT_CHARS)
                else:
                    target["summary"] = _clip(reply, MAX_REPORT_CHARS)
                target["updated_at"] = _now()
                t.setdefault("log", []).append({
                    "at": _now(), "type": "chat",
                    "text": f'用户与 {target.get("name")} 对话',
                })
                if len(t["log"]) > MAX_TEAM_LOG:
                    del t["log"][: len(t["log"]) - MAX_TEAM_LOG]

            self._mutate(team_id, apply)
        if self.store is not None and isinstance(usage, dict) and any(usage.values()):
            try:
                self.store.add_usage_event(
                    usage, session_id=session_id or None, kind="team:chat",
                    provider=str(self.config.active_provider()),
                    model=str(model or self.config.active_model()),
                )
            except Exception:
                log.debug("记录团队对话用量失败", exc_info=True)
        fresh = self.get_team(team_id)
        return {"ok": True, "reply": reply, "agent_id": agent_id,
                "team": fresh.get("team") if fresh.get("ok") else None,
                "usage": usage}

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

    def start_team(self, team_id: str, tasks=None, session_id: int = 0,
                   instruction: str = "") -> dict:
        return self.run_team(team_id, tasks=tasks, wait=False, session_id=session_id,
                             instruction=instruction)

    def run_team(self, team_id: str, tasks=None, *, wait: bool = True,
                 cancel: threading.Event | None = None,
                 session_id: int = 0, instruction: str = "") -> dict:
        if not self.config.api_key:
            return {"ok": False, "error": "还没有配置模型，无法运行 Agent Team"}
        with self._lock:
            team = self._team_ref(team_id)
            if team is None:
                return {"ok": False, "error": "团队不存在"}
            if team.get("status") == "running" or team_id in self._runs:
                return {"ok": False, "error": "团队正在运行中"}
            instruction_text = _text(instruction, 2000)
            team["_instruction"] = instruction_text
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
            t.pop("_instruction", None)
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

        tools, allowed = self._team_tools(kind, mode)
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
        system_prompt = _agent_system_prompt(
            team_for_prompt, group, agent, peers,
            skills_block=self._skill_block(agent.get("skills")))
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
            llm = self._model_client(agent.get("model"))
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
        messages = [{"role": "system",
                     "content": _lead_system_prompt(team, self._skill_block(lead.get("skills")))}]
        messages.extend(lead_history)
        messages.append({"role": "user", "content": user_block})
        usage = {"input": 0, "output": 0, "cache_read": 0,
                 "cache_write": 0, "total": 0}
        text = ""
        error = ""
        status = "done"
        try:
            result = self._model_client(lead.get("model")).chat(messages, tools=[], cancel=cancel,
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


# ---------------- 单例复用 ----------------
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


"""插件清单：加载、字段归一化与路径安全校验。"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ... import __version__ as NEXUS_VERSION
from .surfaces import (
    MAX_CONTRIB_ITEMS,
    MAX_SURFACE_CSS,
    MAX_SURFACE_HTML,
    MAX_SURFACE_JS,
    get_surface,
)

API_VERSION = 1
ID_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")
TOOL_RE = re.compile(r"^[a-z][a-z0-9_]{1,48}$")
COMMAND_RE = re.compile(r"^[a-z][a-z0-9_-]{1,48}$")
PANEL_RE = re.compile(r"^[a-z][a-z0-9_-]{0,48}$")
CONTRIB_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,40}$")

PERMISSIONS = {"tools", "skills", "prompts", "commands", "panels", "hooks", "ui",
               "surfaces", "team"}
HOOK_EVENTS = {
    "turn_start", "turn_end", "tool_pre", "tool_post",
    "tool_start", "tool_end", "assistant_done", "error",
}
MAX_MANIFEST = 64 * 1024
MAX_BODY = 20000
MAX_TOOL_DESC = 4000
MAX_PROMPT_BODY = 20000
MAX_UI_ASSET = 512 * 1024
MAX_UI_TOTAL = 1024 * 1024
MAX_CONTRIB_TOTAL = 1024 * 1024


def _empty_contributions() -> dict:
    return {
        "surfaces": [],
        "settings": [],
        "composer_actions": [],
        "island_actions": [],
        "right_tabs": [],
        "team_presets": [],
        "tool_groups": [],
        "issues": [],
    }


class PluginError(Exception):
    """清单或插件包不合法。"""


def _version_tuple(text: str) -> tuple[int, ...]:
    parts = [int(x) for x in re.findall(r"\d+", str(text or ""))[:4]]
    return tuple(parts + [0] * (4 - len(parts)))


def version_satisfies(expr: str, current: str = NEXUS_VERSION) -> bool:
    """支持 >= / > / <= / < / == 和逗号分隔的组合，足够插件声明使用。"""
    expr = str(expr or "").strip()
    if not expr:
        return True
    now = _version_tuple(current)
    for part in expr.split(","):
        part = part.strip()
        if not part:
            continue
        match = re.match(r"^(>=|<=|==|>|<)?\s*v?([0-9][0-9.]*)$", part)
        if not match:
            raise PluginError(f"版本约束无法解析：{part}")
        op, value = match.group(1) or ">=", _version_tuple(match.group(2))
        if op == ">=" and not now >= value:
            return False
        if op == ">" and not now > value:
            return False
        if op == "<=" and not now <= value:
            return False
        if op == "<" and not now < value:
            return False
        if op == "==" and not now == value:
            return False
    return True


def _safe_path(root: Path, value: str, default: str = "") -> Path:
    text = str(value or default).strip().replace("\\", "/")
    if not text:
        raise PluginError("缺少文件路径")
    root = root.resolve()
    target = (root / text).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise PluginError(f"路径越出插件目录：{text}") from exc
    return target


def _text(value, limit: int) -> str:
    return str(value or "").strip()[:limit]


def folder_id(name: str) -> str:
    """把插件文件夹名转成稳定、合法的 id，便于直接放入目录使用。"""
    raw = str(name or "").strip().lower()
    slug = re.sub(r"[^a-z0-9_.-]+", "-", raw).strip("-._")
    if len(slug) < 2 or not re.match(r"^[a-z]", slug):
        digest = hashlib.md5(raw.encode("utf-8")).hexdigest()[:8]
        slug = f"mod-{digest}"
    return slug[:63]


def _read_body(root: Path, item: dict, key: str = "path") -> str:
    if not isinstance(item, dict):
        return ""
    raw = item.get(key) or item.get("file")
    if not raw:
        return _text(item.get("body"), MAX_BODY)
    path = _safe_path(root, str(raw))
    if not path.is_file():
        raise PluginError(f"找不到文件：{raw}")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise PluginError(f"读取失败：{raw}（{exc}）") from exc
    return str(text or "")[:MAX_BODY]


def _normalize_tools(raw) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip().lower()
        if not TOOL_RE.match(name):
            raise PluginError(f"工具名不合法：{name or '(空)'}")
        if name in seen:
            raise PluginError(f"工具名重复：{name}")
        seen.add(name)
        parameters = item.get("parameters")
        if not isinstance(parameters, dict):
            parameters = {"type": "object", "properties": {}}
        try:
            timeout = float(item.get("timeout") or 0)
        except (TypeError, ValueError):
            timeout = 0
        timeout = max(0.0, min(600.0, timeout))
        out.append({
            "name": name,
            "description": _text(item.get("description"), MAX_TOOL_DESC),
            "parameters": parameters,
            "needs_confirm": bool(item.get("needs_confirm")),
            "read_only": bool(item.get("read_only")),
            "control": bool(item.get("control")),
            "interactive": bool(item.get("interactive")),
            "timeout": timeout,
            "activity": _text(item.get("activity"), 40),
        })
    return out


def _normalize_skills(root: Path, raw) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        body = _read_body(root, item)
        sid = _text(item.get("id") or item.get("name") or "skill", 60).lower()
        sid = re.sub(r"[^a-z0-9_-]+", "-", sid).strip("-") or "skill"
        if sid in seen:
            raise PluginError(f"技能 id 重复：{sid}")
        seen.add(sid)
        if not body.strip():
            continue
        out.append({
            "id": sid,
            "name": _text(item.get("name") or sid, 40) or sid,
            "description": _text(item.get("description"), 300),
            "when_to_use": _text(item.get("when_to_use") or item.get("when"), 300),
            "body": body,
        })
    return out


def _normalize_prompts(root: Path, raw) -> list[dict]:
    out: list[dict] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        body = _read_body(root, item)[:MAX_PROMPT_BODY]
        if not body.strip():
            continue
        out.append({
            "name": _text(item.get("name") or "Plugin rules", 80) or "Plugin rules",
            "body": body,
        })
    return out


def _normalize_commands(raw) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip().lower()
        if not COMMAND_RE.match(name):
            raise PluginError(f"命令名不合法：{name or '(空)'}")
        if name in seen:
            raise PluginError(f"命令名重复：{name}")
        seen.add(name)
        parameters = item.get("parameters")
        if not isinstance(parameters, dict):
            parameters = {"type": "object", "properties": {}}
        out.append({
            "name": name,
            "description": _text(item.get("description"), 600),
            "parameters": parameters,
        })
    return out


def _normalize_panels(root: Path, raw) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        panel_id = str(item.get("id") or "main").strip().lower()
        if not PANEL_RE.match(panel_id):
            raise PluginError(f"面板 id 不合法：{panel_id}")
        if panel_id in seen:
            raise PluginError(f"面板 id 重复：{panel_id}")
        seen.add(panel_id)
        path = _safe_path(root, str(item.get("path") or "panel.html"))
        if not path.is_file() or path.suffix.lower() not in (".html", ".htm"):
            raise PluginError(f"面板文件不存在或类型不符：{path.name}")
        try:
            height = int(item.get("height") or 640)
        except (TypeError, ValueError):
            height = 640
        try:
            width = int(item.get("width") or 860)
        except (TypeError, ValueError):
            width = 860
        out.append({
            "id": panel_id,
            "title": _text(item.get("title") or "Plugin panel", 60) or "Plugin panel",
            "path": path,
            "width": max(360, min(1600, width)),
            "height": max(320, min(1200, height)),
            "toolbar": bool(item.get("toolbar")),
            "icon": _text(item.get("icon"), 8),
        })
    return out


def _read_ui_asset(root: Path, item: dict, key: str, budget: list[int]) -> str:
    body = item.get(f"{key}_body")
    if body:
        text = str(body)
    elif item.get(key):
        raw = str(item.get(key))
        path = _safe_path(root, raw)
        if not path.is_file():
            raise PluginError(f"界面文件不存在：{raw}")
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            raise PluginError(f"读取界面文件失败：{raw}（{exc}）") from exc
    else:
        return ""
    text = str(text)
    if len(text) > MAX_UI_ASSET:
        raise PluginError(f"界面资源过大：{key}（单文件最多 {MAX_UI_ASSET // 1024}KB）")
    budget[0] -= len(text)
    if budget[0] < 0:
        raise PluginError(f"插件界面资源超过 {MAX_UI_TOTAL // 1024}KB")
    return text


def _normalize_ui(root: Path, raw) -> list[dict]:
    """主界面注入项：CSS 直接进主窗口，JS 在隔离作用域里执行。"""
    out: list[dict] = []
    seen: set[str] = set()
    budget = [MAX_UI_TOTAL]
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        ui_id = str(item.get("id") or "main").strip().lower()
        if not PANEL_RE.match(ui_id):
            raise PluginError(f"界面 id 不合法：{ui_id}")
        if ui_id in seen:
            raise PluginError(f"界面 id 重复：{ui_id}")
        seen.add(ui_id)
        css = _read_ui_asset(root, item, "css", budget)
        js = _read_ui_asset(root, item, "js", budget)
        if not css.strip() and not js.strip():
            continue
        out.append({
            "id": ui_id,
            "label": _text(item.get("label") or ui_id, 60) or ui_id,
            "css": css,
            "js": js,
        })
    return out


def _contrib_asset(root: Path, item: dict, key: str, limit: int,
                   budget: list[int], issues: list[str], where: str) -> str:
    """读取贡献项里的 html/css/js：支持内联字段与 *file 文件路径。"""
    text = item.get(key)
    if text is None:
        raw_file = item.get(f"{key}_file")
        if raw_file:
            if ".." in str(raw_file).replace("\\", "/").split("/"):
                issues.append(f"{where}：{key}_file 路径不合法")
                return ""
            path = root / str(raw_file)
            try:
                path = path.resolve()
                path.relative_to(root.resolve())
            except (OSError, ValueError):
                issues.append(f"{where}：{key}_file 越出插件目录")
                return ""
            if not path.is_file():
                issues.append(f"{where}：找不到 {raw_file}")
                return ""
            try:
                text = path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                issues.append(f"{where}：读取 {raw_file} 失败")
                return ""
    text = str(text or "")
    if len(text) > limit:
        issues.append(f"{where}：{key} 超过 {limit // 1024}KB，已忽略")
        return ""
    budget[0] -= len(text)
    if budget[0] < 0:
        issues.append(f"{where}：贡献资源合计超过 {MAX_CONTRIB_TOTAL // 1024}KB，已忽略")
        return ""
    return text


def _contrib_id(item: dict, fallback: str) -> str:
    raw = str(item.get("id") or fallback or "").strip().lower()
    raw = re.sub(r"[^a-z0-9_-]+", "-", raw).strip("-")
    if not raw or not re.match(r"^[a-z]", raw):
        raw = "item-" + hashlib.md5(str(item).encode("utf-8")).hexdigest()[:6]
    return raw[:41]


def _normalize_contributions(root: Path, raw) -> dict:
    """解析 contributions 声明；不合法的条目跳过并记录原因，不影响插件其余能力。"""
    out = _empty_contributions()
    issues: list[str] = out["issues"]
    if not isinstance(raw, dict):
        return out
    budget = [MAX_CONTRIB_TOTAL]

    surfaces = raw.get("surfaces")
    for idx, item in enumerate(surfaces if isinstance(surfaces, list) else []):
        if len(out["surfaces"]) >= MAX_CONTRIB_ITEMS:
            issues.append("surfaces 条目超过上限，其余已忽略")
            break
        if not isinstance(item, dict):
            continue
        sid = str(item.get("surface") or "").strip()
        where = f"surfaces[{idx}]({sid or '?'})"
        surface = get_surface(sid)
        if surface is None:
            issues.append(f"{where}：未知表面，请先用 plugin_surface 查询")
            continue
        action = str(item.get("action") or "append").strip().lower()
        if action not in surface["actions"]:
            issues.append(f"{where}：该表面不支持 {action}（可用：{'/'.join(surface['actions'])}）")
            continue
        if action in ("replace", "hide") and not bool(item.get("override")):
            issues.append(f"{where}：{action} 内置表面需要显式声明 override=true")
            continue
        html = _contrib_asset(root, item, "html", MAX_SURFACE_HTML, budget, issues, where)
        css = _contrib_asset(root, item, "css", MAX_SURFACE_CSS, budget, issues, where)
        js = _contrib_asset(root, item, "js", MAX_SURFACE_JS, budget, issues, where)
        if not html.strip() and not js.strip() and action != "hide":
            issues.append(f"{where}：缺少 html 或 js")
            continue
        out["surfaces"].append({
            "surface": sid,
            "id": _contrib_id(item, f"block-{idx}"),
            "action": action,
            "title": _text(item.get("title"), 60),
            "html": html,
            "css": css,
            "js": js,
            "override": bool(item.get("override")),
        })

    settings = raw.get("settings")
    for idx, item in enumerate(settings if isinstance(settings, list) else []):
        if len(out["settings"]) >= MAX_CONTRIB_ITEMS:
            issues.append("settings 条目超过上限，其余已忽略")
            break
        if not isinstance(item, dict):
            continue
        cid = _contrib_id(item, f"page-{idx}")
        where = f"settings[{idx}]({cid})"
        html = _contrib_asset(root, item, "html", MAX_SURFACE_HTML, budget, issues, where)
        if not html.strip():
            issues.append(f"{where}：缺少 html")
            continue
        out["settings"].append({
            "id": cid,
            "title": _text(item.get("title") or cid, 40) or cid,
            "group": str(item.get("group") or "groupPlugins").strip()[:40] or "groupPlugins",
            "icon": _text(item.get("icon"), 2),
            "html": html,
            "css": _contrib_asset(root, item, "css", MAX_SURFACE_CSS, budget, issues, where),
            "js": _contrib_asset(root, item, "js", MAX_SURFACE_JS, budget, issues, where),
        })

    def _actions(key: str, surfaces_allowed: tuple[str, ...], default_surface: str) -> list[dict]:
        rows: list[dict] = []
        raw_items = raw.get(key)
        for idx, item in enumerate(raw_items if isinstance(raw_items, list) else []):
            if len(rows) >= MAX_CONTRIB_ITEMS:
                issues.append(f"{key} 条目超过上限，其余已忽略")
                break
            if not isinstance(item, dict):
                continue
            cid = _contrib_id(item, f"action-{idx}")
            where = f"{key}[{idx}]({cid})"
            action = str(item.get("action") or "insert").strip().lower()
            if action not in ("insert", "tool", "event"):
                issues.append(f"{where}：action 只能是 insert/tool/event")
                continue
            surface = str(item.get("surface") or default_surface).strip()
            if surfaces_allowed and surface not in surfaces_allowed:
                issues.append(f"{where}：surface 只能是 {'/'.join(surfaces_allowed)}")
                continue
            row = {
                "id": cid,
                "title": _text(item.get("title") or item.get("label") or cid, 60),
                "label": _text(item.get("label") or item.get("title") or cid, 8) or cid[:8],
                "icon": _text(item.get("icon"), 2),
                "action": action,
                "text": _text(item.get("text"), 2000),
                "tool": "",
                "args": item.get("args") if isinstance(item.get("args"), dict) else {},
                "event": _text(item.get("event") or f"nexus:{key}:{cid}", 80),
            }
            if surfaces_allowed:
                row["surface"] = surface
            if action == "tool":
                tool = str(item.get("tool") or "").strip().lower()
                if not TOOL_RE.match(tool):
                    issues.append(f"{where}：tool 需要填写本插件的工具名")
                    continue
                row["tool"] = tool
            if action == "insert" and not row["text"]:
                issues.append(f"{where}：insert 需要 text")
                continue
            rows.append(row)
        return rows

    out["composer_actions"] = _actions("composerActions", ("composer", "team.composer"), "composer")
    out["island_actions"] = _actions("islandActions", (), "")

    tabs = raw.get("rightTabs")
    for idx, item in enumerate(tabs if isinstance(tabs, list) else []):
        if len(out["right_tabs"]) >= MAX_CONTRIB_ITEMS:
            issues.append("rightTabs 条目超过上限，其余已忽略")
            break
        if not isinstance(item, dict):
            continue
        cid = _contrib_id(item, f"tab-{idx}")
        where = f"rightTabs[{idx}]({cid})"
        html = _contrib_asset(root, item, "html", MAX_SURFACE_HTML, budget, issues, where)
        if not html.strip():
            issues.append(f"{where}：缺少 html")
            continue
        out["right_tabs"].append({
            "id": cid,
            "title": _text(item.get("title") or cid, 40) or cid,
            "icon": _text(item.get("icon"), 2),
            "html": html,
            "css": _contrib_asset(root, item, "css", MAX_SURFACE_CSS, budget, issues, where),
            "js": _contrib_asset(root, item, "js", MAX_SURFACE_JS, budget, issues, where),
        })

    presets = raw.get("teamPresets")
    for idx, item in enumerate(presets if isinstance(presets, list) else []):
        if len(out["team_presets"]) >= MAX_CONTRIB_ITEMS:
            issues.append("teamPresets 条目超过上限，其余已忽略")
            break
        if not isinstance(item, dict):
            continue
        cid = _contrib_id(item, f"preset-{idx}")
        name = _text(item.get("name") or cid, 40) or cid
        out["team_presets"].append({
            "id": cid,
            "name": name,
            "description": _text(item.get("description"), 300),
            "kind": _text(item.get("kind") or "general", 20).lower() or "general",
            "role": _text(item.get("role") or name, 60) or name,
            "task": _text(item.get("task"), 400),
            "system": _text(item.get("system"), 4000),
            "skills": [str(s).strip() for s in (item.get("skills") or []) if str(s).strip()][:8],
            "model": _text(item.get("model"), 80),
        })

    groups = raw.get("toolGroups")
    for idx, item in enumerate(groups if isinstance(groups, list) else []):
        if len(out["tool_groups"]) >= MAX_CONTRIB_ITEMS:
            issues.append("toolGroups 条目超过上限，其余已忽略")
            break
        if not isinstance(item, dict):
            continue
        where = f"toolGroups[{idx}]"
        surface = str(item.get("surface") or "").strip()
        if surface != "team.tools":
            issues.append(f"{where}：当前只支持把工具追加到 team.tools")
            continue
        tools = [str(t).strip().lower() for t in (item.get("tools") or [])
                 if TOOL_RE.match(str(t).strip().lower())]
        if not tools:
            issues.append(f"{where}：缺少合法工具名")
            continue
        out["tool_groups"].append({"surface": surface, "tools": tools[:20]})

    return out


@dataclass
class PluginManifest:
    id: str
    name: str
    version: str
    description: str = ""
    author: str = ""
    homepage: str = ""
    api: int = API_VERSION
    entry: str = "main.py"
    runtime: str = "subprocess"          # inproc | subprocess
    activation: str = "on-demand"        # on-demand | startup
    permissions: list[str] = field(default_factory=list)
    requires_nexus: str = ""
    requires_plugins: list[str] = field(default_factory=list)
    requires_plugin_versions: dict[str, str] = field(default_factory=dict)
    requires_services: list[str] = field(default_factory=list)
    tools: list[dict] = field(default_factory=list)
    skills: list[dict] = field(default_factory=list)
    prompts: list[dict] = field(default_factory=list)
    commands: list[dict] = field(default_factory=list)
    panels: list[dict] = field(default_factory=list)
    ui: list[dict] = field(default_factory=list)
    hooks: list[str] = field(default_factory=list)
    contributions: dict = field(default_factory=_empty_contributions)
    builtin: bool = False
    protected: bool = False           # 默认插件：不可停用、不可删除
    root: Path = Path(".")
    raw: dict = field(default_factory=dict)

    @property
    def entry_path(self) -> Path:
        path = _safe_path(self.root, self.entry)
        if path.is_file():
            return path
        pyc = path.with_suffix(".pyc")
        if pyc.is_file():
            return pyc
        raise PluginError(f"入口文件不存在：{self.entry}")

    @property
    def contribution_count(self) -> dict[str, int]:
        contrib = self.contributions or {}
        return {
            "tools": len(self.tools),
            "skills": len(self.skills),
            "prompts": len(self.prompts),
            "commands": len(self.commands),
            "panels": len(self.panels),
            "ui": len(self.ui),
            "hooks": len(self.hooks),
            "surfaces": len(contrib.get("surfaces") or []) + len(contrib.get("settings") or [])
            + len(contrib.get("composer_actions") or []) + len(contrib.get("island_actions") or [])
            + len(contrib.get("right_tabs") or []),
            "team_presets": len(contrib.get("team_presets") or []),
            "tool_groups": len(contrib.get("tool_groups") or []),
        }


def _parse_requires_plugins(value) -> tuple[list[str], dict[str, str]]:
    """解析 requires.plugins：支持 ["id"]、{"id": ">=1.0.0"}、[{"id": "x", "version": ">=1.0.0"}]。"""
    ids: list[str] = []
    versions: dict[str, str] = {}
    items: list[tuple[object, object]] = []
    if isinstance(value, dict):
        items = list(value.items())
    elif isinstance(value, (list, tuple)):
        for entry in value:
            if isinstance(entry, dict):
                if entry.get("id"):
                    items.append((entry.get("id"), entry.get("version") or ""))
                else:
                    items.extend(entry.items())
            else:
                items.append((entry, ""))
    for raw_id, raw_expr in items:
        dep = str(raw_id or "").strip().lower()
        if not dep:
            continue
        if not ID_RE.match(dep):
            raise PluginError(f"依赖插件 id 不合法：{raw_id}")
        if dep not in ids:
            ids.append(dep)
        expr = str(raw_expr or "").strip()
        if expr:
            versions[dep] = expr[:80]
    return ids, versions


def load_manifest(root: Path, builtin: bool = False) -> PluginManifest:
    root = Path(root).resolve()
    path = root / "plugin.json"
    if not path.is_file():
        raise PluginError("缺少 plugin.json")
    try:
        if path.stat().st_size > MAX_MANIFEST:
            raise PluginError("plugin.json 超过 64KB")
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PluginError(f"plugin.json 无法读取：{exc}") from exc
    if not isinstance(raw, dict):
        raise PluginError("plugin.json 顶层必须是对象")

    raw_id = str(raw.get("id") or "").strip().lower()
    if raw_id:
        if not ID_RE.match(raw_id):
            raise PluginError(f"插件 id 不合法：{raw_id}")
        pid = raw_id
    elif builtin:
        raise PluginError("插件 id 不合法：(空)")
    else:
        # 直接放进插件文件夹的插件可以省略 id，用文件夹名生成。
        pid = folder_id(root.name)
    try:
        api = int(raw.get("api") or API_VERSION)
    except (TypeError, ValueError) as exc:
        raise PluginError(f"插件 API 版本无法解析：{raw.get('api')!r}") from exc
    if api != API_VERSION:
        raise PluginError(f"不支持的插件 API 版本：{api}（需要 {API_VERSION}）")

    entry = str(raw.get("entry") or ("bundle.py" if builtin else "main.py"))
    entry_path = _safe_path(root, entry)
    if not entry_path.is_file() and not entry_path.with_suffix(".pyc").is_file():
        raise PluginError(f"入口文件不存在：{entry}")

    requires = raw.get("requires") if isinstance(raw.get("requires"), dict) else {}
    permissions = [p for p in (raw.get("permissions") or []) if p in PERMISSIONS]
    hooks = []
    for item in raw.get("hooks") or []:
        name = str(item or "").strip().lower()
        if name in HOOK_EVENTS and name not in hooks:
            hooks.append(name)
    activation = str(raw.get("activation") or "on-demand").lower()
    if activation not in ("on-demand", "startup"):
        activation = "on-demand"
    if hooks:
        # 钩子必须在每轮开始前就位，否则第一次事件会丢。
        activation = "startup"

    requires_plugin_ids, requires_plugin_versions = _parse_requires_plugins(requires.get("plugins"))
    default_name = root.name if not raw_id else pid
    return PluginManifest(
        id=pid,
        name=_text(raw.get("name") or default_name, 60) or pid,
        version=_text(raw.get("version") or "0.0.0", 32) or "0.0.0",
        description=_text(raw.get("description"), 800),
        author=_text(raw.get("author"), 80),
        homepage=_text(raw.get("homepage"), 300),
        api=API_VERSION,
        entry=entry,
        runtime="inproc" if builtin else "subprocess",
        activation=activation,
        permissions=permissions,
        requires_nexus=_text(requires.get("nexus"), 80),
        requires_plugins=requires_plugin_ids,
        requires_plugin_versions=requires_plugin_versions,
        requires_services=[str(x) for x in (requires.get("services") or []) if str(x).strip()],
        tools=_normalize_tools(raw.get("tools")),
        skills=_normalize_skills(root, raw.get("skills")),
        prompts=_normalize_prompts(root, raw.get("prompts")),
        commands=_normalize_commands(raw.get("commands")),
        panels=_normalize_panels(root, raw.get("panels")),
        ui=_normalize_ui(root, raw.get("ui")),
        hooks=hooks,
        contributions=_normalize_contributions(root, raw.get("contributions")),
        builtin=bool(builtin),
        protected=bool(builtin and raw.get("protected")),
        root=root,
        raw=raw,
    )


def empty_manifest(root: Path, pid: str, error: str) -> PluginManifest:
    """清单损坏时仍生成一条可展示的记录。"""
    return PluginManifest(
        id=pid if ID_RE.match(pid) else "invalid-" + re.sub(r"[^a-z0-9-]+", "-", pid.lower())[:40],
        name=pid or "invalid",
        version="0.0.0",
        description=error[:800],
        builtin=False,
        root=Path(root),
    )

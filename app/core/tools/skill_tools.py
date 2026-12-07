"""技能与长期记忆工具。"""
from __future__ import annotations

from ..config import Config
from ..memory import MemoryBook
from ..safety import Safety
from ..skills import Skills
from ..store import Store
from .registry import Registry, Tool


def register(reg: Registry, config: Config, safety: Safety, store: Store | None = None,
             plugins=None) -> None:
    def skill_use(args: dict) -> dict:
        key = str(args.get("id") or args.get("name") or "").strip()
        if not key:
            return {"ok": False, "error": "缺少技能 id 或名称"}
        skills = Skills(config, plugins)
        skill = skills.get(key)
        if not skill:
            skill = next((item for item in skills.list() if item["name"] == key), None)
        if not skill:
            available = "、".join(item["id"] for item in skills.catalog()[:12])
            return {"ok": False, "error": f"没有这个技能：{key}",
                    "hint": f"可用技能：{available}" if available else "当前没有启用的技能"}
        if not skill["enabled"]:
            return {"ok": False, "error": f"技能已停用：{skill['name']}"}
        safety.audit("skill_use", {"id": skill["id"]})
        return {
            "ok": True,
            "id": skill["id"],
            "name": skill["name"],
            "content": skills.render(skill["body"]),
        }

    book = MemoryBook(config.dir, config.box)

    def memory_read(args: dict) -> dict:
        if not config.get("memory.enabled", True):
            return {"ok": False, "error": "长期记忆已在设置中关闭"}
        text = book.read()
        return {"ok": True, "content": text, "output": text or "（长期记忆为空）"}

    def memory_save(args: dict) -> dict:
        if not config.get("memory.enabled", True):
            return {"ok": False, "error": "长期记忆已在设置中关闭"}
        content = args.get("content")
        if content is None:
            # 兼容旧调用：text 表示追加一条，而不是覆盖整份文档。
            text = str(args.get("text") or "").strip()
            if not text:
                return {"ok": False, "error": "缺少完整的 Markdown content"}
            category = str(args.get("category") or "preference").strip().lower()
            content = book.append(text, category)
        else:
            content = book.save(str(content))
        safety.audit("memory_save", {"chars": len(content)})
        return {"ok": True, "content": content, "output": "长期记忆文档已保存"}

    def memory_forget(args: dict) -> dict:
        text = str(args.get("text") or "").strip()
        if not text:
            return {"ok": False, "error": "请提供要删除的记忆原文或关键词"}
        content, removed = book.forget(text)
        if not removed:
            return {"ok": False, "error": "没有找到匹配的记忆"}
        safety.audit("memory_forget", {"text": text, "removed": removed})
        return {"ok": True, "removed": removed, "content": content,
                "output": f"已删除 {removed} 条匹配内容"}

    reg.add(Tool(
        name="skill_use",
        description=(
            "读取一个技能的完整步骤并按其执行。当用户请求与可用技能匹配、或用户点名某个技能时调用。"
            "参数用技能 id 或名称。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "技能 id（优先）"},
                "name": {"type": "string", "description": "技能名称或 id"},
            },
        },
        handler=skill_use,
        tag="skill",
    ))
    reg.add(Tool(
        name="memory_read",
        description="读取完整的长期记忆 Markdown 文档。整理或修改记忆前先调用。",
        parameters={"type": "object", "properties": {}},
        handler=memory_read,
        read_only=True,
        tag="memory",
    ))
    reg.add(Tool(
        name="memory_save",
        description=(
            "保存完整的长期记忆 Markdown 文档。必须先 memory_read，提交保留所有仍有效"
            "内容的完整修订版，而不是只提交新增行或差异。不要保存密码、密钥、验证码"
            "或一次性信息。兼容旧参数 text+category：只追加一条。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "完整 Markdown 文档"},
                "text": {"type": "string", "description": "兼容旧调用：要追加的一条记忆"},
                "category": {
                    "type": "string",
                    "enum": ["preference", "habit", "fact"],
                    "description": "旧参数 text 的分类，默认 preference",
                },
            },
        },
        handler=memory_save,
        tag="memory",
    ))
    reg.add(Tool(
        name="memory_forget",
        description="从长期记忆 Markdown 中删除包含指定原文或关键词的条目。用户明确要求忘记时使用。",
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "要删除条目的原文或关键词"},
            },
            "required": ["text"],
        },
        handler=memory_forget,
        tag="memory",
    ))

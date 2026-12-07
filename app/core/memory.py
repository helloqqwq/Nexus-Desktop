"""单一 Markdown 长期记忆文档。

旧版把记忆拆成数据库逐条记录；现在只保留一份完整 Markdown，模型和用户都按
文档整体阅读、整理和保存。文件仍使用现有主密钥进行 AES-256-GCM 加密，避免
把用户偏好和长期事实明文写入磁盘。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from .secret import SecretBox, SecretError

MEMORY_FILE = "memory.dat"
MEMORY_MAGIC = b"NXMEM1"
SECTIONS = (("preference", "偏好"), ("habit", "习惯"), ("fact", "事实"))

DEFAULT_MEMORY = """# 长期记忆

## 偏好

## 习惯

## 事实
"""


class MemoryBook:
    def __init__(self, data_dir: Path, box: SecretBox):
        self.dir = Path(data_dir)
        self.path = self.dir / MEMORY_FILE
        self._box = box

    def read(self) -> str:
        try:
            blob = self.path.read_bytes()
        except FileNotFoundError:
            return ""
        except OSError as exc:
            raise OSError(f"无法读取记忆文件：{exc}") from exc
        try:
            return self._box.decrypt_bytes(blob, MEMORY_MAGIC).decode("utf-8")
        except (SecretError, UnicodeDecodeError) as exc:
            raise ValueError(f"记忆文件无法解密或已损坏：{exc}") from exc

    def save(self, text: str) -> str:
        content = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if not content:
            raise ValueError("记忆内容不能为空")
        self.dir.mkdir(parents=True, exist_ok=True)
        blob = self._box.encrypt_bytes(content.encode("utf-8"), MEMORY_MAGIC)
        fd, tmp = tempfile.mkstemp(dir=str(self.dir), prefix=".memory-", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(blob)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return content

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    @staticmethod
    def _section_title(category: str) -> str:
        return dict(SECTIONS).get(category, "偏好") if category in dict(SECTIONS) else "偏好"

    @staticmethod
    def _append_section(document: str, title: str, text: str) -> str:
        heading = f"## {title}"
        lines = document.splitlines()
        try:
            start = next(i for i, line in enumerate(lines) if line.strip() == heading) + 1
        except StopIteration:
            if lines and lines[-1].strip():
                lines.append("")
            lines.extend([heading, ""])
            start = len(lines)
        end = len(lines)
        for i in range(start, len(lines)):
            if lines[i].startswith("## "):
                end = i
                break
        entry = f"- {text.strip()}"
        existing = {line.strip() for line in lines[start:end]}
        if entry in existing or text.strip() in "\n".join(lines[start:end]):
            return "\n".join(lines).strip() + "\n"
        insert_at = end
        while insert_at > start and not lines[insert_at - 1].strip():
            insert_at -= 1
        lines.insert(insert_at, entry)
        if insert_at == end:
            lines.insert(insert_at + 1, "")
        return "\n".join(lines).strip() + "\n"

    def append(self, text: str, category: str = "preference") -> str:
        value = str(text or "").strip()
        if not value:
            raise ValueError("缺少要记住的内容")
        current = self.read() or DEFAULT_MEMORY
        updated = self._append_section(current, self._section_title(category), value)
        return self.save(updated)

    def forget(self, text: str) -> tuple[str, int]:
        """删除包含指定原文的列表行或段落，返回新文档和命中数量。"""
        needle = str(text or "").strip()
        if not needle:
            raise ValueError("请提供要删除的记忆内容")
        document = self.read()
        if not document:
            return "", 0
        lines = document.splitlines()
        kept: list[str] = []
        removed = 0
        for line in lines:
            if needle in line and not line.startswith("#"):
                removed += 1
                continue
            kept.append(line)
        if not removed:
            return document, 0
        return self.save("\n".join(kept)), removed

    def migrate_legacy(self, rows: list[dict]) -> str:
        """把旧版逐条记忆合并为一份文档；调用方仅在保存成功后删除旧表。"""
        sections = {title: [] for _, title in SECTIONS}
        for row in rows:
            text = " ".join(str(row.get("text") or "").split())
            if not text:
                continue
            title = self._section_title(str(row.get("category") or "preference"))
            entry = f"- {text}"
            if entry not in sections[title]:
                sections[title].append(entry)
        lines = ["# 长期记忆", ""]
        for _, title in SECTIONS:
            lines.extend([f"## {title}", ""])
            lines.extend(sections[title])
            lines.append("")
        return self.save("\n".join(lines))

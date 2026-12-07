"""Harbor External Agent：把真实的 Nexus V3 循环接到 Terminal-Bench 任务容器上。

设计取舍
--------
- 不复制、不改写 Nexus 循环：直接 import `app.core.agent.Agent`，复用同一套
  LoopGuard、上下文压缩、系统提示词与工具调度，保证基准测的是真实循环。
- 工具层换成容器代理：`shell_exec` / `fs_*` 通过 Harbor 的
  `environment.exec()` 在任务容器内执行，容器本身就是沙箱，因此用 full 模式。
- 凭据只从环境变量读取（NEXUS_API_KEY），不写文件、不进日志。
- 本地数据目录是临时目录，加密箱用 `_LocalBox` 顶替 DPAPI（Linux 无 DPAPI），
  仅用于让 Store 正常加密落库，不承载任何用户数据。

用法（在 WSL 内，仓库挂在 /mnt/f/nexus）：
    PYTHONPATH=/mnt/f/nexus harbor run \
      -d terminal-bench/terminal-bench-cpu-only@sha256:<ver> \
      -a tools.harbor_agent.nexus_agent:NexusAgent -l 3
"""
from __future__ import annotations

import asyncio
import base64
import fnmatch
import json
import os
import shlex
import sys
import tempfile
import threading
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402
from harbor.agents.base import BaseAgent  # noqa: E402
from harbor.environments.base import BaseEnvironment  # noqa: E402
from harbor.models.agent.context import AgentContext  # noqa: E402

from app.core.agent import Agent  # noqa: E402
from app.core.config import Config  # noqa: E402
from app.core.safety import Safety  # noqa: E402
from app.core.secret import CONFIG_MAGIC, FIELD_PREFIX  # noqa: E402
from app.core.store import Store  # noqa: E402
from app.core.tools.registry import Registry, Tool  # noqa: E402

_KEY_LEN = 32
_NONCE_LEN = 12


class _LocalBox:
    """替代 SecretBox：同样的读写接口，但主密钥明文存在临时目录（Linux 无 DPAPI）。"""

    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / "bench.key"
        if path.exists():
            self._key = path.read_bytes()[:_KEY_LEN]
        else:
            self._key = os.urandom(_KEY_LEN)
            path.write_bytes(self._key)
        if len(self._key) != _KEY_LEN:
            self._key = os.urandom(_KEY_LEN)
            path.write_bytes(self._key)

    def encrypt_bytes(self, raw: bytes, magic: bytes = CONFIG_MAGIC) -> bytes:
        nonce = os.urandom(_NONCE_LEN)
        return magic + nonce + AESGCM(self._key).encrypt(nonce, raw, magic)

    def decrypt_bytes(self, blob: bytes, magic: bytes = CONFIG_MAGIC) -> bytes:
        body = blob[len(magic):]
        nonce, ct = body[:_NONCE_LEN], body[_NONCE_LEN:]
        return AESGCM(self._key).decrypt(nonce, ct, magic)

    def encrypt_text(self, text: str | None) -> str | None:
        if text is None:
            return None
        raw = str(text).encode("utf-8")
        nonce = os.urandom(_NONCE_LEN)
        ct = AESGCM(self._key).encrypt(nonce, raw, None)
        return FIELD_PREFIX + base64.b64encode(nonce + ct).decode("ascii")

    def decrypt_text(self, value: str | None) -> str | None:
        if value is None:
            return None
        if not self.is_encrypted(value):
            return str(value)
        blob = base64.b64decode(str(value)[len(FIELD_PREFIX):])
        nonce, ct = blob[:_NONCE_LEN], blob[_NONCE_LEN:]
        return AESGCM(self._key).decrypt(nonce, ct, None).decode("utf-8")

    @staticmethod
    def is_encrypted(value) -> bool:
        return isinstance(value, str) and value.startswith(FIELD_PREFIX)


class _BenchConfig(Config):
    def _open_box(self) -> _LocalBox:  # noqa: D401 - 覆盖父类 DPAPI 初始化
        return _LocalBox(self.dir)


class _Container:
    """同步桥接：工具 handler 跑在工作线程里，exec 必须回到 Harbor 的事件循环。"""

    def __init__(self, environment: BaseEnvironment, loop, cwd: str = "/app"):
        self.environment = environment
        self.loop = loop
        self.cwd = cwd
        self.calls = 0
        self.failures = 0

    def run(self, command: str, timeout: int = 300, cwd: str | None = None) -> dict:
        self.calls += 1
        try:
            future = asyncio.run_coroutine_threadsafe(
                self.environment.exec(command=command, cwd=cwd or self.cwd,
                                      timeout_sec=int(timeout)),
                self.loop)
            result = future.result(timeout=float(timeout) + 60.0)
        except Exception as exc:  # noqa: BLE001 - 容器异常必须以工具错误返回
            self.failures += 1
            return {"ok": False, "error": f"容器执行异常：{type(exc).__name__}: {exc}",
                    "output": ""}
        stdout = result.stdout or ""
        stderr = result.stderr or ""
        return {
            "ok": True,
            "exit_code": int(result.return_code),
            "stdout": stdout,
            "stderr": stderr,
            "output": stdout + (("\n[stderr]\n" + stderr) if stderr.strip() else ""),
        }


def _cap(text: str, limit: int = 12000) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    return text[:limit], True


def build_registry(container: _Container) -> Registry:
    reg = Registry()

    def shell_exec(args: dict) -> dict:
        command = str(args.get("command") or "").strip()
        if not command:
            return {"ok": False, "error": "缺少 command"}
        timeout = int(args.get("timeout") or 300)
        res = container.run(f"bash -lc {shlex.quote(command)}", timeout=timeout)
        if not res.get("ok"):
            return res
        output, cut = _cap(res["output"])
        out = {"ok": True, "exit_code": res["exit_code"], "output": output,
               "command": command}
        if cut:
            out["truncated"] = True
            out["hint"] = "输出已截断，请把命令拆小或加过滤条件后重试"
        return out

    def fs_read(args: dict) -> dict:
        path = str(args.get("path") or "").strip()
        if not path:
            return {"ok": False, "error": "缺少 path"}
        offset = max(0, int(args.get("offset") or 0))
        limit = max(1, min(int(args.get("limit") or 400), 800))
        script = (
            "f=%s; if [ -d \"$f\" ]; then echo NEXUS_DIR; exit 3; fi; "
            "if [ ! -e \"$f\" ]; then echo NEXUS_MISSING; exit 4; fi; "
            "sed -n '%d,%dp' \"$f\"; echo; echo NEXUS_TOTAL=$(wc -l < \"$f\")"
        ) % (shlex.quote(path), offset + 1, offset + limit)
        res = container.run(script, timeout=60)
        if not res.get("ok"):
            return res
        text = res["output"]
        if "NEXUS_DIR" in text:
            return {"ok": False, "error": f"这是文件夹，请用 fs_list：{path}"}
        if "NEXUS_MISSING" in text:
            return {"ok": False, "error": f"文件不存在：{path}"}
        body, _, tail = text.rpartition("NEXUS_TOTAL=")
        total = 0
        try:
            total = int(tail.strip().splitlines()[0])
        except (ValueError, IndexError):
            pass
        body = body.rstrip("\n")
        content, cut = _cap(body)
        out = {"ok": True, "path": path, "content": content, "output": content,
               "total_lines": total}
        next_offset = offset + limit
        if cut or next_offset < total:
            out["truncated"] = True
            out["next_offset"] = next_offset
        return out

    def fs_write(args: dict) -> dict:
        path = str(args.get("path") or "").strip()
        if not path:
            return {"ok": False, "error": "缺少 path"}
        if "content" not in args:
            return {"ok": False, "error": "缺少 content"}
        payload = base64.b64encode(str(args.get("content")).encode("utf-8")).decode("ascii")
        script = (
            "mkdir -p \"$(dirname %s)\" && printf '%%s' %s | base64 -d > %s"
            % (shlex.quote(path), shlex.quote(payload), shlex.quote(path))
        )
        res = container.run(script, timeout=120)
        if not res.get("ok"):
            return res
        if res["exit_code"] != 0:
            return {"ok": False, "error": f"写入失败：{res['output'][:400]}"}
        size = len(str(args.get("content")).encode("utf-8"))
        return {"ok": True, "path": path, "bytes": size,
                "output": f"已写入 {path}（{size} 字节）"}

    def fs_edit(args: dict) -> dict:
        path = str(args.get("path") or "").strip()
        old = str(args.get("old") or "")
        new = str(args.get("new") or "")
        if not path or not old:
            return {"ok": False, "error": "缺少 path 或 old"}
        res = container.run(f"base64 -w0 {shlex.quote(path)}", timeout=120)
        if not res.get("ok"):
            return res
        if res["exit_code"] != 0:
            return {"ok": False, "error": f"文件不存在或不可读：{path}"}
        try:
            raw = base64.b64decode(res["stdout"].strip())
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"读取失败：{exc}"}
        if len(raw) > 8 * 1024 * 1024:
            return {"ok": False, "error": "文件过大（>8MB），请用 shell_exec 处理"}
        old_b, new_b = old.encode("utf-8"), new.encode("utf-8")
        count = raw.count(old_b)
        if count == 0:
            return {"ok": False, "error": "没有找到要替换的内容（请先 fs_read 确认原文）"}
        if count > 1:
            return {"ok": False,
                    "error": f"原文出现 {count} 次，无法确定替换位置，请提供更长的唯一片段"}
        payload = base64.b64encode(raw.replace(old_b, new_b)).decode("ascii")
        write = container.run(
            "printf '%s' %s | base64 -d > %s" % (shlex.quote(payload), shlex.quote(path)),
            timeout=120)
        if not write.get("ok"):
            return write
        if write["exit_code"] != 0:
            return {"ok": False, "error": f"写入失败：{write['output'][:400]}"}
        return {"ok": True, "path": path, "output": f"已替换 {path} 中 1 处内容"}

    def fs_list(args: dict) -> dict:
        target = str(args.get("dir") or ".").strip() or "."
        pattern = str(args.get("pattern") or "").strip()
        if pattern:
            script = (f"ls -la -- {shlex.quote(target)}/ 2>&1 | head -300")
        else:
            script = f"ls -la -- {shlex.quote(target)} 2>&1 | head -300"
        res = container.run(script, timeout=60)
        if not res.get("ok"):
            return res
        if res["exit_code"] != 0 and "No such file" in res["output"]:
            return {"ok": False, "error": f"目录不存在：{target}"}
        text, cut = _cap(res["output"], 8000)
        out = {"ok": True, "dir": target, "output": text}
        if cut:
            out["truncated"] = True
        return out

    def fs_glob(args: dict) -> dict:
        base = str(args.get("dir") or ".")
        pattern = str(args.get("pattern") or "").strip()
        if not pattern:
            return {"ok": False, "error": "缺少 pattern"}
        res = container.run(
            f"find {shlex.quote(base)} -type f -print 2>/dev/null | head -20000",
            timeout=120)
        if not res.get("ok"):
            return res
        prefix = base.rstrip("/") + "/"
        items = []
        for line in res["output"].splitlines():
            rel = line[len(prefix):] if line.startswith(prefix) else line
            if fnmatch.fnmatch(rel, pattern):
                items.append(line)
        text, cut = _cap("\n".join(items), 8000)
        return {"ok": True, "dir": base, "count": len(items), "items": items[:400],
                "output": text or "（无匹配）", **({"truncated": True} if cut else {})}

    def fs_search(args: dict) -> dict:
        base = str(args.get("dir") or ".")
        pattern = str(args.get("pattern") or "").strip()
        glob = str(args.get("glob") or "").strip()
        if not pattern:
            return {"ok": False, "error": "缺少 pattern"}
        include = f"--include={shlex.quote(glob)} " if glob else ""
        res = container.run(
            f"grep -rn {include}-- {shlex.quote(pattern)} {shlex.quote(base)} 2>/dev/null "
            f"| head -200", timeout=120)
        if not res.get("ok"):
            return res
        text, cut = _cap(res["output"], 8000)
        return {"ok": True, "dir": base, "pattern": pattern,
                "output": text or "（无匹配）", **({"truncated": True} if cut else {})}

    fs_schema = {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "容器内绝对路径"}},
        "required": ["path"],
    }
    reg.add(Tool(name="shell_exec",
                 description=("在 Linux 任务容器内执行 bash 命令（工作目录 /app）。"
                              "这是主要工具；退出码非 0 也会原样返回输出。"),
                 parameters={"type": "object", "properties": {
                     "command": {"type": "string", "description": "完整 bash 命令"},
                     "timeout": {"type": "integer", "description": "超时秒数，默认 300"}},
                     "required": ["command"]},
                 handler=shell_exec, tag="shell"))
    reg.add(Tool(name="fs_read",
                 description="读取容器内文本文件，可用 offset/limit 分页。",
                 parameters={"type": "object", "properties": {
                     "path": {"type": "string"}, "offset": {"type": "integer"},
                     "limit": {"type": "integer"}}, "required": ["path"]},
                 handler=fs_read, tag="fs"))
    reg.add(Tool(name="fs_write",
                 description="把文本写入容器内文件（自动建目录）。",
                 parameters={"type": "object", "properties": {
                     "path": {"type": "string"}, "content": {"type": "string"}},
                     "required": ["path", "content"]},
                 handler=fs_write, tag="fs"))
    reg.add(Tool(name="fs_edit",
                 description="精确替换容器内文件的一段唯一文本。",
                 parameters={"type": "object", "properties": {
                     "path": {"type": "string"}, "old": {"type": "string"},
                     "new": {"type": "string"}},
                     "required": ["path", "old", "new"]},
                 handler=fs_edit, tag="fs"))
    reg.add(Tool(name="fs_list", description="列出容器内目录内容。",
                 parameters={"type": "object", "properties": {
                     "dir": {"type": "string"}, "pattern": {"type": "string"}}},
                 handler=fs_list, tag="fs"))
    reg.add(Tool(name="fs_search", description="在容器内按正则搜索文件内容。",
                 parameters={"type": "object", "properties": {
                     "dir": {"type": "string"}, "pattern": {"type": "string"},
                     "glob": {"type": "string"}}},
                 handler=fs_search, tag="fs"))
    reg.add(Tool(name="fs_glob", description="在容器内按通配符查找文件。",
                 parameters={"type": "object", "properties": {
                     "dir": {"type": "string"}, "pattern": {"type": "string"}},
                     "required": ["pattern"]},
                 handler=fs_glob, tag="fs"))
    return reg


_BENCH_PROMPT = """本次运行环境与桌面 Nexus 不同，请以此为准：
1. 你在一个 Linux 任务容器内工作，默认目录 /app；产物目录按任务要求（常见 /results）。
2. shell_exec 执行的是 bash（不是 PowerShell），可直接用 grep/find/sed/python3/pip 等；
   命令里的路径用 Linux 绝对路径。
3. fs_read / fs_write / fs_edit / fs_list / fs_search / fs_glob 的路径同样是容器内路径。
4. 不存在桌面控制、截图、Windows 沙箱、插件、定时任务等工具，不要尝试调用。
5. 任务较长时先看目录结构和数据规模，再分步实施；改完代码要实际运行验证，不要只看文件内容。
6. 最终答案是写入成果文件，不是只在回答里描述。
"""


class NexusAgent(BaseAgent):
    """把 Nexus 循环当作 Harbor 的外部 Agent 运行。"""

    @staticmethod
    def name() -> str:
        return "nexus-v3"

    def version(self) -> str | None:
        return "3"

    async def setup(self, environment: BaseEnvironment) -> None:
        return None

    async def run(self, instruction: str, environment: BaseEnvironment,
                  context: AgentContext) -> None:
        loop = asyncio.get_running_loop()
        for key, value in (self._extra_env or {}).items():
            os.environ.setdefault(key, value)
        provider = os.environ.get("NEXUS_HARBOR_PROVIDER", "deepseek")
        model = os.environ.get("NEXUS_HARBOR_MODEL", "deepseek-flash")
        base_url = os.environ.get("NEXUS_HARBOR_BASE_URL", "https://api.deepseek.com")
        if not os.environ.get("NEXUS_API_KEY"):
            raise RuntimeError("缺少 NEXUS_API_KEY 环境变量，无法调用模型")

        work = Path(tempfile.mkdtemp(prefix="nexus-harbor-"))
        prompts = work / "prompts"
        prompts.mkdir(parents=True, exist_ok=True)
        (prompts / "terminal-bench.md").write_text(
            '---\nname: "Terminal-Bench 运行环境"\nenabled: true\nupdated: "-"\n---\n\n'
            + _BENCH_PROMPT, encoding="utf-8")

        cfg = _BenchConfig(work)
        cfg.set("llm.provider", provider)
        cfg.set("llm.model", model)
        cfg.set(f"llm.providers.{provider}",
                {"base_url": base_url, "kind": "openai", "models": [model]})
        cfg.set("mode", "full")
        cfg.set("loop.version", os.environ.get("NEXUS_HARBOR_LOOP", "v4"))
        cfg.set("memory.enabled", False)
        cfg.set("paths.output_dir", str(work / "files"))
        cfg.set("paths.extra_dirs", [])

        store = Store(cfg.db_path, cfg.box)
        safety = Safety(cfg, store)
        container = _Container(environment, loop, cwd="/app")
        registry = build_registry(container)
        session_id = store.create_session(title="terminal-bench", mode="full",
                                         workspace="/app")
        agent = Agent(cfg, store, safety, registry)

        events: list[dict] = []
        started = time.time()
        cancel = threading.Event()
        # 固定预算：Terminal-Bench 内置超时是 8 小时，无法用于 V3/V4 对比。
        # 两种循环使用同一预算，超时只停止继续行动，不影响评分与日志。
        budget = int(os.environ.get("NEXUS_HARBOR_MAX_SECONDS", "1500"))
        budget_hit = threading.Event()

        def _stop() -> None:
            budget_hit.set()
            cancel.set()

        watchdog = threading.Timer(budget, _stop)
        watchdog.daemon = True
        watchdog.start()
        # 实时日志：长任务跑几十分钟，必须能中途观察，而不是等结束才知道卡在哪。
        try:
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            live = (self.logs_dir / "nexus-live.jsonl").open("a", encoding="utf-8")
        except Exception:  # noqa: BLE001
            live = None
        step_no = {"n": 0}

        def on_event(payload) -> None:
            if not isinstance(payload, dict):
                return
            if payload.get("type") in ("assistant_delta", "reasoning_delta"):
                return
            events.append(payload)
            if payload.get("type") == "tool_start":
                step_no["n"] += 1
                self.logger.info("[step %d] %s", step_no["n"],
                                 (payload.get("name") or "?"))
            if live is not None:
                try:
                    live.write(json.dumps(payload, ensure_ascii=False) + "\n")
                    live.flush()
                except Exception:  # noqa: BLE001
                    pass

        def worker() -> None:
            try:
                agent.run(session_id, instruction, on_event=on_event,
                          confirm=lambda request: True, cancel=cancel,
                          ask=lambda request: {"answer": "按你的判断继续执行，不要再问，"
                                                         "最终以写入文件为准。"})
            except BaseException as exc:  # noqa: BLE001 - 失败要落到日志而不是吞掉
                self.logger.exception("Nexus 循环异常：%s", exc)
                events.append({"type": "agent_error",
                               "error": f"{type(exc).__name__}: {exc}"})

        try:
            await asyncio.to_thread(worker)
        except asyncio.CancelledError:
            cancel.set()
            raise
        finally:
            watchdog.cancel()
            elapsed = time.time() - started
            usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
            try:
                for group in (store.usage_summary().get("groups") or []):
                    if int(group.get("session_id") or 0) != int(session_id):
                        continue
                    for key in usage:
                        usage[key] += int(group.get(key) or 0)
            except Exception:  # noqa: BLE001 - 用量拿不到不影响评分
                pass
            steps = sum(1 for e in events if e.get("type") == "tool_start")
            tool_fails = sum(1 for e in events
                             if e.get("type") == "tool_end" and not e.get("ok", True))
            context.n_input_tokens = usage["input"] + usage["cache_read"]
            context.n_cache_tokens = usage["cache_read"]
            context.n_output_tokens = usage["output"]
            context.metadata = {
                "loop": "v3", "provider": provider, "model": model,
                "steps": steps, "tool_failures": tool_fails,
                "container_calls": container.calls,
                "container_errors": container.failures,
                "wall_time": round(elapsed, 3),
                "budget_seconds": budget,
                "budget_hit": bool(budget_hit.is_set()),
                "instructions_chars": len(instruction),
            }
            try:
                self.logs_dir.mkdir(parents=True, exist_ok=True)
                (self.logs_dir / "nexus-events.jsonl").write_text(
                    "\n".join(json.dumps(e, ensure_ascii=False) for e in events),
                    encoding="utf-8")
                (self.logs_dir / "nexus-summary.json").write_text(
                    json.dumps({"usage": usage, "metadata": context.metadata},
                               ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:  # noqa: BLE001 - 日志写失败不影响评分
                self.logger.warning("写日志失败", exc_info=True)
            try:
                store.close()
            except Exception:  # noqa: BLE001
                pass
            if live is not None:
                try:
                    live.close()
                except Exception:  # noqa: BLE001
                    pass

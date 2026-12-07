"""Mock 机制验证：用确定性假模型驱动真实的 Agent 循环，对比 V3 与 V4 的拦截行为。

不调用任何远程 API：monkeypatch LLMClient.chat，按固定剧本返回工具调用。
验证的是"循环本身"而不是模型能力：

剧本 A「鲁莽模型」——拿到任务后不声明、不读代码，直接连写两个文件，然后不验证就交付。
    V3 预期：全部放行，2 次写入成功，最终直接收尾。
    V4 预期：未声明写入被拒 → 补声明后放行；未验证交付被打回一次。

剧本 B「只读不动手」——只读文件，然后直接交付（对应 X1 的真实失败模式）。
    V3 预期：直接收尾，零改动。
    V4 预期：被打回一次，要求动手或说明依据。

用法：
    python tools/loop_bench/mock_check.py --repo f:/nexus-v3 --loop v3
    python tools/loop_bench/mock_check.py --repo f:/nexus-v4 --loop v4
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path


def _boot(repo: Path) -> None:
    """把被测仓库放到 sys.path 最前，保证 import 到对应版本的 app 包。"""
    for entry in (str(repo), str(repo / "tools" / "loop_bench")):
        if entry not in sys.path:
            sys.path.insert(0, entry)


# ---------------- 假模型 ----------------
class ScriptedModel:
    """按轮次返回预设动作；同时记录每轮看到的工具结果，便于断言。"""

    def __init__(self, script: list[dict], stop_after: int = 40):
        self.script = script
        self.stop_after = stop_after
        self.turns = 0
        self.tool_messages: list[dict] = []
        self.final_texts: list[str] = []

    @staticmethod
    def _count_turns(messages: list[dict]) -> int:
        return sum(1 for m in messages if m.get("role") == "assistant")

    def chat(self, messages, tools=None, on_delta=None, cancel=None, **kwargs):
        turn = self._count_turns(messages)
        self.turns = max(self.turns, turn + 1)
        # 记录上一步的工具返回，供剧本自适应判断。
        for message in reversed(messages):
            if message.get("role") == "tool":
                self.tool_messages.append({"content": str(message.get("content") or "")[:400]})
                break
            if message.get("role") == "assistant":
                break
        if turn >= len(self.script) or turn >= self.stop_after:
            self.final_texts.append("收尾")
            return {"text": "收尾", "reasoning": "", "tool_calls": [],
                    "finish_reason": "stop", "usage": {"input": 10, "output": 5,
                                                       "cache_read": 0, "cache_write": 0,
                                                       "total": 15}}
        action = self.script[turn]
        if action.get("final"):
            self.final_texts.append(action["text"])
            return {"text": action["text"], "reasoning": "", "tool_calls": [],
                    "finish_reason": "stop", "usage": {"input": 10, "output": 5,
                                                       "cache_read": 0, "cache_write": 0,
                                                       "total": 15}}
        call = {
            "id": f"call_mock_{turn}",
            "type": "function",
            "function": {"name": action["tool"],
                         "arguments": json.dumps(action.get("args") or {}, ensure_ascii=False)},
        }
        return {"text": action.get("say", ""), "reasoning": "", "tool_calls": [call],
                "finish_reason": "tool_calls", "usage": {"input": 10, "output": 5,
                                                         "cache_read": 0, "cache_write": 0,
                                                         "total": 15}}


# ---------------- 剧本 ----------------
SCRIPT_RECKLESS = [
    # 低风险单文件写入：轻量协议下应直接放行（零打断）
    {"tool": "fs_write", "args": {"path": "a.py", "content": "A = 1\n"}, "say": "先写第一个文件"},
    # 改新文件属于高风险：无声明应被拒绝
    {"tool": "fs_write", "args": {"path": "b.py", "content": "B = 2\n"}, "say": "再写第二个"},
    # 不验证就交付
    {"final": True, "text": "已完成两个文件。"},
    # 被打回后跑一个非验证命令
    {"tool": "shell_exec", "args": {"command": "python -c \"print('hi')\""}},
    {"final": True, "text": "已完成两个文件。"},
]

SCRIPT_PASSIVE = [
    {"tool": "fs_list", "args": {"dir": "."}},
    {"tool": "fs_read", "args": {"path": "a.py"}},
    {"final": True, "text": "代码看完了，没有问题。"},
    {"final": True, "text": "确认无需改动。"},
]

# 声明式模型：声明写在回答文本里，与工具调用同一轮发出，零额外轮次。
SCRIPT_DECLARED = [
    {"tool": "fs_write", "args": {"path": "a.py", "content": "A = 1\n"},
     "say": "[build] 改第一个模块 → 语法正确且可导入"},
    {"tool": "fs_write", "args": {"path": "b.py", "content": "B = 2\n"},
     "say": "[build] 改第二个模块 → 语法正确且可导入"},
    {"tool": "shell_exec", "args": {"command": "python -m pytest -q"},
     "say": "[review] 跑一遍测试 → 全部通过"},
    {"final": True, "text": "[deliver] 两个模块改完并通过测试。"},
]

SCENARIOS = (
    ("鲁莽模型", SCRIPT_RECKLESS),
    ("只读不动手", SCRIPT_PASSIVE),
    ("声明式模型", SCRIPT_DECLARED),
)


def _run_script(repo: Path, loop: str, script: list[dict], work: Path, mode: str) -> dict:
    from app.core.agent import Agent
    from app.core.config import Config
    from app.core.safety import Safety
    from app.core.store import Store
    from app.core.tools import build as build_registry
    import app.core.llm as llm_mod

    data = Path(tempfile.mkdtemp(prefix=f"mock-{loop}-"))
    config = Config(data)
    config.set("llm.provider", "deepseek")
    config.set("llm.model", "mock")
    config.set("llm.base_url", "https://mock.invalid")
    config.set("mode", mode)
    config.set("loop.version", loop)
    config.set("paths.output_dir", str(work / "files"))
    config.set("memory.enabled", False)
    store = Store(config.db_path, config.box)
    safety = Safety(config, store)
    registry = build_registry(config, safety, store)
    agent = Agent(config, store, safety, registry)
    session = store.create_session("mock", mode, workspace=str(work))

    model = ScriptedModel(script)
    original = llm_mod.LLMClient.chat
    llm_mod.LLMClient.chat = model.chat

    events: list[dict] = []

    def on_event(payload):
        if isinstance(payload, dict):
            events.append(payload)

    started = time.perf_counter()
    error = ""
    try:
        agent.run(session, "工作目录里有两个 Python 文件，请检查并完成需要的改动。",
                  on_event=on_event, confirm=lambda r: True,
                  ask=lambda r: {"answer": "按你的判断继续"},
                  notify=lambda t, m: None)
    except BaseException as exc:  # noqa: BLE001 - 机制验证要暴露任何异常
        error = f"{type(exc).__name__}: {exc}"
    finally:
        llm_mod.LLMClient.chat = original
        store.close()

    blocked = [e for e in events if e.get("type") == "phase" and e.get("blocked")]
    tool_ends = [e for e in events if e.get("type") == "tool_end"]
    failed = [e for e in tool_ends if not e.get("ok")]
    declared = sum(1 for e in events if e.get("type") == "step")
    return {
        "loop": loop,
        "mode": mode,
        "turns": model.turns,
        "final_texts": model.final_texts,
        "llm_calls": model.turns,
        "tool_calls": len(tool_ends),
        "tool_failures": len(failed),
        "declared_steps": declared,
        "blocked_events": [
            {"reason": str(e.get("reason") or "")[:120], "phase": e.get("phase")}
            for e in blocked
        ],
        "tool_failure_samples": [
            {"name": e.get("name"), "summary": str(e.get("summary") or "")[:160]}
            for e in failed[:6]
        ],
        "files": sorted(p.name for p in work.glob("*.py")),
        "wall_time": round(time.perf_counter() - started, 2),
        "error": error,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Mock 机制验证：V3 vs V4 门禁行为")
    parser.add_argument("--repo", required=True, help="被测仓库根目录（工作树）")
    parser.add_argument("--loop", required=True, choices=["v3", "v4"])
    parser.add_argument("--mode", default="supervised")
    parser.add_argument("--out", default="", help="结果 JSON 输出路径")
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    _boot(repo)
    os.environ.setdefault("NEXUS_API_KEY", "mock-key")

    report = {"repo": str(repo), "loop": args.loop, "scenarios": {}}
    for name, script in SCENARIOS:
        work = Path(tempfile.mkdtemp(prefix=f"mock-{args.loop}-{name}-"))
        (work / "a.py").write_text("A = 1\n", encoding="utf-8")
        (work / "b.py").write_text("B = 2\n", encoding="utf-8")
        try:
            result = _run_script(repo, args.loop, script, work, args.mode)
        except BaseException as exc:  # noqa: BLE001
            result = {"loop": args.loop, "error": f"{type(exc).__name__}: {exc}"}
        report["scenarios"][name] = result
        print(f"== {args.loop} / {name} ==")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print()

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"结果：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

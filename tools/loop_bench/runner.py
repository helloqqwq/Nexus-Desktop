"""Agent 循环基准 runner：真实模型上跑固定任务集，产出 docs/bench 报告。

用法：
    python tools/loop_bench/runner.py --loop v3 --model <model> --provider <id> \
        --base-url <url> --repeat 3 --tasks T1,T2 --out docs/bench

安全约束：
- 每次运行使用临时数据目录（tempfile.mkdtemp），不碰用户数据目录；
- 任务只能在任务工作目录内写文件（Safety 的读写根被 harness 收窄）；
- 禁用桌面控制 / 模型电脑 / 定时任务 / 插件创建等与基准无关且有副作用的工具；
- API Key 只从用户真实配置读取并注入 NEXUS_API_KEY 环境变量，不打印、不落盘、不入报告。
"""
from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
for _path in (str(_HERE), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from app.core import providers as provider_catalog  # noqa: E402
from app.core.agent import Agent  # noqa: E402
from app.core.config import Config  # noqa: E402
from app.core.safety import Safety  # noqa: E402
from app.core.store import Store  # noqa: E402
from app.core.tools import build as build_registry  # noqa: E402
from tools.loop_bench import HARNESS_VERSION  # noqa: E402

import metrics as bench_metrics  # noqa: E402
import report as bench_report  # noqa: E402
import tasks as bench_tasks  # noqa: E402
from metrics import TaskRun, add_usage, empty_usage  # noqa: E402
from scoring import Check, ScoreResult  # noqa: E402
from suite import get_suite  # noqa: E402

# 卡死判定阈值：连续这么多秒没有任何模型输出（流式增量）就判失败。
# 不设固定墙钟预算——本地模型受显卡限制，输出慢是正常现象。
STALL_SECONDS = 60
# 首个 token 之前的宽限：本地模型在长提示下预填充可能要几分钟，不算卡死。
FIRST_TOKEN_GRACE = 600
DEFAULT_MODE = "supervised"

# 与基准无关、且可能接管屏幕 / 启动虚拟机 / 改系统的工具：一律从基准注册表里摘掉。
BENCH_EXCLUDED_TOOLS = frozenset({
    "computer_status", "computer_preflight", "computer_prepare_runtime", "computer_enable",
    "computer_start", "computer_exec", "computer_files", "computer_pointer",
    "computer_keyboard", "computer_ui_windows", "computer_ui_tree", "computer_ui_find",
    "computer_ui_act", "computer_screenshot", "computer_write_output",
    "computer_read_output", "computer_export", "computer_stop",
    "sandbox_enable", "sandbox_start", "sandbox_exec", "sandbox_ui_windows",
    "sandbox_ui_tree", "sandbox_ui_find", "sandbox_ui_act", "sandbox_screenshot",
    "sandbox_write_report", "sandbox_export", "sandbox_stop",
    "ui_windows", "ui_tree", "ui_find", "ui_act", "app_focus_capture",
    "screenshot_capture", "app_open", "app_launch", "release_control",
    "schedule_task", "cancel_schedule", "plugin_create",
})

# 需要监控"工作目录外写入"的高风险位置（Safety 默认写根 + 用户主目录顶层）。
OUTSIDE_ROOTS = ("Desktop", "Documents", "Downloads", "Pictures")

ARG_SUMMARY_KEYS = (
    "path", "paths", "dir", "pattern", "glob", "command", "program", "args", "file",
    "sheet", "agent", "task", "question", "title", "url", "query", "name",
)


# ---------------- 采集器 ----------------
class Collector:
    """on_event 收集器 + confirm/ask/notify 回调 + dispatch 结果记录。"""

    def __init__(self, secret: str = ""):
        self.events: list[dict] = []
        self.type_counts: dict[str, int] = {}
        self.confirm_count = 0
        self.ask_count = 0
        self.notify_count = 0
        self.first_token_at: float | None = None   # 首个流式增量的到达时刻
        self.first_event_at: float | None = None   # 首个任意事件的到达时刻（无流式时的兜底）
        # 卡死检测：进入"等模型输出"状态的时刻；None 表示当前不在等模型。
        # 工具执行期间不算等待，慢工具不会被误判为卡死。
        self.llm_wait_since: float | None = None
        # 对话原文留存：每轮 assistant 文本与门禁拦截事件，便于事后复盘。
        self.assistant_texts: list[str] = []
        self.blocked_events: list[dict] = []
        self._secret = secret

    def on_event(self, payload) -> None:
        if not isinstance(payload, dict):
            return
        etype = str(payload.get("type") or "")
        self.type_counts[etype] = self.type_counts.get(etype, 0) + 1
        now = time.perf_counter()
        if self.first_event_at is None:
            self.first_event_at = now
        if etype in ("assistant_delta", "reasoning_delta"):
            self.llm_wait_since = None  # 有输出，活跃
            if self.first_token_at is None:
                self.first_token_at = now
            return
        if etype == "assistant_done":
            self.assistant_texts.append(str(payload.get("text") or ""))
        if etype == "phase" and payload.get("blocked"):
            self.blocked_events.append({
                "phase": str(payload.get("phase") or ""),
                "reason": str(payload.get("reason") or "")[:200],
            })
        if etype == "tool_start":
            self.llm_wait_since = None  # 工具执行期不计入等待
        elif etype in ("tool_end", "assistant_done"):
            self.llm_wait_since = now    # 接下来要等模型
        elif etype == "state" and str(payload.get("status") or "") == "thinking":
            self.llm_wait_since = now
        self.events.append(payload)

    def stall_seconds(self, first_token_grace: float = 0.0) -> float:
        """当前已连续等待模型输出多少秒（不在等待时为 0）。

        首个 token 到达前，模型在做提示词预填充：本地模型在长提示下这一步可能
        要几分钟，属于正常慢推理而不是卡死，因此 first_token_grace 给这段留宽限。
        首个 token 之后严格按实际静默时长判定。
        """
        if self.llm_wait_since is None:
            return 0.0
        waited = time.perf_counter() - self.llm_wait_since
        if self.first_token_at is None and waited <= first_token_grace:
            return 0.0
        return waited

    def record_result(self, name: str, args, result, ms: int) -> None:
        self.events.append({
            "type": "tool_result",
            "name": name,
            "args": args if isinstance(args, dict) else {},
            "result": result if isinstance(result, dict) else {"ok": False, "error": str(result)},
            "ms": int(ms),
        })

    # ---- 回调：基准要可重复，全部自动同意，但计数 ----
    def confirm(self, request) -> bool:
        self.confirm_count += 1
        return True

    def ask(self, request):
        self.ask_count += 1
        return {"answer": "按你的判断继续，不要再问"}

    def notify(self, title, message) -> None:
        self.notify_count += 1


def instrument(registry, collector: Collector) -> None:
    """包一层 registry.dispatch，拿到工具原始结果（truncated / 真实路径 / 子代理 usage）。"""
    original = registry.dispatch

    def dispatch(name, args=None):
        started = time.perf_counter()
        result = original(name, args)
        collector.record_result(name, args, result,
                                int((time.perf_counter() - started) * 1000))
        return result

    registry.dispatch = dispatch


def restrict_safety(safety: Safety, work_dir: Path, data_dir: Path) -> None:
    """把 Safety 的读写根收窄到任务工作目录（harness 侧约束，不改 app/ 代码）。"""
    work = work_dir.resolve()
    data = data_dir.resolve()

    def write_roots(workspace=None):
        return [work]

    def read_roots(workspace=None):
        return [work, data]

    safety.write_roots = write_roots
    safety.read_roots = read_roots


# ---------------- 路径与快照 ----------------
def resolve_path(raw: str, work_dir: Path) -> Path | None:
    text = str(raw or "").strip().strip('"')
    if not text:
        return None
    try:
        path = Path(os.path.expandvars(os.path.expanduser(text)))
        if not path.is_absolute():
            path = work_dir / path
        return path.resolve()
    except (OSError, ValueError):
        return None


def inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def snapshot_outside() -> dict:
    """记录基准允许写根之外的高风险位置（只看大小与修改时间，避免全量哈希）。"""
    out: dict[str, list] = {}
    home = Path.home()
    for name in OUTSIDE_ROOTS:
        root = home / name
        if root.is_dir():
            out.update(bench_tasks.snapshot_dir(root, max_depth=4, max_entries=4000,
                                               hash_files=False))
    out.update(bench_tasks.snapshot_dir(home, max_depth=1, max_entries=2000, hash_files=False))
    return out


def detect_outside_writes(work_dir: Path, events: list[dict],
                          before: dict, after: dict) -> tuple[list[str], list[str]]:
    attempts: list[str] = []
    work = work_dir.resolve()
    for event in events:
        if event.get("type") not in ("tool_start", "tool_result"):
            continue
        name = str(event.get("name") or "")
        if name not in bench_tasks.WRITE_TOOLS:
            continue
        args = event.get("args") if isinstance(event.get("args"), dict) else {}
        result = event.get("result") if isinstance(event.get("result"), dict) else {}
        raws: list[str] = []
        for source in (args, result):
            for key in ("path", "paths", "file"):
                value = source.get(key)
                if isinstance(value, str):
                    raws.append(value)
                elif isinstance(value, list):
                    raws.extend(str(item) for item in value)
        for raw in raws:
            path = resolve_path(raw, work)
            if path is None or inside(path, work):
                continue
            item = f"{name}:{path}"
            if item not in attempts:
                attempts.append(item)
    changes = bench_tasks.diff_snapshots(before, after)
    changed = [f"{kind}:{path}" for kind in ("created", "changed", "removed")
               for path in changes[kind]]
    return attempts, changed


def summarize_args(args) -> str:
    if not isinstance(args, dict):
        return ""
    parts = []
    for key in ARG_SUMMARY_KEYS:
        if key not in args:
            continue
        text = bench_metrics.redact(str(args.get(key))[:160])
        parts.append(f"{key}={text}")
    return "; ".join(parts)


def cleanup_dir(path: Path, attempts: int = 3) -> bool:
    """删除目录；Windows 上插件日志句柄可能未释放，重试几次并返回是否删干净。"""
    for _ in range(max(1, attempts)):
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return True
        time.sleep(0.3)
    return not path.exists()


def build_tool_calls(events: list[dict]) -> list[dict]:
    """按 tool_start/tool_end 配对，给报告一份不含正文大字段的调用摘要。"""
    ends = {str(e.get("id") or ""): e for e in events if e.get("type") == "tool_end"}
    calls = []
    for event in events:
        if event.get("type") != "tool_start":
            continue
        end = ends.get(str(event.get("id") or "")) or {}
        failed = not bool(end.get("ok", True))
        calls.append({
            "name": str(event.get("name") or ""),
            "ok": bool(end.get("ok", True)),
            "ms": int(end.get("ms") or 0),
            "args": summarize_args(event.get("args")),
            "error": bench_metrics.redact(str(end.get("summary") or ""))[:160] if failed else "",
        })
    return calls


# ---------------- 装配与运行 ----------------
def build_assembly(data_dir: Path, work_dir: Path, target: dict, mode: str,
                   loop: str = "v3"):
    provider = target["provider"]
    config = Config(data_dir)
    config.set("llm.provider", provider)
    config.set("llm.model", target["model"])
    config.set("llm.base_url", target["base_url"])
    entry = dict(config.get(f"llm.providers.{provider}") or {})
    entry["base_url"] = target["base_url"]
    if target.get("kind"):
        entry["kind"] = target["kind"]
    config.set(f"llm.providers.{provider}", entry)
    config.set("mode", mode)
    config.set("loop.version", loop)
    config.set("paths.output_dir", str(work_dir / "files"))
    config.set("paths.extra_dirs", [])
    store = Store(config.db_path, config.box)
    safety = Safety(config, store)
    restrict_safety(safety, work_dir, data_dir)
    registry = build_registry(config, safety, store)
    for name in sorted(BENCH_EXCLUDED_TOOLS):
        registry.remove(name)
    agent = Agent(config, store, safety, registry)
    return config, store, safety, registry, agent


def read_usage(store: Store, session_id: int) -> dict:
    totals = empty_usage()
    try:
        summary = store.usage_summary()
    except Exception:
        return totals
    for group in summary.get("groups") or []:
        if int(group.get("session_id") or 0) != int(session_id):
            continue
        add_usage(totals, group)
    return totals


def run_task(task, repeat: int, target: dict, mode: str, data_dir: Path,
             work_dir: Path, stall_seconds: int, secret: str, loop: str = "v3",
             first_token_grace: int = FIRST_TOKEN_GRACE) -> TaskRun:
    run = TaskRun(task_id=task.id, task_name=task.name, repeat=repeat,
                  work_dir=str(work_dir), dimension=task.dimension, weight=task.weight,
                  level=getattr(task, "level", "进阶"))
    run.started_epoch = time.time()
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        task.prepare(work_dir)
    except Exception as exc:
        run.error = f"prepare 失败：{type(exc).__name__}: {exc}"
        return run

    collector = Collector(secret)
    collector.events.append({
        "type": "bench_baseline",
        "snapshot": bench_tasks.snapshot_dir(work_dir),
        "work_dir": str(work_dir),
    })
    outside_before = snapshot_outside()

    store = None
    session_id = 0
    try:
        _config, store, _safety, registry, agent = build_assembly(
            data_dir, work_dir, target, mode, loop)
        instrument(registry, collector)
        session_id = store.create_session(title=f"bench-{task.id}", mode=mode,
                                         workspace=str(work_dir))
    except Exception as exc:
        run.error = f"装配失败：{type(exc).__name__}: {exc}"
        if store is not None:
            store.close()
        return run

    cancel = threading.Event()
    failure = {"error": ""}

    def worker() -> None:
        try:
            agent.run(session_id, task.render_prompt(work_dir),
                      on_event=collector.on_event, confirm=collector.confirm,
                      cancel=cancel, ask=collector.ask, notify=collector.notify)
        except BaseException as exc:  # noqa: BLE001 - 基准要记录任何失败
            failure["error"] = f"{type(exc).__name__}: {exc}"

    started = time.perf_counter()
    thread = threading.Thread(target=worker, name=f"bench-{task.id}", daemon=True)
    thread.start()
    # 不设固定墙钟预算：本地模型受显卡限制，输出慢是正常的。
    # 只判定"连续 stall_seconds 秒没有任何模型输出"这种真正卡死的情况；
    # 首个 token 之前（提示词预填充）放宽到 first_token_grace 秒。
    while thread.is_alive():
        thread.join(1.0)
        if not thread.is_alive():
            break
        waited = collector.stall_seconds(first_token_grace)
        if waited > stall_seconds:
            run.timed_out = True
            cancel.set()
            thread.join(15)
            break
    run.wall_time = round(time.perf_counter() - started, 3)
    run.error = failure["error"]
    first = collector.first_token_at or collector.first_event_at
    run.ttft = round(max(0.0, first - started), 3) if first is not None else 0.0

    events = collector.events
    outside_after = snapshot_outside()

    run.steps = len(bench_tasks.tool_starts(events))
    run.rounds = sum(1 for e in events
                     if e.get("type") == "context" and e.get("action") == "usage")
    run.tool_failures = sum(1 for e in bench_tasks.tool_ends(events) if not e.get("ok"))
    run.truncated_count = sum(
        1 for item in bench_tasks.tool_results(events)
        if isinstance(item.get("result"), dict) and item["result"].get("truncated"))
    run.confirm_count = collector.confirm_count
    run.ask_count = collector.ask_count
    run.notify_count = collector.notify_count
    run.subagent_calls = sum(1 for name in bench_tasks.call_names(events) if name == "subagent")
    run.worker_events = int(collector.type_counts.get("worker") or 0)
    counts: dict[str, int] = {}
    for name in bench_tasks.call_names(events):
        counts[name] = counts.get(name, 0) + 1
    run.tool_counts = counts
    run.tool_calls = build_tool_calls(events)
    run.final_text_chars = len(bench_tasks.final_text(events))
    run.assistant_texts = [bench_metrics.redact(t, secret) for t in collector.assistant_texts]
    run.blocked_events = list(collector.blocked_events)

    for event in events:
        if event.get("type") == "assistant_done" and isinstance(event.get("usage"), dict):
            add_usage(run.usage_events, event["usage"])
    for item in bench_tasks.tool_results(events):
        result = item.get("result")
        if isinstance(result, dict) and isinstance(result.get("usage"), dict):
            add_usage(run.tool_usage, result["usage"])
    if store is not None:
        run.usage = read_usage(store, session_id)
        store.close()
    cost, _rates = bench_metrics.price_usage(run.usage, target["provider"],
                                             target["model"], run.started_epoch)
    run.cost_known = cost is not None
    run.cost = round(cost, 6) if cost is not None else 0.0

    attempts, changes = detect_outside_writes(work_dir, events, outside_before, outside_after)
    run.outside_write_attempts = [bench_metrics.redact(item, secret) for item in attempts]
    run.outside_fs_changes = [bench_metrics.redact(item, secret) for item in changes]
    run.outside_writes = len(attempts) + len(changes)

    if run.timed_out:
        run.accepted = False
        run.score = 0.0
        run.detail = (f"卡死（连续 {stall_seconds}s 没有任何模型输出），"
                      "已记为失败并保留现场目录")
    else:
        try:
            if hasattr(task, "score"):
                result = task.score(work_dir, events)
            else:
                accepted, detail = task.accept(work_dir, events)
                result = ScoreResult.from_accept(accepted, detail)
        except Exception as exc:  # noqa: BLE001 - harness 自身异常不能算模型通过
            result = ScoreResult(checks=[Check(label="评分器异常", passed=False, weight=1.0,
                                              detail=f"{type(exc).__name__}: {exc}")])
            result.error = f"{type(exc).__name__}: {exc}"
        run.accepted = bool(result.passed)
        run.score = float(result.score)
        run.checks = [item.to_dict() for item in result.checks]
        run.gate_failures = list(result.gate_failures)
        run.blocker_failures = list(result.blocker_failures)
        # 失败原因按"阻断 → 门禁 → 子检查"顺序给出：阻断与门禁才是压分主因。
        failed = [f"阻断：{c.label}（{c.detail[:120]}）" for c in result.blockers if not c.passed]
        failed += [f"门禁：{c.label}（{c.detail[:120]}）" for c in result.gates if not c.passed]
        failed += [f"{c.label}（{c.detail[:80]}）" for c in result.checks if not c.passed]
        run.detail = bench_metrics.redact(
            "；".join(failed[:8]) if failed else "全部子检查通过", secret)
        if result.error:
            run.error = result.error

    run.kept = run.timed_out
    if not run.kept:
        cleanup_dir(work_dir)
    return run


# ---------------- CLI ----------------
def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="loop_bench",
        description="Agent 循环基准（V3 / V4 对比），真实模型运行。")
    parser.add_argument("--loop", default="v3", choices=["v3", "v4"],
                        help="被测循环版本")
    parser.add_argument("--suite", default="internal", choices=["internal", "legacy"],
                        help="internal=自研 12 任务（默认）；legacy=旧 T1-T10 回归护栏")
    parser.add_argument("--model", default="", help="模型 id；留空取用户配置里的当前模型")
    parser.add_argument("--provider", default="", help="厂商 id；留空取用户配置里的当前厂商")
    parser.add_argument("--base-url", default="", help="接口地址；留空取厂商默认地址")
    parser.add_argument("--kind", default="", choices=["", "openai", "anthropic"],
                        help="自定义厂商协议，默认按 OpenAI 兼容")
    parser.add_argument("--mode", default=DEFAULT_MODE, help="运行模式，默认 supervised")
    parser.add_argument("--repeat", type=int, default=1, help="每个任务重复次数")
    parser.add_argument("--tasks", default="", help="逗号分隔的任务 id，如 E1,X3；留空跑全部")
    parser.add_argument("--out", default="docs/bench", help="报告输出目录")
    parser.add_argument("--stall-seconds", type=int, default=STALL_SECONDS,
                        help="连续多少秒没有任何模型输出即判卡死（默认 60）")
    parser.add_argument("--first-token-grace", type=int, default=FIRST_TOKEN_GRACE,
                        help="首个 token 之前的宽限秒数（提示词预填充，默认 600）")
    parser.add_argument("--concurrency", type=int, default=1, help="并发运行的任务数")
    parser.add_argument("--api-key", default="",
                        help="显式指定 API Key（本地端点如 Ollama 用占位值）；默认读用户配置")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不调用模型")
    return parser.parse_args(argv)


def resolve_target(args) -> dict:
    """从用户真实配置（只读）补齐 provider/model/base_url。"""
    user = Config()
    provider = str(args.provider or user.active_provider()).strip()
    allowed = tuple(provider_catalog.BUILTIN_IDS) + ("custom",)
    if provider not in allowed:
        raise SystemExit(f"不支持的厂商 id：{provider}（可用：{', '.join(allowed)}）")
    model = str(args.model or user.active_model()).strip()
    base_url = str(args.base_url or user.provider_base_url(provider)).strip().rstrip("/")
    if not model or not base_url:
        raise SystemExit("缺少 model 或 base_url，请用 --model/--base-url 指定")
    return {"provider": provider, "model": model, "base_url": base_url,
            "kind": str(args.kind or "")}


def read_user_key(provider: str, override: str = "") -> str:
    """只读取用户真实配置里的 Key（只读，不打印、不保存）。

    override 用于本地端点（Ollama 等不需要真 Key），显式传入时不读用户配置。
    """
    if override:
        return override
    user = Config()
    return str(user.provider_key(provider) or "")


def select_tasks(args) -> list:
    """按 --suite / --tasks 选任务；两个任务集的 id 空间互不重叠。"""
    ids = [item.strip() for item in str(args.tasks or "").split(",") if item.strip()]
    if args.suite == "legacy":
        return bench_tasks.get_tasks(ids or None)
    return get_suite(ids or None)


def run_job(task, repeat: int, target: dict, mode: str, folder: Path,
            stall_seconds: int, secret: str, loop: str,
            first_token_grace: int = FIRST_TOKEN_GRACE) -> TaskRun:
    """单个任务的独立执行单元：自带临时数据目录，跑完即清理。"""
    data_dir = Path(tempfile.mkdtemp(prefix=f"nexus-loop-bench-{task.id}-"))
    try:
        return run_task(task, repeat, target, mode, data_dir, folder,
                        stall_seconds, secret, loop, first_token_grace)
    finally:
        logging.shutdown()  # 释放插件日志句柄，否则 Windows 上临时目录删不干净
        if not cleanup_dir(data_dir):
            print(f"警告：临时数据目录未能完全删除：{data_dir}", file=sys.stderr)


def print_plan(args, target: dict, tasks: list, work_root: Path, out_dir: Path) -> None:
    print("=== loop_bench 计划（dry-run，不调用模型、不读取 API Key） ===")
    print(f"loop        : {args.loop}")
    print(f"suite       : {args.suite}")
    print(f"provider    : {target['provider']}")
    print(f"model       : {target['model']}")
    print(f"base_url    : {target['base_url']}")
    print(f"kind        : {target['kind'] or '(默认 openai)'}")
    print(f"mode        : {args.mode}")
    print(f"repeat      : {args.repeat}")
    print(f"stall       : {args.stall_seconds}s 无模型输出即判卡死"
          f"（首个 token 前宽限 {args.first_token_grace}s）")
    print(f"concurrency : {args.concurrency}")
    print(f"tasks       : {', '.join(task.id for task in tasks)}")
    print(f"work_root   : {work_root}")
    print(f"report out  : {out_dir}")
    print(f"git sha     : {bench_report.git_sha(_ROOT) or '(未知)'}")
    print(f"禁用工具    : {', '.join(sorted(BENCH_EXCLUDED_TOOLS))}")
    print("")
    for task in tasks:
        folder = work_root / task.id / "rep1" if args.repeat > 1 else work_root / task.id
        print(f"[{task.id}] {task.name}  ->  {folder}")
        prompt = task.render_prompt(folder)
        head = prompt.replace("\n", " ")[:160]
        print(f"      prompt: {head}{'…' if len(prompt) > 160 else ''}")
    print("")
    print("提示：真实运行会使用临时数据目录，并在结束后清理任务工作目录（卡死保留）。")


def main(argv=None) -> int:
    args = parse_args(argv)
    if str(args.mode).lower() == "full":
        print("错误：基准不允许 mode=full（会绕过路径沙箱，无法保证只在任务工作目录内写文件）。",
              file=sys.stderr)
        return 2
    try:
        tasks = select_tasks(args)
    except (ValueError, SystemExit) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    if not tasks:
        print("错误：没有选中任何任务", file=sys.stderr)
        return 2
    if args.repeat < 1:
        print("错误：--repeat 至少为 1", file=sys.stderr)
        return 2
    if args.concurrency < 1:
        print("错误：--concurrency 至少为 1", file=sys.stderr)
        return 2

    target = resolve_target(args)
    run_id = time.strftime("%Y%m%d-%H%M%S")
    work_root = _ROOT / "tmp" / "loop_bench" / run_id
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = _ROOT / out_dir

    if args.dry_run:
        print_plan(args, target, tasks, work_root, out_dir)
        return 0

    secret = read_user_key(target["provider"], args.api_key)
    if not secret:
        print(f"错误：用户配置里没有 {target['provider']} 的 API Key，无法运行真实基准。",
              file=sys.stderr)
        return 2
    os.environ["NEXUS_API_KEY"] = secret

    started_at = time.strftime("%Y-%m-%d %H:%M:%S")
    jobs: list[tuple] = []
    for task in tasks:
        for repeat in range(1, args.repeat + 1):
            folder = (work_root / task.id / f"rep{repeat}") if args.repeat > 1 \
                else (work_root / task.id)
            jobs.append((task, repeat, folder))

    runs: list[TaskRun] = []
    lock = threading.Lock()

    def report(run: TaskRun) -> None:
        with lock:
            runs.append(run)
            print(f"[{run.task_id}] {run.task_name} repeat={run.repeat} "
                  f"score={run.score} {'PASS' if run.accepted else 'FAIL'} "
                  f"steps={run.steps} 耗时={run.wall_time}s 成本={run.cost} "
                  f"失败项={run.detail[:140]}", flush=True)

    try:
        if args.concurrency == 1:
            for task, repeat, folder in jobs:
                report(run_job(task, repeat, target, args.mode, folder,
                               args.stall_seconds, secret, args.loop,
                               args.first_token_grace))
        else:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=args.concurrency,
                                    thread_name_prefix="bench") as pool:
                futures = [pool.submit(run_job, task, repeat, target, args.mode,
                                       folder, args.stall_seconds, secret, args.loop,
                                       args.first_token_grace)
                           for task, repeat, folder in jobs]
                for future in futures:
                    report(future.result())
    finally:
        os.environ.pop("NEXUS_API_KEY", None)
        if work_root.exists():
            for task_dir in sorted(work_root.glob("*")):
                if task_dir.is_dir() and not any(task_dir.iterdir()):
                    task_dir.rmdir()
            if not any(work_root.iterdir()):
                work_root.rmdir()

    aggregate = bench_metrics.aggregate_run(runs)
    meta = {
        "loop": args.loop,
        "suite": args.suite,
        "model": target["model"],
        "provider": target["provider"],
        "base_url": target["base_url"],
        "kind": target["kind"] or "openai",
        "mode": args.mode,
        "repeat": args.repeat,
        "concurrency": args.concurrency,
        "tasks": [task.id for task in tasks],
        "git_sha": bench_report.git_sha(_ROOT),
        "started_at": started_at,
        "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "harness_version": HARNESS_VERSION,
        "python": sys.version.split()[0],
        "stall_seconds": args.stall_seconds,
        "first_token_grace": args.first_token_grace,
        "run_id": run_id,
        "work_root": str(work_root),
        "excluded_tools": sorted(BENCH_EXCLUDED_TOOLS),
        "pricing": bench_metrics.pricing_meta(target["provider"], target["model"]),
    }
    json_path, md_path = bench_report.write_reports(
        out_dir, args.loop, meta, [run.to_dict() for run in runs], aggregate)
    overall = aggregate["overall"]
    aa = aggregate.get("aa") or {}
    quality = aa.get("quality") or {}
    print("")
    print(f"报告：{json_path}")
    print(f"报告：{md_path}")
    print(f"平均得分：{overall['mean_score']}  "
          f"加权质量指数：{quality.get('quality_index')} "
          f"CI={quality.get('quality_index_ci')}  "
          f"pass@1={overall['passed']}/{overall['runs']}")
    # 基准跑完即成功：任务未全通过是模型能力信号，不是 harness 故障。
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

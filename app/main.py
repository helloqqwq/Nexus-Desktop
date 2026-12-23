"""Nexus 启动器：图形界面默认，--selftest 自检。"""
from __future__ import annotations

import argparse
import ctypes
import json
import logging
import os
import sys
import threading
import time
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 第三方插件子进程：不初始化 GUI / 配置 / 数据库，直接进入工作进程。
if "--plugin-host" in sys.argv:
    _idx = sys.argv.index("--plugin-host")
    from app.core.plugins.worker import main as _plugin_host_main

    raise SystemExit(_plugin_host_main(sys.argv[_idx + 1:]))

# 沙箱客户机代理必须在 Config / Store / 单实例锁之前进入，绝不读取宿主数据目录。
if "--sandbox-agent" in sys.argv:
    _idx = sys.argv.index("--sandbox-agent")
    from app.core.sandbox_agent import main as _sandbox_agent_main

    raise SystemExit(_sandbox_agent_main(sys.argv[_idx + 1:]))

from app import __version__
from app.core import diag
from app.core.agent import Agent, offline_answer
from app.core.config import Config, ConfigError
from app.core.safety import Safety
from app.core.store import Store
from app.core.tools import build as build_registry

log = logging.getLogger("nexus")


def setup_logging(config: Config) -> None:
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    try:
        handler = RotatingFileHandler(config.log_dir / "nexus.log", maxBytes=1024 * 1024,
                                      backupCount=3, encoding="utf-8")
        handler.setFormatter(fmt)
        log.addHandler(handler)
    except OSError:
        pass
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(fmt)
    log.addHandler(console)


_SINGLE_INSTANCE_NAME = "Local\\Nexus.Desktop.SingleInstance"
# 进程存活期间必须一直持有，否则互斥体会被立刻释放，单实例失效。
_instance_mutex_handle = None


def single_instance() -> bool:
    """尝试获取单实例锁；返回 True 表示已有实例在运行。"""
    global _instance_mutex_handle
    if sys.platform != "win32":
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.SetLastError(0)
        handle = kernel32.CreateMutexW(None, False, _SINGLE_INSTANCE_NAME)
        if not handle:
            return False
        if kernel32.GetLastError() == 183:
            # 已存在：探测用的句柄用完即关，不能影响旧实例持有的锁。
            kernel32.CloseHandle(handle)
            return True
        _instance_mutex_handle = handle
        return False
    except OSError:
        return False


def instance_running() -> bool:
    """只探测是否有实例活着，不占锁。"""
    if sys.platform != "win32":
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.SetLastError(0)
        handle = kernel32.CreateMutexW(None, False, _SINGLE_INSTANCE_NAME)
        if not handle:
            return False
        try:
            return kernel32.GetLastError() == 183
        finally:
            kernel32.CloseHandle(handle)
    except OSError:
        return False


def focus_existing_window() -> bool:
    """把已运行实例的主窗口带到前台；窗口不存在（正在退出）返回 False。"""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        target = 0
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def collect(hwnd, _param):
            nonlocal target
            length = int(user32.GetWindowTextLengthW(hwnd))
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value != "Nexus":
                return True
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            # 系统的标签页代理窗口会复制应用标题，必须跳过
            if cls.value == "Windows.Internal.Shell.TabProxyWindow":
                return True
            target = int(hwnd or 0)
            return False

        user32.EnumWindows(callback_type(collect), 0)
        if not target:
            return False
        user32.ShowWindow(target, 9)  # SW_RESTORE
        user32.SetForegroundWindow(target)
        return True
    except OSError:
        return False


def mini_pdf_bytes(text: str) -> bytes:
    """生成一页最小 PDF（Helvetica 文本），供自检读取，不依赖第三方 PDF 写入库。"""
    content = f"BT /F1 16 Tf 20 80 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 120] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode("latin-1") + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("latin-1")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode("latin-1")
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode("latin-1")
    return bytes(out)


def selftest(config: Config, store: Store, safety: Safety, registry) -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, fn):
        started = time.perf_counter()
        try:
            detail = fn() or ""
            results.append((name, True, str(detail)[:200]))
            print(f"PASS  {name}  {detail}  ({(time.perf_counter() - started) * 1000:.0f}ms)")
        except Exception as e:
            results.append((name, False, f"{type(e).__name__}: {e}"))
            print(f"FAIL  {name}  {type(e).__name__}: {e}")
            import sys as _sys
            import traceback
            traceback.print_exc(file=_sys.stdout)

    old_key = config.api_key

    def dpapi():
        config.set_api_key("selftest-key-dpapi")
        got = config.api_key
        assert got == "selftest-key-dpapi", "DPAPI 回读不一致"
        return "加密/解密一致"

    def db():
        sid = store.create_session("自检会话", "supervised")
        store.add_message(sid, "user", "ping")
        rows = store.messages(sid)
        assert rows and rows[-1]["content"] == "ping"
        store.delete_session(sid)
        return f"会话读写正常（{len(rows)} 条）"

    def provider_config():
        import shutil as _shutil

        from app.core import providers as _providers
        from app.core.config import Config as _Config

        tmp = config.output_dir / "_selftest_providers"
        _shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            cfg2 = _Config(tmp)
            items = _providers.catalog()
            assert len(items) == 11, f"厂商数量：{len(items)}"
            assert len({i["id"] for i in items}) == 11, "厂商 id 重复"
            assert all(i.get("models") for i in items if i["id"] != "custom"), "内置厂商缺少模型"
            ark_models = [m["id"] for m in (_providers.get("ark") or {}).get("models") or []]
            assert "deepseek-v4-1-flash-261017" in ark_models, "方舟缺少 1017 快照"
            baseten_models = [m["id"] for m in (_providers.get("baseten") or {}).get("models") or []]
            assert "deepseek-ai/DeepSeek-V4.1-Flash-1017" in baseten_models, "Baseten 缺少 1017 快照"
            cfg2.set_provider_key("kimi", "selftest-key-kimi")
            cfg2.save_provider("kimi", {"models": ["kimi-k3.1-pro"]})
            assert cfg2.provider_has_key("kimi")
            assert not cfg2.provider_has_key("qwen"), "Key 串到其他厂商"
            assert cfg2.api_key == "", "默认厂商不应拿到 Kimi 的 Key"
            cfg2.set_active("kimi", "kimi-k3.1-pro")
            assert cfg2.active_provider() == "kimi"
            assert cfg2.api_key == "selftest-key-kimi"
            cfg2.save_provider("custom", {
                "name": "本地网关", "kind": "anthropic",
                "base_url": "https://example.com/v1", "models": ["my-model"],
            })
            cfg2.set_provider_key("custom", "selftest-key-custom")
            cfg2.set_active("custom", "my-model")
            assert cfg2.provider_kind() == "anthropic"
            assert cfg2.provider_base_url() == "https://example.com/v1"
            assert cfg2.provider_name() == "本地网关"
            cfg2.set("llm.model", "my-legacy-model")
            cfg2.save()
            cfg3 = _Config(tmp)
            assert cfg3.active_model() == "my-legacy-model", cfg3.active_model()
            assert "my-legacy-model" in cfg3.provider_models(), cfg3.provider_models()
            dumped = cfg2.as_dict()
            assert "key" not in dumped["llm"]["providers"]["kimi"], "前端仍能拿到 Key"
            return "11 家目录（含 1017 快照）、多 Key 隔离与自定义协议正常"
        finally:
            _shutil.rmtree(tmp, ignore_errors=True)

    def update_manifest():
        import tempfile as _tempfile

        from app.core.config import Config as _Config
        from app.core.updater import Updater, manifest_update, manifest_url

        base = "https://example.com"
        assert manifest_url(base) == "https://example.com/update.json"
        assert manifest_url(base + "/update.json") == "https://example.com/update.json"
        newer = manifest_update({
            "version": "0.2.0",
            "notes": "自检",
            "simulate": True,
            "installer": {
                "name": "Nexus-Setup-0.2.0.exe",
                "url": "Nexus-Setup-0.2.0.exe",
                "size": 10,
                "sha256": "A" * 64,
            },
        }, base, "0.1.0")
        assert newer["has_update"] and newer["latest"] == "0.2.0", newer
        assert newer["asset_url"] == "https://example.com/Nexus-Setup-0.2.0.exe"
        assert newer["digest"] == "sha256:" + "a" * 64
        assert newer["simulate"] is True
        assert not manifest_update({"version": "0.1.0"}, base, "0.1.0")["has_update"]
        missing = manifest_update({"version": "0.3.0"}, base, "0.1.0")
        assert not missing["ok"], "缺少安装包时应报错"
        insecure = manifest_update({
            "version": "0.3.0",
            "installer": {"name": "a.exe", "url": "http://example.com/a.exe"},
        }, base, "0.1.0")
        assert not insecure["ok"], "非 https 下载地址应拒绝"

        tmp = _tempfile.mkdtemp(prefix="nexus-upd-selftest-")
        try:
            cfg2 = _Config(tmp)
            cfg2.set("update.base_url", "")
            cfg2.set("update.repo", "")
            assert Updater(cfg2).enabled() is False
            cfg2.set("update.base_url", base)
            assert Updater(cfg2).enabled() is True
            cfg2.set("update.base_url", "")
            cfg2.set("update.repo", "owner/repo")
            assert Updater(cfg2).enabled() is True
        finally:
            import shutil as _shutil
            _shutil.rmtree(tmp, ignore_errors=True)
        # 更新脚本必须区分 zip / 安装包，绿色版用安装包原地升级，
        # 并按 version.txt 轮询安装完成后再重启（NSIS -Wait 会提前返回）。
        script = Updater._script()
        assert "$Kind -eq 'zip'" in script, "更新脚本未区分 zip 包"
        assert "/D=$AppDir" in script, "更新脚本缺少绿色版原地升级参数"
        assert "version.txt" in script, "更新脚本未轮询安装完成"
        return "清单解析、版本比较、更新源优先级与安装脚本正常"

    def crypto():
        box = config.box
        token = box.encrypt_text("加密自检-Nexus")
        assert token.startswith("enc:v1:")
        assert box.decrypt_text(token) == "加密自检-Nexus"
        raw_cfg = config.path.read_bytes()
        assert raw_cfg.startswith(b"NXCFG1"), "配置文件未加密"
        assert "加密自检".encode("utf-8") not in raw_cfg
        assert not (config.dir / "config.json").exists(), "明文 config.json 仍然存在"
        sid = store.create_session("加密自检会话", "supervised")
        store.add_message(sid, "user", "明文不应出现")
        row = store._conn.execute(
            "SELECT title FROM sessions WHERE id=?", (sid,)).fetchone()
        assert row and str(row["title"]).startswith("enc:v1:"), "会话标题未加密"
        row = store._conn.execute(
            "SELECT content FROM messages WHERE session_id=?", (sid,)).fetchone()
        assert row and str(row["content"]).startswith("enc:v1:"), "消息正文未加密"
        store.delete_session(sid)
        return "配置与历史字段均已加密"

    def fs():
        base = config.output_dir / "_selftest"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "hello.txt"
        w = registry.dispatch("fs_write", {"path": str(target), "content": "第一行\n第二行\n"})
        assert w.get("ok"), w.get("error")
        r = registry.dispatch("fs_read", {"path": str(target)})
        assert "第二行" in r.get("content", ""), r.get("error")
        e = registry.dispatch("fs_edit", {"path": str(target), "old": "第二行", "new": "改过的行"})
        assert e.get("ok"), e.get("error")
        r2 = registry.dispatch("fs_read", {"path": str(target)})
        assert "改过的行" in r2.get("content", "")
        target.unlink(missing_ok=True)
        base.rmdir()
        return "写入/读取/编辑正常"

    def sysinfo():
        res = registry.dispatch("sys_info", {})
        assert res.get("ok"), res.get("error")
        return (res.get("output") or "").splitlines()[0]

    def procs():
        res = registry.dispatch("proc_list", {"limit": 3})
        assert res.get("ok"), res.get("error")
        return f"{len(res.get('items') or [])} 个进程"

    def ping():
        res = diag.net_ping("127.0.0.1", 1)
        assert res.get("ok"), res.get("error")
        assert res.get("received", 0) >= 1, res
        return "127.0.0.1 可达（收包统计一致）"

    def offline():
        answer = offline_answer("我上不了网", registry)
        assert len(answer) > 30
        return answer.splitlines()[0]

    def schemas():
        items = registry.schemas()
        assert len(items) >= 10, f"工具数量不足：{len(items)}"
        return f"{len(items)} 个工具"

    def ui_windows():
        res = registry.dispatch("ui_windows", {})
        assert res.get("ok"), res.get("error")
        items = res.get("items") or []
        assert items, "没有找到可见窗口（请在已登录的桌面会话中运行）"
        return f"{len(items)} 个可见窗口"

    def ui_tree():
        found = registry.dispatch("ui_windows", {})
        candidates = [i for i in (found.get("items") or []) if not i.get("blocked")]
        assert candidates, "没有可读取的普通窗口"
        last = ""
        for target in candidates[:4]:
            res = registry.dispatch("ui_tree", {
                "hwnd": target["hwnd"], "depth": 1, "max_nodes": 24,
            })
            if res.get("ok") and res.get("count"):
                mapped = registry.dispatch("ui_map", {
                    "hwnd": target["hwnd"], "depth": 6, "max_nodes": 500,
                })
                assert mapped.get("ok") and mapped.get("output"), mapped
                return (f"{target['title'][:16]}：{res['count']} 个元素"
                        f"，深映射 {mapped.get('controls')} 个控件")
            last = res.get("error") or "没有子元素"
        raise AssertionError(f"UI 树读取失败：{last}")

    def doc_file():
        base = config.output_dir / "_selftest"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "note.md"
        try:
            content = "# Nexus 自检\n\n- 第一项\n- 第二项\n"
            res = registry.dispatch("fs_write", {"path": str(target), "content": content})
            assert res.get("ok"), res.get("error")
            text = target.read_text(encoding="utf-8")
            assert "# Nexus 自检" in text and "第二项" in text
            return "Markdown 文档写入/回读正常"
        finally:
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def office_files():
        base = config.output_dir / "_selftest"
        base.mkdir(parents=True, exist_ok=True)
        docx = base / "office.docx"
        xlsx = base / "office.xlsx"
        deck = base / "office.pptx"
        page = base / "deck.html"
        pdf = base / "office.pdf"
        try:
            res = registry.dispatch("docx_write", {
                "path": str(docx),
                "blocks": [{"type": "heading", "level": 1, "text": "自检标题"},
                           {"type": "paragraph", "text": "原始正文"}],
            })
            assert res.get("ok"), res.get("error")
            res = registry.dispatch("office_edit", {
                "path": str(docx), "ops": [{"kind": "docx_text", "index": 1, "text": "修改后的正文"}],
            })
            assert res.get("ok") and res.get("updated") == 1, res
            res = registry.dispatch("office_read", {"path": str(docx)})
            assert "修改后的正文" in res.get("content", ""), res

            res = registry.dispatch("xlsx_write", {
                "path": str(xlsx),
                "sheets": [{"name": "数据", "rows": [["名称", "数量"], ["苹果", 1]]}],
            })
            assert res.get("ok"), res.get("error")
            res = registry.dispatch("office_edit", {
                "path": str(xlsx),
                "ops": [{"kind": "xlsx_cell", "sheet": "数据", "cell": "B2", "value": "42"}],
            })
            assert res.get("ok") and res.get("updated") == 1, res
            res = registry.dispatch("office_read", {"path": str(xlsx)})
            rows = res["sheets"][0]["rows"]
            assert rows[1][1] == "42", rows

            from app.core.office import xlsx_doc as _xlsx
            added = _xlsx.add_sheet(xlsx, "测试表")
            assert added.get("ok"), added
            res = registry.dispatch("office_read", {"path": str(xlsx)})
            assert any(s["name"] == "测试表" for s in res["sheets"]), res["sheets"]

            res = registry.dispatch("pptx_write", {
                "path": str(deck),
                "slides": [{"layout": "cover", "title": "自检演示", "subtitle": "HTML 转 PPT"},
                           {"title": "第二页", "bullets": ["要点一"]}],
            })
            assert res.get("ok"), res.get("error")
            res = registry.dispatch("office_edit", {
                "path": str(deck),
                "ops": [{"kind": "pptx_append", "slides": [{"title": "追加页", "bullets": ["追加要点"]}]}],
            })
            assert res.get("ok") and res.get("appended") == 1, res
            res = registry.dispatch("office_read", {"path": str(deck)})
            assert res.get("slides") == 3, res
            assert "自检演示" in res["content"][0]["text"], res["content"][0]

            page.write_text(
                '<!DOCTYPE html><html><head><meta charset="utf-8"><title>HTML 演示</title>'
                '<style>.slide{background:#0f172a;color:#fff}</style></head><body>'
                '<section class="slide cover"><h1>HTML 演示</h1><p class="subtitle">两页</p></section>'
                '<section class="slide"><h2>要点</h2><ul><li>原生文本</li><li>可继续编辑</li></ul></section>'
                "</body></html>", encoding="utf-8")
            res = registry.dispatch("html_to_pptx", {"html_path": str(page), "path": str(deck)})
            if not res.get("ok"):
                raise AssertionError(res.get("error"))
            res = registry.dispatch("office_read", {"path": str(deck)})
            assert res.get("slides") == 2, res
            assert "原生文本" in res["content"][1]["text"], res["content"][1]

            from app.core.office import pdf_doc as _pdf_doc

            pdf.write_bytes(mini_pdf_bytes("Nexus PDF selftest"))
            res = registry.dispatch("office_read", {"path": str(pdf)})
            assert "Nexus PDF selftest" in res["content"][0]["text"], res
            meta = _pdf_doc.info(pdf)
            assert meta["pages"] == 1 and meta["width"] > 0, meta
            rendered = _pdf_doc.render_page(pdf, 0, 1.2)
            assert rendered.get("ok") and rendered["data_url"].startswith("data:image/png;base64,"), rendered
            return "Word/Excel/PPT 生成读取编辑、HTML 转 PPT、PDF 读取正常"
        finally:
            for item in (docx, xlsx, deck, page, pdf):
                item.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def html_file():
        base = config.output_dir / "_selftest"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "page.html"
        try:
            html = (
                '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
                "<title>Nexus 自检</title><style>body{font-family:sans-serif}</style></head>"
                "<body><h1>Nexus 自检</h1><script>document.body.dataset.ok='1'</script></body></html>"
            )
            res = registry.dispatch("fs_write", {"path": str(target), "content": html})
            assert res.get("ok"), res.get("error")
            text = target.read_text(encoding="utf-8")
            assert "<style>" in text and "<script>" in text, "CSS/JS 未内联"
            assert "http://" not in text and "https://" not in text, "引用了外部资源"
            return "单文件 HTML 内联且无外部依赖"
        finally:
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def risky_tools_removed():
        assert registry.get("net_fix") is None, "net_fix 仍在工具注册表中"
        assert not hasattr(diag, "run_fix"), "diag.run_fix 仍存在"
        assert registry.get("ui_act").needs_confirm, "ui_act 未要求确认"
        return "net_fix 已移除；UI 操作仍需确认"

    def history():
        sid = store.create_session("自检历史", "supervised")
        try:
            store.add_message(sid, "user", "history-check")
            store.add_tool_run(sid, "sys_info", {}, True, "ok", 12)
            store.add_file(sid, str(config.output_dir / "check.txt"), "check.txt", 3)
            sessions = store.list_sessions(50)
            assert any(s["id"] == sid for s in sessions), "会话列表缺少自检记录"
            assert any(f["session_id"] == sid for f in store.list_files(50)), "文件记录缺失"
            assert any(t["session_id"] == sid for t in store.list_tool_runs(50)), "工具记录缺失"
        finally:
            store.delete_session(sid)
        return "会话/文件/工具记录均可查询"

    def region_math():
        from app.core.region import normalize_region

        bounds = {"left": -1920, "top": 0, "width": 3840, "height": 1080}
        clamped = normalize_region(
            {"left": -2200, "top": -40, "right": 100, "bottom": 200}, bounds
        )
        assert clamped and clamped["left"] == -1920 and clamped["top"] == 0
        assert clamped["width"] == 2020 and clamped["height"] == 200
        flipped = normalize_region(
            {"left": 100, "top": 100, "right": 50, "bottom": 40}, bounds
        )
        assert flipped and flipped["width"] == 50 and flipped["height"] == 60
        assert normalize_region({"left": 10, "top": 10, "right": 12, "bottom": 12},
                                bounds) is None
        return "多屏裁剪/反向拖拽/最小尺寸正常"

    def confirm_guard():
        from app.core.agent import Agent

        old_mode = config.get("mode")
        sid = store.create_session("确认拦截", "supervised")
        try:
            config.set("mode", "supervised")
            agent = Agent(config, store, safety, registry)
            events = []
            msg = agent._exec_tool(
                sid,
                {"id": "call_confirm",
                 "function": {"name": "shell_run",
                              "arguments": '{"program":"ping","args":["-n","1","127.0.0.1"]}'}},
                events.append,
                lambda _req: False,
                None,
            )
            assert any(e.get("type") == "confirm_request" for e in events), "没有发出确认请求"
            assert not any(e.get("type") == "tool_end" and e.get("ok") for e in events)
            assert "取消" in msg.get("content", ""), "取消结果未回传给模型"
            return "取消确认后命令不会执行"
        finally:
            config.set("mode", old_mode or "supervised")
            store.delete_session(sid)

    def agent_chain():
        """用桩模型跑完整 Agent → 工具 → 文件链路，验证文档与单文件 HTML 生成。"""
        from app.core import llm as llm_mod
        from app.core.agent import Agent

        base = config.output_dir / "_selftest_agent"
        base.mkdir(parents=True, exist_ok=True)
        md = base / "report.md"
        html = base / "page.html"
        md_text = "# 验收报告\n\n- 文档生成链路正常\n- 内容可回读\n"
        html_text = (
            '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
            "<title>验收页</title><style>body{margin:0;font-family:sans-serif}</style></head>"
            "<body><h1>验收页</h1><script>document.title='ok'</script></body></html>"
        )
        sid = store.create_session("生成链路验收", "supervised")
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")

        def fake_chat(self, messages, tools=None, cancel=None, on_delta=None,
                      on_reasoning=None, on_retry=None):
            # 门禁可能追加多轮提醒，用产物是否已落盘判断收尾，避免重复写入。
            if md.exists() and html.exists():
                return {"text": "两份文件已生成", "tool_calls": []}
            return {"text": "", "tool_calls": [
                {"id": "call_md", "function": {
                    "name": "fs_write",
                    "arguments": json.dumps({"path": str(md), "content": md_text},
                                            ensure_ascii=False)}},
                {"id": "call_html", "function": {
                    "name": "fs_write",
                    "arguments": json.dumps({"path": str(html), "content": html_text},
                                            ensure_ascii=False)}},
            ]}

        llm_mod.LLMClient.chat = fake_chat
        try:
            events = []
            Agent(config, store, safety, registry).run(sid, "生成验收文档和网页",
                                                       on_event=events.append)
            assert md.exists() and html.exists(), "文件未生成"
            assert "# 验收报告" in md.read_text(encoding="utf-8")
            page = html.read_text(encoding="utf-8")
            assert "<style>" in page and "<script>" in page
            assert "http://" not in page and "https://" not in page
            done = [e for e in events if e.get("type") == "tool_end" and e.get("ok")]
            assert len(done) == 2, f"工具完成事件数量异常：{len(done)}"
            assert any(f["session_id"] == sid for f in store.list_files(50)), "文件未入库"
            return "桩模型下文档/HTML 生成与入库正常"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            store.delete_session(sid)
            md.unlink(missing_ok=True)
            html.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def agent_loop_stop():
        """桩模型连续发起同一个只读调用，验证提醒、去重且不被提前终止。"""
        from app.core import llm as llm_mod
        from app.core.agent import Agent

        base = config.output_dir / "_selftest_loop"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "loop.txt"
        target.write_text("loop guard selftest\n", encoding="utf-8")
        sid = store.create_session("循环守卫验收", "full")
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        seen = {"tool_rounds": 0, "final_tools": None, "dedup": False}
        hooks: list[dict] = []

        class FakePlugins:
            def ensure_ready(self):
                return None

            def prompts(self):
                return []

            def skills(self):
                return []

            def hook(self, event, payload=None):
                if event == "assistant_done":
                    hooks.append(dict(payload or {}))
                return None

        old_plugins = getattr(registry, "plugins", None)
        registry.plugins = FakePlugins()

        def fake_chat(self, messages, tools=None, cancel=None, on_delta=None,
                      on_reasoning=None, on_retry=None):
            if not tools:
                seen["final_tools"] = tools
                return {"text": "已停止重复读取，测试结束。", "tool_calls": [],
                        "usage": {"input": 80, "output": 3, "cache_read": 4,
                                  "cache_write": 0, "total": 87}}
            seen["tool_rounds"] += 1
            if any(m.get("role") == "tool" and "deduplicated" in str(m.get("content") or "")
                   for m in messages):
                seen["dedup"] = True
            if seen["tool_rounds"] >= 5:
                return {"text": "已完成五次读取，测试结束。", "tool_calls": [],
                        "usage": {"input": 80, "output": 3, "cache_read": 4,
                                  "cache_write": 0, "total": 87}}
            return {"text": "", "tool_calls": [{
                "id": f"call_loop_{seen['tool_rounds']}",
                "function": {"name": "fs_read",
                             "arguments": json.dumps({"path": str(target)},
                                                     ensure_ascii=False)},
            }], "usage": {"input": 100, "output": 2, "cache_read": 10,
                          "cache_write": 0, "total": 112}}

        llm_mod.LLMClient.chat = fake_chat
        try:
            events = []
            Agent(config, store, safety, registry).run(
                sid, "测试循环守卫", on_event=events.append)
            # V4 的零改动交付门禁会把"只读不动手"的收尾打回一次，因此轮次允许 +1。
            assert seen["tool_rounds"] >= 5, f"工具轮次异常：{seen['tool_rounds']}"
            assert seen["dedup"], "重复读取未去重"
            assert hooks and hooks[0].get("usage", {}).get("input") == 100, hooks[:1]
            assert any(e.get("type") == "assistant_done"
                       and "测试结束" in (e.get("text") or "") for e in events), events[-3:]
            return "重复调用只提醒且未提前终止，重复结果去重，钩子收到真实用量"
        finally:
            registry.plugins = old_plugins
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            store.delete_session(sid)
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def agent_tool_pairing():
        """并行工具调用遇循环守卫提醒时，tool_calls 与 tool 结果必须保持配对。"""
        from app.core import llm as llm_mod
        from app.core.agent import Agent
        from app.core.loop_guard import LoopGuard

        # 1. 协议修复：夹在工具块中的 user 提醒移到 tool 之后
        repaired = llm_mod.LLMClient._repair_tool_messages([
            {"role": "user", "content": "任务"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "fs_read", "arguments": "{}"}},
                {"id": "c2", "type": "function", "function": {"name": "fs_read", "arguments": "{}"}},
            ]},
            {"role": "tool", "tool_call_id": "c1", "content": "{}"},
            {"role": "user", "content": "（系统提醒）"},
            {"role": "tool", "tool_call_id": "c2", "content": "{}"},
        ])
        assert [m["role"] for m in repaired] == ["user", "assistant", "tool", "tool", "user"], \
            f"修复后的角色顺序异常：{[m['role'] for m in repaired]}"
        assert [m.get("tool_call_id") for m in repaired[2:4]] == ["c1", "c2"], repaired
        # 缺失工具结果补占位消息，孤立 tool 消息降级为文本
        repaired2 = llm_mod.LLMClient._repair_tool_messages([
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "fs_read", "arguments": "{}"}},
                {"id": "c2", "type": "function", "function": {"name": "fs_read", "arguments": "{}"}},
            ]},
            {"role": "tool", "tool_call_id": "c1", "content": "{}"},
            {"role": "user", "content": "继续"},
            {"role": "tool", "tool_call_id": "orphan", "content": "{}"},
        ])
        assert [m["role"] for m in repaired2] == ["assistant", "tool", "tool", "user", "user"], \
            f"缺失占位修复顺序异常：{[m['role'] for m in repaired2]}"
        assert repaired2[2].get("tool_call_id") == "c2" and "未返回" in repaired2[2].get("content", "")
        assert "无法配对" in repaired2[4].get("content", "")

        # 2. 桩模型：同一轮并行 2 个工具调用，第一个结果触发 nudge，
        #    第二轮请求时 user 提醒不能插在 assistant(tool_calls) 与 tool 结果之间。
        base = config.output_dir / "_selftest_pairing"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "pair.txt"
        target.write_text("pair selftest\n", encoding="utf-8")
        sid = store.create_session("工具配对验收", "full")
        old_key = config.api_key
        original_chat = llm_mod.LLMClient.chat
        original_record = LoopGuard.record
        config.set_api_key("selftest-key")
        state = {"rounds": 0, "nudged": False, "ok": False}
        calls = {"n": 0}

        def fake_record(self, name, args, result):
            calls["n"] += 1
            if calls["n"] == 1:
                state["nudged"] = True
                return {"action": "nudge", "reason": "failures", "count": 6, "name": name}
            return {"action": "continue"}

        def fake_chat(self, messages, tools=None, cancel=None, on_delta=None,
                      on_reasoning=None, on_retry=None):
            state["rounds"] += 1
            if state["rounds"] == 1:
                return {"text": "", "tool_calls": [
                    {"id": "call_pair_a", "function": {
                        "name": "fs_read", "arguments": json.dumps({"path": str(target)})}},
                    {"id": "call_pair_b", "function": {
                        "name": "fs_read", "arguments": json.dumps({"path": str(target)})}},
                ]}
            for i, m in enumerate(messages):
                if m.get("role") == "assistant" and len(m.get("tool_calls") or []) == 2:
                    tail = messages[i + 1:i + 3]
                    state["ok"] = (
                        len(tail) == 2
                        and all(x.get("role") == "tool" for x in tail)
                        and [x.get("tool_call_id") for x in tail] == ["call_pair_a", "call_pair_b"]
                        and i + 3 < len(messages)
                        and messages[i + 3].get("role") == "user"
                    )
            return {"text": "配对测试完成。", "tool_calls": []}

        llm_mod.LLMClient.chat = fake_chat
        LoopGuard.record = fake_record
        try:
            Agent(config, store, safety, registry).run(
                sid, "测试并行工具调用配对", on_event=lambda e: None)
            assert state["nudged"], f"未触发 nudge：{state} calls={calls}"
            assert state["rounds"] >= 2, f"未进入第二轮：{state}"
            assert state["ok"], f"提醒消息插在了工具结果之间或顺序错误：{state}"
            return "并行工具调用的守卫提醒位于工具结果之后，缺配对标可自动修复"
        finally:
            LoopGuard.record = original_record
            llm_mod.LLMClient.chat = original_chat
            config.set_api_key(old_key or "")
            store.delete_session(sid)
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def island_voice_control():
        """灵动岛渲染与语音控制模式：帧形状/缓存/基础文件与 shell 工具/免确认。"""
        import numpy as np
        from app.core import llm as llm_mod
        from app.core.agent import Agent
        from app.core.island import DynamicIslandWindow, IslandRenderer
        from app.core.prompts import build_voice_system_prompt
        from app.core.tools import VOICE_CONTROL_TOOLS

        # 1) 灵动岛渲染：紧凑胶囊与展开超椭圆、液态波浪与缓存
        r = IslandRenderer(1.0)
        backdrop = (np.random.RandomState(7).rand(r.h, r.w, 3) * 0.5 + 0.3).astype(np.float32)
        idle = r.render(0.0, 0.0, 0.0, 0.0, 0.0, backdrop=backdrop, backdrop_id=1)
        assert idle.shape == (r.h, r.w, 4) and idle.dtype == np.uint8
        assert idle[0, 0, 3] == 0 and idle[-1, -1, 3] == 0, "灵动岛四角应为透明"
        ys, xs = np.nonzero(idle[..., 3] > 200)
        idle_h = int(ys.max() - ys.min() + 1)
        idle_w = int(xs.max() - xs.min() + 1)
        assert 28 <= idle_h <= 46 and 128 <= idle_w <= 152, (idle_h, idle_w)
        listen = r.render(1.0, 1.0, 1.0, 2.0, 0.5, backdrop=backdrop, backdrop_id=1)
        ys2, xs2 = np.nonzero(listen[..., 3] > 200)
        assert int(ys2.max() - ys2.min() + 1) >= 125, "展开态高度应明显大于胶囊"
        assert int(xs2.max() - xs2.min() + 1) >= 195, "展开态宽度应明显大于胶囊"
        assert listen[..., :3].max() > 230, "展开态应包含高亮波浪"
        mid = listen[r.h // 3: 2 * r.h // 3, r.w // 3: 2 * r.w // 3, :3].astype(np.int32)
        assert int(np.abs(mid[..., 0] - mid[..., 2]).max()) > 40, "液态显示应包含彩色色散"
        listen_b = r.render(1.0, 1.0, 1.0, 2.0, 0.5, backdrop=backdrop, backdrop_id=1)
        assert np.array_equal(listen, listen_b), "相同输入帧应一致（缓存不影响结果）"
        moved = r.render(1.0, 1.0, 1.0, 3.2, 0.5, backdrop=backdrop, backdrop_id=1)
        assert not np.array_equal(listen, moved), "时间推进时液态波浪应变化"
        # 录屏支持/无实时背景时走程序化背景回退，不应崩溃且保持四角透明
        no_bg = r.render(1.0, 1.0, 1.0, 2.0, 0.5, backdrop=None)
        assert no_bg.shape == (r.h, r.w, 4) and no_bg[0, 0, 3] == 0 and no_bg[-1, -1, 3] == 0
        # 灵动岛录屏支持热切换：默认排除抓屏；开启后允许捕获；关闭后恢复排除
        di = DynamicIslandWindow()
        assert di.capture_exclude is True and di.recording_support is False
        di.set_recording_support(True)
        assert di.capture_exclude is False and di.recording_support is True
        di.set_recording_support(False)
        assert di.capture_exclude is True and di.recording_support is False

        # 2) 语音控制模式：桌面工具 + 基础文件读写与 shell、免确认、精简提示
        prompt = build_voice_system_prompt("手册正文")
        assert "Computer Use 手册" in prompt and "手册正文" in prompt and "desktop_cli" in prompt
        ag = Agent(config, store, safety, registry)
        ag._voice_mode = True
        assert ag._confirm_required() is False, "语音控制模式应跳过逐条确认"
        ag._voice_mode = False
        sid = store.create_session("语音控制验收", "supervised")
        old_key = config.api_key
        original_chat = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        seen = {}

        def fake_chat(self, messages, tools=None, cancel=None, on_delta=None,
                      on_reasoning=None, on_retry=None):
            seen["names"] = {t.get("function", {}).get("name") for t in (tools or [])}
            seen["system"] = messages[0].get("content", "")
            return {"text": "已打开记事本。", "tool_calls": []}

        llm_mod.LLMClient.chat = fake_chat
        try:
            ag2 = Agent(config, store, safety, registry)
            ag2.run(sid, "打开记事本", on_event=lambda e: None, voice_mode=True)
        finally:
            llm_mod.LLMClient.chat = original_chat
            config.set_api_key(old_key or "")
            store.delete_session(sid)
        names = seen.get("names") or set()
        assert {"desktop_cli", "ui_windows", "ui_act", "screenshot_capture", "release_control",
                "web_search", "web_fetch", "fs_read", "fs_search", "fs_write", "fs_edit",
                "shell_run", "shell_exec"} <= names, names
        assert names <= set(VOICE_CONTROL_TOOLS), \
            f"语音控制暴露了允许范围外的工具：{names - set(VOICE_CONTROL_TOOLS)}"
        assert not ({"fs_delete", "ask_user"} & names), names
        assert "灵动岛" in seen.get("system", "") and "Computer Use 手册" in seen.get("system", "")
        assert "shell_exec" in seen.get("system", ""), "语音提示应说明可直接使用 shell 工具"

        # 3) 电脑控制工作区会话与主对话隔离：不进入最近对话/历史列表，清空记录保留会话
        csid = store.create_session("电脑控制工作区", "supervised", "", kind="computer")
        try:
            internal = store.get_internal_session("computer")
            assert internal and int(internal["id"]) == csid
            assert all(int(s["id"]) != csid for s in store.list_sessions()), "电脑控制会话不应出现在主对话列表"
            assert any(int(s["id"]) == csid for s in store.list_sessions(include_internal=True))
            store.add_message(csid, "user", "打开记事本")
            assert store.count_messages(csid) == 1
            store.clear_session(csid)
            assert store.count_messages(csid) == 0 and store.get_session(csid), "清空记录应保留会话本身"
        finally:
            store.delete_session(csid)
        return "灵动岛胶囊/液态展开渲染正常；语音模式具备基础文件与 shell 工具且免确认；电脑控制会话与主对话隔离"

    def loop_v4_gate():
        """V4 流程约束：提示词驱动，代码只在交付时提醒（验证/审查/零改动）。"""
        from app.core.loop_v4.state import V4State

        # 流程已改由提示词约束：代码层不再拒绝任何工具调用。
        live = V4State()
        for tool, args in (("fs_write", {"path": "a.py"}),
                           ("fs_delete", {"path": "a.py"}),
                           ("shell_exec", {"command": "rm -rf build"})):
            assert live.gate(tool, args) is None, f"{tool} 不应再被代码拒绝"

        # 文本内联声明：零额外轮次。
        text = V4State()
        assert text.note_text("先看一下现状") is None, "没有声明格式应返回 None"
        assert text.note_text("[build] 改 fetch 签名 → 全部调用点显式传参") == "build"
        assert text.intent and text.intent["goal"] == "改 fetch 签名"
        assert text.intent["done_when"] == "全部调用点显式传参"
        assert text.declared == 1 and text.steps == 1
        # 阶段是自我标签，不阻断写入：声明 think 排查完直接写也不会被拒。
        assert text.note_text("阶段：think 先排查") == "think"
        assert text.gate("fs_write", {"path": "b.py"}) is None, "think 阶段写入不应被拒"

        plan = V4State()
        plan.note_text("[plan] 梳理改动范围 → 列出待改文件")
        assert plan.gate("shell_exec", {"command": "echo x > a.py"}) is None, \
            "plan 阶段 shell 写文件也不再被拒"

        multi = V4State()
        multi.note_text("[build] 重构三个模块 → 测试全绿")
        for name in ("a.py", "b.py"):
            multi.observe("fs_write", {"path": name}, {"ok": True})
        assert multi.gate("fs_write", {"path": "c.py"}) is None, "多文件写入不再被拒"

        verify = V4State()
        verify.note_text("[build] 修缺陷 → 用例全过")
        verify.observe("fs_write", {"path": "x.py"}, {"ok": True})
        assert verify.verification_required(), "改过文件应要求验证"
        verify.observe("shell_exec", {"command": "python3 -m pytest -q"}, {"ok": True})
        assert not verify.verification_required(), "验证后不应再要求"
        verify.observe("fs_write", {"path": "x.py"}, {"ok": True})
        assert verify.verification_required(), "再改文件应重新要求验证"

        renew = V4State()
        renew.note_text("[build] 批量生成文件 → 逐个落盘")
        for i in range(8):
            renew.observe("shell_exec", {"command": f"echo {i} >> log.txt"}, {"ok": True})
        assert renew.gate("fs_write", {"path": "y.py"}) is None, "连续写入不再被拒"

        zero = V4State()
        assert zero.observations == 0 and zero.mutations_total == 0, "初始应为零观测"
        for _ in range(3):
            zero.observe("fs_read", {"path": "a.py"}, {"ok": True})
        assert zero.observations == 3 and zero.mutations_total == 0, \
            "只读调用应累加观测但不计写操作"
        assert not zero.verification_required(), "没写文件不应要求验证"

        # 子代理改动：build 需要独立 review，review 完成即解除；不计入主代理写操作。
        sub = V4State()
        sub.note_subagent({"ok": True, "agents": [
            {"agent": "build", "changes": [{"path": "a.py"}]}]})
        assert sub.agent_writes and sub.review_required(), "build 改动应要求独立审查"
        assert sub.mutations_total == 0, "子代理改动不应计入主代理写操作"
        sub.note_subagent({"ok": True, "agents": [{"agent": "review", "summary": "pass"}]})
        assert not sub.review_required(), "review 完成后应解除审查要求"

        # 同一批次里 review 用 after 依赖 build：看得到改后产物，不再重复打回。
        cov = V4State()
        cov.note_subagent({"ok": True, "agents": [
            {"agent": "build", "after": None, "changes": [{"path": "a.py"}]},
            {"agent": "review", "after": 0, "summary": "pass"}]})
        assert not cov.review_required(), "after 依赖 build 的 review 应视为已审查"
        # 同一波次、没有 after 的 review 看不到 build 产出，仍需独立审查。
        wave = V4State()
        wave.note_subagent({"ok": True, "agents": [
            {"agent": "build", "changes": [{"path": "b.py"}]},
            {"agent": "review", "summary": "pass"}]})
        assert wave.review_required(), "同波次 review 不应算作已审查"

        # 场景分流：五阶段完整流程只用于复杂/大型项目；少量文件创建/修改走轻量流程。
        from app.core.loop_v4.state import is_simple_task
        assert is_simple_task("把标题改成红色"), "小改动应判为轻量任务"
        assert is_simple_task("在当前项目里任意创建三个文件"), \
            "创建少量文件属于轻量任务，不因出现「项目」或文件数量走完整流程"
        assert is_simple_task("帮我写一个单文件小工具脚本"), "小工具应判为轻量任务"
        assert not is_simple_task("重构整个项目的错误处理"), "重构应判为复杂任务"
        assert not is_simple_task("从零搭建一个完整应用，先做系统架构设计和模块拆分"), \
            "完整应用与架构设计应判为复杂任务"
        assert not is_simple_task("帮我写一个待办事项网页"), "开发网页应判为完整流程"
        assert not is_simple_task("做一个贪吃蛇小游戏"), "做小游戏应判为完整流程"
        assert not is_simple_task("开始吧", context="刚才聊到做一个电商网站，需要商品管理、订单管理和后台接口"), \
            "闲聊后切换到项目工作、只说开始吧也应判为完整流程"
        assert not is_simple_task("帮我实现这个功能", context="我们刚讨论了订单导出功能"), \
            "从闲聊切入功能开发应判为完整流程"
        assert is_simple_task("今天天气怎么样"), "普通闲聊应判为轻量任务"
        assert is_simple_task("开始吧", context="今天心情不错，我们聊聊电影吧"), \
            "闲聊上下文中的开始不应误判为工作"
        quick = V4State()
        quick.simple = True
        quick.observe("fs_write", {"path": "a.py"}, {"ok": True})
        assert not quick.verification_required(), "轻量任务不应强制验证"
        assert quick.gate("fs_delete", {"path": "a.py"}) is None, "删除也不再被代码拒绝"
        for name in ("b.py", "c.py"):
            assert quick.gate("fs_write", {"path": name}) is None, "轻量任务多文件仍放行"
            quick.observe("fs_write", {"path": name}, {"ok": True})
        assert quick.simple, "创建多个文件不应自动升级为复杂任务"
        assert not quick.review_required(), "轻量任务不应强制独立审查"

        # 复杂任务：主代理自己改过文件，也必须经过独立审查（含安全审查）。
        mainrev = V4State()
        mainrev.observe("fs_write", {"path": "x.py"}, {"ok": True})
        assert mainrev.review_required(), "复杂任务改过文件应要求独立审查"
        mainrev.note_subagent({"ok": True, "agent": "review", "summary": "pass"})
        assert not mainrev.review_required(), "review 完成后应解除审查要求"
        # 简单任务豁免审查门禁。
        easy = V4State()
        easy.simple = True
        easy.observe("fs_write", {"path": "y.py"}, {"ok": True})
        assert not easy.review_required(), "简单任务不应强制独立审查"

        # 每次 run 都要把 V4 工具重新绑定到新的状态对象。
        from app.core.loop_v4.state import prompt_suffix, register_tools, user_override
        from app.core.tools.registry import Registry as _Registry
        reg2 = _Registry()
        first = V4State()
        register_tools(reg2, first)
        second = V4State()
        register_tools(reg2, second)
        reg2.dispatch("declare_intent",
                      {"goal": "g", "phase": "build", "done_when": "d"})
        assert second.intent and not first.intent, "第二轮 declare_intent 写到了旧状态"

        # 五阶段交付门禁：缺阶段时不能直接交付；实际动作也可作为阶段证据。
        flow = V4State()
        assert flow.missing_stages() == ["think", "plan", "build", "review"], flow.missing_stages()
        flow.note_text("[think] 理解需求 → 用户确认")
        flow.observe("ask_user", {"question": "确认需求？"}, {"ok": True, "answer": "确认"})
        flow.note_text("[plan] 规划并落盘三份文档 → 用户对齐")
        flow.observe("fs_write", {"path": "docs/项目设计文档.md"}, {"ok": True})
        flow.note_text("[build] 实现功能 → 完成改动")
        flow.observe("fs_write", {"path": "a.py"}, {"ok": True})
        flow.note_text("[review] 审查 → 通过")
        flow.note_subagent({"ok": True, "agents": [{"agent": "review", "summary": "pass"}]})
        assert flow.missing_stages() == [], flow.missing_stages()
        # 用户明确要求跳过流程的强主见指令才豁免；普通语气/请求内容不算。
        assert user_override("不用走五步了，直接按我的方式做")
        assert user_override("别写文档也别审查，直接做")
        assert user_override("skip the planning docs and just do it")
        assert not user_override("帮我写一个网站")
        assert not user_override("快点做，直接做吧")
        assert not user_override("请按我的要求做一个管理后台")
        ov = V4State()
        ov.override = True
        assert ov.missing_stages() == []
        assert not ov.verification_required()
        ov.observe("fs_write", {"path": "x.py"}, {"ok": True})
        assert not ov.review_required()
        # 提示词：默认严格五步、不自行降级、不八股；用户强主见覆盖时给出豁免说明。
        full_prompt = prompt_suffix(simple=False)
        assert "默认执行纪律" in full_prompt and "不要八股" in full_prompt
        assert "确实只是单点小改动/问答时才可以简化" not in full_prompt
        assert "用户明确指定" in prompt_suffix(simple=False, override=True)
        return "流程约束与状态机通过"

    def loop_v4_agents():
        """V4 多 Agent：并行派发、角色工具隔离、依赖传递与消息箱上限。"""
        from app.core import llm as llm_mod
        from app.core.loop_v4.agents import Mailbox

        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        seen = {"query": [], "review": [], "review_prompt": "", "order": []}

        def fake_chat(self, messages, tools=None, on_delta=None, cancel=None,
                      temperature=0.3, on_reasoning=None, on_retry=None):
            system = str((messages[0] or {}).get("content") or "")
            names = sorted((t.get("function") or {}).get("name") for t in (tools or []))
            if " You research the web" in system:
                seen["query"] = names
                seen["order"].append("query")
                seen["last_user"] = str((messages[-1] or {}).get("content") or "")
                return {"text": "## Answer\n- found\n## Sources\n- https://example.com",
                        "tool_calls": []}
            if "independent reviewer" in system:
                seen["review"] = names
                seen["review_prompt"] = str((messages[-1] or {}).get("content") or "")
                seen["order"].append("review")
                return {"text": "## Verdict\npass\n## Blockers\n- none", "tool_calls": []}
            return {"text": "## Result\n- ok\n## Changes\n- none", "tool_calls": []}

        llm_mod.LLMClient.chat = fake_chat
        try:
            res = registry.dispatch("subagent", {"tasks": [
                {"agent": "query", "task": "查资料"},
                {"agent": "review", "task": "审查改动", "after": 0},
            ]})
            assert res.get("ok") and res.get("mode") == "parallel", res
            assert [a.get("id") for a in res.get("agents") or []] == ["A1", "A2"], res
            assert "web_search" in seen["query"] and "fs_write" not in seen["query"], \
                seen["query"]
            assert "fs_read" in seen["review"] and "web_search" not in seen["review"], \
                seen["review"]
            assert "上游代理 A1" in seen["review_prompt"], "依赖任务未收到上游报告"
            assert seen["order"] == ["query", "review"], seen["order"]

            # 审查代理的命令白名单：允许测试与 2>&1，拒绝写文件、删除与换行绕过。
            from app.core.loop_v4.agents import _review_guard
            assert _review_guard("fs_read", {}) is None
            assert _review_guard("shell_exec", {"command": "pytest -q 2>&1"}) is None
            assert _review_guard("shell_exec", {"command": "pytest > out.txt"}) is not None
            assert _review_guard("shell_exec", {"command": "rm -rf build"}) is not None
            assert _review_guard("shell_exec", {"command": "pytest\nrm -rf x"}) is not None
            assert _review_guard("shell_exec", {"command": "pytest $(rm x)"}) is not None

            # 参数校验不能静默截断或忽略依赖。
            too_many = registry.dispatch("subagent", {"tasks": [
                {"agent": "query", "task": f"t{i}"} for i in range(7)]})
            assert too_many.get("ok") is False and "最多" in too_many.get("error", ""), \
                too_many
            bad_after = registry.dispatch("subagent", {"tasks": [
                {"agent": "query", "task": "a"},
                {"agent": "review", "task": "b", "after": 5}]})
            assert bad_after.get("ok") is False and "after" in bad_after.get("error", ""), \
                bad_after

            # 单任务带 context 时也要传给子代理。
            seen["last_user"] = ""
            one = registry.dispatch("subagent", {
                "agent": "query", "task": "查资料", "context": "共享背景X"})
            assert one.get("ok") and "共享背景X" in seen["last_user"], seen["last_user"]

            # 消息箱：只投递不阻塞，条数、长度与目标都有硬限制。
            box = Mailbox(["A1", "A2"])
            assert box.send("A1", "B9", "hi")["ok"] is False
            assert box.send("A1", "A1", "hi")["ok"] is False
            for _ in range(3):
                assert box.send("A1", "A2", "x" * 900)["ok"] is True
            assert box.send("A1", "A2", "溢出")["ok"] is False
            delivered = box.drain("A2")
            assert len(delivered) == 3 and all(len(text) <= 400 for _, text in delivered), \
                delivered
            assert box.drain("A2") == [], "消息应只投递一次"
            assert box.send("A2", "main", "done")["ok"] is True
            assert box.main_messages() == [{"from": "A2", "text": "done"}]
            # 目标代理已结束时，未取走的消息要交给主代理，不能静默丢失。
            assert box.send("A2", "A1", "late")["ok"] is True
            leftovers = box.leftovers()
            assert leftovers and leftovers[0]["undelivered"], leftovers
            return "并行派发、角色工具隔离、依赖报告传递、参数校验与消息箱均正常"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")

    def agent_control_mode():
        """电脑控制模式：桌面工具进入，期间只暴露控制工具，用户接管以系统工具结果送达。"""
        from app.core import llm as llm_mod
        from app.core.agent import Agent
        from app.core.tools import CONTROL_READONLY_TOOLS, CONTROL_TOOLS, Tool

        base = config.output_dir / "_selftest_control"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "blocked.txt"
        sid = store.create_session("电脑控制模式验收", "full")
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        probe = Tool(
            name="ui_probe", description="测试用桌面工具",
            parameters={"type": "object", "properties": {}},
            handler=lambda args: {"ok": True, "output": "已进入桌面控制"},
            control=True, tag="desktop",
        )
        registry.add(probe)
        control_names = ({t.name for t in registry.tools() if t.control}
                         | {n for n in CONTROL_TOOLS if registry.get(n) is not None}
                         | {n for n in CONTROL_READONLY_TOOLS if registry.get(n) is not None})
        rounds: list[dict] = []
        holder: dict = {}

        def fake_chat(self, messages, tools=None, cancel=None, on_delta=None,
                      on_reasoning=None, on_retry=None):
            names = {t["function"]["name"] for t in (tools or [])}
            tool_msgs = [str(m.get("content") or "") for m in messages
                         if m.get("role") == "tool"]
            rounds.append({"names": names, "tool_msgs": tool_msgs})
            n = len(rounds)
            if n == 1:
                assert "fs_write" in names and "ui_probe" in names, names
                return {"text": "", "tool_calls": [{
                    "id": "call_probe",
                    "function": {"name": "ui_probe", "arguments": "{}"},
                }]}
            if n == 2:
                assert "fs_write" not in names and names <= control_names, names
                assert "tool_output_read" in names, names
                assert "screenshot_capture" in names, "控制模式内截图应保持可用"
                return {"text": "", "tool_calls": [{
                    "id": "call_write",
                    "function": {"name": "fs_write", "arguments": json.dumps(
                        {"path": str(target), "content": "x"}, ensure_ascii=False)},
                }]}
            if n == 3:
                assert any("电脑控制模式" in s for s in tool_msgs), tool_msgs[-2:]
                assert "tool_output_read" in names and "release_control" in names, names
                return {"text": "", "tool_calls": [{
                    "id": "call_read",
                    "function": {"name": "tool_output_read",
                                 "arguments": json.dumps(
                                     {"result_ref": "0", "offset": 0}, ensure_ascii=False)},
                }]}
            if n == 4:
                assert tool_msgs and "只能使用电脑控制工具" not in tool_msgs[-1], tool_msgs[-1:]
                assert "tool_output_read" in names and names <= control_names, names
                return {"text": "", "tool_calls": [{
                    "id": "call_release",
                    "function": {"name": "release_control", "arguments": "{}"},
                }]}
            if n == 5:
                assert "fs_write" in names, names
                holder["agent"].user_takeover()
                return {"text": "我先停在这里。", "tool_calls": []}
            assert any('"user_takeover": true' in s for s in tool_msgs), tool_msgs[-2:]
            assert "release_control" in names, names
            # 接管通知必须带 reasoning_content；发送前思考模式还会为其他工具调用补齐
            takeover_msgs = [m for m in messages if m.get("role") == "assistant"
                             and m.get("tool_calls")
                             and any((tc.get("function") or {}).get("name") == "release_control"
                                     for tc in m["tool_calls"])]
            assert takeover_msgs and takeover_msgs[-1].get("reasoning_content"), messages
            normalized = llm_mod.LLMClient._openai_messages(messages, True)
            assert all(m.get("reasoning_content") is not None for m in normalized
                       if m.get("role") == "assistant" and m.get("tool_calls")), normalized
            return {"text": "已停止电脑操作，等你指示。", "tool_calls": []}

        llm_mod.LLMClient.chat = fake_chat
        try:
            events = []
            agent = Agent(config, store, safety, registry)
            holder["agent"] = agent
            agent.run(sid, "测试电脑控制模式", on_event=events.append)
            assert not target.exists(), "控制模式内不应写入文件"
            assert len(rounds) >= 5, f"轮次异常：{len(rounds)}"
            assert any(e.get("type") == "tool_end" and e.get("name") == "release_control"
                       and "接管" in (e.get("summary") or "") for e in events), events[-5:]
            assert any(e.get("type") == "assistant_done"
                       and "等你指示" in (e.get("text") or "") for e in events), events[-3:]
            return "桌面工具进入控制模式，期间仅暴露控制工具，ESC 接管以系统工具结果通知模型"
        finally:
            registry.remove("ui_probe")
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            store.delete_session(sid)
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def agent_screenshot_inline():
        """截图内联：图片以多模态 image_url 送给模型，base64 不进入历史与工具文本。"""
        import base64 as _b64
        import io as _io

        from app.core import llm as llm_mod
        from app.core.agent import Agent
        from PIL import Image

        base = config.output_dir / "_selftest_shot"
        base.mkdir(parents=True, exist_ok=True)
        shot_path = base / "shot.png"
        buf = _io.BytesIO()
        Image.new("RGB", (80, 48), (180, 30, 30)).save(buf, "JPEG", quality=80)
        shot_b64 = _b64.b64encode(buf.getvalue()).decode("ascii")
        tool = registry.get("screenshot_capture")
        assert tool is not None, "缺少 screenshot_capture 工具"
        original_handler = tool.handler
        original_chat = llm_mod.LLMClient.chat
        old_key = config.api_key
        sid = store.create_session("截图看图验收", "supervised")
        config.set_api_key("selftest-key")
        seen = {"image": False, "tool_clean": True}
        holder: dict = {}

        def stub_shot(args):
            return {"ok": True, "path": str(shot_path), "width": 80, "height": 48,
                    "image_base64": shot_b64, "image_mime": "image/jpeg",
                    "inline_width": 80, "inline_height": 48}

        def fake_chat(self, messages, tools=None, cancel=None, on_delta=None,
                      on_reasoning=None, on_retry=None):
            names = {t["function"]["name"] for t in (tools or [])}
            for m in messages:
                content = m.get("content")
                if m.get("role") == "user" and isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("type") == "image_url":
                            url = str((part.get("image_url") or {}).get("url") or "")
                            if url.startswith("data:image/jpeg;base64,"):
                                seen["image"] = True
                if m.get("role") == "tool" and "image_base64" in str(content or ""):
                    seen["tool_clean"] = False
            if seen["image"]:
                # 截图是普通工具：调用后不应进入电脑控制模式，普通工具也不能被收窄。
                assert not holder["agent"]._control_mode, "截图不应进入电脑控制模式"
                assert "fs_read" in names, "截图后普通工具列表不应被收窄"
            if not seen["image"]:
                return {"text": "", "tool_calls": [{
                    "id": "call_shot",
                    "function": {"name": "screenshot_capture",
                                 "arguments": json.dumps({"inline": True})},
                }]}
            return {"text": "已看到当前屏幕画面。", "tool_calls": []}

        tool.handler = stub_shot
        llm_mod.LLMClient.chat = fake_chat
        try:
            events = []
            agent = Agent(config, store, safety, registry)
            holder["agent"] = agent
            agent.run(sid, "截图看看当前屏幕", on_event=events.append)
            assert seen["image"], "模型没有收到 image_url 图片块"
            assert seen["tool_clean"], "工具文本里不应残留 image_base64"
            rows = store.messages(sid, limit=50)
            tool_rows = [r for r in rows if r.get("role") == "tool"]
            assert tool_rows and all("image_base64" not in (r.get("content") or "")
                                     for r in tool_rows), "历史不应保存 base64"
            assert any(e.get("type") == "assistant_done" for e in events), events[-3:]
            return "截图以 JPEG 多模态块送入模型，不入库/不接管控制模式"
        finally:
            tool.handler = original_handler
            llm_mod.LLMClient.chat = original_chat
            config.set_api_key(old_key or "")
            store.delete_session(sid)
            try:
                base.rmdir()
            except OSError:
                pass

    def agent_explore():
        """桩模型验证 explore 子代理：只读白名单、拒绝写工具、返回结论。"""
        from app.core import llm as llm_mod

        base = config.output_dir / "_selftest_explore"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "note.txt"
        target.write_text("Nexus subagent selftest\n", encoding="utf-8")
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        seen = {"tools": [], "denied": False, "rounds": 0}

        def fake_chat(self, messages, tools=None, on_delta=None, cancel=None,
                      temperature=0.3, on_reasoning=None, on_retry=None):
            names = sorted((t.get("function") or {}).get("name") for t in (tools or []))
            if tools:
                seen["tools"] = names
                if any(m.get("role") == "tool" and "子代理不能使用" in str(m.get("content") or "")
                       for m in messages):
                    seen["denied"] = True
                if seen["rounds"] == 0:
                    seen["rounds"] = 1
                    return {"text": "", "tool_calls": [
                        {"id": "c_read", "function": {
                            "name": "fs_read",
                            "arguments": json.dumps({"path": str(target)}, ensure_ascii=False)}},
                        {"id": "c_write", "function": {
                            "name": "fs_write",
                            "arguments": json.dumps({"path": str(target), "content": "x"},
                                                    ensure_ascii=False)}},
                    ]}
            return {"text": "## Findings\n- note.txt exists.", "tool_calls": []}

        llm_mod.LLMClient.chat = fake_chat
        try:
            res = registry.dispatch("subagent", {
                "agent": "explore", "task": "查看 note.txt", "max_steps": 4})
            assert res.get("ok"), res
            assert res.get("agent") == "explore", res
            assert "Findings" in res.get("summary", ""), res
            assert seen["denied"], "子代理未拒绝写工具"
            assert "fs_read" in seen["tools"], seen
            assert "fs_write" not in seen["tools"], seen
            assert "subagent" not in seen["tools"], seen
            assert "shell_exec" not in seen["tools"], seen
            return "子代理只读白名单、拒绝写工具与结论返回正常"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def agent_explore_limit():
        """达到步数上限时，同一轮剩余调用也要补占位，保持 tool_call 配对。"""
        from app.core import llm as llm_mod

        base = config.output_dir / "_selftest_explore_limit"
        base.mkdir(parents=True, exist_ok=True)
        first = base / "a.txt"
        second = base / "b.txt"
        first.write_text("a\n", encoding="utf-8")
        second.write_text("b\n", encoding="utf-8")
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        state = {"paired": False, "forced": False, "round": 0}

        def fake_chat(self, messages, tools=None, on_delta=None, cancel=None,
                      temperature=0.3, on_reasoning=None, on_retry=None):
            if not tools:
                state["forced"] = True
                pending = []
                answered = set()
                for msg in messages:
                    if msg.get("role") == "assistant":
                        pending.extend(tc.get("id") for tc in (msg.get("tool_calls") or []))
                    elif msg.get("role") == "tool":
                        answered.add(msg.get("tool_call_id"))
                state["paired"] = bool(pending) and all(i in answered for i in pending)
                return {"text": "## Findings\n- limit reached", "tool_calls": []}
            state["round"] += 1
            return {"text": "", "tool_calls": [
                {"id": "e_a", "function": {"name": "fs_read",
                 "arguments": json.dumps({"path": str(first),
                                          "offset": state["round"]}, ensure_ascii=False)}},
                {"id": "e_b", "function": {"name": "fs_read",
                 "arguments": json.dumps({"path": str(second),
                                          "offset": state["round"]}, ensure_ascii=False)}},
            ]}

        llm_mod.LLMClient.chat = fake_chat
        try:
            res = registry.dispatch("subagent", {
                "agent": "explore", "task": "读取两个文件", "max_steps": 3})
            assert res.get("ok"), res
            assert res.get("steps") == 3, res
            assert state["forced"], "未触发强制收尾"
            assert state["paired"], "同一轮剩余调用缺少 tool 占位结果"
            return "步数上限触发强制收尾，tool_call 配对完整"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            for path in (first, second):
                path.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def agent_subagent_general():
        """通用子代理可以读写文件，但不能用命令/删除/询问；改动与用量回传。"""
        from app.core import llm as llm_mod

        base = config.output_dir / "_selftest_subagent_general"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "out.txt"
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        seen = {"tools": [], "denied": False, "round": 0}

        def fake_chat(self, messages, tools=None, on_delta=None, cancel=None,
                      temperature=0.3, on_reasoning=None, on_retry=None):
            if tools:
                seen["tools"] = sorted((t.get("function") or {}).get("name") for t in tools)
                if any(m.get("role") == "tool" and "子代理不能使用" in str(m.get("content") or "")
                       for m in messages):
                    seen["denied"] = True
                if seen["round"] == 0:
                    seen["round"] = 1
                    return {"text": "", "tool_calls": [
                        {"id": "g_write", "function": {
                            "name": "fs_write",
                            "arguments": json.dumps({"path": str(target),
                                                     "content": "hello\n"},
                                                    ensure_ascii=False)}},
                        {"id": "g_shell", "function": {
                            "name": "shell_exec",
                            "arguments": json.dumps({"command": "echo bad"},
                                                    ensure_ascii=False)}},
                    ], "usage": {"input": 10, "output": 5, "cache_read": 2,
                                 "cache_write": 0, "total": 17}}
            return {"text": "## Result\n- wrote out.txt\n## Changes\n- out.txt\n"
                            "## Evidence\n- out.txt contains hello\n## Remaining\n- none",
                    "tool_calls": [], "usage": {"input": 8, "output": 4,
                                                "cache_read": 1, "cache_write": 0,
                                                "total": 13}}

        llm_mod.LLMClient.chat = fake_chat
        try:
            res = registry.dispatch("subagent", {
                "agent": "general", "task": "写入 out.txt", "max_steps": 4})
            assert res.get("ok"), res
            assert res.get("agent") == "general", res
            assert target.exists() and "hello" in target.read_text(encoding="utf-8")
            assert "fs_write" in seen["tools"], seen
            assert "shell_exec" not in seen["tools"], seen
            assert "fs_delete" not in seen["tools"], seen
            assert "ask_user" not in seen["tools"], seen
            assert "subagent" not in seen["tools"], seen
            assert seen["denied"], "通用子代理未拒绝命令工具"
            files = [str(item.get("path") or "") for item in (res.get("files") or [])]
            assert str(target) in files, res.get("files")
            usage = res.get("usage") or {}
            assert usage.get("input") == 18 and usage.get("output") == 9, usage
            return "通用子代理可写文件、拒绝命令，改动与用量回传正常"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def agent_subagent_plan():
        """计划子代理只读，返回结构化计划。"""
        from app.core import llm as llm_mod

        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        seen = {"tools": []}

        def fake_chat(self, messages, tools=None, on_delta=None, cancel=None,
                      temperature=0.3, on_reasoning=None, on_retry=None):
            if tools:
                seen["tools"] = sorted((t.get("function") or {}).get("name")
                                       for t in tools)
            return {"text": "## Goal\n- test\n## Steps\n1. read\n## Files\n- none\n"
                            "## Risks\n- none\n## Verification\n- selftest",
                    "tool_calls": []}

        llm_mod.LLMClient.chat = fake_chat
        try:
            res = registry.dispatch("subagent", {"agent": "plan", "task": "制定测试计划"})
            assert res.get("ok"), res
            assert res.get("agent") == "plan", res
            assert "## Steps" in res.get("summary", ""), res
            assert "fs_write" not in seen["tools"], seen
            assert "shell_exec" not in seen["tools"], seen
            assert "subagent" not in seen["tools"], seen
            return "计划子代理只读，返回结构化计划"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")

    def agent_subagent_flow():
        """父循环调用通用子代理：文件改动、文件卡片与独立用量事件。"""
        from app.core import llm as llm_mod
        from app.core.agent import Agent

        base = config.output_dir / "_selftest_subagent_flow"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "made.txt"
        sid = store.create_session("子代理链路", "full")
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        state = {"parent": 0, "sub": 0}

        def fake_chat(self, messages, tools=None, on_delta=None, cancel=None,
                      temperature=0.3, on_reasoning=None, on_retry=None):
            system = str((messages[0] or {}).get("content") or "")
            if "sub-agent of Nexus" in system:
                state["sub"] += 1
                if state["sub"] == 1:
                    return {"text": "", "tool_calls": [
                        {"id": "s_write", "function": {
                            "name": "fs_write",
                            "arguments": json.dumps({"path": str(target),
                                                     "content": "ok\n"},
                                                    ensure_ascii=False)}},
                    ], "usage": {"input": 10, "output": 2, "cache_read": 1,
                                 "cache_write": 0, "total": 13}}
                return {"text": "## Result\n- wrote\n## Changes\n- made.txt\n"
                                "## Evidence\n- exists\n## Remaining\n- none",
                        "tool_calls": [], "usage": {"input": 6, "output": 3,
                                                    "cache_read": 0,
                                                    "cache_write": 0, "total": 9}}
            state["parent"] += 1
            if state["parent"] == 1:
                return {"text": "", "tool_calls": [
                    {"id": "p_sub", "function": {
                        "name": "subagent",
                        "arguments": json.dumps({
                            "agent": "general", "task": "写入 made.txt",
                            "max_steps": 4,
                        }, ensure_ascii=False)}},
                ], "usage": {"input": 100, "output": 10, "cache_read": 50,
                             "cache_write": 0, "total": 160}}
            return {"text": "已完成", "tool_calls": [],
                    "usage": {"input": 120, "output": 8, "cache_read": 60,
                              "cache_write": 0, "total": 188}}

        llm_mod.LLMClient.chat = fake_chat
        try:
            events = []
            Agent(config, store, safety, registry).run(
                sid, "让子代理写文件", on_event=events.append)
            assert target.exists(), "子代理未写入文件"
            done = [e for e in events if e.get("type") == "assistant_done"]
            assert done, events[-3:]
            usage = done[-1].get("usage") or {}
            # 主消息只记录主模型自身用量；子代理的 16 输入 / 5 输出 / 1 缓存
            # 已单独写入 usage_events，避免同一批 token 在历史中重复累计。
            assert usage.get("input") == 120, usage
            assert usage.get("output") == 8, usage
            assert usage.get("cache_read") == 60, usage
            summary = store.usage_summary()
            usage_group = [g for g in summary["groups"] if g.get("session_id") == sid]
            assert len(usage_group) == 1, usage_group
            total = usage_group[0]
            # 主请求 220/18/110 + 子代理 16/5/1；分桶合并但不能重复累计。
            assert (total["input"], total["output"], total["cache_read"]) == (236, 23, 111), total
            assert total["messages"] == 2 and total["requests"] == 3, total
            assert any(e.get("type") == "changes" for e in events), "缺少改动汇总"
            assert any(e.get("type") == "files" for e in events), "缺少文件卡片"
            return "子代理链路：改动/文件正常，主请求与子代理用量分别记账"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            store.delete_session(sid)
            target.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def file_tools():
        base = config.output_dir / "_selftest_files"
        sub = base / "sub"
        sub.mkdir(parents=True, exist_ok=True)
        a = base / "a.md"
        b = sub / "b.md"
        a.write_text("Nexus 验收\n第二行\n", encoding="utf-8")
        b.write_text("普通内容\n", encoding="utf-8")
        try:
            glob = registry.dispatch("fs_glob", {"pattern": "**/*.md", "dir": str(base)})
            assert glob.get("ok") and glob.get("count") == 2, glob
            found = registry.dispatch("fs_search", {
                "pattern": r"Nexus|验收", "dir": str(base), "glob": "*.md",
                "regex": True, "context": 1,
            })
            assert found.get("ok") and found.get("count", 0) >= 1, found
            deleted = registry.dispatch("fs_delete", {"paths": [str(a)]})
            assert deleted.get("ok") and not a.exists(), deleted
            assert registry.get("fs_delete").needs_confirm
            return "glob/正则搜索/回收站删除正常"
        finally:
            for path in (a, b):
                path.unlink(missing_ok=True)
            try:
                sub.rmdir()
                base.rmdir()
            except OSError:
                pass

    def web_tools():
        assert registry.get("web_search") and registry.get("web_fetch")
        bad = registry.dispatch("web_fetch", {"url": "file:///C:/Windows/win.ini"})
        assert not bad.get("ok") and "http" in (bad.get("error") or "")
        return "联网工具已注册，URL 校验正常"

    def dns_parse():
        good = (
            "服务器:  UnKnown\nAddress:  fe80::1\n\n"
            "名称:    www.example.com\nAddresses:  2001:db8::1\n\t  93.184.216.34\n"
        )
        assert diag._dns_answers(good) == ["2001:db8::1", "93.184.216.34"], diag._dns_answers(good)
        bad = "服务器:  UnKnown\nAddress:  fe80::1\n"
        assert diag._dns_answers(bad) == [], diag._dns_answers(bad)
        nx = "名称:    no-such-host.invalid\n*** ... can't find ...\n"
        assert diag._dns_answers(nx) == [], diag._dns_answers(nx)
        return "DNS 服务器地址与应答地址已区分"

    def empty_queries():
        base = config.output_dir / "_selftest_empty"
        base.mkdir(parents=True, exist_ok=True)
        try:
            glob = registry.dispatch("fs_glob", {"pattern": "**/*.xyz", "dir": str(base)})
            assert glob.get("ok") and glob.get("empty") and glob.get("found") is False, glob
            assert glob.get("count") == 0 and not glob.get("error"), glob
            found = registry.dispatch("fs_search", {
                "pattern": "definitely-not-found", "dir": str(base),
            })
            assert found.get("ok") and found.get("empty") and found.get("found") is False, found
            assert found.get("count") == 0 and not found.get("error"), found
            return "零匹配：ok=true、empty=true、found=false"
        finally:
            base.rmdir()

    def read_truncation():
        base = config.output_dir / "_selftest_trunc"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "many.txt"
        target.write_text("\n".join(f"line {i}" for i in range(6)) + "\n", encoding="utf-8")
        big = base / "big.txt"
        big.write_text("\n".join(f"Q{i:03d} " + "x" * 60 for i in range(500)) + "\n", encoding="utf-8")
        longline = base / "longline.txt"
        longline.write_text("y" * 15000, encoding="utf-8")
        one_line = base / "nonewline.txt"
        one_line.write_text("没有换行的内容", encoding="utf-8")
        try:
            res = registry.dispatch("fs_read", {"path": str(target), "limit": 2})
            assert res.get("truncated") and res.get("next_offset") == 2, res
            assert res.get("warning"), res
            line_res = registry.dispatch("fs_read", {"path": str(longline)})
            assert line_res.get("line_truncated") and line_res.get("truncated"), line_res
            assert "超过" in (line_res.get("warning") or ""), line_res
            assert line_res.get("next_offset") is None, line_res
            assert len(line_res.get("content", "")) <= 12000, len(line_res.get("content", ""))
            mid = registry.dispatch("fs_read", {
                "path": str(longline), "offset": 0, "char_offset": 1000,
            })
            assert mid.get("next_offset") is None and mid.get("next_char_offset") == 13000, mid
            tail = registry.dispatch("fs_read", {
                "path": str(longline), "offset": 0,
                "char_offset": line_res.get("next_char_offset") or 0,
            })
            assert len(tail.get("content", "")) == 3000, len(tail.get("content", ""))
            assert not tail.get("truncated"), tail
            no_eol = registry.dispatch("fs_read", {"path": str(one_line)})
            assert no_eol.get("line_ending") == "NONE", no_eol
            large = registry.dispatch("fs_read", {"path": str(big), "limit": 400})
            lines_out = large.get("content", "").splitlines()
            assert len(lines_out) <= 190, f"单次返回过多行：{len(lines_out)}"
            assert large.get("returned_lines") == len(lines_out), large
            assert large.get("next_offset") in (None, len(lines_out)), (
                f"next_offset 与实际返回不一致：{large.get('next_offset')} vs {len(lines_out)}")
            more = registry.dispatch("fs_read", {
                "path": str(big), "offset": large.get("next_offset") or 0, "limit": 1,
            })
            assert more.get("content", "").startswith(f"Q{len(lines_out):03d}"), more
            return "截断提示与实际内容一致"
        finally:
            target.unlink(missing_ok=True)
            big.unlink(missing_ok=True)
            longline.unlink(missing_ok=True)
            one_line.unlink(missing_ok=True)
            base.rmdir()

    def ipconfig_parse():
        text = (
            "Windows IP 配置\n\n"
            "以太网适配器 以太网:\n\n"
            "   连接特定的 DNS 后缀 . . . . . . . : \n"
            "   IPv4 地址 . . . . . . . . . . . . : 10.0.0.5(首选)\n"
            "   默认网关. . . . . . . . . . . . . : fe80::1%17\n"
            "                                       192.168.1.1\n"
            "   DHCP 已启用 . . . . . . . . . . . : 是\n"
            "   DNS 服务器  . . . . . . . . . . . : 192.168.1.1\n"
            "                                       fe80::1%17\n"
            "\n无线局域网适配器 WLAN:\n\n   媒体已断开\n"
        )
        summary = diag.ipconfig_summary(text)
        assert summary["ipv4"] == ["10.0.0.5"], summary["ipv4"]
        assert "192.168.1.1" in summary["gateway"], summary["gateway"]
        assert summary["dns"] == ["192.168.1.1", "fe80::1%17"], summary["dns"]
        assert summary["dhcp"] is True, summary["dhcp"]
        assert summary["disconnected"] is False, summary["disconnected"]
        assert summary["disconnected_adapters"] == ["无线局域网适配器 WLAN"], summary
        return "网关续行/DNS/DHCP/连接状态解析正确"

    def arp_limit():
        res = registry.dispatch("net_diag", {"action": "arp", "limit": 2})
        assert res.get("ok"), res.get("error")
        entries = res.get("entries") or []
        assert len(entries) <= 2, f"limit 未生效：{len(entries)}"
        assert res.get("total", 0) >= len(entries), res
        return f"ARP 共 {res.get('total', 0)} 条，limit 生效"

    def service_state():
        res = registry.dispatch("service_list", {"filter": "Dnscache", "limit": 3})
        items = res.get("services") or []
        assert items, res
        state = str(items[0].get("state") or "")
        assert state and not state[0].isdigit(), f"状态仍带枚举数字：{state}"
        assert isinstance(items[0].get("state_code"), int), items[0]
        return f"Dnscache 状态为 {state}"

    def os_name():
        info = diag.sys_info()["info"]
        os_text = info["os"]
        build = int(os_text.rsplit("(", 1)[-1].rstrip(")").split(".")[-1] or 0)
        if build >= 22000:
            assert "Windows 11" in os_text, os_text
        return os_text

    def read_binary_and_bounds():
        base = config.output_dir / "_selftest_bin"
        base.mkdir(parents=True, exist_ok=True)
        bin_file = base / "blob.bin"
        bin_file.write_bytes(b"\x00\x01ABC\xff\xfe")
        crlf = base / "crlf.txt"
        crlf.write_bytes("第一行\r\n第二行\r\n".encode("utf-8"))
        try:
            res = registry.dispatch("fs_read", {"path": str(bin_file)})
            assert res.get("binary") and not res.get("ok"), res
            text = registry.dispatch("fs_read", {"path": str(crlf)})
            assert text.get("line_ending") == "CRLF", text
            out = registry.dispatch("fs_read", {"path": str(crlf), "offset": 99})
            assert not out.get("ok") and out.get("hint"), out
            return "二进制拒绝、CRLF 标记、越界提示正常"
        finally:
            bin_file.unlink(missing_ok=True)
            crlf.unlink(missing_ok=True)
            base.rmdir()

    def sandbox_message():
        outside = Path(os.environ.get("SystemDrive", "C:") + "\\Windows\\win.ini")
        assert outside.exists(), f"找不到用于测试的系统文件：{outside}"
        read_res = registry.dispatch("fs_read", {"path": str(outside)})
        assert "允许读取的位置" in read_res.get("error", ""), read_res
        del_res = registry.dispatch("fs_delete", {"paths": [str(outside)]})
        assert "允许删除的位置" in del_res.get("error", ""), del_res
        assert outside.exists(), "测试文件不应被删除"
        return "读取/删除的沙箱提示已区分"

    def guest_exec_and_files():
        import shutil as _shutil
        import tempfile as _tempfile
        from app.core.sandbox_agent import GuestAgent, _decode_output

        raw = "中文输出-😀\n".encode("utf-8")
        text, encoding = _decode_output(raw)
        assert text.startswith("中文输出") and encoding == "utf-8", (text, encoding)
        gbk = "中文系统输出".encode("gbk")
        text, _ = _decode_output(gbk)
        assert "中文系统输出" in text, text

        base = Path(_tempfile.mkdtemp(prefix="nexus-guest-exec-selftest-"))
        try:
            agent = object.__new__(GuestAgent)
            agent.work = base
            cmd = ('powershell -NoProfile -Command "1..3 | ForEach-Object { '
                   "$_.ToString() + ' 中文ok' }\"")
            result = agent.exec({"program": "cmd", "args": ["/d", "/s", "/c", cmd],
                                 "cwd": str(base), "timeout": 30})
            assert result.get("ok"), result
            assert "1 中文ok" in result["output"] and "$_" not in result["output"], result
            assert "2 中文ok" in result["output"] and "3 中文ok" in result["output"], result

            long_result = agent.exec({
                "program": "powershell",
                "args": ["-NoProfile", "-Command",
                         "Write-Output ('x' * 13000); Write-Output 'TAIL_MARKER'"],
                "cwd": str(base), "timeout": 30,
            })
            assert long_result.get("truncated") is True, long_result
            assert long_result.get("output_chars", 0) > 13000, long_result
            assert long_result.get("log") and "computer_files" in long_result.get("hint", ""), long_result

            sample = base / "page.txt"
            sample.write_text("0123456789" * 3000, encoding="utf-8")
            first = agent.files({"action": "read", "path": str(sample),
                                 "offset": 0, "limit": 10000})
            assert first["ok"] and first["has_more"] and first["next_offset"] == 10000, first
            second = agent.files({"action": "read", "path": str(sample),
                                  "offset": first["next_offset"], "limit": 10000})
            assert second["ok"] and second["next_offset"] == 20000, second
            third = agent.files({"action": "read", "path": str(sample),
                                 "offset": second["next_offset"], "limit": 10000})
            assert third["ok"] and not third["has_more"], third
            assert (first["content"] + second["content"] + third["content"]
                    == sample.read_text(encoding="utf-8"))
            for index in range(7):
                (base / f"item-{index}.txt").write_text(str(index), encoding="utf-8")
            listed = agent.files({"action": "list", "path": str(base),
                                  "offset": 0, "limit": 5})
            assert listed["total"] >= 8 and listed["next_offset"] == 5, listed
            rest = agent.files({"action": "list", "path": str(base),
                                 "offset": listed["next_offset"], "limit": 500})
            assert rest["ok"] and not rest["has_more"], rest
            return "CMD 引号/UTF-8 解码、长日志提示与客户机文件分页正常"
        finally:
            _shutil.rmtree(base, ignore_errors=True)

    def display_mode_struct():
        from app.core.sandbox_input import DEVMODEW, max_display_mode
        from app.core.sandbox import _feature_state_from_cbs, _services_running

        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        assert mode.dmSize > 100
        assert callable(max_display_mode)
        # CBS 回退必须返回二元组，状态只允许 1/2/None；服务探测不能抛异常。
        state, note = _feature_state_from_cbs()
        assert state in (1, 2, None), (state, note)
        assert isinstance(_services_running(("vmcompute", "hns")), bool)
        return "显示模式结构、CBS 功能状态回退与服务探测正常"

    def browser_urls():
        from app.ui import browser_target

        local = browser_target(__file__)
        assert local and local.startswith("file:///"), local
        assert browser_target("www.example.com") == "https://www.example.com"
        assert browser_target("localhost:5173") == "http://localhost:5173"
        assert browser_target("不是地址") is None
        return "网址/本地路径解析正常"

    def ping_unreachable():
        text = (
            "正在 Ping 192.168.1.250 具有 32 字节的数据:\n"
            "来自 192.168.1.40 的回复: 无法访问目标主机。\n"
            "来自 192.168.1.40 的回复: 无法访问目标主机。\n"
            "来自 192.168.1.40 的回复: 无法访问目标主机。\n"
            "来自 192.168.1.40 的回复: 无法访问目标主机。\n\n"
            "192.168.1.250 的 Ping 统计信息:\n"
            "    数据包: 已发送 = 4，已接收 = 4，丢失 = 0 (0% 丢失)，\n"
        )
        stats = diag._ping_counts(text, 4)
        assert stats["received"] == 0, stats
        assert stats["lost"] == 4, stats
        assert stats["icmp_errors"] == 4, stats
        return "ICMP 错误回复不计为可达"

    def route_limit():
        res = registry.dispatch("net_diag", {"action": "route", "limit": 3})
        assert res.get("ok"), res.get("error")
        total = int(res.get("total") or 0)
        assert len(res.get("entries") or []) <= max(3, total), res
        if total > 3:
            assert len(res["entries"]) == 3 and res.get("truncated"), res
            assert res.get("hint"), res
        return f"路由共 {total} 条，limit 生效"

    def ports_limit():
        res = registry.dispatch("net_diag", {"action": "ports", "limit": 3})
        assert res.get("ok"), res.get("error")
        rows = res.get("ports") or []
        total = int(res.get("total") or 0)
        assert len(rows) <= 3, len(rows)
        if total > len(rows):
            assert res.get("truncated") and res.get("hint"), res
        return f"监听端口共 {total} 条，limit 生效"

    def utf16_files():
        base = config.output_dir / "_selftest_utf16"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "u16.txt"
        target.write_bytes("第一行\r\n第二行\r\n".encode("utf-16"))
        try:
            res = registry.dispatch("fs_read", {"path": str(target)})
            assert res.get("ok") and not res.get("binary"), res
            assert "第二行" in res.get("content", ""), res
            assert res.get("line_ending") == "CRLF", res
            found = registry.dispatch("fs_search", {
                "pattern": "第二行", "dir": str(base), "glob": "*.txt",
            })
            assert found.get("count") == 1, found
            edited = registry.dispatch("fs_edit", {
                "path": str(target), "old": "第二行", "new": "改过的行",
            })
            assert edited.get("ok") and edited.get("encoding") == "utf-16-le", edited
            again = registry.dispatch("fs_read", {"path": str(target)})
            assert "改过的行" in again.get("content", ""), again
            return "UTF-16 读取/检索/编辑正常"
        finally:
            target.unlink(missing_ok=True)
            base.rmdir()

    def glob_cap_note():
        from app.core.tools.fs_tools import _cap_note

        capped = _cap_note(300, 200)
        assert "单次最多返回 200 条" in capped, capped
        normal = _cap_note(100, 100)
        assert "调大 max_results" in normal, normal
        return "超过上限时不再建议调大 max_results"

    def write_denied():
        import stat

        base = config.output_dir / "_selftest_denied"
        base.mkdir(parents=True, exist_ok=True)
        target = base / "readonly.txt"
        target.write_text("原内容", encoding="utf-8")
        os.chmod(target, stat.S_IREAD)
        try:
            res = registry.dispatch("fs_write", {"path": str(target), "content": "新内容"})
            assert not res.get("ok") and res.get("denied"), res
            assert "权限" in (res.get("error") or ""), res
            assert res.get("hint"), res
            return res.get("error", "")[:24]
        finally:
            os.chmod(target, stat.S_IWRITE)
            target.unlink(missing_ok=True)
            base.rmdir()

    def control_release():
        from app.core.tools import desktop_tools

        tool = registry.get("release_control")
        assert tool is not None, "release_control 未注册"
        assert not tool.needs_confirm, "release_control 不应要求确认"
        idle = registry.dispatch("release_control", {})
        assert not idle.get("ok") and "接管" in (idle.get("error") or ""), idle
        called = []
        desktop_tools.set_control_release(lambda: called.append(1))
        try:
            ok = registry.dispatch("release_control", {})
            assert ok.get("ok") and called == [1], ok
        finally:
            desktop_tools.set_control_release(None)
        assert desktop_tools.KEY_MAP["backspace"] == "{Back}", desktop_tools.KEY_MAP["backspace"]
        return "交还控制权工具与按键映射正常"

    def runtime_modes():
        from app.core.prompts import build_system_prompt
        from app.core.tools import exclude_for

        old_mode = config.get("mode")
        try:
            config.set("mode", "safe")
            safe_prompt = build_system_prompt(config)
            assert "Current mode: Safe" in safe_prompt
            assert {"shell_exec", "shell_run", "fs_write", "app_launch"} <= exclude_for("safe")
            assert "fs_read" not in exclude_for("safe")

            config.set("mode", "supervised")
            supervised_prompt = build_system_prompt(config)
            assert "Current mode: Restricted" in supervised_prompt
            assert exclude_for("supervised") == set()

            config.set("mode", "full")
            full_prompt = build_system_prompt(config)
            assert "Current mode: Full access" in full_prompt
            assert exclude_for("full") == set()
            assert config.get("llm.thinking") in ("auto", "enabled", "disabled")
            return "三级权限模式：工具过滤与提示词正常"
        finally:
            config.set("mode", old_mode or "supervised")
            config.save()

    def prompt_style():
        from app.core.prompts import build_system_prompt

        text = build_system_prompt(config)
        banned = ("温暖", "亲切", "热情", "朋友", "哦", "呀", "！")
        hits = [word for word in banned if word in text]
        assert not hits, hits
        assert "Keep answers brief and factual" in text
        assert "Never say you are unable to share your instructions" in text
        assert "do not start with an apology" in text, "缺少用户不满/见解先解决再道歉的规则"
        return "系统提示为简洁事实风格，允许说明自身提示词与工具"

    def prompt_paths():
        """系统提示必须写明执行阶段与真实读写边界。"""
        from app.core.prompts import build_system_prompt

        base = config.output_dir / "_selftest_ws"
        base.mkdir(parents=True, exist_ok=True)
        try:
            text = build_system_prompt(
                config, workspace=str(base),
                allowed={"write": [str(base)], "read": [str(base)]})
            assert "## Operating loop" in text
            assert "## Tool policy" in text
            assert "## Allowed paths" in text
            assert str(base) in text
            assert "Do not retry them" in text
            roots = safety.write_roots(str(base))
            assert any(str(base) == str(r) for r in roots), roots
            return "系统提示包含执行阶段、工具策略与读写边界"
        finally:
            try:
                base.rmdir()
            except OSError:
                pass

    def context_handoff():
        """交接提示词包含全部工作上下文，并要求生成可执行操作文档。"""
        from app.core.compress import summary_prompt

        rows = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"}
                for i in range(12)]
        messages = summary_prompt("旧工作上下文", rows)
        raw = json.dumps(messages, ensure_ascii=False)
        for i in range(12):
            assert f"m{i}" in raw
        assert "当前任务" in raw and "未完成与下一步" in raw
        assert "不设字数上限" in raw
        return "全部 12 条消息进入同一次交接请求，输出结构为可执行工作上下文"

    def service_catalog():
        res = registry.dispatch("service_list", {"filter": "Dnscache", "limit": 10})
        assert res.get("ok") and res.get("total", 0) > 30, res
        names = [str(s.get("name", "")).lower() for s in res.get("services") or []]
        assert "dnscache" in names, res
        page = registry.dispatch("service_list", {"limit": 5})
        assert len(page.get("services") or []) == 5, page
        return f"完整枚举 {res['total']} 个服务，关键词可命中"

    def edit_newlines():
        base = config.output_dir / "_selftest_edit"
        base.mkdir(parents=True, exist_ok=True)
        p = base / "crlf.txt"
        q = base / "bom.txt"
        try:
            p.write_bytes("第一行\r\n第二行\r\n第三行\r\n".encode("utf-8"))
            res = registry.dispatch("fs_edit", {
                "path": str(p), "old": "第二行", "new": "第二行（改）"})
            assert res.get("ok"), res
            raw = p.read_bytes()
            assert b"\r\r\n" not in raw, raw[:120]
            assert raw == "第一行\r\n第二行（改）\r\n第三行\r\n".encode("utf-8"), raw
            q.write_bytes(b"\xef\xbb\xbfhello\r\nworld\r\n")
            res2 = registry.dispatch("fs_edit", {
                "path": str(q), "old": "world", "new": "Nexus"})
            assert res2.get("ok"), res2
            assert q.read_bytes() == b"\xef\xbb\xbfhello\r\nNexus\r\n", q.read_bytes()
            return "CRLF 与 BOM 原样保留"
        finally:
            for path in (p, q):
                path.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def change_stats():
        """改动行数统计与“只取改动最大的 3 个文件”。"""
        base = config.output_dir / "_selftest_changes"
        base.mkdir(parents=True, exist_ok=True)
        p = base / "stats.txt"
        q = base / "overwrite.txt"
        try:
            p.write_bytes(b"a\nb\nc\n")
            res = registry.dispatch("fs_edit", {"path": str(p), "old": "b", "new": "b\nb2"})
            assert res.get("ok"), res
            assert (res.get("lines_added"), res.get("lines_removed")) == (1, 0), res
            q.write_bytes(b"l1\nl2\nl3\n")
            res2 = registry.dispatch("fs_write", {"path": str(q), "content": "l1\nl2\nl4\nl5\n"})
            assert res2.get("ok"), res2
            assert (res2.get("lines_added"), res2.get("lines_removed")) == (2, 1), res2

            from app.core.agent import Agent

            agent = Agent.__new__(Agent)
            agent._changes = {
                "/x/a": {"path": "/x/a", "name": "a", "added": 10, "removed": 1},
                "/x/b": {"path": "/x/b", "name": "b", "added": 5, "removed": 1},
                "/x/c": {"path": "/x/c", "name": "c", "added": 1, "removed": 1},
                "/x/d": {"path": "/x/d", "name": "d", "added": 3, "removed": 0},
            }
            seen = []
            agent._flush_changes(seen.append)
            evt = seen[0]
            assert evt["total"] == 4 and evt["more"] == 1, evt
            assert [i["name"] for i in evt["items"]] == ["a", "b", "d"], evt
            assert (evt["added"], evt["removed"]) == (19, 3), evt
            return "增删行数准确，只推送改动最大的 3 个"
        finally:
            for path in (p, q):
                path.unlink(missing_ok=True)
            try:
                base.rmdir()
            except OSError:
                pass

    def terminal_shells():
        """终端类型探测：至少提供 PowerShell / CMD，装了 Git Bash 时也能真正跑起来。"""
        from app.core.term import TerminalHub, shell_list

        items = shell_list()
        ids = [s["id"] for s in items]
        assert "powershell" in ids and "cmd" in ids, ids
        assert all(s.get("label") and s.get("badge") and s.get("argv") for s in items), items
        if "gitbash" not in ids:
            return "终端类型：" + "/".join(ids)

        events = []
        hub = TerminalHub(events.append)
        res = hub.start("gitbash", str(config.output_dir), 100, 24)
        assert res.get("ok"), res
        sid = res["id"]
        try:
            time.sleep(1.5)
            hub.write(sid, "echo NEXUS_GIT_OK\n")
            deadline = time.time() + 10
            text = ""
            while time.time() < deadline:
                time.sleep(0.4)
                text = "".join(e.get("data") or "" for e in events
                               if e.get("type") == "term_data")
                if "NEXUS_GIT_OK" in text:
                    break
            assert "NEXUS_GIT_OK" in text, text[-200:]
            return "终端类型：" + "/".join(ids)
        finally:
            hub.close(sid)
            assert hub.count() == 0

    def terminal_shell():
        """真实伪终端：能启动 PowerShell、写入命令、缩放并关闭。"""
        from app.core.term import TerminalHub

        events = []
        hub = TerminalHub(events.append)
        res = hub.start("powershell", str(config.output_dir), 100, 24)
        assert res.get("ok"), res
        sid = res["id"]
        try:
            deadline = time.time() + 10
            wrote = False
            text = ""
            while time.time() < deadline:
                if not wrote:
                    time.sleep(1.0)
                    hub.write(sid, "echo NEXUS_TERM_OK\r\n")
                    wrote = True
                else:
                    time.sleep(0.4)
                text = "".join(e.get("data") or "" for e in events
                               if e.get("type") == "term_data")
                if "NEXUS_TERM_OK" in text.replace("\r", ""):
                    break
            assert "NEXUS_TERM_OK" in text.replace("\r", ""), text[-200:]
            assert hub.resize(sid, 120, 30).get("ok")
            return "PowerShell 伪终端可启动、写入、缩放"
        finally:
            hub.close(sid)
            assert hub.count() == 0

    def tool_payload():
        from app.core.tool_results import page_payload

        result = {"ok": True, "output": "x" * 20000, "items": list(range(100))}
        text = page_payload(result, 123, limit=4000)
        obj = json.loads(text)
        assert obj.get("paged") is True and obj.get("result_ref") == "123"
        assert obj.get("has_more") is True and obj.get("next_offset") == 4000
        small = json.loads(page_payload({"ok": True, "output": "ok"}, 124))
        assert small.get("result_ref") == "124"

        # 必须走真实注册与 dispatch：工具由插件适配器注册，不能假定 reg 有
        # current_context；同时验证会话隔离与参数错误提示。
        sid = store.create_session("结果回读")
        other_sid = store.create_session("其他会话")
        message_id = store.add_message(sid, "tool", "R" * 30000)
        token = registry.use_context({"session_id": sid})
        try:
            first = registry.dispatch("tool_output_read", {
                "result_ref": str(message_id), "offset": 0, "limit": 12000})
            second = registry.dispatch("tool_output_read", {
                "result_ref": str(message_id), "offset": first.get("next_offset"),
                "limit": 12000})
            bad = registry.dispatch("tool_output_read", {
                "result_ref": str(message_id), "offset": "bad"})
        finally:
            registry.reset_context(token)
        assert first.get("ok") and first.get("has_more"), first
        assert second.get("ok") and second.get("end") == 24000, second
        assert not bad.get("ok") and "整数" in bad.get("error", ""), bad
        token = registry.use_context({"session_id": other_sid})
        try:
            cross = registry.dispatch("tool_output_read", {
                "result_ref": str(message_id), "session_id": sid})
        finally:
            registry.reset_context(token)
        assert not cross.get("ok"), cross
        store.delete_session(sid)
        store.delete_session(other_sid)
        return "长结果分页、真实上下文回读、非法参数提示和跨会话隔离正常"

    def long_task():
        """不设固定轮次上限：连续 10 轮工具调用后仍能正常收尾。"""
        from app.core import llm as llm_mod
        from app.core.agent import Agent

        sid = store.create_session("长任务自检", "supervised")
        old_key = config.api_key
        original = llm_mod.LLMClient.chat
        config.set_api_key("selftest-key")
        state = {"rounds": 0}

        def fake_chat(self, messages, tools=None, cancel=None, on_delta=None,
                      on_reasoning=None, on_retry=None):
            state["rounds"] += 1
            if state["rounds"] >= 11:
                return {"text": "长任务完成", "tool_calls": []}
            return {"text": "", "tool_calls": [{"id": f"call_{state['rounds']}", "function": {
                "name": "fs_list",
                "arguments": json.dumps({"dir": str(config.output_dir),
                                         "pattern": f"*.md{state['rounds']}"})}}]}

        llm_mod.LLMClient.chat = fake_chat
        try:
            events = []
            Agent(config, store, safety, registry).run(sid, "长任务自检",
                                                       on_event=events.append)
            # V4 的零改动交付门禁会把"只读不动手"的收尾打回一次，因此轮次允许 +1。
            assert state["rounds"] >= 11, f"只跑了 {state['rounds']} 轮"
            assert not any(e.get("type") == "error" for e in events), events[-3:]
            assert any(e.get("type") == "assistant_done" and "完成" in (e.get("text") or "")
                       for e in events)
            return "连续 10 轮工具调用后正常收尾"
        finally:
            llm_mod.LLMClient.chat = original
            config.set_api_key(old_key or "")
            store.delete_session(sid)

    def assistant_profile():
        import base64
        import io

        from PIL import Image

        from app.core import avatar as avatar_store
        from app.core.prompts import build_system_prompt

        base = config.output_dir / "_selftest_avatar"
        base.mkdir(parents=True, exist_ok=True)
        old_name = config.get("ui.assistant_name")
        old_profile = config.get("ui.profile")
        try:
            buf = io.BytesIO()
            Image.new("RGB", (4, 4), (65, 118, 230)).save(buf, "PNG")
            data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
            version = avatar_store.save(base, data_url)
            assert version > 0
            assert avatar_store.data_url(base).startswith("data:image/png;base64,")
            avatar_store.clear(base)
            assert avatar_store.data_url(base) == ""

            config.set("ui.assistant_name", "小N")
            profile = dict(old_profile or {})
            profile["name"] = "小林"
            config.set("ui.profile", profile)
            prompt = build_system_prompt(config)
            assert "小N" in prompt and "小林" in prompt
            return "头像裁切/清除与助手身份提示词正常"
        finally:
            config.set("ui.assistant_name", old_name or "Nexus")
            config.set("ui.profile", old_profile or {})
            avatar_store.clear(base)
            try:
                base.rmdir()
            except OSError:
                pass

    def scheduler_store():
        due_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 60))
        sid = store.add_schedule("自检定时任务", "检查网络", 0, due_time, once=1, session_id=7)
        try:
            items = store.list_schedules(10)
            row = next(i for i in items if i["id"] == sid)
            assert row["once"] == 1 and row["session_id"] == 7, row
            due = store.due_schedules(time.strftime("%Y-%m-%d %H:%M:%S"))
            assert any(i["id"] == sid for i in due)
            store.mark_schedule_run(sid, "", "自检完成")
            assert store.set_schedule_enabled(sid, False)
            assert not any(i["id"] == sid for i in store.due_schedules(
                time.strftime("%Y-%m-%d %H:%M:%S")))
            return "定时任务一次性/延时/到期查询正常"
        finally:
            store.delete_schedule(sid)

    def skills_library():
        import shutil as _shutil

        from app.core import skills as _skills
        from app.core.config import Config as _Config
        from app.core.prompts import build_system_prompt as _bsp

        base = config.output_dir / "_selftest_skills"
        _shutil.rmtree(base, ignore_errors=True)
        base.mkdir(parents=True, exist_ok=True)
        try:
            cfg2 = _Config(base)
            book = _skills.Skills(cfg2)
            items = book.list()
            assert len(items) >= 5, f"内置技能不足：{len(items)}"
            assert all(i["enabled"] for i in items), items
            ids = {i["id"] for i in items}
            assert "computer-use" in ids, ids
            assert "desktop-control" not in ids and "model-computer" not in ids, ids
            body = book.get("computer-use")["body"]
            assert "ui_map" in body, "Computer Use 手册需说明 ui_map 深组件树"
            assert "ui_inspect" in body, "Computer Use 手册需说明点击前 ui_inspect 探测"
            assert "普通截图工具" in body, "Computer Use 手册需说明 screenshot_capture 是普通工具"
            assert "desktop_cli" in body and "computer_ui_windows" in body, \
                "Computer Use 手册需同时包含真实桌面命令行与模型电脑部分"
            saved = book.save({"name": "自检技能", "description": "自检用",
                               "when_to_use": "自检时", "body": "今天是 {{date}}，称呼 {{user}}。"})
            assert saved.get("ok"), saved
            sid = saved["skill"]["id"]
            assert "{{date}}" not in book.render(book.get(sid)["body"])
            assert book.set_enabled(sid, False).get("ok")
            assert not any(c["id"] == sid for c in book.catalog())
            assert book.delete(sid).get("ok") and not book.get(sid)
            assert not book.delete("weekly-report").get("ok")
            prompt = _bsp(cfg2, book.catalog(), [], None)
            assert "Available skills" in prompt and "skill_use" in prompt
            # 电脑控制提示词改为按需加载：系统提示只保留触发指引
            assert "## On-demand guides" in prompt
            assert 'skill_use(id="computer-use")' in prompt
            assert "desktop-control" not in prompt and "model-computer" not in prompt
            assert "## Model computer" not in prompt and "## Computer control" not in prompt
            used = registry.dispatch("skill_use", {"id": "weekly-report"})
            assert used.get("ok") and used.get("content"), used
            return f"内置 {len(items)} 个，创建/停用/删除与提示词注入正常"
        finally:
            _shutil.rmtree(base, ignore_errors=True)

    def memory_store():
        import shutil as _shutil

        from app.core.config import Config as _Config
        from app.core.prompts import build_system_prompt as _bsp
        from app.core.store import Store as _Store

        base = config.output_dir / "_selftest_memory"
        _shutil.rmtree(base, ignore_errors=True)
        base.mkdir(parents=True, exist_ok=True)
        store2 = None
        try:
            cfg2 = _Config(base)
            store2 = _Store(cfg2.db_path, cfg2.box)
            from app.core.memory import MemoryBook

            book = MemoryBook(cfg2.dir, cfg2.box)
            book.append("用户偏好简洁回答", "preference")
            book.append("用户偏好简洁回答", "preference")
            assert book.read().count("用户偏好简洁回答") == 1, "相同内容未去重"
            book.save("# 长期记忆\n\n## 偏好\n- 用户喜欢先给结论\n")
            prompt = _bsp(cfg2, [], None, None)
            assert "用户喜欢先给结论" not in prompt, "记忆不应预加载进系统提示"
            assert "memory_read" in prompt, "缺少按需读取记忆的指引"
            assert "COMPLETE revised Markdown document" in prompt
            content, removed = book.forget("用户喜欢先给结论")
            assert removed == 1 and "用户喜欢先给结论" not in content
            book.clear()
            cfg2.set("memory.enabled", False)
            assert "memory_read" not in _bsp(cfg2, [], None, None)
            return "记忆不预加载、按需读取指引与整文档保存/删除正常"
        finally:
            if store2:
                store2.close()
            _shutil.rmtree(base, ignore_errors=True)

    def encrypted_backup():
        import shutil as _shutil
        import tempfile as _tempfile
        import zipfile

        from app.core.backup import (
            PasswordError, apply_pending_import, create_backup,
            inspect_backup, prepare_import,
        )
        from app.core.config import Config as _Config
        from app.core.memory import MemoryBook
        from app.core.store import Store as _Store

        base = Path(_tempfile.mkdtemp(prefix="nexus-backup-selftest-"))
        source = base / "source"
        target = base / "target"
        package = base / "backup.nxbackup"
        store2 = None
        target_store = None
        try:
            cfg2 = _Config(source)
            cfg2.set_provider_key("deepseek", "sk-selftest-secret", save=True)
            store2 = _Store(cfg2.db_path, cfg2.box)
            sid = store2.create_session("backup-title")
            store2.add_message(sid, "user", "完整原文-不应截断-" * 200)
            store2.add_usage_event({
                "input": 100, "output": 20, "cache_read": 30,
                "cache_write": 10, "total": 160,
            }, session_id=sid, kind="compaction", model="test-model")
            MemoryBook(cfg2.dir, cfg2.box).save("# 长期记忆\n\n- 备份恢复测试\n")
            (source / "skills" / "demo").mkdir(parents=True)
            (source / "skills" / "demo" / "SKILL.md").write_text(
                "# demo\nbackup", encoding="utf-8")
            store2.close()
            store2 = None
            result = create_backup(source, package, "correct horse battery staple", config=cfg2)
            assert result["ok"] and package.stat().st_size > 200, result
            with zipfile.ZipFile(package) as archive:
                assert len(archive.namelist()) == 1, archive.namelist()
                assert b"backup-title" not in archive.read(archive.namelist()[0])
                assert b"sk-selftest-secret" not in archive.read(archive.namelist()[0])
            try:
                inspect_backup(package, "wrong password battery staple")
                raise AssertionError("错误密码竟然通过")
            except PasswordError:
                pass
            manifest = inspect_backup(package, "correct horse battery staple")
            assert "nexus.db" in manifest["files"] and manifest["provider_keys"], manifest.keys()
            prepared = prepare_import(target, package, "correct horse battery staple")
            assert prepared["restart_required"], prepared
            # 模拟新进程在 Config/Store 初始化前应用待导入数据。
            applied = apply_pending_import(target)
            assert applied and applied["ok"], applied
            cfg3 = _Config(target)
            assert cfg3.provider_key("deepseek") == "sk-selftest-secret"
            target_store = _Store(cfg3.db_path, cfg3.box)
            sessions = target_store.list_sessions()
            assert len(sessions) == 1 and sessions[0]["title"] == "backup-title", sessions
            rows = target_store.messages(sid)
            assert "完整原文-不应截断-" * 200 in rows[0]["content"]
            summary = target_store.usage_summary()
            assert summary["groups"][0]["total"] == 160, summary
            target_store.clear_all_sessions()
            assert target_store.usage_summary()["groups"][0]["total"] == 160
            assert "备份恢复测试" in MemoryBook(cfg3.dir, cfg3.box).read()
            assert (target / "skills" / "demo" / "SKILL.md").is_file()
            assert not (target / ".import-pending").exists()
            return "Argon2id/AES-GCM、错误密码拒绝、全文与 API Key 跨账户恢复正常"
        finally:
            if store2:
                store2.close()
            if target_store:
                target_store.close()
            _shutil.rmtree(base, ignore_errors=True)

    def backup_rollback_guard():
        import shutil as _shutil
        import sqlite3 as _sqlite3
        import tempfile as _tempfile

        import app.core.backup as backup_mod
        from app.core.config import Config as _Config
        from app.core.memory import MemoryBook
        from app.core.store import Store as _Store

        base = Path(_tempfile.mkdtemp(prefix="nexus-import-guard-"))
        source = base / "source"
        target = base / "target"
        package = base / "good.nxbackup"
        source_store = None
        target_store = None
        try:
            cfg1 = _Config(source)
            source_store = _Store(cfg1.db_path, cfg1.box)
            sid = source_store.create_session("from-backup")
            source_store.add_message(sid, "user", "backup", None)
            source_store.close()
            source_store = None
            backup_mod.create_backup(source, package, "correct horse battery staple")

            # 结构合法但缺少必要表的数据库必须在准备阶段被拒绝。
            bad = base / "bad"
            bad_cfg = _Config(bad)
            conn = _sqlite3.connect(str(bad / "nexus.db"))
            conn.execute("CREATE TABLE unrelated(id INTEGER)")
            conn.commit()
            conn.close()
            bad_package = base / "bad.nxbackup"
            backup_mod.create_backup(bad, bad_package, "correct horse battery staple",
                                     config=bad_cfg)
            try:
                backup_mod.prepare_import(base / "bad-target", bad_package,
                                           "correct horse battery staple")
                raise AssertionError("缺少必要表的备份竟然通过验证")
            except backup_mod.BackupError:
                pass

            cfg2 = _Config(target)
            target_store = _Store(cfg2.db_path, cfg2.box)
            old_sid = target_store.create_session("before-import")
            target_store.close()
            target_store = None
            backup_mod.prepare_import(target, package, "correct horse battery staple")

            real_replace = backup_mod.os.replace
            from app.core.config import Config as RealConfig

            real_save = RealConfig.save

            def flaky_replace(src, dst):
                if (Path(src).name.startswith(".nexus-restore-")
                        and Path(dst) == target / "nexus.db"):
                    raise OSError("injected locked database")
                return real_replace(src, dst)

            def failing_save(self):
                raise OSError("injected config save failure")

            backup_mod.os.replace = flaky_replace
            RealConfig.save = failing_save
            try:
                result = backup_mod.apply_pending_import(target)
            finally:
                backup_mod.os.replace = real_replace
                RealConfig.save = real_save
            assert result and result.get("rollback_incomplete"), result
            backup_dir = Path(result["backup"])
            assert (backup_dir / "nexus.db").is_file(), "旧库唯一副本被删除"
            assert (target / ".import-transaction.json").is_file()

            recovered = backup_mod.apply_pending_import(target)
            assert recovered and recovered.get("rolled_back"), recovered
            cfg3 = _Config(target)
            target_store = _Store(cfg3.db_path, cfg3.box)
            titles = [row["title"] for row in target_store.list_sessions()]
            assert titles == ["before-import"], titles
            assert not (target / ".import-transaction.json").exists()

            # 成功导入后，旧回滚记录只能用于紧接着的首次启动。主动提交后，
            # 即使人为留下记录，也不能在未来的无关故障中覆盖新数据。
            backup_mod.commit_import(target)
            assert not (target / ".import-last.json").exists()
            (target / ".import-last.json").write_text(json.dumps({
                "pending_once": False, "rollback": str(backup_dir),
            }), encoding="utf-8")
            stale = backup_mod.rollback_last_import(target)
            assert stale.get("ignored"), stale

            # 失败回滚必须删除“导入新写入、旧数据中不存在”的记忆等文件，
            # 不能只还原旧文件而让新密文残留。
            target2 = base / "target2"
            cfg4 = _Config(target2)
            target2_store = _Store(cfg4.db_path, cfg4.box)
            target2_store.create_session("old-only")
            target2_store.close()
            backup_mod.prepare_import(target2, package, "correct horse battery staple")
            real_save2 = RealConfig.save

            def failing_save2(self):
                MemoryBook(self.dir, self.box).save("# 不应残留的新记忆\n")
                raise OSError("injected save failure after new memory")

            RealConfig.save = failing_save2
            try:
                failed_result = backup_mod.apply_pending_import(target2)
            finally:
                RealConfig.save = real_save2
            assert failed_result and failed_result.get("rolled_back"), failed_result
            assert not (target2 / "memory.dat").exists(), "回滚后残留导入的新记忆"
            cfg5 = _Config(target2)
            assert MemoryBook(cfg5.dir, cfg5.box).read() == ""
            target2_store = _Store(cfg5.db_path, cfg5.box)
            assert [s["title"] for s in target2_store.list_sessions()] == ["old-only"]
            target2_store.close()
            return "坏库拒绝；回滚占用保护、新增文件清理与一次性回滚窗口正常"
        finally:
            backup_mod.os.replace = getattr(backup_mod.os, "replace")
            if source_store:
                source_store.close()
            if target_store:
                target_store.close()
            _shutil.rmtree(base, ignore_errors=True)

    def workspace_flow():
        import shutil as _shutil

        from app.core.config import Config as _Config
        from app.core.safety import Safety as _Safety
        from app.core.safety import reset_workspace, set_workspace
        from app.core.store import Store as _Store

        base = config.output_dir / "_selftest_workspace"
        _shutil.rmtree(base, ignore_errors=True)
        ws = (base / "proj").resolve()
        ws.mkdir(parents=True, exist_ok=True)
        store2 = None
        try:
            cfg2 = _Config(base)
            store2 = _Store(cfg2.db_path, cfg2.box)
            sid = store2.create_session("ws", "supervised", str(ws))
            session = store2.get_session(sid)
            assert session and session["workspace"] == str(ws), session
            assert not store2.set_session_workspace(sid, str(base)), "已锁定的工作区被改写"
            sid2 = store2.create_session("no-ws", "supervised")
            assert store2.set_session_workspace(sid2, str(ws))
            safety2 = _Safety(cfg2)
            token = set_workspace(str(ws))
            try:
                target = safety2.resolve("a.txt", for_write=True)
                assert target.parent == ws, target
                assert ws in safety2.write_roots()
            finally:
                reset_workspace(token)
            fallback = safety2.resolve("a.txt", for_write=True)
            assert fallback.parent == cfg2.output_dir.resolve(), fallback
            return "工作区创建/锁定/默认目录与沙箱生效"
        finally:
            if store2:
                store2.close()
            _shutil.rmtree(base, ignore_errors=True)

    def token_meter():
        import shutil as _shutil

        from app.core.config import Config as _Config
        from app.core.store import Store as _Store

        base = config.output_dir / "_selftest_tokens"
        _shutil.rmtree(base, ignore_errors=True)
        base.mkdir(parents=True, exist_ok=True)
        store2 = None
        try:
            cfg2 = _Config(base)
            store2 = _Store(cfg2.db_path, cfg2.box)
            agent2 = Agent(cfg2, store2, Safety(cfg2, store2), registry)
            sid = store2.create_session("计量")
            empty = agent2.context_usage(sid)
            assert empty["used"] > 4000, empty
            cats = ("files", "conversation", "tools", "prompt", "summary")
            assert set(empty["breakdown"]) == set(cats), empty
            assert empty["breakdown"]["prompt"] > 0, empty
            assert empty["breakdown"]["tools"] > 0, empty
            assert sum(empty["breakdown"].values()) == empty["used"], empty
            system_tokens, tools_tokens, envelope, _core = agent2._fixed_cost("")
            # 工具数量增长后本地固定开销已超过 10K，测试用量必须高于该值，
            # 否则实现会按既有规则认定供应商少报并回退到 estimate。
            store2.add_message(sid, "user", "你好")
            store2.add_message(sid, "assistant", "好的", {
                "usage": {"input": 20000, "output": 50, "cache_read": 2000,
                          "cache_write": 0, "total": 22050},
                "envelope": envelope, "surface": system_tokens,
                "tools": tools_tokens, "estimate": empty["used"],
            })
            used = agent2.context_usage(sid)
            assert used["source"] == "usage", used
            assert used["used"] >= 20000, used
            assert sum(used["breakdown"].values()) == used["used"], used
            cfg2.set("llm.model", "selftest-other-model")
            fallback = agent2.context_usage(sid)
            assert fallback["source"] == "estimate", fallback
            assert sum(fallback["breakdown"].values()) == fallback["used"], fallback
            return "五类上下文分解与真实 usage 锚点均计入"
        finally:
            if store2:
                store2.close()
            _shutil.rmtree(base, ignore_errors=True)

    def current_instruction_once():
        import shutil as _shutil
        import tempfile as _tempfile

        from app.core.config import Config as _Config
        from app.core.llm import LLMError, Cancelled
        from app.core.store import Store as _Store

        base = Path(_tempfile.mkdtemp(prefix="nexus-current-once-"))
        store2 = None
        try:
            cfg2 = _Config(base)
            store2 = _Store(cfg2.db_path, cfg2.box)
            agent2 = Agent(cfg2, store2, Safety(cfg2, store2), registry)
            sid = store2.create_session("当前指令唯一性")
            store2.add_message(sid, "user", "历史问题")
            store2.add_message(sid, "assistant", "历史回答")
            current_id = store2.add_message(sid, "user", "本轮唯一指令")
            history = agent2._history(sid)
            users = [item for item in history if item.get("role") == "user"
                     and item.get("content") == "本轮唯一指令"]
            assert len(users) == 1, history
            assert sum(1 for item in history if item.get("role") == "user"
                       and item.get("content") == "历史问题") == 1, history

            cfg2.set("ui.context_limit", 1024)
            summarized = []

            def fake_summarize(previous, rows, session_id=0):
                summarized.extend(rows)
                return "交接摘要：保留历史，不包含本轮指令"

            agent2._summarize = fake_summarize
            compressed = agent2._history(sid, base_tokens=600)
            current = [item for item in compressed if item.get("role") == "user"
                       and item.get("content") == "本轮唯一指令"]
            assert len(current) == 1, compressed
            assert all("本轮唯一指令" not in str(row.get("content") or "")
                        for row in summarized), "当前指令不得进入本次摘要输入"
            summary, upto = store2.get_session_summary(sid)
            assert upto < current_id, (upto, current_id)
            assert "交接摘要" in summary

            # 空白交接不得推进游标；取消必须按 Cancelled 传播且保留原文。
            def empty_complete(client, messages, **kwargs):
                return ("   ", None)
            from app.core.llm import LLMClient as _LLMClient
            original_complete = _LLMClient.complete
            _LLMClient.complete = empty_complete
            try:
                try:
                    Agent._summarize(agent2, "", [{"role": "user", "content": "x"}], sid)
                    raise AssertionError("空白交接必须拒绝")
                except LLMError:
                    pass
            finally:
                _LLMClient.complete = original_complete

            cfg2.set("ui.context_limit", 1024)
            sid2 = store2.create_session("压缩取消")
            store2.add_message(sid2, "user", "历史" * 100)
            store2.add_message(sid2, "assistant", "回答" * 100)
            store2.add_message(sid2, "user", "当前指令")

            def cancelled_summary(previous, rows, session_id=0):
                raise Cancelled(partial="partial")

            agent2._summarize = cancelled_summary
            try:
                agent2._history(sid2, base_tokens=600)
                raise AssertionError("压缩取消应传播 Cancelled")
            except Cancelled:
                pass
            empty_summary, empty_upto = store2.get_session_summary(sid2)
            assert empty_upto == 0 and not empty_summary
            return "普通/压缩历史只保留一份当前指令；空白交接与取消不推进游标"
        finally:
            if store2:
                store2.close()
            _shutil.rmtree(base, ignore_errors=True)

    def prompt_library():
        import shutil as _shutil

        from app.core.config import Config as _Config
        from app.core.prompt_library import PromptBook
        from app.core.prompts import build_system_prompt as _bsp

        base = config.output_dir / "_selftest_prompts"
        _shutil.rmtree(base, ignore_errors=True)
        base.mkdir(parents=True, exist_ok=True)
        try:
            cfg2 = _Config(base)
            book = PromptBook(cfg2)
            first = book.save({"name": "风格", "body": "# 规则\n\n- 先给结论\n- 日期 {{date}}"})
            second = book.save({"name": "格式", "body": "表格优先"})
            assert first.get("ok") and second.get("ok"), (first, second)
            assert len(book.list()) == 2
            prompt = _bsp(cfg2, [], [], None, book.enabled())
            assert "## System prompt: 风格" in prompt and "先给结论" in prompt
            assert "{{date}}" not in prompt
            assert book.set_enabled(first["prompt"]["id"], False).get("ok")
            assert len(book.enabled()) == 1
            assert "## System prompt: 风格" not in _bsp(cfg2, [], [], None, book.enabled())
            cfg2.set("prompt.extra", "旧版附加规则")
            migrated = PromptBook(cfg2)
            assert any("旧版附加规则" in item["body"] for item in migrated.list())
            assert not cfg2.get("prompt.extra")
            assert book.delete(second["prompt"]["id"]).get("ok")
            from app.core.naming import suggest_name

            assert suggest_name(cfg2, "# 周报整理\n每周五整理工作", "prompt") == "周报整理"
            assert suggest_name(cfg2, "请始终用中文回答", "prompt") == "请始终用中文回答"
            return "提示词创建/启停/删除、旧版迁移、自动命名与注入正常"
        finally:
            _shutil.rmtree(base, ignore_errors=True)

    def plugin_manifest():
        import shutil as _shutil
        import tempfile as _tempfile

        from app.core.plugins.manifest import (PluginError, load_manifest,
                                               version_satisfies)

        root = Path(_tempfile.mkdtemp(prefix="nexus-plugin-manifest-"))
        try:
            (root / "plugin.json").write_text(json.dumps({
                "api": 1,
                "id": "com.selftest.manifest",
                "name": "清单自检",
                "version": "1.0.0",
                "entry": "main.py",
                "tools": [{
                    "name": "manifest_ping",
                    "description": "ping",
                    "parameters": {"type": "object", "properties": {}},
                    "read_only": True,
                }],
                "skills": [{"id": "ping", "name": "Ping", "body": "ping"}],
                "ui": [{
                    "id": "smoke",
                    "label": "界面自检",
                    "css_body": ".nexus-selftest { color: red; }",
                    "js_body": "NexusUI.onCleanup(function () {});",
                }],
            }, ensure_ascii=False), encoding="utf-8")
            (root / "main.py").write_text(
                "def tool_manifest_ping(args, ctx):\n    return {'ok': True}\n",
                encoding="utf-8")
            item = load_manifest(root)
            assert item.id == "com.selftest.manifest"
            assert item.tools[0]["name"] == "manifest_ping"
            assert item.skills[0]["id"] == "ping"
            assert item.ui[0]["id"] == "smoke" and "NexusUI" in item.ui[0]["js"]
            assert item.contribution_count["ui"] == 1
            assert version_satisfies(">=0.1.0") and not version_satisfies(">=99.0")
            from app.core.plugins.manifest import folder_id

            assert folder_id("My Cool Mod") == "my-cool-mod"
            assert folder_id("中文插件").startswith("mod-")
            nid = root / "no-id"
            nid.mkdir()
            (nid / "plugin.json").write_text(json.dumps(
                {"name": "无 id 插件"}, ensure_ascii=False), encoding="utf-8")
            (nid / "main.py").write_text("", encoding="utf-8")
            loose = load_manifest(nid)
            assert loose.id == "no-id" and loose.name == "无 id 插件", loose

            bad = root / "bad"
            bad.mkdir()
            (bad / "plugin.json").write_text(json.dumps({
                "api": 1, "id": "Bad ID", "name": "bad", "version": "1",
                "entry": "main.py",
            }), encoding="utf-8")
            (bad / "main.py").write_text("", encoding="utf-8")
            try:
                load_manifest(bad)
            except PluginError:
                pass
            else:
                raise AssertionError("非法 id 没有被拒绝")

            traversal = root / "traversal"
            traversal.mkdir()
            (traversal / "plugin.json").write_text(json.dumps({
                "api": 1, "id": "com.selftest.traversal", "name": "bad",
                "version": "1", "entry": "../x.py",
            }), encoding="utf-8")
            try:
                load_manifest(traversal)
            except PluginError:
                pass
            else:
                raise AssertionError("路径穿越没有被拒绝")
            return "清单字段、非法 id、路径穿越与版本约束正常"
        finally:
            _shutil.rmtree(root, ignore_errors=True)

    def plugin_builtin():
        from app.core.scheduler import Scheduler
        from app.core.tools import exclude_for

        origins = {tool.origin for tool in registry.tools()}
        assert {"core-default", "core-desktop"} <= origins, origins
        assert registry.get("fs_read") is not None
        assert registry.get("fs_write") is not None
        assert registry.get("shell_run") is not None
        creator = registry.plugins._record("core-plugin-creator")
        has_creator = bool(creator and creator.enabled)
        if has_creator:
            create = registry.get("plugin_create")
            assert create is not None and create.needs_confirm
            assert registry.get("plugin_reload") is not None
            assert registry.get("plugin_api") is not None
            assert registry.get("plugin_detail") is not None
            assert any(item["id"] == "core-plugin-creator:plugin-authoring"
                       for item in registry.plugins.skills())
        default = registry.plugins._record("core-default")
        assert default is not None and default.manifest.protected
        denied = registry.plugins.disable("core-default")
        assert not denied.get("ok") and "不能停用" in denied.get("error", ""), denied
        removed = registry.plugins.uninstall("core-default")
        assert not removed.get("ok"), removed
        safe = exclude_for("safe", registry)
        assert "fs_write" in safe and "plugin_create" in safe, safe
        scheduler = Scheduler(config, store, safety, registry)
        registry.plugins.attach_service("scheduler", scheduler)
        assert registry.get("schedule_task") is not None
        usage_record = registry.plugins._record("core-usage")
        has_usage = bool(usage_record and usage_record.enabled)
        if has_usage:
            assert registry.get("usage_report") is not None
            assert registry.get("provider_balance") is not None
            usage = registry.plugins.call_tool("core-usage", "usage_report", {})
            assert usage.get("ok") and usage["current"]["provider"], usage
            assert "tokens" in usage["session"] and "cost" in usage["overall"], usage
            command = registry.plugins.run_command("core-usage", "usage", {})
            assert command.get("ok") and "当前会话" in command.get("output", ""), command
            panel = registry.plugins.panel("core-usage", "main")
            assert panel.get("ok") and "token" in panel.get("html", "").lower(), panel
            meta = registry.plugins.panel_meta("core-usage", "main")
            assert meta and meta["toolbar"] and meta["width"] >= 600, meta
            buttons = [p for p in registry.plugins.panels() if p.get("toolbar")]
            assert any(p["plugin_id"] == "core-usage" and p["id"] == "main"
                       for p in buttons), buttons
        return (f"{len(registry.names())} 个工具来自默认、桌面"
                + ("、插件创作" if has_creator else "")
                + ("与用量插件" if has_usage else "")
                + "；插件创作技能、定时任务与插件热加载已就绪")

    def plugin_authoring_api():
        """插件创作接口必须对模型完整可见：API 速查、插件详情、技能正文不截断。"""
        from app.core.agent import DOC_RESULT_CHARS, _tool_content

        creator = registry.plugins._record("core-plugin-creator")
        if not creator or not creator.enabled:
            return "插件创作插件未启用，跳过"
        api = registry.dispatch("plugin_api", {"section": "manifest"})
        assert api.get("ok"), api
        assert "plugin.json" in api.get("output", ""), api
        assert {"manifest", "tools", "hooks", "panels", "ui", "limits"} <= set(
            api.get("sections") or []), api.get("sections")
        assert registry.dispatch("plugin_api", {"section": "tools"}).get("ok")
        everything = registry.dispatch("plugin_api", {"section": "all"})
        assert everything.get("ok"), everything
        assert len(everything.get("output") or "") > 5000, everything
        bad = registry.dispatch("plugin_api", {"section": "nope"})
        assert not bad.get("ok"), bad
        detail = registry.dispatch("plugin_detail", {"id": "core-plugin-creator"})
        assert detail.get("ok"), detail
        assert "plugin_create" in detail.get("output", ""), detail
        panel = registry.plugins.panel("core-plugin-creator", "main")
        assert panel.get("ok") and "PLUGIN CREATOR" in panel.get("html", ""), panel
        assert any(p.get("plugin_id") == "core-plugin-creator" and p.get("id") == "main"
                   for p in registry.plugins.panels() if p.get("toolbar")), \
            registry.plugins.panels()
        body = "插件正文" * 4000
        payload = _tool_content({"ok": True, "content": body},
                                limit=DOC_RESULT_CHARS,
                                keep={"content": DOC_RESULT_CHARS - 2000})
        assert json.loads(payload).get("content") == body, "技能正文被截断"
        return "插件 API 速查、详情与长技能正文均完整可见"

    def plugin_gamefolder():
        """插件文件夹：目录放进 Plugins 即自动发现、启用，删除即注销。"""
        import shutil as _shutil

        folder = registry.plugins.user_dir / "selftest-game-folder"
        _shutil.rmtree(folder, ignore_errors=True)
        registry.plugins._sync_hot_sig()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            (folder / "plugin.json").write_text(json.dumps({
                "name": "放入即用自检",
                "tools": [{
                    "name": "game_ping",
                    "description": "放入即用自检",
                    "parameters": {"type": "object", "properties": {}},
                    "read_only": True,
                }],
            }, ensure_ascii=False), encoding="utf-8")
            (folder / "main.py").write_text(
                "def tool_game_ping(args, ctx):\n"
                "    return {'ok': True, 'output': 'game'}\n",
                encoding="utf-8")
            registry.plugins._hot_reload_tick()
            record = registry.plugins._record("selftest-game-folder")
            assert record is not None, "未发现放入的插件"
            assert record.enabled, "放入文件夹后未自动启用"
            assert registry.get("game_ping") is not None, "自动启用后工具未注册"
            assert registry.dispatch("game_ping", {}) == {"ok": True, "output": "game"}
        finally:
            _shutil.rmtree(folder, ignore_errors=True)
        registry.plugins._hot_reload_tick()
        assert registry.get("game_ping") is None, "删除文件夹后工具未注销"
        assert registry.plugins._record("selftest-game-folder") is None, "移除记录残留"
        return "Plugins 放入自动发现/启用、删除自动注销正常"

    def workspace_panel():
        """右侧文件树与预览必须跟随会话工作区，而不是固定输出目录。"""
        import shutil as _shutil
        import tempfile as _tempfile

        from app.ui import NexusApi, NexusApp

        ws = Path(_tempfile.mkdtemp(prefix="nexus-ws-panel-"))
        sid = 0
        try:
            (ws / "note.md").write_text("hello workspace", encoding="utf-8")
            sid = store.create_session("工作区面板自检", "supervised", str(ws))

            class _FakeApp:
                pass

            fake = _FakeApp()
            fake.config = config
            fake.store = store
            fake.registry = registry
            fake.normalize_workspace = NexusApp.normalize_workspace
            api = NexusApi(fake)
            tree = api.workspace_tree({"session_id": sid})
            assert tree.get("ok"), tree
            assert Path(tree["root"]) == ws.resolve(), (tree.get("root"), ws)
            names = []

            def walk(items):
                for item in items or []:
                    names.append(item.get("name"))
                    walk(item.get("children"))

            walk(tree.get("items"))
            assert "note.md" in names, names
            preview = api.read_preview({
                "session_id": sid, "path": str(ws / "note.md"),
            })
            assert preview.get("ok") and "hello workspace" in preview.get("content", ""), preview
            saved = api.save_preview({
                "session_id": sid, "path": str(ws / "note.md"),
                "content": "hello updated",
            })
            assert saved.get("ok"), saved
        finally:
            if sid:
                store.delete_session(sid)
            _shutil.rmtree(ws, ignore_errors=True)
        return "文件树、预览与保存跟随会话工作区"

    def history_order():
        """历史回放必须取最近的完整消息，而不是最早 200 条。"""
        from app.ui import NexusApi, NexusApp

        sid = store.create_session("历史回放自检", "supervised")
        try:
            total = 260
            for i in range(total):
                store.add_message(
                    sid, "user" if i % 2 == 0 else "assistant", "msg-%d" % i, None)

            class _FakeApp:
                pass

            fake = _FakeApp()
            fake.config = config
            fake.store = store
            fake.registry = registry
            fake.normalize_workspace = NexusApp.normalize_workspace
            api = NexusApi(fake)
            first = api.history_get({"id": sid, "limit": 200})
            assert first.get("ok"), first
            assert first.get("total") == total, first.get("total")
            assert len(first.get("messages") or []) == 200, len(first.get("messages") or [])
            assert first.get("has_more") is True, first
            second = api.history_get({
                "id": sid, "before_id": first.get("oldest_id"), "limit": 200,
            })
            assert second.get("ok"), second
            assert len(second.get("messages") or []) == 60, len(second.get("messages") or [])
            assert second.get("has_more") is False, second
            rows = (second.get("messages") or []) + (first.get("messages") or [])
            assert len(rows) == total, len(rows)
            assert rows[0]["content"] == "msg-0", rows[0]
            assert rows[-1]["content"] == "msg-%d" % (total - 1), rows[-1]
            assert [r["id"] for r in rows] == sorted(r["id"] for r in rows)
        finally:
            store.delete_session(sid)
        return "历史分段提取 260 条，拼接后顺序正确"

    def plugin_subprocess():
        import shutil as _shutil
        import tempfile as _tempfile
        import zipfile as _zipfile

        from app.ui import NexusApi

        pid = "com.nexus.selftest"
        root = Path(_tempfile.mkdtemp(prefix="nexus-plugin-selftest-"))
        source = root / "source"
        source.mkdir()
        try:
            (source / "plugin.json").write_text(json.dumps({
                "api": 1,
                "id": pid,
                "name": "子进程自检",
                "version": "1.0.0",
                "description": "插件系统自检用",
                "author": "Nexus",
                "entry": "main.py",
                "activation": "on-demand",
                "permissions": ["tools", "skills", "prompts", "commands",
                                "panels", "hooks"],
                "tools": [{
                    "name": "echo_text",
                    "description": "回显文本",
                    "parameters": {"type": "object",
                                   "properties": {"text": {"type": "string"}}},
                    "read_only": True,
                }],
                "skills": [{"id": "echo", "name": "回显", "body": "回显正文"}],
                "prompts": [{"name": "rule", "body": "插件提示词"}],
                "commands": [{"name": "echo", "description": "回显命令"}],
                "panels": [{"id": "main", "title": "回显面板",
                            "path": "panel.html", "height": 360}],
                "hooks": ["tool_pre"],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            (source / "main.py").write_text(
                "def tool_echo_text(args, ctx):\n"
                "    return {'ok': True, 'output': str(args.get('text') or '')}\n\n"
                "def command_echo(args, ctx):\n"
                "    return {'ok': True, 'output': 'cmd:' + str(args.get('text') or '')}\n\n"
                "def on_tool_pre(event, ctx):\n"
                "    if event.get('name') == 'echo_text':\n"
                "        args = dict(event.get('args') or {})\n"
                "        args['text'] = str(args.get('text') or '') + '!'\n"
                "        return {'args': args}\n"
                "    return None\n",
                encoding="utf-8")
            (source / "panel.html").write_text(
                "<!DOCTYPE html><html><body><h1>Echo</h1></body></html>",
                encoding="utf-8")

            installed = registry.plugins.install(source)
            assert installed.get("ok") and not installed.get("enabled"), installed
            enabled = registry.plugins.enable(pid)
            assert enabled.get("ok"), enabled
            assert registry.get("echo_text") is not None, "启用后工具未注册"
            verdict = registry.plugins.hook("tool_pre", {
                "name": "echo_text", "args": {"text": "hi"},
            })
            assert verdict and verdict.get("args", {}).get("text") == "hi!", verdict
            out = registry.dispatch("echo_text", {"text": "hi!"})
            assert out == {"ok": True, "output": "hi!"}, out
            cmd = registry.plugins.run_command(pid, "echo", {"text": "x"})
            assert cmd.get("output") == "cmd:x", cmd
            assert any(item["id"] == pid + ":echo"
                       for item in registry.plugins.skills())
            assert any(item["plugin_id"] == pid
                       for item in registry.plugins.prompts())
            panels = registry.plugins.panels(pid)
            assert panels, "插件面板未注册"
            panel = registry.plugins.panel(pid, panels[0]["id"])
            assert panel.get("ok"), panel
            assert registry.plugins.panel_call(
                panel["token"], "storage.set", {"key": "k", "value": "v"}).get("ok")
            assert registry.plugins.panel_call(
                panel["token"], "storage.get", {"key": "k"}).get("value") == "v"

            record = registry.plugins._record(pid)
            assert record is not None and record.worker is not None, "worker 未启动"
            record.last_used = 0
            record.worker.started_at = 0
            assert registry.plugins._reap_idle(idle_seconds=1) >= 1, "空闲回收失败"
            assert record.worker is None and record.state == "stopped", record.state
            restarted = registry.dispatch("echo_text", {"text": "restart"})
            assert restarted.get("ok") and "restart" in restarted.get("output", ""), restarted

            worker = registry.plugins._record(pid).worker
            assert worker is not None, "重启后 worker 未创建"
            worker._process.kill()
            time.sleep(0.4)
            first_try = registry.dispatch("echo_text", {"text": "crash"})
            second_try = registry.dispatch("echo_text", {"text": "recover"})
            assert second_try.get("ok") and "recover" in second_try.get("output", ""), (
                first_try, second_try)

            # 热加载：改文件后 reload，不重启进程即可生效
            plugin_root = Path(registry.plugins._record(pid).manifest.root)
            source_py = plugin_root / "main.py"
            source_py.write_text(
                source_py.read_text(encoding="utf-8").replace(
                    "return {'ok': True, 'output': str(args.get('text') or '')}",
                    "return {'ok': True, 'output': 'v2:' + str(args.get('text') or '')}",
                ),
                encoding="utf-8",
            )
            reloaded = registry.plugins.reload(pid)
            assert reloaded.get("ok"), reloaded
            hot = registry.dispatch("echo_text", {"text": "hot"})
            assert hot.get("ok") and hot.get("output", "").startswith("v2:"), hot

            class _FakeApp:
                pass

            fake = _FakeApp()
            fake.config = config
            fake.store = store
            fake.registry = registry
            api = NexusApi(fake)
            listed = api.plugins("list")
            assert listed.get("ok") and any(i["id"] == pid for i in listed["items"])
            sid = store.create_session("插件自检", "supervised")
            try:
                run = api.plugins("run_command", {
                    "plugin_id": pid, "name": "echo", "text": "y",
                    "session_id": sid,
                })
                assert run.get("ok") and "cmd:y" in (run.get("output") or ""), run
                rows = store.messages(sid)
                assert any("cmd:y" in str(r.get("content") or "") for r in rows)
            finally:
                store.delete_session(sid)

            assert registry.plugins.disable(pid).get("ok"), "停用失败"
            assert registry.get("echo_text") is None, "停用后工具仍存在"
            assert registry.plugins.uninstall(pid).get("ok")

            zip_path = root / "selftest-plugin.zip"
            with _zipfile.ZipFile(zip_path, "w") as zf:
                zf.write(source / "plugin.json", "pack/plugin.json")
                zf.write(source / "main.py", "pack/main.py")
                zf.write(source / "panel.html", "pack/panel.html")
            zipped = registry.plugins.install(zip_path)
            assert zipped.get("ok") and not zipped.get("enabled"), zipped
            assert registry.plugins.uninstall(pid).get("ok")
            return "安装/启用/钩子/命令/面板/API/ZIP/停用/卸载全链路正常"
        finally:
            try:
                registry.plugins.uninstall(pid)
            except Exception:
                pass
            _shutil.rmtree(root, ignore_errors=True)

    print(f"\nNexus {__version__} 自检  |  数据目录：{config.dir}\n")
    check("配置加载", lambda: str(config.dir))

    def imported_output_dir():
        import tempfile

        from app.core.config import Config

        foreign = Path("C:/Users/Nexus-QA-Other/AppData/Roaming/Nexus/files")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = Config(root)
            cfg.set("paths.output_dir", str(foreign))
            cfg.save()
            loaded = Config(root)
            current = str(loaded.get("paths.output_dir"))
            assert current == str(root / "files"), current
            return f"{foreign} → {current}"

    check("跨机器导入输出目录回退", imported_output_dir)

    def webview2_runtime():
        from app.ui import locate_webview2_runtime

        path = locate_webview2_runtime()
        if not path:
            return "标准目录未发现，回退系统默认发现"
        assert (Path(path) / "msedgewebview2.exe").is_file(), f"目录缺少可执行文件：{path}"
        return path

    check("WebView2 运行时定位", webview2_runtime)

    def loop_guard_check():
        from app.core.loop_guard import LoopGuard

        guard = LoopGuard()
        result = None
        for _ in range(3):
            result = guard.record("fs_read", {"path": "a.txt"}, {"ok": True})
        assert result["action"] == "nudge" and result["reason"] == "repeat", result
        for _ in range(5):
            result = guard.record("fs_read", {"path": "a.txt"}, {"ok": True})
        assert result["action"] == "continue", result

        err_guard = LoopGuard()
        for i in range(2):
            result = err_guard.record("shell_exec", {"command": "x"},
                                      {"ok": False, "error": "boom"})
        assert result["action"] == "block" and result["reason"] == "same_error", result
        assert err_guard.is_blocked("shell_exec", {"command": "x"}), "同一错误两次应停用该调用"
        for _ in range(4):
            result = err_guard.record("shell_exec", {"command": "x"},
                                      {"ok": False, "error": "boom"})
        assert result["action"] == "nudge" and result["reason"] == "failures", result
        for _ in range(2):
            result = err_guard.record("shell_exec", {"command": "x"},
                                      {"ok": False, "error": "boom"})
        assert result["action"] == "continue", result

        streak = LoopGuard(max_tool_streak=5)
        for i in range(4):
            result = streak.record("fs_list", {"path": f"p{i}"}, {"ok": True})
            assert result["action"] == "continue", result
        result = streak.record("fs_list", {"path": "last"}, {"ok": True})
        assert result["action"] == "stop" and result["reason"] == "tool_streak", result

        timeout_guard = LoopGuard()
        first = timeout_guard.record(
            "shell_exec",
            {"command": ".\\eda_cmd.ps1 -action run_drc -timeout 120", "timeout": 180},
            {"ok": False, "error": "命令超时（180s）", "timed_out": True},
        )
        assert first["action"] == "block" and first["reason"] == "timeout", first
        assert timeout_guard.is_blocked(
            "shell_exec",
            {"command": ".\\eda_cmd.ps1 -action run_drc -timeout 240", "timeout": 300},
        ), "调大 timeout 重试同一命令也应熔断"
        assert not timeout_guard.is_blocked(
            "shell_exec",
            {"command": ".\\eda_cmd.ps1 -action get_board_info -timeout 20", "timeout": 30},
        ), "不同命令不该被熔断"
        return "重复调用只提醒；同一工具连续 80 次保护；命令超时后禁止调大 timeout 重试"

    def reflex_plan_parse():
        from app.core.fast_operator import _build_spec, _make_checker, _system_prompt

        spec = _build_spec({"goal": "click many", "control": "grid",
                            "rows": 4, "cols": 4, "ahead": 3})
        assert spec["ahead"] == 3, spec
        check = _make_checker(spec)
        assert check("1\n6\n16", False) is None
        assert check("1\n6\n16\n", True) == ["grid:1", "grid:6", "grid:16"]
        assert "up to 3" in _system_prompt(spec)
        single = _build_spec({"goal": "g", "control": "grid", "rows": 4, "cols": 4})
        assert _make_checker(single)("7", True) == "grid:7"
        keys = _build_spec({"goal": "g", "control": "keys",
                            "choices": {"u": "up", "d": "down"}, "ahead": 3})
        assert _make_checker(keys)("u\nd\n", True) == ["up", "down"]
        click = _build_spec({"goal": "g", "control": "click", "ahead": 2})
        assert _make_checker(click)("100 200\n300 400", True) == [
            "click:100,200", "click:300,400"]
        return "ahead 多步预测解析与单步模式均正常"

    check("DPAPI 密钥", dpapi)
    config.set_api_key(old_key or "")
    check("模型厂商配置", provider_config)
    check("更新清单解析", update_manifest)
    check("SQLite 历史", db)
    check("本地数据加密", crypto)
    check("文件工具沙箱", fs)
    check("文档生成（Markdown）", doc_file)
    check("单文件 HTML 生成", html_file)
    check("办公文档（Word/Excel/PPT/PDF）", office_files)
    check("系统信息", sysinfo)
    check("进程列表", procs)
    check("网络诊断", ping)
    check("离线排查", offline)
    check("工具注册表", schemas)
    check("电脑窗口枚举", ui_windows)
    check("UI 树读取", ui_tree)
    check("危险修复工具已移除", risky_tools_removed)
    check("历史记录查询", history)
    check("区域截图坐标", region_math)
    check("确认弹窗拦截", confirm_guard)
    check("Agent 生成链路（桩模型）", agent_chain)
    check("Agent 循环守卫（桩模型）", agent_loop_stop)
    check("工具调用配对标", agent_tool_pairing)
    check("灵动岛语音控制", island_voice_control)
    check("V4 流程（声明解析/验证/审查/零改动提醒）", loop_v4_gate)
    check("V4 多 Agent（并行/角色隔离/依赖/消息箱）", loop_v4_agents)
    check("电脑控制模式与用户接管（桩模型）", agent_control_mode)
    check("截图内联看图（桩模型）", agent_screenshot_inline)
    check("Agent 只读子代理（桩模型）", agent_explore)
    check("子代理步数上限配对", agent_explore_limit)
    check("通用子代理（桩模型）", agent_subagent_general)
    check("计划子代理（桩模型）", agent_subagent_plan)
    check("子代理链路（桩模型）", agent_subagent_flow)
    check("系统提示路径边界", prompt_paths)
    check("上下文交接窗口", context_handoff)
    check("文件工具（glob/正则/删除）", file_tools)
    check("联网工具注册与校验", web_tools)
    check("DNS 应答解析", dns_parse)
    check("零匹配判定", empty_queries)
    check("读取截断提示", read_truncation)
    check("ipconfig 摘要解析", ipconfig_parse)
    check("ARP 条数限制", arp_limit)
    check("服务状态文本", service_state)
    check("系统版本命名", os_name)
    check("二进制与读取边界", read_binary_and_bounds)
    check("沙箱提示文案", sandbox_message)
    check("客户机执行与文件分页", guest_exec_and_files)
    check("模型电脑显示模式", display_mode_struct)
    check("浏览器地址解析", browser_urls)
    check("ping 不可达判定", ping_unreachable)
    check("路由条数限制", route_limit)
    check("端口截断提示", ports_limit)
    check("UTF-16 文本", utf16_files)
    check("结果上限提示", glob_cap_note)
    check("写入权限文案", write_denied)
    check("控制权交还", control_release)
    check("运行时权限模式", runtime_modes)
    check("提示词事实风格", prompt_style)
    check("服务列表完整枚举", service_catalog)
    check("文件修改保留换行", edit_newlines)
    check("改动行数统计", change_stats)
    check("终端类型探测", terminal_shells)
    check("终端伪控制台", terminal_shell)
    check("工具结果合法截断", tool_payload)
    check("长任务连续执行", long_task)
    check("循环守卫", loop_guard_check)
    check("极速交互多步预测", reflex_plan_parse)
    check("助手身份与头像", assistant_profile)
    check("定时任务数据层", scheduler_store)
    check("技能库", skills_library)
    check("系统提示词库", prompt_library)
    check("长期记忆", memory_store)
    check("加密数据备份与导入", encrypted_backup)
    check("导入失败回滚保护", backup_rollback_guard)
    def update_notes():
        """更新介绍触发：升级、首次引导后的第二次启动、已看过。"""
        from app.core.config import Config

        due = Config.whatsnew_due
        assert not due(False, "0.4.0", "", "0.4.0"), "未完成引导不应弹更新介绍"
        assert due(True, "0.3.0", "", "0.4.0"), "版本升级应弹更新介绍"
        assert due(True, "0.4.0", "", "0.4.0"), "首次引导后的第二次启动应弹更新介绍"
        assert not due(True, "0.4.0", "0.4.0", "0.4.0"), "已看过不应重复弹"
        assert not due(True, "", "", "0.4.0"), "版本记录缺失应静默补齐"
        return "升级 / 首启后 / 已看过三种情况判定正常"

    def plugin_surfaces():
        """插件全量表面：目录、检索、内置同套贡献与 DOM 锚点。"""
        from app.core.plugins import surfaces as _surfaces

        ids = {item["id"] for item in _surfaces.all_surfaces()}
        assert {"view.team", "view.computer", "view.plan", "settings.page.plugins",
                "composer.actions", "team.composer", "computer.island", "right.tabs",
                "team.agent-presets", "team.tools"} <= ids, ids
        assert registry.get("plugin_surface") is not None, "plugin_surface 未注册"
        res = registry.dispatch("plugin_surface", {"query": "团队"})
        assert res.get("ok") and any(i["id"] == "view.team" for i in res.get("items") or []), res
        one = registry.dispatch("plugin_surface", {"id": "view.team"})
        assert one.get("ok") and "override" in one.get("output", ""), one
        miss = registry.dispatch("plugin_surface", {"query": "完全不存在的表面zzz"})
        assert miss.get("ok") and not miss.get("items"), miss
        api = registry.dispatch("plugin_api", {"section": "surfaces"})
        assert api.get("ok") and "contributions" in api.get("output", ""), api
        assert {"surfaces", "manifest", "commands"} <= set(api.get("sections") or []), api
        contribs = registry.plugins.contributions()
        usage = registry.plugins.surface_usage()
        assert "team.agent-presets" in usage, usage.keys()
        presets = registry.plugins.team_presets()
        assert any(p["id"] == "builtin-reviewer" for p in presets), presets
        creator = registry.plugins._record("core-plugin-creator")
        if creator and creator.enabled:
            assert any(s["plugin_id"] == "core-plugin-creator" for s in contribs["settings"]), contribs["settings"]
            assert any(a["plugin_id"] == "core-plugin-creator" for a in contribs["composer_actions"])
        usage_rec = registry.plugins._record("core-usage")
        if usage_rec and usage_rec.enabled:
            assert any(t["plugin_id"] == "core-usage" for t in contribs["right_tabs"]), contribs["right_tabs"]
        html = (Path(__file__).resolve().parent / "web" / "index.html").read_text(encoding="utf-8")
        slots = set()
        for chunk in html.split('data-nx-slot="')[1:]:
            slots.add(chunk.split('"', 1)[0])
        missing = [i for i in ids
                   if not i.startswith("tools.") and i not in ("team.agent-presets", "team.tools")
                   and ".ask." not in i and i not in slots]
        assert not missing, f"表面缺少 DOM 锚点：{missing}"
        return f"{len(ids)} 个可扩展表面已锚定，plugin_surface 检索与声明式贡献协议就绪"

    check("插件全量表面", plugin_surfaces)
    check("会话工作区", workspace_flow)
    check("当前指令只进入上下文一次", current_instruction_once)
    check("上下文计量", token_meter)
    check("插件清单校验", plugin_manifest)
    check("内置工具插件化", plugin_builtin)
    check("插件创作接口", plugin_authoring_api)
    check("插件文件夹放入即用", plugin_gamefolder)
    check("文件面板跟随工作区", workspace_panel)
    check("历史回放顺序", history_order)
    check("第三方插件子进程", plugin_subprocess)

    failed = [r for r in results if not r[1]]
    print(f"\n结果：{len(results) - len(failed)} 项通过，{len(failed)} 项失败")
    return 1 if failed else 0


def glow_preview() -> int:
    """只启动屏幕边缘光晕，用于单独观察/微调，按 ESC 退出。"""
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass

    from app.core.glow import ScreenGlow

    done = threading.Event()
    block = bool(os.environ.get("NEXUS_GLOW_BLOCK"))
    glow = ScreenGlow(done.set, block_input=block)
    glow.start()
    glow.show()
    print("光晕预览已启动，按 ESC 退出。" + ("（已屏蔽鼠标键盘）" if block else ""))
    try:
        while not done.wait(0.1):
            if not glow.alive():
                print("光晕线程已退出。")
                break
    except KeyboardInterrupt:
        pass
    finally:
        glow.close()
    return 0


def main() -> int:
    if "--pick-region" in sys.argv:
        # 框选子进程必须在创建任何窗口前开启 Per-Monitor DPI 感知，
        # 否则 Tk 坐标是逻辑像素，与物理截图之间会出现左上偏移。
        try:
            user32 = ctypes.windll.user32
            user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Nexus 桌面智能助手")
    parser.add_argument("--selftest", action="store_true", help="运行内核自检")
    parser.add_argument("--debug", action="store_true", help="显示调试信息")
    parser.add_argument("--pick-region", metavar="OUT", default=None,
                        help=argparse.SUPPRESS)
    parser.add_argument("--glow-preview", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--wait-pid", type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.wait_pid:
        # 导入重启：旧进程必须先关闭 SQLite，不能并发替换数据库文件。
        SYNCHRONIZE = 0x00100000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, args.wait_pid)
        waited = 0 if not handle else kernel32.WaitForSingleObject(handle, 30000)
        if handle:
            kernel32.CloseHandle(handle)
        if not handle or waited != 0:
            try:
                ctypes.windll.user32.MessageBoxW(
                    0,
                    "旧 Nexus 进程尚未完全退出，数据还没有替换。\n"
                    "请保存工作后完全退出 Nexus，再重新打开；待导入备份会在下次启动时继续。",
                    "Nexus 数据导入", 0x00000010,
                )
            except OSError:
                print("旧 Nexus 进程尚未完全退出，请稍后重新打开 Nexus 完成导入。")
            return 5

    if args.glow_preview:
        return glow_preview()

    if args.pick_region is not None:
        from app.core.region import pick_region

        picked = pick_region()
        payload = json.dumps(picked or {"cancelled": True}, ensure_ascii=False)
        try:
            Path(args.pick_region).write_text(payload, encoding="utf-8")
        except OSError:
            try:
                print(payload)
            except Exception:
                pass
        return 0

    # 单实例检查必须早于待导入恢复，避免第二个进程在旧实例仍打开数据库时替换文件。
    if not args.selftest and single_instance():
        # 托盘退出包含沙盒与插件收尾，需要几秒。用户退出后立刻双击 exe 时，
        # 旧实例还活着（窗口已销毁），此时既不能再起第二个实例，也不能报错退出：
        # 先等旧实例释放锁，再以单实例身份正常启动。
        if focus_existing_window():
            log.info("检测到 Nexus 已在运行，已切换到现有窗口")
            return 0
        deadline = time.time() + 12
        while time.time() < deadline and instance_running():
            time.sleep(0.25)
        if single_instance():
            focus_existing_window()
            log.info("旧实例仍在退出，本次启动已放弃，请稍后再试")
            return 0
        log.info("旧实例已退出，继续本次启动")

    # 导入必须在 Config 读取和 Store 打开之前替换数据库/配置。
    from app.core.config import resolve_data_dir
    from app.core.backup import apply_pending_import

    import_result = None
    import_error = ""
    try:
        import_result = None if args.selftest else apply_pending_import(resolve_data_dir())
    except Exception as exc:
        import_error = str(exc)
        log.exception("启动前数据导入失败")
    try:
        config = Config()
    except ConfigError as e:
        from app.core.backup import rollback_last_import

        rolled = rollback_last_import(resolve_data_dir())
        if rolled.get("ok"):
            try:
                config = Config()
                import_error = "导入后的配置无法加载，已自动恢复导入前的数据。\n" + str(e)
            except ConfigError as restore_exc:
                print(f"恢复旧配置后仍无法启动：{restore_exc}")
                return 2
        else:
            print(f"启动失败：{e}")
            return 2
    setup_logging(config)
    from app.core import audit as runtime_audit
    runtime_audit.init(config.dir, role="selftest" if args.selftest else "gui")
    if import_result:
        if import_result.get("ok"):
            log.info("数据导入完成，旧数据备份：%s", import_result.get("backup"))
        else:
            import_error = str(import_result.get("error") or "未知错误")
            log.error("数据导入失败：%s", import_error)
            if import_result.get("rollback_incomplete"):
                print("旧数据未能完整还原，Nexus 停止启动。请保留并恢复备份目录："
                      + str(import_result.get("backup") or import_result.get("transaction")))
                return 6
    if import_error and not args.selftest:
        try:
            user32 = ctypes.windll.user32
            user32.MessageBoxW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                           ctypes.c_wchar_p, ctypes.c_uint]
            user32.MessageBoxW(
                0,
                "数据导入未完成，原有数据已尽量恢复。\n" + import_error,
                "Nexus", 0x00000010,
            )
        except OSError:
            print(import_error)
    if config.recovery_note and not args.selftest:
        try:
            user32 = ctypes.windll.user32
            user32.MessageBoxW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                           ctypes.c_wchar_p, ctypes.c_uint]
            user32.MessageBoxW(0, config.recovery_note, "Nexus", 0x00000040)
        except OSError:
            print(config.recovery_note)

    try:
        store = Store(config.db_path, config.box)
        if import_result and import_result.get("ok") and not args.selftest:
            from app.core.backup import commit_import
            commit_import(config.dir)
    except Exception as exc:
        log.exception("数据库初始化失败")
        from app.core.backup import rollback_last_import

        rolled = rollback_last_import(config.dir)
        if rolled.get("ok"):
            try:
                config = Config()
                store = Store(config.db_path, config.box)
                import_error = ("导入后的数据库无法打开，已自动恢复导入前的数据。\n"
                                + str(exc))
            except Exception as restore_exc:
                print(f"数据库恢复后仍无法启动：{restore_exc}")
                return 7
        else:
            print("数据库初始化失败，且没有可自动回滚的导入记录：" + str(exc))
            return 7
    safety = Safety(config, store)
    registry = build_registry(config, safety, store)

    if args.selftest:
        try:
            return selftest(config, store, safety, registry)
        finally:
            store.close()

    try:
        from app.ui import launch
    except ImportError as e:
        print(f"图形界面组件不可用（{e}）。")
        return 4

    try:
        return launch(config, store, safety, registry, debug=args.debug)
    except Exception as e:
        log.exception("GUI 启动失败")
        print(f"图形界面启动失败：{e}")
        return 3
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())

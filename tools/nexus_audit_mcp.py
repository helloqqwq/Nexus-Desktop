"""Development-only MCP driver for Nexus's real WebView/UI conversation path.

Run: python tools/nexus_audit_mcp.py
Check: python tools/nexus_audit_mcp.py --check

No model API is called here and no Agent/store method is used to send a message.
The driver clicks #sendBtn in the actual frontend. Diagnostic history reads are
explicitly read-only. Launch always requires an isolated NEXUS_HOME directory.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from websocket import create_connection

ROOT = Path(__file__).resolve().parents[1]
mcp = FastMCP("nexus-audit")
_processes: dict[int, subprocess.Popen] = {}


def _pages(port: int) -> list[dict]:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
        return json.load(response)


def _page(port: int) -> dict:
    pages = _pages(port)
    return next(p for p in pages if p.get("type") == "page"
                and p.get("url", "").endswith("/index.html"))


class CDP:
    def __init__(self, port: int):
        self.ws = create_connection(_page(port)["webSocketDebuggerUrl"],
                                    timeout=30, suppress_origin=True)
        self.seq = 0

    def call(self, method: str, params: dict | None = None) -> dict:
        self.seq += 1
        self.ws.send(json.dumps({"id": self.seq, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") != self.seq:
                continue
            if "error" in message:
                raise RuntimeError(message["error"])
            return message.get("result", {})

    def evaluate(self, expression: str, timeout: float = 30):
        old = self.ws.gettimeout()
        self.ws.settimeout(timeout)
        try:
            result = self.call("Runtime.evaluate", {
                "expression": expression, "returnByValue": True,
                "awaitPromise": True, "userGesture": True,
            })
        finally:
            self.ws.settimeout(old)
        if result.get("exceptionDetails"):
            raise RuntimeError(result["exceptionDetails"])
        return result.get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except OSError:
            pass


def _js_string(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _activate() -> bool:
    """Bring the real Nexus window to the foreground so WebView2 renders frames."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        def visit(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title, length + 1)
            if title.value == "Nexus":
                found.append(hwnd)
                return False
            return True

        user32.EnumWindows(visit, 0)
        if not found:
            return False
        hwnd = found[0]
        user32.ShowWindow(hwnd, 3)
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.6)
        return True
    except Exception:
        return False


@mcp.tool()
def nexus_launch(data_dir: str, port: int = 9333, source: bool = True,
                 exe_path: str = "", wait_seconds: int = 60) -> dict:
    """Launch an isolated Nexus test instance; data_dir must not be the real profile."""
    home = Path(data_dir).expanduser().resolve()
    real = (Path(os.environ.get("APPDATA", "")) / "Nexus").resolve()
    if not home.name or home == real or home == Path.home():
        return {"ok": False, "error": "拒绝使用真实 APPDATA Nexus 目录或用户主目录"}
    home.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["NEXUS_HOME"] = str(home)
    args = ([sys.executable, str(ROOT / "app" / "main.py"), "--debug"] if source
            else [str(Path(exe_path).resolve())])
    if not source and not exe_path:
        return {"ok": False, "error": "packaged launch requires exe_path"}
    env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = f"--remote-debugging-port={port}"
    process = subprocess.Popen(args, cwd=str(ROOT), env=env, close_fds=True)
    _processes[process.pid] = process
    deadline = time.time() + wait_seconds
    last_error = ""
    while time.time() < deadline:
        if process.poll() is not None:
            return {"ok": False, "pid": process.pid, "exit": process.returncode}
        try:
            page = _page(port)
            return {"ok": True, "pid": process.pid, "port": port,
                    "data_dir": str(home), "url": page["url"]}
        except Exception as exc:  # startup polling
            last_error = str(exc)
            time.sleep(0.7)
    return {"ok": False, "pid": process.pid, "error": last_error}


@mcp.tool()
def nexus_state(port: int = 9333) -> dict:
    """Read current UI/run state and non-secret model settings."""
    cdp = CDP(port)
    try:
        return cdp.evaluate(r"""(() => {
          const q = s => document.querySelector(s);
          const confirm = q('#confirmMask'), ask = q('.ask-card');
          return {
            ready: !!(window.pywebview && window.pywebview.api),
            url: location.href, title: document.title,
            viewport: {width: innerWidth, height: innerHeight, dpr: devicePixelRatio},
            input: q('#input') ? q('#input').value : null,
            sendDisabled: q('#sendBtn') ? q('#sendBtn').disabled : null,
            stopHidden: q('#stopBtn') ? q('#stopBtn').hidden : null,
            confirm: confirm && !confirm.hidden ? {
              title: q('#confirmTitle').innerText, detail: q('#confirmDetail').innerText
            } : null,
            ask: ask ? ask.innerText.slice(0, 2000) : null,
            audit: window.NexusAudit ? window.NexusAudit.snapshot() : null
          };
        })()""")
    finally:
        cdp.close()


_INSTALL = r"""(() => {
  if (!window.__nexusAudit) {
    const state = {events: [], deltas: 0, original: window.Nexus.onEvent};
    window.__nexusAudit = state;
    window.Nexus.onEvent = function (event) {
      try {
        if (event.type === 'assistant_delta' || event.type === 'reasoning_delta') {
          state.deltas++;
        } else {
          const item = {};
          for (const key of ['ts','type','run_id','session_id','status','action','name','id',
            'ok','ms','before','after','used','limit','percent','threshold','scope','message',
            'code','preview','summarized','manual']) {
            if (event[key] !== undefined) item[key] = event[key];
          }
          item.ts = Date.now();
          state.events.push(item);
          if (state.events.length > 1200) state.events.shift();
        }
      } catch (_) {}
      return state.original.apply(this, arguments);
    };
  }
  return true;
})()"""


@mcp.tool()
def nexus_chat(text: str, port: int = 9333, timeout: float = 300) -> dict:
    """Send through the actual #input + #sendBtn path and wait for run_end."""
    cdp = CDP(port)
    try:
        if cdp.evaluate("!!document.querySelector('#stopBtn') && !document.querySelector('#stopBtn').hidden"):
            return {"ok": False, "error": "当前回答仍在进行；先使用 nexus_stop 或等待结束"}
        cdp.evaluate(_INSTALL)
        started = time.time()
        expression = r"""((text) => {
          const input = document.querySelector('#input');
          const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
          setter.call(input, text);
          input.dispatchEvent(new Event('input', {bubbles: true}));
          input.focus();
          document.querySelector('#sendBtn').click();
          return {clicked: true};
        })"""
        cdp.evaluate(f"({expression})({_js_string(text)})")
        deadline = started + timeout
        saw_running = False
        while time.time() < deadline:
            state = cdp.evaluate(r"""(() => ({
              stopHidden: document.querySelector('#stopBtn').hidden,
              sendDisabled: document.querySelector('#sendBtn').disabled,
              count: window.__nexusAudit.events.length,
              last: window.__nexusAudit.events.slice(-1)[0] || null,
              confirm: !document.querySelector('#confirmMask').hidden,
              ask: !!document.querySelector('.ask-card')
            }))()""")
            saw_running = saw_running or not state["stopHidden"]
            if saw_running and state["stopHidden"] and not state["sendDisabled"] \
                    and time.time() - started > 2:
                break
            if state.get("confirm") or state.get("ask"):
                # Return early only for a pending user response; events remain buffered.
                return {"ok": True, "waiting_for_user": True, **state,
                        "elapsed": round(time.time() - started, 1)}
            time.sleep(1)
        else:
            return {"ok": False, "error": "等待回答结束超时", "elapsed": timeout}
        result = cdp.evaluate(r"""(() => {
          const messages = [...document.querySelectorAll('#thread .msg.assistant')];
          const last = messages.length ? messages[messages.length - 1].innerText : '';
          const events = window.__nexusAudit.events;
          const ends = events.filter(e => e.type === 'run_end' || e.type === 'error');
          return {
            ok: true, events, deltas: window.__nexusAudit.deltas,
            run_id: (events.slice().reverse().find(e => e.run_id) || {}).run_id || '',
            session_id: (events.slice().reverse().find(e => e.session_id) || {}).session_id || null,
            final_text: last.slice(-12000),
            run_end: ends.slice(-3),
            stopHidden: document.querySelector('#stopBtn').hidden,
            sendDisabled: document.querySelector('#sendBtn').disabled
          };
        })()""")
        result["elapsed"] = round(time.time() - started, 1)
        return result
    finally:
        cdp.close()


@mcp.tool()
def nexus_events(port: int = 9333, limit: int = 200,
                 event_types: str = "") -> dict:
    """Read buffered non-delta UI events; event_types is comma-separated."""
    cdp = CDP(port)
    try:
        wanted = sorted({x.strip() for x in event_types.split(",") if x.strip()})
        max_items = max(1, min(1200, limit))
        return cdp.evaluate(
            "(() => { const state=window.__nexusAudit;"
            "if (!state) return {ok:true,events:[],deltas:0};"
            f" const wanted={_js_string(wanted)};"
            "const events=state.events.filter(e => !wanted.length || wanted.includes(e.type))"
            f".slice(-{max_items});"
            "return {ok:true,events,total:state.events.length,deltas:state.deltas}; })()"
        )
    finally:
        cdp.close()


@mcp.tool()
def nexus_wait_run(port: int = 9333, timeout: float = 600) -> dict:
    """Continue waiting for the current run after responding to a confirmation."""
    cdp = CDP(port)
    try:
        deadline = time.time() + timeout
        saw_running = False
        while time.time() < deadline:
            state = cdp.evaluate(r"""(() => ({
              stopHidden: document.querySelector('#stopBtn').hidden,
              sendDisabled: document.querySelector('#sendBtn').disabled,
              confirm: !document.querySelector('#confirmMask').hidden,
              ask: !!document.querySelector('.ask-card'),
              count: window.__nexusAudit ? window.__nexusAudit.events.length : 0
            }))()""")
            saw_running = saw_running or not state["stopHidden"]
            if state["confirm"] or state["ask"]:
                return {"ok": True, "waiting_for_user": True, **state}
            if saw_running and state["stopHidden"] and state["sendDisabled"]:
                result = cdp.evaluate(r"""(() => {
                  const msgs=[...document.querySelectorAll('#thread .msg.assistant')];
                  const events=window.__nexusAudit ? window.__nexusAudit.events : [];
                  return {ok:true,events,deltas:window.__nexusAudit?window.__nexusAudit.deltas:0,
                    final_text:msgs.length?msgs[msgs.length-1].innerText.slice(-12000):'',
                    run_id:(events.slice().reverse().find(e=>e.run_id)||{}).run_id||'',
                    session_id:(events.slice().reverse().find(e=>e.session_id)||{}).session_id||null};
                })()""")
                return result
            time.sleep(1)
        return {"ok": False, "error": "等待运行结束超时"}
    finally:
        cdp.close()


@mcp.tool()
def nexus_respond(allow: bool = True, answer: str = "", port: int = 9333) -> dict:
    """Click the real confirm button or answer the latest inline question."""
    cdp = CDP(port)
    try:
        return cdp.evaluate(r"""((allow, answer) => {
          const mask = document.querySelector('#confirmMask');
          if (mask && !mask.hidden) {
            document.querySelector(allow ? '#confirmAllow' : '#confirmCancel').click();
            return {ok: true, kind: 'confirm', allow};
          }
          const card = document.querySelector('.ask-card');
          if (card) {
            if (answer) {
              const input = card.querySelector('input,textarea');
              if (input) {
                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                setter.call(input, answer);
                input.dispatchEvent(new Event('input', {bubbles: true}));
              }
              const send = card.querySelector('.ask-submit,button.primary');
              if (send) { send.click(); return {ok: true, kind: 'ask', answer_sent: true}; }
            }
            const option = [...card.querySelectorAll('.ask-option')]
              .find(b => !answer || b.innerText.includes(answer));
            if (option) { option.click(); return {ok: true, kind: 'ask', option: option.innerText}; }
          }
          return {ok: false, error: '没有待响应的确认或提问'};
        })(""" + _js_string(allow) + "," + _js_string(answer) + ")")
    finally:
        cdp.close()


@mcp.tool()
def nexus_stop(port: int = 9333) -> dict:
    """Click the real stop-generation button."""
    cdp = CDP(port)
    try:
        return cdp.evaluate("(() => { const b=document.querySelector('#stopBtn'); "
                            "if (!b || b.hidden) return {ok:false,error:'没有运行中的回答'}; "
                            "b.click(); return {ok:true}; })()")
    finally:
        cdp.close()


@mcp.tool()
def nexus_history(session_id: int, limit: int = 100, port: int = 9333) -> dict:
    """Read full stored messages/tool runs through history_get (never sends a turn)."""
    cdp = CDP(port)
    try:
        result = cdp.evaluate(f"(async () => await window.pywebview.api.history_get("
                              f"{{id:{int(session_id)},limit:{max(50, min(500, limit))}}}) )()")
        def scrub(value):
            if isinstance(value, dict):
                return {k: ("<redacted>" if any(x in k.lower() for x in
                          ("key", "token", "password", "secret", "base64", "image"))
                          else scrub(v)) for k, v in value.items()}
            if isinstance(value, list):
                return [scrub(v) for v in value]
            return value
        return scrub(result)
    finally:
        cdp.close()


@mcp.tool()
def nexus_layout(port: int = 9333) -> dict:
    """Detect overflow, clipped visible panels and stretched media."""
    cdp = CDP(port)
    try:
        return cdp.evaluate(r"""(() => {
          const selectors = ['#app','.app-shell','.sidebar','.main','#thread','#composer',
            '#rightPanel','.rightpanel-body','.rp-tabs','#vdVideo','.vdesktop-screen',
            '.preview-body','.preview-content','.plugin-window'];
          const seen = new Set(), elements = [];
          for (const selector of selectors) {
            for (const el of document.querySelectorAll(selector)) {
              if (seen.has(el)) continue; seen.add(el);
              const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
              if (cs.display === 'none' || cs.visibility === 'hidden' || r.width < 1 || r.height < 1) continue;
              const item = {selector, id: el.id || '', cls: String(el.className || '').slice(0,120),
                rect: {x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)},
                scroll: {w:el.scrollWidth,h:el.scrollHeight}, client:{w:el.clientWidth,h:el.clientHeight},
                overflowX: el.scrollWidth > el.clientWidth + 2,
                overflowY: el.scrollHeight > el.clientHeight + 2};
              if (el.tagName === 'VIDEO' || el.tagName === 'IMG') {
                item.media = {intrinsic:[el.videoWidth||el.naturalWidth,el.videoHeight||el.naturalHeight],
                  objectFit:cs.objectFit, readyState:el.readyState || null};
                const iw=item.media.intrinsic[0], ih=item.media.intrinsic[1];
                item.media.aspectError = !!(iw && ih && r.width > 1 && r.height > 1 &&
                  Math.abs((r.width/r.height)/(iw/ih)-1) > 0.03 && cs.objectFit === 'fill');
              }
              elements.push(item);
            }
          }
          return {ok:true, viewport:{w:innerWidth,h:innerHeight,dpr:devicePixelRatio},
            pageOverflow: document.documentElement.scrollWidth > innerWidth + 2,
            elements};
        })()""")
    finally:
        cdp.close()


@mcp.tool()
def nexus_screenshot(path: str, port: int = 9333, selector: str = "") -> dict:
    """Capture the actual Nexus page via CDP and save a PNG; no host-desktop capture."""
    cdp = CDP(port)
    try:
        _activate()
        try:
            cdp.call("Page.bringToFront")
            time.sleep(0.3)
        except Exception:
            pass
        params = {"format": "png", "fromSurface": True}
        if selector:
            rect = cdp.evaluate(r"""((selector) => { const e=document.querySelector(selector);
              if (!e) return null; const r=e.getBoundingClientRect();
              return {x:r.x,y:r.y,width:r.width,height:r.height,scale:devicePixelRatio};
            })(""" + _js_string(selector) + ")")
            if not rect:
                return {"ok": False, "error": "selector not found"}
            params["clip"] = rect
        result = cdp.call("Page.captureScreenshot", params)
        target = Path(path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(result["data"]))
        return {"ok": True, "path": str(target), "bytes": target.stat().st_size}
    finally:
        cdp.close()


@mcp.tool()
def nexus_close(port: int = 9333, pid: int = 0, force: bool = False,
                confirm_kill: str = "") -> dict:
    """Quit a child test instance normally; force kill requires confirm_kill=KILL_TEST."""
    process = _processes.get(pid) if pid else next(iter(_processes.values()), None)
    if force:
        if confirm_kill != "KILL_TEST_INSTANCE" or process is None:
            return {"ok": False, "error": "force only for a child launched by this MCP and explicit confirmation"}
        process.kill()
        process.wait(timeout=10)
        _processes.pop(process.pid, None)
        return {"ok": True, "forced": True, "exit": process.returncode}
    try:
        cdp = CDP(port)
        try:
            cdp.evaluate("window.pywebview.api.quit_app()")
        finally:
            cdp.close()
    except Exception:
        pass
    if process is not None:
        try:
            code = process.wait(timeout=12)
            _processes.pop(process.pid, None)
            return {"ok": True, "exit": code}
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "process did not exit within 12s"}
    return {"ok": True, "requested": True, "note": "attached process is not tracked; no PID kill"}


if __name__ == "__main__":
    if "--check" in sys.argv:
        print("nexus-audit-mcp OK:", ", ".join(sorted(mcp._tool_manager._tools)))
    else:
        mcp.run(transport="stdio")

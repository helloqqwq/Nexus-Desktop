"""模型电脑内的浏览器自动化（Edge / Chrome + 原生 CDP）。

只运行在一次性 Windows 沙盒客户机中，用于把网页操作从“一步一步截图点击”
升级为“一次读取结构、一次批量执行”：快照返回可点击元素及其文本/引用，
click_many 按给定顺序通过浏览器真实输入管线高速点击，并统计每分钟次数。
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .cdp import CdpConnection, CdpError, http_json

DEFAULT_PORT = 9222
MAX_TARGETS = 5000
_VIEWPORT_HINT = 2800


def _collapse(text: object, limit: int = 60) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _normalize_url(raw: object) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text) or text.lower().startswith(
            ("about:", "data:", "javascript:")):
        return text
    path = Path(text)
    if path.is_file():
        return path.resolve().as_uri()
    if re.match(r"^[a-zA-Z]:[\\/]", text):
        return Path(text).resolve().as_uri()
    if "." in text and " " not in text:
        return "https://" + text
    return text


# 查找可点击元素 / 短文本叶子；返回紧凑结构。元素坐标以视口 CSS 像素为准。
_SNAPSHOT_JS = r"""
(function(cfg){
  function collapse(s){ return String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); }
  function textOf(el){
    var tag = (el.tagName || '').toLowerCase();
    var value = '';
    if (tag === 'input') {
      var type = (el.getAttribute('type') || 'text').toLowerCase();
      if (['button','submit','reset'].indexOf(type) >= 0) value = el.value || '';
      else value = el.value || el.getAttribute('placeholder') || el.getAttribute('aria-label') || el.getAttribute('name') || '';
    } else if (tag === 'select' || tag === 'textarea') {
      value = el.getAttribute('aria-label') || el.getAttribute('name') || el.value || '';
    } else {
      value = el.innerText || el.textContent || '';
    }
    value = collapse(value);
    if (!value) value = collapse(el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('alt') || el.getAttribute('name') || '');
    if (value.length > 60) value = value.slice(0, 59) + '…';
    return value;
  }
  function inViewport(r){
    if (r.width < 2 || r.height < 2) return false;
    if (r.width > 2000 || r.height > 1600) return false;
    return r.bottom > 0 && r.right > 0 && r.top < window.innerHeight && r.left < window.innerWidth;
  }
  function visibleText(limit){
    var skipTags = {SCRIPT:1, STYLE:1, NOSCRIPT:1, TEMPLATE:1};
    function blockOf(el){
      var cur = el;
      while (cur && cur !== document.body) {
        var d = getComputedStyle(cur).display || '';
        if (/^(block|flex|grid|list-item|table|table-row|table-cell)$/.test(d)) return cur;
        cur = cur.parentElement;
      }
      return document.body;
    }
    var lines = [], lastBlock = null, used = 0;
    var root = document.querySelector('main article') || document.querySelector('main') ||
      document.querySelector('article') || document.body || document.documentElement;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null, false);
    var node;
    while ((node = walker.nextNode())) {
      var parent = node.parentElement;
      if (!parent || skipTags[(parent.tagName || '').toUpperCase()]) continue;
      var raw = String(node.nodeValue || '').replace(/\s+/g, ' ').trim();
      if (!raw) continue;
      var cs = getComputedStyle(parent);
      if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) continue;
      var range = document.createRange();
      range.selectNodeContents(node);
      var rects = range.getClientRects();
      var shown = false;
      for (var ri = 0; ri < rects.length; ri++) {
        var rect = rects[ri];
        if (rect.width > 1 && rect.height > 1 && rect.bottom > 0 && rect.right > 0 &&
            rect.top < window.innerHeight && rect.left < window.innerWidth) { shown = true; break; }
      }
      if (!shown) continue;
      var block = blockOf(parent);
      if (block === lastBlock && lines.length) {
        var merged = lines[lines.length - 1] + ' ' + raw;
        if (used + raw.length + 1 > limit) break;
        lines[lines.length - 1] = merged;
        used += raw.length + 1;
      } else {
        if (used + raw.length + 2 > limit) break;
        lines.push(raw);
        used += raw.length + 2;
        lastBlock = block;
      }
    }
    return lines.join('\n');
  }
  function visible(el){
    var r = el.getBoundingClientRect();
    if (!inViewport(r)) return false;
    var cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) return false;
    return true;
  }
  var old = document.querySelectorAll('[data-nx]');
  for (var oi = 0; oi < old.length; oi++) {
    old[oi].removeAttribute('data-nx');
    old[oi].removeAttribute('data-nx-text');
  }
  var interactiveSel = 'a[href],button,input:not([type="hidden"]),select,textarea,summary,label,[role="button"],[role="link"],[role="checkbox"],[role="radio"],[role="tab"],[role="menuitem"],[role="option"],[onclick],[tabindex]:not([tabindex="-1"])';
  var seen = [];
  function already(el){ return seen.indexOf(el) >= 0; }
  function insideSeen(el){
    var parent = el.parentElement;
    while (parent) {
      if (already(parent)) return true;
      parent = parent.parentElement;
    }
    return false;
  }
  var items = [];
  var controls = document.querySelectorAll(interactiveSel);
  function treeLevel(el){
    var cur = el;
    while (cur && cur !== document.body) {
      var role = (cur.getAttribute && cur.getAttribute('role')) || '';
      if (role === 'treeitem') {
        var own = parseInt(cur.getAttribute('aria-level') || '0', 10);
        if (own > 0) return own;
        var level = 0, node = cur;
        while (node && node !== document.body) {
          if (node.getAttribute && node.getAttribute('role') === 'treeitem') level++;
          node = node.parentElement;
        }
        return level;
      }
      if (role === 'tree' || role === 'treegrid') return 0;
      cur = cur.parentElement;
    }
    return 0;
  }
  function add(el, kind){
    if (already(el) || insideSeen(el)) return;
    if (!visible(el)) return;
    seen.push(el);
    var text = textOf(el);
    if (!text) {
      var tag = (el.tagName || '').toLowerCase();
      if (!(tag === 'input' || tag === 'select' || tag === 'textarea')) return;
    }
    var r = el.getBoundingClientRect();
    var cs = getComputedStyle(el);
    items.push({el: el, text: text, tag: (el.tagName || '').toLowerCase(),
                kind: kind, x: r.left + r.width / 2, y: r.top + r.height / 2,
                w: r.width, h: r.height, cursor: cs.cursor || '',
                level: treeLevel(el)});
  }
  for (var ci = 0; ci < controls.length && items.length < cfg.max; ci++) {
    add(controls[ci], 'control');
  }
  if (cfg.leaves !== false && items.length < cfg.max) {
    var all = document.querySelectorAll('div,span,li,td,th,p,b,strong,em,i,small,dt,dd,a,h1,h2,h3,h4,h5,h6,img,svg');
    for (var ai = 0; ai < all.length && items.length < cfg.max; ai++) {
      var el = all[ai];
      if (el.children && el.children.length > 0 && el.tagName !== 'svg') continue;
      if (already(el) || insideSeen(el)) continue;
      if (!visible(el)) continue;
      var raw = '';
      if ((el.tagName || '').toLowerCase() === 'img') raw = collapse(el.getAttribute('alt') || '');
      else raw = collapse(el.textContent || '');
      if (!raw || raw.length > 24) continue;
      add(el, 'leaf');
    }
  }
  var pattern = null;
  if (cfg.pattern) {
    try { pattern = new RegExp(cfg.pattern, 'i'); } catch (e) { pattern = null; }
  }
  var kept = [];
  for (var i = 0; i < items.length; i++) {
    if (pattern && !pattern.test(items[i].text || '')) continue;
    kept.push(items[i]);
  }
  for (var k = 0; k < kept.length; k++) {
    var item = kept[k];
    item.ref = 'nx' + (k + 1);
    item.el.setAttribute('data-nx', item.ref);
    item.el.setAttribute('data-nx-text', item.text || '');
  }
  var labels = [];
  var details = [];
  for (var d = 0; d < kept.length; d++) {
    var it = kept[d];
    labels.push(it.text || it.ref);
    var det = {ref: it.ref, text: it.text, tag: it.tag, kind: it.kind,
               x: Math.round(it.x * 10) / 10, y: Math.round(it.y * 10) / 10,
               w: Math.round(it.w), h: Math.round(it.h), cursor: it.cursor};
    if (it.level) det.level = it.level;
    details.push(det);
  }
  return {
    url: location.href, title: collapse(document.title), ready: document.readyState,
    count: kept.length, labels: labels.join('|'), items: details,
    text: cfg.text ? visibleText(cfg.max_text || 4000) : '',
    viewport: {w: window.innerWidth, h: window.innerHeight, dpr: window.devicePixelRatio || 1,
               scrollX: Math.round(window.scrollX), scrollY: Math.round(window.scrollY),
               scrollH: Math.max(document.documentElement.scrollHeight || 0,
                                document.body ? document.body.scrollHeight : 0),
               screenX: window.screenX, screenY: window.screenY,
               outerW: window.outerWidth, outerH: window.outerHeight}
  };
})(%s)
"""

# 解析点击目标（data-nx 引用、元素文本、坐标 "x,y" 或 [x,y]），
# method=input 返回坐标由 CDP 真实输入；method=dom 直接调用元素 click()。
_CLICK_JS = r"""
(function(args){
  function collapse(s){ return String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); }
  function center(el, scroll){
    var r = el.getBoundingClientRect();
    if (scroll && (r.left < 0 || r.top < 0 || r.right > window.innerWidth || r.bottom > window.innerHeight)) {
      try { el.scrollIntoView({block: 'center', inline: 'center'}); } catch (e) {}
      r = el.getBoundingClientRect();
    }
    return {x: r.left + r.width / 2, y: r.top + r.height / 2,
            text: (el.getAttribute && (el.getAttribute('data-nx-text') || '')) || '',
            ref: (el.getAttribute && el.getAttribute('data-nx')) || '',
            x0: r.left, y0: r.top, x1: r.right, y1: r.bottom};
  }
  function resolve(target){
    if (Array.isArray(target) && target.length === 2 &&
        typeof target[0] === 'number' && typeof target[1] === 'number') {
      return {x: target[0], y: target[1]};
    }
    if (typeof target === 'number') target = String(target);
    if (typeof target !== 'string') return null;
    var s = target.trim();
    if (!s) return null;
    var m = /^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/.exec(s);
    if (m) return {x: parseFloat(m[1]), y: parseFloat(m[2])};
    if (/^nx\d+$/.test(s)) {
      var refEl = document.querySelector('[data-nx="' + s + '"]');
      if (refEl) return {el: refEl};
    }
    var nodes = document.querySelectorAll('[data-nx]');
    for (var i = 0; i < nodes.length; i++) {
      if ((nodes[i].getAttribute('data-nx-text') || '').trim() === s) return {el: nodes[i]};
    }
    var all = document.querySelectorAll('button,a,input,select,textarea,label,[role="button"],[onclick],[tabindex],span,div,li,td,h1,h2,h3,p');
    for (var j = 0; j < all.length; j++) {
      var el = all[j];
      var tag = (el.tagName || '').toUpperCase();
      var raw = '';
      if (tag === 'INPUT') {
        var type = (el.getAttribute('type') || 'text').toLowerCase();
        raw = ['button','submit','reset'].indexOf(type) >= 0
          ? (el.value || '')
          : (el.value || el.getAttribute('placeholder') || el.getAttribute('aria-label') || el.getAttribute('name') || '');
      } else if (tag === 'SELECT' || tag === 'TEXTAREA') {
        raw = '';
      } else if (!el.children || el.children.length === 0) {
        raw = el.textContent || '';
      }
      if (collapse(raw) === s) return {el: el};
    }
    return null;
  }
  var clicked = 0, points = [], missing = [];
  for (var k = 0; k < args.targets.length; k++) {
    var target = args.targets[k];
    var hit = resolve(target);
    if (!hit) {
      missing.push(target === undefined || target === null ? '' : String(target));
      continue;
    }
    if (args.method === 'dom') {
      if (hit.el) { hit.el.click(); clicked++; continue; }
      var domEl = document.elementFromPoint(hit.x, hit.y);
      if (domEl) { domEl.click(); clicked++; continue; }
      missing.push(String(target));
      continue;
    }
    var point = hit.el ? center(hit.el, !!args.scroll && args.targets.length === 1) : {x: hit.x, y: hit.y};
    if (hit.el && args.requireViewport &&
        (point.x < 0 || point.y < 0 || point.x > window.innerWidth || point.y > window.innerHeight)) {
      missing.push(String(target) + '(offscreen)');
      continue;
    }
    points.push(point);
  }
  return {ok: true, clicked: clicked, points: points, missing: missing,
          viewport: {w: window.innerWidth, h: window.innerHeight, dpr: window.devicePixelRatio || 1,
                     screenX: window.screenX, screenY: window.screenY,
                     outerW: window.outerWidth, outerH: window.outerHeight}};
})(%s)
"""

_KEYS = {
    "enter": ("Enter", "Enter", 13, "\r"),
    "tab": ("Tab", "Tab", 9, ""),
    "escape": ("Escape", "Escape", 27, ""),
    "esc": ("Escape", "Escape", 27, ""),
    "backspace": ("Backspace", "Backspace", 8, ""),
    "delete": ("Delete", "Delete", 46, ""),
    "arrowup": ("ArrowUp", "ArrowUp", 38, ""),
    "arrowdown": ("ArrowDown", "ArrowDown", 40, ""),
    "arrowleft": ("ArrowLeft", "ArrowLeft", 37, ""),
    "arrowright": ("ArrowRight", "ArrowRight", 39, ""),
    "up": ("ArrowUp", "ArrowUp", 38, ""),
    "down": ("ArrowDown", "ArrowDown", 40, ""),
    "left": ("ArrowLeft", "ArrowLeft", 37, ""),
    "right": ("ArrowRight", "ArrowRight", 39, ""),
    "home": ("Home", "Home", 36, ""),
    "end": ("End", "End", 35, ""),
    "pageup": ("PageUp", "PageUp", 33, ""),
    "pagedown": ("PageDown", "PageDown", 34, ""),
    "space": (" ", "Space", 32, " "),
}
_MODIFIERS = {"alt": 1, "ctrl": 2, "control": 2, "meta": 4, "cmd": 4, "shift": 8}


def _parse_items(raw) -> list:
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        # labels 由 snapshot 用 | 拼接，模型常直接原样传入；带空格的标签必须按 |
        # 切分，不能再按空白拆成单词。
        if "|" in text:
            return [part.strip() for part in text.split("|") if part.strip()]
        if any(ch in text for ch in "\n,;"):
            return [part.strip() for part in re.split(r"[\n,;]+", text) if part.strip()]
        return [part for part in re.split(r"\s+", text) if part]
    if isinstance(raw, (list, tuple)):
        return list(raw)
    return []


def compact_trace(steps, limit: int = 160) -> list[dict]:
    """把点击轨迹压缩到前端可流畅播放的步数，保留首尾。"""
    clean = [step for step in (steps or [])
             if isinstance(step, dict) and step.get("x") is not None
             and step.get("y") is not None]
    if len(clean) <= limit:
        return clean
    n = len(clean) - 1
    picked: list[dict] = []
    seen: set[int] = set()
    for i in range(limit):
        idx = round(i * n / (limit - 1)) if limit > 1 else 0
        if idx not in seen:
            seen.add(idx)
            picked.append(clean[idx])
    return picked


def _target_label(target, point: dict | None) -> str:
    text = str((point or {}).get("text") or "").strip()
    if not text and isinstance(target, str):
        text = target.strip()
    if not text and isinstance(target, (list, tuple)) and len(target) == 2:
        text = f"{target[0]},{target[1]}"
    return _collapse(text, 48)


class GuestBrowser:
    """模型电脑内的浏览器会话；同一时间只维护一个页面连接。"""

    def __init__(self, work: Path, control: Path, log=None):
        self.work = Path(work)
        self.control = Path(control)
        self._log = log or (lambda message: None)
        self._lock = threading.RLock()
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self.session: CdpConnection | None = None
        self.executable = ""
        self.headless = False
        self.launched_by_us = False

    # ---------------- 基础 ----------------
    @staticmethod
    def _display_size() -> tuple[int, int]:
        try:
            user32 = ctypes.windll.user32
            return int(user32.GetSystemMetrics(0) or 0), int(user32.GetSystemMetrics(1) or 0)
        except Exception:
            return 0, 0

    @staticmethod
    def _find_browser() -> str:
        env = os.environ
        roots = [env.get("ProgramFiles(x86)"), env.get("ProgramFiles"),
                 env.get("LocalAppData"),
                 r"C:\Program Files (x86)", r"C:\Program Files"]
        candidates: list[Path] = []
        for base in roots:
            if not base:
                continue
            candidates.extend([
                Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe",
            ])
        for name in ("msedge.exe", "msedge", "chrome.exe", "chrome"):
            hit = shutil.which(name)
            if hit:
                candidates.append(Path(hit))
        for candidate in candidates:
            try:
                if candidate.is_file():
                    return str(candidate)
            except OSError:
                continue
        return ""

    @staticmethod
    def _port_free(port: int) -> bool:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False

    def _pick_port(self) -> int:
        for port in range(DEFAULT_PORT, DEFAULT_PORT + 12):
            if self._port_free(port):
                return port
        raise CdpError("本机 9222-9233 端口都被占用，无法启动浏览器调试端口")

    def _endpoint_alive(self, port: int) -> bool:
        try:
            info = http_json(f"http://127.0.0.1:{port}/json/version", timeout=1.0)
            return isinstance(info, dict) and bool(info.get("webSocketDebuggerUrl"))
        except Exception:
            return False

    def _attach_page(self) -> bool:
        targets = http_json(f"http://127.0.0.1:{self.port}/json/list", timeout=2.0)
        pages = [item for item in targets
                 if isinstance(item, dict) and item.get("type") == "page"
                 and item.get("webSocketDebuggerUrl")]
        if not pages:
            return False
        if self.session is not None and self.session.alive:
            try:
                self.session.evaluate("1+1", timeout=2.0)
                return True
            except Exception:
                self.session.close()
                self.session = None
        preferred = pages[0]
        for item in pages:
            url = str(item.get("url") or "")
            if url.startswith(("http://", "https://", "file://")):
                preferred = item
                break
        self.session = CdpConnection(preferred["webSocketDebuggerUrl"],
                                     timeout=15.0).connect()
        return True

    def _ensure_session(self) -> CdpConnection:
        if self.session is not None and self.session.alive:
            return self.session
        if not self.port:
            for port in range(DEFAULT_PORT, DEFAULT_PORT + 12):
                if self._endpoint_alive(port):
                    self.port = port
                    break
        if self.port and self._attach_page():
            assert self.session is not None
            return self.session
        raise CdpError("浏览器未连接；请先执行 action=open 打开网页")

    def _wait_ready(self, timeout: float = 15.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                assert self.session is not None
                state = self.session.evaluate("document.readyState", timeout=3.0)
                if state == "complete":
                    return True
            except Exception:
                pass
            time.sleep(0.05)
        return False

    def _page_info(self) -> dict:
        assert self.session is not None
        try:
            value = self.session.evaluate(
                "({url: location.href, title: document.title, ready: document.readyState,"
                " w: window.innerWidth, h: window.innerHeight,"
                " dpr: window.devicePixelRatio || 1})", timeout=5.0)
            if isinstance(value, dict):
                return value
        except Exception:
            pass
        return {}

    # ---------------- 动作 ----------------
    def handle(self, action: str, params: dict) -> dict:
        action = str(action or "").strip().lower()
        params = params or {}
        with self._lock:
            try:
                if action == "open":
                    return self.open(params)
                if action == "status":
                    return self.status()
                if action == "navigate":
                    return self.navigate(params)
                if action == "snapshot":
                    return self.snapshot(params)
                if action == "click":
                    return self.click(params)
                if action == "click_many":
                    return self.click_many(params)
                if action == "type":
                    return self.type_text(params)
                if action == "key":
                    return self.press_key(params)
                if action == "eval":
                    return self.eval_js(params)
                if action == "close":
                    return self.close()
                return {"ok": False, "error": f"不支持的浏览器动作：{action}",
                        "hint": "可用：open/status/snapshot/click/click_many/type/key/eval/"
                                "navigate/close"}
            except CdpError as exc:
                return {"ok": False, "error": f"浏览器控制失败：{exc}",
                        "hint": "可先调用 computer_browser action=status 检查连接；"
                                "已断开时重新 action=open。"}
            except (OSError, ValueError, TypeError) as exc:
                return {"ok": False, "error": f"浏览器操作异常：{type(exc).__name__}: {exc}"}

    def open(self, params: dict) -> dict:
        url = _normalize_url(params.get("url"))
        self.headless = bool(params.get("headless")) or (
            os.environ.get("NEXUS_BROWSER_HEADLESS") == "1")
        reusable = 0
        if self.port and self._endpoint_alive(self.port):
            reusable = self.port
        elif self._endpoint_alive(DEFAULT_PORT):
            reusable = DEFAULT_PORT
        if reusable:
            self.port = reusable
            if not self._attach_page():
                raise CdpError("调试端口在线但没有可用的页面目标")
        else:
            self.executable = self._find_browser()
            if not self.executable:
                return {
                    "ok": False, "error": "模型电脑里没有找到 Edge 或 Chrome。",
                    "hint": "可在模型电脑中通过 computer_exec 确认 msedge.exe 是否存在，"
                            "或改用 computer_pointer / computer_screenshot 操作现有窗口。",
                }
            port = self._pick_port()
            self.port = port
            # 浏览器配置放在客户机本地临时目录：随沙箱销毁自动清除，也不拖慢映射目录。
            profile = Path(tempfile.gettempdir()) / "nexus-browser-profile"
            profile.mkdir(parents=True, exist_ok=True)
            command = [
                self.executable,
                f"--remote-debugging-port={port}",
                "--remote-allow-origins=*",
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-features=msEdgeFirstRunExperience,msEdgeSidebarV2,"
                "msEdgeWelcomePage",
                "--disable-sync",
                "--disable-extensions",
                "--disable-popup-blocking",
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-default-apps",
                "--mute-audio",
                "--window-size=1600,1000",
            ]
            if self.headless:
                command += ["--headless=new", "--disable-gpu", "--hide-scrollbars"]
            else:
                command += ["--start-maximized"]
            command.append(url or "about:blank")
            try:
                self.proc = subprocess.Popen(
                    command, cwd=str(self.work), close_fds=True,
                    creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                )
                self.launched_by_us = True
            except OSError as exc:
                return {"ok": False, "error": f"启动浏览器失败：{exc}"}
            deadline = time.time() + 25.0
            while time.time() < deadline:
                if self._endpoint_alive(port):
                    break
                if self.proc.poll() is not None:
                    break
                time.sleep(0.15)
            if not self._endpoint_alive(port):
                return {
                    "ok": False, "error": "浏览器调试端口未就绪，启动可能被首次运行向导或策略阻止。",
                    "hint": "可稍后重试 action=open，或用 computer_screenshot 查看模型电脑当前画面。",
                }
            if not self._attach_page():
                return {"ok": False, "error": "浏览器已启动，但没有找到可控制的页面标签。"}
        if url:
            assert self.session is not None
            try:
                self.session.call("Page.navigate", {"url": url}, timeout=20.0)
            except CdpError as exc:
                return {"ok": False, "error": f"打开网页失败：{exc}"}
        self._wait_ready(15.0)
        time.sleep(0.15)
        info = self._page_info()
        display_w, display_h = self._display_size()
        return {
            "ok": True,
            "browser": Path(self.executable).name if self.executable else "existing",
            "port": self.port,
            "url": info.get("url") or url,
            "title": info.get("title") or "",
            "ready": info.get("ready") or "",
            "viewport": {"w": info.get("w") or 0, "h": info.get("h") or 0,
                         "dpr": info.get("dpr") or 1,
                         "screen_w": display_w, "screen_h": display_h},
            "output": f"已在模型电脑中打开网页：{info.get('title') or info.get('url') or url}",
        }

    def status(self) -> dict:
        alive = bool(self.port and self._endpoint_alive(self.port))
        if not alive:
            return {"ok": True, "running": False, "port": self.port,
                    "output": "模型电脑中的调试浏览器未运行。"}
        if self.session is None or not self.session.alive:
            self._attach_page()
        info = self._page_info() if self.session is not None and self.session.alive else {}
        return {
            "ok": True, "running": True, "port": self.port,
            "executable": self.executable,
            "url": info.get("url") or "", "title": info.get("title") or "",
            "ready": info.get("ready") or "",
            "viewport": {"w": info.get("w") or 0, "h": info.get("h") or 0,
                         "dpr": info.get("dpr") or 1},
            "output": f"浏览器运行中：{info.get('title') or info.get('url') or ''}",
        }

    def navigate(self, params: dict) -> dict:
        url = _normalize_url(params.get("url"))
        if not url:
            return {"ok": False, "error": "缺少 url"}
        session = self._ensure_session()
        result = session.call("Page.navigate", {"url": url}, timeout=20.0)
        if result.get("errorText"):
            return {"ok": False, "error": f"导航失败：{result.get('errorText')}"}
        self._wait_ready(float(params.get("timeout") or 15.0))
        time.sleep(0.12)
        info = self._page_info()
        return {"ok": True, "url": info.get("url") or url,
                "title": info.get("title") or "",
                "output": f"已打开：{info.get('title') or info.get('url') or url}"}

    def snapshot(self, params: dict) -> dict:
        session = self._ensure_session()
        max_items = max(1, min(2000, int(params.get("max") or 500)))
        detail = str(params.get("detail") or "auto").lower()
        pattern = str(params.get("pattern") or "").strip()
        raw_read = params.get("read_text", params.get("with_text"))
        want_text = raw_read is True or str(raw_read or "").lower() in ("1", "true", "yes")
        try:
            max_text = max(500, min(8000, int(params.get("max_text") or 4000)))
        except (TypeError, ValueError):
            max_text = 4000
        cfg = {"max": max_items, "pattern": pattern,
               "leaves": params.get("leaves", True) is not False,
               "text": want_text, "max_text": max_text}
        value = session.evaluate(
            _SNAPSHOT_JS % json.dumps(cfg, ensure_ascii=False), timeout=15.0)
        if not isinstance(value, dict):
            return {"ok": False, "error": "网页快照返回格式异常"}
        count = int(value.get("count") or 0)
        labels = str(value.get("labels") or "")
        viewport = dict(value.get("viewport") or {})
        viewport["screen_w"], viewport["screen_h"] = self._display_size()
        result = {
            "ok": True,
            "url": value.get("url") or "",
            "title": value.get("title") or "",
            "ready": value.get("ready") or "",
            "count": count,
            "viewport": viewport,
        }
        if want_text:
            result["text"] = str(value.get("text") or "")
            result["text_truncated"] = len(result["text"]) >= max_text - 4
        items = value.get("items") or []
        if detail == "full" or (detail == "auto" and count <= 60):
            result["items"] = items
            result["labels"] = labels
            if any(isinstance(it, dict) and int(it.get("level") or 0) > 0 for it in items):
                result["hint"] = (
                    "items[].level 为树层级（role=treeitem / aria-level）：父节点层级更小，"
                    "可先按层级选择父节点展开，再点击子节点；同层并列项可一次 click_many 批量点击。")
        else:
            if len(labels) > _VIEWPORT_HINT:
                result["labels"] = labels[:_VIEWPORT_HINT]
                result["labels_truncated"] = True
                result["hint"] = (
                    f"可点击元素共 {count} 个；labels 只保留前段。可用 pattern 正则过滤"
                    "（例如 pattern=\"^\\\\d+$\"），或用 detail=full 查看引用与坐标。"
                )
            else:
                result["labels"] = labels
            result.setdefault(
                "hint",
                "labels 为当前视口内可点击元素的文本，按 DOM 顺序用 | 分隔。"
                "把 labels（任意顺序）交给 computer_browser action=click_many，"
                "例如 items=\"3,17,42,...\"；或传 nx 引用。"
            )
        result["output"] = (f"网页「{result['title'] or result['url']}」当前视口可点击元素 "
                            f"{count} 个")
        return result

    def _lookup(self, targets: list, method: str, scroll: bool,
                require_viewport: bool) -> dict:
        session = self._ensure_session()
        args = {"targets": targets, "method": method, "scroll": scroll,
                "requireViewport": require_viewport}
        value = session.evaluate(_CLICK_JS % json.dumps(args, ensure_ascii=False),
                                 timeout=15.0)
        if not isinstance(value, dict):
            raise CdpError("点击目标解析返回格式异常")
        return value

    def _dispatch_clicks(self, points: list[dict], button: str = "left",
                         delay_ms: float = 0.0, hold_ms: float = 0.0) -> None:
        session = self.session
        if session is None:
            raise CdpError("浏览器未连接")
        flags = {"left": 1, "right": 2, "middle": 4}.get(button, 1)
        for point in points:
            x = float(point.get("x"))
            y = float(point.get("y"))
            session.call("Input.dispatchMouseEvent",
                         {"type": "mouseMoved", "x": x, "y": y})
            session.call("Input.dispatchMouseEvent",
                         {"type": "mousePressed", "x": x, "y": y,
                          "button": button, "buttons": flags, "clickCount": 1})
            if hold_ms > 0:
                time.sleep(hold_ms / 1000.0)
            session.call("Input.dispatchMouseEvent",
                         {"type": "mouseReleased", "x": x, "y": y,
                          "button": button, "buttons": 0, "clickCount": 1})
            if delay_ms > 0:
                time.sleep(delay_ms / 1000.0)

    @staticmethod
    def _pointer_from_point(point: dict, viewport: dict) -> dict:
        display_w, display_h = GuestBrowser._display_size()
        try:
            dpr = float(viewport.get("dpr") or 1) or 1.0
            offset_x = (float(viewport.get("outerW") or 0) - float(viewport.get("w") or 0)) / 2.0
            offset_y = float(viewport.get("outerH") or 0) - float(viewport.get("h") or 0)
            px = (float(viewport.get("screenX") or 0) + offset_x + float(point.get("x"))) * dpr
            py = (float(viewport.get("screenY") or 0) + max(0.0, offset_y) + float(point.get("y"))) * dpr
        except (TypeError, ValueError):
            px = py = 0.0
        if display_w and display_h and 0 <= px <= display_w and 0 <= py <= display_h:
            x, y = int(round(px)), int(round(py))
        else:
            x = int(round(float(point.get("x") or 0)))
            y = int(round(float(point.get("y") or 0)))
        return {"x": x, "y": y, "screen_w": display_w, "screen_h": display_h}

    def click(self, params: dict) -> dict:
        target = params.get("target", params.get("ref", params.get("label",
                 params.get("text", params.get("item")))))
        if target is None and params.get("x") is not None and params.get("y") is not None:
            target = [int(params["x"]), int(params["y"])]
        if target is None or (isinstance(target, str) and not target.strip()):
            return {"ok": False, "error": "缺少点击目标：target（文本或 nx 引用）或 x/y"}
        method = str(params.get("method") or "input").lower()
        if method not in ("input", "dom"):
            method = "input"
        button = str(params.get("button") or "left").lower()
        lookup = self._lookup([target], method, True, False)
        started = time.perf_counter()
        clicked = 0
        if method == "dom":
            clicked = int(lookup.get("clicked") or 0)
        else:
            points = lookup.get("points") or []
            if points:
                self._dispatch_clicks(points, button)
                clicked = len(points)
        elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        if not clicked:
            return {"ok": False, "error": f"没有找到可点击目标：{target}",
                    "missing": lookup.get("missing") or [str(target)]}
        result = {
            "ok": True, "clicked": clicked, "method": method,
            "elapsed_ms": elapsed_ms, "action": "click",
            "output": f"已在网页中点击「{target}」",
        }
        if lookup.get("points"):
            point = lookup["points"][0]
            pointer = self._pointer_from_point(point, lookup.get("viewport") or {})
            result["pointer"] = pointer
            result["pointer_trace"] = [{
                "x": pointer["x"], "y": pointer["y"],
                "label": _target_label(target, point),
            }]
        if params.get("after_eval"):
            self._attach_after_eval(result, params.get("after_eval"))
        return result

    def click_many(self, params: dict) -> dict:
        raw = params.get("items")
        if raw is None:
            raw = params.get("order", params.get("targets", params.get("clicks")))
        items = _parse_items(raw)
        if not items:
            return {"ok": False, "error": "缺少 items：按点击顺序给出标签/引用/坐标列表",
                    "hint": "例如 items=\"283,17,5,42\"，或 [\"283\",\"17\",...]；"
                            "坐标为 \"x,y\" 或 [x,y]。"}
        if len(items) > MAX_TARGETS:
            return {"ok": False,
                    "error": f"单次最多 {MAX_TARGETS} 个点击目标，收到 {len(items)} 个"}
        try:
            limit = int(params.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        if limit > 0:
            items = items[:limit]
        method = str(params.get("method") or "input").lower()
        if method not in ("input", "dom"):
            method = "input"
        button = str(params.get("button") or "left").lower()
        try:
            delay_ms = max(0.0, min(1000.0, float(params.get("delay_ms") or 0)))
            hold_ms = max(0.0, min(1000.0, float(params.get("hold_ms") or 0)))
        except (TypeError, ValueError):
            delay_ms = hold_ms = 0.0
        started = time.perf_counter()
        clicked = 0
        missing: list = []
        last_viewport: dict = {}
        last_point: dict | None = None
        trace: list[dict] = []
        # 逐个实时解析再点击：列表在点击后会重排（文件树、收件箱等），
        # 一次预解析全部坐标会把后续点击落到相邻行上。
        for item in items:
            lookup = self._lookup([item], method, False, method == "input")
            viewport = lookup.get("viewport") or last_viewport
            if viewport:
                last_viewport = viewport
            if method == "dom":
                count = int(lookup.get("clicked") or 0)
                if count:
                    clicked += count
                else:
                    missing.extend(lookup.get("missing") or [str(item)])
                continue
            points = lookup.get("points") or []
            if not points:
                missing.extend(lookup.get("missing") or [str(item)])
                continue
            point = points[0]
            self._dispatch_clicks([point], button, delay_ms, hold_ms)
            clicked += 1
            last_point = point
            pointer = self._pointer_from_point(point, viewport)
            trace.append({
                "x": pointer["x"], "y": pointer["y"],
                "label": _target_label(item, point),
            })
        elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        cpm = int(round(clicked * 60000.0 / elapsed_ms)) if clicked else 0
        result = {
            "ok": clicked > 0,
            "requested": len(items),
            "clicked": clicked,
            "missing_count": len(missing),
            "missing": missing[:20],
            "method": method,
            "elapsed_ms": elapsed_ms,
            "clicks_per_minute": cpm,
        }
        if not clicked:
            result["error"] = "没有解析到任何可点击目标"
            return result
        if last_point is not None:
            result["pointer"] = self._pointer_from_point(last_point, last_viewport)
        if trace:
            result["pointer_trace"] = compact_trace(trace)
        if params.get("after_eval"):
            self._attach_after_eval(result, params.get("after_eval"))
        result["output"] = (
            f"网页批量点击 {clicked}/{len(items)} 次，用时 {elapsed_ms} ms"
            f"（{cpm} 次/分钟）"
            + (f"，{len(missing)} 个目标未找到" if missing else "")
        )
        return result

    def _attach_after_eval(self, result: dict, expression: object) -> None:
        code = str(expression or "").strip()
        if not code:
            return
        try:
            value = self._ensure_session().evaluate(code, timeout=15.0)
            if isinstance(value, str) and len(value) > 4000:
                result["after_eval"] = value[:4000]
                result["after_eval_truncated"] = True
            else:
                result["after_eval"] = value
        except Exception as exc:
            result["after_eval_error"] = str(exc)[:300]

    def eval_js(self, params: dict) -> dict:
        code = str(params.get("expression") or "").strip()
        if not code:
            return {"ok": False, "error": "缺少 expression"}
        session = self._ensure_session()
        value = session.evaluate(code, timeout=20.0)
        if isinstance(value, str) and len(value) > 6000:
            value = value[:6000]
            truncated = True
        else:
            truncated = False
        return {"ok": True, "value": value, "truncated": truncated,
                "output": "网页表达式已执行"}

    def type_text(self, params: dict) -> dict:
        text = str(params.get("text") or "")
        if not text:
            return {"ok": False, "error": "缺少 text"}
        session = self._ensure_session()
        session.call("Input.insertText", {"text": text}, timeout=10.0)
        if params.get("submit"):
            self.press_key({"key": "Enter"})
        return {"ok": True, "chars": len(text),
                "output": f"已向网页输入 {len(text)} 个字符"
                          + ("并回车" if params.get("submit") else "")}

    def press_key(self, params: dict) -> dict:
        raw = str(params.get("key") or params.get("keys") or "").strip()
        if not raw:
            return {"ok": False, "error": "缺少 key，例如 Enter / Tab / Escape"}
        parts = [part.strip().lower() for part in re.split(r"[+\s]+", raw) if part.strip()]
        modifiers = 0
        key_name = ""
        for part in parts:
            if part in _MODIFIERS:
                modifiers |= _MODIFIERS[part]
            else:
                key_name = part
        if not key_name:
            return {"ok": False, "error": f"无法识别的按键：{raw}"}
        session = self._ensure_session()
        hit = _KEYS.get(key_name)
        if hit:
            key, code, vk, text = hit
            down = {"type": "rawKeyDown", "key": key, "code": code,
                    "windowsVirtualKeyCode": vk, "modifiers": modifiers}
            if text:
                down["text"] = text
            session.call("Input.dispatchKeyEvent", down, timeout=10.0)
            session.call("Input.dispatchKeyEvent",
                         {"type": "keyUp", "key": key, "code": code,
                          "windowsVirtualKeyCode": vk, "modifiers": modifiers},
                         timeout=10.0)
            return {"ok": True, "key": raw, "output": f"已发送按键 {raw}"}
        if len(key_name) == 1 and key_name.isalnum():
            char = key_name
            key = char.upper() if modifiers & 8 else char
            code = f"Key{char.upper()}" if char.isalpha() else f"Digit{char}"
            vk = ord(char.upper())
            text = char if not (modifiers & ~8) else ""
            down = {"type": "keyDown", "key": key, "code": code,
                    "windowsVirtualKeyCode": vk, "modifiers": modifiers}
            if text:
                down["text"] = text
            session.call("Input.dispatchKeyEvent", down, timeout=10.0)
            session.call("Input.dispatchKeyEvent",
                         {"type": "keyUp", "key": key, "code": code,
                          "windowsVirtualKeyCode": vk, "modifiers": modifiers},
                         timeout=10.0)
            return {"ok": True, "key": raw, "output": f"已发送按键 {raw}"}
        return {"ok": False, "error": f"不支持的按键：{raw}",
                "hint": "可用：Enter/Tab/Escape/Backspace/Delete/ArrowUp/ArrowDown/"
                        "ArrowLeft/ArrowRight/Home/End/PageUp/PageDown/Space，"
                        "或单字母数字，可带 ctrl/shift/alt 组合。"}

    def close(self) -> dict:
        closed = False
        if self.session is not None:
            try:
                self.session.close()
            except Exception:
                pass
            self.session = None
        if self.proc is not None and self.proc.poll() is None:
            try:
                subprocess.run(["taskkill.exe", "/PID", str(self.proc.pid), "/T", "/F"],
                               capture_output=True, timeout=10,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                closed = True
            except Exception:
                try:
                    self.proc.kill()
                    closed = True
                except OSError:
                    pass
        elif self.port and self.launched_by_us:
            try:
                session = CdpConnection(
                    (http_json(f"http://127.0.0.1:{self.port}/json/version", timeout=1.5)
                     or {}).get("webSocketDebuggerUrl") or "").connect()
                session.call("Browser.close", timeout=3.0)
                session.close()
                closed = True
            except Exception:
                pass
        self.proc = None
        self.port = 0
        self.launched_by_us = False
        return {"ok": True, "closed": closed,
                "output": "已关闭模型电脑中的调试浏览器" if closed else "浏览器连接已断开"}

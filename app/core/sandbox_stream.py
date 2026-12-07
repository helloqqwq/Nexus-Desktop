"""模型电脑实时画面的本地 HLS 服务。

客户机代理把连续 H.264/fMP4 短片段写到本次 control/video 目录；宿主只向
主界面提供播放列表、初始化段和当前保留的媒体段。服务仅绑定 127.0.0.1，
随机端口与每次运行随机 token，不暴露到局域网，也不提供目录遍历。
"""
from __future__ import annotations

import mimetypes
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_TS_PACKET = 188


def _looks_complete(name: str, data: bytes) -> bool:
    """判断从共享目录读到的内容是否已经写完整。

    客户机是先截断再写入的，宿主可能正好读到空文件或半截内容。播放列表必须
    以 #EXTM3U 开头并以换行结尾；MPEG-TS 分片必须是 188 字节的整数倍且以
    同步字节 0x47 开头。不满足时继续重试，避免把半截数据交给播放器。
    """
    if not data:
        return False
    if name.endswith(".m3u8"):
        text = data.lstrip(b"\xef\xbb\xbf")
        return text.startswith(b"#EXTM3U") and text.endswith(b"\n")
    if name.endswith(".ts"):
        return len(data) % _TS_PACKET == 0 and data[:1] == b"\x47"
    return True


class VideoStreamServer:
    def __init__(self, run_root: Path):
        self.root = Path(run_root) / "control" / "video"
        self.root.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(24)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port = 0

    def start(self) -> dict:
        if self._httpd is not None:
            return self.info()
        root = self.root.resolve()
        token = self.token

        class Handler(BaseHTTPRequestHandler):
            server_version = "NexusComputerVideo/1.0"

            def log_message(self, _fmt, *_args):
                return

            def _send(self, status: int, data: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                self.send_header("Pragma", "no-cache")
                self.send_header("X-Content-Type-Options", "nosniff")
                # 主界面由 pywebview 的本地 HTTP 服务提供，与本服务端口不同，
                # hls.js 读取播放列表属于跨域请求；缺少这些头会被浏览器直接拦截。
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "*")
                self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

            def do_OPTIONS(self):  # noqa: N802 - BaseHTTPRequestHandler API
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "*")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _read(self, path: Path, name: str) -> bytes | None:
                # 客户机在共享目录里重写播放列表、复制分片时会出现短暂占用或
                # 半写状态。这里既重试读取失败，也重试“读到了但不完整”的内容：
                # 把半截播放列表交给 hls.js 会触发 levelParsingError 致命错误，
                # 播放器随即销毁重建，画面表现为长时间卡住。
                last: OSError | None = None
                for attempt in range(8):
                    try:
                        data = path.read_bytes()
                    except OSError as exc:
                        last = exc
                        time.sleep(0.06)
                        continue
                    if _looks_complete(name, data):
                        return data
                    time.sleep(0.06)
                if last is not None:
                    raise last
                return None

            def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler API
                # /<token>/<file>；不接受 query、绝对路径或子目录。
                prefix = "/" + token + "/"
                if not self.path.startswith(prefix) or "?" in self.path:
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                name = self.path[len(prefix):]
                if not name or "/" in name or not _SAFE_NAME.match(name):
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                try:
                    path = (root / name).resolve()
                    path.relative_to(root)
                    if not path.is_file():
                        self._send(404, b"not ready", "text/plain; charset=utf-8")
                        return
                    data = self._read(path, name)
                except (OSError, ValueError):
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                if data is None:
                    # 内容始终不完整：按“尚未就绪”处理，让播放器重试而不是解析失败。
                    self._send(503, b"incomplete", "text/plain; charset=utf-8")
                    return
                if name.endswith(".m3u8"):
                    mime = "application/vnd.apple.mpegurl"
                    # 共享目录可能短暂锁定播放列表；读取失败时下一次轮询即可。
                    try:
                        text = data.decode("utf-8-sig")
                        text = text.replace("\r\n", "\n")
                        data = text.encode("utf-8")
                    except UnicodeDecodeError:
                        pass
                elif name.endswith(".ts"):
                    mime = "video/mp2t"
                elif name.endswith(".m4s") or name == "init.mp4":
                    mime = "video/mp4"
                else:
                    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
                self._send(200, data, mime)

        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            httpd.daemon_threads = True
            self._httpd = httpd
            self.port = int(httpd.server_address[1])
            self._thread = threading.Thread(
                target=httpd.serve_forever, name="nexus-computer-video", daemon=True)
            self._thread.start()
        except OSError:
            self.stop()
            raise
        return self.info()

    def info(self) -> dict:
        return {
            "ready": bool(self._httpd),
            "port": self.port,
            "token": self.token,
            "base_url": f"http://127.0.0.1:{self.port}/{self.token}/" if self.port else "",
            "playlist": "index.m3u8",
        }

    def stop(self) -> None:
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:
                pass
        self._thread = None
        self.port = 0

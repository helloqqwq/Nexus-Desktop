import http.server
import json
import os
import socketserver
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "head-path.json")
PORT = 8765

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = self.path.split("?")[0]
        if path != "/save":
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n <= 0 or n > 5_000_000:
                raise ValueError("bad content length")
            data = json.loads(self.rfile.read(n).decode("utf-8"))
            if not isinstance(data.get("strokes"), list):
                raise ValueError("missing strokes")
            data["savedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            tmp = OUT + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False)
            os.replace(tmp, OUT)
            self._send_json(
                200,
                {
                    "ok": True,
                    "strokes": len(data["strokes"]),
                    "bytes": os.path.getsize(OUT),
                },
            )
            sys.stdout.write(
                "[%s] saved %d stroke(s) -> %s\n"
                % (time.strftime("%H:%M:%S"), len(data["strokes"]), OUT)
            )
            sys.stdout.flush()
        except Exception as exc:  # noqa: BLE001
            self._send_json(400, {"ok": False, "error": str(exc)})

    def log_message(self, fmt, *args):
        sys.stdout.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))
        sys.stdout.flush()


if __name__ == "__main__":
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Handler) as httpd:
        print("mouse-path server: http://localhost:%d" % PORT, flush=True)
        httpd.serve_forever()

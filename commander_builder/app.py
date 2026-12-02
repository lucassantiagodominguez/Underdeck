"""Desktop app: a local web UI shown in a native window (pywebview), or in the browser as fallback."""
from __future__ import annotations

import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .api import AppState
from .router import route

UI = Path(__file__).parent / "ui"
STATE = AppState()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/"):
            code, res = route(STATE, "GET", self.path)
            return self._json(res, code)
        try:
            name = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            f = (UI / name).resolve()
            if UI.resolve() not in f.parents or not f.is_file():
                return self._json({"error": "not found"}, 404)
            ctype = {"html": "text/html", "js": "text/javascript", "css": "text/css", "svg": "image/svg+xml", "json": "application/manifest+json", "png": "image/png"}.get(f.suffix[1:], "application/octet-stream")
            data = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def do_POST(self):
        try:
            body = self._body()
        except Exception as e:
            return self._json({"error": str(e)}, 400)
        code, res = route(STATE, "POST", self.path, body)
        self._json(res, code)


def lan_ip() -> str:
    """This computer's address on the local network (what the phone has to open)."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("192.168.0.1", 9))  # no packet is sent; just picks the LAN interface
            return sk.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def is_android() -> bool:
    import os
    return bool(os.environ.get("TERMUX_VERSION")) or "com.termux" in os.environ.get("PREFIX", "")


def serve(port: int = 0, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=STATE.load_db, daemon=True).start()
    return srv


def main():
    args = sys.argv[1:]
    lan = "--celu" in args or "--lan" in args
    port = int(args[args.index("--port") + 1]) if "--port" in args else (8765 if lan or is_android() else 0)
    try:
        srv = serve(port, "0.0.0.0" if lan else "127.0.0.1")
    except OSError:
        print(f"El puerto {port} está ocupado: ¿Underdeck ya está abierto? Abrí http://127.0.0.1:{port}/ o cerrá la otra ventana.")
        return
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    if lan:
        STATE.lan_url = f"http://{lan_ip()}:{srv.server_address[1]}/"
        print(f"\nPara usarla desde el celular, conectalo a la misma Wi-Fi y abrí:\n\n    {STATE.lan_url}\n")
        print("Cualquiera en esta red puede abrirla mientras esté corriendo. Cerrá esta ventana para apagarla.\n")
    if is_android():
        import subprocess
        print(f"Underdeck en {url}  (dejá Termux abierto; Ctrl+C para salir)")
        try:
            subprocess.run(["termux-open-url", url], check=False)
        except FileNotFoundError:
            print("Abrí esa dirección en Chrome.")
    elif "--browser" not in args and not lan:
        try:
            import webview  # pywebview: native window
            webview.create_window("Underdeck", url, width=1400, height=900, min_size=(1000, 650))
            webview.start()
            return
        except Exception as e:
            print(f"No pude abrir la ventana nativa ({e}); abro el navegador.")
    if not is_android():
        print(f"Underdeck en {url}  (Ctrl+C para salir)")
        webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

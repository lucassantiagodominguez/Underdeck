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
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/api/state":
                return self._json(STATE.state())
            if u.path == "/api/commanders":
                return self._json(STATE.commanders(q.get("q", ""), q.get("owned") == "1"))
            if u.path.startswith("/api/job/"):
                job = STATE.jobs.get(u.path.rsplit("/", 1)[-1])
                return self._json(job or {"status": "error", "error": "Trabajo inexistente"})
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
        u = urlparse(self.path)
        try:
            b = self._body()
            if STATE.db is None and u.path != "/api/state":
                return self._json({"error": "La base de cartas todavía se está cargando."}, 400)
            if u.path == "/api/link":
                return self._json({"job": STATE.add_link(b["url"])})
            if u.path == "/api/link/refresh":
                return self._json({"job": STATE.refresh_link(int(b["index"]))})
            if u.path == "/api/recommend":
                return self._json({"job": STATE.recommend(int(b.get("bracket", 4)), bool(b.get("owned", True)))})
            if u.path == "/api/keep":
                return self._json(STATE.set_keep(b["commanders"], b["card"], b.get("reason"), bool(b.get("remove"))))
            if u.path == "/api/archidekt/decks":
                return self._json(STATE.archidekt_decks(b["url"]))
            if u.path == "/api/archidekt/deck":
                return self._json(STATE.archidekt_deck(str(b["id"])))
            if u.path == "/api/file":
                return self._json(STATE.add_file(b["name"], b["content"]))
            if u.path == "/api/source/remove":
                return self._json(STATE.remove_source(int(b["index"])))
            if u.path == "/api/build":
                return self._json({"job": STATE.build(b["commander"], b.get("partner") or None, int(b.get("bracket", 3)))})
            if u.path == "/api/analyze":
                return self._json({"job": STATE.analyze(b["deck"], b.get("commander"), b.get("partner"), int(b.get("bracket", 3)))})
            self._json({"error": "not found"}, 404)
        except Exception as e:
            self._json({"error": str(e)}, 400)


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

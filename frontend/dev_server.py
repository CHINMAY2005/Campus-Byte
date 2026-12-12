"""Lightweight SPA dev server for Vanilla JS frontend (mirrors Vercel rewrite rules locally)."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sys

FRONTEND_DIR = Path(__file__).resolve().parent


class SPARequestHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0].lstrip("/")
        candidate = FRONTEND_DIR / path
        if path and candidate.exists() and candidate.is_file():
            return super().do_GET()
        # Fallback to index.html for SPA routes (/dashboard, /restaurants/..., /login, /signup)
        self.path = "/index.html"
        return super().do_GET()


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    handler = partial(SPARequestHandler, directory=str(FRONTEND_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"CampusBite frontend SPA dev server running at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

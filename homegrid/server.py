"""Server HTTP minimo (solo libreria standard) che espone l'API in JSON.

Serve anche l'interfaccia di prova (cartella web), che si può sostituire.
È pensato per lo sviluppo in locale, non per essere pubblicato su internet.
"""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import api, rooms
from .catalog import Catalog

MAX_BODY = 64 * 1024
WEB = Path(__file__).resolve().parent.parent / "web"
# Static files: any file inside web/, resolved and checked so no path escapes the folder.
PAGES = {"/": "index.html", "/app": "app.html"}
TYPES = {
    ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript",
    ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg", ".webp": "image/webp", ".avif": "image/avif", ".gif": "image/gif",
    ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff", ".wasm": "application/wasm",
    ".mp4": "video/mp4", ".webm": "video/webm", ".glb": "model/gltf-binary", ".txt": "text/plain",
}


def static_file(path: str) -> tuple[Path, str] | None:
    """Map a URL path to a file inside WEB, or None. Hidden and parked files are never served."""
    name = PAGES.get(path, path.lstrip("/"))
    parts = name.split("/")
    if not name or any(not part or part.startswith((".", "_")) for part in parts):
        return None
    kind = TYPES.get(Path(name).suffix.lower())
    if kind is None:
        return None
    root = WEB.resolve()
    target = (root / name).resolve()
    if root not in target.parents or not target.is_file():
        return None
    return target, kind


_LOCAL_ORIGIN = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?$")


def make_server(
    catalog: Catalog, port: int = 8000, allow_origin: str | None = None, model=None,
    models3d: dict[str, Path] | None = None, host: str = "127.0.0.1",
) -> ThreadingHTTPServer:
    # indirizzo -> file: si serve solo quello che è in questo elenco
    meshes = {f"/models/{key}.glb": path for key, path in (models3d or {}).items()}

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _send(self, status: int, body: dict | None = None) -> None:
            data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            origin = self.headers.get("Origin", "")
            if origin and (_LOCAL_ORIGIN.match(origin) or origin == allow_origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Vary", "Origin")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _send_file(self, path: Path, kind: str) -> None:
            try:
                data = path.read_bytes()
            except OSError:
                self._send(404, {"error": "file not found"})
                return
            self.send_response(200)
            if kind.startswith("text/"):
                kind += "; charset=utf-8"
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self) -> None:
            self._send(204)

        def do_GET(self) -> None:
            url = urlsplit(self.path)
            found = None if url.path.startswith("/api/") else static_file(url.path)
            if found:
                self._send_file(*found)
            elif url.path in meshes:
                self._send_file(meshes[url.path], "model/gltf-binary")
            elif url.path == "/api/info":
                items = catalog.all()
                ikea = bool(items) and all(i.source == "ikea" for i in items)
                self._send(
                    200,
                    {
                        "catalog": "ikea" if ikea else "sample",
                        "items": len(items),
                        "fetched": getattr(catalog, "fetched", None),
                        "models3d": len(meshes),
                        "categories": sorted({i.category for i in items}),
                        "model": None if model is None else {
                            "categories": sorted(model.categories),
                            "held_out": model.info.get("held_out"),
                        },
                    },
                )
            elif url.path == "/api/catalog":
                query = parse_qs(url.query)
                items = catalog.search(
                    query.get("q", [""])[0], query.get("category", [""])[0], limit=200
                )
                self._send(200, {"items": [item.to_dict() for item in items]})
            elif url.path == "/api/room-types":
                self._send(
                    200,
                    {
                        name: [
                            {"category": c, "quantity": q, "required": r} for c, q, r in wanted
                        ]
                        for name, wanted in rooms.ROOM_TYPES.items()
                    },
                )
            else:
                self._send(404, {"error": "unknown address"})

        def do_POST(self) -> None:
            if urlsplit(self.path).path != "/api/generate":
                self._send(404, {"error": "unknown address"})
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                length = -1
            if not 0 < length <= MAX_BODY:
                self._send(400, {"error": "request body missing or too large"})
                return
            try:
                request = json.loads(self.rfile.read(length))
                self._send(200, api.generate(request, catalog, model, models3d))
            except api.RequestError as error:
                self._send(400, {"error": str(error)})
            except (ValueError, RecursionError):
                self._send(400, {"error": "invalid JSON"})
            except Exception:
                self.log_error("internal error")
                self._send(500, {"error": "internal error"})
                raise

    return ThreadingHTTPServer((host, port), Handler)

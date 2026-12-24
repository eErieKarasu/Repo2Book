"""Loopback-only HTTP transport for the personal workbench."""

import json
import re
import shutil
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .storage import Problem, exclusive
from .studio import Studio

STATIC = Path(__file__).parent / "web"
TYPES = {
    "html": "text/html; charset=utf-8",
    "js": "text/javascript; charset=utf-8",
    "css": "text/css; charset=utf-8",
    "svg": "image/svg+xml",
    "md": "text/plain; charset=utf-8",
    "json": "application/json",
}
PAGE = r"(?:index|sources|[0-9]{2})"
READER = (
    rf"(?:site/{PAGE}\.html|assets/(?:reader\.css|path\.svg)|"
    rf"book/{PAGE}\.md|data/quality-report\.json)"
)
EXPORT = re.compile(
    rf"{READER}|LICENSE-PocketFlow|"
    r"data/(?:source-index|edition|knowledge|plan|quality-report|manifest)\.json"
)


def make_zip(folder, stream):
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for file in sorted(folder.glob("*/*")) + [folder / "LICENSE-PocketFlow"]:
            name = file.relative_to(folder).as_posix()
            if EXPORT.fullmatch(name) and file.is_file() and file.resolve() == file:
                archive.write(file, name)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        # Do not log user paths, headers, or requests.
        pass

    def headers_for(self, mime, size, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        policy = (
            "default-src 'none'; style-src 'self'; img-src 'self'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'none'"
        )
        if self.path in ("/", "/index.html"):
            policy += "; script-src 'self'; connect-src 'self'"
        self.send_header("Content-Security-Policy", policy)
        if mime == "application/zip":
            self.send_header("Content-Disposition", 'attachment; filename="Repo2Book.zip"')
        self.end_headers()

    def reply(self, data, status=200):
        body = json.dumps(data, ensure_ascii=True).encode()
        self.headers_for("application/json", len(body), status)
        self.wfile.write(body)

    def allowed(self):
        host = self.headers.get("Host")
        return (
            host == f"127.0.0.1:{self.server.server_port}"
            and self.headers.get("Sec-Fetch-Site") in (None, "same-origin", "none")
            and self.headers.get("Origin") in (None, "http://" + host)
        )

    def do_POST(self):
        if (
            not self.allowed()
            or self.headers.get("X-Repo2Book") != "1"
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply({"error": "仅可通过本机工作台访问。"}, 403)
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= 4 * 1024**2 or self.headers.get("Transfer-Encoding"):
                raise Problem("请求大小无效。")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not self.path.startswith("/api/"):
                raise Problem("无效请求。")
            result = self.server.studio.command(self.path[5:], data)
        except Problem as exc:
            return self.reply({"error": str(exc)}, 400)
        except (ValueError, RecursionError, RuntimeError, OSError):
            return self.reply({"error": "操作失败，请检查输入、目录权限和工作区。"}, 400)
        self.reply(result)

    def do_GET(self):
        if not self.allowed() and not (
            self.path == "/" and self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
        ):
            return self.reply({"error": "请使用启动时显示的本机地址。"}, 403)
        match = re.fullmatch(r"/books/([a-z0-9]+)/(sample|current|partial)/(.+)", self.path)
        try:
            if match:
                uid, version, file = match.groups()
                base = self.server.studio.folder(uid, version)
                if file == "export.zip":
                    with tempfile.TemporaryFile() as stream:
                        make_zip(base, stream)
                        self.headers_for("application/zip", stream.tell())
                        stream.seek(0)
                        shutil.copyfileobj(stream, self.wfile)
                    return
                if not re.fullmatch(READER, file):
                    raise Problem()
            else:
                base = STATIC
                file = "index.html" if self.path == "/" else self.path[1:]
                if not re.fullmatch(r"[a-z-]+\.(?:js|css|svg|html)", file):
                    raise Problem()
            path = base / file
            if path.resolve() != path:
                raise Problem()
            body = path.read_bytes()
        except (OSError, Problem):
            return self.reply({"error": "未找到资源。"}, 404)
        self.headers_for(TYPES[path.suffix[1:]], len(body))
        self.wfile.write(body)


class Server(ThreadingHTTPServer):
    def __init__(self, studio, port=0):
        self.studio = studio
        super().__init__(("127.0.0.1", port), Handler)


def serve(library, port):
    library = library.expanduser().resolve()
    with exclusive(library, True), Server(Studio(library), port) as server:
        print(
            f"Repo2Book 工作台   http://127.0.0.1:{server.server_port}/\n本地书架   {library}\n"
            "按 Ctrl+C 停止服务。",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.studio.stop.set()

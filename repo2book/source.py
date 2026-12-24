"""Freeze untrusted repositories as an in-memory, read-only text corpus."""

import fnmatch
import io
import os
import re
import stat
import tarfile
import zlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .storage import Problem, digest, read, write

GITHUB = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
SKIP = {
    ".git",
    ".hg",
    ".svn",
    ".bzr",
    ".cache",
    ".venv",
    "venv",
    "env",
    ".tox",
    "node_modules",
    "bower_components",
    "vendor",
    ".gradle",
    ".idea",
    ".vscode",
    ".next",
    ".nuxt",
    ".turbo",
    ".pnpm-store",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "__pycache__",
    "build",
    "out",
    "target",
    "dist",
    "coverage",
    ".ds_store",
    ".terraform",
    ".eggs",
    ".npm",
    ".yarn",
    ".bundle",
    ".parcel-cache",
    ".angular",
    ".dart_tool",
}
PRIVATE = re.compile(
    r"(^\.env($|\.)|\.env$|^\.?(aws|ssh|gnupg|kube|netrc|npmrc|pypirc|git-credentials|docker|passwords?)$"
    r"|(^|[._-])(credentials?|secrets?|tokens?|private[-_]?key|service[-_]?account|id_rsa|id_ed25519|id_ecdsa)([._-]|$)"
    r"|\.(pem|p12|key|keystore|jks|pfx|kdbx|tfstate|der|crt)$|^\.htpasswd$|^google-services\.json$)",
    re.IGNORECASE,
)
SENSITIVE = re.compile(
    r"-----BEGIN (?:\w+ )*PRIVATE KEY-----|(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30,}"
    r"|github_pat_[\w]{40,}|sk-[a-zA-Z0-9_-]{24,}|://[^/\s:@]+:[^/\s@]+@"
    r"|(?i:\b(api[_-]?key|access[_-]?token|password|client[_-]?secret)\b['\"]?\s*[:=]\s*['\"][^'\"\n]{8,}['\"])"
)
MAX_FILE, MAX_TEXT, MAX_ARCHIVE = 1024**2, 48 * 1024**2, 100 * 1024**2
MAX_FILES, MAX_MEMBERS = 30000, 150000


def origin(source: str, ref: str | None):
    match = GITHUB.fullmatch(source)
    if match and all(x.strip(".") for x in match.groups()):
        if ref and (len(ref) > 255 or any(ord(c) < 32 for c in ref) or ".." in ref):
            raise Problem("无效的 GitHub ref。")
        return {"kind": "github", "source": "/".join(match.groups()), "ref": ref or "HEAD"}
    if "://" in source or ref:
        raise Problem("仅支持 https://github.com/owner/repo 和本地目录。--ref 仅用于 GitHub。")
    return {"kind": "local", "source": str(Path(source).expanduser().resolve())}


def excluded(part):
    if part.lower() in SKIP or part.endswith((".egg-info", ".r2b", ".min.js", ".map", ".pyc")):
        return "ignored"
    if PRIVATE.search(part):
        return "sensitive"
    if part in {"", ".", ".."} or "\\" in part or not part.isprintable():
        return "unsafe-path"
    return ""


@dataclass
class Snapshot:
    origin: dict
    files: dict[str, str] = field(default_factory=dict)
    hashes: dict[str, str] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)
    total: int = 0
    version: str = ""

    def add(self, path, data):
        if not data or b"\0" in data:
            self.skipped[path] = "empty-or-binary"
            return
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            self.skipped[path] = "non-utf8"
            return
        if not text.strip() or any(ord(c) < 9 for c in text[:4096]):
            self.skipped[path] = "empty-or-binary"
            return
        if SENSITIVE.search(text):
            self.skipped[path] = "sensitive"
            return
        if path in self.files:
            raise Problem(f"重复文件路径 {path}")
        self.total += len(data)
        if len(self.files) >= MAX_FILES or self.total > MAX_TEXT:
            raise Problem("仓库超出 30000 文件或 48 MiB 文本限制，请选择范围更小的源目录。")
        self.files[path] = text
        self.hashes[path] = digest(data)

    def finish(self):
        if not self.files:
            raise Problem("未找到可用的 UTF-8 文本，请检查目录、排除项和文件大小。")
        self.version = self.origin.get("commit") or digest(self.hashes)
        return self

    def manifest(self):
        return {
            "origin": self.origin,
            "version": self.version,
            "files": self.hashes,
            "excluded": self.skipped,
            "exclusion_counts": dict(Counter(self.skipped.values())),
            "bytes": self.total,
        }

    def local(self, root):
        base = Path(self.origin["source"])
        if not base.is_dir() or base == root or root in base.parents:
            raise Problem("本地输入必须是存在的目录，且不能位于输出工作区内。")

        # fwalk does not follow directory symlinks. Reopen leaves relative to the
        # directory descriptor with O_NOFOLLOW to avoid racing a symlink swap.
        def fail(err):
            raise err

        for directory, dirs, names, fd in os.fwalk(base, onerror=fail, follow_symlinks=False):
            rel = Path(directory).relative_to(base)
            for part in sorted(dirs + names):
                if len(self.files) + len(self.skipped) > MAX_MEMBERS:
                    raise Problem("目录项过多，请缩小输入范围。")
                path = (rel / part).as_posix()
                mode = os.stat(part, dir_fd=fd, follow_symlinks=False).st_mode
                reason = excluded(part)
                if stat.S_ISDIR(mode):
                    child = base / path
                    if child == root or (child / ".repo2book").is_file():
                        reason = "output"
                    if not reason:
                        continue
                elif not stat.S_ISREG(mode):
                    reason = "link-or-special"
                if reason:
                    self.skipped[path] = reason
                    if part in dirs:
                        dirs.remove(part)
                    continue
                with os.fdopen(
                    os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb"
                ) as f:
                    info = os.fstat(f.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                        self.skipped[path] = "link-or-special"
                    elif info.st_size > MAX_FILE:
                        self.skipped[path] = "large"
                    else:
                        raw = f.read(MAX_FILE + 1)
                        if len(raw) != info.st_size:
                            raise Problem(f"读取期间文件发生变化：{path}，请重试。")
                        self.add(path, raw)
        return self.finish()

    def archive(self, filename):
        # Never extract into the filesystem, including for links or submodules.
        size = 0
        prefix = None
        with tarfile.open(filename, "r|gz") as archive:
            for index, item in enumerate(archive):
                size += item.size
                if size > 512 * 1024**2 or index >= MAX_MEMBERS:
                    raise Problem("GitHub 归档解压规模超限。")
                top, _, path = item.name.partition("/")
                if prefix is None:
                    prefix = top
                if (
                    not top.endswith("-" + self.origin["commit"])
                    or prefix != top
                    or ".." in item.name.split("/")
                ):
                    raise Problem("归档目录与指定 Commit 不匹配。")
                if not path or item.isdir():
                    continue
                reason = next((r for p in path.split("/") if (r := excluded(p))), "")
                if not item.isfile():
                    reason = "link-or-special"
                elif item.size > MAX_FILE:
                    reason = "large"
                if reason:
                    self.skipped[path] = reason
                    continue
                self.add(path, archive.extractfile(item).read())
        return self.finish()

    def evidence(self, path, start, end):
        if path not in self.files or start < 1 or end < start or end - start >= 80:
            raise Problem(f"引用超出范围：{path} L{start}–{end}")
        lines = self.files[path].splitlines()
        text = "\n".join(lines[start - 1 : end])
        if end > len(lines) or not text.strip() or len(text) > 6000:
            raise Problem(f"空白、过长或越界片段：{path} L{start}–{end}")
        return {"version": self.version, "path": path, "start": start, "end": end, "text": text}

    def check(self, ev):
        if ev != self.evidence(ev["path"], ev["start"], ev["end"]):
            raise Problem(f"证据与快照不一致：{ev['path']} L{ev['start']}")

    def tool(self, op, path="", query="", start=1, end=None, offset=0):
        """Only read returns citable spans. Searches and listings are leads."""
        result = {"version": self.version, "op": op}
        if op == "read":
            if path not in self.files or start < 1:
                raise Problem(f"未收录 {path} 或行号错误")
            lines = self.files[path].splitlines()
            last = min(end or start + 39, start + 79, len(lines))
            while last >= start and sum(len(x) + 1 for x in lines[start - 1 : last]) > 6000:
                last -= 1
            ev = self.evidence(path, start, last)
            return {**result, **ev, "lines": len(lines)}
        hits = []
        if op == "list":
            parts = path.removeprefix("./").rstrip("/")
            if parts == ".":
                parts = ""
            prefix = parts + "/" if parts else ""
            hits = sorted(
                {
                    prefix
                    + p[len(prefix) :].split("/")[0]
                    + ("/" if "/" in p[len(prefix) :] else "")
                    for p in self.files
                    if p.startswith(prefix)
                }
            )
        elif op == "find":
            hits = sorted(
                p for p in self.files if fnmatch.fnmatchcase(p, query) or query.lower() in p.lower()
            )
        elif op == "search" and query:
            for p in sorted(self.files):
                if path and not (p == path or p.startswith(path.rstrip("/") + "/")):
                    continue
                for i, line in enumerate(self.files[p].splitlines(), 1):
                    pos = line.lower().find(query.lower())
                    if pos >= 0:
                        hits.append(
                            {"path": p, "line": i, "text": line[max(0, pos - 70) : pos + 130]}
                        )
                        if len(hits) > offset + 24:
                            break
                if len(hits) > offset + 24:
                    break
        else:
            raise Problem("请选择 list / find / search（需要 query）/ read。")
        return {**result, "hits": hits[offset : offset + 24], "more": len(hits) > offset + 24}

    def intro(self):
        paths = sorted(self.files, key=lambda s: (s.count("/"), len(s), s))
        sample = []
        for choose in (
            lambda p: PurePosixPath(p).name.lower().startswith("readme"),
            lambda p: any(
                x in p.lower() for x in ("example", "sample", "demo", "test", "cookbook")
            ),
        ):
            for p in filter(choose, paths):
                try:
                    sample.append(self.tool("read", p, end=24))
                    break
                except Problem:
                    continue
        return {
            "version": self.version,
            "root": self.tool("list"),
            "files": len(paths),
            "paths": paths[:80],
            "examples": sample,
            "excluded": dict(Counter(self.skipped.values())),
        }


class GitHubQuota(Problem):
    """GitHub explicitly reported exhaustion of the REST API quota."""


def download(url, limit, accept="*/*", *, prefix=False):
    api = url.startswith("https://api.github.com/")
    stage = "解析提交" if api else "下载源码归档"
    try:
        with urlopen(
            Request(url, headers={"User-Agent": "Repo2Book/1", "Accept": accept}), timeout=60
        ) as response:
            if prefix:
                return response.read(limit)
            data = response.read(limit + 1)
            if len(data) > limit:
                raise Problem("GitHub 下载超出大小限制。")
            return data
    except HTTPError as exc:
        exc.close()
        headers = exc.headers or {}
        message = f"GitHub {stage}失败（HTTP {exc.code}）"
        if api and exc.code in (403, 429) and headers.get("X-RateLimit-Remaining") == "0":
            reset = ""
            try:
                when = datetime.fromtimestamp(int(headers.get("X-RateLimit-Reset", "")))
                reset = when.astimezone().strftime("，预计 %m-%d %H:%M:%S %Z 重置")
            except (ValueError, OverflowError, OSError):
                pass
            raise GitHubQuota(f"{message}，匿名 API 配额已用完{reset}。") from exc
        if exc.code in (404, 422):
            raise Problem(f"{message}，请检查仓库是否公开、分支或标签是否存在。") from exc
        if exc.code == 403:
            raise Problem(f"{message}，访问被拒绝，请检查仓库访问权限或改用本地目录。") from exc
        raise Problem(f"{message}，请稍后重试或改用本地目录。") from exc
    except OSError as exc:
        raise Problem(f"GitHub {stage}失败：{exc}") from exc


def resolve_commit(repo, ref):
    if re.fullmatch(r"[0-9a-fA-F]{40}", ref):
        return ref.lower()
    encoded = quote(ref, safe="")
    try:
        url = f"https://api.github.com/repos/{repo}/commits/{encoded}"
        sha = download(url, 512, "application/vnd.github.sha").decode("ascii", "replace").strip()
    except GitHubQuota as quota:
        # GitHub's git-archive PAX comment identifies the commit behind a moving ref.
        # Bound both reads. Never cache or extract this ref-named archive as the snapshot.
        try:
            url = f"https://codeload.github.com/{repo}/tar.gz/{encoded}"
            head = download(url, 16384, prefix=True)
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(head, 16384)
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
                sha = archive.pax_headers.get("comment", "")
            if not re.fullmatch(r"[0-9a-f]{40}", sha):
                raise Problem("归档头中没有完整的提交号。")
        except (Problem, tarfile.TarError, zlib.error, EOFError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, Problem) else "无法读取归档头。"
            raise Problem(
                f"{quota}备用解析失败，{reason}可稍后继续，或用完整的 40 位提交号新建任务。"
            ) from exc
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Problem("未取得有效的 GitHub Commit。")
    return sha


def snapshot(root, spec):
    previous = read(root / "snapshot.json")
    if previous and any(previous["origin"].get(k) != v for k, v in spec.items()):
        raise Problem("此工作区已绑定其他源码或 ref，请另用 -o 新建工作区。")
    if spec["kind"] == "local":
        snap = Snapshot(spec).local(root)
    else:
        repo = spec["source"]
        pinned = read(root / "pin.json")
        if pinned and any(pinned.get(k) != v for k, v in spec.items()):
            raise Problem("此目录已固定其他仓库版本，请指定新的输出目录。")
        if not pinned:
            sha = resolve_commit(repo, spec["ref"])
            pinned = {**spec, "commit": sha}
            write(root / "pin.json", pinned)
        filename = root / "source.tar.gz"
        if not filename.is_file():
            data = download(
                f"https://codeload.github.com/{repo}/tar.gz/{pinned['commit']}", MAX_ARCHIVE
            )
            temp = root / ".download"
            temp.write_bytes(data)
            temp.replace(filename)
        try:
            snap = Snapshot(pinned).archive(filename)
        except (tarfile.TarError, EOFError) as exc:
            raise Problem("归档损坏，请移走工作区中的 source.tar.gz 后重试。") from exc
    if previous and (previous["version"] != snap.version or previous["files"] != snap.hashes):
        raise Problem("源码快照已变化。原教材已保留，请为新版本另用 -o 生成。")
    if not previous:
        write(root / "snapshot.json", snap.manifest())
    return snap

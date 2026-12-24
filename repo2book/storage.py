"""Small atomic files and exclusive workspace ownership (macOS/Linux)."""

import fcntl
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path


class Problem(Exception):
    """An actionable error suitable for the CLI and quality report."""


def digest(data) -> str:
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def read(path: Path, default=None):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text("utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise Problem(f"无法解析 {path.name}，请检查 JSON 格式：{exc}") from exc


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


@contextmanager
def exclusive(root: Path, create: bool):
    marker = root / ".repo2book"
    if not marker.is_file():
        if not create:
            raise Problem(f"没有在 {root} 找到 Repo2Book 工作区。")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if any(root.iterdir()):
            raise Problem("请用 -o 指定独立空目录，避免覆盖已有文件。")
        marker.touch(mode=0o600, exist_ok=False)
    if marker.is_symlink():
        raise Problem("工作区标识不能是符号链接。")
    with marker.open("r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Problem("该工作区正在生成中，请稍后再试。") from exc
        yield


def point(root: Path, name: str, folder: Path):
    link = root / f".{name}.next"
    link.unlink(missing_ok=True)
    link.symlink_to(folder.relative_to(root), target_is_directory=True)
    link.replace(root / name)

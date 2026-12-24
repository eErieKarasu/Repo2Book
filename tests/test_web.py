"""Exercise the workbench against real workspaces and a loopback-only HTTP server."""

import io
import json
import re
import tarfile
import threading
from http.client import HTTPConnection
from urllib.parse import urljoin, urlsplit
from zipfile import ZipFile

import pytest

from repo2book.model import Chat
from repo2book.server import Server
from repo2book.storage import Problem, read, write
from repo2book.studio import Studio
from tests.sample import COMMIT, FIXTURES, PUBLIC, Curated

PROJECT = str(FIXTURES / "pocketflow")
KEY = "fixture-key-only"


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setenv("REPO2BOOK_API_KEY", KEY)
    monkeypatch.setenv("REPO2BOOK_BASE_URL", "https://example.org/v1")
    monkeypatch.setenv("REPO2BOOK_MODEL", "fixture")
    monkeypatch.setattr(Chat, "__call__", lambda self, messages: Curated()(messages))
    return Studio(tmp_path)


def start(studio, action="generate", **args):
    if action == "generate":
        args.setdefault("source", PROJECT)
        args.setdefault("kind", "local")
    data = {"action": action, "revision": studio.revision, **args}
    return studio.command("run", data)["id"]


def finish(studio, uid, status="completed"):
    studio.worker.join(10)
    item = studio.detail(uid)
    assert item["status"] == status, item["error"]
    return item


def test_edit_conflict_confirm_deepen_upgrade_verify_archive(studio):
    uid = start(studio, pause=True)
    item = finish(studio, uid, "planned")
    assert item["calls"] == 3 and not item["current"]
    plan = item["plan"]
    chapters = plan["chapters"]
    chapters.reverse()
    data = {"id": uid, "plan": plan, "draft": item["draft"]}
    with pytest.raises(Problem, match="依赖"):
        studio.command("save", data)
    chapters.reverse()
    chapters[0]["title"] = "新的第一章"
    chapters[0]["topics"][0]["depth"] = "quick"
    chapters[1]["topics"][0]["depth"] = "deep"
    result = studio.command("save", data)
    assert result["plan"]["chapters"][0]["topics"][0]["depth"] == "standard"
    with pytest.raises(Problem, match="重新载入"):
        start(studio, "confirm", **data)
    start(studio, "confirm", id=uid, plan=result["plan"], draft=result["draft"])
    result = finish(studio, uid)
    assert result["current"]["plan"][0] == "新的第一章"
    assert result["current"]["covered"]["flow"] == "deep"
    start(studio, "deepen", id=uid, topic="batch", depth="deep")
    assert finish(studio, uid)["current"]["covered"]["batch"] == "deep"
    start(studio, "upgrade", id=uid, depth="deep")
    assert finish(studio, uid)["depth"] == "deep"
    start(studio, "verify", id=uid)
    assert finish(studio, uid)["verification"]["status"] == "passed"
    studio.command("archive", {"id": uid})
    reopened = Studio(studio.library)
    assert reopened.listing()["items"][0]["archived"]
    assert reopened.folder(uid, "current").is_dir()
    reopened.command("archive", {"id": uid})
    assert not reopened.detail(uid)["archived"]
    assert all(KEY not in p.read_text() for p in studio.library.rglob("*.json"))


def test_partial_recovery_and_previous_edition(studio):
    uid = start(studio, budget=7)
    partial = finish(studio, uid, "partial")
    assert partial["partial"]["count"] == 1
    assert studio.folder(uid, "partial").is_dir()
    start(studio, "resume", id=uid)
    assert not finish(studio, uid)["partial"]
    old = studio.folder(uid, "current")
    start(studio, "upgrade", id=uid, depth="deep", budget=1)
    assert finish(studio, uid, "failed")["current"]["depth"] == "standard"
    assert studio.folder(uid, "current") == old
    start(studio, "resume", id=uid)
    assert finish(studio, uid)["current"]["depth"] == "deep"


def test_pause_restart_and_immutable_model_configuration(studio, monkeypatch):
    waiting = threading.Event()
    release = threading.Event()

    def slow(self, messages):
        waiting.set()
        assert release.wait(5)
        assert self.key == KEY
        return Curated()(messages)

    monkeypatch.setattr(Chat, "__call__", slow)
    uid = start(studio)
    assert waiting.wait(5)
    try:
        assert studio.detail(uid)["calls"] == 1
        with pytest.raises(Problem, match="已有任务"):
            start(studio)
        studio.command("pause", {"id": uid})
        studio.command(
            "settings",
            {
                "base": "http://localhost:11434/v1",
                "model": "local",
                "revision": studio.revision,
                "json_mode": False,
            },
        )
    finally:
        release.set()
    assert finish(studio, uid, "paused")["calls"] == 1
    meta = studio.library / f"{uid}.json"
    write(meta, {**read(meta), "status": "running", "stopping": True})
    reopened = Studio(studio.library)
    assert not reopened.detail(uid)["stopping"]
    start(reopened, "resume", id=uid)
    finish(reopened, uid)


def test_settings_and_source_guards(studio):
    assert KEY not in json.dumps(studio.listing())
    settings = {
        "revision": studio.revision,
        "base": "http://localhost:1234/v1",
        "model": "local",
        "json_mode": False,
    }
    assert not studio.command("settings", settings)["has_key"]
    assert studio.config["key"] == ""
    with pytest.raises(Problem, match="配置已更改"):
        studio.command("settings", settings)
    settings.update(key="new-key", revision=studio.revision)
    assert studio.command("settings", settings)["has_key"]
    assert "new-key" not in json.dumps(studio.listing())
    settings.update(base="https://api.openai.com/v1", key=KEY, revision=studio.revision)
    assert studio.command("settings", settings)["ready"]
    settings.update(key="", revision=studio.revision)
    assert not studio.command("settings", settings)["ready"]
    assert not studio.settings()["has_key"]
    settings.update(base="http://localhost:1234/v1", key=None, revision=studio.revision)
    studio.command("settings", settings)
    with pytest.raises(Problem):
        start(studio, source=PROJECT, kind="github")
    with pytest.raises(Problem):
        start(studio, source=str(studio.library))
    with pytest.raises(Problem):
        start(studio, budget=-1)
    assert "pocketflow" in studio.command("folders", {"path": str(FIXTURES)})["folders"]


def test_github_and_retry_before_first_snapshot(studio, monkeypatch):
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as bundle:
        bundle.add(PROJECT, arcname="project-" + COMMIT)
    calls = []

    def download(url, *args):
        calls.append(url)
        if len(calls) == 1:
            raise Problem("模拟下载中断")
        return COMMIT.encode() if "api.github.com" in url else archive.getvalue()

    monkeypatch.setattr("repo2book.source.download", download)
    uid = start(studio, source=PUBLIC, kind="github", ref="release/v2")
    assert "下载" in finish(studio, uid, "failed")["error"]
    start(studio, "resume", id=uid)
    assert finish(studio, uid)["current"]["version"] == COMMIT
    assert calls[1].endswith("release%2Fv2")


@pytest.fixture
def http(studio):
    with Server(studio) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def request(path, data=None, status=200, **headers):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                if data is None:
                    conn.request("GET", path, headers=headers)
                else:
                    conn.request(
                        "POST",
                        path,
                        json.dumps(data),
                        {"Content-Type": "application/json", "X-Repo2Book": "1", **headers},
                    )
                result = conn.getresponse()
                body = result.read()
                assert result.status == status, (path, body[:100])
                return body
            finally:
                conn.close()

        try:
            yield request
        finally:
            server.shutdown()
            thread.join()


def test_http_reader_links_and_export(studio, http):
    assert b"/app.js" in http("/")
    for asset in ("app.js", "editor.js", "art.js", "studio.css", "mark.svg", "ui.js"):
        assert http("/" + asset)
    listing = json.loads(http("/api/list", {}))
    assert len(listing["samples"]) == 3
    for sample in listing["samples"]:
        base = "/books/" + sample["id"] + "/sample/"
        for page in ["index", "sources", *[f"{i + 1:02}" for i in range(sample["count"])]]:
            path = base + "site/" + page + ".html"
            for link in re.findall(r'(?:href|src)="([^"]+)"', http(path).decode()):
                assert http(urlsplit(urljoin(path, link)).path)
        with ZipFile(io.BytesIO(http(base + "export.zip"))) as sample_zip:
            assert "LICENSE-PocketFlow" in sample_zip.namelist()
    uid = json.loads(
        http(
            "/api/run",
            {"action": "generate", "source": PROJECT, "kind": "local", "revision": studio.revision},
        )
    )["id"]
    finish(studio, uid)
    base = f"/books/{uid}/current/"
    assert http(base + "site/index.html")
    with ZipFile(io.BytesIO(http(base + "export.zip"))) as archive:
        files = archive.namelist()
        assert {
            "book/index.md",
            "site/01.html",
            "data/quality-report.json",
            "assets/path.svg",
        } <= set(files)
        assert not any("jobs" in f or "state.json" in f or ".." in f for f in files)


def test_http_origin_and_file_boundaries(http):
    http("/api/list", {}, 403, Origin="https://example.org")
    http("/api/list", {}, 403, Host="example.org")
    http("/api/list", {}, 403, **{"X-Repo2Book": "0"})
    http("/api/run", {"action": "bad"}, 400)
    http("/api/detail", {"id": "../anything"}, 400)
    for path in (
        "/../model.py",
        "/books/quick/sample/../state.json",
        "/books/quick/sample/data/edition.json",
        "/books/invalid/current/export.zip",
    ):
        http(path, status=404)

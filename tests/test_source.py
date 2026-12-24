import io
import tarfile
from urllib.error import HTTPError

import pytest

from repo2book.agent import collect, research
from repo2book.model import Runtime
from repo2book.schema import Findings
from repo2book.source import MAX_FILE, Snapshot, origin, snapshot
from repo2book.storage import Problem
from tests.sample import COMMIT, FIXTURES, PUBLIC, Curated


def test_snapshot_links_exclusions_and_version(tmp_path):
    base = tmp_path / "local"
    base.mkdir()
    (base / "main.unknown").write_text("hello\nworld\n")
    (base / ".env.dev").write_text("password=hello")
    (base / "credentials.json").write_text("{}")
    (base / "private.cfg").write_text('password = "never-record-me"')
    (base / "bin").write_bytes(b"a\0b")
    (base / "huge").write_bytes(b"x" * (MAX_FILE + 1))
    (base / "dist").mkdir()
    (base / "dist/code").write_text("ignore")
    outer = tmp_path / "external"
    outer.write_text("not a project file")
    (base / "link").symlink_to(outer)
    (base / "link2").symlink_to(tmp_path, target_is_directory=True)
    (base / "hard").hardlink_to(outer)
    root = base / "book"
    root.mkdir()
    (root / "file").write_text("generated")
    snap = snapshot(root, origin(str(base), None))
    assert set(snap.files) == {"main.unknown"}
    assert len(snap.skipped) == 10
    assert snap.skipped["private.cfg"] == "sensitive"
    assert snap.skipped["book"] == "output"
    assert "never-record-me" not in (root / "snapshot.json").read_text()
    assert snapshot(root, snap.origin).version == snap.version
    assert snap.evidence("main.unknown", 2, 2)["text"] == "world"
    with pytest.raises(Problem):
        snap.tool("read", "../external")
    with pytest.raises(Problem):
        snap.evidence("main.unknown", 2, 3)
    with pytest.raises(Problem):
        snap.check({**snap.evidence("main.unknown", 1, 2), "text": "edited"})


def archive_bytes(prefix=COMMIT, extra=None):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as t:
        for name in ["src/hi.rs", ".env", "link", *(extra or [])]:
            member = tarfile.TarInfo(f"repo-{prefix}/{name}")
            if name == "link":
                member.type = tarfile.SYMTYPE
                member.linkname = "/etc/hosts"
                t.addfile(member)
            else:
                member.size = 3
                t.addfile(member, io.BytesIO(b"abc"))
    return raw.getvalue()


def test_github_pin_and_archive_is_never_extracted(tmp_path, monkeypatch):
    calls = []

    def fake(url, *args):
        calls.append(url)
        return COMMIT.encode() if "api.github.com" in url else archive_bytes()

    monkeypatch.setattr("repo2book.source.download", fake)
    spec = origin(PUBLIC + ".git/", "release/v1")
    assert spec["source"] == "The-Pocket/PocketFlow"
    snap = snapshot(tmp_path, spec)
    assert snap.files == {"src/hi.rs": "abc"} and snap.version == COMMIT
    assert calls[0].endswith("/release%2Fv1") and calls[1].endswith(COMMIT)
    assert not (tmp_path / "src").exists()
    assert snapshot(tmp_path, spec).version == COMMIT and len(calls) == 2
    with pytest.raises(Problem, match="已绑定"):
        snapshot(tmp_path, origin(PUBLIC, "new"))


def rate_limited(monkeypatch, prefix, code=403):
    requests = []

    def fetch(request, timeout):
        url = request.full_url
        requests.append(url)
        if url.startswith("https://api.github.com/"):
            headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1798098410"}
            raise HTTPError(url, code, "quota", headers, None)
        if url.endswith("/" + COMMIT):
            return io.BytesIO(archive_bytes())
        return io.BytesIO(prefix)

    monkeypatch.setattr("repo2book.source.urlopen", fetch)
    return requests


def ref_archive(comment):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", pax_headers={"comment": comment}) as t:
        t.addfile(tarfile.TarInfo("repo-HEAD/"))
    return buffer.getvalue()


@pytest.mark.parametrize(("code", "ref"), [(403, "HEAD"), (429, "release/v1")])
def test_exhausted_quota_pins_before_downloading(tmp_path, monkeypatch, code, ref):
    requests = rate_limited(monkeypatch, ref_archive(COMMIT), code)
    spec = origin(PUBLIC, ref)
    snap = snapshot(tmp_path, spec)
    assert snap.version == COMMIT
    assert snap.files == {"src/hi.rs": "abc"}
    assert snapshot(tmp_path, spec).version == COMMIT
    assert len(requests) == 3
    assert requests[1].endswith("/tar.gz/" + ref.replace("/", "%2F"))
    assert requests[2].endswith("/tar.gz/" + COMMIT)


@pytest.mark.parametrize("prefix", [b"broken", ref_archive("invalid"), ref_archive(COMMIT[:12])])
def test_unusable_ref_header_keeps_workspace_unpinned(tmp_path, monkeypatch, prefix):
    requests = rate_limited(monkeypatch, prefix)
    with pytest.raises(Problem, match="配额已用完.*重置.*40 位"):
        snapshot(tmp_path, origin(PUBLIC, None))
    assert len(requests) == 2
    assert not (tmp_path / "pin.json").exists()
    assert not (tmp_path / "source.tar.gz").exists()


def test_permission_denied_does_not_trigger_quota_fallback(tmp_path, monkeypatch):
    def denied(request, timeout):
        assert request.full_url.startswith("https://api.github.com/")
        raise HTTPError(request.full_url, 403, "forbidden", {"X-RateLimit-Remaining": "5"}, None)

    monkeypatch.setattr("repo2book.source.urlopen", denied)
    with pytest.raises(Problem, match="访问被拒绝"):
        snapshot(tmp_path, origin(PUBLIC, None))


@pytest.mark.parametrize("raw", [archive_bytes(extra=["../unsafe"]), archive_bytes("0" * 40)])
def test_bad_archive(tmp_path, raw):
    path = tmp_path / "sample.tar.gz"
    path.write_bytes(raw)
    with pytest.raises(Problem):
        Snapshot({"commit": COMMIT}).archive(path)


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/o/r",
        "https://github.com.example/o/r",
        "https://github.com/../repo",
        "https://user:pass@github.com/x/y",
    ],
)
def test_restrict_input(url):
    with pytest.raises(Problem):
        origin(url, None)


def test_tools_and_unread_spans(tmp_path):
    s = snapshot(tmp_path, origin(str(FIXTURES / "mixed"), None))
    assert s.tool("list")["hits"] == ["client/", "server/"]
    assert s.tool("list", "client")["hits"] == ["client/score.ts"]
    assert s.tool("find", query="*.go")["hits"] == ["server/main.go"]
    hits = s.tool("search", query="/grade")
    assert len(hits["hits"]) == 2
    assert hits["hits"][0]["line"] == 2 and hits["hits"][1]["line"] == 10
    finding = Findings.model_validate(
        {
            "findings": [
                {
                    "claim": "客户端请求对应处理函数。",
                    "spans": [
                        {"path": h["path"], "start": h["line"], "end": h["line"]}
                        for h in hits["hits"]
                    ],
                }
            ]
        }
    )
    with pytest.raises(Problem, match="先 read"):
        collect(s, finding, [])
    result = collect(s, finding, [s.tool("read", h["path"]) for h in hits["hits"]])
    assert len(result["evidence"]) == 2


def test_two_empty_rounds_then_final(tmp_path):
    class Empty(Curated):
        def reply(self, d):
            return {"queries": [{"op": "search", "query": "never-exists"}]}

    model = Empty()
    rt = Runtime(tmp_path, 100, model)
    with pytest.raises(Problem, match="探索已停止"):
        research(rt, snapshot(tmp_path, origin(str(FIXTURES / "mixed"), None)))
    assert len(model.calls) == 3

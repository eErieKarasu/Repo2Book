import shutil

import pytest

from repo2book.cli import main
from repo2book.source import origin
from repo2book.storage import Problem, exclusive, read, write
from repo2book.workflow import Workflow
from tests.sample import CASE, CORE, FIXTURES, Curated


@pytest.fixture
def src(tmp_path):
    return shutil.copytree(FIXTURES / "pocketflow", tmp_path / "PocketFlow")


@pytest.fixture
def out(tmp_path):
    return tmp_path / "my book.r2b"


def build(src, out, model=None, depth="standard", **opts):
    return Workflow(out, model or Curated()).run(
        "generate", spec=origin(str(src), None), depth=depth, **opts
    )


@pytest.mark.parametrize("depth", ["quick", "standard", "deep"])
def test_three_levels_and_chain(src, out, depth):
    report = build(src, out, depth=depth)
    assert report["status"] == "completed"
    folder = out / "current"
    book = read(folder / "data/edition.json")
    flow = book["units"]["flow"]["lesson"]
    assert "default" in flow["prediction"] and "pass" in flow["prediction"]
    assert bool(flow["interview"]) == (depth != "quick")
    assert bool(flow["steps"]) == (depth == "deep")
    assert len(book["plan"]["chapters"]) == (2 if depth == "quick" else 3)
    evidence = read(folder / "data/source-index.json")["flow"]
    assert evidence["E6"]["path"] == CASE and "82" in evidence["E6"]["text"]
    assert evidence["E5"]["path"] == CORE and "return exec_res" in evidence["E5"]["text"]
    assert "return self._run(shared)" in evidence["E1"]["text"]
    assert "action or" in evidence["E4"]["text"]
    assert "Flow.post" in flow["points"][1 if depth == "quick" else 2]["explanation"]
    assert (folder / "site/sources.html").is_file()
    assert main(["verify", str(out)]) == 0


def test_plan_pauses_and_preserves_conflict(src, out):
    model = Curated()
    args = ["plan", str(src), "-o", str(out)]
    assert main(args, provider=model) == 0
    assert model.calls == ["overview", "overview", "plan"]
    assert not (out / "current").exists()
    assert not list(out.rglob("progress.json"))
    plan = read(out / "plan.json")
    write(out / "plan.json", {"chapters": [{"oops": "bad edit"}]})
    assert main(["resume", str(out)], provider=model) == 1
    assert model.calls == ["overview", "overview", "plan"]
    first, second, _third = plan["chapters"]
    write(out / "plan.json", {"chapters": [second, first]})
    assert main(["resume", str(out), "--confirm"], provider=model) == 1
    assert "依赖 node" in read(out / "quality-report.json")["errors"][0]
    assert read(next(out.glob("jobs/*/proposed.json"))) == plan
    assert not list(out.rglob("*.md"))
    second["topics"][0]["depth"] = "deep"
    write(out / "plan.json", {"chapters": [first, second]})
    assert main(["resume", str(out), "--confirm"], provider=model) == 0
    report = read(out / "quality-report.json")
    assert report["covered"] == {"node": "standard", "flow": "deep"}
    assert report["omitted_topics"] == ["batch"]


def test_sequential_deepen_resume_and_upgrade(src, out):
    build(src, out, depth="quick")
    a = (out / "current").resolve()
    m = Curated()
    result = Workflow(out, m).run("deepen", depth="deep", topic="flow")
    assert result["covered"] == {"node": "standard", "flow": "deep", "batch": "quick"}
    assert result["changes"]["batch"] == "reused"
    b = (out / "current").resolve()
    assert b != a and a.is_dir()
    flow_before = read(b / "data/edition.json")["units"]["flow"]
    step = Workflow(out, Curated()).run("upgrade", depth="standard", budget=3)
    assert step["status"] == "partial"
    assert step["missing"] == ["batch"]
    assert (out / "current").resolve() == b and (b / "site/index.html").is_file()
    assert (out / "partial/site/02.html").is_file() and not (out / "partial/site/03.html").exists()
    r = Curated()
    result = Workflow(out, r).run("upgrade", depth="standard")
    assert r.calls == ["write", "review"]
    assert result["covered"] == {"node": "standard", "flow": "deep", "batch": "standard"}
    assert not (out / "partial").exists()
    c = (out / "current").resolve()
    assert c != b and b.is_dir()
    assert flow_before == read(c / "data/edition.json")["units"]["flow"]
    assert Workflow(out).run("deepen", depth="deep", topic="flow") == result
    assert Workflow(out).run("upgrade", depth="quick") == result
    final = Workflow(out, Curated()).run("upgrade", depth="deep")
    assert final["changes"]["flow"] == "reused"
    assert set(final["covered"].values()) == {"deep"}


def test_missing_source_aborts_and_old_copy_survives(src, out):
    build(src, out)
    path = out / "current/site/index.html"
    old = path.read_bytes()
    (src / CASE).write_text("changed")
    with pytest.raises(Problem, match="快照已变化"):
        Workflow(out, Curated()).run("upgrade", depth="deep")
    assert path.read_bytes() == old
    assert read(out / "quality-report.json")["stage"] == "snapshot"


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("book/02.md", "必要引用"),
        ("data/source-index.json", "源码索引"),
        ("assets/path.svg", "链接"),
        ("site/01.html", "文件缺失"),
    ],
)
def test_verify_detects_tampering(src, out, path, reason):
    build(src, out)
    f = out / "current" / path
    if f.suffix == ".json":
        index = read(f)
        del index["flow"]["E5"]
        write(f, index)
    elif f.suffix == ".svg":
        f.unlink()
    elif f.suffix == ".md":
        write(f, f.read_text().replace("sources.md#src-flow-E5", ""))
    else:
        write(f, f.read_text() + " ")
    assert main(["verify", str(out)]) == 1
    assert reason in read(out / "verification.json")["errors"][0]


class Broken(Curated):
    def reply(self, d):
        if d["task"] == "write" and d["target"]["id"] == "flow":
            value = super().reply(d)
            value["points"][0]["refs"] = []
            return value
        return super().reply(d)


def test_partial_then_resume(src, out):
    model = Broken()
    report = build(src, out, model)
    assert report["status"] == "partial" and report["visible_chapters"] == [1, 3]
    assert "refs" in report["errors"][0]
    assert model.calls.count("write") == 4
    assert not (out / "current").exists()
    assert not (out / "partial/book/02.md").exists()
    assert "部分完成" in (out / "partial/site/index.html").read_text()
    m = Curated()
    assert Workflow(out, m).run("resume")["status"] == "completed"
    assert m.calls == ["write", "review"]


def test_review_research_and_revision(src, out):
    class Request(Curated):
        def reply(self, d):
            if d["task"] == "review" and self.calls.count("review") == 1:
                return {
                    "passed": False,
                    "issues": ["缺少边界"],
                    "questions": ["重试包住哪些阶段？"],
                    "checked_refs": [],
                }
            return super().reply(d)

    model = Request()
    assert build(src, out, model)["status"] == "completed"
    assert model.calls.count("research") == 8
    assert model.calls.count("review") == 4
    assert read(out / "current/data/edition.json")["units"]["node"]["revised"]


def test_stop_after_draft_does_not_repeat_write(src, out):
    class Interrupted(Curated):
        def reply(self, d):
            if d["task"] == "review":
                raise KeyboardInterrupt
            return super().reply(d)

    result = build(src, out, Interrupted())
    assert result["status"] == "failed" and not (out / "current").exists()
    m = Curated()
    assert Workflow(out, m).run("resume")["status"] == "completed"
    assert m.calls[0] == "review"


def test_no_model_and_lock(src, out, monkeypatch):
    for key in ["REPO2BOOK_API_KEY", "OPENAI_API_KEY", "REPO2BOOK_BASE_URL"]:
        monkeypatch.delenv(key, raising=False)
    assert main(["generate", str(src), "-o", str(out)]) == 1
    assert "REPO2BOOK_API_KEY" in read(out / "quality-report.json")["errors"][0]
    with exclusive(out, False), pytest.raises(Problem, match="正在生成"):
        Workflow(out).run("resume")
    assert Workflow(out, Curated()).run("resume")["status"] == "completed"


def test_untrusted_markdown(src, out):
    class Hostile(Curated):
        def reply(self, d):
            value = super().reply(d)
            if d["task"] == "write":
                value["example"] = "~~~\n<script>test()</script>\n~~~"
                value["further"] = '<img src="https://evil.example/"> [x](javascript:run) **bad**'
            return value

    assert build(src, out, Hostile())["status"] == "completed"
    html = (out / "current/site/01.html").read_text()
    assert "<script>" not in html and "<img" not in html and 'href="javascript:' not in html


def test_restore_missing_topic_and_its_prerequisite(src, out):
    class Focus(Curated):
        def reply(self, data):
            value = super().reply(data)
            if data["task"] == "overview" and "topics" in value:
                value["topics"][2]["requires"] = []
            return value

    build(src, out, Focus(), pause=True)
    original = read(out / "plan.json")
    write(out / "plan.json", {"chapters": original["chapters"][2:]})
    assert Workflow(out, Focus()).run("resume", confirm=True)["covered"] == {"batch": "standard"}
    m = Focus()
    result = Workflow(out, m).run("deepen", topic="flow", depth="deep")
    assert result["covered"] == {"batch": "standard", "node": "standard", "flow": "deep"}
    assert m.calls.count("write") == 2 and result["changes"]["batch"] == "reused"


def test_budget_saved_and_retry_after_bad_overview(src, out):
    class Wrong(Curated):
        def __call__(self, messages):
            if not self.calls:
                self.calls.append("malformed")
                return "not json", {}
            return super().__call__(messages)

    assert build(src, out, Wrong())["status"] == "completed"


def test_refusal_without_critical_evidence(src, out):
    class Blocked(Curated):
        def reply(self, d):
            if d["task"] == "research":
                return {"blocked": "缺少公开入口"}
            return super().reply(d)

    result = build(src, out, Blocked())
    assert result["status"] == "failed"
    assert result["covered"] == {}
    assert "缺少公开入口" in result["errors"][0]
    assert not (out / "current").exists()


def test_non_empty_non_workspace_untouched(src, tmp_path):
    foreign = tmp_path / "keep"
    foreign.mkdir()
    (foreign / "note").write_text("preserve")
    with pytest.raises(Problem, match="独立空目录"):
        build(src, foreign)
    assert list(foreign.iterdir()) == [foreign / "note"]


def test_upgrade_must_not_restore_omitted_topics(src, out):
    build(src, out, pause=True)
    first = read(out / "plan.json")["chapters"][0]
    write(out / "plan.json", {"chapters": [first]})
    Workflow(out, Curated()).run("resume", confirm=True)
    old = (out / "current").resolve()
    with pytest.raises(Problem, match="保持读者选定的范围"):
        Workflow(out, Curated()).run("upgrade", depth="deep")
    assert old == (out / "current").resolve()

    class Scoped(Curated):
        def reply(self, d):
            result = super().reply(d)
            if d["task"] == "plan":
                result["chapters"] = result["chapters"][:1]
            return result

    assert Workflow(out, Scoped()).run("resume")["covered"] == {"node": "deep"}

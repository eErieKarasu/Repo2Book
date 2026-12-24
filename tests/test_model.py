import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError

import pytest

from repo2book.model import Chat, Runtime, Stop
from repo2book.storage import read
from tests.sample import FIXTURES, point, qa


def mixed_reply(data):
    task = data["task"]
    if task in ("overview", "research"):
        results = data["tool_results"]
        if not results:
            return {
                "queries": [{"op": "find", "query": "*.ts"}, {"op": "search", "query": "/grade"}]
            }
        if len(results) == 2:
            return {
                "queries": [
                    {"op": "read", "path": hit["path"]} for hit in results[1]["result"]["hits"]
                ]
            }
        if task == "overview":
            return {
                "overview": "浏览器提交分数，服务端返回等级。",
                "route": ["输入分数", "发起请求", "判定等级"],
                "topics": [
                    {
                        "id": "grade",
                        "name": "成绩查询",
                        "tier": "core",
                        "reason": "贯穿客户端与处理器。",
                        "entry": "client/score.ts",
                    }
                ],
            }
        return {
            "findings": [
                {
                    "claim": "请求与响应通过 /grade 连接。",
                    "spans": [
                        {"path": "client/score.ts", "start": 1, "end": 5},
                        {"path": "server/main.go", "start": 4, "end": 10},
                    ],
                }
            ]
        }
    assert "tool_results" not in data
    if task == "plan":
        return {
            "chapters": [
                {
                    "title": "从一次请求读懂成绩判定",
                    "goal": "追踪请求和响应。",
                    "topics": [
                        {"id": "grade", "depth": data["depth"], "question": "60 分是否通过？"}
                    ],
                }
            ]
        }
    if task == "write":
        return {
            "intuition": "将请求想成一张带分数的便条。",
            "foundation": "查询参数以字符串方式传输。",
            "points": [
                point(
                    "从客户端到路由",
                    "check 向 /grade 传入 score。Go 将这个路径绑定到 grade。",
                    "E1",
                    "E2",
                ),
                point(
                    "边界在服务端",
                    "整数分数大于等于 60 时返回 pass。客户端把成功响应读为文本。",
                    "E1",
                    "E2",
                ),
            ],
            "language": "typescript",
            "example": "await check(60)",
            "prediction": "同源服务启动后，预期得到 pass。",
            "quiz": qa("59 呢？", "预期 fail。"),
            "interview": qa("分数是小数时呢？", "整数转换失败，返回 400，客户端抛错。"),
            "exploration": qa("怎样核对错误处理？", "沿 res.ok 追踪状态码，尝试传入 60.5。"),
            "further": "研究两种语言的数值表示。",
            "summary": "客户端发送字符串，服务端做整数判断。",
        }
    assert task == "review"
    assert "/grade" in data["evidence"]["E1"]["text"] and "/grade" in data["evidence"]["E2"]["text"]
    return {"passed": True, "issues": [], "checked_refs": ["E1", "E2"]}


def test_cli_over_http(tmp_path):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            assert self.headers["Authorization"] == "Bearer local-test-only"
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert payload["model"] == "fixture-model"
            assert payload["response_format"] == {"type": "json_object"}
            assert [m["role"] for m in payload["messages"]] == ["system", "user"]
            data = json.loads(payload["messages"][1]["content"])
            calls.append(data["task"])
            content = json.dumps(mixed_reply(data), ensure_ascii=False)
            response = {
                "choices": [{"message": {"content": content}}],
                "usage": {"total_tokens": 10},
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())

    server = HTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        env = dict(
            os.environ,
            REPO2BOOK_BASE_URL=f"http://127.0.0.1:{server.server_port}/v1",
            REPO2BOOK_API_KEY="local-test-only",
            REPO2BOOK_MODEL="fixture-model",
            REPO2BOOK_JSON_MODE="1",
            NO_PROXY="127.0.0.1",
        )
        out = tmp_path / "out"
        p = subprocess.run(
            [
                sys.executable,
                "-m",
                "repo2book",
                "generate",
                str(FIXTURES / "mixed"),
                "-o",
                str(out),
            ],
            capture_output=True,
            check=False,
            text=True,
            env=env,
            timeout=40,
        )
        assert p.returncode == 0, p.stderr
        assert len(calls) == 9
        report = read(out / "quality-report.json")
        assert report["model"]["reported_usage"]["total_tokens"] == 90
        assert report["depth"] == "standard"
        assert len(read(out / "current/data/source-index.json")["grade"]) == 2
        for f in out.rglob("*.json"):
            assert "local-test-only" not in f.read_text()
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


def test_retries_count_toward_budget(tmp_path, monkeypatch):
    class Busy:
        name = "busy"

        def __call__(self, messages):
            raise HTTPError("x", 429, "busy", {}, None)

    monkeypatch.setattr("repo2book.model.time.sleep", lambda _: None)
    run = Runtime(tmp_path, 1, Busy())
    with pytest.raises(Stop, match="预算"):
        run.ask("研究", "任务", {})
    assert run.report()["calls"] == 1
    run = Runtime(tmp_path, 2, Busy())
    with pytest.raises(Stop, match="HTTP 429"):
        run.ask("研究", "任务", {})
    assert run.report()["calls"] == 3


def test_custom_provider_never_inherits_unrelated_key(monkeypatch):
    monkeypatch.delenv("REPO2BOOK_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "not-for-custom-provider")
    monkeypatch.setenv("REPO2BOOK_BASE_URL", "https://llm.example/v1")
    assert Chat().key == ""
    monkeypatch.setenv("REPO2BOOK_BASE_URL", "http://llm.example/v1")
    with pytest.raises(Stop):
        Chat()


@pytest.mark.parametrize(
    "endpoint", ["https://[invalid", "https://example.org:bad", "http://localhost:0/v1"]
)
def test_bad_endpoint(monkeypatch, endpoint):
    monkeypatch.setenv("REPO2BOOK_BASE_URL", endpoint)
    with pytest.raises(Stop, match="REPO2BOOK_BASE_URL"):
        Chat()


def test_invalid_auth_header_does_not_echo_key(monkeypatch):
    monkeypatch.setenv("REPO2BOOK_API_KEY", "never-show-this\n")
    with pytest.raises(Stop) as error:
        Chat()
    assert "never-show-this" not in str(error.value)

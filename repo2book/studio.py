"""Local bookshelf and background jobs. Each book is a regular CLI workspace."""

import http.client
import re
import threading
from pathlib import Path
from typing import Literal
from urllib.error import HTTPError
from uuid import uuid4

from pydantic import Field, SecretStr

from .model import Chat, MissingKey, Stop, decode
from .schema import LEVELS, Depth, Id, Panorama, Plan, Record, Text, parse
from .source import origin
from .storage import Problem, digest, exclusive, read, write
from .workflow import Workflow, timestamp

SAMPLES = Path(__file__).parent / "samples"
if not SAMPLES.is_dir():
    SAMPLES = Path(__file__).parents[1] / "examples/PocketFlow-验收"


class Settings(Record):
    base: Text
    model: Text
    key: SecretStr | None = None
    json_mode: bool
    revision: str


class Request(Record):
    action: Literal["generate", "resume", "confirm", "upgrade", "deepen", "verify"]
    id: str = ""
    revision: str = ""
    source: Text | None = None
    kind: Literal["local", "github"] = "github"
    ref: str = ""
    pause: bool = False
    depth: Depth = "standard"
    topic: Id | None = None
    budget: int = Field(180, ge=1, le=10000)
    plan: Plan | None = None
    draft: str = ""


def directories(path):
    if not isinstance(path, str):
        raise Problem("请输入路径。")
    try:
        base = Path(path or ".").expanduser().resolve(strict=True)
        entries = sorted(
            item.name
            for item in base.iterdir()
            if not item.name.startswith(".") and not item.is_symlink() and item.is_dir()
        )
        return {
            "path": str(base),
            "parent": str(base.parent),
            "folders": entries,
            "home": str(Path.home()),
        }
    except (ValueError, RuntimeError, OSError) as exc:
        raise Problem("无法打开此目录，请检查路径和读取权限。") from exc


def summary(folder):
    report = read(folder / "data/quality-report.json")
    if report:
        return {
            "depth": report["depth"],
            "count": len(report["visible_chapters"]),
            "version": report["version"],
            "time": report["time"],
        }


class Studio:
    """The server owns the library lock. A worker never holds the UI lock during I/O to models."""

    def __init__(self, library):
        self.library = library.resolve()
        self.lock = threading.RLock()
        self.worker = None
        self.stop = threading.Event()
        self.config = Chat.defaults()
        self.revision = uuid4().hex
        self.items = {}
        for file in self.library.glob("*.json"):
            if not re.fullmatch("[0-9a-f]{32}", file.stem) or file.is_symlink():
                continue
            item = read(file)
            item["id"] = file.stem
            if item["status"] == "running":
                item.update(
                    status="paused", stopping=False, error="上次服务已停止，可从检查点继续。"
                )
            self.items[file.stem] = item

    def settings(self):
        try:
            Chat(settings=self.config)
            ready = True
        except Stop:
            ready = False
        return {
            "base": self.config["base"],
            "model": self.config["model"],
            "json_mode": self.config["json_mode"],
            "has_key": bool(self.config["key"]),
            "revision": self.revision,
            "ready": ready,
        }

    def configure(self, params, test):
        data = parse(Settings, params)
        with self.lock:
            self.check_revision(data.revision)
            base = data.base.rstrip("/")
            key = self.config["key"] if base == self.config["base"] else ""
            if data.key is not None:
                key = data.key.get_secret_value()
            config = {"base": base, "model": data.model, "key": key, "json_mode": data.json_mode}
            try:
                chat = Chat(settings=config)
            except MissingKey:
                if test or not self.config["key"] or key or data.key is None:
                    raise
            if not test:
                self.config = config
                self.revision = uuid4().hex
                return self.settings()
        try:
            content, _ = chat([{"role": "user", "content": '请只返回一个 JSON 对象 {"ok":true}'}])
            decode(content)
        except HTTPError as exc:
            raise Problem(f"模型 HTTP {exc.code}，请检查地址、鉴权和 JSON 模式。") from exc
        except (OSError, http.client.HTTPException) as exc:
            raise Problem("无法连接模型，请检查接口地址和网络。") from exc
        return {"ok": True}

    def check_revision(self, revision):
        if revision != self.revision:
            raise Problem("模型配置已更改，请刷新页面核对接口后再试。")

    def root(self, uid):
        if not isinstance(uid, str) or uid not in self.items:
            raise Problem("找不到这本教材。")
        path = self.library / (uid + ".r2b")
        if path.is_symlink():
            raise Problem("无效工作区。")
        return path

    def folder(self, uid, version):
        if uid in LEVELS and version == "sample":
            return SAMPLES / uid
        root = self.root(uid)
        if version not in ("current", "partial"):
            raise Problem("无效版本。")
        folder = (root / version).resolve()
        if folder.parent != root / "versions" or not folder.is_dir():
            raise Problem("该版本还没有可阅读的章节。")
        return folder

    def listing(self):
        with self.lock:
            items = []
            for uid, job in self.items.items():
                root = self.root(uid)
                item = {k: v for k, v in job.items() if k not in ("log", "request", "error")}
                item.update(current=summary(root / "current"), partial=summary(root / "partial"))
                items.append(item)
            items.sort(key=lambda i: i["time"], reverse=True)
            samples = [dict(id=d, **summary(SAMPLES / d)) for d in LEVELS]
            return {
                "items": items,
                "samples": samples,
                "settings": self.settings(),
                "library": str(self.library),
            }

    def detail(self, uid):
        with self.lock:
            root = self.root(uid)
            job = self.items[uid]
            plan = read(root / "plan.json")
            return dict(
                **job,
                folder=str(root),
                plan=plan,
                draft=digest(plan),
                knowledge=read(root / "knowledge.json"),
                report=read(root / "quality-report.json"),
                current=read(root / "current/data/quality-report.json"),
                partial=summary(root / "partial"),
                verification=read(root / "verification.json"),
            )

    def save(self, job):
        write(self.library / (job["id"] + ".json"), job)

    def edit(self, uid, draft, plan):
        root = self.root(uid)
        if self.items[uid]["status"] != "planned":
            raise Problem("只有待确认的大纲可以编辑。")
        with exclusive(root, False):
            state = read(root / "state.json")["job"]
            if not state or (root / "jobs" / state["id"] / "confirmed.json").exists():
                raise Problem("大纲已经确认。")
            if digest(read(root / "plan.json")) != draft:
                raise Problem("大纲已被修改，请重新载入后再保存。")
            knowledge = parse(Panorama, read(root / "knowledge.json"))
            plan.check(knowledge).apply(knowledge, self.items[uid]["depth"], {}, edited=True)
            write(root / "plan.json", plan.model_dump())
            return self.detail(uid)

    def command(self, command, data):
        if command in ("settings", "test"):
            return self.configure(data, command == "test")
        if command == "folders":
            return directories(data.get("path"))
        with self.lock:
            if command == "list":
                return self.listing()
            if command == "run":
                return self.start(parse(Request, data))
            uid = data.get("id")
            self.root(uid)
            job = self.items[uid]
            if command == "detail":
                return self.detail(uid)
            if command == "save":
                return self.edit(uid, data.get("draft"), parse(Plan, data.get("plan")))
            if command == "pause" and job["status"] == "running":
                self.stop.set()
                job["stopping"] = True
            elif command == "archive" and job["status"] != "running":
                job["archived"] = not job["archived"]
                self.save(job)
            else:
                raise Problem("当前状态不支持此操作，请刷新。")
            return {"id": uid}

    def start(self, data):
        if self.worker and self.worker.is_alive():
            raise Problem("已有任务在运行，请等待完成或先暂停当前任务。")
        action = data.action
        provider = None
        if action != "verify":
            self.check_revision(data.revision)
            provider = Chat(settings=self.config)
        args = {}
        if action == "generate":
            if not data.source:
                raise Problem("请指定源码仓库。")
            spec = origin(data.source, data.ref.strip() or None)
            if spec["kind"] != data.kind:
                raise Problem("请检查项目来源和仓库地址。")
            path = Path(spec["source"])
            if spec["kind"] == "local" and (not path.is_dir() or path.is_relative_to(self.library)):
                raise Problem("请选择书架以外的有效本地目录。")
            uid = uuid4().hex
            job = {
                "id": uid,
                "title": path.name or str(path),
                "spec": spec,
                "depth": data.depth,
                "archived": False,
            }
            self.items[uid] = job
            args = {"spec": spec, "depth": data.depth, "pause": data.pause}
        else:
            uid = data.id
            root = self.root(uid)
            job = self.items[uid]
            if action == "confirm":
                if not data.plan:
                    raise Problem("请先检查大纲。")
                self.edit(uid, data.draft, data.plan)
                action, args = "resume", {"confirm": True}
            elif action == "resume":
                if job["status"] not in ("paused", "failed", "partial"):
                    raise Problem("当前没有可继续的任务。")
                action, args = job["request"]
                if action != "verify" and read(root / "state.json", {}).get("job"):
                    action, args = "resume", {"confirm": args.get("confirm", False)}
                if action == "verify":
                    provider = None
            else:
                if job["status"] != "completed" and not (
                    action == "verify" and job["request"][0] == "verify"
                ):
                    raise Problem("请先完成当前任务。")
                if action == "deepen":
                    if data.topic not in parse(Panorama, read(root / "knowledge.json")).by_id:
                        raise Problem("请选择知识点。")
                    args = {"topic": data.topic, "depth": data.depth}
                if action == "upgrade":
                    args = {"depth": data.depth}
        self.stop.clear()
        job.update(
            status="running",
            request=[action, args],
            time=timestamp(),
            error="",
            log=[],
            calls=0,
            budget=data.budget,
            stage="snapshot",
            stopping=False,
            model=provider.name if provider else "",
            archived=False,
        )
        self.save(job)
        self.worker = threading.Thread(target=self.run, args=(job, provider), daemon=True)
        self.worker.start()
        return {"id": uid}

    def run(self, job, provider):
        def notify(message):
            with self.lock:
                job["stage"] = workflow.stage
                job["log"].append([timestamp(), message.strip()[:800]])

        def before_call(role, number):
            if self.stop.is_set():
                raise Stop("已在下一次模型请求前暂停。")
            with self.lock:
                job["calls"] = number
                notify(f"{role} · 第 {number} 次模型请求")

        action, args = job["request"]
        status, error = "failed", ""
        try:
            workflow = Workflow(
                self.root(job["id"]), provider, notify=notify, before_call=before_call
            )
            result = workflow.run(action, **args, budget=job["budget"])
            status = result["status"]
            error = "\n".join(result.get("errors", []))
            if action == "verify":
                notify("当前版本校验通过。")
            elif status == "completed":
                notify(f"教材已发布 · 共 {len(result['plan'])} 章")
            elif status == "planned":
                notify("大纲已准备好，等待确认。")
        except (Problem, OSError) as exc:
            error = str(exc)
        except Exception as exc:  # noqa: BLE001 - always retire failed background jobs
            error = f"任务异常中止（{type(exc).__name__}），请检查工作区后继续。"
        finally:
            with self.lock:
                if status in ("failed", "partial") and self.stop.is_set():
                    status = "paused"
                job.update(status=status, error=error, stopping=False, time=timestamp())
                if status == "completed":
                    job["depth"] = result["depth"]
                self.save(job)

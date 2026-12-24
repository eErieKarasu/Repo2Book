"""One serial workflow for creation, reader-edited plans and incremental upgrades."""

import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .agent import arrange, research, teach, validate_unit
from .book import export, verify
from .model import Runtime, Stop
from .schema import LEVELS, Chapter, Panorama, Plan, highest, parse
from .source import snapshot
from .storage import Problem, digest, exclusive, point, read, write


def event(message):
    print(message, file=sys.stderr, flush=True)


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def key_for(topic, target, plan):
    # Titles, chapter numbers and stronger-than-needed prerequisites are editorial.
    deps = {
        k: min(
            plan.targets[k].depth,
            "standard" if target.depth == "deep" else "quick",
            key=LEVELS.index,
        )
        for k in topic.requires
    }
    return digest([topic.model_dump(), target.model_dump(), deps])


def restore_topic(plan, knowledge, original, focus):
    """Reintroduce only the omitted parts of the requested prerequisite chain."""
    missing = set()
    pending = [focus]
    existing = plan.targets
    while pending:
        key = pending.pop()
        if key not in missing and key not in existing:
            missing.add(key)
            pending.extend(knowledge.by_id[key].requires)
    if not missing:
        return
    for chapter in original.chapters:
        selected = [
            t.model_copy(update={"depth": "quick"}) for t in chapter.topics if t.id in missing
        ]
        if not selected:
            continue
        title = "补充学习 · " + "与".join(knowledge.by_id[t.id].name for t in selected)
        while title in {ch.title for ch in plan.chapters}:
            title += "（续）"
        plan.chapters.append(
            Chapter(title=title, goal=" ".join(t.question for t in selected), topics=selected)
        )


def load_accepted(root, snap):
    current = root / "current"
    if not current.exists():
        return None
    verify(current, snap)
    return read(current / "data" / "edition.json")


def initial_report(stage, message):
    return {
        "status": "failed",
        "stage": stage,
        "errors": [str(message)],
        "time": timestamp(),
        "planned": [],
        "covered": {},
        "unverified": ["没有运行项目或示例。"],
    }


class Workflow:
    def __init__(self, root, provider=None, *, notify=event, before_call=None):
        self.notify = notify
        self.before_call = before_call
        self.root = Path(root).expanduser().resolve()
        self.provider = provider
        self.statefile = self.root / "state.json"
        self.reportfile = self.root / "quality-report.json"
        self.stage = "snapshot"
        self.rt = None

    def run(
        self, action, *, spec=None, depth=None, topic=None, pause=False, confirm=False, budget=180
    ):
        with exclusive(self.root, action == "generate"):
            try:
                return self._run(action, spec, depth, topic, pause, confirm, budget)
            except (Problem, OSError, KeyboardInterrupt) as exc:
                error = (
                    "用户中断，使用 resume 继续。"
                    if isinstance(exc, KeyboardInterrupt)
                    else str(exc)
                )
                if self.stage not in ("request", "verify"):
                    report = initial_report(self.stage, error)
                    if self.rt:
                        report["model"] = self.rt.report()
                    write(self.reportfile, report)
                if isinstance(exc, KeyboardInterrupt):
                    raise
                raise Problem(error) from exc

    def _run(self, action, spec, depth, topic, pause, confirm, budget):
        state = read(self.statefile, {})
        if not spec:
            spec = state.get("source")
        if not spec:
            raise Problem("尚未固定源码，请先 generate。")
        self.notify("正在核对源码快照…")
        self.snap = snapshot(self.root, spec)
        self.stage = "verify"
        if action == "verify":
            folder = self.root / "current"
            if not folder.exists():
                raise Problem("还没有可验收的完整版本。")
            try:
                verify(folder, self.snap)
            except Problem as exc:
                write(self.root / "verification.json", initial_report("verify", exc))
                raise
            result = read(folder / "data/quality-report.json")
            write(
                self.root / "verification.json",
                {"status": "passed", "version": self.snap.version, "time": timestamp()},
            )
            return result
        accepted = load_accepted(self.root, self.snap)
        self.stage = "request"
        active = state.get("job")
        if action == "resume":
            if not active:
                if accepted:
                    return accepted["report"]
                raise Problem("没有可恢复任务，请先 generate。")
            request = active["request"]
        else:
            if action != "generate" and not accepted:
                raise Problem("请先完成一本教材。")
            request = {"action": action, "depth": depth, "topic": topic, "pause": pause}
            if active and request != active["request"]:
                raise Problem("存在未完成任务，请先 resume；可用独立目录另建教材。")
            if accepted and not active:
                covered = accepted["report"]["covered"]
                if action == "deepen":
                    known = parse(Panorama, accepted["knowledge"]).by_id
                    if topic not in known:
                        raise Problem("请选择知识点 ID：" + "、".join(known))
                    before = covered.get(topic)
                else:
                    before = accepted["depth"]
                if before and highest(before, depth) == before:
                    self.notify("学习目标已覆盖，直接返回当前版本。")
                    return accepted["report"]
                if action == "generate":
                    raise Problem("该目录已有教材，请用 upgrade 提高全书目标。")
        if not active:
            active = {"id": uuid4().hex[:12], "request": request, "created": timestamp()}
            state = {"source": spec, "job": active}
            write(self.statefile, state)
        # Crash between switching the symlink and retiring the job.
        if accepted and accepted["job"] == active["id"]:
            write(self.statefile, {"source": spec, "job": None})
            write(self.reportfile, accepted["report"])
            return accepted["report"]
        job = self.root / "jobs" / active["id"]
        self.rt = Runtime(job, budget, self.provider, self.before_call)
        depth = accepted["depth"] if request["action"] == "deepen" else request["depth"]
        prior = parse(Plan, accepted["plan"]) if accepted else None
        covered = accepted["report"]["covered"] if accepted else {}
        self.stage = "overview"
        if not (self.root / "knowledge.json").is_file():
            self.notify("正在研究项目入口和知识依赖…")
            knowledge = research(self.rt, self.snap)
            write(self.root / "knowledge.json", knowledge.model_dump())
        knowledge = parse(Panorama, read(self.root / "knowledge.json"))
        knowledge.check(self.snap)
        if accepted and accepted["knowledge"] != knowledge.model_dump():
            raise Problem("知识地图与已发布版本不一致，请恢复 knowledge.json。")
        self.stage = "plan"
        draft = job / "proposed.json"
        frozen = job / "confirmed.json"
        editable = self.root / "plan.json"
        if not draft.exists():
            self.notify("正在安排学习路线…")
            if request["action"] == "deepen":
                plan = prior.model_copy(deep=True)
                original = parse(Plan, read(self.root / "initial-plan.json"))
                restore_topic(plan, knowledge, original, request["topic"])
                plan.apply(knowledge, depth, covered, (request["topic"], request["depth"]))
            else:
                plan = arrange(self.rt, knowledge, depth, prior).apply(knowledge, depth, covered)
            write(draft, plan.model_dump())
        if not accepted:
            write(self.root / "initial-plan.json", read(draft))
        if not frozen.exists():
            if request["pause"]:
                if not editable.exists():
                    write(editable, read(draft))
                if not confirm:
                    report = {
                        "status": "planned",
                        "stage": "plan",
                        "version": self.snap.version,
                        "plan": str(editable),
                        "model": self.rt.report(),
                    }
                    write(self.reportfile, report)
                    return report
                plan = parse(Plan, read(editable)).check(knowledge)
                plan.apply(knowledge, depth, covered, edited=True)
            else:
                plan = parse(Plan, read(draft))
            write(frozen, plan.model_dump())
        plan = parse(Plan, read(frozen)).check(knowledge, covered)
        write(editable, plan.model_dump())
        return self._compose(spec, job, plan, knowledge, depth, accepted)

    def _compose(self, spec, job, plan, knowledge, depth, accepted):
        self.stage = "chapters"
        units = {}
        changes = {}
        errors = []
        old = accepted["units"] if accepted else {}
        visible = []
        stopped = False
        for i, ch in enumerate(plan.chapters, 1):
            if stopped:
                break
            local = {t.id for t in ch.topics}
            missing = (
                {dep for key in local for dep in knowledge.by_id[key].requires}
                - local
                - units.keys()
            )
            if missing:
                errors.append(f"第 {i} 章缺少已通过的前提：" + "、".join(sorted(missing)))
                continue
            self.notify(f"[{i}/{len(plan.chapters)}] {ch.title}")
            chapter = {}
            revised = False
            for t in ch.topics:
                topic = knowledge.by_id[t.id]
                signature = key_for(topic, t, plan)
                folder = job / "units" / t.id
                checkpoint = folder / "accepted.json"
                try:
                    result = read(checkpoint)
                    if result:
                        changes[t.id] = "resumed"
                    elif t.id in old and old[t.id]["key"] == signature:
                        result = old[t.id]
                        changes[t.id] = "reused"
                    else:
                        context = {
                            "overview": knowledge.overview,
                            "route": knowledge.route,
                            "topic": topic.model_dump(),
                            "glossary": {key: value.name for key, value in knowledge.by_id.items()},
                            "target": t.model_dump(),
                            "chapter": ch.model_dump(),
                            "prerequisites": {k: knowledge.by_id[k].name for k in topic.requires},
                            "summaries": {
                                k: v["lesson"]["summary"]
                                for k, v in {**units, **chapter}.items()
                                if k in topic.requires or k in local
                            },
                        }
                        result = teach(
                            self.rt,
                            self.snap,
                            folder,
                            context,
                            t,
                            old.get(t.id, {}).get("research"),
                            allow_revision=not revised,
                        )
                        revised = revised or result["revised"]
                        result["key"] = signature
                        changes[t.id] = "revised" if t.id in old else "new"
                    if result.get("key") != signature:
                        raise Problem("检查点的教学目标不匹配。")
                    validate_unit(self.snap, t, result)
                    write(checkpoint, result)
                    chapter[t.id] = result
                    self.notify(f"  {topic.name} · {t.depth} · {changes[t.id]}")
                except (Problem, KeyboardInterrupt) as exc:
                    reason = str(exc) or "用户中断，请 resume。"
                    self.notify(f"  {topic.name} · {reason}")
                    errors.append(f"第 {i} 章 {t.id}：{reason}")
                    stopped = isinstance(exc, (Stop, KeyboardInterrupt))
                    break
            if len(chapter) == len(local):
                units.update(chapter)
                visible.append(i)
        self.stage = "export"
        complete = len(visible) == len(plan.chapters)
        covered = {key: u["target"]["depth"] for key, u in units.items()}
        exclusions = self.snap.manifest()["exclusion_counts"]
        report = {
            "status": "completed" if complete else ("partial" if visible else "failed"),
            "stage": "export" if complete else "chapters",
            "time": timestamp(),
            "version": self.snap.version,
            "depth": depth,
            "plan": [c.title for c in plan.chapters],
            "visible_chapters": visible,
            "planned": {k: v.depth for k, v in plan.targets.items()},
            "covered": covered,
            "omitted_topics": sorted(knowledge.by_id.keys() - plan.targets.keys()),
            "missing": sorted(plan.targets.keys() - covered.keys()),
            "changes": {k: changes[k] for k in units},
            "errors": errors,
            "unverified": [
                "未执行项目代码与教材示例，输出均为教学预期。",
                *knowledge.gaps,
                *(f"{k}：{s}" for k, u in units.items() for s in u["research"]["gaps"]),
            ],
            "excluded": exclusions,
            "scope": {
                "files": len(self.snap.files),
                "cited_files": sorted(
                    {
                        u["research"]["evidence"][r]["path"]
                        for u in units.values()
                        for p in u["lesson"]["points"]
                        for r in p["refs"]
                    }
                ),
                "method": "按文本与行范围检索。未全面解析语法、动态调用和运行依赖。",
            },
            "model": self.rt.report(),
        }
        if visible:
            name = f"{job.name}-{uuid4().hex[:8]}"
            folder = self.root / "versions" / name
            edition = {
                "job": job.name,
                "project": Path(spec["source"]).name,
                "version": self.snap.version,
                "depth": depth,
                "knowledge": knowledge.model_dump(),
                "plan": plan.model_dump(),
                "units": units,
                "report": report,
            }
            self.notify("正在导出教材并校验源码引用…")
            export(folder, edition, self.snap)
            verify(folder, self.snap)
            point(self.root, "current" if complete else "partial", folder)
        write(self.reportfile, report)
        if complete:
            write(self.statefile, {"source": spec, "job": None})
            (self.root / "partial").unlink(missing_ok=True)
        return report

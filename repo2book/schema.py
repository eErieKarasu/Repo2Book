"""Contracts shared by prompts, persisted records, plan edits and offline checks."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .storage import Problem

Depth = Literal["quick", "standard", "deep"]
LEVELS = ("quick", "standard", "deep")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Id = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
Ref = Annotated[str, StringConstraints(pattern=r"^E[1-9][0-9]?$")]


def highest(*levels):
    return max(levels, key=LEVELS.index)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def parse(model, data):
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        errors = [".".join(map(str, e["loc"])) + " " + e["msg"] for e in exc.errors()[:6]]
        raise Problem("字段错误：" + "，".join(errors)) from exc


class Query(Record):
    op: Literal["list", "find", "search", "read"]
    path: str = ""
    query: str = ""
    start: int = Field(1, ge=1)
    end: int | None = Field(None, ge=1)
    offset: int = Field(0, ge=0, le=10000)


class Span(Record):
    path: Text
    start: int
    end: int


class Topic(Record):
    id: Id
    name: Text
    tier: Literal["core", "important", "support", "peripheral"]
    reason: Text
    entry: Text
    requires: list[Id] = []


class Panorama(Record):
    overview: Text
    route: list[Text] = Field(min_length=2, max_length=8)
    topics: list[Topic] = Field(min_length=1, max_length=40)
    gaps: list[Text] = []

    @property
    def by_id(self):
        return {t.id: t for t in self.topics}

    def check(self, snap):
        if len(self.by_id) != len(self.topics) or len({t.name for t in self.topics}) != len(
            self.topics
        ):
            raise Problem("知识点 ID 和名称必须唯一。")
        if not any(t.tier == "core" for t in self.topics):
            raise Problem("请指出至少一个核心机制。")
        for t in self.topics:
            if t.entry not in snap.files:
                raise Problem(f"{t.id} 的入口文件不存在：{t.entry}")
            if t.id in t.requires or not set(t.requires) <= self.by_id.keys():
                raise Problem(f"{t.id} 的依赖必须是其他已知知识点。")


class Finding(Record):
    claim: Text
    spans: list[Span] = Field(min_length=1, max_length=6)


class Findings(Record):
    findings: list[Finding] = Field(min_length=1, max_length=12)
    gaps: list[Text] = []


class Target(Record):
    id: Id
    depth: Depth
    question: Text


class Chapter(Record):
    title: Text
    goal: Text
    topics: list[Target] = Field(min_length=1, max_length=20)


class Plan(Record):
    chapters: list[Chapter] = Field(min_length=1, max_length=40)

    @property
    def targets(self):
        return {t.id: t for ch in self.chapters for t in ch.topics}

    def check(self, panorama, required=()):
        index = {}
        for i, ch in enumerate(self.chapters):
            for t in ch.topics:
                if t.id not in panorama.by_id or t.id in index:
                    raise Problem(f"未知或重复知识点 {t.id}。每项只能安排一次。")
                index[t.id] = i
        if len({c.title for c in self.chapters}) != len(self.chapters):
            raise Problem("章节标题不能重复。")
        missing = set(required) - index.keys()
        if missing:
            raise Problem("规划遗漏了要求的知识点：" + "、".join(sorted(missing)))
        for topic, position in index.items():
            for dep in panorama.by_id[topic].requires:
                if dep not in index or index[dep] > position:
                    raise Problem(f"{topic} 依赖 {dep}，请将 {dep} 安排在前面或同一章。")
        return self

    def apply(self, panorama, depth, prior, focus=None, edited=False):
        """Apply depth floors. A reader's explicit Plan can narrow initial scope."""
        targets = self.targets
        if focus and focus[0] not in targets:
            raise Problem(f"专题 {focus[0]} 不在当前教材范围内。")
        for key, t in targets.items():
            tier = panorama.by_id[key].tier
            minimum = (
                depth
                if tier in ("core", "important")
                else ("standard" if tier == "support" and depth == "deep" else "quick")
            )
            if not edited and not focus:
                t.depth = minimum
            t.depth = highest(t.depth, prior.get(key, "quick"))
        if focus:
            t = targets[focus[0]]
            t.depth = highest(t.depth, focus[1])
        # A deep exercise needs the explanatory layer of its immediate prerequisites.
        for t in targets.values():
            if t.depth == "deep":
                for key in panorama.by_id[t.id].requires:
                    targets[key].depth = highest(targets[key].depth, "standard")
        return self


class Explanation(Record):
    title: Text
    kind: Literal["源码事实", "条件推断"]
    explanation: Text
    refs: list[Ref] = Field(min_length=1, max_length=12)


class Exercise(Record):
    question: Text
    answer: Text


class Step(Record):
    task: Text
    hint: Text
    snippet: Text
    expected: Text


class Lesson(Record):
    intuition: Text
    foundation: Text
    points: list[Explanation] = Field(min_length=1, max_length=12)
    language: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_+.#-]{1,24}$")]
    example: Text
    prediction: Text
    quiz: Exercise
    interview: Exercise | None = None
    exploration: Exercise | None = None
    steps: list[Step] = Field(default_factory=list, max_length=6)
    improvement: Exercise | None = None
    further: Text
    summary: Text

    @property
    def refs(self):
        return {r for point in self.points for r in point.refs}

    def check(self, depth, evidence):
        missing = self.refs - evidence.keys()
        if missing:
            raise Problem("未核对的引用：" + "、".join(sorted(missing)))
        if depth != "quick" and (
            not self.interview or not self.exploration or len(self.points) < 2
        ):
            raise Problem("Standard 及以上应有分步源码解读、面试追问和独立探索及答案。")
        if depth == "deep" and (len(self.steps) < 2 or not self.improvement):
            raise Problem("Deep 需要至少两步带片段的复现教程、改造和对照验证。")
        if not any(p.kind == "源码事实" for p in self.points):
            raise Problem("至少需要一条直接的源码事实。")
        if len({p.title for p in self.points}) != len(self.points):
            raise Problem("解读小节标题重复。")


class Review(Record):
    passed: bool
    checked_refs: list[Ref]
    issues: list[Text]
    questions: list[Text] = []

    def check(self, lesson):
        if not self.passed or self.questions or self.issues:
            raise Problem("审查未通过：" + "；".join(self.issues + self.questions))
        if set(self.checked_refs) != lesson.refs:
            raise Problem("审查未逐一核对正文引用。")

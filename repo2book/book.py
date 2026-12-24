"""Markdown is canonical. Render a self-contained, script-free reading edition."""

import html
import re
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from .agent import validate_unit
from .schema import Lesson, Panorama, Plan, parse
from .storage import Problem, digest, read, write

LABELS = {"quick": "快速认知", "standard": "系统掌握", "deep": "源码精读"}
TIERS = {"core": "核心", "important": "重要", "support": "辅助", "peripheral": "外围"}
ESCAPE = str.maketrans({c: "\\" + c for c in "\\*_[\x60]<>|#~&"})
escape = html.escape
TICK = chr(96)


def plain(text):
    """Treat all source and model fields as text, allowing inline code only."""
    chunks = re.split("(" + TICK + "[^" + TICK + "\n]+" + TICK + ")", " ".join(text.split()))
    escaped = "".join(
        s if i % 2 and "|" not in s else s.translate(ESCAPE) for i, s in enumerate(chunks)
    )
    return re.sub(r"^(\d{1,9}[.)]|[-+=])(?=\s|$)", lambda m: m[1][:-1] + "\\" + m[1][-1], escaped)


def code(text, lang="text"):
    fence = "~" * max(3, 1 + max(map(len, re.findall("~+", text)), default=0))
    return f"{fence}{lang}\n{text}\n{fence}"


def colorize(src, language, *_):
    try:
        lexer = get_lexer_by_name(language or "text", stripnl=False)
        return highlight(src, lexer, HtmlFormatter(nowrap=True))
    except ClassNotFound:
        return escape(src)


def diagram(route):
    # Wrap wide CJK glyphs by display width, not byte or character count.
    def wrap(label):
        rows = [""]
        width = 0
        for c in " ".join(label.split()):
            step = 2 if unicodedata.east_asian_width(c) in "WFA" else 1
            if width + step > 14:
                rows.append("")
                width = 0
            rows[-1] += c
            width += step
        return rows[:2] if len(rows) <= 2 else [rows[0], rows[1][:-1] + "…"]

    w = 184 * len(route) - 32
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="108" viewBox="0 0 {w} 108" role="img">',
        f"<title>{escape(' → '.join(route))}</title>",
    ]
    for i, label in enumerate(route):
        x = i * 184
        fill = "#10574d" if not i else "#e4eee9"
        ink = "#ffffff" if not i else "#17473e"
        parts.append(
            f'<g transform="translate({x},0)"><rect y="3" width="152" height="100" rx="8" fill="{fill}"/>'
            f'<text x="16" y="29" fill="{ink}" font-family="monospace" font-size="13">0{i + 1}</text>'
        )
        for n, line in enumerate(wrap(label)):
            parts.append(
                f'<text x="16" y="{58 + n * 22}" font-family="sans-serif" font-size="16" fill="{ink}">{escape(line)}</text>'
            )
        if i < len(route) - 1:
            parts.append(
                '<path d="M158 53h20l-6 -6m6 6 -6 6" stroke="#a9703e" stroke-width="2" fill="none"/>'
            )
        parts.append("</g>")
    return "".join(parts) + "</svg>"


def make_pages(edition):
    knowledge = parse(Panorama, edition["knowledge"])
    plan = parse(Plan, edition["plan"])
    report = edition["report"]
    units = edition["units"]
    chapters = {i: ch for i, ch in enumerate(plan.chapters, 1) if i in report["visible_chapters"]}
    position = {t.id: i for i, ch in chapters.items() for t in ch.topics}
    topics = knowledge.by_id

    def link(k):
        return (
            f"[{plain(topics[k].name)}]({position[k]:02}.md#topic-{k})"
            if k in position
            else plain(topics[k].name)
        )

    guide = [f"# {plain(edition['project'])}", plain(knowledge.overview)]
    if report["status"] != "completed":
        guide += ["> **部分完成**　这里只展示通过检查的章节。"]
    guide += [
        "## 一次执行经过哪些环节",
        f"![{plain(' → '.join(knowledge.route))}](../assets/path.svg)",
        "## 学习路线",
        "从变量、函数和控制流出发。先预测示例结果，再沿每条结论下的源码链接检查推演。",
    ]
    for i, ch in chapters.items():
        guide += [f"### [{i:02}　{plain(ch.title)}]({i:02}.md)", plain(ch.goal)]
    guide += [
        "## 知识地图",
        "专题可按 ID 单独深化。点击名称进入正文，点击前置知识可回到首次讲解处。",
        "| 知识点与 ID | 层级 | 目标 | 前置知识 |\n|---|---|---|---|\n"
        + "\n".join(
            f"| {link(k)} {TICK}{k}{TICK} | {TIERS[topics[k].tier]} | {LABELS[units[k]['target']['depth']]} | "
            f"{'、'.join(map(link, topics[k].requires)) or '无'} |"
            for k in position
        ),
    ]
    guide += ["## 项目导航"]
    for k, t in topics.items():
        guide += [
            f"**{link(k)}** · {TIERS[t.tier]}　{plain(t.reason)}  \n入口　{plain(t.entry)}"
            + (f" （本版未收录，可用 ID {TICK}{k}{TICK} 深化）" if k not in position else "")
        ]
    guide += [
        "## 阅读边界",
        f"源码版本　{TICK}{edition['version']}{TICK}",
        f"快照收录 {report['scope']['files']} 个文本文件，其中 {len(report['scope']['cited_files'])} 个被正文直接引用。"
        + plain(report["scope"]["method"]),
        "[查阅全部源码片段](sources.md)　·　[查看质量报告](../data/quality-report.json)",
        *[f"- {plain(item)}" for item in report["unverified"] + report["errors"]],
    ]
    pages = {"index": ("学习指南", guide)}
    index = {}
    sources = [
        "# 源码索引",
        "每段都来自本书固定的源码快照。行号含首尾两行，点击知识点返回相关讲解。",
        TICK + edition["version"] + TICK,
    ]
    for i, ch in chapters.items():
        lines = [f"# {plain(ch.title)}", f"> **学完这一章**　{plain(ch.goal)}"]
        for target in ch.topics:
            k = target.id
            topic = topics[k]
            unit = units[k]
            lesson = parse(Lesson, unit["lesson"])
            used = {}
            index[k] = {}
            lines += [
                f'<a id="topic-{k}"></a>',
                f"## {plain(topic.name)} · {LABELS[target.depth]}",
            ]
            if target.question != ch.title:
                lines.append(f"**要解决的问题**　{plain(target.question)}")
            if topic.requires:
                lines += ["前置知识　" + " · ".join(map(link, topic.requires))]
            lines += [plain(lesson.intuition), "> **补一课**　" + plain(lesson.foundation)]
            for j, point in enumerate(lesson.points, 1):
                lines += [
                    f'<a id="point-{k}-{j}"></a>',
                    "### " + plain(point.title),
                    f"**{point.kind}**　{plain(point.explanation)}",
                ]
                refs = []
                for label in point.refs:
                    ev = unit["research"]["evidence"][label]
                    used.setdefault(label, []).append(j)
                    index[k][label] = ev
                    refs.append(
                        f"[{plain(ev['path'])} · L{ev['start']}–{ev['end']}](sources.md#src-{k}-{label})"
                    )
                lines += ["源码　" + "　·　".join(refs)]
            for label, ev in index[k].items():
                sources += [
                    f'<a id="src-{k}-{label}"></a>',
                    f"## {plain(ev['path'])} · L{ev['start']}–{ev['end']}",
                    "返回　"
                    + "　·　".join(
                        f"[{plain(topic.name)} / {j:02}]({i:02}.md#point-{k}-{j})"
                        for j in used[label]
                    ),
                    code(
                        ev["text"],
                        Path(ev["path"]).suffix[1:]
                        if re.fullmatch(r"\.\w{1,14}", Path(ev["path"]).suffix)
                        else "text",
                    ),
                ]
            lines += [
                "### 教学示例",
                code(lesson.example, lesson.language),
                "**预期行为**　" + plain(lesson.prediction),
            ]
            if lesson.steps:
                lines += ["### 动手重建"]
                for step_no, step in enumerate(lesson.steps, 1):
                    lines += [
                        f"**{step_no:02}　{plain(step.task)}**",
                        plain(step.hint),
                        code(step.snippet, lesson.language),
                        "自测预期　" + plain(step.expected),
                    ]
            for title, exercise in [
                ("自测", lesson.quiz),
                ("面试追问", lesson.interview),
                ("独立探索", lesson.exploration),
                ("改造与对照验证", lesson.improvement),
            ]:
                if exercise:
                    lines += [
                        "### " + title,
                        plain(exercise.question),
                        "> **参考思路**　" + plain(exercise.answer),
                    ]
            lines += ["### 回顾", plain(lesson.summary), "选读　" + plain(lesson.further)]
        lines += ["[返回学习指南](index.md)　·　[查阅源码](sources.md)"]
        pages[f"{i:02}"] = (ch.title, lines)
    pages["sources"] = ("源码索引", sources + ["[返回学习指南](index.md)"])
    return pages, index


LOGO = '<svg viewBox="0 0 34 32" width="32" height="30" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 5Q9 3 17 9Q25 3 32 5V25Q25 23 17 29Q9 23 2 25ZM17 9V29M7 11L12 14L7 17M21 18H27"/></svg>'


def render_page(pages, key, edition, markdown):
    md = MarkdownIt("commonmark", {"html": True, "highlight": colorize}).enable("table")

    def local_link(tokens, idx, options, env):
        token = tokens[idx]
        href = token.attrGet("href")
        token.attrSet("href", re.sub(r"\.md(?=#|$)", ".html", href))
        return md.renderer.renderToken(tokens, idx, options, env)

    md.renderer.rules["link_open"] = local_link
    body = md.render(markdown)
    labels = {"index": "导读", "sources": "附录"}
    nav = []
    for page, (title, _) in pages.items():
        mark = 'aria-current="page"' if key == page else ""
        nav.append(
            f'<a {mark} href="{page}.html"><span>{labels.get(page, page)}</span>{escape(title)}</a>'
        )
    keys = list(pages)
    links = []
    for idx, caption in [(keys.index(key) - 1, "← 上一页"), (keys.index(key) + 1, "下一页 →")]:
        if 0 <= idx < len(keys):
            page = keys[idx]
            links.append(
                f'<a href="{page}.html"><small>{caption}</small>{escape(pages[page][0])}</a>'
            )
    project = escape(edition["project"])
    status = "部分完成 · " if edition["report"]["status"] != "completed" else ""
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'">
<title>{escape(pages[key][0])} · {project} · Repo2Book</title><link rel="stylesheet" href="../assets/reader.css"></head>
<body><a class="skip" href="#main">跳到正文</a>
<aside><a class="brand" href="index.html">{LOGO}Repo2Book</a>
<div class="book">{project}</div>
<nav class="rail" aria-label="全书目录">{"".join(nav)}</nav>
<details class="mobile"><summary>全书目录</summary><nav aria-label="展开目录">{"".join(nav)}</nav></details>
<div class="version">源码快照　{escape(edition["version"][:12])}</div></aside>
<main id="main"><header><b>{labels.get(key, "第 " + key + " 章")}</b>
<span>{status}{LABELS[edition["depth"]]}　/　{edition["depth"].upper()}</span>
<a href="../book/{key}.md">Markdown ↗</a></header>
<article>{body}</article>
<footer>{"".join(links)}</footer></main></body></html>
"""


def export(folder, edition, snap):
    pages, index = make_pages(edition)
    write(folder / "assets/path.svg", diagram(edition["knowledge"]["route"]))
    style = Path(__file__).with_name("reader.css").read_text(encoding="utf-8")
    write(
        folder / "assets/reader.css",
        HtmlFormatter(style="friendly").get_style_defs("pre") + "\n" + style,
    )
    for key, (_, paragraphs) in pages.items():
        md = "\n\n".join(paragraphs) + "\n"
        write(folder / f"book/{key}.md", md)
        write(folder / f"site/{key}.html", render_page(pages, key, edition, md))
    for name, data in [
        ("source-index", index),
        ("knowledge", edition["knowledge"]),
        ("plan", edition["plan"]),
        ("quality-report", edition["report"]),
        ("edition", edition),
    ]:
        write(folder / f"data/{name}.json", data)
    manifest = {
        "version": snap.version,
        "source": snap.origin.get("source")
        if snap.origin["kind"] == "github"
        else edition["project"],
        "files": {
            p.relative_to(folder).as_posix(): digest(p.read_bytes())
            for p in sorted(folder.rglob("*"))
            if p.is_file()
        },
    }
    write(folder / "data/manifest.json", manifest)


class Links(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.ids = set()
        self.links = []
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                if value in self.ids:
                    raise Problem(f"重复的锚点 {value}")
                self.ids.add(value)
            if key in ("href", "src"):
                self.links.append(value)
        if tag in ("script", "iframe", "object", "embed", "form"):
            raise Problem("离线教材包含不允许的活动内容。")


def check_links(folder):
    pages = {}
    for path in list((folder / "site").glob("*.html")) + list((folder / "book").glob("*.md")):
        text = path.read_text("utf-8")
        if path.suffix == ".md":
            text = MarkdownIt("commonmark", {"html": True}).enable("table").render(text)
        pages[path.resolve()] = Links(text)
    for page, links in pages.items():
        for href in links.links:
            path, _, anchor = href.partition("#")
            target = (page.parent / path).resolve() if path else page
            if (
                not target.is_relative_to(folder.resolve())
                or not target.is_file()
                or (anchor and (target not in pages or anchor not in pages[target].ids))
            ):
                raise Problem(f"失效或非本地链接：{page.name} → {href}")


def verify(folder, snap):
    try:
        data = folder / "data"
        edition = read(data / "edition.json")
        report = read(data / "quality-report.json")
        manifest = read(data / "manifest.json")
        if not manifest or not edition or not report:
            raise Problem("缺少教材版本、质量报告或文件清单。")
        if not snap.version == edition["version"] == manifest["version"] == report["version"]:
            raise Problem("教材快照版本不一致。")
        knowledge = parse(Panorama, edition["knowledge"])
        knowledge.check(snap)
        plan = parse(Plan, edition["plan"]).check(knowledge)
        covered = {
            t.id: t.depth
            for i, ch in enumerate(plan.chapters, 1)
            if i in report["visible_chapters"]
            for t in ch.topics
        }
        if (
            covered != report["covered"]
            or set(covered) != set(edition["units"])
            or report != edition["report"]
            or (report["status"] == "completed" and covered.keys() != plan.targets.keys())
        ):
            raise Problem("已覆盖知识点、计划或质量报告不一致。")
        for k, unit in edition["units"].items():
            if not set(knowledge.by_id[k].requires) <= covered.keys():
                raise Problem(f"{k} 缺少前置知识。")
            validate_unit(snap, plan.targets[k], unit)
        pages, index = make_pages(edition)
        expected = {
            "assets/path.svg",
            "assets/reader.css",
            "data/source-index.json",
            "data/quality-report.json",
            "data/edition.json",
            "data/plan.json",
            "data/knowledge.json",
        }
        for key in pages:
            expected.update({f"site/{key}.html", f"book/{key}.md"})
        if expected != set(manifest["files"]):
            raise Problem("教材文件清单与预期范围不匹配。")
        if (
            read(data / "knowledge.json") != edition["knowledge"]
            or read(data / "plan.json") != edition["plan"]
        ):
            raise Problem("全书术语表或大纲与审查版本不一致。")
        if read(data / "source-index.json") != index:
            raise Problem("源码索引缺少必要引用或片段不匹配。")
        for name, (_, paragraphs) in pages.items():
            path = folder / f"book/{name}.md"
            if not path.is_file() or path.read_text("utf-8") != "\n\n".join(paragraphs) + "\n":
                raise Problem(f"{path.name} 与已审查正文或必要引用不一致。")
        check_links(folder)
        for rel, expected in manifest["files"].items():
            path = (folder / rel).resolve()
            if (
                not path.is_relative_to(folder.resolve())
                or not path.is_file()
                or digest(path.read_bytes()) != expected
            ):
                raise Problem(f"教材文件缺失或已更改：{rel}")
    except (KeyError, TypeError, AttributeError, IndexError, ValueError) as exc:
        raise Problem("教材数据损坏，无法完成校验。") from exc

"""Command line entry point for Repo2Book."""

import argparse
import shlex
import sys
from pathlib import Path

from .schema import LEVELS, Plan, parse
from .source import origin
from .storage import Problem, read
from .workflow import Workflow


def parser():
    root = argparse.ArgumentParser(
        prog="repo2book",
        description="从固定源码生成可持续深化的中文教材。",
        epilog="配置 REPO2BOOK_API_KEY，或设置 REPO2BOOK_BASE_URL 和 REPO2BOOK_MODEL。源码片段会发送到该接口。",
    )
    root.add_argument("--version", action="version", version="Repo2Book 1.1.0")
    commands = root.add_subparsers(dest="command", required=True, metavar="命令")
    web = commands.add_parser("web", help="启动本机 Web 可视化工作台")
    web.add_argument("--port", type=int, default=17864, help="监听端口，默认 17864")
    web.add_argument(
        "--library",
        type=Path,
        default=Path("repo2book-library.r2b"),
        help="书架目录，默认 ./repo2book-library.r2b",
    )
    for cmd, help_text in [
        ("generate", "自动生成教材，或用 --plan 在写作前暂停"),
        ("plan", "分析并输出可编辑的 plan.json，等待确认"),
        ("resume", "继续上次任务；使用 --confirm 接受编辑后的大纲"),
        ("upgrade", "提升全书目标，保留已深化的知识点"),
        ("deepen", "按知识地图中的 ID 深入一个专题"),
        ("verify", "离线复核当前教材、源码索引、链接与资源"),
    ]:
        sub = commands.add_parser(cmd, help=help_text, description=help_text)
        if cmd in ("generate", "plan"):
            sub.add_argument("source", metavar="SOURCE", help="本地目录或 GitHub 公共仓库 URL")
            sub.add_argument("-o", "--output", metavar="DIR", help="独立工作区，默认 ./项目名.r2b")
            sub.add_argument("--ref", help="分支、标签或固定 SHA，默认 HEAD")
            if cmd == "generate":
                sub.add_argument("--plan", action="store_true", help="在正文生成前暂停")
        else:
            sub.add_argument("output", metavar="DIR", help="已有工作区")
        if cmd == "resume":
            sub.add_argument("--confirm", action="store_true", help="确认工作区中的 plan.json")
        if cmd == "deepen":
            sub.add_argument("topic", metavar="ID", help="知识地图中的知识点 ID")
        if cmd not in ("verify", "resume"):
            sub.add_argument(
                "--depth",
                choices=LEVELS,
                default="deep" if cmd == "deepen" else "standard",
                help="教学目标，默认 %(default)s",
            )
        if cmd != "verify":
            sub.add_argument(
                "--budget", type=int, default=180, help="本次调用总上限，含工具决策与重试，默认 180"
            )
    return root


def main(argv=None, *, provider=None):
    args = vars(parser().parse_args(argv))
    action = args.pop("command")
    if action == "web":
        from .server import serve

        try:
            serve(**args)
            return 0
        except (Problem, OSError, OverflowError) as exc:
            print(f"Repo2Book · {exc}", file=sys.stderr)
            return 1
    output = args.pop("output")
    if args.get("budget", 1) < 1:
        print("--budget 必须为正整数。", file=sys.stderr)
        return 2
    try:
        if "source" in args:
            spec = origin(args.pop("source"), args.pop("ref"))
            output = output or (Path(spec["source"]).name + ".r2b")
            args["spec"] = spec
            args["pause"] = args.pop("plan", False) or action == "plan"
            action = "generate"
        runner = Workflow(output, provider)
        report = runner.run(action, **args)
        root = runner.root
        resume = f"repo2book resume {shlex.quote(str(root))}"
        status = report["status"]
        if status == "planned":
            plan = parse(Plan, read(root / "plan.json"))
            for i, ch in enumerate(plan.chapters, 1):
                print(f"{i:02}　{ch.title}")
                print("    " + " · ".join(f"{t.id} ({t.depth})" for t in ch.topics))
            print(
                f"规划已就绪，尚未生成正文。\n知识地图  {root / 'knowledge.json'}\n可编辑大纲  {root / 'plan.json'}\n确认并继续 → {resume} --confirm"
            )
            return 0
        if action == "verify":
            print(f"已通过校验 · {report['version']}")
            return 0
        if status == "failed":
            print("尚无可交付章节。", file=sys.stderr)
        else:
            folder = root / ("current" if status == "completed" else "partial")
            print(
                f"{'完成' if status == 'completed' else '部分完成'} · {len(report['visible_chapters'])}/{len(report['plan'])} 章"
            )
            print(f"离线阅读  {folder / 'site/index.html'}\nMarkdown  {folder / 'book/index.md'}")
            print("知识点    " + "  ".join(f"{k} ({v})" for k, v in report["covered"].items()))
        report_dir = root / "current/data" if status == "completed" else root
        print(f"质量报告  {report_dir / 'quality-report.json'}")
        if status != "completed":
            print(f"继续任务  {resume}")
            return 3 if status == "partial" else 1
        return 0
    except KeyboardInterrupt:
        print("已中断。可用 resume 恢复。", file=sys.stderr)
        return 130
    except (Problem, OSError) as exc:
        print(f"Repo2Book · {exc}", file=sys.stderr)
        return 1

"""Rebuild the offline teaching samples without making any model calls."""

import argparse
import shutil
import tempfile
from pathlib import Path

from repo2book.schema import LEVELS
from repo2book.source import origin
from repo2book.storage import Problem, digest, exclusive, read
from repo2book.workflow import Workflow
from tests.sample import COMMIT, CORE, FIXTURES, PUBLIC, Curated


def main():
    parser = argparse.ArgumentParser(description="以固定应答导出三档验收样本。默认只读本地夹具。")
    parser.add_argument("output", type=Path, help="新的样本目录")
    parser.add_argument("--archive", type=Path, help="可选的 PocketFlow 固定提交 tar.gz 归档")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("请指定尚不存在的新目录。")
    sample = FIXTURES / "pocketflow"
    with tempfile.TemporaryDirectory() as tmp:
        src = shutil.copytree(sample, Path(tmp) / "PocketFlow")
        spec = origin(PUBLIC, COMMIT) if args.archive else origin(str(src), None)
        for depth in LEVELS:
            work = Path(tmp) / (depth + ".r2b")
            if args.archive:
                with exclusive(work, True):
                    shutil.copyfile(args.archive, work / "source.tar.gz")
            report = Workflow(work, Curated(local=not args.archive)).run(
                "generate", spec=spec, depth=depth
            )
            if report["status"] != "completed":
                raise Problem(str(report["errors"]))
            files = read(work / "snapshot.json")["files"]
            if files.get(CORE) != digest((sample / CORE).read_bytes()):
                raise Problem("归档的核心文件与验收版本不一致。")
            Workflow(work).run("verify")
            shutil.copytree(work / "current", args.output / depth)
            shutil.copyfile(sample / "LICENSE", args.output / depth / "LICENSE-PocketFlow")
            print(args.output / depth / "site/index.html")


if __name__ == "__main__":
    main()

# /// script
# requires-python = ">=3.12"
# dependencies = ["jinja2>=3.1", "markdown-it-py>=3", "pillow>=11"]
# ///
"""Compare two Claude models on the same questions, and build the website.

Every question in questions.md goes to both models as a fresh single-turn chat, through `claude -p`.
A third model then grades each answer against that question's "Pass if" line, without being told
which model wrote it. The code is in regime_bench/.
"""

import argparse
import asyncio
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from regime_bench.comparison import Retest, allows_retest, clear_grades, explain_changes, set_aside, unsettled
from regime_bench.errors import BenchError, RunError
from regime_bench.grading import grade_missing
from regime_bench.questions import parse_questions
from regime_bench.runs import (
    LATEST,
    PUBLISHED,
    ROOT,
    RUNS,
    Settings,
    ask_missing,
    create_run,
    find_run,
    load_run,
    missing_grades,
    publish,
    save,
)
from regime_bench.site.build import build_site, write_report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Find regressions between two Claude models.")
    parser.add_argument(
        "baseline", nargs="?", default="claude-opus-5-5", help="older model, full ID (default: %(default)s)"
    )
    parser.add_argument(
        "candidate", nargs="?", default="claude-opus-5-6", help="newer model, full ID (default: %(default)s)"
    )
    parser.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument(
        "--samples", type=int, help="answers per question and model (default: 3). With --resume, adds up to this many"
    )
    parser.add_argument("--grader", default="claude-sonnet-5-6", help="full ID (default: %(default)s)")
    parser.add_argument("--parallel", type=int, default=13, help="chats open at once (default: %(default)s)")
    parser.add_argument(
        "--retest",
        action="store_const",
        const=Retest.ALLOWED,
        default=Retest.ASK_FIRST,
        help="when a difference could be chance, ask again without checking with you first",
    )
    earlier = parser.add_mutually_exclusive_group()
    earlier.add_argument(
        "--site", type=Path, metavar="FOLDER", help="build the website from the published data (used by CI)"
    )
    for flag, does in (
        ("--resume", "ask and grade what a run is missing, with its own settings"),
        ("--regrade", "grade a run again, with questions.md's current 'Pass if' lines"),
        ("--report", "rebuild a run's page and image, without asking any model"),
        ("--publish", "make a run the one the website shows, once you commit and push"),
    ):
        earlier.add_argument(
            flag, type=Path, nargs="?", const=LATEST, metavar="RUN", help=f"{does} (default: latest run)"
        )
    return parser.parse_args()


def start_run(args: argparse.Namespace) -> tuple[Path, dict]:
    now = datetime.now()
    questions = [asdict(q) for q in parse_questions((ROOT / "questions.md").read_text("utf-8"))]
    run_dir = RUNS / f"{now:%Y-%m-%d_%H%M%S}"
    settings = Settings(questions, args.effort, args.samples or 3, args.grader, now)
    return run_dir, create_run(run_dir, {"baseline": args.baseline, "candidate": args.candidate}, settings)


async def main() -> int:
    args = parse_args()
    if args.site:
        build_site(args.site)
        return 0
    earlier = args.resume or args.regrade or args.report or args.publish
    if earlier:
        run_dir = find_run(earlier)
        run = load_run(run_dir)
    else:
        run_dir, run = start_run(args)
    print(f"run: {run_dir}")

    if args.regrade:
        clear_grades(run_dir, run)
        run["grader"] = args.grader
    if args.resume and args.samples:
        run["samples"] = max(run["samples"], args.samples)
    if not args.regrade and not args.report and not args.publish:
        await ask_missing(run_dir, run, args.parallel)
        await grade_missing(run_dir, run, args.parallel)
        indexes = unsettled(run)
        if indexes and allows_retest(run, indexes, args.retest):
            set_aside(run, indexes)
            save(run_dir, run)
            await ask_missing(run_dir, run, args.parallel)
            await grade_missing(run_dir, run, args.parallel)
    if args.regrade:
        await grade_missing(run_dir, run, args.parallel)
    if not args.report and not args.publish:
        await explain_changes(run_dir, run, args.parallel)
    if not run["answers"]:
        raise RunError(run_dir, "it has no answers to report")
    write_report(run_dir, run)
    if args.publish:
        publish(run_dir, PUBLISHED)

    missing, expected = missing_grades(run)
    if missing:
        print(f"{missing} of {expected} answers missing or not graded; rerun with --resume {run_dir}")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except BenchError as err:
        sys.exit(f"error: {err}")

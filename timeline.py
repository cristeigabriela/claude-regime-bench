# /// script
# requires-python = ">=3.12"
# dependencies = ["jinja2>=3.1", "markdown-it-py>=3", "pillow>=11"]
# ///
"""Ask the timeline's other models the questions in results.json, and grade them.

results.json itself is only read. Run this again to pick up what is missing.
"""

import argparse
import asyncio
import sys

from regime_bench.errors import BenchError
from regime_bench.grading import grade_missing
from regime_bench.runs import ask_missing, missing_grades
from regime_bench.timeline import RUN_DIR, open_run, publish_run


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--parallel", type=int, default=13, help="chats open at once (default: %(default)s)")
    parser.add_argument("--publish", action="store_true", help="make the finished run the one the timeline shows")
    args = parser.parse_args()
    if args.publish:
        publish_run()
        return 0
    run = open_run()
    print(f"run: {RUN_DIR}")
    await ask_missing(RUN_DIR, run, args.parallel)
    await grade_missing(RUN_DIR, run, args.parallel)
    missing, expected = missing_grades(run)
    if missing:
        print(f"{missing} of {expected} answers missing or not graded; run this again")
        return 1
    print(f"all {expected} answers graded; put them on the website with --publish")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except BenchError as err:
        sys.exit(f"error: {err}")

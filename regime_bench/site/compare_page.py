"""The homepage: two models side by side, regressions first."""

import json
import shlex
import shutil
import textwrap
from itertools import groupby
from pathlib import Path

from regime_bench.claude import claude_args
from regime_bench.comparison import describe, finding, reason_for
from regime_bench.errors import RunError
from regime_bench.names import percent, short_name, slugify
from regime_bench.results import Change, Result, average, collect, tally, total_runs
from regime_bench.runs import PUBLISHED
from regime_bench.site.image import CHANGE_COLORS, DIM, HEIGHT, MARGIN, RULE, WHITE, WIDTH, Canvas
from regime_bench.site.page import Content, Page, SummaryGroup, SummaryItem

MAYBE = (Change.WORSE, Change.BETTER)


def rates(result: Result) -> str:
    return " → ".join(percent(average(result.parts, side)) for side in (0, 1))


def summarize(run: dict, group: str, results: list[Result]) -> SummaryGroup:
    # Changes that could be chance get their explanation further down, so this stays short.
    maybe = results[0].change in MAYBE
    items = [SummaryItem(r.title, slugify(r.title), rates(r), "" if maybe else reason_for(run, r)) for r in results]
    return SummaryGroup(group, results[0].change.css, items, maybe)


def describe_run(run: dict) -> Content:
    names = [short_name(run["baseline"]), short_name(run["candidate"])]
    results = collect(run)
    counts = sorted({len(answers) for r in results for part in r.parts for answers in part.answers})
    samples = " to ".join(map(str, dict.fromkeys((counts[0], counts[-1]))))
    groups = [(group, list(members)) for group, members in groupby(results, key=lambda r: r.group)]
    # shlex would write the empty tool list as two single quotes, which cmd and PowerShell read differently.
    command = shlex.join(["claude", *claude_args("MODEL", run["effort"], "PROMPT.txt")]).replace("''", '""')
    return Content(
        headline=finding(results, names),
        description=describe(results, names, samples),
        facts=f"{samples} answers per question from each model. Select a result to read the chat.",
        summary=[summarize(run, group, members) for group, members in groups],
        values={
            "run": run,
            "names": names,
            "groups": groups,
            "samples": samples,
            "command": command,
            "reason_for": reason_for,
        },
        draw_image=lambda path: draw_image(results, names, path),
        write_extras=lambda folder: shutil.copyfile(PUBLISHED, folder / "results.json"),
    )


def load() -> Content:
    try:
        run = json.loads(PUBLISHED.read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise RunError(PUBLISHED, str(err)) from err
    return describe_run(run)


def draw_image(results: list[Result], names: list[str], path: Path) -> None:
    """Draw the headline and what changed, big enough to read on a phone."""
    canvas, columns = Canvas(), (920, WIDTH - MARGIN)
    headline = finding(results, names)
    # One line if it can stay big, so no word ends up alone on a second one.
    big = canvas.biggest(headline, range(62, 41, -1), WIDTH - 2 * MARGIN)
    size, lines = (big, [headline]) if big else (52, textwrap.wrap(headline, len(headline) // 2 + 8))
    y = MARGIN + 38
    for words in lines:
        canvas.text(MARGIN, y, words, size, WHITE, weight=1)
        y += size + 16

    def order(result: Result) -> tuple[bool, float]:
        """Put clear changes first, then the biggest of those that could be chance."""
        maybe = result.change in MAYBE
        return maybe, -abs(average(result.parts, 0) - average(result.parts, 1)) if maybe else 0

    changed = sorted((r for r in results if r.change.css in CHANGE_COLORS), key=order)
    y += 4
    if changed:
        for x, name in zip(columns, names, strict=True):
            canvas.text(x, y, name, 28, DIM, "rs")
        y += 18
    row, place, bottom_edge = 56, 30, HEIGHT - 116
    shown = 0
    for result in changed:
        places = result.parts if len(result.parts) > 1 else []
        # Leaves a line for "and more" unless this is the last one.
        rest = 0 if result is changed[-1] else 36
        if shown and y + row + place * len(places) + rest > bottom_edge:
            break
        shown += 1
        canvas.line([(MARGIN, y), (WIDTH - MARGIN, y)], RULE, 1)
        top, bottom = (y + 38, y + 18) if result.change.css == "better" else (y + 18, y + 38)
        canvas.shape([(64, top), (88, top), (76, bottom)], CHANGE_COLORS[result.change.css])
        title = canvas.fit(result.title, 34, 600)
        canvas.text(104, y + 38, title, 34, WHITE)
        for side, x in enumerate(columns):
            canvas.text(x, y + 38, percent(average(result.parts, side)), 34, WHITE, "rs", 0.5)
        start = 104 + canvas.length(title, 34) + 20
        note = total_runs(result, names) + (", could be chance" if result.change in MAYBE else "")
        # Shrinks to fit between the subject and the first score.
        size = canvas.biggest(note, range(24, 17, -1), 820 - start) or 18
        canvas.text(start, y + 38, canvas.fit(note, size, 820 - start), size, DIM)
        y += row
        for part in places:
            rates = [tally(answers).rate for answers in part.answers]
            # Where both models always failed, there was nothing left to get worse, so it stands out.
            shade = CHANGE_COLORS["worse"] if rates == [0, 0] else DIM
            canvas.text(104, y + 14, canvas.fit(part.question["setting"], 23, 600), 23, shade)
            for x, rate in zip(columns, rates, strict=True):
                canvas.text(x, y + 14, percent(rate), 23, shade, "rs")
            y += place
    if len(changed) > shown:
        canvas.text(104, y + 32, f"and {len(changed) - shown} more", 26, DIM)
    most = max(len(answers) for r in results for part in r.parts for answers in part.answers)
    footer = f"Share of answers that passed, {most} per question and model. Graded by AI on fixed criteria."
    canvas.text(MARGIN, HEIGHT - 40, footer, 24, DIM)
    canvas.save(path)


PAGE = Page(
    name="Latest comparison",
    path="",
    template="compare.html",
    styles=("chat.css", "compare.css"),
    scripts=("chat.js", "compare.js"),
    load=load,
)

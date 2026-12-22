"""The timeline page: every subject's pass rate over the year, and any one or two models' answers to read."""

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from regime_bench import timeline as data
from regime_bench.names import slugify, whole
from regime_bench.results import Change, group_name, tally
from regime_bench.site.image import CHANGE_COLORS, DIM, HEIGHT, MARGIN, PLUM, RULE, WHITE, WIDTH, Canvas
from regime_bench.site.page import Content, Page, SummaryGroup, SummaryItem, as_script, render_card
from regime_bench.timeline import MONTHS, Subject, Timeline, Trend, day_name, load_timeline, x_of

SHORT = {
    Change.REGRESSION: "worse",
    Change.WORSE: "maybe worse",
    Change.IMPROVEMENT: "better",
    Change.BETTER: "maybe better",
    Change.UNCLEAR: "unclear",
    Change.SAME: "same",
}


@dataclass
class Row:
    """One subject on the calendar. The lines are SVG paths, and `story` is empty if nothing moved."""

    number: int  # its place in the list of subjects
    subject: Subject
    css: str
    story: str
    opus: str
    fable: str
    jumps: dict[str, str]  # by "better" or "worse"
    peak: int | None
    rates: str  # from the peak for a fall, or else from the start
    maybe: bool  # the difference could be chance


def steps(timeline: Timeline, level: Callable[[int], float], models: list[int]) -> str:
    """Trace a family as steps: a model stays as it is until the next one comes out."""
    path = f"M{timeline.models[models[0]].x} {100 - level(models[0]):.1f}"
    for m in models[1:]:
        path += f"H{timeline.models[m].x}V{100 - level(m):.1f}"
    return path + "H100"


def rates(timeline: Timeline, subject: Subject, trend: Trend) -> str:
    before = subject.level(timeline.compared_with(subject, trend))
    return f"{whole(before)} → {whole(subject.level(timeline.last))}"


def make_row(timeline: Timeline, subject: Subject, trend: Trend) -> Row:
    story, peak = timeline.story(subject), timeline.peak(subject)
    moves = {"better": timeline.rise(subject), "worse": timeline.fall(subject)} if story else {}
    jumps = {
        css: f"M{timeline.models[step[1]].x} {100 - subject.level(step[0]):.1f}V{100 - subject.level(step[1]):.1f}"
        for css, step in moves.items()
        if step
    }
    return Row(
        number=timeline.subjects.index(subject),
        subject=subject,
        css=trend.css,
        story=story,
        opus=steps(timeline, subject.level, timeline.opus),
        fable=steps(timeline, subject.level, timeline.fable),
        jumps=jumps,
        # Only worth a mark if it has come down since.
        peak=peak if trend.css == "worse" else None,
        rates=rates(timeline, subject, trend),
        maybe=trend in (Trend.MAY_HAVE_FALLEN, Trend.MAY_HAVE_RISEN),
    )


@dataclass
class Point:
    version: str
    x: float
    y: float  # in percent, from the top
    label: str  # only where the change starts and ends
    above: bool  # where the label goes


@dataclass
class Spark:
    """One subject's small graph, through the Opus releases."""

    row: Row
    trend: str
    link: str  # to the answers at both ends of the change
    points: list[Point]


def make_spark(timeline: Timeline, trend: Trend, row: Row) -> Spark:
    start, end = timeline.compared_with(row.subject, trend), timeline.last
    points = []
    for i, m in enumerate(timeline.opus):
        level = row.subject.level(m)
        points.append(
            Point(
                version=timeline.models[m].name.split()[1],
                x=round(7 + 86 * i / (len(timeline.opus) - 1), 2),
                y=round(100 - level, 2),
                label=whole(level) if m in (start, end) else "",
                # The higher of the two ends has its label above, and the lower one below.
                above=(m == start) == (trend.css == "worse"),
            )
        )
    names = [slugify(timeline.models[m].name) for m in (start, end)]
    return Spark(row, trend.label, "#" + "/".join(["read", slugify(row.subject.title), *names]), points)


def page_data(timeline: Timeline) -> dict:
    """Collect what the page's script needs. The chats themselves are separate files."""
    everyone = range(len(timeline.models))
    subjects = []
    for s in timeline.subjects:
        question = s.parts[0].question
        counts = [tally(answers) for answers in s.answers]
        pairs = [[s.change(a, b) for b in everyone] for a in everyone]
        subjects.append(
            {
                "title": s.title,
                "slug": slugify(s.title),
                "rates": s.rates,
                "passed": [count.passed for count in counts],
                "runs": [len(answers) for answers in s.answers],
                "pass_if": question["pass_if"],
                "read_as": question.get("read_as", ""),
                "parts": [
                    {
                        "setting": p.question.get("setting", ""),
                        "prompt": p.question["prompt"],
                        "scores": [str(tally(answers)) for answers in p.answers],
                    }
                    for p in s.parts
                ],
                "pairs": [
                    [[c.css, SHORT[c], group_name(c, counts[a], "{}")] for c in row] for a, row in enumerate(pairs)
                ],
            }
        )
    models = [{"name": m.name, "family": m.family, "date": day_name(m.released), "x": m.x} for m in timeline.models]
    return {
        "models": models,
        "subjects": subjects,
        "averages": [timeline.average(m) for m in everyone],
    }


def write_chats(timeline: Timeline, folder: Path) -> None:
    """Write each model's chats on each subject to a file, which the page loads when someone opens them."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir()
    for subject in timeline.subjects:
        for i, model in enumerate(timeline.models):
            cards = [render_card(model.name, part.answers[i], part.question["prompt"]) for part in subject.parts]
            name = f"{slugify(subject.title)}-{slugify(model.name)}"
            script = f"addCards({as_script(name)}, {as_script(cards)});\n"
            (folder / f"{name}.js").write_text(script, "utf-8", newline="\n")


def summarize(timeline: Timeline, trend: Trend, subjects: list[Subject]) -> SummaryGroup:
    clear = trend in (Trend.FELL, Trend.ROSE)
    items = [
        SummaryItem(
            title=s.title,
            anchor=f"row-{slugify(s.title)}",
            rates=rates(timeline, s, trend),
            note=timeline.story(s) if clear else "",
        )
        for s in subjects
    ]
    return SummaryGroup(trend.label, trend.css, items, maybe=not clear)


def load() -> Content | None:
    if not data.OTHERS.exists():
        return None
    timeline = load_timeline(data.OTHERS)
    groups = timeline.groups()
    rows = [(trend.label, [make_row(timeline, s, trend) for s in subjects]) for trend, subjects in groups]
    sparks = [
        make_spark(timeline, trend, row) for (trend, _), (_, found) in zip(groups, rows, strict=True) for row in found
    ]
    changed = [spark for spark in sparks if spark.row.css != "same"]
    return Content(
        headline=timeline.headline(),
        description=timeline.describe(),
        facts=f"{len(timeline.models)} models, February to December 2026, {timeline.run['samples']} answers per question "
        "from each.",
        summary=[summarize(timeline, *group) for group in groups],
        values={
            "timeline": timeline,
            "groups": rows,
            "spark_rows": [
                ("Clear changes", "clear", [spark for spark in changed if not spark.row.maybe]),
                ("Smaller changes, which could be chance", "small", [spark for spark in changed if spark.row.maybe]),
            ],
            "steady": [spark for spark in sparks if spark.row.css == "same"],
            "average": {
                "opus": steps(timeline, timeline.average, timeline.opus),
                "fable": steps(timeline, timeline.average, timeline.fable),
                # Their labels go below the point, since the line comes down from above.
                "dips": [b for a, b in pairwise(timeline.opus) if timeline.average(b) < timeline.average(a)],
            },
            "whole": whole,
            "months": MONTHS,
            "x_of": x_of,
            "day_name": day_name,
            "data": page_data(timeline),
        },
        draw_image=lambda path: draw_image(timeline, path),
        write_extras=lambda folder: write_chats(timeline, folder / "chats"),
    )


def draw_image(timeline: Timeline, path: Path) -> None:
    """Draw the same small graphs as the page: clear changes in the first row, and maybes in the second."""
    canvas = Canvas()
    headline = timeline.headline()
    size = canvas.biggest(headline, range(60, 10, -1), WIDTH - 2 * MARGIN)
    canvas.text(MARGIN, 80, headline, size, WHITE, weight=1)
    first, last = (timeline.models[m].name for m in (timeline.opus[0], timeline.last))
    canvas.text(MARGIN, 116, f"Share of answers that passed, from {first} to {last.split()[1]}", 24, DIM)

    sparks = [
        make_spark(timeline, trend, make_row(timeline, s, trend)) for trend, found in timeline.groups() for s in found
    ]
    changed = [spark for spark in sparks if spark.row.css != "same"]
    clear = [spark for spark in changed if not spark.row.maybe]
    maybe = [spark for spark in changed if spark.row.maybe]
    draw_sparks(canvas, clear, top=162, tall=92, text=22, thick=4)
    if maybe:
        canvas.line([(MARGIN, 368), (WIDTH - MARGIN, 368)], RULE, 1)
        canvas.text(MARGIN, 397, "Could be chance", 20, DIM)
        draw_sparks(canvas, maybe, top=428, tall=44, text=18, thick=2.5)
    footer = f"{timeline.run['samples']} answers per question from each model. Graded by AI on fixed criteria."
    canvas.text(MARGIN, HEIGHT - 26, footer, 20, DIM)
    canvas.save(path)


def draw_sparks(canvas: Canvas, sparks: list[Spark], top: float, tall: float, text: int, thick: float) -> None:
    """Draw a row of small graphs. `top` is where the first line of their names stands."""
    if not sparks:
        return
    gap = 26
    wide = (WIDTH - 2 * MARGIN - gap * (len(sparks) - 1)) / len(sparks)
    for n, spark in enumerate(sparks):
        left, color = MARGIN + n * (wide + gap), CHANGE_COLORS[spark.row.css]
        symbol = text * 0.6
        points = [(0, 0), (symbol, 0), (symbol / 2, symbol)]
        if spark.row.css == "better":
            points = [(x, symbol - y) for x, y in points]
        canvas.shape([(left + x, top - symbol + y) for x, y in points], color)
        for i, words in enumerate(wrap_name(canvas, spark.row.subject.title, text, wide, symbol + 7)):
            canvas.text(left + (0 if i else symbol + 7), top + i * text * 1.15, words, text, color, weight=0.4)

        graph = top + text * 1.15 + text + 20
        for edge in (graph, graph + tall):
            canvas.line([(left, edge), (left + wide, edge)], RULE, 1)
        places = [(left + wide * p.x / 100, graph + tall * p.y / 100) for p in spark.points]
        canvas.line(places, color, thick)
        for (x, y), point in zip(places, spark.points, strict=True):
            if point.label:
                canvas.dot(x, y, thick + 4, PLUM)
                canvas.dot(x, y, thick + 2, WHITE)
                # The label stays inside its own graph.
                half = canvas.length(point.label, text) / 2
                middle = min(max(x, left + half), left + wide - half)
                foot = y - 12 if point.above else y + 12 + text * 0.75
                # A plain patch keeps the lines behind the label from crossing it.
                corners = [(-half - 4, -text * 0.8), (half + 4, -text * 0.8), (half + 4, 3), (-half - 4, 3)]
                canvas.shape([(middle + dx, foot + dy) for dx, dy in corners], PLUM)
                canvas.text(middle, foot, point.label, text, WHITE, "ms", 0.5)


def wrap_name(canvas: Canvas, name: str, size: int, room: float, indent: float) -> list[str]:
    """Break a name into two lines at most. The first one starts after the symbol."""
    words, first = name.replace("/", "/ ").split(), ""
    while words and canvas.length(f"{first} {words[0]}".strip(), size) <= room - indent:
        first = f"{first} {words.pop(0)}".strip()
    rest = canvas.fit(" ".join(words), size, room)
    return [line.replace("/ ", "/") for line in (first, rest) if line]


PAGE = Page(
    name="Timeline",
    path="timeline/",
    template="timeline.html",
    styles=("chat.css", "timeline.css"),
    scripts=("chat.js", "timeline.js"),
    load=load,
)

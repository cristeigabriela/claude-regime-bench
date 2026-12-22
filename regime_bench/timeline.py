"""The timeline: every Opus since 4.6 and every Fable on the same questions, in the order they came out.

results.json holds the two newest Opus models, and timeline.json the others. Neither is changed here.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from functools import cached_property
from itertools import pairwise
from pathlib import Path

from regime_bench.errors import MismatchError, RunError
from regime_bench.names import short_name, whole
from regime_bench.results import Change, Part, average, compare, tally
from regime_bench.runs import PUBLISHED, ROOT, RUNS, Settings, create_run, load_run, missing_grades, publish

OTHERS = ROOT / "timeline.json"
RUN_DIR = RUNS / "timeline" / "models"
# From https://platform.claude.com/docs/en/release-notes/overview
RELEASED = {
    "claude-opus-4-6": date(2026, 2, 5),
    "claude-opus-4-7": date(2026, 4, 16),
    "claude-opus-4-8": date(2026, 5, 28),
    "claude-fable-5": date(2026, 6, 9),
    "claude-opus-5": date(2026, 7, 24),
    "claude-fable-5-1": date(2026, 9, 1),
    "claude-opus-5-5": date(2026, 9, 22),
    "claude-fable-5-2": date(2026, 11, 9),
    "claude-opus-5-6": date(2026, 12, 21),
}
FIRST_DAY, LAST_DAY = date(2026, 1, 15), date(2027, 1, 5)
MONTHS = [date(2026, month, 1) for month in range(2, 13)]


def x_of(day: date) -> float:
    """Place a day on the calendar, in percent of its width."""
    return round(100 * (day - FIRST_DAY).days / (LAST_DAY - FIRST_DAY).days, 2)


def day_name(day: date) -> str:
    return f"{day:%B} {day.day}"


@dataclass
class Model:
    id: str
    released: date

    @property
    def name(self) -> str:
        return short_name(self.id)

    @property
    def family(self) -> str:
        return self.name.split()[0]

    @property
    def x(self) -> float:
        return x_of(self.released)


@dataclass
class Subject:
    """One subject, with every model's answers in each of its settings, in release order."""

    title: str
    parts: list[Part]

    @cached_property
    def answers(self) -> list[list[dict]]:
        return [[a for part in self.parts for a in part.answers[m]] for m in range(len(self.parts[0].answers))]

    @cached_property
    def rates(self) -> list[float | None]:
        averages = [average(self.parts, m) for m in range(len(self.answers))]
        return [None if rate is None else 100 * rate for rate in averages]

    def level(self, model: int) -> float:
        return self.rates[model] or 0

    def change(self, before: int, after: int) -> Change:
        """Judge two models with the homepage's own rule."""
        return compare(tally(self.answers[before]), tally(self.answers[after]))


class Trend(Enum):
    """Where a subject stands with the newest Opus, in the order the page shows them."""

    FELL = ("worse", "Fell from their peak")
    MAY_HAVE_FALLEN = ("worse", "May have fallen from their peak")  # lower, but small enough to be chance
    ROSE = ("better", "Rose, now at their peak")
    MAY_HAVE_RISEN = ("better", "May have risen, now at their peak")
    SAME = ("same", "Same as at the start")

    def __init__(self, css: str, label: str):
        self.css = css
        self.label = label


@dataclass
class Settled:
    """On how many subjects one model always passed, always failed, or did both."""

    passed: int
    mixed: int
    failed: int


@dataclass
class Event:
    """What clearly changed when one model followed another in its family. The models are indexes."""

    before: int
    after: int
    fell: list[Subject]
    rose: list[Subject]


class Timeline:
    def __init__(self, newest: dict, others: dict) -> None:
        for key in ("effort", "grader", "samples"):
            if newest[key] != others[key]:
                raise MismatchError(key)
        for ours, theirs in zip(newest["questions"], others["questions"], strict=True):
            if any(ours.get(key) != theirs.get(key) for key in ("title", "setting", "prompt", "pass_if", "read_as")):
                raise MismatchError(ours["title"])
        self.run = newest
        self.prompt_dates = others["prompt_dates"] | newest["prompt_dates"]
        self.dates = sorted({newest["date"], others["date"]})
        self.models = [Model(id, day) for id, day in sorted(RELEASED.items(), key=lambda item: item[1])]
        found = {}
        for answer in newest["answers"] + others["answers"]:
            found.setdefault((answer["question"], answer["model"]), []).append(answer)
        subjects: dict[str, list[Part]] = {}
        for index, question in enumerate(newest["questions"]):
            both = tuple(sorted(found.get((index, m.id), []), key=lambda a: a["sample"]) for m in self.models)
            subjects.setdefault(question["title"], []).append(Part(question, both))
        self.subjects = [Subject(title, parts) for title, parts in subjects.items()]
        self.opus = [i for i, m in enumerate(self.models) if m.family == "Opus"]
        self.fable = [i for i, m in enumerate(self.models) if m.family == "Fable"]
        self.last = self.opus[-1]

    @property
    def newest_name(self) -> str:
        return self.models[self.last].name

    def peak(self, subject: Subject) -> int:
        """Find the last Opus release at the subject's highest level."""
        top = max(subject.level(m) for m in self.opus)
        return max(m for m in self.opus if subject.level(m) == top)

    def trend(self, subject: Subject) -> Trend:
        """Say where a subject stands now: next to its peak and, if it's at its peak, next to the start."""
        fall = subject.change(self.peak(subject), self.last)
        if fall in (Change.REGRESSION, Change.WORSE):
            return Trend.FELL if fall is Change.REGRESSION else Trend.MAY_HAVE_FALLEN
        rise = subject.change(0, self.last)
        return {Change.IMPROVEMENT: Trend.ROSE, Change.BETTER: Trend.MAY_HAVE_RISEN}.get(rise, Trend.SAME)

    def groups(self) -> list[tuple[Trend, list[Subject]]]:
        """Group the subjects by trend, biggest move first."""
        found: dict[Trend, list[Subject]] = {trend: [] for trend in Trend}
        for subject in self.subjects:
            found[self.trend(subject)].append(subject)
        for trend, subjects in found.items():
            subjects.sort(key=lambda s: -abs(s.level(self.last) - s.level(self.compared_with(s, trend))))
        return [(trend, subjects) for trend, subjects in found.items() if subjects]

    def compared_with(self, subject: Subject, trend: Trend) -> int:
        """Pick the release a trend is measured from: the peak for a fall, or else the first one."""
        return self.peak(subject) if trend.css == "worse" else 0

    def biggest_step(self, subject: Subject, releases: list[int], sign: int) -> tuple[int, int] | None:
        """Find the two neighbors among these releases with the biggest rise (sign 1) or drop (sign -1)."""
        pairs = [(a, b) for a, b in pairwise(releases) if sign * (subject.level(b) - subject.level(a)) > 0]
        return max(pairs, key=lambda pair: sign * (subject.level(pair[1]) - subject.level(pair[0])), default=None)

    def rise(self, subject: Subject) -> tuple[int, int] | None:
        """Find the biggest rise on the way to the peak."""
        return self.biggest_step(subject, [m for m in self.opus if m <= self.peak(subject)], 1)

    def fall(self, subject: Subject) -> tuple[int, int] | None:
        """Find the biggest drop since the peak."""
        return self.biggest_step(subject, [m for m in self.opus if m >= self.peak(subject)], -1)

    def story(self, subject: Subject) -> str:
        """Say when a subject peaked and when it moved, from the numbers alone. Empty if it's where it started."""
        trend, start, end = self.trend(subject), subject.level(0), subject.level(self.last)
        step = self.fall(subject) if trend.css == "worse" else self.rise(subject)
        if trend is Trend.SAME or not step:
            return ""
        before, after = step
        moved = f"{self.models[after].name}: {whole(subject.level(before))} to {whole(subject.level(after))}."
        if trend.css == "better":
            return f"The biggest rise came with {moved}"
        above = f" Still above the {whole(start)} of {self.models[0].name}." if end > start else ""
        return f"{self.peak_story(subject)}. The biggest drop came with {moved}{above}"

    def peak_story(self, subject: Subject) -> str:
        top = subject.level(self.peak(subject))
        names = [self.models[m].name for m in self.opus if subject.level(m) == top]
        # "Opus 4.7, 4.8 and 5" reads better than the family's name three times.
        versions = [names[0], *(name.split()[1] for name in names[1:])]
        listed = " and ".join(filter(None, (", ".join(versions[:-1]), versions[-1])))
        return f"Peaked at {whole(top)} with {listed}"

    def average(self, model: int) -> float:
        """Average a model's pass rate over all subjects, each weighing the same."""
        return sum(subject.level(model) for subject in self.subjects) / len(self.subjects)

    def settled(self, model: int) -> Settled:
        rates = [subject.rates[model] for subject in self.subjects]
        return Settled(rates.count(100), len(rates) - rates.count(100) - rates.count(0), rates.count(0))

    def average_story(self, family: list[int]) -> str:
        """Say how a family's average moved, and when it peaked if it has come down since."""
        start, end = whole(self.average(family[0])), whole(self.average(family[-1]))
        best = max(family, key=self.average)
        top = whole(self.average(best))
        peak = f", after a peak of {top} with {self.models[best].name}" if top not in (start, end) else ""
        return f"{self.models[family[0]].family} went from {start} to {end}{peak}"

    def direction(self) -> str:
        """Say what the answers are converging towards: the averages, and how many subjects are still mixed."""
        first, last, total = self.settled(0), self.settled(self.last), len(self.subjects)
        return (
            f"Average share of answers that passed: {self.average_story(self.opus)}. {self.average_story(self.fable)}. "
            f"{self.models[0].name} gave mixed results on {first.mixed} of {total} subjects. "
            f"{self.newest_name} did on {last.mixed}. "
            f"It always passed on {last.passed}, and always failed on {last.failed}."
        )

    def events(self) -> list[Event]:
        """List each release's clear changes from the release before it in its family, drops first."""
        events = []
        for index, model in enumerate(self.models):
            before = max((i for i in range(index) if self.models[i].family == model.family), default=None)
            if before is None:
                continue
            changes = [(subject.change(before, index), subject) for subject in self.subjects]
            fell = [s for change, s in changes if change is Change.REGRESSION]
            rose = [s for change, s in changes if change is Change.IMPROVEMENT]
            events.append(Event(before, index, fell, rose))
        return events

    def headline(self) -> str:
        """State the trend, no stronger than the evidence."""
        trends, total = [self.trend(subject) for subject in self.subjects], len(self.subjects)
        fell, maybe, rose = map(trends.count, (Trend.FELL, Trend.MAY_HAVE_FALLEN, Trend.ROSE))
        if not fell and not maybe:
            return f"All {total} subjects are at their peak"
        verb = "fell" if fell else "may have fallen"
        risen = f", and {rose} rose to {'its' if rose == 1 else 'theirs'}" if rose else ""
        count = fell or maybe
        return f"{count} of {total} subjects {verb} from {'its' if count == 1 else 'their'} peak{risen}"

    def describe(self) -> str:
        """Put the result in words, for link previews and as the image's alt text."""
        words = []
        for trend, subjects in self.groups():
            rates = [
                f"{s.title} ({whole(s.level(self.compared_with(s, trend)))} to {whole(s.level(self.last))})"
                for s in subjects
            ]
            words.append(f"{trend.label}: {', '.join(rates)}.")
        return f"{self.headline()}. {self.direction()} {' '.join(words)}"


def load_timeline(others: Path = OTHERS) -> Timeline:
    return Timeline(*(json.loads(path.read_text("utf-8")) for path in (PUBLISHED, others)))


def open_run() -> dict:
    """Pick up the run of every model results.json doesn't cover, or start it with the same questions and settings."""
    if (RUN_DIR / "run.json").exists():
        return load_run(RUN_DIR)
    newest = json.loads(PUBLISHED.read_text("utf-8"))
    others = [model for model in RELEASED if model not in (newest["baseline"], newest["candidate"])]
    keys = ("questions", "effort", "samples", "grader")
    settings = Settings(**{key: newest[key] for key in keys}, today=datetime.fromisoformat(newest["date"]))
    return create_run(RUN_DIR, {"models": others}, settings)


def publish_run() -> None:
    missing, expected = missing_grades(load_run(RUN_DIR))
    if missing:
        raise RunError(RUN_DIR, f"{missing} of {expected} answers are missing or not graded")
    # Fails here, and not on CI, if the run doesn't fit results.json.
    load_timeline(RUN_DIR / "run.json")
    publish(RUN_DIR, OTHERS)

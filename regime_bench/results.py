"""What the grades add up to: pass counts, and whether two models really differ."""

from dataclasses import dataclass
from enum import Enum
from math import comb

from regime_bench.grading import Verdict
from regime_bench.names import percent, short_name

CHANGE_SYMBOLS = {"worse": "▼", "better": "▲"}


@dataclass
class Tally:
    passed: int
    failed: int
    unclear: int

    @property
    def rate(self) -> float | None:
        decided = self.passed + self.failed
        return self.passed / decided if decided else None

    def __str__(self) -> str:
        text = f"{self.passed}/{self.passed + self.failed}"
        return f"{text} ({self.unclear} unclear)" if self.unclear else text


class Change(Enum):
    """How the candidate compares with the baseline on one question."""

    REGRESSION = ("worse", "{} did worse")
    WORSE = ("worse", "{} may have done worse")  # lower, but small enough to be chance
    IMPROVEMENT = ("better", "{} did better")
    BETTER = ("better", "{} may have done better")
    UNCLEAR = ("unclear", "Unclear")  # one side has no pass or fail to compare
    SAME = ("same", "Same mixed result")

    def __init__(self, css: str, label: str):
        self.css = css
        self.label = label


def verdict_of(answer: dict) -> str | None:
    return answer["grade"]["verdict"] if answer.get("grade") else None


def tally(answers: list[dict]) -> Tally:
    verdicts = [a["grade"]["verdict"] for a in answers if a.get("grade")]
    return Tally(*(verdicts.count(v.value) for v in (Verdict.PASS, Verdict.FAIL, Verdict.UNCLEAR)))


def beats_chance(high: Tally, low: Tally) -> bool:
    """Say whether a gap this big would come up by chance at most 1 time in 20 (Fisher's exact test)."""
    high_total, low_total = high.passed + high.failed, low.passed + low.failed
    passed = high.passed + low.passed
    ways = sum(
        comb(high_total, k) * comb(low_total, passed - k) for k in range(high.passed, min(high_total, passed) + 1)
    )
    # Whole numbers on both sides: 3/3 against 0/3 is exactly 1 in 20, which a float could miss.
    return ways * 20 <= comb(high_total + low_total, passed)


def is_clear_drop(high: Tally, low: Tally) -> bool:
    """Say whether to call it worse outright: from mostly passing to never, or a gap that beats chance."""
    return (high.rate > 0.5 and low.rate == 0) or beats_chance(high, low)


def compare(baseline: Tally, candidate: Tally) -> Change:
    before, after = baseline.rate, candidate.rate
    if before is None or after is None:
        return Change.UNCLEAR
    if before == after:
        return Change.SAME
    if after < before:
        return Change.REGRESSION if is_clear_drop(baseline, candidate) else Change.WORSE
    return Change.IMPROVEMENT if is_clear_drop(candidate, baseline) else Change.BETTER


@dataclass
class Part:
    """One question with both models' answers. Most subjects have one, some ask it in several settings."""

    question: dict
    answers: tuple[list[dict], list[dict]]

    @property
    def name(self) -> str:
        return " ".join(filter(None, (self.question["title"], self.question.get("setting"))))


def average(parts: list[Part], side: int) -> float | None:
    """Average one model's pass rate over a subject's settings, so each setting weighs the same."""
    rates = [rate for part in parts if (rate := tally(part.answers[side]).rate) is not None]
    return sum(rates) / len(rates) if rates else None


def pool(parts: list[Part]) -> tuple[list[dict], list[dict]]:
    return tuple([a for part in parts for a in part.answers[side]] for side in (0, 1))


@dataclass
class Result:
    """One subject with its settings, in the order they are shown."""

    title: str
    parts: list[Part]
    change: Change
    group: str

    @property
    def answers(self) -> tuple[list[dict], list[dict]]:
        """Both models' answers, from every setting."""
        return pool(self.parts)


def failed_all(answers: list[dict]) -> bool:
    return bool(answers) and tally(answers).failed == len(answers)


def passed_runs(answers: list[dict]) -> str:
    """Say how many runs passed, out of all of them."""
    if failed_all(answers):
        return f"failed all {len(answers)} runs"
    count = tally(answers)
    unclear = f", {count.unclear} unclear" if count.unclear else ""
    return f"{count.passed} of {len(answers)} runs{unclear}"


def total_runs(result: Result, names: list[str]) -> str:
    """Say how many runs a subject had, and which models failed every one."""
    sizes = sorted({len(answers) for answers in result.answers})
    each = " to ".join(map(str, sizes))
    failed = [name for name, answers in zip(names, result.answers, strict=True) if failed_all(answers)]
    if len(failed) == 2:
        return f"{each} runs each, both failed all"
    return f"{each} runs each, {failed[0]} failed all" if failed else f"{each} runs each"


def by_setting(result: Result) -> list[str]:
    """Say how each setting went, and name the ones where both models always failed."""
    lines = []
    for part in result.parts:
        before, after = (tally(answers).rate for answers in part.answers)
        rates = "both 0%" if before == after == 0 else f"{percent(before)} → {percent(after)}"
        lines.append(f"{part.question['setting']}: {rates}")
    return lines


def passes(result: Result) -> str:
    return " → ".join(str(tally(answers)) for answers in result.answers)


def group_name(change: Change, before: Tally, candidate: str) -> str:
    if change is Change.SAME and before.rate in (0, 1):
        return "Both passed" if before.rate else "Both failed"
    return change.label.format(candidate)


def collect(run: dict) -> list[Result]:
    """Pair up the answers, with regressions first, then improvements."""
    subjects: dict[str, list[Part]] = {}
    for index, question in enumerate(run["questions"]):
        both = tuple(
            sorted(
                (a for a in run["answers"] if (a["question"], a["model"]) == (index, model)), key=lambda a: a["sample"]
            )
            for model in (run["baseline"], run["candidate"])
        )
        subjects.setdefault(question["title"], []).append(Part(question, both))
    results = []
    for title, parts in subjects.items():
        before, after = map(tally, pool(parts))
        change = compare(before, after)
        results.append(Result(title, parts, change, group_name(change, before, short_name(run["candidate"]))))
    order = list(Change)
    # Within "same", failures on both sides matter more to a reader than passes.
    return sorted(results, key=lambda r: (order.index(r.change), r.group != "Both failed", r.group))

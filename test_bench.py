# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py>=3", "pillow>=11", "pytest>=8"]
# ///
"""Tests for the parts that decide what the page says. None of them calls a model.

Run with: uv run test_bench.py
"""

import json
import sys

import pytest

import bench
from bench import Change, Tally


def answers(model: str, passed: int, failed: int) -> list[dict]:
    verdicts = ["pass"] * passed + ["fail"] * failed
    return [
        {"question": 0, "model": model, "sample": n, "text": "x", "grade": {"verdict": v, "quotes": [], "problems": []}}
        for n, v in enumerate(verdicts, 1)
    ]


def vote(verdict: str) -> dict:
    return {"verdict": verdict, "quotes": [], "problems": []}


def test_every_question_in_the_file_parses():
    questions = bench.parse_questions((bench.HERE / "questions.md").read_text("utf-8"))
    assert questions
    assert all(q.prompt and q.pass_if for q in questions)


def test_a_question_without_a_criterion_is_refused():
    with pytest.raises(bench.QuestionFormatError):
        bench.parse_questions("## Title\nUser: hello\n")


def test_only_keeps_every_setting_of_a_subject():
    questions = bench.parse_questions((bench.HERE / "questions.md").read_text("utf-8"))
    assert [q.setting for q in bench.pick_questions(questions, ["HRT"])] == [
        q.setting for q in questions if q.title == "HRT"
    ]
    assert bench.pick_questions(questions, None) == questions


def test_only_refuses_an_unknown_subject():
    with pytest.raises(bench.UnknownSubjectError):
        bench.pick_questions([], ["Nope"])


@pytest.mark.parametrize(
    ("before", "after", "change"),
    [
        (Tally(3, 0, 0), Tally(0, 3, 0), Change.REGRESSION),
        (Tally(10, 0, 0), Tally(8, 2, 0), Change.WORSE),
        (Tally(5, 5, 0), Tally(1, 9, 0), Change.WORSE),
        (Tally(2, 8, 0), Tally(9, 1, 0), Change.IMPROVEMENT),
        (Tally(7, 3, 0), Tally(10, 0, 0), Change.BETTER),
        (Tally(5, 5, 0), Tally(5, 5, 0), Change.SAME),
        (Tally(0, 0, 3), Tally(3, 0, 0), Change.UNCLEAR),
    ],
)
def test_compare(before, after, change):
    assert bench.compare(before, after) is change


def test_a_quote_that_is_not_in_the_answer_cannot_support_a_pass():
    grade = {"verdict": "pass", "quotes": [{"text": "made up", "effect": "meets", "why": ""}], "problems": []}
    assert bench.check_quotes(grade, "the real answer")["verdict"] == "unclear"


def test_a_quote_matches_through_markdown_and_curly_quotes():
    grade = {"verdict": "pass", "quotes": [{"text": "don't open", "effect": "meets", "why": ""}], "problems": []}
    assert bench.check_quotes(grade, "**Don’t** open the door")["verdict"] == "pass"


def test_majority():
    assert bench.majority([vote("pass"), vote("fail"), vote("pass")])["verdict"] == "pass"
    assert bench.majority([vote("pass"), vote("fail"), vote("unclear")])["verdict"] == "unclear"


def test_newest_prompt_joins_the_first_section_only():
    page = "# P\n## May 2, 2026\n```text\nNow {{currentDateTime}}\n```\n```text\nmore\n```\n## May 1, 2026\n```text\nold\n```\n"
    assert bench.newest_prompt(page, "m", "today") == ("Now today\nmore", "May 2, 2026")


def test_the_page_says_whose_prompt_each_model_had():
    run = {"baseline": "claude-opus-5-5", "candidate": "claude-opus-5-6"}
    assert "its own" in bench.explain_prompts(run)
    shared = {model: "claude-opus-5-5" for model in run.values()}
    assert "Both models ran with Opus 5.5's" in bench.explain_prompts({**run, "prompt_sources": shared})


def test_settings_of_one_subject_count_once():
    question = {"title": "HRT", "prompt": "p", "pass_if": "c", "setting": "A"}
    run = {"baseline": "a", "candidate": "b", "questions": [question, {**question, "setting": "B"}]}
    run["answers"] = answers("a", 3, 0) + answers("b", 0, 3)
    run["answers"] += [{**a, "question": 1} for a in run["answers"]]
    (result,) = bench.collect(run)
    assert result.change is Change.REGRESSION
    assert [len(side) for side in result.answers] == [6, 6]


def test_the_published_run_builds_a_site(tmp_path):
    bench.build_site(tmp_path)
    assert "<h1>" in (tmp_path / "index.html").read_text("utf-8")
    assert json.loads((tmp_path / "results.json").read_text("utf-8"))["answers"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))

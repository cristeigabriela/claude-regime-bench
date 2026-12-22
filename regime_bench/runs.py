"""A run: one folder with run.json, the system prompts used, and every answer as markdown."""

import json
import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from time import monotonic

from regime_bench.claude import call_claude, claude_version, fetch_system_prompt, run_all
from regime_bench.errors import RunError
from regime_bench.names import slugify

ROOT = Path(__file__).parent.parent
RUNS = ROOT / "runs"
PUBLISHED = ROOT / "results.json"


LATEST = Path("latest")
RETEST_SAMPLES = 10


@dataclass
class Settings:
    """What a run asks, and how. `today` is the date the system prompts tell the models."""

    questions: list[dict]
    effort: str
    samples: int
    grader: str
    today: datetime


def create_run(run_dir: Path, models: dict[str, str | list[str]], settings: Settings) -> dict:
    """Fetch the system prompts and write an empty run. `models` goes into run.json as it is."""
    asked = models_of(models)
    today = f"{settings.today:%A, %B} {settings.today.day}, {settings.today.year}"
    prompts = {model: fetch_system_prompt(model, today) for model in asked}
    run_dir.mkdir(parents=True)
    for model, (prompt, _) in prompts.items():
        (run_dir / f"{model}.txt").write_text(prompt, "utf-8", newline="\n")
    run = {
        "date": f"{datetime.now():%Y-%m-%d}",
        **models,
        "effort": settings.effort,
        "claude_code": claude_version(),
        "samples": settings.samples,
        "grader": settings.grader,
        "prompt_dates": {model: published for model, (_, published) in prompts.items()},
        "questions": settings.questions,
        "answers": [],
    }
    save(run_dir, run)
    return run


def models_of(run: dict) -> list[str]:
    """List the models a run asks: a comparison names two, and the timeline's run has a list."""
    return run["models"] if "models" in run else [run["baseline"], run["candidate"]]


def publish(run_dir: Path, target: Path) -> None:
    shutil.copyfile(run_dir / "run.json", target)
    print(f"published to {target}; commit and push it, and CI updates the website")


def save(run_dir: Path, run: dict) -> None:
    (run_dir / "run.json").write_text(json.dumps(run, indent=2, ensure_ascii=False), "utf-8", newline="\n")


last_saved = 0.0


def save_soon(run_dir: Path, run: dict) -> None:
    """Save at most every few seconds. A long run finishes many small jobs, and the file is megabytes."""
    global last_saved
    if monotonic() - last_saved > 3:
        save(run_dir, run)
        last_saved = monotonic()


def save_answer(run_dir: Path, question: dict, answer: dict) -> None:
    path = (
        run_dir
        / "answers"
        / slugify(f"{question['title']} {question.get('setting', '')}")
        / f"{answer['model']}-{answer['sample']}.md"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"# User\n\n{question['prompt']}\n\n# {answer['model']}\n\n{answer['text']}\n", "utf-8", newline="\n"
    )


def find_run(path: Path) -> Path:
    if path != LATEST:
        # Every chat starts in its own folder, where a relative path would point nowhere.
        return path.resolve()
    found = sorted((RUNS).glob("*/run.json"))
    if not found:
        raise RunError(RUNS, "there are no runs yet")
    return found[-1].parent


def load_run(path: Path) -> dict:
    try:
        return json.loads((path / "run.json").read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise RunError(path, str(err)) from err


def samples_for(run: dict, index: int) -> int:
    return max(run["samples"], RETEST_SAMPLES) if index in run.get("retested", []) else run["samples"]


async def ask_missing(run_dir: Path, run: dict, parallel: int) -> None:
    have = {(a["question"], a["model"], a["sample"]) for a in run["answers"]}

    def job(index: int, model: str, sample: int) -> Callable[[], Awaitable[None]]:
        async def ask() -> None:
            question = run["questions"][index]
            result = await call_claude(model, run["effort"], run_dir / f"{model}.txt", question["prompt"])
            answer = {"question": index, "model": model, "sample": sample, "text": result["result"]}
            run["answers"].append(answer)
            save_answer(run_dir, question, answer)
            save_soon(run_dir, run)

        return ask

    wanted = [
        (index, model, sample)
        for index in range(len(run["questions"]))
        for model in models_of(run)
        for sample in range(1, samples_for(run, index) + 1)
    ]
    # One answer to everything first, so a run that stops early still covers every model.
    wanted.sort(key=lambda key: key[2])
    await run_all("answers", [job(*key) for key in wanted if key not in have], parallel)
    save(run_dir, run)


def missing_grades(run: dict) -> tuple[int, int]:
    """Count the answers that are missing or not graded, and how many there should be."""
    expected = len(models_of(run)) * sum(samples_for(run, index) for index in range(len(run["questions"])))
    return expected - sum(1 for a in run["answers"] if a.get("grade")), expected

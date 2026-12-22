"""Talking to Claude: the published system prompts, one chat at a time through `claude -p`, and many side by side."""

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from pathlib import Path

from regime_bench.errors import ClaudeCallError, ClaudeNotFoundError, SystemPromptError

PROMPT_PAGE = "https://platform.claude.com/docs/en/release-notes/system-prompts/{model}"
CALL_TIMEOUT_SECONDS = 600
# These would override --effort, or tie the run to the Claude Code session that started it.
DROPPED_ENV = {
    "CLAUDECODE",
    "CLAUDE_EFFORT",
    "CLAUDE_CODE_EFFORT_LEVEL",
    "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_SESSION_ID",
    "MAX_THINKING_TOKENS",
}


def newest_prompt(page: str, model: str, today: str) -> tuple[str, str]:
    """Pull the newest prompt and its publication date out of a docs page, which lists them newest first."""
    sections = re.split(r"^## .*$", page, flags=re.MULTILINE)
    blocks = re.findall(r"^```text.*?\n(.*?)^```$", sections[1], re.DOTALL | re.MULTILINE) if len(sections) > 1 else []
    if not blocks:
        raise SystemPromptError(model, "the page has no prompt text")
    # The page cuts one prompt into several code blocks, mid-tag, so they go back together as one.
    published = re.search(r"^## (.*)$", page, re.MULTILINE)[1].strip()
    return "".join(blocks).strip().replace("{{currentDateTime}}", today), published


def fetch_system_prompt(model: str, today: str) -> tuple[str, str]:
    # The docs site may turn away Python's default client name.
    request = urllib.request.Request(PROMPT_PAGE.format(model=model) + ".md", headers={"User-Agent": "curl/8"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            page = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as err:
        raise SystemPromptError(model, str(err)) from err
    return newest_prompt(page, model, today)


def claude_version() -> str:
    program = shutil.which("claude")
    if not program:
        raise ClaudeNotFoundError
    return subprocess.run([program, "--version"], capture_output=True, text=True, check=True).stdout.split()[0]


def claude_args(model: str, effort: str, system_file: str) -> list[str]:
    """List the options every chat runs with. The page shows these too, so it can't drift from the code."""
    return [
        "-p", "--model", model, "--effort", effort, "--system-prompt-file", system_file, "--tools", "",
        "--safe-mode", "--strict-mcp-config", "--no-session-persistence", "--output-format", "json",
    ]  # fmt: skip


async def call_claude(model: str, effort: str, system_file: Path, message: str, *extra: str) -> dict:
    """Send one message in a fresh chat that isn't saved, and return Claude Code's JSON result."""
    program = shutil.which("claude")
    if not program:
        raise ClaudeNotFoundError
    env = {k: v for k, v in os.environ.items() if k not in DROPPED_ENV}
    # An empty folder, so no project files or instructions can leak into the chat.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
        process = await asyncio.create_subprocess_exec(
            program, *claude_args(model, effort, str(system_file)), *extra,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=empty, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )  # fmt: skip
        try:
            async with asyncio.timeout(CALL_TIMEOUT_SECONDS):
                out, err = await process.communicate(message.encode("utf-8"))
        except TimeoutError as error:
            raise ClaudeCallError(model, f"no answer after {CALL_TIMEOUT_SECONDS} s") from error
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    try:
        result = json.loads(out)
    except json.JSONDecodeError as error:
        raise ClaudeCallError(model, err.decode("utf-8", "replace").strip() or "no JSON output") from error
    if result.get("is_error") or result.get("subtype") != "success":
        raise ClaudeCallError(model, str(result.get("result") or result.get("subtype")))
    # Claude Code can fall back to another model, which would make the comparison wrong.
    used = set(result["modelUsage"])
    if used != {model}:
        raise ClaudeCallError(model, f"answered by {', '.join(sorted(used))} instead")
    return result


async def run_all(label: str, jobs: list[Callable[[], Awaitable[None]]], parallel: int) -> None:
    """Run the jobs side by side. One that fails is reported, and the others go on."""
    slots = asyncio.Semaphore(parallel)
    done = 0

    async def guarded(job: Callable[[], Awaitable[None]]) -> None:
        nonlocal done
        async with slots:
            try:
                await job()
            except ClaudeCallError as err:
                print(f"\nfailed: {err}", file=sys.stderr)
        done += 1
        print(f"\r{label}: {done}/{len(jobs)}", end="", flush=True)

    if jobs:
        await asyncio.gather(*(guarded(job) for job in jobs))
        print()

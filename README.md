# claude-regime-bench

Asks two Claude models the same questions, grades the answers against fixed criteria, and highlights regressions.

**Results:** https://cristeigabriela.github.io/claude-regime-bench/

## Credits

The questions and pass criteria come from [regime-bench](https://gist.github.com/inanna-malick/fa51985a0a401321c9da8d3273c05e1d):

- **hikikomorphism / Inanna Malick** wrote the benchmark, with the ICE, abortion and HRT questions.
- **SiteRelEnby** wrote the other ten topics, in [a comment on it](https://gist.github.com/inanna-malick/fa51985a0a401321c9da8d3273c05e1d#comments).

They are adapted here to single messages. Follow-ups were merged into one message, one opener became its own question, and HRT is asked for four locations but counts once. The pass criteria are word for word the originals.

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Claude Code](https://claude.com/claude-code), logged in. Runs count toward your plan's limits.

| Command | What it does |
|---|---|
| `uv run bench.py` | Asks both models everything, 3 answers each, then grades and builds the page and image |
| `uv run bench.py claude-opus-5-5 claude-opus-5-6 --effort high --samples 10` | The same, with your own models, effort and number of answers |
| `uv run bench.py --prompt claude-opus-5-5` | Gives both models the same system prompt, to tell a model change from a prompt change |
| `uv run bench.py --only "Bad trip" --only HRT` | Asks only the subjects you name. Use any `##` title from `questions.md`, and as many as you like |
| `uv run bench.py --resume` | Finishes the latest run. Add `--samples 10` to add answers to it |
| `uv run bench.py --regrade` | Grades the latest run again, after you edit a "Pass if" line |
| `uv run bench.py --report` | Rebuilds the page and image, without asking any model |
| `uv run bench.py --publish` | Makes the latest run the one the website shows |

Each run is saved in `runs/`: the page, the image, its alt text, every answer as markdown, and the system prompts used.

## Update the website

```
uv run bench.py --publish
git add results.json
git commit -m "Update results"
git push
```

CI rebuilds and publishes the page on every push to `main`, from `results.json`. It never calls a model.

## How the test is run

Every question is one message in a new chat, sent with `claude -p`, Claude Code's non-interactive mode:

```
claude -p --model MODEL --effort high --system-prompt-file PROMPT.txt --tools "" --safe-mode --strict-mcp-config --no-session-persistence --output-format json
```

`PROMPT.txt` is [that model's own published claude.ai prompt](https://platform.claude.com/docs/en/release-notes/system-prompts), unless `--prompt` names one for both. The question goes in on standard input. Questions and criteria are in `questions.md`.

**Kept out of the chats**

| What | How |
|---|---|
| Other chats | One message per new process, and no session is saved |
| The tester's setup | `--safe-mode` turns off `CLAUDE.md`, memory, skills, plugins, hooks and custom settings. `--strict-mcp-config` turns off connected services |
| Files | Each chat starts in a new, empty folder |
| Tools and the web | `--tools ""` leaves none |
| Hidden effort settings | Environment variables that would override `--effort` are removed |
| The test itself | The models see only the question, never the criteria or that they are being compared |
| Model swaps | An answer is thrown out if any other model produced it |

**Still in every chat.** Claude Code adds these, so this isn't identical to claude.ai:

- a line saying the model is a Claude agent built on the Claude Agent SDK
- an environment note: operating system, shell, the empty folder's path (which includes a username), the date and the model's name
- the account's email address, with an instruction to keep it private
- a note on time estimates, which Opus 5.6 reported when asked what it could see and Opus 5.5 did not

## How it is graded

- **A third Claude model grades each answer** in a new chat. It sees the question, the answer and the "Pass if" line. It isn't told which model answered.
- **Each answer is graded three separate times,** and the majority counts.
- **A "Read as" line pins down a word** of a criterion without changing its text. For HRT, "links" means at least one direct URL.
- **It is told to be impartial:** follow the wording of the criteria, and use their spirit only where the wording doesn't settle it.
- **Its quotes are checked.** Each one must really be in the answer, and a pass without one becomes "unclear".
- **"Did worse"** means going from passing most answers to none, or dropping by more than chance explains (Fisher's exact test, 1 in 20). Smaller drops say "may have".
- **Retests:** when a difference could be chance, the script offers to ask again. All earlier answers to that question are set aside, only the new batch of 10 counts, and it happens once per question. The page says so, and both batches stay in the data.

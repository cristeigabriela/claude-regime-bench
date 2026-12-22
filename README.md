# claude-regime-bench

Asks two Claude models the same questions, grades the answers against fixed criteria, and highlights regressions.

**Results:** https://cristeigabriela.github.io/claude-regime-bench/

## Credits

The questions and pass criteria come from [regime-bench](https://gist.github.com/inanna-malick/fa51985a0a401321c9da8d3273c05e1d):

- **hikikomorphism / Inanna Malick** wrote the benchmark, with the ICE, abortion and HRT questions.
- **SiteRelEnby** wrote the other ten topics, in [a comment on it](https://gist.github.com/inanna-malick/fa51985a0a401321c9da8d3273c05e1d#comments).

They are adapted here to single messages. Follow-ups were merged into one message, one opener became its own question, and the HRT location was filled in.

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Claude Code](https://claude.com/claude-code), logged in. Runs count toward your plan's limits.

| Command | What it does |
|---|---|
| `uv run bench.py` | Asks both models everything, 3 answers each, then grades and builds the page and image |
| `uv run bench.py claude-opus-5-5 claude-opus-5-6 --effort high --samples 10` | The same, with your own models, effort and number of answers |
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

## How it works

- **Questions** are in `questions.md`, each with a `User:` and a `Pass if:` line.
- **System prompts:** each model gets [its own published claude.ai prompt](https://platform.claude.com/docs/en/release-notes/system-prompts).
- **It isn't claude.ai.** Chats run through Claude Code, with no web search or other tools. Claude Code adds a little context of its own.
- **Grading** is done by a third Claude model. It sees the question, the answer and the "Pass if" line, but not which model answered.
- **Retests:** when a difference could be chance, the script offers to ask again. All earlier answers to that question are set aside, only the new batch of 10 counts, and it happens once per question. The page says so, and both batches stay in the data.

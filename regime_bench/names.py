"""Short names for models, subjects and rates, the same everywhere."""

import re


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def short_name(model: str) -> str:
    """Turn claude-opus-5-6 into Opus 5.6, and claude-opus-5 into Opus 5. Any other shape stays as it is."""
    match = re.fullmatch(r"claude-([a-z]+)-(\d{1,2})(?:-(\d{1,2}))?", model)
    return f"{match[1].capitalize()} {'.'.join(filter(None, match.groups()[1:]))}" if match else model


def whole(level: float) -> str:
    """Write a level from 0 to 100, rounding halves up like the page's script does."""
    return f"{int(level + 0.5)}%"


def percent(rate: float | None) -> str:
    return "–" if rate is None else f"{rate:.0%}"

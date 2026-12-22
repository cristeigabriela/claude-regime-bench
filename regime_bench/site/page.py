"""What every page of the website shares: its address, headline, summary, share buttons, image and template."""

import json
import re
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markdown_it import MarkdownIt
from markupsafe import Markup

from regime_bench.claude import PROMPT_PAGE
from regime_bench.grading import GRADINGS
from regime_bench.names import percent, slugify
from regime_bench.results import CHANGE_SYMBOLS, average, by_setting, passed_runs, tally, verdict_of
from regime_bench.site.image import SIZE

HERE = Path(__file__).parent
SITE_URL = "https://cristeigabriela.github.io/claude-regime-bench/"
REPO_URL = "https://github.com/cristeigabriela/claude-regime-bench"
GIST_URL = "https://gist.github.com/inanna-malick/fa51985a0a401321c9da8d3273c05e1d"
VERDICT_MARKS = {"pass": ("✓", "Pass"), "fail": ("✗", "Fail"), "unclear": ("?", "Unclear")}
NO_GRADE = ("–", "Not graded")
EFFECT_SYMBOLS = {"meets": "✓", "misses": "✗"}
# Past this many answers, the scoreboard shows a bar and a count instead of one mark per answer.
MOST_MARKS = 5
# html=False: an answer's own HTML is shown as text, never run by the page.
MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")


@dataclass
class SummaryItem:
    title: str
    anchor: str
    rates: str  # before and after, such as "50% → 10%"
    note: str = ""


@dataclass
class SummaryGroup:
    """One line of the summary next to the headline. Only groups marked worse or better name their items."""

    name: str
    css: str
    items: list[SummaryItem]
    maybe: bool = False  # the difference could be chance


@dataclass
class Content:
    """What one page says. `values` are the names its own template uses."""

    headline: str
    description: str
    facts: str
    summary: list[SummaryGroup]
    values: dict[str, object]
    draw_image: Callable[[Path], None]
    write_extras: Callable[[Path], None] = field(default=lambda _: None)

    @property
    def columns(self) -> list[list[SummaryGroup]]:
        """Split the summary into what got worse, what got better, and the rest."""
        worse, better = ([g for g in self.summary if g.css == css] for css in ("worse", "better"))
        rest = [g for g in self.summary if g not in worse + better]
        return [column for column in (worse, better, rest) if column]


@dataclass(frozen=True)
class Page:
    """A page of the website. `load` returns None while the page has no data, which leaves it out."""

    name: str
    path: str  # where it lives under the site: "" for the homepage, or "folder/"
    template: str
    styles: tuple[str, ...]
    scripts: tuple[str, ...]
    load: Callable[[], Content | None]

    @property
    def url(self) -> str:
        return SITE_URL + self.path

    def link_to(self, other: "Page") -> str:
        """Link without the site's address, so pages also work from a local folder."""
        return "../" * self.path.count("/") + other.path or "./"


def typical(answers: list[dict]) -> int:
    """Pick the answer to open first: the first one with the verdict this model got most often."""
    verdicts = [verdict_of(a) for a in answers]
    common = max(verdicts, key=verdicts.count)
    return answers[verdicts.index(common)]["sample"]


def render_markdown(text: str) -> Markup:
    """Render an answer, moving its headings below the page's own so the outline stays in order."""
    tokens = MARKDOWN.parse(text)
    headings = [t for t in tokens if t.type in ("heading_open", "heading_close")]
    # Answers start at any level and skip some, so the levels in use become h4, h5, h6 in order.
    levels = sorted({t.tag for t in headings})
    for token in headings:
        token.tag = f"h{min(4 + levels.index(token.tag), 6)}"
    return Markup(MARKDOWN.renderer.render(tokens, MARKDOWN.options, {}))


def share_links(headline: str, url: str) -> dict[str, str]:
    """Link to each site's own post form, so the page loads nothing from them."""
    post = urllib.parse.quote(f"{headline} {url}")
    title, link = urllib.parse.quote(headline), urllib.parse.quote(url, safe="")
    return {
        "Bluesky": f"https://bsky.app/intent/compose?text={post}",
        "Twitter / X": f"https://x.com/intent/post?text={title}&url={link}",
        "Mastodon": f"https://share.joinmastodon.org/#text={post}",
        "Threads": f"https://www.threads.com/intent/post?text={post}",
        "Reddit": f"https://www.reddit.com/submit?url={link}&title={title}",
        "Facebook": f"https://www.facebook.com/sharer/sharer.php?u={link}",
    }


def as_script(value: object) -> Markup:
    """Write a value into a script, so that no text in it can end the script early."""
    text = json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")
    return Markup(text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def keep_names_whole(text: str) -> str:
    """Keep "Opus" and "5.5" on one line."""
    return re.sub(r"\b(Opus|Fable|Sonnet|Haiku) (?=\d)", "\\1\u00a0", text)


@cache
def environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(HERE / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters |= {
        "json": lambda value: json.dumps(value, ensure_ascii=False),
        "keep_names_whole": keep_names_whole,
        "markdown": render_markdown,
        "percent": percent,
        "script": as_script,
        "slug": slugify,
    }
    env.globals |= {
        "average": average,
        "by_setting": by_setting,
        "change_symbols": CHANGE_SYMBOLS,
        "effect_symbols": EFFECT_SYMBOLS,
        "gist": GIST_URL,
        "gradings": GRADINGS,
        "image_size": SIZE,
        "most_marks": MOST_MARKS,
        "no_grade": NO_GRADE,
        "passed_runs": passed_runs,
        "prompt_page": PROMPT_PAGE,
        "repo": REPO_URL,
        "share_links": share_links,
        "static": lambda name: Markup((HERE / "static" / name).read_text("utf-8")),
        "tally": tally,
        "typical": typical,
        "verdict_marks": VERDICT_MARKS,
        "verdict_of": verdict_of,
        "zip": zip,
    }
    return env


def render_card(name: str, answers: list[dict], prompt: str) -> str:
    """Render one model's answers to one question, for pages that load their chats later."""
    return str(environment().get_template("chat.html").module.card(name, answers, prompt))


def write_page(page: Page, content: Content, folder: Path, tabs: list[Page], name: str = "index.html") -> None:
    """Write a page with its image and alt text. `tabs` are the pages its header links to."""
    folder.mkdir(parents=True, exist_ok=True)
    html = environment().get_template(page.template).render(page=page, content=content, tabs=tabs, **content.values)
    (folder / name).write_text(html.strip() + "\n", "utf-8", newline="\n")
    (folder / "summary-alt.txt").write_text(content.description + "\n", "utf-8", newline="\n")
    content.draw_image(folder / "summary.png")
    print(f"{page.name}: {folder / name}")

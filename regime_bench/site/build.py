"""Building the website. To add a page, write its module and template, then list it in PAGES."""

from pathlib import Path

from regime_bench.site import compare_page, timeline_page
from regime_bench.site.page import write_page

# The order of the tabs. The homepage comes first.
PAGES = (compare_page.PAGE, timeline_page.PAGE)


def build_site(folder: Path) -> None:
    """Build every page that has data. CI does this on every push, without asking any model."""
    loaded = [(page, content) for page in PAGES if (content := page.load()) is not None]
    tabs = [page for page, _ in loaded]
    for page, content in loaded:
        write_page(page, content, folder / page.path, tabs)
        content.write_extras(folder / page.path)


def write_report(run_dir: Path, run: dict) -> None:
    """Write one run's comparison as a single file. It stands alone, so it has no tabs."""
    write_page(compare_page.PAGE, compare_page.describe_run(run), run_dir, [], "report.html")

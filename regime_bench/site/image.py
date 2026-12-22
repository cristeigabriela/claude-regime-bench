"""Drawing the images to share."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, MARGIN, SCALE = 1200, 630, 64, 2
SIZE = (WIDTH * SCALE, HEIGHT * SCALE)
PLUM, WHITE, DIM, RULE = "#34143f", "#ffffff", "#d9c8df", "#6b4a76"
CHANGE_COLORS = {"worse": "#ffab73", "better": "#9accff"}


class Canvas:
    """A share image, in the site's colors and at the size link previews use.

    It uses the font that ships with Pillow, so an image comes out the same on every machine.
    """

    def __init__(self) -> None:
        self.image = Image.new("RGB", SIZE, PLUM)
        self.draw = ImageDraw.Draw(self.image)

    def font(self, size: int) -> ImageFont.FreeTypeFont:
        return ImageFont.load_default(size * SCALE)

    def text(self, x: float, y: float, words: str, size: int, fill: str, anchor: str = "ls", weight: float = 0) -> None:
        # The font has one weight, so bold is a thin outline in the same color.
        self.draw.text(
            (x * SCALE, y * SCALE), words, fill, self.font(size), anchor, stroke_width=weight * SCALE, stroke_fill=fill
        )

    def line(self, points: list[tuple[float, float]], fill: str, size: float = 0.5) -> None:
        self.draw.line([(x * SCALE, y * SCALE) for x, y in points], fill, round(size * SCALE), joint="curve")

    def shape(self, points: list[tuple[float, float]], fill: str) -> None:
        self.draw.polygon([(x * SCALE, y * SCALE) for x, y in points], fill)

    def dot(self, x: float, y: float, radius: float, fill: str) -> None:
        self.draw.circle((x * SCALE, y * SCALE), radius * SCALE, fill)

    def length(self, words: str, size: int) -> float:
        return self.draw.textlength(words, self.font(size)) / SCALE

    def fit(self, words: str, size: int, room: float) -> str:
        """Shorten words that are too long."""
        if self.length(words, size) <= room:
            return words
        while self.length(words + "…", size) > room:
            words = words[:-1]
        return words.rstrip() + "…"

    def biggest(self, words: str, sizes: range, room: float) -> int | None:
        """Pick the first size, from big to small, at which the words fit."""
        return next((size for size in sizes if self.length(words, size) <= room), None)

    def save(self, path: Path) -> None:
        self.image.save(path, optimize=True)

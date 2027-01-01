"""
Pictures put together on a sheet, and what is written next to them.

A strip is a drawing per move and a duel two cubes side by side: each one
is a picture made on its own, laid here with its caption. Nothing of it is
in the scene: a caption is written over the finished picture, or on a band
of paper of its own under it.

The rows of a sheet go from the bottom up, as the ones OpenGL reads back,
so that a sheet is encoded as any picture is. Where something is laid is
said from the top left corner, as one reads.

Pure Python, but for the letters, which are drawn by Pillow.
"""
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from typing import NamedTuple
from typing import Self

from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.font import BASELINE_SHARE
from cubing_algs.display.gl.font import CAPITAL_SHARE
from cubing_algs.display.gl.font import cut_text
from cubing_algs.display.gl.font import draw_text
from cubing_algs.display.gl.font import line_height
from cubing_algs.display.gl.font import text_width
from cubing_algs.display.gl.overlay import Legend

# What is written with: on a light paper, then on a dark one.
DARK_INK = b'\x15\x18\x1b\xff'
LIGHT_INK = b'\xf3\xf4\xf5\xff'

# How bright a paper is to be for a dark ink, from 0 to 255.
MIDDLE_GRAY = 128

# What a pixel nothing was laid on holds.
CLEAR = bytes(COLOR_CHANNELS)

# From what a background is one: the moments of a shutter, added up, miss
# the last bit of it.
OPAQUE = 0xFA

# How far two pixels of a paper are from one another once it is printed.
BUSY = 64

# How large the corner of a picture telling the color of its paper is, as a
# share of its side.
CORNER = 16

# How large what is written next to a picture is, over it then on a band
# under it: a pixel of the font for as many of the side of the picture, and
# never so few that it is not read.
CAPTION_SIDE = 13
BAND_SIDE = 17
LEAST_FONT = 12

# The outline of a letter takes a pixel for as many of its size.
OUTLINE_SIDE = 18

# A legend shows its values one by one as long as there are few of them.
LEGEND_STEPS = 12

# How long the ramp of a legend is when there is room for it, in sizes of
# the font, and how many lines the whole of it takes.
LEGEND_SIZES = 9
LEGEND_LINES = 2


def caption_size(side: int, share: int = CAPTION_SIDE) -> int:
    """
    Tell how large a caption is written.

    Args:
        side: The side of the picture it goes with, in pixels.
        share: How many pixels of it a pixel of the font is for.

    Returns:
        The size of the font, in pixels, ``LEAST_FONT`` at least.

    """
    return max(round(side / share), LEAST_FONT)


def band_margin(font_size: int) -> int:
    """
    Tell what is left around the lines of a band.

    Args:
        font_size: The size of the font, in pixels.

    Returns:
        The room on every side, in pixels.

    """
    return font_size // 3


class Paper(NamedTuple):
    """
    What is written on.

    ``color`` is four channels, a clear one when nothing is known of what
    the sheet is laid over. ``busy`` tells that letters are to be outlined
    to be read, dots being printed there or anything lying behind.
    """

    color: bytes = CLEAR
    busy: bool = True

    @property
    def inks(self) -> tuple[bytes, bytes]:
        """
        Pick what to write with.

        Returns:
            The ink standing out on it, the dark one when it is clear, then
            the one its letters are outlined in.

        """
        red, green, blue, alpha = self.color
        bright = 0.299 * red + 0.587 * green + 0.114 * blue

        if not alpha or bright > MIDDLE_GRAY:
            return DARK_INK, LIGHT_INK

        return LIGHT_INK, DARK_INK

    @property
    def plain(self) -> 'Paper':
        """
        Take some paper of that color, with nothing on it.

        Returns:
            The paper of a band, which a clear one stays.

        """
        return Paper(self.color, busy=not self.color[3])

    @classmethod
    def around(cls, pixels: bytes, size: tuple[int, int]) -> Self:
        """
        Tell what surrounds the cube of a picture.

        Args:
            pixels: The rows of the picture, bottom row first.
            size: Its width and height, in pixels.

        Returns:
            The mean of its lower left corner, for the dots of a screen to
            be none, or a clear one when the picture has no background.

        """
        side = max(min(size) // CORNER, 1)
        stride = size[0] * COLOR_CHANNELS
        corner = b''.join(
            pixels[row * stride:row * stride + side * COLOR_CHANNELS]
            for row in range(side)
        )
        channels = [
            corner[channel::COLOR_CHANNELS] for channel in range(COLOR_CHANNELS)
        ]

        if min(channels[3]) < OPAQUE:
            return cls()

        return cls(
            bytes([
                *(round(sum(channel) / side ** 2) for channel in channels[:3]),
                0xFF,
            ]),
            any(max(channel) - min(channel) > BUSY for channel in channels),
        )


# What is known of a sheet nothing was laid on.
CLEAR_PAPER = Paper()


def number_text(value: float) -> str:
    """
    Write a bound of a legend.

    Args:
        value: The bound.

    Returns:
        The number, with two decimals unless it is a whole one.

    """
    return f'{ value:.0f}' if value == int(value) else f'{ value:.2f}'


@dataclass(slots=True)
class Sheet:
    """A sheet pictures are laid on, clear until something is."""

    width: int
    height: int
    pixels: bytearray = field(init=False)

    def __post_init__(self) -> None:
        """Take a clear sheet."""
        self.pixels = bytearray(self.width * self.height * COLOR_CHANNELS)

    @property
    def size(self) -> tuple[int, int]:
        """
        Give the size of the sheet.

        Returns:
            Its width and height, in pixels.

        """
        return (self.width, self.height)

    def place(self, left: int, top: int) -> int:
        """
        Find where a pixel is held.

        Args:
            left: How far it is from the left of the sheet.
            top: How far it is from its top.

        Returns:
            The place of its first channel.

        """
        row = self.height - 1 - top

        return (row * self.width + left) * COLOR_CHANNELS

    def fill(self, area: tuple[int, int, int, int], color: bytes) -> None:
        """
        Fill a part of the sheet.

        Args:
            area: Where it starts from the left and from the top, its width
                and its height.
            color: What with, four channels.

        """
        left, top, width, height = area
        run = color * width

        for row in range(top, top + height):
            start = self.place(left, row)
            self.pixels[start:start + len(run)] = run

    def lay(
            self,
            pixels: bytes,
            size: tuple[int, int],
            left: int = 0,
            top: int = 0,
    ) -> None:
        """
        Lay a picture on the sheet, in place of what was there.

        Args:
            pixels: Its rows, bottom row first.
            size: Its width and height, in pixels.
            left: How far from the left of the sheet it is laid.
            top: How far from its top.

        """
        width, height = size
        stride = width * COLOR_CHANNELS

        for row in range(height):
            start = self.place(left, top + height - 1 - row)
            self.pixels[start:start + stride] = pixels[
                row * stride:(row + 1) * stride
            ]

    def write(
            self,
            text: str,
            left: int,
            top: int,
            font_size: int,
            paper: Paper = CLEAR_PAPER,
    ) -> None:
        """
        Write a line of text.

        On a paper that is busy, or not known, the letters are outlined in
        the other ink, to be read whatever is under. What does not hold in
        the sheet is left out.

        Args:
            text: The text.
            left: Where it starts from the left of the sheet.
            top: Where it starts from its top.
            font_size: The size of the font, in pixels.
            paper: What it is written on.

        """
        ink, outline = paper.inks
        reach = max(font_size // OUTLINE_SIDE, 1) if paper.busy else 0
        written = draw_text(text, font_size, ink, outline, reach)
        left, top = left - reach, top - reach

        first, above = max(left, 0), max(top, 0)
        width = min(left + written.width, self.width) - first
        height = min(top + written.height, self.height) - above

        if width > 0 and height > 0:
            # ruff: ignore[import-outside-top-level]
            from PIL import Image

            under = Image.frombytes('RGBA', (width, height), b''.join(
                self.pixels[place:place + width * COLOR_CHANNELS]
                for place in (
                    self.place(first, row)
                    for row in reversed(range(above, above + height))
                )
            ))
            over = written.transpose(Image.Transpose.FLIP_TOP_BOTTOM).crop((
                first - left, top + written.height - above - height,
                first - left + width, top + written.height - above,
            ))

            self.lay(
                Image.alpha_composite(under, over).tobytes(),
                (width, height), first, above,
            )

    def show_legend(
            self,
            legend: Legend,
            area: tuple[int, int, int],
            font_size: int,
            paper: Paper = CLEAR_PAPER,
    ) -> None:
        """
        Show what the colors of an overlay stand for, on two lines.

        The name of the measure and what it counts come first, then the
        ramp between its bounds: a box per value when they are few and
        whole, all of the colors otherwise.

        Args:
            legend: The ramp and its bounds.
            area: Where it starts from the left and from the top, and how
                wide it may be.
            font_size: The size of the font, in pixels.
            paper: What it is laid on.

        """
        left, top, width = area
        title = legend.title
        counted = f'{ title } ({ legend.unit })'

        if (
                legend.unit not in {'', title.lower()}
                and text_width(counted, font_size) <= width
        ):
            title = counted

        self.write(
            cut_text(title, width, font_size), left, top, font_size, paper,
        )

        top += line_height(font_size)
        low, high = number_text(legend.low), number_text(legend.high)
        room = font_size // 4
        start = left + text_width(low, font_size) + room
        length = max(min(
            width - (start - left) - text_width(high, font_size) - room,
            LEGEND_SIZES * font_size,
        ), 1)
        steps = int(legend.high) + 1

        self.write(low, left, top, font_size, paper)
        self.write(high, start + length + room, top, font_size, paper)

        # As high as a capital, and standing on the same line
        capital = round(font_size * CAPITAL_SHARE)
        top += round(font_size * BASELINE_SHARE) - capital

        if legend.high != int(legend.high) or not 1 < steps <= LEGEND_STEPS:
            steps = length

        for step in range(steps):
            first = length * step // steps
            last = length * (step + 1) // steps
            value = legend.low + (legend.high - legend.low) * (
                step / max(steps - 1, 1)
            )

            self.fill(
                (start + first, top, last - first, capital),
                bytes.fromhex(legend.color(value)[1:]) + b'\xff',
            )


def band_height(lines: int, font_size: int) -> int:
    """
    Tell how high a band holding some lines is.

    Args:
        lines: How many lines it holds.
        font_size: The size of the font, in pixels.

    Returns:
        Its height, in pixels.

    """
    return lines * line_height(font_size) + 2 * band_margin(font_size)


class Band(NamedTuple):
    """
    A part of a sheet lines are written on, from its top left corner.

    ``font_size`` is the size of the font there, in pixels.
    """

    left: int
    top: int
    width: int
    height: int
    font_size: int


def write_band(
        sheet: Sheet,
        band: Band,
        texts: Sequence[str],
        legend: Legend | None,
        paper: Paper = CLEAR_PAPER,
) -> None:
    """
    Write lines on a band, and a legend under them.

    The band is first given its color.

    Args:
        sheet: The sheet the band is on.
        band: Where it is.
        texts: The lines.
        legend: The legend of an overlay, if there is one: it takes two
            lines.
        paper: What the band is made of.

    """
    font_size = band.font_size
    margin = band_margin(font_size)
    left, top = band.left + margin, band.top + margin

    sheet.fill(band[:4], paper.color)

    for text in texts:
        sheet.write(text, left, top, font_size, paper)
        top += line_height(font_size)

    if legend is not None:
        sheet.show_legend(
            legend, (left, top, band.width - 2 * margin), font_size, paper,
        )

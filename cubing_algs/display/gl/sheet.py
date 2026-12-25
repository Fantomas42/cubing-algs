"""
Pictures put together on a sheet, and what is written next to them.

A strip is a drawing per move and a duel two cubes side by side: each one
is a picture made on its own, laid here with its caption. Nothing of it is
in the scene: a caption is written over the finished picture, or on a band
of paper of its own under it.

The rows of a sheet go from the bottom up, as the ones OpenGL reads back,
so that a sheet is encoded as any picture is. Where something is laid is
said from the top left corner, as one reads.

Pure Python, no external dependency.
"""
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from typing import NamedTuple
from typing import Self

from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.font import LETTER_HEIGHT
from cubing_algs.display.gl.font import cut_text
from cubing_algs.display.gl.font import draw_text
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

# How high what is written is next to a picture, a dot of a letter being a
# pixel for as many of its side.
CAPTION_SIDE = 128
BAND_SIDE = 160

# How high a line of a band is, in dots, the room under it included, and
# what is left around the lines.
LINE_DOTS = LETTER_HEIGHT + 2
BAND_MARGIN = 3

# A legend shows its values one by one as long as there are few of them.
LEGEND_STEPS = 12

# How long the ramp of a legend is when there is room for it, in dots, and
# how many lines the whole of it takes.
LEGEND_DOTS = 84
LEGEND_LINES = 2


def caption_scale(side: int, share: int = CAPTION_SIDE) -> int:
    """
    Tell how large a caption is written.

    Args:
        side: The side of the picture it goes with, in pixels.
        share: How many pixels of it a pixel of a dot is for.

    Returns:
        How many pixels a dot is wide, one at least.

    """
    return max(round(side / share), 1)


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
            scale: int,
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
            scale: How many pixels a dot is wide.
            paper: What it is written on.

        """
        ink, outline = paper.inks
        line = draw_text(text, scale)
        layers = [(line, 0, ink)]

        if paper.busy:
            reach = max(scale // 2, 1)
            layers.insert(0, (line.widened(reach), reach, outline))

        for layer, reach, color in layers:
            for number, start, end in layer.runs():
                row = top - reach + number
                first = max(left - reach + start, 0)
                last = min(left - reach + end, self.width)

                if 0 <= row < self.height and first < last:
                    place = self.place(first, row)
                    run = color * (last - first)
                    self.pixels[place:place + len(run)] = run

    def show_legend(
            self,
            legend: Legend,
            area: tuple[int, int, int],
            scale: int,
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
            scale: How many pixels a dot is wide.
            paper: What it is laid on.

        """
        left, top, width = area
        title = legend.title
        counted = f'{ title } ({ legend.unit })'

        if (
                legend.unit not in {'', title.lower()}
                and text_width(counted, scale) <= width
        ):
            title = counted

        self.write(cut_text(title, width, scale), left, top, scale, paper)

        top += LINE_DOTS * scale
        low, high = number_text(legend.low), number_text(legend.high)
        room = 2 * scale
        start = left + text_width(low, scale) + room
        length = max(min(
            width - (start - left) - text_width(high, scale) - room,
            LEGEND_DOTS * scale,
        ), 1)
        steps = int(legend.high) + 1

        self.write(low, left, top, scale, paper)
        self.write(high, start + length + room, top, scale, paper)

        if legend.high != int(legend.high) or not 1 < steps <= LEGEND_STEPS:
            steps = length

        for step in range(steps):
            first = length * step // steps
            last = length * (step + 1) // steps
            value = legend.low + (legend.high - legend.low) * (
                step / max(steps - 1, 1)
            )

            self.fill(
                (start + first, top, last - first, 7 * scale),
                bytes.fromhex(legend.color(value)[1:]) + b'\xff',
            )


def band_height(lines: int, scale: int) -> int:
    """
    Tell how high a band holding some lines is.

    Args:
        lines: How many lines it holds.
        scale: How many pixels a dot is wide.

    Returns:
        Its height, in pixels.

    """
    return (lines * LINE_DOTS + 2 * BAND_MARGIN) * scale


class Band(NamedTuple):
    """
    A part of a sheet lines are written on, from its top left corner.

    ``scale`` is how many pixels a dot of a letter is wide there.
    """

    left: int
    top: int
    width: int
    height: int
    scale: int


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
    scale = band.scale
    margin = BAND_MARGIN * scale
    left, top = band.left + margin, band.top + margin

    sheet.fill(band[:4], paper.color)

    for text in texts:
        sheet.write(text, left, top, scale, paper)
        top += LINE_DOTS * scale

    if legend is not None:
        sheet.show_legend(
            legend, (left, top, band.width - 2 * margin), scale, paper,
        )

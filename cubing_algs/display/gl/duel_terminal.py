"""
A duel, shown in a terminal.

The two cubes are a picture like any other. What is written under them is
text, where a picture as small as a terminal would leave nothing of it.
"""
import textwrap
from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

from cubing_algs.display.gl import poster
from cubing_algs.display.gl.duel import LABEL_LINES
from cubing_algs.display.gl.duel import Artist
from cubing_algs.display.gl.duel import Contender
from cubing_algs.display.gl.duel import Meeting
from cubing_algs.display.gl.overlay import Legend
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import film_studio
from cubing_algs.display.gl.sheet import Sheet
from cubing_algs.display.gl.sheet import number_text
from cubing_algs.display.gl.terminal import ESCAPE
from cubing_algs.display.gl.terminal import PLAIN
from cubing_algs.display.gl.terminal import Screen
from cubing_algs.display.gl.terminal import Shown
from cubing_algs.display.gl.terminal import terminal_playback
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import PlayOptions
from cubing_algs.display.palettes import hex_to_rgb

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.gl.duel import Duel

# How wide the text of a side is at least, when the terminal can hold it:
# a low one makes the pictures narrower than what is told of them.
CAPTION_WIDTH = 36

# How many characters the ramp of a legend is drawn with.
RAMP_WIDTH = 12


def write_side(side: Contender, clock: float, width: int) -> list[str]:
    """
    Write what goes under one of the two cubes.

    Args:
        side: The contender.
        clock: How long it has been played for, in seconds.
        width: How many characters a line holds.

    Returns:
        The lines, its name coming first.

    """
    return [
        *textwrap.wrap(
            side.label, width, max_lines=LABEL_LINES, placeholder='…',
        ),
        *textwrap.wrap(side.caption(clock).replace('\u00a0', ' '), width),
    ]


def write_sides(
        sides: Sequence[Contender],
        clocks: Sequence[float],
        width: int,
) -> list[str]:
    """
    Write what goes under the two cubes, next to one another.

    Args:
        sides: The two contenders.
        clocks: How long each one has been played for, in seconds.
        width: How many characters a side holds.

    Returns:
        The lines, as many whatever the time.

    """
    height = max(len(write_side(side, side.time, width)) for side in sides)
    first, second = (
        [*write_side(side, clock, width), *[''] * height][:height]
        for side, clock in zip(sides, clocks, strict=True)
    )

    return [
        f'{ left:<{ width }}{ right }'.rstrip()
        for left, right in zip(first, second, strict=True)
    ]


def write_legend(legend: Legend | None) -> list[str]:
    """
    Tell what the colors of an overlay stand for.

    Args:
        legend: The legend, the same on both sides.

    Returns:
        A line, or nothing without any.

    """
    if legend is None:
        return []

    ramp = ''.join(
        f'{ ESCAPE }[38;2;{ ";".join(map(str, hex_to_rgb(color))) }m█'
        for color in (
            legend.color(legend.high * step / (RAMP_WIDTH - 1))
            for step in range(RAMP_WIDTH)
        )
    )

    return [
        f'{ legend.title } { number_text(legend.low) } { ramp }{ PLAIN } '
        f'{ number_text(legend.high) } { legend.unit }'.rstrip(),
    ]


class Billboard:
    """
    A duel being shown: how large it is, and what is told of it.

    The room the text takes is left under the pictures, which decides how
    wide they are, and that how much room the text takes.
    """

    def __init__(self, screen: Screen, artist: Artist, asked: int) -> None:
        """
        Find the largest pictures the text leaves room for.

        Args:
            screen: What it is shown on.
            artist: What draws it.
            asked: The side of a picture asked for, none when zero.

        """
        self.artist = artist
        self.legend = write_legend(artist.legends[0])
        self.lines = 0
        least = min(CAPTION_WIDTH, max(screen.columns // 2, 1))

        while True:
            self.side = screen.fit(2.0, 1.0, asked, lines=self.lines)
            self.width = max(self.side // screen.cell[0], least)
            needed = len(self.legend) + len(
                write_sides(artist.sides, (0.0, 0.0), self.width),
            )

            if needed <= self.lines:
                break

            self.lines = needed

        artist.board = artist.board._replace(
            widths=(self.side, self.side), height=self.side, band=0,
        )

    def draw(self, meeting: Meeting) -> Shown:
        """
        Draw an image of the duel.

        Args:
            meeting: What each side is made of.

        Returns:
            The two cubes, and the text under them.

        """
        sheet = Sheet(*self.artist.board.size)
        self.artist.lay(sheet, meeting)

        return Shown(sheet.pixels, sheet.size, (
            *write_sides(self.artist.sides, meeting.clocks, self.width),
            *self.legend,
        ))


def show_duel(
        duel: 'Duel',
        options: PictureOptions,
) -> None:
    """
    Show the moment the first of the two is done.

    Args:
        duel: The duel.
        options: The options of the picture.

    """
    screen = Screen.of()
    presentation = Presentation.from_options(options)
    artist, meeting = duel.moment(options, presentation)
    drawn = Billboard(screen, artist, options.get('image_size', 0))

    with film_studio(
            presentation.geometry(duel.cube.size),
            replace(presentation, image_size=drawn.side),
            paths=poster.IMAGE_PATHS,
    ) as artist.draw:
        screen.put(drawn.draw(meeting))


def play_duel(
        duel: 'Duel',
        options: PlayOptions,
) -> None:
    """
    Play both algorithms at once.

    Args:
        duel: The duel.
        options: The options of the animation.

    """
    screen = Screen.of()
    presentation = Presentation.from_options(options)
    artist, film = duel.film(options, presentation)
    drawn = Billboard(screen, artist, options.get('image_size', 0))

    with film_studio(
            presentation.geometry(duel.cube.size),
            replace(presentation, image_size=drawn.side),
    ) as artist.draw:
        screen.play(
            film, len(film.runs()), drawn.draw,
            terminal_playback(options),
        )

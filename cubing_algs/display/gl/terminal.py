"""
Pictures of the GPU backend, shown where the text goes.

A terminal draws characters: the half block ``▀`` holds two pixels, one
in the color of the letter and one in the color behind it, so that a
picture is text like any other, which goes through SSH and needs no
display server. A terminal announcing the graphics protocol of Kitty is
handed the true pixels instead.

An animation is played in place, one image over the other, and the cursor
is given back whatever stops it. Written to a file or to a pipe, there is
nobody to watch it: its last image is written, and nothing that moves a
cursor.

Nothing here draws: ``Screen`` is told how to by whoever has a cube.
"""
import base64
import os
import shutil
import sys
import time
import zlib
from collections import deque
from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from itertools import count
from typing import TYPE_CHECKING
from typing import NamedTuple
from typing import Self
from typing import TextIO

from cubing_algs.display.gl.api import draw_cube
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import RENDER_SIZE
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import film_studio
from cubing_algs.display.options import PlayOptions
from cubing_algs.move import Move

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.vcube import VCube

ESCAPE = '\x1b'
HIDE_CURSOR = f'{ ESCAPE }[?25l'
SHOW_CURSOR = f'{ ESCAPE }[?25h'
PLAIN = f'{ ESCAPE }[0m'

UPPER_HALF = '▀'
LOWER_HALF = '▄'

# The pixels of a character: one across, two down.
HALF_BLOCK = (1, 2)

# The same for a terminal showing true images which does not tell.
USUAL_CELL = (10, 20)

# How large a terminal is when nothing says it.
USUAL_SIZE = (80, 24)

# The terminals showing true images, by the name they announce. A
# multiplexer running in one of them announces its own.
IMAGE_TERMINALS = frozenset({'xterm-kitty', 'xterm-ghostty'})
IMAGE_PROGRAMS = frozenset({'ghostty', 'WezTerm'})

# How long a piece of an image may be, once written as text.
IMAGE_CHUNK = 4096

# Every image is numbered, for the one it takes the place of to be erased,
# and for no other program of the terminal to have the same.
IMAGE_NUMBERS = count(1)
IMAGES_PER_PROCESS = 1 << 16
PROCESSES = 1 << 15

# A pixel less opaque than this one leaves the background of the terminal
# as it is.
OPAQUE = 128

# A terminal plays an animation once when nobody says otherwise: it would
# keep whoever asked for it waiting for ever.
TERMINAL_PLAYBACK = replace(DEFAULT_PLAYBACK, loop=1)


class Shown(NamedTuple):
    """What is shown: a picture, bottom row first, and text under it."""

    pixels: bytes | bytearray
    size: tuple[int, int]
    lines: tuple[str, ...] = ()


def terminal_playback(options: PlayOptions) -> Playback:
    """
    Describe the pace a set of options asks for, in a terminal.

    Args:
        options: The options, by name.

    Returns:
        The playback, which plays once unless told otherwise.

    """
    playback = Playback.from_options(options)

    if options.get('loop') is None:
        return replace(playback, loop=TERMINAL_PLAYBACK.loop)

    return playback


def shows_images(environment: Mapping[str, str]) -> bool:
    """
    Tell whether a terminal says it shows true images.

    Args:
        environment: The variables of the process.

    Returns:
        True when it has the graphics protocol of Kitty.

    """
    return (
        environment.get('TERM', '') in IMAGE_TERMINALS
        or environment.get('TERM_PROGRAM', '') in IMAGE_PROGRAMS
    )


def cell_size(stream: TextIO) -> tuple[int, int]:
    """
    Measure a character of a terminal.

    Args:
        stream: What is written to.

    Returns:
        Its width and height in pixels, usual ones when it does not tell.

    """
    # ruff: disable[import-outside-top-level]
    try:
        # Neither exists on Windows
        import fcntl
        import termios

        told = memoryview(fcntl.ioctl(
            stream.fileno(), termios.TIOCGWINSZ, bytes(8),
        )).cast('H')
    except (ImportError, OSError):
        return USUAL_CELL
    # ruff: enable[import-outside-top-level]

    rows, columns, width, height = told

    if not (rows and columns and width and height):
        return USUAL_CELL

    return max(width // columns, 1), max(height // rows, 1)


def write_blocks(
        pixels: bytes | bytearray,
        size: tuple[int, int],
) -> list[str]:
    """
    Draw a picture with characters.

    Args:
        pixels: Its rows of RGBA pixels, bottom row first.
        size: Its width and height, in pixels.

    Returns:
        The lines of text, from the top, each one leaving the colors of
        the terminal as they were.

    """
    width, height = size
    stride = width * COLOR_CHANNELS
    clear = bytes(stride)
    rows = [
        pixels[start:start + stride]
        for start in range((height - 1) * stride, -1, -stride)
    ]
    rows += [clear] * (height % 2)
    lines = []

    for upper, lower in zip(rows[::2], rows[1::2], strict=True):
        line = []
        painted = PLAIN

        for place in range(0, stride, COLOR_CHANNELS):
            red, green, blue, alpha = upper[place:place + COLOR_CHANNELS]
            top = f'{ red };{ green };{ blue }' if alpha >= OPAQUE else ''
            red, green, blue, alpha = lower[place:place + COLOR_CHANNELS]
            bottom = f'{ red };{ green };{ blue }' if alpha >= OPAQUE else ''

            if top and bottom:
                paint = f'{ ESCAPE }[38;2;{ top };48;2;{ bottom }m'
            elif top or bottom:
                paint = f'{ ESCAPE }[0;38;2;{ top or bottom }m'
            else:
                paint = PLAIN

            if paint != painted:
                line.append(paint)
                painted = paint

            line.append(
                UPPER_HALF if top else LOWER_HALF if bottom else ' ',
            )

        lines.append(''.join(line) + (PLAIN if painted != PLAIN else ''))

    return lines


def write_image(
        pixels: bytes | bytearray,
        size: tuple[int, int],
        number: int,
) -> str:
    """
    Hand a picture over to a terminal showing true images.

    Args:
        pixels: Its rows of RGBA pixels, bottom row first.
        size: Its width and height, in pixels.
        number: The number of the image.

    Returns:
        The sequences showing it where the cursor is, which stays there.
        The terminal is asked for no answer.

    """
    width, height = size
    stride = width * COLOR_CHANNELS
    data = base64.standard_b64encode(zlib.compress(b''.join(
        pixels[start:start + stride]
        for start in range((height - 1) * stride, -1, -stride)
    ), 1)).decode()
    pieces = [
        data[start:start + IMAGE_CHUNK]
        for start in range(0, len(data), IMAGE_CHUNK)
    ]
    head = f'a=T,f=32,o=z,s={ width },v={ height },i={ number },q=2,C=1,'

    return ''.join(
        f'{ ESCAPE }_G{ "" if place else head }'
        f'm={ int(place < len(pieces) - 1) };{ piece }{ ESCAPE }\\'
        for place, piece in enumerate(pieces)
    )


@dataclass(slots=True)
class Screen:
    """
    What a picture is shown on: a terminal, or a file.

    ``live`` tells that somebody watches it, and ``images`` that it shows
    true ones. ``cell`` is how many pixels a character holds.
    """

    stream: TextIO
    columns: int = USUAL_SIZE[0]
    rows: int = USUAL_SIZE[1]
    cell: tuple[int, int] = HALF_BLOCK
    live: bool = False
    images: bool = False
    height: int = field(default=0, init=False)
    number: int = field(default=0, init=False)

    @classmethod
    def of(cls, stream: TextIO | None = None) -> Self:
        """
        Read what there is to know of where a picture is going.

        Args:
            stream: What is written to, the standard output by default.

        Returns:
            The screen.

        """
        stream = stream or sys.stdout
        live = stream.isatty() and os.environ.get('TERM') != 'dumb'
        images = live and shows_images(os.environ)

        try:
            columns, rows = os.get_terminal_size(stream.fileno())
        except (OSError, ValueError):
            columns, rows = shutil.get_terminal_size(USUAL_SIZE)

        return cls(
            # Some terminals do not know, and say zero
            stream, columns or USUAL_SIZE[0], rows or USUAL_SIZE[1],
            cell_size(stream) if images else HALF_BLOCK, live, images,
        )

    def fit(
            self,
            across: float = 1.0,
            down: float = 1.0,
            asked: int = 0,
            *,
            usual: int = RENDER_SIZE,
            lines: int = 0,
    ) -> int:
        """
        Tell the size a picture is drawn at.

        Args:
            across: How many times that size it is wide.
            down: How many times that size it is high.
            asked: The size asked for, none when zero.
            usual: The size it has elsewhere, which a true image does not
                go past unless asked to.
            lines: How many lines of text go under it.

        Returns:
            The size, in pixels, small enough for all of it to be seen. A
            file is as high as it takes.

        """
        width, height = self.cell
        room = self.columns * width / across

        if self.live:
            # The line the cursor is left on is not lost
            room = min(room, (self.rows - 1 - lines) * height / down)

        if self.images:
            room = min(room, asked or usual)

        return max(int(min(room, asked or room)), 1)

    def put(self, shown: Shown) -> None:
        """
        Show a picture, in place of the one before if there was one.

        The cursor is left under it.

        Args:
            shown: The picture.

        """
        parts = [f'{ ESCAPE }[{ self.height }A\r' if self.height else '']
        # What was longer before is erased, which a file has no need of
        end = f'{ ESCAPE }[K\n' if self.live else '\n'

        if self.images:
            height = -(-shown.size[1] // self.cell[1])
            before, self.number = self.number, (
                os.getpid() % PROCESSES * IMAGES_PER_PROCESS
                + next(IMAGE_NUMBERS) % IMAGES_PER_PROCESS
            )

            if not before:
                # The room it takes, for the screen to scroll beforehand
                parts.append('\n' * height + f'{ ESCAPE }[{ height }A')

            parts.append(write_image(shown.pixels, shown.size, self.number))

            if before:
                parts.append(
                    f'{ ESCAPE }_Ga=d,d=I,i={ before },q=2{ ESCAPE }\\',
                )

            parts.append(f'{ ESCAPE }[{ height }B\r')
        else:
            blocks = write_blocks(shown.pixels, shown.size)
            height = len(blocks)
            parts += [line + end for line in blocks]

        parts += [line + end for line in shown.lines]
        self.height = height + len(shown.lines)
        self.stream.write(''.join(parts))
        self.stream.flush()

    def play[Image](
            self,
            film: Iterable[Image],
            length: int,
            draw: Callable[[Image], Shown],
            playback: Playback = TERMINAL_PLAYBACK,
    ) -> None:
        """
        Play an animation in place.

        It keeps its pace: an image whose time is over before it could be
        drawn is skipped, but for the last one. Ctrl-C stops it, and is
        handed over to whoever asked for it once the cursor is back.

        Args:
            film: Its images, read again every time it plays. One that is
                the very same object as the one before is not drawn again.
            length: How many of them there are.
            draw: What draws one.
            playback: How long each one is shown, and how many times it
                plays.

        """
        if not self.live:
            last, = deque(film, maxlen=1)
            self.put(draw(last))
            return

        durations = playback.durations(length)
        kept: Image | None = None

        try:
            self.stream.write(HIDE_CURSOR)
            due = time.perf_counter()

            for _ in range(playback.loop) if playback.loop else count():
                for number, (image, duration) in enumerate(
                        zip(film, durations, strict=True), 1,
                ):
                    due += duration

                    if image is not kept and (
                            number == len(durations)
                            or due > time.perf_counter()
                    ):
                        if kept is None:
                            self.put(draw(image))
                            # Getting ready to draw is not a part of it
                            due = time.perf_counter() + duration
                        else:
                            self.put(draw(image))

                        kept = image

                    time.sleep(max(due - time.perf_counter(), 0.0))
        finally:
            self.stream.write(PLAIN + SHOW_CURSOR)
            self.stream.flush()


def show(
        cube: 'VCube',
        presentation: Presentation = DEFAULT_PRESENTATION,
        size: int = 0,
) -> None:
    """
    Show a cube in the terminal.

    Args:
        cube: The cube.
        presentation: How the picture is made, but for its size.
        size: The width of the picture in pixels, a column being one. All
            the room there is when zero, and never more.

    """
    screen = Screen.of()
    presentation = replace(presentation, image_size=screen.fit(asked=size))

    screen.put(Shown(draw_cube(cube, presentation), presentation.size))


def play(
        cube: 'VCube',
        moves: Iterable[Move | str] | Move | str,
        presentation: Presentation = DEFAULT_PRESENTATION,
        playback: Playback = TERMINAL_PLAYBACK,
        *,
        size: int = 0,
) -> None:
    """
    Play an algorithm on a cube in the terminal.

    Args:
        cube: The cube to play the algorithm on, left untouched.
        moves: The algorithm.
        presentation: How each image is made, but for its size.
        playback: How the animation runs, once by default.
        size: The width of the picture in pixels, as for ``show()``.

    """
    screen = Screen.of()
    presentation = replace(presentation, image_size=screen.fit(asked=size))
    film = Film.of(cube, moves, presentation, playback)
    # A move the cube cannot take is refused here, before anything is drawn
    length = sum(film.runs())

    with film_studio(presentation.geometry(cube.size), presentation) as draw:
        screen.play(
            film, length,
            lambda frame: Shown(draw(frame), presentation.size),
            playback,
        )

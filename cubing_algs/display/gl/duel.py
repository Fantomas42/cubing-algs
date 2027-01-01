"""
Two algorithms playing side by side, from the very same cube.

They are given the time a hand is estimated to take on each, so that what
is seen is which one ends first, and not which one has fewer moves. Each
side is a picture made as any other one, laid next to the other with a
band under it: the name of the algorithm, how many moves it takes, and a
clock.

A ``Duel`` is drawn, written as an animation or shown in a window, with
the options of any cube.
"""
from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Iterator
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from itertools import zip_longest
from pathlib import Path
from typing import TYPE_CHECKING
from typing import NamedTuple
from typing import Unpack

from cubing_algs.display.files import check_destination
from cubing_algs.display.gl import poster
from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.director import ANTICIPATION
from cubing_algs.display.gl.encode import animation_kind
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.encode import write_animation
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.film import Frame
from cubing_algs.display.gl.film import Moment
from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.font import wrap_text
from cubing_algs.display.gl.overlay import Gauge
from cubing_algs.display.gl.overlay import Legend
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import film_studio
from cubing_algs.display.gl.sheet import BAND_SIDE
from cubing_algs.display.gl.sheet import LEGEND_LINES
from cubing_algs.display.gl.sheet import Band
from cubing_algs.display.gl.sheet import Paper
from cubing_algs.display.gl.sheet import Sheet
from cubing_algs.display.gl.sheet import band_height
from cubing_algs.display.gl.sheet import band_margin
from cubing_algs.display.gl.sheet import caption_size
from cubing_algs.display.gl.sheet import write_band
from cubing_algs.display.options import DIRECTOR
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import Overlay
from cubing_algs.display.options import PageOptions
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import PlayOptions
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import check_options
from cubing_algs.exceptions import DuelError
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.pause import unpause_moves
from cubing_algs.transform.timing import untime_moves

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.algorithm import Algorithm
    from cubing_algs.display.gl.web import WebPage
    from cubing_algs.vcube import VCube

# How many lines a name takes at the most: the ones of an algorithm it is
# named by would otherwise fill a small picture.
LABEL_LINES = 2


@dataclass(frozen=True, slots=True)
class Contender:
    """
    One of the two algorithms, and the time it is given.

    ``duration`` is the one of a quarter turn, the ones of the algorithm
    adding up to ``time``. ``estimated`` tells that this time is the one a
    hand is estimated to take, and not a pace somebody asked for.
    """

    moves: 'Algorithm'
    label: str
    duration: float
    time: float
    estimated: bool

    @classmethod
    def of(
            cls,
            moves: 'Algorithm',
            label: str,
            size: int,
            pace: float | None = None,
    ) -> 'Contender':
        """
        Give an algorithm the time it takes.

        Args:
            moves: The algorithm, pauses and timestamps taken off.
            label: What it is called.
            size: Size of the cube it is played on.
            pace: How long a quarter turn lasts, in seconds, both sides
                then turning as fast. The one leading to the estimated
                time of the algorithm when left out.

        Returns:
            The contender.

        """
        cues = timetable(moves, size, Playback(duration=1.0))
        length = cues[-1].end if cues else 0.0

        if pace is not None:
            return cls(moves, label, pace, pace * length, estimated=False)

        if not length:
            return cls(moves, label, 1.0, 0.0, estimated=True)

        time = moves.ergonomics.estimated_execution_time

        return cls(moves, label, time / length, time, estimated=True)

    def caption(self, clock: float) -> str:
        """
        Tell how far the algorithm is.

        Args:
            clock: How long it has been played for, in seconds.

        Returns:
            Its length, the time gone by and the one it takes.

        """
        count = len(self.moves)
        moves = 'move' if count == 1 else 'moves'
        kind = ' estimated' if self.estimated else ''
        gone = min(max(clock, 0.0), self.time)

        return (
            f'{ count }\u00a0{ moves } \u00b7 '
            f'{ gone:.2f} / { self.time:.2f}\u00a0s{ kind }'
        )

    def lines(self, clock: float, width: int, font_size: int) -> list[str]:
        """
        Write what goes under its cube.

        Args:
            clock: How long it has been played for, in seconds.
            width: How wide the band is, in pixels.
            font_size: The size of the font, in pixels.

        Returns:
            The lines, the name coming first.

        """
        room = width - 2 * band_margin(font_size)

        return [
            *wrap_text(self.label, room, font_size, LABEL_LINES),
            *wrap_text(self.caption(clock), room, font_size),
        ]


class Board(NamedTuple):
    """How a duel is laid out: a band of captions under two pictures."""

    widths: tuple[int, int]
    height: int
    band: int
    font_size: int

    @classmethod
    def square(
            cls,
            side: int,
            sides: Sequence[Contender],
            *,
            legend: bool,
    ) -> 'Board':
        """
        Lay two square pictures out.

        Args:
            side: The side of a picture, in pixels.
            sides: The two contenders.
            legend: Whether there is an overlay to explain.

        Returns:
            Where everything goes.

        """
        font_size = caption_size(side, BAND_SIDE)

        return cls(
            (side, side), side, band_of(sides, side, font_size, legend=legend),
            font_size,
        )

    @property
    def lefts(self) -> tuple[int, int]:
        """
        Tell where each side starts.

        Returns:
            How far from the left of the board they are, in pixels.

        """
        return (0, self.widths[0])

    @property
    def size(self) -> tuple[int, int]:
        """
        Give the size of the whole of it.

        Returns:
            Its width and height, in pixels.

        """
        return (sum(self.widths), self.height + self.band)


def band_of(
        sides: Sequence[Contender],
        width: int,
        font_size: int,
        *,
        legend: bool,
) -> int:
    """
    Tell how high the captions of a duel are.

    Args:
        sides: The two contenders.
        width: How wide a side is, in pixels.
        font_size: The size of the font, in pixels.
        legend: Whether there is an overlay to explain.

    Returns:
        The height of the band, in pixels, which is the same from the
        first image to the last one.

    """
    return band_height(
        max(len(side.lines(side.time, width, font_size)) for side in sides)
        + (LEGEND_LINES if legend else 0),
        font_size,
    )


class Caption(NamedTuple):
    """What is written under one of the two cubes, and on what."""

    side: Contender
    clock: float
    legend: Legend | None
    paper: Paper


def write_captions(
        sheet: Sheet,
        board: Board,
        top: int,
        captions: Iterable[Caption],
) -> None:
    """
    Write what goes under each of the two cubes.

    Args:
        sheet: The sheet to write on.
        board: How it is laid out.
        top: Where the band starts from the top of the sheet.
        captions: The caption of each one, the left one first.

    """
    for left, width, caption in zip(
            board.lefts, board.widths, captions, strict=True,
    ):
        write_band(
            sheet, Band(left, top, width, board.band, board.font_size),
            caption.side.lines(caption.clock, width, board.font_size),
            caption.legend, caption.paper.plain,
        )


class Meeting(NamedTuple):
    """An image of a duel: what each side is made of, and its clock."""

    frames: tuple[Frame, Frame]
    clocks: tuple[float, float]


@dataclass(slots=True)
class DuelFilm:
    """
    Every image of a duel, played again whenever they are read.

    The one ending first waits for the other, on its last image.
    """

    films: tuple[Film, Film]
    sides: tuple[Contender, Contender]

    def __iter__(self) -> Iterator[Meeting]:
        """
        Play both algorithms at once, one image after the other.

        Yields:
            Each image. A side which did not move is in it as the very
            same frame as in the one before.

        """
        playback = self.films[0].playback
        step = playback.speed / playback.frame_rate
        late = (
            ANTICIPATION * playback.speed
            if playback.camera == DIRECTOR else 0.0
        )
        meeting: Meeting | None = None

        for number, taken in enumerate(zip_longest(*self.films)):
            frames = taken if meeting is None else [
                frame or before
                for frame, before in zip(taken, meeting.frames, strict=True)
            ]

            clock = number * step - late
            first, second = (
                min(max(clock, 0.0), side.time) for side in self.sides
            )
            meeting = Meeting((frames[0], frames[1]), (first, second))

            yield meeting

    def runs(self) -> list[int]:
        """
        Count the images there are, nothing being drawn.

        Returns:
            How many frames in a row each one is shown for: a single one,
            a side turning or a camera moving until the very end.

        """
        return [1 for _ in self]


@dataclass(slots=True)
class Artist:
    """
    What draws the images of a duel on a sheet, once each.

    A side which did not move since the last image is not drawn again.
    ``draw`` is the hand it is lent to draw one of the two cubes.
    """

    board: Board
    sides: tuple[Contender, Contender]
    legends: tuple[Legend | None, Legend | None]
    draw: Callable[[Frame], bytes] = field(init=False)
    kept: list[tuple[Frame, bytes]] = field(init=False, default_factory=list)
    papers: list[Paper] = field(init=False, default_factory=list)

    @classmethod
    def of(
            cls,
            side: int,
            sides: tuple[Contender, Contender],
            legends: tuple[Legend | None, Legend | None],
    ) -> 'Artist':
        """
        Prepare to draw two square pictures and their captions.

        Args:
            side: The side of a picture, in pixels.
            sides: The two contenders.
            legends: What the colors of an overlay stand for on each side.

        Returns:
            The artist.

        """
        return cls(
            Board.square(side, sides, legend=legends[0] is not None),
            sides, legends,
        )

    def sheet(self, meeting: Meeting) -> Sheet:
        """
        Draw an image of the duel.

        Args:
            meeting: What each side is made of.

        Returns:
            The two pictures, and their captions.

        """
        sheet = Sheet(*self.board.size)
        side = self.board.height
        self.lay(sheet, meeting)
        # Read once, for the bands not to flicker with what they are under
        self.papers = self.papers or [
            Paper.around(pixels, (side, side)) for _, pixels in self.kept
        ]

        write_captions(sheet, self.board, side, map(
            Caption, self.sides, meeting.clocks, self.legends, self.papers,
        ))

        return sheet

    def lay(self, sheet: Sheet, meeting: Meeting) -> None:
        """
        Draw the two cubes on a sheet, with nothing under them.

        Args:
            sheet: The sheet.
            meeting: What each side is made of.

        """
        kept = [
            (frame, next(
                (pixels for before, pixels in self.kept if before is frame),
                None,
            ))
            for frame in meeting.frames
        ]
        self.kept = [
            (frame, pixels or self.draw(frame)) for frame, pixels in kept
        ]

        side = self.board.height

        for left, (_, pixels) in zip(self.board.lefts, self.kept, strict=True):
            sheet.lay(pixels, (side, side), left)


def legends_of(
        animations: Sequence[Animation],
) -> tuple[Legend | None, Legend | None]:
    """
    Tell what the colors of an overlay stand for on each side.

    Args:
        animations: The two animations.

    Returns:
        The two legends, whose bounds hold for the whole of the algorithm,
        or nothing twice without an overlay.

    """
    first, second = (
        animation.ahead.legend if animation.ahead else None
        for animation in animations
    )

    return first, second


class Duel:
    """
    Two algorithms solving the same case, played side by side.

    Each one is given the time ``ergonomics`` estimates for it, written
    as such under its cube, unless a ``move_duration`` is asked for: both
    then turn at that pace. Pauses and timestamps are left out, the times
    being the ones of the moves.

    ``render()``, ``animate()`` and ``view()`` take the options a cube
    takes, ``image_size`` being the side of each picture.
    """

    def __init__(
            self,
            cube: 'VCube',
            first: Iterable[Move | str] | Move | str,
            second: Iterable[Move | str] | Move | str,
            *,
            labels: tuple[str, str] | None = None,
            check: bool = True,
    ) -> None:
        """
        Oppose two algorithms.

        Args:
            cube: The cube both start from, left untouched.
            first: The algorithm shown on the left.
            second: The one shown on the right.
            labels: What each one is called. Its moves when left out.
            check: Whether both have to leave the cube in the same state,
                however it is then held.

        Raises:
            DuelError: When they do not.

        """
        self.cube = cube.copy()
        self.first, self.second = (
            parse_moves(moves).transform(unpause_moves, untime_moves)
            for moves in (first, second)
        )
        self.labels = labels or (str(self.first), str(self.second))

        ends = (cube.copy(), cube.copy())
        ends[0].rotate(self.first)
        ends[1].rotate(self.second)

        if check and not ends[0].is_equal(ends[1], strict=False):
            msg = (
                'The two algorithms do not leave the cube in the same '
                f'state: { self.first } / { self.second }'
            )
            raise DuelError(msg)

    def contenders(
            self,
            pace: float | None = None,
    ) -> tuple[Contender, Contender]:
        """
        Give each algorithm the time it takes.

        Args:
            pace: How long a quarter turn lasts on both sides, in seconds.
                Each one takes its estimated time when left out.

        Returns:
            Both of them, the left one first.

        """
        size = self.cube.size

        return (
            Contender.of(self.first, self.labels[0], size, pace),
            Contender.of(self.second, self.labels[1], size, pace),
        )

    def scale(self, overlay: Overlay) -> float:
        """
        Tell the scale both cubes are painted on.

        A color stands for the same value on the two of them, hence the
        legend under each one is the same.

        Args:
            overlay: What is painted.

        Returns:
            The highest value either algorithm leads to, zero for an
            overlay which paints nothing.

        """
        if not overlay.measure:
            return 0.0

        return max(
            Gauge(overlay, self.cube.size, moves).bound
            for moves in (self.first, self.second)
        )

    def moment(
            self,
            options: PictureOptions,
            presentation: Presentation,
    ) -> tuple[Artist, Meeting]:
        """
        Set up the moment the first of the two is done.

        Args:
            options: The options of the picture, of which the orientation
                is read.
            presentation: The picture they ask for.

        Returns:
            What draws it, without its hand yet, and what it is made of.

        """
        sides = self.contenders()
        done = min(side.time for side in sides)
        scale = self.scale(presentation.overlay)
        animations = [
            Film(
                self.cube.held(options), side.moves, presentation,
                Playback(duration=side.duration), scale,
            ).animation()
            for side in sides
        ]
        camera = presentation.camera(animations[0].geometry.radius)
        first, second = (
            (Moment(animation.advance(
                # Past any rounding, for the last move to have landed
                side.time + 1.0 if side.time == done else done,
            ), camera),)
            for animation, side in zip(animations, sides, strict=True)
        )

        return (
            Artist.of(presentation.image_size, sides, legends_of(animations)),
            Meeting((first, second), (done, done)),
        )

    def film(
            self,
            options: PlayOptions,
            presentation: Presentation,
    ) -> tuple[Artist, DuelFilm]:
        """
        Set up both algorithms playing at once.

        Args:
            options: The options of the animation, of which the pace and
                the orientation are read.
            presentation: The picture they ask for.

        Returns:
            What draws its images, without its hand yet, and all of them.

        """
        playback = Playback.from_options(options)
        cube = self.cube.held(options)
        sides = self.contenders(options.get('move_duration'))
        scale = self.scale(presentation.overlay)
        first, second = (
            Film(
                cube, side.moves, presentation,
                replace(playback, duration=side.duration), scale,
            )
            for side in sides
        )
        legends = legends_of([first.animation(), second.animation()])

        return (
            Artist.of(presentation.image_size, sides, legends),
            DuelFilm((first, second), sides),
        )

    def render(self, **options: Unpack[PictureOptions]) -> bytes:
        """
        Draw the moment the first of the two is done.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.render()``, described in
                ``cubing_algs.display.options.PictureOptions``.

        Returns:
            The bytes of a PNG image, twice as wide as a picture.

        """
        check_options(PictureOptions, options)

        presentation = Presentation.from_options(options)
        artist, meeting = self.moment(options, presentation)

        with film_studio(
                presentation.geometry(self.cube.size), presentation,
                paths=poster.IMAGE_PATHS,
        ) as artist.draw:
            sheet = artist.sheet(meeting)

        return encode_png(sheet.pixels, sheet.size)

    def animate(
            self,
            path: str | Path,
            **options: Unpack[AnimationOptions],
    ) -> list[Path]:
        """
        Write both algorithms playing at once.

        Requires the ``opengl`` extra.

        Args:
            path: Where the animation is written, its extension saying
                what it is, as for ``VCube.animate()``.
            options: The options of ``VCube.animate()``, described in
                ``cubing_algs.display.options.AnimationOptions``. With a
                ``speed``, the clocks still tell the time of a hand.

        Returns:
            The paths written to: the animation alone, or one per frame.

        """
        check_options(AnimationOptions, options)

        presentation = Presentation.from_options(options)
        playback = Playback.from_options(options)
        kind = animation_kind(path, playback)
        artist, film = self.film(options, presentation)
        runs = film.runs()

        with film_studio(
                presentation.geometry(self.cube.size), presentation,
        ) as artist.draw:
            return write_animation(
                kind, path,
                lambda: (bytes(artist.sheet(image).pixels) for image in film),
                artist.board.size, runs, playback=playback,
            )

    def show_3d(self, **options: Unpack[PictureOptions]) -> None:
        """
        Show the moment the first of the two is done in the terminal.

        What ``render()`` writes under each cube is text here.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.show_3d()``, described in
                ``cubing_algs.display.options.PictureOptions``.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.duel_terminal import show_duel

        check_options(PictureOptions, options)
        show_duel(self, options)

    def play_3d(self, **options: Unpack[PlayOptions]) -> None:
        """
        Play both algorithms at once in the terminal.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.play_3d()``, described in
                ``cubing_algs.display.options.PlayOptions``.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.duel_terminal import play_duel

        check_options(PlayOptions, options)
        play_duel(self, options)

    def to_html(
            self,
            path: str | Path | None = None,
            **options: Unpack[PageOptions],
    ) -> 'WebPage':
        """
        Put both algorithms playing at once in a web page.

        They share a clock and a camera, and stay side by side on a phone.

        Args:
            path: Where the page is written, nowhere when left out.
            options: The options of ``VCube.to_html()``, described in
                ``cubing_algs.display.options.PageOptions``.

        Returns:
            The page, which a notebook shows when it is the value of a cell.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.web import duel_page

        check_options(PageOptions, options)
        check_destination(path)

        return duel_page(self, options).written(path)

    def view(self, **options: Unpack[WindowOptions]) -> None:
        """
        Open a window on both algorithms, played at once.

        The mouse orbits the two cubes together, and Backspace plays the
        duel again. The keys turning a cube are left out: both sides are
        to end the same way.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.view()``, described in
                ``cubing_algs.display.options.WindowOptions``. Its
                ``window_size`` is the one of the whole window.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.duel_viewer import DuelViewer

        DuelViewer(self, options).run()

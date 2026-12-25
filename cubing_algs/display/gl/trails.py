"""
The way the stickers of a cube take through an algorithm.

Every move carries stickers along an arc, read from the very ``Turn`` an
animation plays; put end to end, the arcs of a sticker are the ribbon it
leaves behind. Only where each arc starts, what it turns around and how
far are worked out here: the shader of the ribbons walks along them.

The place of a sticker is followed on the grid of the cube, in whole
numbers, so that a ribbon coming back to where it left does so exactly.

Pure Python, no external dependency.
"""
import math
import struct
import warnings
from collections.abc import Iterable
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING
from typing import NamedTuple

from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.cycles import permutation_order
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.geometry import build_cube_geometry
from cubing_algs.display.gl.overlay import Tracker
from cubing_algs.display.gl.overlay import carried_facelets
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import cubie_facelets
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.turns import ROTATION_BUILDERS
from cubing_algs.display.gl.turns import build_turn
from cubing_algs.display.options import TRAIL_LIMIT
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.pause import unpause_moves
from cubing_algs.transform.timing import untime_moves

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.algorithm import Algorithm

# Layout of an arc in the buffer: the center of the piece, the way its
# side faces, then the axis, the angle, and the share of the algorithm it
# starts at and lasts, then its color.
ARC_FORMAT = '3f 3f 4f 3f/i'
ARC_ATTRIBUTES = ('in_center', 'in_facing', 'in_turn', 'in_color')
ARC_PACKING = struct.Struct('<13f')

# Threads of a ribbon, and segments each is made of along an arc.
THREADS = 3
THREAD_STEPS = 18

# Vertices of a thread: two at each end of a segment, the first and the
# last of all given twice for the next thread to follow in the same strip.
THREAD_VERTICES = 2 * (THREAD_STEPS + 1) + 2

# From how many arcs on the ribbons are told apart by fading most of them:
# all as bright, they would add up to the average of their colors. Those
# left bright are as many as this, in so many waves along the algorithm.
CROWDED = 1000
WAVES = 12


class Course(NamedTuple):
    """
    How far from the cube the ribbons run.

    The first thread stands ``inset`` halves of a piece over the center
    of its own, the next ones ``step`` further each. The whole of it then
    swells and shrinks once along the algorithm, so that two passages at
    the same place are told apart: by ``base``, plus ``sine`` and
    ``cosine`` times the ones of the share of the algorithm gone by.
    """

    inset: float
    step: float
    base: float
    sine: float
    cosine: float


# Alone, the ribbons go through the place of the cube; around one, they
# leave and land over its stickers.
FREE_COURSE = Course(0.90, 0.24, 1.0, 0.30, 0.0)
AROUND_COURSE = Course(1.12, 0.24, 1.15, 0.0, -0.15)


class Arc(NamedTuple):
    """
    What one move draws of the way of one sticker.

    ``facing`` is half a piece long, the way its side faces. ``start`` is
    the share of the algorithm gone by when the move starts, and ``span``
    the one it lasts.
    """

    center: Vec3
    facing: Vec3
    axis: int
    angle: float
    start: float
    span: float
    color: Color

    def pack(self) -> bytes:
        """
        Serialize the arc for a buffer.

        Returns:
            The arc, laid out as ``ARC_FORMAT`` describes it.

        """
        return ARC_PACKING.pack(
            *self.center, *self.facing, self.axis, self.angle,
            self.start, self.span, *self.color,
        )

    def point(self, share: float, thread: int, course: Course) -> Vec3:
        """
        Tell where a thread is, some way along the arc.

        The shader does the same: this is written for what has to be
        known of a ribbon without drawing it.

        Args:
            share: How far along the arc, from 0 to 1.
            thread: Which thread, from 0.
            course: How far from the cube the ribbon runs.

        Returns:
            The place, for a closed cube of the plain shape.

        """
        away = course.inset + course.step * thread
        turned = 2 * math.pi * (self.start + self.span * share)

        return ROTATION_BUILDERS[self.axis](
            self.angle * share,
        ).transform_point(self.center + self.facing.scaled(away)).scaled(
            course.base + course.sine * math.sin(turned)
            + course.cosine * math.cos(turned),
        )


@dataclass(frozen=True, slots=True, eq=False)
class Trails:
    """
    The ribbons a picture shows, and how far from the cube they run.

    ``strength`` is how much of them is left bright, for many of them to
    be told apart still. Compared by identity: they are uploaded once for
    as long as they are drawn.
    """

    arcs: tuple[Arc, ...]
    course: Course
    strength: float = 1.0

    def pack(self) -> bytes:
        """
        Serialize every arc.

        Returns:
            The arcs, one after the other.

        """
        return b''.join([arc.pack() for arc in self.arcs])


@lru_cache(maxsize=32)
def facelet_places(size: int) -> tuple[tuple[Vec3, Vec3], ...]:
    """
    Tell where every facelet of a cube is.

    Args:
        size: Size of the cube.

    Returns:
        For each place of the state string, the center of its piece and
        the way it faces, half a piece long.

    """
    places = {
        facelet: (cubie.center, basis.normal.scaled(1.0 / size))
        for cubie in build_cube_geometry(size).cubies
        for facelet, basis in zip(
            cubie_facelets(cubie, size), FACE_BASES, strict=True,
        )
        if facelet is not None
    }

    return tuple(places[facelet] for facelet in range(len(places)))


def played_moves(
        moves: Iterable[Move | str] | Move | str,
) -> 'Algorithm':
    """
    Keep the moves which turn something.

    Args:
        moves: The algorithm.

    Returns:
        The same one, without its pauses and its timestamps.

    """
    return parse_moves(moves).transform(unpause_moves, untime_moves)


def closing_repetitions(
        moves: Iterable[Move | str] | Move | str,
        size: int = DEFAULT_CUBE_SIZE,
) -> int:
    """
    Count how many times to play an algorithm for everything to be back.

    ``Algorithm.cycles`` counts the return to a solved cube however it is
    held, which a rotation or a slice may reach sooner: here every facelet
    is back at its very place, two of the same color told apart.

    Args:
        moves: The algorithm.
        size: Size of the cube.

    Returns:
        The number of times, one for an algorithm changing nothing.

    """
    tracker = Tracker(size)

    for move in played_moves(moves):
        tracker.play(move)

    return permutation_order(list(tracker.standing))


def trace(
        moves: Iterable[Move | str] | Move | str,
        colors: Sequence[Color | None],
        size: int = DEFAULT_CUBE_SIZE,
        course: Course = AROUND_COURSE,
) -> Trails:
    """
    Follow the stickers of a cube through an algorithm.

    Args:
        moves: The algorithm. Past ``TRAIL_LIMIT`` moves the rest is left
            out, and a warning says so.
        colors: The color each facelet leaves, by its place before the
            algorithm. The ones without any leave nothing.
        size: Size of the cube.
        course: How far from the cube the ribbons run.

    Returns:
        The ribbons.

    """
    played = played_moves(moves)

    if len(played) > TRAIL_LIMIT:
        warnings.warn(
            f'Trails cut: the first { TRAIL_LIMIT } moves are drawn, '
            f'out of { len(played) }',
            stacklevel=2,
        )
        played = played[:TRAIL_LIMIT]

    turns = [
        (move, turn) for move in played if (turn := build_turn(move, size))
    ]
    tracker = Tracker(size)
    places = facelet_places(size)
    arcs: list[Arc] = []

    for number, (move, turn) in enumerate(turns):
        standing = tracker.standing
        tracker.play(move)

        for place in carried_facelets(turn, size):
            color = colors[standing[place]]

            if color is not None:
                arcs.append(Arc(
                    *places[place], turn.axis, turn.angle,
                    number / len(turns), 1.0 / len(turns), color,
                ))

    return Trails(
        tuple(arcs), course, min(CROWDED / max(len(arcs), 1), 1.0),
    )


def trace_closed(
        moves: Iterable[Move | str] | Move | str,
        colors: Sequence[Color | None],
        size: int = DEFAULT_CUBE_SIZE,
) -> Trails:
    """
    Repeat an algorithm until every sticker is back, and follow them.

    Args:
        moves: The algorithm. It is repeated a whole number of times,
            fewer than it takes past ``TRAIL_LIMIT`` moves: a warning then
            says so, the ribbons being left open.
        colors: The color each facelet leaves, by its place before the
            algorithm.
        size: Size of the cube.

    Returns:
        The ribbons, to be drawn without the cube.

    """
    played = played_moves(moves)
    needed = closing_repetitions(played, size)
    times = min(needed, max(TRAIL_LIMIT // max(len(played), 1), 1))

    if times < needed:
        warnings.warn(
            f'Fingerprint cut: the algorithm is repeated { times } times, '
            f'where its curves close after { needed }',
            stacklevel=2,
        )

    return trace(played * times, colors, size, FREE_COURSE)

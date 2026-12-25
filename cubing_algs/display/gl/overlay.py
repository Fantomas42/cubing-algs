"""
What an algorithm did to every facelet, as colors painted on a cube.

A ``Gauge`` follows an algorithm move after move and holds one value per
facelet, which an ``Overlay`` says the measure of and the ramp to paint
it with. The analyses are the ones of the library: the distances of
``impacts``, the cycles of ``integrity`` and the weights of
``ergonomics``. What is worked out here is which facelets a move carries,
read from the very turn an animation plays.

A rotation of the whole cube carries every piece and tells none of them
apart: it counts for nothing, so that a cube reads the same whatever it
was turned to for being looked at.

Pure Python, no external dependency.
"""
from collections.abc import Iterable
from collections.abc import Sequence
from copy import copy
from dataclasses import dataclass
from functools import lru_cache
from typing import Self

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.display.gl.geometry import build_cube_geometry
from cubing_algs.display.gl.scene import CHANNEL_MAXIMUM
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import build_color
from cubing_algs.display.gl.scene import cubie_facelets
from cubing_algs.display.gl.turns import Turn
from cubing_algs.display.gl.turns import build_turn
from cubing_algs.display.options import CYCLES
from cubing_algs.display.options import ERGONOMICS
from cubing_algs.display.options import IMPACT
from cubing_algs.display.options import OVERLAYS
from cubing_algs.display.options import Overlay
from cubing_algs.display.options import resolve_option
from cubing_algs.ergonomics import get_move_ergonomic_weight
from cubing_algs.impacts import compute_manhattan_distance
from cubing_algs.integrity import find_permutation_cycles
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.solved_state import get_unique_facelets
from cubing_algs.transform.pause import unpause_moves
from cubing_algs.transform.timing import untime_moves
from cubing_algs.vcube import VCube

# Where the curve of a screen leaves its straight foot, and its terms.
SCREEN_FOOT = 0.0031308
LIGHT_FOOT = 0.04045

# The one size whose facelets have a distance from one to another.
MEASURED_SIZE = 3


def to_light(channel: float) -> float:
    """
    Tell the light a channel of a screen stands for.

    Args:
        channel: The channel, from 0 to 1.

    Returns:
        The light, from 0 to 1.

    """
    if channel <= LIGHT_FOOT:
        return channel / 12.92

    return float(((channel + 0.055) / 1.055) ** 2.4)


def to_channel(light: float) -> float:
    """
    Tell the channel of a screen giving some light.

    Args:
        light: The light, from 0 to 1.

    Returns:
        The channel, from 0 to 1.

    """
    if light <= SCREEN_FOOT:
        return light * 12.92

    return float(1.055 * light ** (1 / 2.4) - 0.055)


@lru_cache(maxsize=1024)
def ramp_color(ramp: tuple[str, ...], share: float) -> Color:
    """
    Pick a color of a ramp, mixed as light between two of its stops.

    Args:
        ramp: The colors, evenly apart, as ``#rrggbb``.
        share: Where to pick it, 0 being the first one and 1 the last.

    Returns:
        The color.

    """
    place = min(max(share, 0.0), 1.0) * (len(ramp) - 1)
    first = min(int(place), len(ramp) - 2)
    part = place - first

    if part in {0.0, 1.0}:
        return build_color(ramp[first + int(part)])

    red, green, blue = (
        to_channel(to_light(low) + (to_light(high) - to_light(low)) * part)
        for low, high in zip(
            build_color(ramp[first]), build_color(ramp[first + 1]),
            strict=True,
        )
    )

    return (red, green, blue)


@dataclass(frozen=True, slots=True)
class Legend:
    """
    What the colors of an overlay stand for.

    ``low`` is painted in the first color of ``ramp`` and ``high`` in the
    last one, both being zero when there is nothing to show. ``unit`` is
    empty for a measure counting nothing.
    """

    title: str
    unit: str
    low: float
    high: float
    ramp: tuple[str, ...]

    def color(self, value: float) -> str:
        """
        Tell the color a value is painted in.

        Args:
            value: The value.

        Returns:
            The color, as ``#rrggbb``.

        """
        share = value / self.high if self.high else 0.0

        return '#' + ''.join(
            f'{ round(channel * CHANNEL_MAXIMUM):02x}'
            for channel in ramp_color(self.ramp, share)
        )


@lru_cache(maxsize=32)
def facelet_cubies(size: int) -> tuple[int, ...]:
    """
    Tell which piece every facelet of a cube is on.

    Args:
        size: Size of the cube.

    Returns:
        The place of the piece in the ones of the geometry, by facelet.

    """
    places = {
        facelet: number
        for number, cubie in enumerate(build_cube_geometry(size).cubies)
        for facelet in cubie_facelets(cubie, size)
        if facelet is not None
    }

    return tuple(places[facelet] for facelet in range(len(places)))


@lru_cache(maxsize=256)
def carried_facelets(turn: Turn, size: int) -> tuple[int, ...]:
    """
    List the facelets a turn takes along.

    Args:
        turn: The turn.
        size: Size of the cube.

    Returns:
        Their places before the turn, in the state string.

    """
    cubies = build_cube_geometry(size).cubies

    return tuple(
        facelet
        for facelet, number in enumerate(facelet_cubies(size))
        if turn.carries(cubies[number])
    )


class Tracker:
    """
    Where every facelet of a cube has gone, each one told from the others.

    ``standing`` gives, for each place of the state string, the facelet
    there, named by the place it started from. ``whole`` does the same
    for a cube only turned as a whole, hence says where a place would be
    were the cube held as it was.
    """

    def __init__(self, size: int) -> None:
        """
        Name the facelets of a cube.

        Args:
            size: Size of the cube.

        """
        self.size = size
        self.names = {
            name: place for place, name in enumerate(get_unique_facelets(size))
        }
        self.standing: Sequence[int] = range(len(self.names))
        self.whole: Sequence[int] = self.standing
        self.cube = VCube(get_unique_facelets(size), size=size, check=False)
        self.frame = self.cube.copy()

    def copy(self) -> Self:
        """
        Go on from the same place, apart.

        Returns:
            Another tracker of the same cube.

        """
        tracker = copy(self)
        tracker.cube = self.cube.copy()
        tracker.frame = self.frame.copy()

        return tracker

    def play(self, move: Move) -> tuple[int, ...]:
        """
        Follow a move.

        Args:
            move: The move, a pause doing nothing.

        Returns:
            The facelets it carried, by name. None for a rotation, which
            carries them all alike.

        """
        turn = build_turn(move, self.size)

        if turn is None:
            return ()

        carried: tuple[int, ...] = ()

        if move.is_rotation_move:
            self.whole = self.follow(self.frame, move)
        else:
            carried = tuple([
                self.standing[place]
                for place in carried_facelets(turn, self.size)
            ])

        self.standing = self.follow(self.cube, move)

        return carried

    def follow(self, cube: VCube, move: Move) -> list[int]:
        """
        Turn one of the two cubes, and read it.

        Args:
            cube: The cube.
            move: The move to play on it.

        Returns:
            The facelet at each of its places, by name.

        """
        return [
            self.names[name] for name in cube.rotate(move, history=False)
        ]


class Gauge:
    """
    One value per facelet, measured along an algorithm.

    The values go with the facelets. ``bound`` is the highest one the
    whole of the algorithm leads to, the part still to be played
    included, which ``foresee()`` reads: the scale of an animation is
    known, and still, from its first image. It never goes under
    ``floor``, for two gauges to be read on the same scale.
    """

    def __init__(
            self,
            overlay: Overlay,
            size: int = DEFAULT_CUBE_SIZE,
            moves: Iterable[Move | str] | Move | str = '',
    ) -> None:
        """
        Measure what some moves did to a cube.

        Args:
            overlay: What to measure, and how to paint it.
            size: Size of the cube.
            moves: The moves already played.

        """
        self.overlay = overlay
        self.tracker = Tracker(size)
        self.tally: list[float] = [0.0] * len(self.tracker.names)
        self.numbers: dict[int, int] = {}
        self.floor = 0.0
        self.bound = 0.0

        played = parse_moves(moves).transform(unpause_moves, untime_moves)
        self.foresee(played)

        for move in played:
            self.play(move)

    def copy(self) -> Self:
        """
        Go on from the same place, apart.

        Returns:
            Another gauge, whose values are the same so far.

        """
        gauge = copy(self)
        gauge.tracker = self.tracker.copy()
        gauge.tally = list(self.tally)

        return gauge

    def foresee(self, moves: Iterable[Move]) -> None:
        """
        Set the scale by what is still to be played.

        Args:
            moves: The moves to come, none of which is played.

        """
        ahead = self.copy()

        for move in moves:
            ahead.play(move)

        if self.overlay.measure == CYCLES:
            self.numbers = ahead.numbers = ahead.number_cycles()

        self.bound = max(self.floor, *ahead.values())

    def play(self, move: Move) -> None:
        """
        Measure one more move.

        Args:
            move: The move.

        """
        added = 1.0

        if self.overlay.measure == ERGONOMICS:
            added -= get_move_ergonomic_weight(move)

        for facelet in self.tracker.play(move):
            self.tally[facelet] += added

    def number_cycles(self) -> dict[int, int]:
        """
        Tell apart the cycles of pieces the moves so far add up to.

        Returns:
            The number of the cycle of each piece in one, from 1. A piece
            back at its place but turned there is a cycle of its own.

        """
        tracker = self.tracker
        pieces = facelet_cubies(tracker.size)
        reached = list(range(max(pieces) + 1))
        moved = set()

        for name, place in zip(tracker.standing, tracker.whole, strict=True):
            reached[pieces[name]] = pieces[place]

            if name != place:
                moved.add(pieces[name])

        cycles = find_permutation_cycles(reached)
        cycles += [
            [piece] for piece in sorted(moved) if reached[piece] == piece
        ]

        return {
            piece: number
            for number, cycle in enumerate(cycles, 1)
            for piece in cycle
        }

    def values(self) -> list[float]:
        """
        Read the value of every facelet.

        Returns:
            The values, by the place each facelet started from.

        """
        measure, tracker = self.overlay.measure, self.tracker

        if measure == CYCLES:
            # Told as soon as a piece leaves, and not once all are back
            return [
                float(self.numbers.get(piece, 0)) if count else 0.0
                for piece, count in zip(
                    facelet_cubies(tracker.size), self.tally, strict=True,
                )
            ]

        if measure != IMPACT:
            return self.tally

        values = [0.0] * len(self.tally)

        for name, place in zip(tracker.standing, tracker.whole, strict=True):
            if name != place:
                values[name] = (
                    float(compute_manhattan_distance(
                        name, place, tracker.cube,
                    ))
                    if tracker.size == MEASURED_SIZE else 1.0
                )

        return values

    def reading(self) -> list[float]:
        """
        Read the values where the facelets now are.

        Returns:
            The value of each place of the state string.

        """
        values = self.values()

        return [values[name] for name in self.tracker.standing]

    def paint(self, standing: Sequence[int] | None = None) -> list[Color]:
        """
        Give the color of every place of a cube.

        Args:
            standing: The facelet at each place, by the place it started
                from. Where the moves played have taken them when left
                out.

        Returns:
            The colors, in the order of the state string.

        """
        ramp, bound = self.overlay.ramp, self.bound
        colors = [
            ramp_color(ramp, value / bound if bound else 0.0)
            for value in self.values()
        ]

        return [
            colors[name] for name in standing or self.tracker.standing
        ]

    @property
    def legend(self) -> Legend:
        """
        Tell what the colors stand for.

        Returns:
            The ramp and its bounds.

        """
        overlay = self.overlay
        counted = (
            overlay.measure != IMPACT or self.tracker.size == MEASURED_SIZE
        )

        return Legend(
            title=overlay.title or overlay.name,
            unit=overlay.unit if counted else '',
            low=0.0,
            high=self.bound,
            ramp=overlay.ramp,
        )


def read_history(cube: VCube) -> Algorithm:
    """
    Read what was played on a cube.

    Args:
        cube: The cube.

    Returns:
        The moves of its history.

    """
    return parse_moves(' '.join(cube.history))


def legend(
        moves: Iterable[Move | str] | Move | str,
        overlay: str | Overlay,
        size: int = DEFAULT_CUBE_SIZE,
) -> Legend:
    """
    Tell what the colors of an overlay stand for, on an algorithm.

    The very scale of the image and of the animation of that algorithm,
    for whoever writes it next to them. No image is made and no GPU is
    needed.

    Args:
        moves: The algorithm, or the history of a cube.
        overlay: The overlay, by name or by value.
        size: Size of the cube.

    Returns:
        The title, the unit, the ramp and its bounds.

    Raises:
        ValueError: When the overlay paints nothing.

    """
    resolved = resolve_option('overlay', overlay)

    if not isinstance(resolved, Overlay) or not resolved.measure:
        painting = ', '.join(name for name in OVERLAYS if name != 'none')
        msg = f'An overlay which paints nothing has no legend: { painting } do'
        raise ValueError(msg)

    return Gauge(resolved, size, moves).legend

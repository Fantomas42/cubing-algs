"""
What a move turns: which layers, around which axis, and how far.

Which cubies a move takes along is read from the move itself, no new
table: ``Move.layers`` covers every notation there is, from ``R`` to
``3-4Rw``, and the two cases it cannot tell apart on its own, the
slices and the rotations, are named here.

An animation plays these turns, an overlay counts them and a trail
follows them.

Pure Python, no external dependency.
"""
from dataclasses import dataclass

from cubing_algs.constants import INNER_MOVES
from cubing_algs.display.gl.constants import HALF_TURN_FACTOR
from cubing_algs.display.gl.constants import MOVE_TURNS
from cubing_algs.display.gl.constants import QUARTER_TURN
from cubing_algs.display.gl.geometry import Cubie
from cubing_algs.display.gl.transforms import Mat4
from cubing_algs.move import Move

# The three rotation matrices, indexed by the axis they turn around.
ROTATION_BUILDERS = (Mat4.rotation_x, Mat4.rotation_y, Mat4.rotation_z)

# Faces lying at the far end of their axis: their layers are counted
# from there down, the other three straight up from the origin.
FAR_FACES = frozenset({'R', 'U', 'F'})

# The middle slices, which turn a single layer whatever the notation
# says. Move.is_inner_move also answers True for a layered move such as
# ``2R``, so the base move is what has to be looked at here.
SLICE_MOVES = frozenset(INNER_MOVES)


@dataclass(frozen=True, slots=True)
class Turn:
    """
    The rotation one move applies, and the cubies it takes along.

    The angle is the whole turn, signed: a quarter turn one way or the
    other, or a half turn. Where the move stands at a given moment is
    a matter of progress, not of state.
    """

    axis: int
    angle: float
    coordinates: frozenset[int]

    def carries(self, cubie: Cubie) -> bool:
        """
        Tell whether a cubie turns along with the move.

        Args:
            cubie: The cubie to look at.

        Returns:
            True when the cubie belongs to a layer the move turns.

        """
        return cubie[self.axis] in self.coordinates

    def duration(self, base: float) -> float:
        """
        Tell how long the turn should be given to happen.

        A half turn covers twice the angle of a quarter one, so the same
        beat makes it go twice as fast. It gets a longer one instead,
        read on the angle rather than on the notation: ``M2`` and ``z2``
        are half turns as much as ``R2`` is.

        Args:
            base: How long a quarter turn lasts, in seconds.

        Returns:
            How long this turn lasts, in seconds.

        """
        if abs(self.angle) > QUARTER_TURN:
            return base * HALF_TURN_FACTOR

        return base

    def matrix(self, progress: float) -> Mat4:
        """
        Build the rotation the turn has reached.

        Args:
            progress: How far the turn has gone, from 0 to 1.

        Returns:
            The rotation matrix, to be applied before the model matrix
            of an instance: the cubie turns around the center of the
            cube, not around itself.

        """
        return ROTATION_BUILDERS[self.axis](self.angle * progress)

    @property
    def quarters(self) -> int:
        """
        Count the quarter turns of the move, the way its axis goes.

        Returns:
            Their number, from 1 to 3, a turn the other way being three
            of them.

        """
        return round(self.angle / QUARTER_TURN) % 4


def turn_coordinates(move: Move, size: int) -> frozenset[int]:
    """
    Pick the layers of the grid a move takes along.

    Args:
        move: The move to animate.
        size: Size of the cube.

    Returns:
        The indices, along the axis of the move, of the layers it turns.

    """
    if move.is_rotation_move:
        return frozenset(range(size))

    if move.base_move in SLICE_MOVES:
        return frozenset({size // 2})

    if move.base_move in FAR_FACES:
        return frozenset(size - 1 - layer for layer in move.layers)

    return frozenset(move.layers)


def build_turn(move: Move, size: int) -> Turn | None:
    """
    Read the rotation a move applies to a cube of a given size.

    Args:
        move: The move to animate.
        size: Size of the cube.

    Returns:
        The turn of the move, or None when it turns nothing at all, as
        a pause does.

    """
    quarters = move.quarter_turns
    if not quarters:
        return None

    axis, direction = MOVE_TURNS[move.base_move]

    return Turn(
        axis=axis,
        angle=direction * quarters * QUARTER_TURN,
        coordinates=turn_coordinates(move, size),
    )

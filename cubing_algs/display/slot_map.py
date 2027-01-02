"""
What an algorithm opens in the first two layers, move after move.

The algorithm is played on the case it solves. After each move, a slot is
open when its corner or its edge is away, and the cross when one of its
edges is.
"""
from functools import cache
from itertools import pairwise
from typing import Final
from typing import NamedTuple

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import CORNER_FACELET_MAP
from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.constants import EDGE_FACELET_MAP
from cubing_algs.exceptions import NotSupportedCubeSizeError
from cubing_algs.extensions import rotate
from cubing_algs.transform.invert import invert_moves
from cubing_algs.transform.pause import unpause_moves
from cubing_algs.transform.timing import untime_moves
from cubing_algs.vcube import VCube

CROSS: Final[str] = 'cross'

# The pieces of each place, by their facelets.
PLACES: Final[dict[str, tuple[tuple[int, ...], ...]]] = {
    'FR': (tuple(CORNER_FACELET_MAP[4]), tuple(EDGE_FACELET_MAP[8])),
    'FL': (tuple(CORNER_FACELET_MAP[5]), tuple(EDGE_FACELET_MAP[9])),
    'BL': (tuple(CORNER_FACELET_MAP[6]), tuple(EDGE_FACELET_MAP[10])),
    'BR': (tuple(CORNER_FACELET_MAP[7]), tuple(EDGE_FACELET_MAP[11])),
    CROSS: tuple(tuple(edge) for edge in EDGE_FACELET_MAP[4:8]),
}

# Every way to hold a cube, the first one leaving it as it is.
HOLDS: Final[tuple[str, ...]] = tuple(
    f'{ tilt } { turn }'.strip()
    for tilt in ('', 'x', 'x2', "x'", 'z', "z'")
    for turn in ('', 'y', 'y2', "y'")
)

# A wide move turns the cube as much as its layers: `r` is also `L x`. The
# cube is taken as held the same way all along, unless it leaves that many
# pieces away: a `d` never undone is a rotation, `r U r'` has none.
HOLD_COST: Final[int] = 12

OPEN_MARK: Final[str] = '■'
CUT_MARK: Final[str] = '│'


class SlotMap(NamedTuple):
    """
    The places open before an algorithm, and after each of its moves.

    They are named as the cube is held before the first move: the
    rotations change none of them.
    """

    before: frozenset[str]
    steps: tuple[frozenset[str], ...]

    @property
    def cuts(self) -> list[int]:
        """
        The places of the moves starting over from whole layers.

        The first two layers were open, are whole again, and will be open
        once more: two algorithms are played one after the other.
        """
        states = (self.before, *self.steps)
        last = max(
            (place for place, state in enumerate(states) if state), default=0,
        )

        return [
            place
            for place, (old, new) in enumerate(pairwise(states), start=1)
            if old and not new and place < last
        ]

    @property
    def is_readable(self) -> bool:
        """Whether the cross is there to begin with, and something opens."""
        return CROSS not in self.before and any(self.steps)


@cache
def solved_state() -> str:
    """
    Get the facelets of a solved cube.

    Returns:
        The state of a new cube.

    """
    return VCube().state


def turn_state(state: str, moves: str) -> str:
    """
    Play moves on the facelets of a cube.

    Args:
        state: The facelets.
        moves: The moves, maybe none.

    Returns:
        The facelets after them.

    """
    moves = moves.strip()

    return (
        rotate.rotate_moves(state, moves, DEFAULT_CUBE_SIZE) if moves
        else state
    )


def find_away(state: str) -> frozenset[tuple[int, ...]]:
    """
    Find the pieces of the first two layers that are not home.

    Args:
        state: The facelets of the cube.

    Returns:
        The places they left.

    """
    solved = solved_state()

    return frozenset(
        piece
        for pieces in PLACES.values()
        for piece in pieces
        if any(state[facelet] != solved[facelet] for facelet in piece)
    )


def view_holds(state: str, back: str) -> list[frozenset[tuple[int, ...]]]:
    """
    Find the pieces away for every way to hold the cube.

    Args:
        state: The facelets of the cube.
        back: The rotations undoing those of the algorithm.

    Returns:
        The pieces away, in the order of ``HOLDS``.

    """
    return [
        find_away(turn_state(state, f'{ back } { hold }')) for hold in HOLDS
    ]


def follow_hold(
        views: list[list[frozenset[tuple[int, ...]]]],
) -> list[frozenset[tuple[int, ...]]]:
    """
    Choose how the cube is held after each move.

    The cheapest way counts the pieces away after every move, and
    ``HOLD_COST`` each time the hold changes.

    Args:
        views: The pieces away after each move, for every hold.

    Returns:
        The pieces away after each move, for the holds chosen.

    """
    holds = range(len(HOLDS))
    # Before the first move, the cube is held the first way
    costs = [0 if hold == 0 else HOLD_COST for hold in holds]
    origins = []

    for view in views:
        cheapest = min(holds, key=costs.__getitem__)
        origin = [
            hold if costs[hold] <= costs[cheapest] + HOLD_COST else cheapest
            for hold in holds
        ]
        costs = [
            min(costs[hold], costs[cheapest] + HOLD_COST) + len(view[hold])
            for hold in holds
        ]
        origins.append(origin)

    hold = min(holds, key=costs.__getitem__)
    chosen = []
    for view, origin in zip(reversed(views), reversed(origins), strict=True):
        chosen.append(view[hold])
        hold = origin[hold]

    return chosen[::-1]


def name_places(away: frozenset[tuple[int, ...]]) -> frozenset[str]:
    """
    Name the places some pieces are away from.

    Args:
        away: The pieces.

    Returns:
        The slots, and the cross.

    """
    return frozenset(
        name for name, pieces in PLACES.items() if away.intersection(pieces)
    )


def compute_slot_map(algorithm: Algorithm) -> SlotMap:
    """
    Tell which slots an algorithm opens, and when it closes them.

    Args:
        algorithm: The algorithm.

    Returns:
        The places open, a pause changing nothing.

    Raises:
        NotSupportedCubeSizeError: If the algorithm needs more than a
            3x3x3 cube.

    """
    if algorithm.min_cube_size > DEFAULT_CUBE_SIZE:
        msg = (
            'The slots are only followed on a 3x3x3 cube, this algorithm '
            f'needs a size of { algorithm.min_cube_size }'
        )
        raise NotSupportedCubeSizeError(msg)

    undo = algorithm.transform(unpause_moves, untime_moves, invert_moves)
    # The cube is held as the algorithm wants it: when it ends turned, by a
    # rotation or a wide move, it is its colors that are chosen, for the
    # first two layers to be as whole as they can before the first move
    state, away = min(
        (
            (start, find_away(start))
            for hold in HOLDS
            for start in [turn_state(solved_state(), f'{ hold } { undo }')]
        ),
        key=lambda found: len(found[1]),
    )

    before = name_places(away)
    back = ''
    views = []
    for move in algorithm:
        if not move.is_pause:
            played = move.untimed
            state = turn_state(state, str(played))
            if played.is_rotation_move:
                back = f'{ played.inverted } { back }'.strip()
        views.append(view_holds(state, back))

    return SlotMap(before, tuple(map(name_places, follow_hold(views))))


def draw_slot_map(algorithm: Algorithm) -> list[str]:
    """
    Draw the places an algorithm opens, under its moves.

    Args:
        algorithm: The algorithm.

    Returns:
        A line for the moves, then one per place ever open. Nothing when
        the map would tell nothing: another cube than a 3x3x3, a cross
        that is not there to begin with, or layers that stay whole.

    """
    if algorithm.min_cube_size > DEFAULT_CUBE_SIZE:
        return []

    slot_map = compute_slot_map(algorithm)
    if not slot_map.is_readable:
        return []

    moves = [str(move.untimed) for move in algorithm]
    cuts = slot_map.cuts
    margin = max(map(len, PLACES))

    def draw_line(name: str, cells: list[str]) -> str:
        line = f'{ name:<{ margin }} '
        for place, (cell, move) in enumerate(zip(cells, moves, strict=True)):
            if place in cuts:
                line += f' { CUT_MARK }'
            line += f' { cell:<{ len(move) }}'
        return line.rstrip()

    return [
        draw_line('', moves),
        *(
            draw_line(name, [
                OPEN_MARK if name in step else '' for step in slot_map.steps
            ])
            for name in PLACES
            if any(name in step for step in slot_map.steps)
        ),
    ]

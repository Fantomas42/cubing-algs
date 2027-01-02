"""
The questions the syntax highlighting answers, beside the role of a move.

Each lens gives one ``Mark`` per move, pauses included, without any color:
what it does to the first two layers, which hand plays it, which part of a
commutator or of a conjugate it is.
"""
from enum import StrEnum
from typing import Final
from typing import NamedTuple

from cubing_algs.algorithm import Algorithm
from cubing_algs.display.slot_map import compute_slot_map
from cubing_algs.ergonomics import DEFAULT_MOVE_PROPERTIES
from cubing_algs.ergonomics import MOVE_DATA
from cubing_algs.ergonomics import HandDominance
from cubing_algs.ergonomics import find_regrips
from cubing_algs.ergonomics import get_move_key
from cubing_algs.structure import detect_structures
from cubing_algs.transform.pause import unpause_moves
from cubing_algs.transform.timing import untime_moves


class Lens(StrEnum):
    """What the colors of an algorithm tell."""

    ROLE = 'role'
    EFFECT = 'effect'
    HANDS = 'hands'
    STRUCTURE = 'structure'


class Role(StrEnum):
    """What a move is there for, by the name a legend gives it."""

    PLAIN = ''

    TRIGGER = 'Trigger'
    MERGE = 'Merging moves'
    PRE_AUF = 'Pre-AUF'
    POST_AUF = 'Post-AUF'
    ROTATION_X = 'Rotation x'
    ROTATION_Y = 'Rotation y'
    ROTATION_Z = 'Rotation z'
    SLICE = 'Slice move'
    WIDE = 'Wide move'
    PAUSE = 'Pause'

    OPEN_1 = '1 place open'
    OPEN_2 = '2 places open'
    OPEN_3 = '3 places open'
    OPEN_4 = '4 places open'
    OPEN_5 = '5 places open'

    RIGHT = 'Right hand'
    RIGHT_REGRIP = 'Right hand, regrip'
    LEFT = 'Left hand'
    LEFT_REGRIP = 'Left hand, regrip'
    EITHER = 'Either hand'
    EITHER_REGRIP = 'Either hand, regrip'

    SETUP = 'Setup'
    SETUP_UNDONE = 'Setup undone'
    ACTION = 'Action'
    PART_A = 'Part A'
    PART_A_UNDONE = 'Part A undone'
    PART_B = 'Part B'
    PART_B_UNDONE = 'Part B undone'


# By the number of places open, a slot or the cross.
OPEN_ROLES: Final[tuple[Role, ...]] = (
    Role.PLAIN,
    Role.OPEN_1,
    Role.OPEN_2,
    Role.OPEN_3,
    Role.OPEN_4,
    Role.OPEN_5,
)

# A hand, then the same after a regrip.
HAND_ROLES: Final[dict[HandDominance, tuple[Role, Role]]] = {
    HandDominance.RIGHT: (Role.RIGHT, Role.RIGHT_REGRIP),
    HandDominance.LEFT: (Role.LEFT, Role.LEFT_REGRIP),
    HandDominance.AMBIDEXTROUS: (Role.EITHER, Role.EITHER_REGRIP),
}


class Mark(NamedTuple):
    """What is told of a move; equal ones in a row are written together."""

    role: Role = Role.PLAIN
    # Name of the trigger, empty for the other roles
    trigger: str = ''
    # Tells apart two neighbors that are not of the same piece
    rank: int = 0


def mark_effect(algorithm: Algorithm) -> list[Mark]:
    """
    Tell how many places are open in the first two layers.

    A move opening a place or closing it counts with those played while it
    is open. The rank is the number of times the layers were whole again.

    Args:
        algorithm: The algorithm.

    Returns:
        One mark per move.

    """
    slot_map = compute_slot_map(algorithm)
    cuts = slot_map.cuts
    marks = []
    before = slot_map.before

    for place, after in enumerate(slot_map.steps):
        marks.append(Mark(
            OPEN_ROLES[max(len(before), len(after))],
            rank=sum(cut <= place for cut in cuts),
        ))
        before = after

    return marks


def mark_hands(algorithm: Algorithm) -> list[Mark]:
    """
    Tell which hand plays each move, and where the hands move.

    Args:
        algorithm: The algorithm.

    Returns:
        One mark per move.

    """
    regrips = set(find_regrips(algorithm))

    return [
        Mark(Role.PAUSE) if move.is_pause else Mark(
            HAND_ROLES[
                MOVE_DATA.get(get_move_key(move), DEFAULT_MOVE_PROPERTIES).hand
            ][place in regrips],
        )
        for place, move in enumerate(algorithm)
    ]


def split_structures(algorithm: Algorithm) -> list[Role]:
    """
    Tell the part each move has in the commutators and the conjugates.

    What a setup surrounds is split in its turn; the parts of a commutator
    are not.

    Args:
        algorithm: The algorithm, without pauses nor times.

    Returns:
        One role per move.

    """
    roles = [Role.PLAIN] * len(algorithm)

    for structure in detect_structures(algorithm):
        setup, action = len(structure.setup), len(structure.action)
        if structure.type == 'conjugate':
            parts = [
                *[Role.SETUP] * setup,
                *(
                    role or Role.ACTION
                    for role in split_structures(structure.action)
                ),
                *[Role.SETUP_UNDONE] * setup,
            ]
        else:
            parts = [
                *[Role.PART_A] * setup,
                *[Role.PART_B] * action,
                *[Role.PART_A_UNDONE] * setup,
                *[Role.PART_B_UNDONE] * action,
            ]

        roles[structure.start:structure.end] = parts

    return roles


def mark_structure(algorithm: Algorithm) -> list[Mark]:
    """
    Tell the part of each move in the commutators and the conjugates.

    Args:
        algorithm: The algorithm.

    Returns:
        One mark per move.

    """
    roles = iter(split_structures(
        algorithm.transform(unpause_moves, untime_moves),
    ))

    return [
        Mark(Role.PAUSE if move.is_pause else next(roles))
        for move in algorithm
    ]

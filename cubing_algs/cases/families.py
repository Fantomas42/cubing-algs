"""
Sort the algorithms of a case into families, by what they do to the pieces.

Two algorithms of a case are written differently, and may leave the pieces
the case does not look at in different places: two OLL both orient the last
layer, each permuting it its own way. They are of the same family when they
move every piece the same way, whatever the colors of the cube, the
rotations they are written with, the angle they are played from and the
turn of the last layer that ends them.

A PLL leaves nothing free: its algorithms would all be of one family. They
are told apart by the angle they are played from.
"""
import string
from collections import defaultdict
from collections.abc import Iterable
from functools import cache
from typing import Final
from typing import NamedTuple

from cubing_algs.algorithm import Algorithm
from cubing_algs.cases.case import Case
from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.invert import invert_moves
from cubing_algs.vcube import VCube

# For each position of a cube, the position its facelet comes from.
type Effect = tuple[int, ...]

FACE_SIZE: Final[int] = DEFAULT_CUBE_SIZE ** 2
FACELET_COUNT: Final[int] = 6 * FACE_SIZE

# One letter per facelet, to follow them all on a single cube.
LABELS: Final[str] = (string.ascii_letters + string.digits)[:FACELET_COUNT]

LAST_LAYER: Final[frozenset[int]] = frozenset(
    [*range(9), 9, 10, 11, 18, 19, 20, 36, 37, 38, 45, 46, 47],
)

FIRST_LAYERS: Final[frozenset[int]] = (
    frozenset(range(FACELET_COUNT)) - LAST_LAYER
)
FRONT_RIGHT_SLOT: Final[frozenset[int]] = frozenset([12, 15, 23, 26, 29])

# The stickers a case of each step solves, on a solved cube. The pair of an
# AF2L is taken out of the front right slot, which is left free.
STEP_STICKERS: Final[dict[str, frozenset[int]]] = {
    'F2L': FIRST_LAYERS,
    'AF2L': FIRST_LAYERS - FRONT_RIGHT_SLOT,
    'OLL': FIRST_LAYERS | set(range(FACE_SIZE)),
    'PLL': frozenset(range(FACELET_COUNT)),
}

# The steps solving every piece, sorted by angle.
STEPS_BY_ANGLE: Final[frozenset[str]] = frozenset({'PLL'})

LAST_LAYER_TURNS: Final[tuple[str, ...]] = ('', 'U', 'U2', "U'")
CUBE_TURNS: Final[tuple[str, ...]] = ('', 'y', 'y2', "y'")


class FamilyMember(NamedTuple):
    """
    An algorithm of a family.

    Attributes:
        algorithm: The algorithm, as the case writes it.
        angle: Moves to play first, for the algorithm to solve the cube
            its family is set up on: a turn of the cube, of the last
            layer, both, or nothing.
        score: Ergonomic score of the algorithm, higher is better.

    """

    algorithm: Algorithm
    angle: Algorithm
    score: float


class Family(NamedTuple):
    """
    Algorithms of a case moving every piece the same way.

    Attributes:
        key: The effect they share, the same for two families of two
            cases doing the same thing.
        setup: Moves bringing a solved cube to the case, which every
            member then solves entirely, last layer included.
        members: The algorithms, the most ergonomic first.

    """

    key: Effect
    setup: Algorithm
    members: list[FamilyMember]


class CaseFamilies(NamedTuple):
    """
    The algorithms of a case, sorted.

    Attributes:
        case: The case.
        families: Its families, the largest first.
        strays: The algorithms that do not solve what its main one does.

    """

    case: Case
    families: list[Family]
    strays: list[Algorithm]


def chain(first: Effect, second: Effect) -> Effect:
    """
    Compose two effects.

    Returns:
        The effect of the first followed by the second.

    """
    return tuple([first[position] for position in second])


def balance(algorithm: Algorithm) -> Algorithm:
    """
    End an algorithm with the rotation bringing the centers back.

    Returns:
        A new algorithm, leaving the cube held the way it was.

    """
    cube = VCube()
    cube.rotate(algorithm)

    return algorithm + parse_moves(cube.compute_orientation_moves('UF'))


def compute_effect(algorithm: Algorithm) -> Effect:
    """
    Follow every facelet through an algorithm.

    Returns:
        For each position, the one its facelet comes from.

    """
    cube = VCube(LABELS, check=False)
    cube.rotate(algorithm)

    return tuple(LABELS.index(label) for label in cube.state)


@cache
def turn_effects(turns: tuple[str, ...]) -> tuple[Effect, ...]:
    """
    Compute the effect of several turns, once.

    Returns:
        The effect of each turn, in their order.

    """
    return tuple(compute_effect(parse_moves(turn)) for turn in turns)


def normalize_ending(effect: Effect) -> Effect:
    """
    Forget the turn of the last layer that ends an effect.

    Returns:
        The same effect for the four turns that may end it.

    """
    return min(
        chain(effect, turn)
        for turn in turn_effects(LAST_LAYER_TURNS)
    )


def compute_angles(effect: Effect) -> dict[str, Effect]:
    """
    Compute what an algorithm does when played from every angle.

    Args:
        effect: The effect of the algorithm.

    Returns:
        The effect from each angle, whatever turn of the last layer ends
        it, by the moves to play first. The simplest angles come first.

    """
    cube_turns = turn_effects(CUBE_TURNS)
    angles = {}

    for index, cube_turn in enumerate(CUBE_TURNS):
        for turn, turned in zip(
                LAST_LAYER_TURNS,
                turn_effects(LAST_LAYER_TURNS),
                strict=True,
        ):
            played = chain(chain(cube_turns[index], turned), effect)
            angles[f'{ cube_turn } { turn }'.strip()] = normalize_ending(
                # The opposite turn puts the cube back as it was held
                chain(played, cube_turns[-index]),
            )

    return angles


def compute_pattern(effect: Effect, stickers: frozenset[int]) -> str:
    """
    Draw the cube an algorithm solves, as its step looks at it.

    Args:
        effect: The effect of the algorithm.
        stickers: The stickers the step looks at, on a solved cube.

    Returns:
        The face each sticker of the cube belongs to, as a digit, or a
        dash for those the step does not look at.

    """
    pattern = [''] * len(effect)

    for position, origin in enumerate(effect):
        pattern[origin] = (
            str(position // FACE_SIZE)
            if position in stickers
            else '-'
        )

    return ''.join(pattern)


def build_family(
        key: Effect,
        angles_by_algorithm: list[tuple[Algorithm, dict[str, Effect]]],
        pattern: str,
        stickers: frozenset[int],
) -> Family:
    """
    Set a family up on the cube its case is drawn on, and sort it.

    Args:
        key: The effect the algorithms share.
        angles_by_algorithm: The algorithms, and what each does from
            every angle it is allowed to be played from.
        pattern: What the main algorithm of the case solves.
        stickers: The stickers the step looks at.

    Returns:
        The family.

    """
    leader, angles = angles_by_algorithm[0]
    # A family only played from angles of its own shows the first of them
    shown = next(
        (
            angle for angle, effect in angles.items()
            if compute_pattern(effect, stickers) == pattern
        ),
        next(iter(angles)),
    )

    members = [
        FamilyMember(
            algorithm,
            parse_moves(next(
                angle for angle, effect in candidates.items()
                if effect == angles[shown]
            )),
            algorithm.ergonomics.ergonomic_score,
        )
        for algorithm, candidates in angles_by_algorithm
    ]
    members.sort(key=lambda member: (-member.score, len(member.algorithm)))

    return Family(
        key,
        balance(parse_moves(shown) + leader).transform(invert_moves),
        members,
    )


def sort_case(case: Case) -> CaseFamilies:
    """
    Sort the algorithms of a case into families.

    Args:
        case: A case of the F2L, AF2L, OLL or PLL of a 3x3x3.

    Returns:
        The families, and the algorithms that do not belong to the case.

    Raises:
        ValueError: If the step of the case cannot be sorted.

    """
    if case.step not in STEP_STICKERS or case.cube_size != DEFAULT_CUBE_SIZE:
        msg = (
            f'{ case.method }/{ case.step } cannot be sorted into families, '
            f'only the { ", ".join(STEP_STICKERS) } of a 3x3x3'
        )
        raise ValueError(msg)

    stickers = STEP_STICKERS[case.step]
    main = compute_angles(compute_effect(balance(case.main_algorithm)))['']
    pattern = compute_pattern(main, stickers)

    groups = defaultdict(list)
    strays = []

    for algorithm in case.algorithms:
        angles = compute_angles(compute_effect(balance(algorithm)))

        if all(
                compute_pattern(effect, stickers) != pattern
                for effect in angles.values()
        ):
            strays.append(algorithm)
            continue

        if case.step in STEPS_BY_ANGLE:
            angles = {'': angles['']}

        groups[min(angles.values())].append((algorithm, angles))

    families = [
        build_family(key, group, pattern, stickers)
        for key, group in groups.items()
    ]
    families.sort(
        key=lambda family: (-len(family.members), -family.members[0].score),
    )

    return CaseFamilies(case, families, strays)


def find_shared_families(
        sorted_cases: Iterable[CaseFamilies],
) -> list[list[Case]]:
    """
    Find the cases having a family in common.

    Args:
        sorted_cases: The cases of one collection, sorted.

    Returns:
        The cases of each family found in several of them.

    """
    cases = defaultdict(list)

    for case, families, _ in sorted_cases:
        for family in families:
            cases[family.key].append(case)

    return [found for found in cases.values() if len(found) > 1]

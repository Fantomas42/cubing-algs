"""Degrip transformations for converting rotation moves into face moves."""
from collections.abc import Callable
from functools import lru_cache
from functools import partial

from cubing_algs.algorithm import Algorithm
from cubing_algs.move import Move
from cubing_algs.transform.offset import PARSED_OFFSET_TABLES
from cubing_algs.transform.offset import ParsedTable
from cubing_algs.transform.offset import compose_offset_tables
from cubing_algs.transform.offset import offset_moves
from cubing_algs.transform.offset import rotate_move
from cubing_algs.transform.rotation import remove_ending_rotations

DEGRIP_X: dict[str, Callable[[Algorithm], Algorithm]] = {
    'x': partial(offset_moves, rotation='x'),
    'x2': partial(offset_moves, rotation='x', count=2),
    "x'": partial(offset_moves, rotation="x'"),
}

DEGRIP_Y: dict[str, Callable[[Algorithm], Algorithm]] = {
    'y': partial(offset_moves, rotation='y'),
    'y2': partial(offset_moves, rotation='y', count=2),
    "y'": partial(offset_moves, rotation="y'"),
}

DEGRIP_Z: dict[str, Callable[[Algorithm], Algorithm]] = {
    'z': partial(offset_moves, rotation='z'),
    'z2': partial(offset_moves, rotation='z', count=2),
    "z'": partial(offset_moves, rotation="z'"),
}


DEGRIP_FULL: dict[str, Callable[[Algorithm], Algorithm]] = {
    **DEGRIP_X,
    **DEGRIP_Y,
    **DEGRIP_Z,
}

PROBE_MOVES = Algorithm(
    Move(base)
    for base in sorted({
        base
        for table in PARSED_OFFSET_TABLES.values()
        for base in table
    })
)


@lru_cache(maxsize=64)
def grip_table(
        offset: Callable[[Algorithm], Algorithm],
) -> ParsedTable:
    """
    Read back the offset table that a grip function applies to each move.

    The function is run once on one move of every base it may rename,
    so that ``degrip`` can compose the tables of successive grips
    instead of rewriting the rest of the algorithm at each grip.

    Args:
        offset: A grip function of a degrip config, such as
            ``DEGRIP_X['x']``.

    Returns:
        The parsed table of the bases the function renames or turns.

    """
    table: ParsedTable = {}

    for probe, moved in zip(PROBE_MOVES, offset(PROBE_MOVES), strict=True):
        entry = (moved.base_move, moved.is_counter_clockwise)
        if entry != (probe.base_move, False):
            table[probe.base_move] = entry

    return table


def has_grip(
        old_moves: Algorithm,
        config: dict[str, Callable[[Algorithm], Algorithm]],
) -> tuple[bool, Algorithm, Algorithm, str]:
    """
    Check if an algorithm contains grip moves according to config.

    Args:
        old_moves: The algorithm to check.
        config: Dictionary mapping rotation moves to offset functions.

    Returns:
        Tuple of (has_grip, prefix, suffix, gripper_move_string).

    """
    i = 0
    prefix = Algorithm()
    suffix = Algorithm()
    gripper_move = ''

    while i < len(old_moves) - 1:
        move_str = str(old_moves[i].untimed)

        if move_str in config:
            suffix = old_moves[i + 1:]
            prefix = old_moves[:i]
            gripper_move = move_str
            break

        i += 1

    if suffix and any(str(m.untimed) not in config for m in suffix):
        return True, prefix, suffix, gripper_move

    return False, Algorithm(), Algorithm(), ''


def degrip(
        old_moves: Algorithm,
        config: dict[str, Callable[[Algorithm], Algorithm]],
) -> Algorithm:
    """
    Remove grip moves from an algorithm by absorbing rotations into face moves.

    A "grip" is a cube rotation (x, y, z) that appears before non-rotation
    moves. Instead of rotating the whole cube and then turning faces, the
    same effect can be achieved by renaming the subsequent face moves to
    match the new orientation - eliminating the rotation entirely.

    The algorithm scans left-to-right for the first rotation listed in
    ``config``. When found, it applies the inverse offset to every move
    that follows, effectively absorbing the rotation. The rotation itself
    is pushed to the end of the algorithm (where it becomes a trailing
    rotation that can later be stripped by ``remove_ending_rotations``).

    If the result still contains grips, the process repeats until none
    remain. The passes are made in one walk: the offset tables of the
    grips met so far are composed into one, applied to each move as it
    comes, and the absorbed rotations are rewritten by the grips that
    follow them, so the cost is linear in the length of the algorithm.

    Example::

        Input:   x  R  U  R' U'
                 ^  ^^^^^^^^^^^
                 grip  face moves (absolute frame)

        Step 1:  apply x' offset to  R U R' U'  →  R F R' F'
        Result:  R  F  R' F'  x
                 ^^^^^^^^^^^^  ^
                 degripped      trailing rotation

    The trailing x is kept so the algorithm still produces the same cube
    state. Use ``remove_ending_rotations`` to strip it when the final
    orientation does not matter (e.g. displaying a short algorithm).

    Multiple grips are handled iteratively::

        Input:   x  R  U  x  F  D    (two grips)
        Pass 1:  R  F  x  D  B  x    (first x absorbed into R U x F D)
        Pass 2:  R  F  B  U  x  x    (second x absorbed into D B x)

    Contrast with ``translate_moves``, which applies a known, fixed
    orientation to the whole algorithm at once, and
    ``translate_pov_moves``, which translates moves after inline
    rotations to the user's point of view without removing them.
    ``degrip`` removes rotations by absorbing them into face moves.

    Args:
        old_moves: The algorithm to process.
        config: Dictionary mapping rotation move strings to their
            inverse offset functions (e.g. ``DEGRIP_X``, ``DEGRIP_FULL``).

    Returns:
        Algorithm with grip rotations absorbed into face moves.
        Trailing rotations are preserved to maintain cube-state equivalence.

    """
    names = [str(move.untimed) for move in old_moves]
    last_turn = max(
        (index for index, name in enumerate(names) if name not in config),
        default=-1,
    )

    composed: ParsedTable = {}
    moves: list[Move] = []
    grips: list[tuple[str, ParsedTable]] = []

    for index, move in enumerate(old_moves):
        moved = rotate_move(move, composed) if composed else move
        gripper = str(moved.untimed) if composed else names[index]

        if index < last_turn and gripper in config:
            table = grip_table(config[gripper])
            composed = compose_offset_tables(composed, table)
            grips.append((gripper, table))
        else:
            moves.append(moved)

    if not grips:
        return old_moves

    trailing: list[Move] = []
    following: ParsedTable = {}

    for gripper, table in reversed(grips):
        trailing.append(rotate_move(Move(gripper), following))
        following = compose_offset_tables(table, following)

    return Algorithm([*moves, *reversed(trailing)])


def degrip_x_moves(old_moves: Algorithm) -> Algorithm:
    """
    Remove X-axis grip rotations from an algorithm.

    Args:
        old_moves: The algorithm to process.

    Returns:
        Algorithm with X-axis grips removed.

    """
    return degrip(
        old_moves, DEGRIP_X,
    )


def degrip_y_moves(old_moves: Algorithm) -> Algorithm:
    """
    Remove Y-axis grip rotations from an algorithm.

    Args:
        old_moves: The algorithm to process.

    Returns:
        Algorithm with Y-axis grips removed.

    """
    return degrip(
        old_moves, DEGRIP_Y,
    )


def degrip_z_moves(old_moves: Algorithm) -> Algorithm:
    """
    Remove Z-axis grip rotations from an algorithm.

    Args:
        old_moves: The algorithm to process.

    Returns:
        Algorithm with Z-axis grips removed.

    """
    return degrip(
        old_moves, DEGRIP_Z,
    )


def degrip_full_moves(old_moves: Algorithm) -> Algorithm:
    """
    Remove all grip rotations from an algorithm.

    Args:
        old_moves: The algorithm to process.

    Returns:
        Algorithm with all grip rotations removed.

    """
    return degrip(
        old_moves, DEGRIP_FULL,
    )


def degrip_moves(old_moves: Algorithm) -> Algorithm:
    """
    Remove all grip rotations from an algorithm,
    remove trailing rotations, breaking initial orientation.

    Args:
        old_moves: The algorithm to process.

    Returns:
        Algorithm with all grip rotations removed.

    """
    return remove_ending_rotations(
        degrip_full_moves(old_moves),
    )

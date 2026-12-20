"""Calculates the cycle order of algorithms on a cube."""
from math import lcm
from typing import TYPE_CHECKING

from cubing_algs.annotations import Permutation
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.solved_state import UNIQUE_FACELETS_3x3x3

if TYPE_CHECKING:
    from cubing_algs.algorithm import Algorithm  # pragma: no cover


# Facelets on a face of the 3x3x3 cube.
FACE_SIZE = 9

# Orders of the whole cube rotations, highest first.
ROTATION_ORDERS = (4, 3, 2)


def permutation_cycles(permutation: Permutation) -> list[list[int]]:
    """
    Split a permutation into its cycles.

    Args:
        permutation: Permutation array where permutation[i] is the
            destination of element i.

    Returns:
        The cycles of two elements or more, each one listing its
        elements in the order they follow each other.

    """
    visited = [False] * len(permutation)
    cycles = []

    for i in range(len(permutation)):
        if visited[i] or permutation[i] == i:
            continue

        cycle = []
        current = i
        while not visited[current]:
            visited[current] = True
            cycle.append(current)
            current = permutation[current]

        cycles.append(cycle)

    return cycles


def permutation_order(permutation: Permutation) -> int:
    """
    Compute the order of a permutation (LCM of cycle lengths).

    Args:
        permutation: Permutation array where permutation[i] is the
            destination of element i.

    Returns:
        The order of the permutation. Returns 1 for the identity.

    """
    return lcm(*map(len, permutation_cycles(permutation)))


def permutation_power(permutation: Permutation, exponent: int) -> Permutation:
    """
    Compute a permutation applied several times.

    Args:
        permutation: Permutation array where permutation[i] is the
            destination of element i.
        exponent: The number of times the permutation is applied.

    Returns:
        The permutation array, of the same size, of all the
        applications together.

    """
    power = list(range(len(permutation)))

    for cycle in permutation_cycles(permutation):
        for i, element in enumerate(cycle):
            power[element] = cycle[(i + exponent) % len(cycle)]

    return power


def is_rotation(permutation: Permutation) -> bool:
    """
    Check if a facelet permutation of the 3x3x3 cube is a pure rotation.

    A rotated solved cube is still solved: all facelets of each face
    map to the same destination face (possibly a different one).

    Args:
        permutation: Permutation array where permutation[i] is the
            destination of facelet i.

    Returns:
        True if the permutation only rotates the whole cube.

    """
    return all(
        permutation[i] // FACE_SIZE == permutation[start] // FACE_SIZE
        for start in range(0, len(permutation), FACE_SIZE)
        for i in range(start + 1, start + FACE_SIZE)
    )


def compute_cycles(algorithm: 'Algorithm') -> int:
    """
    Calculate the number of times an algorithm must be applied
    to return a 3x3x3 cube to its solved state.

    Computes the order by analyzing the facelet permutation
    induced by the algorithm. The order is the LCM of the
    permutation cycle lengths, computed efficiently after a single
    algorithm application (versus O(order * n) for brute-force
    simulation, where n is the algorithm length).

    This is also known as the "order" of the algorithm in group theory,
    except that a solved cube held differently is still solved: the
    result is the smallest power of the algorithm that is a pure rotation.

    Args:
        algorithm: The algorithm to analyze.

    Returns:
        The number of times the algorithm must be applied to return to
        solved state. -1 if the algorithm cannot be applied on 3x3x3 cube.

    Note:
        The maximum possible order of any element in the 3x3x3 Rubik's cube
        group is 2520 (including wide and slice moves).

        https://en.wikipedia.org/wiki/Rubik's_Cube_group#Group_structure
        https://www.jaapsch.net/puzzles/cubic3.htm#p34
        https://www.mzrg.com/rubik/orders.shtml

    """
    # ruff: disable[import-outside-top-level]
    from cubing_algs.transform.pause import unpause_moves
    from cubing_algs.transform.timing import untime_moves
    from cubing_algs.vcube import VCube
    # ruff: enable[import-outside-top-level]

    algorithm = algorithm.transform(
        unpause_moves,
        untime_moves,
    )

    if len(algorithm) == 0:
        return 0

    cube = VCube(initial=UNIQUE_FACELETS_3x3x3, size=3, check=False)

    try:
        cube.rotate(algorithm)
    except InvalidMoveError:
        return -1

    result = cube.state
    permutation = [result.index(c) for c in UNIQUE_FACELETS_3x3x3]

    order = permutation_order(permutation)
    center_order = permutation_order([
        permutation[center] // FACE_SIZE
        for center in range(FACE_SIZE // 2, len(permutation), FACE_SIZE)
    ])

    # The order is the smallest power being a rotation, times the order
    # of this rotation. The centers of the power turn with that order,
    # so it divides the order of the centers of the algorithm.
    return next(
        (
            order // rotation_order
            for rotation_order in ROTATION_ORDERS
            if center_order % rotation_order == 0
            and is_rotation(
                permutation_power(permutation, order // rotation_order),
            )
        ),
        order,
    )

"""Solve utilities for cubing_algs."""
from typing import TYPE_CHECKING

# Kociemba ships without type stubs, so declare the boundary signature here.
if TYPE_CHECKING:
    def solve(cubestring: str, patternstring: str) -> str:
        """Solve a cube from one facelet state to another (Kociemba)."""
        ...
else:
    from kociemba import solve

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import CubeCubies
from cubing_algs.annotations import CubeFacelets
from cubing_algs.constants import FACE_ORDER
from cubing_algs.constants import SOLVED_SO
from cubing_algs.exceptions import InvalidFaceletsSolveError
from cubing_algs.facelets import cubies_to_facelets
from cubing_algs.parsing import parse_moves
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3

# Kociemba returns this non-empty sequence instead of an empty string
# when solving from a solved cube to itself.
KOCIEMBA_SOLVED_SPECIAL_CASE = "R L U2 R L' B2 U2 R2 F2 L2 D2 L2 F2"


def check_facelets_format(facelets: CubeFacelets) -> None:
    """
    Check that facelets can safely be passed to the Kociemba solver.

    The native solver always reads 54 bytes, whatever the length of the
    string, and takes the unknown characters for U.

    Args:
        facelets: state of the cube.

    Raises:
        InvalidFaceletsSolveError: When the facelets are malformed.

    """
    length = len(SOLVED_FACELETS_3x3x3)

    if len(facelets) != length or set(facelets) - set(FACE_ORDER):
        msg = (
            f'Facelets must be { length } characters '
            f'among { " ".join(FACE_ORDER) }'
        )
        raise InvalidFaceletsSolveError(msg)


def facelets_to_facelets_algorithm(
        source: CubeFacelets,
        destination: CubeFacelets,
) -> Algorithm:
    """
    Return algorithm to reach a certain state from facelets.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.

    Returns:
        Algorithm that transforms cube from solved to given state.

    Raises:
        InvalidFaceletsSolveError: When the source or the destination
            is malformed, or when Kociemba solver fails.

    """
    check_facelets_format(source)
    check_facelets_format(destination)

    try:
        solution: str = solve(source, destination)
    except ValueError as e:
        msg = (
            'Solver encountered an error, '
            'probably the facelets are not UF oriented.'
        )
        raise InvalidFaceletsSolveError(msg) from e

    algorithm = parse_moves(solution)

    if str(algorithm) == KOCIEMBA_SOLVED_SPECIAL_CASE:
        return Algorithm()

    return algorithm


def cubies_to_cubies_algorithm(
        source: CubeCubies,
        destination: CubeCubies,
) -> Algorithm:
    """
    Return algorithm to reach a certain state from cubies.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.

    Returns:
        Algorithm that transforms cube from solved to given state.

    Note:
        Raises InvalidFaceletsSolveError when the Kociemba solver fails
        (propagated from facelets_to_facelets_algorithm).

    """
    source_facelets = cubies_to_facelets(
        *source,
        SOLVED_SO,
    )

    destination_facelets = cubies_to_facelets(
        *destination,
        SOLVED_SO,
    )

    return facelets_to_facelets_algorithm(
        source_facelets,
        destination_facelets,
    )

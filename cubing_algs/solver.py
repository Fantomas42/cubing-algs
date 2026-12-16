"""
Solve utilities for cubing_algs.

The solver is the Two-Phase Algorithm of Herbert Kociemba, implemented
natively in cubing_algs.extensions.twophase: phase 1 brings the cube into
the subgroup <U, D, R2, F2, L2, B2>, phase 2 solves it within that group.
"""
import math

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import CubeCubies
from cubing_algs.annotations import CubeFacelets
from cubing_algs.constants import FACE_ORDER
from cubing_algs.constants import SOLVED_SO
from cubing_algs.exceptions import CornerTwistError
from cubing_algs.exceptions import EdgeFlipError
from cubing_algs.exceptions import FaceletsColorCountError
from cubing_algs.exceptions import FaceletsOrientationError
from cubing_algs.exceptions import InvalidFaceletsSolveError
from cubing_algs.exceptions import MissingCornerError
from cubing_algs.exceptions import MissingEdgeError
from cubing_algs.exceptions import PermutationParityError
from cubing_algs.exceptions import SolutionNotFoundError
from cubing_algs.extensions.twophase import solve
from cubing_algs.facelets import cubies_to_facelets
from cubing_algs.parsing import parse_moves
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3

DEFAULT_MAX_LENGTH = 24

MAX_LENGTH = 30

# Causes raised by the native solver, with the error and the message
# naming the faulty cube
INVALID_CUBE_ERRORS: dict[str, tuple[type[InvalidFaceletsSolveError], str]] = {
    'length': (
        InvalidFaceletsSolveError,
        'The {side} facelets are not 54 characters long',
    ),
    'colors': (
        FaceletsColorCountError,
        'The {side} facelets do not hold 9 facelets of each color',
    ),
    'orientation': (
        FaceletsOrientationError,
        (
            'The {side} cube is not held in UF orientation: '
            'its centers must read U R F D L B'
        ),
    ),
    'edges': (
        MissingEdgeError,
        'The {side} cube does not hold each of the 12 edges exactly once',
    ),
    'flip': (
        EdgeFlipError,
        'The {side} cube has a flipped edge',
    ),
    'corners': (
        MissingCornerError,
        'The {side} cube does not hold each of the 8 corners exactly once',
    ),
    'twist': (
        CornerTwistError,
        'The {side} cube has a twisted corner',
    ),
    'parity': (
        PermutationParityError,
        'The {side} cube has two pieces exchanged',
    ),
}


def check_facelets_format(facelets: CubeFacelets) -> None:
    """
    Check that facelets can be passed to the solver.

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


def check_limits(max_length: int, time_budget: float | None) -> None:
    """
    Check the limits of a search.

    Args:
        max_length: maximal number of moves of the solution.
        time_budget: seconds to spend shortening the solution, or None.

    Raises:
        ValueError: When a limit is out of range.

    """
    if not 0 <= max_length <= MAX_LENGTH:
        msg = f'max_length must be between 0 and { MAX_LENGTH }'
        raise ValueError(msg)

    if time_budget is not None and not (
            math.isfinite(time_budget) and time_budget >= 0
    ):
        msg = 'time_budget must be a positive number of seconds'
        raise ValueError(msg)


def solve_error(
        cause: str,
        side: str | None,
        max_length: int,
        time_budget: float | None,
) -> InvalidFaceletsSolveError:
    """
    Build the error matching a cause raised by the native solver.

    Args:
        cause: why the native solver failed.
        side: 'source' or 'destination' for an invalid cube, else None.
        max_length: maximal number of moves of the solution.
        time_budget: seconds to spend shortening the solution, or None.

    Returns:
        The error to raise.

    """
    if cause == 'timeout':
        return SolutionNotFoundError(
            f'No solution found within { time_budget } seconds',
        )

    if cause == 'not-found':
        return SolutionNotFoundError(
            f'No solution of at most { max_length } moves',
        )

    error, message = INVALID_CUBE_ERRORS[cause]

    return error(message.format(side=side))


def facelets_to_facelets_phases(
        source: CubeFacelets,
        destination: CubeFacelets,
        *,
        max_length: int = DEFAULT_MAX_LENGTH,
        time_budget: float | None = None,
) -> tuple[Algorithm, Algorithm]:
    """
    Return the two phases of the algorithm reaching a state from facelets.

    Both cubes must be held in UF orientation. Phase 1 brings the cube
    into the subgroup <U, D, R2, F2, L2, B2>, phase 2 solves it within
    that group; phase 2 never starts on the face of the last move of
    phase 1, so the two phases join without any move to merge.

    Without a time budget, the result is the first solution found, the
    same on every machine. With one, the search goes on for shorter
    solutions until the budget runs out: the result then depends on the
    speed of the machine. A small max_length without a time budget may
    search for minutes, and the search cannot be interrupted.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        max_length: maximal number of moves of the solution, up to 30.
        time_budget: seconds to spend shortening the solution, or None
            for the first solution found.

    Returns:
        The moves of phase 1 and the moves of phase 2.

    Note:
        Raises InvalidFaceletsSolveError when the source or the
        destination is malformed or cannot be solved: the subclass tells
        why, and the message names the faulty cube. Raises
        SolutionNotFoundError, a subclass too, when no solution was found
        within max_length moves or within the time budget, and ValueError
        when max_length or time_budget is out of range.

    """
    check_facelets_format(source)
    check_facelets_format(destination)
    check_limits(max_length, time_budget)

    try:
        phases = solve(
            source,
            destination,
            max_length,
            time_budget or 0.0,
        )
    except ValueError as e:
        cause, side = e.args
        error = solve_error(cause, side, max_length, time_budget)
        raise error from e

    phase1, phase2 = phases

    return parse_moves(phase1), parse_moves(phase2)


def facelets_to_facelets_algorithm(
        source: CubeFacelets,
        destination: CubeFacelets,
        *,
        max_length: int = DEFAULT_MAX_LENGTH,
        time_budget: float | None = None,
) -> Algorithm:
    """
    Return algorithm to reach a certain state from facelets.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        max_length: maximal number of moves of the solution, up to 30.
        time_budget: seconds to spend shortening the solution, or None
            for the first solution found.

    Returns:
        Algorithm that transforms cube from source to destination.

    Note:
        Raises the errors of facelets_to_facelets_phases, which tells
        more about the search.

    """
    phase1, phase2 = facelets_to_facelets_phases(
        source,
        destination,
        max_length=max_length,
        time_budget=time_budget,
    )

    return phase1 + phase2


def cubies_to_cubies_algorithm(
        source: CubeCubies,
        destination: CubeCubies,
        *,
        max_length: int = DEFAULT_MAX_LENGTH,
        time_budget: float | None = None,
) -> Algorithm:
    """
    Return algorithm to reach a certain state from cubies.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        max_length: maximal number of moves of the solution, up to 30.
        time_budget: seconds to spend shortening the solution, or None
            for the first solution found.

    Returns:
        Algorithm that transforms cube from source to destination.

    Note:
        Raises the errors of facelets_to_facelets_phases.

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
        max_length=max_length,
        time_budget=time_budget,
    )

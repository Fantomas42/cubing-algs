"""
Solve utilities for cubing_algs.

The solver is the Two-Phase Algorithm of Herbert Kociemba, implemented
natively in cubing_algs.extensions.twophase: phase 1 brings the cube into
the subgroup <U, D, R2, F2, L2, B2>, phase 2 solves it within that group.
The functions returning an algorithm search the cube together with its
rotations along the other two axes and its inverse, for shorter solutions
found sooner; facelets_to_facelets_phases searches the cube alone, so
that its phases keep their meaning.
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

# The cube alone, or with its rotations along the other two axes and its
# inverse
CLASSIC_ORIENTATIONS = 1

ALL_ORIENTATIONS = 6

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


def check_limits(
        max_length: int,
        time_budget: float | None,
        target_length: int | None,
) -> None:
    """
    Check the limits of a search.

    Args:
        max_length: maximal number of moves of the solution.
        time_budget: seconds to spend shortening the solution, or None.
        target_length: length of solution ending the search, or None.

    Raises:
        ValueError: When a limit is out of range.

    """
    if not 0 <= max_length <= MAX_LENGTH:
        msg = f'max_length must be between 0 and { MAX_LENGTH }'
        raise ValueError(msg)

    if time_budget is not None and (
            math.isnan(time_budget) or time_budget < 0
    ):
        msg = 'time_budget must be a positive number of seconds'
        raise ValueError(msg)

    if target_length is not None and not 0 <= target_length <= MAX_LENGTH:
        msg = f'target_length must be between 0 and { MAX_LENGTH }'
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


def search_solution(  # ruff: ignore[too-many-parameters]
        source: CubeFacelets,
        destination: CubeFacelets,
        orientations: int,
        *,
        max_length: int,
        time_budget: float | None,
        target_length: int | None,
) -> tuple[str, str]:
    """
    Run the native solver after checking its arguments.

    Without a target length, the search stops on the first solution,
    after a fixed budget of nodes for shorter ones when the rotations
    and the inverse are searched, unless a time budget asks for shorter
    ones: it then goes on until the shortest one.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        orientations: 1 for the cube alone, 6 with its rotations and its
            inverse.
        max_length: maximal number of moves of the solution.
        time_budget: seconds to spend shortening the solution, or None.
        target_length: length of solution ending the search, or None.

    Returns:
        The two parts of the solution, as found by the native solver.

    Note:
        Raises the errors of facelets_to_facelets_phases.

    """
    check_facelets_format(source)
    check_facelets_format(destination)
    check_limits(max_length, time_budget, target_length)

    if target_length is None:
        target_length = 0 if time_budget else max_length

    try:
        return solve(
            source,
            destination,
            max_length,
            time_budget or 0.0,
            target_length,
            orientations,
        )
    except ValueError as e:
        cause, side = e.args
        error = solve_error(cause, side, max_length, time_budget)
        raise error from e


def facelets_to_facelets_phases(
        source: CubeFacelets,
        destination: CubeFacelets,
        *,
        max_length: int = DEFAULT_MAX_LENGTH,
        time_budget: float | None = None,
        target_length: int | None = None,
) -> tuple[Algorithm, Algorithm]:
    """
    Return the two phases of the algorithm reaching a state from facelets.

    Both cubes must be held in UF orientation. Phase 1 brings the cube
    into the subgroup <U, D, R2, F2, L2, B2>, phase 2 solves it within
    that group; phase 2 never starts on the face of the last move of
    phase 1, so the two phases join without any move to merge.

    The cube is searched alone, without its rotations and its inverse:
    the first solution is the one kociemba 1.2.1 gave, and is longer on
    average than the one of facelets_to_facelets_algorithm.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        max_length: maximal number of moves of the solution, up to 30.
        time_budget: seconds to spend shortening the solution, math.inf
            for no limit, or None.
        target_length: the search stops on the first solution of at most
            this many moves, shortening it meanwhile; 0 asks for the
            shortest solution. None stops on the first solution, or with
            a time budget, on the shortest.

    Returns:
        The moves of phase 1 and the moves of phase 2.

    Note:
        Without a time budget nor a target length, the result is the
        first solution found, the same on every machine. Otherwise the
        search goes on for shorter solutions, until one is short enough,
        the budget runs out, or none shorter can exist: the result then
        depends on the speed of the machine, unless the search ends on
        its own. That can take hours on a scrambled cube; Ctrl-C stops
        any search with KeyboardInterrupt.

        Raises InvalidFaceletsSolveError when the source or the
        destination is malformed or cannot be solved: the subclass tells
        why, and the message names the faulty cube. Raises
        SolutionNotFoundError, a subclass too, when no solution was found
        within max_length moves or within the time budget, and ValueError
        when a limit is out of range.

    """
    phase1, phase2 = search_solution(
        source,
        destination,
        CLASSIC_ORIENTATIONS,
        max_length=max_length,
        time_budget=time_budget,
        target_length=target_length,
    )

    return parse_moves(phase1), parse_moves(phase2)


def facelets_to_facelets_algorithm(
        source: CubeFacelets,
        destination: CubeFacelets,
        *,
        max_length: int = DEFAULT_MAX_LENGTH,
        time_budget: float | None = None,
        target_length: int | None = None,
) -> Algorithm:
    """
    Return algorithm to reach a certain state from facelets.

    The cube is searched together with its rotations along the other two
    axes and its inverse: the first solution comes sooner and is shorter
    on average than the one of facelets_to_facelets_phases, about 20
    moves on a scrambled cube. The search goes on for a fixed budget of
    nodes after it, the same on every machine, for a shorter one: a cube
    a few moves away gets a solution as short.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        max_length: maximal number of moves of the solution, up to 30.
        time_budget: seconds to spend shortening the solution, math.inf
            for no limit, or None.
        target_length: the search stops on the first solution of at most
            this many moves, shortening it meanwhile; 0 asks for the
            shortest solution. None stops on the shortest solution found
            within a fixed budget of nodes after the first, or with a
            time budget, on the shortest.

    Returns:
        Algorithm that transforms cube from source to destination.

    Note:
        Raises the errors of facelets_to_facelets_phases, which tells
        more about the search.

    """
    first, second = search_solution(
        source,
        destination,
        ALL_ORIENTATIONS,
        max_length=max_length,
        time_budget=time_budget,
        target_length=target_length,
    )

    return parse_moves(first) + parse_moves(second)


def cubies_to_cubies_algorithm(
        source: CubeCubies,
        destination: CubeCubies,
        *,
        max_length: int = DEFAULT_MAX_LENGTH,
        time_budget: float | None = None,
        target_length: int | None = None,
) -> Algorithm:
    """
    Return algorithm to reach a certain state from cubies.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        max_length: maximal number of moves of the solution, up to 30.
        time_budget: seconds to spend shortening the solution, math.inf
            for no limit, or None.
        target_length: length of solution ending the search, 0 for the
            shortest, or None.

    Returns:
        Algorithm that transforms cube from source to destination.

    Note:
        Raises the errors of facelets_to_facelets_phases, which tells
        more about the search.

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
        target_length=target_length,
    )

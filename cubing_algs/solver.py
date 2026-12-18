"""
Solve utilities for cubing_algs.

The solver is the Two-Phase Algorithm of Herbert Kociemba, implemented
natively in cubing_algs.extensions.twophase: phase 1 brings the cube into
the subgroup <U, D, R2, F2, L2, B2>, phase 2 solves it within that group.
The functions returning an algorithm search the cube together with its
rotations along the other two axes and its inverse, for shorter solutions
found sooner; facelets_to_facelets_phases searches the cube alone, so
that its phases keep their meaning.

A cube known in part is solved by a search of its own,
cubing_algs.extensions.partial, over the pieces showing a known facelet:
the two phases only solve whole cubes, and take about 20 moves where a
cross needs 8 at most. They take over when that search is too long.
"""
import math
from functools import cache
from typing import NamedTuple

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import CubeCubies
from cubing_algs.annotations import CubeFacelets
from cubing_algs.constants import CORNER_FACELET_MAP
from cubing_algs.constants import EDGE_FACELET_MAP
from cubing_algs.constants import FACE_ORDER
from cubing_algs.constants import SOLVED_SO
from cubing_algs.exceptions import CornerTwistError
from cubing_algs.exceptions import EdgeFlipError
from cubing_algs.exceptions import FaceletsColorCountError
from cubing_algs.exceptions import FaceletsOrientationError
from cubing_algs.exceptions import InvalidFaceletsSolveError
from cubing_algs.exceptions import MissingCornerError
from cubing_algs.exceptions import MissingEdgeError
from cubing_algs.exceptions import PartialFaceletsError
from cubing_algs.exceptions import PermutationParityError
from cubing_algs.exceptions import SolutionNotFoundError
from cubing_algs.extensions.partial import solve as solve_pieces
from cubing_algs.extensions.rotate import rotate_move
from cubing_algs.extensions.twophase import MAX_LENGTH as NATIVE_MAX_LENGTH
from cubing_algs.extensions.twophase import solve
from cubing_algs.facelets import cubies_to_facelets
from cubing_algs.parsing import parse_moves
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.solved_state import UNIQUE_FACELETS_3x3x3
from cubing_algs.transform.invert import invert_moves

DEFAULT_MAX_LENGTH = 24

MAX_LENGTH = NATIVE_MAX_LENGTH

# The cube alone, or with its rotations along the other two axes and its
# inverse
CLASSIC_ORIENTATIONS = 1

ALL_ORIENTATIONS = 6

# Seconds before a search given neither a time budget nor a target length
# gives up, as kociemba 1.2.1 did: with a max_length around the length of
# the shortest solution, or below, it can last for hours
DEFAULT_TIME_LIMIT = 1000

# An unknown facelet
WILDCARD = '?'

# The moves of the partial search, in the order of its tables
FACE_TURNS = tuple(
    f'{ face }{ turn }'
    for face in FACE_ORDER
    for turn in ('', '2', "'")
)

# Nodes of the partial search before the two phases take over, about 0.2
# second. Enough for every cross with one or two pairs and first layer
# measured, and 40 of the 57 OLL cases, F2L kept; a scrambled F2L would
# take a hundred times as many.
PARTIAL_NODE_BUDGET = 8_000_000

# For each place of a cube known in part, the positions its first facelet
# may take in the complete cube
type Placements = list[list[int]]


class PartialSolution(NamedTuple):
    """
    Solution of a cube known in part.

    Attributes:
        algorithm: the moves to apply.
        is_fallback: True when the two phases found them, the search of
            the shortest solution being out of its budget: a shorter one
            is likely to exist. False for a shortest solution.

    """

    algorithm: Algorithm
    is_fallback: bool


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


def check_facelets_format(
        facelets: CubeFacelets,
        symbols: tuple[str, ...] = FACE_ORDER,
) -> None:
    """
    Check that facelets can be passed to the solver.

    Args:
        facelets: state of the cube.
        symbols: the characters allowed.

    Raises:
        InvalidFaceletsSolveError: When the facelets are malformed.

    """
    length = len(SOLVED_FACELETS_3x3x3)

    if len(facelets) != length or set(facelets) - set(symbols):
        msg = (
            f'Facelets must be { length } characters '
            f'among { " ".join(symbols) }'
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
    ones: it then goes on until the shortest one. Without a time budget
    either, or with one of 0, it gives up after DEFAULT_TIME_LIMIT.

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

    Raises:
        ValueError: When the native solver refuses a limit.

    Note:
        Raises the errors of facelets_to_facelets_phases.

    """
    check_facelets_format(source)
    check_facelets_format(destination)
    check_limits(max_length, time_budget, target_length)

    if target_length is None:
        target_length = 0 if time_budget else max_length
        time_budget = time_budget or DEFAULT_TIME_LIMIT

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
        # A limit refused holds its message alone
        if len(e.args) != 2:
            raise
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
        first solution found, the same on every machine; with none after
        1000 seconds, as a max_length too short for the cube may cause,
        the search gives up. math.inf sets no such limit, and asks for
        the shortest solution.

        Otherwise the search goes on for shorter solutions, until one is
        short enough, the budget runs out, or none shorter can exist: the
        result then depends on the speed of the machine, unless the
        search ends on its own. That can take hours on a scrambled cube.
        Ctrl-C stops a search with KeyboardInterrupt only when it runs in
        the main thread: in another one, give it a time budget.

        Raises InvalidFaceletsSolveError when the source or the
        destination is malformed or cannot be solved: the subclass tells
        why, and the message names the faulty cube. Raises
        SolutionNotFoundError, a subclass too, when no solution was found
        within max_length moves or within the time allowed, and
        ValueError when a limit is out of range.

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
        Without a time budget nor a target length, the search gives up
        after 1000 seconds without a solution.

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


@cache
def build_position_moves() -> tuple[bytes, bytes]:
    """
    Build the moves of the stickers, as the partial search expects them.

    The facelets of the edges are numbered from 0 to 23 in the order of
    EDGE_FACELET_MAP, those of the corners in the order of
    CORNER_FACELET_MAP.

    Returns:
        Where each face turn brings each facelet of the edges, then of
        the corners.

    """
    turned = [
        rotate_move(UNIQUE_FACELETS_3x3x3, move, 3)
        for move in FACE_TURNS
    ]

    edge_moves, corner_moves = (
        bytes(
            positions.index(state.index(UNIQUE_FACELETS_3x3x3[facelet]))
            for state in turned
            for facelet in positions
        )
        for positions in (
            [facelet for piece in pieces for facelet in piece]
            for pieces in (EDGE_FACELET_MAP, CORNER_FACELET_MAP)
        )
    )

    return edge_moves, corner_moves


def find_placements(
        partial: CubeFacelets,
        complete: CubeFacelets,
        pieces: list[list[int]],
) -> Placements:
    """
    Find where the pieces of a partial cube are in a complete one.

    A piece with a single known sticker may be any of those showing that
    color, an unknown one any piece at all.

    Args:
        partial: state of the cube known in part.
        complete: state of the complete cube.
        pieces: facelets of each place, EDGE_FACELET_MAP or
            CORNER_FACELET_MAP.

    Returns:
        For each place of the partial cube, the positions its first
        facelet may take in the complete one.

    """
    return [
        [
            place * len(facelets) + shift
            for place, others in enumerate(pieces)
            for shift in range(len(facelets))
            if all(
                partial[facelet] in {
                    WILDCARD, complete[others[(i + shift) % len(others)]],
                }
                for i, facelet in enumerate(facelets)
            )
        ]
        for facelets in pieces
    ]


def assign_pieces(
        placements: Placements,
        stickers: int,
        parity: int,
) -> tuple[int, ...] | None:
    """
    Give each piece a place of its own, as moves could.

    Args:
        placements: positions allowed for each piece.
        stickers: number of stickers of a piece, 2 or 3.
        parity: parity of the permutation, 0 or 1.

    Returns:
        One position for each piece, the stickers being neither flipped
        nor twisted as a whole, or None when there are none.

    """
    @cache
    def assign(
            used: int,
            odd: int,
            twist: int,
    ) -> tuple[int, ...] | None:
        """
        Assign the pieces left, used telling the places taken.

        Returns:
            The positions of these pieces, or None.

        """
        piece = used.bit_count()
        if piece == len(placements):
            return () if odd == parity and twist == 0 else None

        for position in placements[piece]:
            place, shift = divmod(position, stickers)
            if used >> place & 1:
                continue
            others = assign(
                used | 1 << place,
                (odd + (used >> place).bit_count()) % 2,
                (twist + shift) % stickers,
            )
            if others is not None:
                return position, *others

        return None

    return assign(0, 0, 0)


def complete_facelets(
        complete: CubeFacelets,
        edges: Placements,
        corners: Placements,
) -> CubeFacelets | None:
    """
    Replace the unknown facelets of a cube, so that it can be solved.

    Args:
        complete: state of the complete cube.
        edges: positions allowed for each edge of the partial cube.
        corners: positions allowed for each corner of the partial cube.

    Returns:
        The partial cube completed, or None when no cube shows its known
        facelets.

    """
    for parity in range(2):
        edge_positions = assign_pieces(edges, 2, parity)
        corner_positions = assign_pieces(corners, 3, parity)
        if edge_positions is None or corner_positions is None:
            continue

        facelets = list(SOLVED_FACELETS_3x3x3)
        for pieces, positions in (
                (EDGE_FACELET_MAP, edge_positions),
                (CORNER_FACELET_MAP, corner_positions),
        ):
            for piece, position in zip(pieces, positions, strict=True):
                place, shift = divmod(position, len(piece))
                for i, facelet in enumerate(piece):
                    other = pieces[place][(i + shift) % len(piece)]
                    facelets[facelet] = complete[other]

        return ''.join(facelets)

    return None


def search_partial(
        edges: Placements,
        corners: Placements,
        *,
        max_length: int,
        time_budget: float | None,
) -> Algorithm | None:
    """
    Search the shortest moves bringing the known pieces to their places.

    Args:
        edges: positions allowed for each edge of the partial cube.
        corners: positions allowed for each corner of the partial cube.
        max_length: maximal number of moves of the solution.
        time_budget: seconds to spend, math.inf for no limit, or None
            for a fixed budget of nodes.

    Returns:
        The shortest solution, or None when the budget ran out.

    Note:
        Raises SolutionNotFoundError when the shortest solution is longer
        than max_length.

    """
    known_edges, known_corners = (
        tuple(
            (piece * stickers, sum(1 << position for position in positions))
            for piece, positions in enumerate(placements)
            if len(positions) < len(placements) * stickers
        )
        for placements, stickers in ((edges, 2), (corners, 3))
    )

    try:
        moves = solve_pieces(
            *build_position_moves(),
            known_edges,
            known_corners,
            max_length,
            time_budget or 0.0,
            0 if time_budget else PARTIAL_NODE_BUDGET,
        )
    except ValueError as e:
        cause, = e.args
        if cause == 'timeout':
            return None
        error = solve_error(cause, None, max_length, time_budget)
        raise error from e

    return parse_moves([FACE_TURNS[move] for move in moves])


def facelets_to_facelets_partial(
        source: CubeFacelets,
        destination: CubeFacelets,
        *,
        max_length: int = DEFAULT_MAX_LENGTH,
        time_budget: float | None = None,
) -> PartialSolution:
    """
    Return algorithm to reach a certain state, one cube known in part.

    The unknown facelets are written '?', in the source or in the
    destination. Once the moves are applied, every known facelet of that
    cube has the color of the other one at the same place. The four white
    stickers of a cross alone ask for a cross whose edges may be
    exchanged, the stickers next to them for an aligned one.

    Args:
        source: state of the cube.
        destination: state of the cube to reach.
        max_length: maximal number of moves of the solution, up to 30.
        time_budget: seconds to spend searching the shortest solution,
            math.inf for no limit, or None for a fixed budget of nodes,
            the same on every machine.

    Returns:
        Algorithm that brings the known facelets to their places, and
        whether the two phases found it, for want of a shortest one.

    Raises:
        PartialFaceletsError: When both cubes have unknown facelets, or
            when no cube shows the known ones.
        SolutionNotFoundError: When no solution of at most max_length
            moves exists, or was found.

    Note:
        The solution is a shortest one when the search ends within its
        budget, which it does for a cross, with a pair or without. Past
        it, as for a whole F2L, the unknown facelets are chosen and the
        cube solved by facelets_to_facelets_algorithm: the solution then
        takes about 20 moves, and is_fallback is True. Only math.inf
        always gives a shortest one, maybe in hours; Ctrl-C stops it in
        the main thread only.

        Both cubes must be held in UF orientation; their centers may be
        unknown. Without any unknown facelet, the two phases solve the
        cube at once, and is_fallback is True. Raises the errors of
        facelets_to_facelets_algorithm on an invalid cube.

    """
    for facelets in (source, destination):
        check_facelets_format(facelets, (*FACE_ORDER, WILDCARD))
    check_limits(max_length, time_budget, None)

    if WILDCARD not in source + destination:
        algorithm = facelets_to_facelets_algorithm(
            source,
            destination,
            max_length=max_length,
            time_budget=time_budget,
        )
        return PartialSolution(algorithm, is_fallback=True)

    if WILDCARD in source and WILDCARD in destination:
        msg = 'The source and the destination cannot both be known in part'
        raise PartialFaceletsError(msg)

    # The moves are searched from the partial cube to the complete one
    backward = WILDCARD in destination
    partial, partial_side = source, 'source'
    complete, complete_side = destination, 'destination'
    if backward:
        partial, complete = complete, partial
        partial_side, complete_side = complete_side, partial_side

    try:
        solve(complete, complete, 0, 0.0, 0, CLASSIC_ORIENTATIONS)
    except ValueError as e:
        cause, _ = e.args
        error = solve_error(cause, complete_side, max_length, time_budget)
        raise error from e

    if any(
            partial[center] not in {WILDCARD, face}
            for center, face in zip(range(4, 54, 9), FACE_ORDER, strict=True)
    ):
        error = solve_error(
            'orientation', partial_side, max_length, time_budget,
        )
        raise error

    edges = find_placements(partial, complete, EDGE_FACELET_MAP)
    corners = find_placements(partial, complete, CORNER_FACELET_MAP)
    completed = complete_facelets(complete, edges, corners)
    if completed is None:
        msg = f'The { partial_side } facelets known are on no cube'
        raise PartialFaceletsError(msg)

    shortest = search_partial(
        edges,
        corners,
        max_length=max_length,
        time_budget=time_budget,
    )
    if shortest is None:
        algorithm = facelets_to_facelets_algorithm(completed, complete)
        if len(algorithm) > max_length:
            msg = (
                f'No solution of at most { max_length } moves '
                'found within the budget'
            )
            raise SolutionNotFoundError(msg)
    else:
        algorithm = shortest

    return PartialSolution(
        invert_moves(algorithm) if backward else algorithm,
        is_fallback=shortest is None,
    )

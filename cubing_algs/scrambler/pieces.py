"""
Low-level piece manipulation for cube scrambling.

This module provides functions to manipulate individual cube pieces
(corners and edges) while maintaining physical constraints:
- Corner orientation sum: sum(co) % 3 == 0
- Edge orientation sum: sum(eo) % 2 == 0
- Permutation parity: parity(cp) == parity(ep)

All functions use buffer pieces to absorb necessary fixes.
"""
from itertools import combinations
from random import Random

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import CubeCubies
from cubing_algs.annotations import Orientation
from cubing_algs.annotations import Permutation
from cubing_algs.constants import CORNER_MODULUS
from cubing_algs.constants import CORNER_NUMBER
from cubing_algs.constants import EDGE_MODULUS
from cubing_algs.constants import EDGE_NUMBER
from cubing_algs.constants import SOLVED_CO
from cubing_algs.constants import SOLVED_CP
from cubing_algs.constants import SOLVED_EO
from cubing_algs.constants import SOLVED_EP
from cubing_algs.constants import SOLVED_SO
from cubing_algs.exceptions import InvalidPieceSpecError
from cubing_algs.integrity import compute_parity
from cubing_algs.scrambler.constants import DEFAULT_RNG
from cubing_algs.scrambler.parse import parse_piece_spec
from cubing_algs.vcube import VCube

UNSATISFIABLE = 'No cube satisfies the constraints: '

# Chance that a parity fix swaps two corners rather than two edges
CORNER_PARITY_FIX_CHANCE = 0.5


def cubies_to_scramble(cubies: CubeCubies) -> Algorithm:
    """
    Generate an Algorithm to pass from solved state to scrambled state.

    Args:
        cubies: Cubies configuration.

    Returns:
        Algorithm to reach cubies's state.

    """
    cube = VCube.from_cubies(*cubies, SOLVED_SO)

    return VCube().to_algorithm(cube)


def swap_pieces(
        perm: Permutation,
        orient: Orientation,
        idx_a: int,
        idx_b: int,
) -> None:
    """
    Swap two pieces in permutation and orientation arrays.

    Args:
        perm: Permutation array (cp or ep).
        orient: Orientation array (co or eo).
        idx_a: First index to swap.
        idx_b: Second index to swap.

    """
    perm[idx_a], perm[idx_b] = perm[idx_b], perm[idx_a]
    orient[idx_a], orient[idx_b] = orient[idx_b], orient[idx_a]


def swap_keeps_unsolved(perm: Permutation, idx_a: int, idx_b: int) -> bool:
    """
    Tell whether swapping two pieces leaves both of them unsolved.

    Args:
        perm: Permutation array (cp or ep).
        idx_a: First index to swap.
        idx_b: Second index to swap.

    Returns:
        True if neither piece lands on its own slot after the swap.

    """
    return perm[idx_b] != idx_a and perm[idx_a] != idx_b


def shuffle_in_place(
        perm: Permutation,
        orient: Orientation,
        indices: Permutation,
        rng: Random,
) -> bool:
    """
    Fisher-Yates shuffle for pieces at specified indices.

    Shuffles both permutation and orientation arrays in place.

    Args:
        perm: Permutation array (cp or ep).
        orient: Orientation array (co or eo).
        indices: Indices of pieces to shuffle.
        rng: Random number generator.

    Returns:
        True if even number of swaps were made, False otherwise.

    """
    even_swaps = True
    for i in range(len(indices) - 1):
        j = rng.randint(i, len(indices) - 1)
        if i != j:
            swap_pieces(perm, orient, indices[i], indices[j])
            even_swaps = not even_swaps
    return even_swaps


# ruff: ignore[too-many-parameters, too-many-positional-parameters]
def fix_parity_with_buffer(
        cp: Permutation,
        co: Orientation,
        ep: Permutation,
        eo: Orientation,
        buffer_corners: Permutation,
        buffer_edges: Permutation,
) -> None:
    """
    Fix parity mismatch by swapping two buffer pieces.

    Swaps two pieces from either buffer_corners or buffer_edges to fix
    the parity constraint (parity(cp) == parity(ep)).

    Args:
        cp: Corner permutations.
        co: Corner orientations.
        ep: Edge permutations.
        eo: Edge orientations.
        buffer_corners: Corners that can absorb parity fixes.
        buffer_edges: Edges that can absorb parity fixes.

    """
    if len(buffer_edges) >= 2:
        swap_pieces(ep, eo, buffer_edges[0], buffer_edges[1])
    elif len(buffer_corners) >= 2:
        swap_pieces(cp, co, buffer_corners[0], buffer_corners[1])


def random_permutation(
        corners: Permutation,
        edges: Permutation,
        rng: Random | None = None,
) -> CubeCubies:
    """
    Generate random permutation for both corners and edges together.

    This function shuffles both corners and edges while maintaining the
    parity constraint (parity(cp) == parity(ep)). Parity is fixed by
    swapping within the permuted sets, never touching other pieces.

    Args:
        corners: Indices of corners to permute.
        edges: Indices of edges to permute.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Tuple of (cp, co, ep, eo) - corner/edge permutation and orientation.

    """
    if rng is None:
        rng = DEFAULT_RNG

    cp = SOLVED_CP.copy()
    co = SOLVED_CO.copy()
    ep = SOLVED_EP.copy()
    eo = SOLVED_EO.copy()

    # Use shuffle_in_place for Fisher-Yates shuffle
    # Note: co/eo are all zeros, so shuffling them has no effect
    corners_even = shuffle_in_place(cp, co, corners, rng)
    edges_even = shuffle_in_place(ep, eo, edges, rng)

    # Fix parity if needed by swapping within permuted pieces
    # Parity is odd if exactly one shuffle had odd swaps
    if corners_even != edges_even:
        if len(corners) == 0:
            # No corners - must swap edges
            swap_pieces(ep, eo, edges[0], edges[1])
        elif len(edges) == 0 or rng.random() < CORNER_PARITY_FIX_CHANCE:
            # Swap corners
            swap_pieces(cp, co, corners[0], corners[1])
        else:
            # Swap edges
            swap_pieces(ep, eo, edges[0], edges[1])

    return cp, co, ep, eo


def random_orientation(
        pieces: Permutation,
        piece_count: int,
        modulus: int,
        rng: Random,
) -> Orientation:
    """
    Generate random orientation maintaining sum constraint.

    Args:
        pieces: Indices of pieces to orient.
        piece_count: Total number of pieces (8 for corners, 12 for edges).
        modulus: Constraint modulus (3 for corners, 2 for edges).
        rng: Random number generator.

    Returns:
        Orientation array with sum(orient[pieces]) % modulus == 0.

    """
    orient = [0] * piece_count

    if not pieces:
        return orient

    # Randomize all but the last piece
    total = 0
    for i in range(len(pieces) - 1):
        idx = pieces[i]
        orient[idx] = rng.randint(0, modulus - 1)
        total += orient[idx]

    # Fix the last piece to maintain constraint
    last_idx = pieces[-1]
    orient[last_idx] = (-total) % modulus

    return orient


def random_corner_orientation(
        corners: Permutation,
        rng: Random | None = None,
) -> Orientation:
    """
    Generate random corner orientation maintaining sum(co) % 3 == 0.

    Args:
        corners: Indices of corners to orient.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Corner orientation array (0, 1, or 2 for each corner).

    """
    if rng is None:
        rng = DEFAULT_RNG
    return random_orientation(corners, CORNER_NUMBER, CORNER_MODULUS, rng)


def random_edge_orientation(
        edges: Permutation,
        rng: Random | None = None,
) -> Orientation:
    """
    Generate random edge orientation maintaining sum(eo) % 2 == 0.

    Args:
        edges: Indices of edges to orient.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Edge orientation array (0 or 1 for each edge).

    """
    if rng is None:
        rng = DEFAULT_RNG
    return random_orientation(edges, EDGE_NUMBER, EDGE_MODULUS, rng)


# ruff: ignore[too-many-parameters, too-many-positional-parameters]
def arrange_pieces(
        cp: Permutation,
        co: Orientation,
        ep: Permutation,
        eo: Orientation,
        corners: Permutation,
        edges: Permutation,
        buffer_corners: Permutation | None = None,
        buffer_edges: Permutation | None = None,
        rng: Random | None = None,
) -> CubeCubies:
    """
    Arrange specified pieces to their solved positions.

    Uses buffer pieces to maintain parity. The strategy is:
    1. Randomly permute all specified pieces + buffers
    2. Iteratively swap pieces to their correct positions
    3. Fix parity using buffer pieces if needed

    Args:
        cp: Corner permutations.
        co: Corner orientations.
        ep: Edge permutations.
        eo: Edge orientations.
        corners: Indices of corners to solve.
        edges: Indices of edges to solve.
        buffer_corners: Corners that can absorb parity fixes.
        buffer_edges: Edges that can absorb parity fixes.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Tuple of (cp, co, ep, eo) with specified pieces solved.

    """
    if rng is None:
        rng = DEFAULT_RNG

    # Work with copies to avoid mutating inputs
    cp = cp.copy()
    co = co.copy()
    ep = ep.copy()
    eo = eo.copy()

    buffer_corners = buffer_corners or []
    buffer_edges = buffer_edges or []

    # Randomly permute specified pieces and buffers in place
    all_corners = corners + buffer_corners
    all_edges = edges + buffer_edges

    shuffle_in_place(cp, co, all_corners, rng)
    shuffle_in_place(ep, eo, all_edges, rng)

    # Ensure initial parities match
    if (
            all_corners
            and all_edges
            and compute_parity(cp) != compute_parity(ep)
    ):
        fix_parity_with_buffer(
            cp, co, ep, eo, buffer_corners, buffer_edges,
        )

    # Now solve the specified pieces
    even_swaps = True

    # Solve corners
    for idx in corners:
        if cp[idx] == idx:
            continue
        target_pos = cp.index(idx)
        swap_pieces(cp, co, idx, target_pos)
        even_swaps = not even_swaps

    # Solve edges
    for idx in edges:
        if ep[idx] == idx:
            continue
        target_pos = ep.index(idx)
        swap_pieces(ep, eo, idx, target_pos)
        even_swaps = not even_swaps

    # Fix parity if needed
    if not even_swaps:
        fix_parity_with_buffer(
            cp, co, ep, eo, buffer_corners, buffer_edges,
        )

    return cp, co, ep, eo


# ruff: ignore[complex-structure, too-many-branches, too-many-parameters]
# ruff: ignore[too-many-positional-parameters]
def derange_pieces(
        cp: Permutation,
        co: Orientation,
        ep: Permutation,
        eo: Orientation,
        corners: Permutation,
        edges: Permutation,
        buffer_corners: Permutation | None = None,
        buffer_edges: Permutation | None = None,
        rng: Random | None = None,
) -> CubeCubies:
    """
    Ensure specified pieces are NOT in solved positions (derangement).

    Uses buffer pieces to maintain parity. Strategy:
    1. Randomly permute specified pieces + buffers
    2. For any pieces that ended up solved, swap them
    3. Fix parity using buffer pieces if needed

    Args:
        cp: Corner permutations.
        co: Corner orientations.
        ep: Edge permutations.
        eo: Edge orientations.
        corners: Indices of corners to derange.
        edges: Indices of edges to derange.
        buffer_corners: Corners that can absorb parity fixes.
        buffer_edges: Edges that can absorb parity fixes.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Tuple of (cp, co, ep, eo) with specified pieces not solved.

    """
    if rng is None:
        rng = DEFAULT_RNG

    # Work with copies to avoid mutating inputs
    cp = cp.copy()
    co = co.copy()
    ep = ep.copy()
    eo = eo.copy()

    buffer_corners = buffer_corners or []
    buffer_edges = buffer_edges or []

    # Randomly permute in place
    all_corners = corners + buffer_corners
    all_edges = edges + buffer_edges

    shuffle_in_place(cp, co, all_corners, rng)
    shuffle_in_place(ep, eo, all_edges, rng)

    even_swaps = True

    # Fix any corners that are solved
    for i, idx in enumerate(corners):
        if cp[idx] != idx:
            continue

        # Find another piece to swap with
        swapped = False
        for j in range(i + 1, len(corners)):
            other_idx = corners[j]
            # Make sure swapping doesn't solve either piece
            if swap_keeps_unsolved(cp, idx, other_idx):  # pragma: no branch
                swap_pieces(cp, co, idx, other_idx)
                even_swaps = not even_swaps
                swapped = True
                break

        # Try buffer corners if no swap found
        if not swapped:
            for other_idx in buffer_corners:  # pragma: no branch
                if swap_keeps_unsolved(cp, idx, other_idx):  # pragma: no branch
                    swap_pieces(cp, co, idx, other_idx)
                    even_swaps = not even_swaps
                    break

    # Fix any edges that are solved
    for i, idx in enumerate(edges):
        if ep[idx] != idx:
            continue

        # Find another piece to swap with
        swapped = False
        for j in range(i + 1, len(edges)):
            other_idx = edges[j]
            # Make sure swapping doesn't solve either piece
            if swap_keeps_unsolved(ep, idx, other_idx):  # pragma: no branch
                swap_pieces(ep, eo, idx, other_idx)
                even_swaps = not even_swaps
                swapped = True
                break

        # Try buffer edges if no swap found
        if not swapped:
            for other_idx in buffer_edges:  # pragma: no branch
                if swap_keeps_unsolved(ep, idx, other_idx):  # pragma: no branch
                    swap_pieces(ep, eo, idx, other_idx)
                    even_swaps = not even_swaps
                    break

    # Ensure final parities match
    if compute_parity(cp) != compute_parity(ep):
        fix_parity_with_buffer(
            cp, co, ep, eo, buffer_corners, buffer_edges,
        )

    return cp, co, ep, eo


def orient_pieces(
        orient: Orientation,
        pieces: Permutation,
        buffer_pieces: Permutation,
        modulus: int,
        rng: Random,
) -> Orientation:
    """
    Orient specified pieces to solved orientation (orient=0).

    Args:
        orient: Current orientation array (co or eo).
        pieces: Indices of pieces to orient.
        buffer_pieces: Pieces that can absorb orientation fixes.
        modulus: Constraint modulus (3 for corners, 2 for edges).
        rng: Random number generator.

    Returns:
        Orientation array with specified pieces oriented.

    """
    orient = orient.copy()

    # Orient specified pieces
    total = 0
    for idx in pieces:
        total += orient[idx]
        orient[idx] = 0

    # Fix constraint using buffer
    if total % modulus != 0:
        if buffer_pieces:
            victim = rng.choice(buffer_pieces)
            orient[victim] = (orient[victim] + total) % modulus
        elif pieces:  # pragma: no branch
            # No buffer - adjust one of the specified pieces
            victim = rng.choice(pieces)
            orient[victim] = total % modulus

    return orient


def orient_corners(
        co: Orientation,
        corners: Permutation,
        buffer_corners: Permutation | None = None,
        rng: Random | None = None,
) -> Orientation:
    """
    Orient specified corners to solved orientation (co=0).

    Uses buffer corners to maintain sum(co) % 3 == 0.

    Args:
        co: Current corner orientation array.
        corners: Indices of corners to orient.
        buffer_corners: Corners that can absorb orientation fixes.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Corner orientation array with specified corners oriented.

    """
    if rng is None:
        rng = DEFAULT_RNG
    return orient_pieces(
        co, corners, buffer_corners or [], CORNER_MODULUS, rng,
    )


def disorient_corners(
        co: Orientation,
        corners: Permutation,
        buffer_corners: Permutation | None = None,
        rng: Random | None = None,
) -> Orientation:
    """
    Ensure specified corners are NOT in solved orientation (co != 0).

    Uses buffer corners to maintain sum(co) % 3 == 0.

    Args:
        co: Current corner orientation array.
        corners: Indices of corners to disorient.
        buffer_corners: Corners that can absorb orientation fixes.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Corner orientation array with specified corners disoriented.

    """
    if rng is None:
        rng = DEFAULT_RNG

    co = co.copy()
    buffer_corners = buffer_corners or []

    # Disorient specified corners
    total_twist = 0
    for idx in corners:
        if co[idx] == 0:
            # Make it non-zero (1 or 2)
            twist = rng.choice([1, 2])
            co[idx] = twist
            total_twist += twist

    # Fix constraint using buffer
    if total_twist % CORNER_MODULUS != 0:
        if buffer_corners:
            victim = rng.choice(buffer_corners)
            co[victim] = (co[victim] - total_twist) % CORNER_MODULUS
        elif corners:  # pragma: no branch
            # No buffer - adjust one corner to fix constraint
            # This may result in re-solving the corner if it's the only one
            victim = rng.choice(corners)
            co[victim] = (co[victim] - total_twist) % CORNER_MODULUS

    return co


def orient_edges(
        eo: Orientation,
        edges: Permutation,
        buffer_edges: Permutation | None = None,
        rng: Random | None = None,
) -> Orientation:
    """
    Orient specified edges to solved orientation (eo=0).

    Uses buffer edges to maintain sum(eo) % 2 == 0.

    Args:
        eo: Current edge orientation array.
        edges: Indices of edges to orient.
        buffer_edges: Edges that can absorb orientation fixes.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Edge orientation array with specified edges oriented.

    """
    if rng is None:
        rng = DEFAULT_RNG
    return orient_pieces(eo, edges, buffer_edges or [], EDGE_MODULUS, rng)


def disorient_edges(
        eo: Orientation,
        edges: Permutation,
        buffer_edges: Permutation | None = None,
        rng: Random | None = None,
) -> Orientation:
    """
    Ensure specified edges are NOT in solved orientation (eo != 0).

    Uses buffer edges to maintain sum(eo) % 2 == 0.

    Args:
        eo: Current edge orientation array.
        edges: Indices of edges to disorient.
        buffer_edges: Edges that can absorb orientation fixes.
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Edge orientation array with specified edges disoriented.

    """
    if rng is None:
        rng = DEFAULT_RNG

    eo = eo.copy()
    buffer_edges = buffer_edges or []

    # Disorient specified edges
    total_flips = 0
    for idx in edges:
        if eo[idx] == 0:
            eo[idx] = 1
            total_flips += 1

    # Fix constraint using buffer
    if total_flips % EDGE_MODULUS != 0:
        if buffer_edges:
            victim = rng.choice(buffer_edges)
            eo[victim] = (eo[victim] + 1) % EDGE_MODULUS
        elif edges:  # pragma: no branch
            # No buffer - unflip one edge
            victim = rng.choice(edges)
            eo[victim] = 0

    return eo


def free_buffers(
        buffers: Permutation,
        constrained: Permutation,
) -> Permutation:
    """
    Keep the buffer pieces that no constraint holds.

    A buffer piece is moved or twisted after the constraints are met,
    so one that is also constrained would see its constraint undone.

    Args:
        buffers: Indices of the buffer pieces.
        constrained: Indices of the pieces under a constraint.

    Returns:
        The buffer indices absent from constrained, in their order.

    """
    return [piece for piece in buffers if piece not in constrained]


def repair_derangement(
        perm: Permutation,
        orient: Orientation,
        solved: Permutation,
        deranged: Permutation,
        rng: Random,
) -> None:
    """
    Move in place the deranged pieces left at home for want of a buffer.

    Args:
        perm: Permutation array (cp or ep).
        orient: Orientation array (co or eo).
        solved: Indices of the pieces to keep solved.
        deranged: Indices of the pieces that must not be solved.
        rng: Random number generator.

    Raises:
        InvalidPieceSpecError: If every other piece must stay solved.

    """
    for idx in deranged:
        if perm[idx] != idx:
            continue
        partners = free_buffers(list(range(len(perm))), [*solved, idx])
        if not partners:
            msg = f'{UNSATISFIABLE}a piece to derange has no free slot'
            raise InvalidPieceSpecError(msg)
        # Out of its slot, idx solves neither this slot nor the other one
        swap_pieces(perm, orient, idx, rng.choice(partners))


def list_free_swaps(
        perm: Permutation,
        solved: Permutation,
        deranged: Permutation,
) -> list[tuple[int, int]]:
    """
    List the swaps of two pieces that break no position constraint.

    Args:
        perm: Permutation array (cp or ep).
        solved: Indices of the pieces to keep solved.
        deranged: Indices of the pieces that must not be solved.

    Returns:
        The pairs of indices that can be swapped.

    """
    return [
        (idx_a, idx_b)
        for idx_a, idx_b in combinations(
            free_buffers(list(range(len(perm))), solved), 2,
        )
        if (idx_a not in deranged or perm[idx_b] != idx_a)
        and (idx_b not in deranged or perm[idx_a] != idx_b)
    ]


# ruff: ignore[too-many-parameters, too-many-positional-parameters]
def repair_parity(
        cp: Permutation,
        co: Orientation,
        ep: Permutation,
        eo: Orientation,
        corner_swaps: list[tuple[int, int]],
        edge_swaps: list[tuple[int, int]],
        rng: Random,
) -> None:
    """
    Match in place the parities left apart for want of two buffers.

    Args:
        cp: Corner permutations.
        co: Corner orientations.
        ep: Edge permutations.
        eo: Edge orientations.
        corner_swaps: Pairs of corners that can be swapped.
        edge_swaps: Pairs of edges that can be swapped.
        rng: Random number generator.

    Raises:
        InvalidPieceSpecError: If no pair can be swapped.

    """
    if compute_parity(cp) == compute_parity(ep):
        return

    swaps = [
        *((cp, co, *pair) for pair in corner_swaps),
        *((ep, eo, *pair) for pair in edge_swaps),
    ]
    if not swaps:
        msg = f'{UNSATISFIABLE}the parity cannot be fixed'
        raise InvalidPieceSpecError(msg)

    swap_pieces(*rng.choice(swaps))


def repair_disorientation(
        orient: Orientation,
        oriented: Permutation,
        disoriented: Permutation,
        modulus: int,
        rng: Random,
) -> None:
    """
    Twist in place the disoriented piece left oriented without a buffer.

    The opposite twist goes to an unconstrained piece, or to another
    disoriented one that stays so.

    Args:
        orient: Orientation array (co or eo), its sum being valid.
        oriented: Indices of the pieces to keep oriented.
        disoriented: Indices of the pieces that must not be oriented.
        modulus: Constraint modulus (3 for corners, 2 for edges).
        rng: Random number generator.

    Raises:
        InvalidPieceSpecError: If no piece can take the opposite twist.

    """
    for idx in disoriented:
        if orient[idx] != 0:
            continue
        others = free_buffers(
            list(range(len(orient))), oriented + disoriented,
        ) or free_buffers(disoriented, [idx])
        twists = [
            (other, twist)
            for other in others
            for twist in range(1, modulus)
            if other not in disoriented
            or (orient[other] - twist) % modulus != 0
        ]
        if not twists:
            msg = f'{UNSATISFIABLE}the orientations cannot be balanced'
            raise InvalidPieceSpecError(msg)
        other, twist = rng.choice(twists)
        orient[idx] = twist
        orient[other] = (orient[other] - twist) % modulus


# ruff: ignore[too-many-parameters, too-many-locals]
# ruff: ignore[too-many-positional-parameters]
def scramble_with_piece_constraints(
        solve_corners: str = '',
        solve_edges: str = '',
        orient_corners_spec: str = '',
        orient_edges_spec: str = '',
        derange_corners: str = '',
        derange_edges: str = '',
        disorient_corners_spec: str = '',
        disorient_edges_spec: str = '',
        buffer_corners: str = 'D',
        buffer_edges: str = 'E',
        rng: Random | None = None,
) -> Algorithm:
    """
    Generate scramble with fine-grained piece-level constraints.

    This function provides maximum control over cube state by allowing you to
    specify exactly which pieces should be solved, oriented, or scrambled.

    The buffers are a preference: a buffer piece that is also constrained
    is spared, and when no buffer is left, any piece whose constraint
    allows it absorbs the fix.

    Args:
        solve_corners: Corners to place in solved positions, oriented
            unless disorient_corners_spec names them too
            (e.g., "U", "URF UBR").
        solve_edges: Edges to place in solved positions, oriented
            unless disorient_edges_spec names them too
            (e.g., "U", "UR UF").
        orient_corners_spec: Corners to orient correctly
            (e.g., "all", "U").
        orient_edges_spec: Edges to orient correctly (e.g., "all", "D").
        derange_corners: Corners that must NOT be in solved positions.
        derange_edges: Edges that must NOT be in solved positions.
        disorient_corners_spec: Corners that must NOT be correctly
            oriented.
        disorient_edges_spec: Edges that must NOT be correctly oriented.
        buffer_corners: Corners to use first as buffers for fixing
            constraints (default "D").
        buffer_edges: Edges to use first as buffers for fixing
            constraints (default "E").
        rng: Random number generator (uses DEFAULT_RNG if None).

    Returns:
        Algorithm scramble satisfying the specified constraints.

    Raises:
        InvalidPieceSpecError: If a piece name is not recognized, or if
            no cube satisfies the constraints: a piece both solved and
            deranged, or both oriented and disoriented, or too few
            pieces left free to derange a piece, fix the parity or
            balance the orientations.

    Examples:
        >>> # PLL-like state: U layer permuted, all pieces oriented
        >>> scramble_with_piece_constraints(
        ...     orient_corners_spec="all",
        ...     orient_edges_spec="all",
        ...     buffer_corners="D",
        ...     buffer_edges="E"
        ... )

        >>> # F2L solved, last layer scrambled
        >>> scramble_with_piece_constraints(
        ...     solve_corners="D",
        ...     solve_edges="D E",
        ...     buffer_corners="U",
        ...     buffer_edges="U"
        ... )

        >>> # ZBLL-like: Last layer oriented
        >>> scramble_with_piece_constraints(
        ...     orient_corners_spec="U",
        ...     orient_edges_spec="U",
        ...     buffer_corners="D",
        ...     buffer_edges="E"
        ... )

    """
    if rng is None:
        rng = DEFAULT_RNG

    # Start with solved state
    cp = SOLVED_CP.copy()
    co = SOLVED_CO.copy()
    ep = SOLVED_EP.copy()
    eo = SOLVED_EO.copy()

    # Parse piece specifications
    solve_corners_list = (
        parse_piece_spec(solve_corners, 'corner') if solve_corners else []
    )
    solve_edges_list = (
        parse_piece_spec(solve_edges, 'edge') if solve_edges else []
    )
    derange_corners_list = (
        parse_piece_spec(derange_corners, 'corner') if derange_corners else []
    )
    derange_edges_list = (
        parse_piece_spec(derange_edges, 'edge') if derange_edges else []
    )
    orient_corners_list = (
        parse_piece_spec(orient_corners_spec, 'corner')
        if orient_corners_spec else []
    )
    orient_edges_list = (
        parse_piece_spec(orient_edges_spec, 'edge')
        if orient_edges_spec else []
    )
    disorient_corners_list = (
        parse_piece_spec(disorient_corners_spec, 'corner')
        if disorient_corners_spec else []
    )
    disorient_edges_list = (
        parse_piece_spec(disorient_edges_spec, 'edge')
        if disorient_edges_spec else []
    )
    buffer_corners_list = parse_piece_spec(buffer_corners, 'corner')
    buffer_edges_list = parse_piece_spec(buffer_edges, 'edge')

    # A constrained piece stops being a buffer: the position steps
    # spare the solved and deranged ones, the orientation steps the
    # solved, oriented and disoriented ones.
    position_corners = free_buffers(
        buffer_corners_list, solve_corners_list + derange_corners_list,
    )
    position_edges = free_buffers(
        buffer_edges_list, solve_edges_list + derange_edges_list,
    )
    orientation_corners = free_buffers(
        buffer_corners_list,
        solve_corners_list + orient_corners_list + disorient_corners_list,
    )
    orientation_edges = free_buffers(
        buffer_edges_list,
        solve_edges_list + orient_edges_list + disorient_edges_list,
    )

    if (
            set(solve_corners_list) & set(derange_corners_list)
            or set(solve_edges_list) & set(derange_edges_list)
            or set(orient_corners_list) & set(disorient_corners_list)
            or set(orient_edges_list) & set(disorient_edges_list)
    ):
        msg = f'{UNSATISFIABLE}a piece is under two opposite ones'
        raise InvalidPieceSpecError(msg)

    # Step 1: Handle position constraints (solve/derange)
    # First, scramble everything that's not explicitly solved
    all_corners_set = set(SOLVED_CP)
    all_edges_set = set(SOLVED_EP)

    # Pieces to scramble = all pieces - (solve pieces + buffer pieces)
    scramble_corners = list(
        all_corners_set - set(solve_corners_list) - set(position_corners),
    )
    scramble_edges = list(
        all_edges_set - set(solve_edges_list) - set(position_edges),
    )

    # Scramble non-solved pieces. Uses derange_pieces rather than a plain
    # random permutation: for a "scramble" spec, pieces landing back in
    # their solved position defeats the purpose, so no fixed point is
    # intentional here (this is a derangement, not a uniform shuffle).
    if scramble_corners or scramble_edges:
        cp, co, ep, eo = derange_pieces(
            cp, co, ep, eo,
            scramble_corners or [],
            scramble_edges or [],
            position_corners,
            position_edges,
            rng,
        )

    # Arrange solved pieces
    if solve_corners_list or solve_edges_list:
        cp, co, ep, eo = arrange_pieces(
            cp, co, ep, eo,
            solve_corners_list,
            solve_edges_list,
            position_corners,
            position_edges,
            rng,
        )

    # Handle derange constraint (make sure these are NOT solved)
    if derange_corners_list or derange_edges_list:
        cp, co, ep, eo = derange_pieces(
            cp, co, ep, eo,
            derange_corners_list,
            derange_edges_list,
            position_corners,
            position_edges,
            rng,
        )

    # Without enough free buffers, the steps above may leave a deranged
    # piece solved, or the parity wrong
    repair_derangement(cp, co, solve_corners_list, derange_corners_list, rng)
    repair_derangement(ep, eo, solve_edges_list, derange_edges_list, rng)
    repair_parity(
        cp, co, ep, eo,
        list_free_swaps(cp, solve_corners_list, derange_corners_list),
        list_free_swaps(ep, solve_edges_list, derange_edges_list),
        rng,
    )

    # Step 2: Handle orientation constraints
    if orient_corners_list:
        co = orient_corners(co, orient_corners_list, orientation_corners, rng)

    if orient_edges_list:
        eo = orient_edges(eo, orient_edges_list, orientation_edges, rng)

    if disorient_corners_list:
        co = disorient_corners(
            co, disorient_corners_list, orientation_corners, rng,
        )
        repair_disorientation(
            co, solve_corners_list + orient_corners_list,
            disorient_corners_list, CORNER_MODULUS, rng,
        )

    if disorient_edges_list:
        eo = disorient_edges(
            eo, disorient_edges_list, orientation_edges, rng,
        )
        repair_disorientation(
            eo, solve_edges_list + orient_edges_list,
            disorient_edges_list, EDGE_MODULUS, rng,
        )

    return cubies_to_scramble((cp, co, ep, eo))

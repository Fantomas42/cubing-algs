"""Slice move expansion and contraction transformations."""
from collections.abc import Callable
from collections.abc import Sequence

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import MAX_ITERATIONS
from cubing_algs.constants import RESLICE_E_MOVES
from cubing_algs.constants import RESLICE_M_MOVES
from cubing_algs.constants import RESLICE_MOVES
from cubing_algs.constants import RESLICE_S_MOVES
from cubing_algs.constants import RESLICE_THRESHOLD
from cubing_algs.constants import UNSLICE_ROTATION_MOVES
from cubing_algs.constants import UNSLICE_WIDE_MOVES
from cubing_algs.move import Move
from cubing_algs.transform.utils import expand_moves


def unslice_wide_3x3x3_moves(old_moves: Algorithm) -> Algorithm:
    """
    Convert slice moves to wide moves.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        old_moves: Algorithm to process.

    Returns:
        Algorithm with slice moves converted to wide moves.

    """
    return expand_moves(old_moves, UNSLICE_WIDE_MOVES)


def unslice_rotation_3x3x3_moves(old_moves: Algorithm) -> Algorithm:
    """
    Convert slice moves to outer face and rotation moves.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        old_moves: Algorithm to process.

    Returns:
        Algorithm with slice moves converted to face and rotation moves.

    """
    return expand_moves(old_moves, UNSLICE_ROTATION_MOVES)


def try_match_pattern(
        pattern: str,
        config: dict[str, list[str]]) -> list[str] | None:
    """
    Try to match a pattern against the config, checking both the original
    pattern and its normalized (sorted) form.

    Args:
        pattern: Move pattern string to match.
        config: Configuration dictionary mapping patterns to replacements.

    Returns:
        List of replacement move strings if match found, None otherwise.

    """
    # First try exact match
    if pattern in config:
        return config[pattern]

    # Try normalized match (sorted alphabetically).
    # Config keys must be in sorted order.
    moves = pattern.split()
    normalized = ' '.join(sorted(moves))

    return config.get(normalized)


def is_within_threshold(
        moves_to_check: list[Move],
        threshold: int) -> bool:
    """
    Check if consecutive moves are within the threshold time.

    Returns True if threshold is 0, or if all consecutive moves
    are within the threshold time.

    Notes:
        Algorithms are either fully timed or fully untimed,
        mixed timing does not occur.

    Args:
        moves_to_check: List of moves to check.
        threshold: Maximum allowed time difference between consecutive moves.

    Returns:
        True if moves are within threshold, False otherwise.

    """
    if not threshold:
        return True

    for i in range(len(moves_to_check) - 1):
        current = moves_to_check[i]
        next_move = moves_to_check[i + 1]
        if (
            current.is_timed
            and next_move.is_timed
            and next_move.timed - current.timed > threshold
        ):
            return False

    return True


def try_match_n_moves(
        old_moves: Sequence[Move],
        start_index: int,
        n: int,
        config: dict[str, list[str]],
        threshold: int) -> list[str] | None:
    """
    Try to match n consecutive moves starting at start_index.

    Returns the matched replacement moves if found, None otherwise.

    Args:
        old_moves: Algorithm to search in.
        start_index: Index to start matching from.
        n: Number of consecutive moves to match.
        config: Configuration dictionary mapping patterns to replacements.
        threshold: Maximum time difference between consecutive moves.

    Returns:
        List of replacement move strings if match found, None otherwise.

    """
    if start_index + n > len(old_moves):
        return None

    moves_to_check = [old_moves[i] for i in range(start_index, start_index + n)]

    if not is_within_threshold(moves_to_check, threshold):
        return None

    pattern = ' '.join(str(move.untimed) for move in moves_to_check)
    return try_match_pattern(pattern, config)


def reslice(
        old_moves: Sequence[Move],
        config: dict[str, list[str]],
        max_depth: int = MAX_ITERATIONS,
        threshold: int = 0,
        pattern_lengths: tuple[int, ...] = (3, 2),
) -> Algorithm:
    """
    Convert move combinations back to slice moves using configuration.

    Patterns are matched in an order-independent way, so the config only
    needs to store one canonical ordering of each pattern.

    Args:
        old_moves: Algorithm to process.
        config: Configuration mapping move patterns to slice moves.
        max_depth: Maximum number of reslicing iterations.
        threshold: Maximum time difference for grouping moves.
        pattern_lengths: Tuple of pattern lengths to try matching.

    Returns:
        Algorithm with move combinations converted to slice moves.

    """
    if max_depth <= 0:
        return Algorithm(old_moves)

    i = 0
    moves: list[Move] = []
    changed = False

    while i < len(old_moves):
        # Try pattern lengths in the specified order
        for pattern_length in pattern_lengths:
            matched = try_match_n_moves(
                old_moves, i, pattern_length, config, threshold,
            )
            if matched:
                moves.extend(
                    Move(move + old_moves[i].time)
                    for move in matched
                )
                changed = True
                i += pattern_length
                break
        else:
            # No pattern matched, just add the current move
            moves.append(old_moves[i])
            i += 1

    if changed:
        return reslice(
            moves, config,
            max_depth - 1,
            threshold,
            pattern_lengths,
        )

    return Algorithm(moves)


def reslice_m_3x3x3_moves(old_moves: Algorithm) -> Algorithm:
    """
    Convert move combinations back to M slice moves.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        old_moves: Algorithm to process.

    Returns:
        Algorithm with M-slice move patterns consolidated.

    """
    return reslice(old_moves, RESLICE_M_MOVES)


def reslice_s_3x3x3_moves(old_moves: Algorithm) -> Algorithm:
    """
    Convert move combinations back to S slice moves.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        old_moves: Algorithm to process.

    Returns:
        Algorithm with S-slice move patterns consolidated.

    """
    return reslice(old_moves, RESLICE_S_MOVES)


def reslice_e_3x3x3_moves(old_moves: Algorithm) -> Algorithm:
    """
    Convert move combinations back to E slice moves.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        old_moves: Algorithm to process.

    Returns:
        Algorithm with E-slice move patterns consolidated.

    """
    return reslice(old_moves, RESLICE_E_MOVES)


def reslice_3x3x3_moves(old_moves: Algorithm) -> Algorithm:
    """
    Convert move combinations back to all slice moves.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        old_moves: Algorithm to process.

    Returns:
        Algorithm with all slice move patterns consolidated.

    """
    return reslice(old_moves, RESLICE_MOVES)


def timed_reslicer(
        config: dict[str, list[str]],
        threshold: int,
        pattern_lengths: tuple[int, ...],
) -> Callable[[Algorithm], Algorithm]:
    """
    Create a reslicing function bound to a table and timing constraints.

    Args:
        config: Reslicing table mapping move patterns to slice moves.
        threshold: Maximum time difference for grouping moves.
        pattern_lengths: Tuple of pattern lengths to try matching.

    Returns:
        Function that applies the table with timing constraints.

    """

    def reslice_timed(old_moves: Algorithm) -> Algorithm:
        return reslice(
            old_moves, config,
            threshold=threshold,
            pattern_lengths=pattern_lengths,
        )

    return reslice_timed


def reslice_m_timed_3x3x3_moves(
        threshold: int = RESLICE_THRESHOLD,
        pattern_lengths: tuple[int, ...] = (3, 2),
) -> Callable[[Algorithm], Algorithm]:
    """
    Create a timed M-slice reslicing function with configurable threshold.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        threshold: Maximum time difference for grouping moves.
        pattern_lengths: Tuple of pattern lengths to try matching.

    Returns:
        Function that applies M-slice reslicing with timing constraints.

    """
    return timed_reslicer(RESLICE_M_MOVES, threshold, pattern_lengths)


def reslice_s_timed_3x3x3_moves(
        threshold: int = RESLICE_THRESHOLD,
        pattern_lengths: tuple[int, ...] = (3, 2),
) -> Callable[[Algorithm], Algorithm]:
    """
    Create a timed S-slice reslicing function with configurable threshold.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        threshold: Maximum time difference for grouping moves.
        pattern_lengths: Tuple of pattern lengths to try matching.

    Returns:
        Function that applies S-slice reslicing with timing constraints.

    """
    return timed_reslicer(RESLICE_S_MOVES, threshold, pattern_lengths)


def reslice_e_timed_3x3x3_moves(
        threshold: int = RESLICE_THRESHOLD,
        pattern_lengths: tuple[int, ...] = (3, 2),
) -> Callable[[Algorithm], Algorithm]:
    """
    Create a timed E-slice reslicing function with configurable threshold.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        threshold: Maximum time difference for grouping moves.
        pattern_lengths: Tuple of pattern lengths to try matching.

    Returns:
        Function that applies E-slice reslicing with timing constraints.

    """
    return timed_reslicer(RESLICE_E_MOVES, threshold, pattern_lengths)


def reslice_timed_3x3x3_moves(
        threshold: int = RESLICE_THRESHOLD,
        pattern_lengths: tuple[int, ...] = (3, 2),
) -> Callable[[Algorithm], Algorithm]:
    """
    Create a timed reslicing function
    for all slice moves with configurable threshold.

    Valid on a 3x3x3 only: the table holds 3x3x3 equivalences, and
    on a bigger cube the result may reach another state.

    Args:
        threshold: Maximum time difference for grouping moves.
        pattern_lengths: Tuple of pattern lengths to try matching.

    Returns:
        Function that applies reslicing for all slices with timing constraints.

    """
    return timed_reslicer(RESLICE_MOVES, threshold, pattern_lengths)

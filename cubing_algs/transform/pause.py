"""Pause insertion and removal transformations for timed algorithms."""
from collections.abc import Callable

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import MAX_PAUSES_PER_GAP
from cubing_algs.constants import PAUSE_CHAR
from cubing_algs.move import Move


def unpause_moves(old_moves: Algorithm) -> Algorithm:
    """
    Remove all pause moves from an algorithm.

    Args:
        old_moves: The algorithm to process.

    Returns:
        A new Algorithm with all pause moves removed.

    """
    moves: list[Move] = [move for move in old_moves if not move.is_pause]

    return Algorithm(moves)


def pause_moves(
        speed: int = 200, factor: int = 2,
        *, multiple: bool = False,
) -> Callable[[Algorithm], Algorithm]:
    """
    Create a configurable pause_moves function.

    Args:
        speed: Base speed threshold in milliseconds.
        factor: Multiplier for the speed threshold.
        multiple: If True, insert multiple pauses for long delays,
            at most MAX_PAUSES_PER_GAP between two moves.

    Returns:
        A function that inserts pause moves into timed algorithms.

    Raises:
        ValueError: If the threshold (speed * factor) is not positive.

    """
    if speed * factor <= 0:
        msg = (
            f'Pause threshold must be positive, got speed={ speed } '
            f'and factor={ factor }'
        )
        raise ValueError(msg)

    def insert_pauses(old_moves: Algorithm) -> Algorithm:
        if not old_moves:
            return old_moves

        if any(not m.is_timed for m in old_moves):
            return old_moves

        moves: list[Move] = []
        threshold = speed * factor

        previous_time = old_moves[0].timed
        assert previous_time is not None  # ruff: ignore[assert]
        for move in old_moves:
            time = move.timed
            assert time is not None  # ruff: ignore[assert]
            delta = time - previous_time

            if delta > threshold:
                if multiple:
                    occurrences = min(
                        int(delta / threshold), MAX_PAUSES_PER_GAP,
                    )
                    offset = (delta - (threshold * occurrences)) / 2

                    for i in range(occurrences):
                        new_time = int(
                            previous_time + offset + (
                                (i + 1) * threshold
                            ),
                        )
                        moves.append(
                            Move(
                                f'{ PAUSE_CHAR }@{ new_time }',
                            ),
                        )
                    moves.append(move)
                else:
                    offset = int(delta / 2)

                    moves.extend(
                        [
                            Move(f'{ PAUSE_CHAR }@{ time - offset }'),
                            move,
                        ],
                    )
            else:
                moves.append(move)
            previous_time = time

        return Algorithm(moves)

    return insert_pauses

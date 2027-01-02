"""Color the triggers of an algorithm, written in a terminal."""
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING
from typing import Final

from cubing_algs.annotations import RegexPattern
from cubing_algs.display.vcube import color_support
from cubing_algs.ergonomics import find_trigger_patterns
from cubing_algs.parsing import parse_moves
from cubing_algs.triggers import TRIGGER_PATTERNS
from cubing_algs.triggers import TriggerMatch

if TYPE_CHECKING:
    from cubing_algs.algorithm import Algorithm  # pragma: no cover

RESET: Final[str] = '\x1b[0m'
UNDERLINE: Final[str] = '\x1b[4m'

# The slot triggers are everywhere: not in bold, they leave the others stand
# out.
SLOT_INK: Final[str] = '\x1b[38;5;79m'

# One ink per trigger, those built on one another in close shades: the sexy
# moves are red, the sledgehammers blue, both together purple, and the sunes
# yellow.
TRIGGER_INKS: Final[dict[str, str]] = {
    'Sexy Move': '\x1b[1;38;5;167m',
    'Double Sexy': '\x1b[1;38;5;174m',
    'Triple Sexy': '\x1b[1;38;5;131m',
    'Wide Sexy': '\x1b[1;38;5;181m',
    'Sexy + Sledge': '\x1b[1;38;5;135m',
    'Sledgehammer': '\x1b[1;38;5;39m',
    'Hedgeslammer': '\x1b[1;38;5;117m',
    'Sune': '\x1b[1;38;5;185m',
    'Sune Trigger': '\x1b[1;38;5;143m',
    'Anti-Sune': '\x1b[1;38;5;214m',
    'Sane Trigger': '\x1b[1;38;5;222m',
    'T-Perm Trigger': '\x1b[1;38;5;107m',
    'Niklas': '\x1b[1;38;5;213m',
    'Slot Extract': SLOT_INK,
    'Slot Insert': SLOT_INK,
    'Slot Extended': SLOT_INK,
}

# The moves found between the brackets and separators of a commutator.
MOVES_RUN: Final[RegexPattern] = re.compile(
    r'[^\[\],:\s]+(?: +[^\[\],:\s]+)*',
)


def find_triggers(algorithm: 'Algorithm') -> list[TriggerMatch]:
    """
    Find the triggers of an algorithm, from the first to the last.

    Args:
        algorithm: The algorithm.

    Returns:
        The triggers in their order, whose indexes leave the pauses out.

    """
    return sorted(
        find_trigger_patterns(algorithm),
        key=lambda match: match.start_index,
    )


def highlight_algorithm(algorithm: 'Algorithm') -> str:
    """
    Write an algorithm with its triggers colored.

    The moves are written as they are. Of two triggers of the same color
    following each other, the second is underlined.

    Args:
        algorithm: The algorithm to write.

    Returns:
        The algorithm with ANSI colors, or without any when the terminal
        has none.

    """
    moves = [str(move) for move in algorithm]

    if not color_support():
        return ' '.join(moves)

    places = [
        place for place, move in enumerate(algorithm) if not move.is_pause
    ]
    parts: list[str] = []
    written = 0
    previous = ''

    for match in find_triggers(algorithm):
        start = places[match.start_index]
        end = places[match.end_index] + 1
        ink = TRIGGER_INKS[match.pattern.name]

        if start > written:
            parts.extend(moves[written:start])
            previous = ''

        if ink == previous:
            ink += UNDERLINE

        parts.append(f'{ ink }{ " ".join(moves[start:end]) }{ RESET }')
        written = end
        previous = ink

    return ' '.join([*parts, *moves[written:]])


def highlight_notation(notation: str) -> str:
    """
    Color the triggers of a commutator and conjugate notation.

    Args:
        notation: The notation, e.g. ``[F: [R, U]]``. No trigger goes
            over a bracket or a separator.

    Returns:
        The notation with ANSI colors, or as it is when the terminal has
        none.

    """
    return MOVES_RUN.sub(
        lambda run: highlight_algorithm(parse_moves(run[0])), notation,
    )


def trigger_legend(algorithms: Iterable['Algorithm']) -> list[str]:
    """
    Name the triggers of several algorithms, with their moves, in color.

    Args:
        algorithms: The algorithms.

    Returns:
        One line per trigger, none without any trigger or any color.

    """
    if not color_support():
        return []

    found = {
        match.pattern.name
        for algorithm in algorithms
        for match in find_triggers(algorithm)
    }

    width = max(map(len, found), default=0)

    return [
        f'{ pattern.name:<{ width }}  '
        f'{ TRIGGER_INKS[pattern.name] }{ pattern.moves }{ RESET }'
        for pattern in TRIGGER_PATTERNS
        if pattern.name in found
    ]

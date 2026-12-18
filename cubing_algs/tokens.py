"""
Cutting a text of moves into tokens, in a time linear in its length.

MOVE_SPLIT says what a move is. Alone, it goes over a run of digits and
hyphens once from each of its characters when no move follows the run:
its time grows with the square of the length of the run. These functions
cut as it does, and go over such a run once.
"""
import re

from cubing_algs.annotations import RegexPattern
from cubing_algs.constants import MOVE_SPLIT

# A run long enough for its square to be felt: no layer number comes near
LONG_RUN: RegexPattern = re.compile(r'[\d-]{64}')

# A move, or a whole run of digits and hyphens that no move follows: as
# no move starts inside such a run either, it is stepped over at once
MOVE_OR_RUN: RegexPattern = re.compile(MOVE_SPLIT.pattern + r'|[\d-]+')


def split_tokens(text: str) -> list[str]:
    """
    Cut a text as MOVE_SPLIT.split does.

    Args:
        text: The text to cut.

    Returns:
        The text found before, between and after the moves, at the even
        positions, empty where there is none, and the moves themselves
        at the odd ones.

    """
    if not LONG_RUN.search(text):
        return MOVE_SPLIT.split(text)

    tokens = []
    position = 0
    for match in MOVE_OR_RUN.finditer(text):
        if match[1]:
            tokens += [text[position:match.start()], match[1]]
            position = match.end()

    return [*tokens, text[position:]]


def count_moves(text: str) -> int:
    """
    Count the moves of a text, as MOVE_SPLIT finds them.

    Args:
        text: The text to read.

    Returns:
        The number of moves.

    """
    return len(split_tokens(text)) // 2

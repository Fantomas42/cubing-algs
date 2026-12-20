"""
Utilities for expanding parenthesis notation in cube algorithms.

This module handles expansion of:
- Multipliers: (R U)3 → R U R U R U
- Inversions: (R U)' → U' R'
- Combined: (R U)3' → U' R' U' R' U' R'
"""
import re

from cubing_algs.annotations import RegexPattern
from cubing_algs.budget import expansion_budget
from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.tokens import count_moves
from cubing_algs.transform.invert import invert_moves

PARENTHESIS_PATTERN: RegexPattern = re.compile(r'([()])')

# The modifiers each pass expands, read right after a parenthesis: the
# inverted multipliers, then any multiplier, the inversions last. The
# order shows when a group leaves nothing: "(R)2()1''" reads "(R)2'" first.
MODIFIER_PASSES: tuple[RegexPattern, ...] = (
    re.compile(r"(\d+)(')"),
    re.compile(r"(\d+)('?)"),
    re.compile(r"(?=[\d'])(\d*)('?)"),
)

# What would modify the parenthesis or the move it directly follows
MODIFIER_START: RegexPattern = re.compile(r"[\d']")

# Longest multiplier read, leading zeros aside: a longer one would
# always add more than MAX_EXPANDED_MOVES moves.
MAX_MULTIPLIER_DIGITS = 5


def apply_multiplier(content: str, multiplier: int) -> str:
    """
    Apply multiplier to content.

    Returns:
        Content repeated multiplier times, joined with spaces.

    """
    if multiplier > 0:
        return ' '.join([content] * multiplier)
    return ''


def read_multiplier(digits: str) -> int:
    """
    Read a multiplier, refusing one too long before converting it.

    Returns:
        The multiplier.

    Raises:
        InvalidMoveError: If the multiplier has more than
            MAX_MULTIPLIER_DIGITS digits, leading zeros aside.

    """
    digits = digits.lstrip('0') or '0'
    if len(digits) > MAX_MULTIPLIER_DIGITS:
        msg = f'Multiplier of { len(digits) } digits is too long'
        raise InvalidMoveError(msg)
    return int(digits)


def apply_inversion(old_moves: str) -> str:
    """
    Apply inversion to content.

    Returns:
        Content with moves reversed and each move inverted.

    """
    # ruff: ignore[import-outside-top-level]
    from cubing_algs.parsing import parse_moves

    algo = parse_moves(old_moves, trust_input=False)

    return str(algo.transform(invert_moves))


def append_text(pieces: list[str], text: str) -> None:
    """
    Append a text to the pieces of another one.

    The first piece holds all that a modifier can be read from: as long
    as it is empty or made of digits, what follows may complete it.

    Args:
        pieces: The pieces, at least one, changed in place.
        text: The text to append.

    """
    if not pieces[0] or pieces[0].isdecimal():
        pieces[0] += text
    else:
        pieces.append(text)


def join_group(texts: list[list[str]]) -> str:
    """
    Join what a group holds, the groups without modifier in it included.

    The parentheses of these become spaces, as cleaning does, so that
    their content never modifies what it follows.

    Args:
        texts: The pieces of the texts between the parentheses found from
            the one opening the group to the one closing it.

    Returns:
        The content of the group, without any parenthesis.

    """
    parts = (''.join(pieces).strip() for pieces in texts)

    return ' '.join(part for part in parts if part)


def expand_parenthesis_multipliers_and_inversions(moves: str) -> str:
    """
    Expand parenthesis multipliers and inversions.

    Handles three patterns:
    - (R U)3 - repeat 3 times
    - (R U)' - invert (reverse and invert each move)
    - (R U)3' - repeat 3 times then invert

    Parentheses without modifiers are left as-is (to be removed by cleaning),
    unless a group with a modifier holds them: it expands without them.
    Handles nested parentheses from inside out.

    The string is read once per kind of modifier, left to right: each
    group is expanded when it closes, inside the text that holds it.

    Args:
        moves: A string containing move sequences with parenthesis modifiers.

    Returns:
        The expanded move string with all modifiers resolved.

    Raises:
        InvalidMoveError: If a multiplier is too long, if the
            multipliers add more than MAX_EXPANDED_MOVES moves, or if
            the groups copy more text than the budget of the whole text
            allows, before they are expanded.

    Examples:
        "(R U R' U')3" -> "R U R' U' R U R' U' R U R' U'"
        "(R U)'" -> "U' R'"
        "(R U R' U')3'" -> "U R U' R' U R U' R' U R U' R'"
        "((R U)2)3" -> "R U R U R U R U R U R U" (6 times total)
        "((R U) F)2" -> "R U F R U F"

    """
    if '(' not in moves:
        return moves.strip()

    result = moves
    # Moves added by the multipliers so far, net of those removed
    added = 0

    with expansion_budget(moves) as budget:
        for pattern in MODIFIER_PASSES:
            # Only the last pass leaves no modifier unread inside a group
            is_last_pass = pattern is MODIFIER_PASSES[-1]
            head, *rest = PARENTHESIS_PATTERN.split(result)
            # The parentheses left as text, the pieces of what follows each,
            # and where the group that each one closes starts
            parentheses = ['']
            texts = [[head]]
            starts: list[int | None] = [None]
            # Where the groups still open start, the outermost first
            opened: list[int] = []

            for parenthesis, text in zip(rest[::2], rest[1::2], strict=True):
                start = None
                if parenthesis == '(':
                    opened.append(len(parentheses))
                elif opened:
                    start = opened.pop()
                parentheses.append(parenthesis)
                texts.append([text])
                starts.append(start)

                # Expanding a group may complete the modifier of the one
                # before
                while (
                        (start := starts[-1]) is not None
                        and (is_last_pass or start == len(starts) - 2)
                        and (match := pattern.match(texts[-1][0]))
                ):
                    # A modifier not read yet is in the only piece
                    remainder = texts[-1][0][match.end():]
                    content = join_group(texts[start:-1])
                    del parentheses[start:], texts[start:], starts[start:]

                    multiplier = read_multiplier(match[1] or '1')
                    added += count_moves(content) * (multiplier - 1)
                    if added > MAX_EXPANDED_MOVES:
                        msg = (
                            'Multipliers add more than '
                            f'{ MAX_EXPANDED_MOVES } moves'
                        )
                        raise InvalidMoveError(msg)

                    budget.spend((len(content) + 1) * multiplier)

                    expanded = apply_multiplier(content, multiplier)
                    if match[2]:
                        expanded = apply_inversion(expanded)
                    # A layer number stays the one of its move
                    if (
                            MODIFIER_START.match(expanded)
                            and not texts[-1][-1].endswith(' ')
                    ):
                        expanded = f' { expanded }'
                    append_text(texts[-1], expanded + remainder)

            result = ''.join(
                parenthesis + ''.join(pieces)
                for parenthesis, pieces in zip(parentheses, texts, strict=True)
            )

    return result.strip()

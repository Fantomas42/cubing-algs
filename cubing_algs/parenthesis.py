"""
Utilities for expanding parenthesis notation in cube algorithms.

This module handles expansion of:
- Multipliers: (R U)3 → R U R U R U
- Inversions: (R U)' → U' R'
- Combined: (R U)3' → U' R' U' R' U' R'
"""
import re
from re import Match
from typing import Literal

from cubing_algs.annotations import RegexPattern
from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.constants import MOVE_SPLIT
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.transform.invert import invert_moves

# Compiled regex patterns for performance
MULT_INV_PATTERN: RegexPattern = re.compile(r"\(([^()]*)\)(\d+)'")
MULT_PATTERN: RegexPattern = re.compile(r'\(([^()]*)\)(\d+)')
INV_PATTERN: RegexPattern = re.compile(r"\(([^()]*)\)'")

# Longest multiplier read, leading zeros aside: a longer one would
# always add more than MAX_EXPANDED_MOVES moves.
MAX_MULTIPLIER_DIGITS = 5

type ModifierType = Literal['mult_inv', 'mult', 'inv']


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


def find_innermost_parenthesis_with_modifier(
    text: str,
) -> tuple[int, int, ModifierType, Match[str]] | None:
    """
    Find the innermost parenthesis that has a modifier
    (multiplier or inversion).

    Args:
        text: A string potentially containing nested parentheses with modifiers.

    Returns:
        A tuple of (start_index, end_index, modifier_type, match_object),
        where modifier_type is 'mult_inv', 'mult', or 'inv', or None if no
        parenthesis with modifier is found.

    """
    # Try multiplier with inversion: (...)N'
    match = MULT_INV_PATTERN.search(text)
    if match:
        return (match.start(), match.end(), 'mult_inv', match)

    # Try just multiplier: (...)N
    match = MULT_PATTERN.search(text)
    if match:
        return (match.start(), match.end(), 'mult', match)

    # Try just inversion: (...)'
    match = INV_PATTERN.search(text)
    if match:
        return (match.start(), match.end(), 'inv', match)

    return None


def expand_parenthesis_multipliers_and_inversions(moves: str) -> str:
    """
    Expand parenthesis multipliers and inversions.

    Handles three patterns:
    - (R U)3 - repeat 3 times
    - (R U)' - invert (reverse and invert each move)
    - (R U)3' - repeat 3 times then invert

    Parentheses without modifiers are left as-is (to be removed by cleaning).
    Handles nested parentheses from inside out.

    Args:
        moves: A string containing move sequences with parenthesis modifiers.

    Returns:
        The expanded move string with all modifiers resolved.

    Raises:
        InvalidMoveError: If a multiplier is too long, or if the
            multipliers add more than MAX_EXPANDED_MOVES moves, before
            they are expanded.

    Examples:
        "(R U R' U')3" -> "R U R' U' R U R' U' R U R' U'"
        "(R U)'" -> "U' R'"
        "(R U R' U')3'" -> "U R U' R' U R U' R' U R U' R'"
        "((R U)2)3" -> "R U R U R U R U R U R U" (6 times total)

    """
    result = moves
    # Moves added by the multipliers so far, net of those removed
    added = 0

    while True:
        paren_info = find_innermost_parenthesis_with_modifier(result)
        if paren_info is None:
            break

        start, end, modifier_type, match = paren_info

        if modifier_type != 'inv':
            multiplier = read_multiplier(match.group(2))
            added += len(MOVE_SPLIT.findall(match.group(1))) * (multiplier - 1)
            if added > MAX_EXPANDED_MOVES:
                msg = f'Multipliers add more than { MAX_EXPANDED_MOVES } moves'
                raise InvalidMoveError(msg)

        # Extract content and modifier details from the match object
        if modifier_type == 'mult_inv':
            content = match.group(1).strip()
            expanded = apply_inversion(apply_multiplier(content, multiplier))
        elif modifier_type == 'mult':
            content = match.group(1).strip()
            expanded = apply_multiplier(content, multiplier)
        else:  # modifier_type == 'inv'
            content = match.group(1).strip()
            expanded = apply_inversion(content)

        result = result[:start] + expanded + result[end:]

    return result.strip()

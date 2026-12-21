"""
Utilities for parsing and normalizing Rubik's cube algorithm notations.

This module provides functions to clean, validate, and convert
string representations of Rubik's cube algorithms into structured
Algorithm objects.
"""
import logging
import re
from collections.abc import Iterable

from cubing_algs.algorithm import Algorithm
from cubing_algs.budget import expansion_budget
from cubing_algs.commutator_conjugate import expand_commutators_and_conjugates
from cubing_algs.constants import AUF_CHAR
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.move import Move
from cubing_algs.parenthesis import (
    expand_parenthesis_multipliers_and_inversions,
)
from cubing_algs.tokens import split_tokens
from cubing_algs.transform.trim import trim_moves

logger = logging.getLogger(__name__)

APOSTROPHES = {'`': "'", '\u2019': "'"}

APOSTROPHE_CHARS = str.maketrans(APOSTROPHES)

CLEAN_CHARS = str.maketrans({
    **APOSTROPHES,
    '(': ' ', ')': ' ', ':': ' ', ',': ' ', '[': ' ', ']': ' ',
    'm': 'M', 's': 'S', 'e': 'E', 'X': 'x', 'Y': 'y', 'Z': 'z',
})

SPACES = re.compile(r'\s+')


def clean_multiline_and_comments(text: str) -> str:
    """
    Preprocessing of multiline input with comment removal.

    Removes comments starting with // and joins non-empty lines with spaces.

    Args:
        text: Input text potentially containing multiple lines and comments.

    Returns:
        Cleaned single-line text with comments removed.

    """
    if '//' not in text and '\n' not in text:
        return text

    cleaned_parts = [
        line[:line.find('//')] if '//' in line else line
        for line in text.split('\n')
    ]

    return ' '.join(
        part.strip()
        for part in cleaned_parts
        if part.strip()
    )


def clean_moves(moves: str) -> str:
    """
    Normalize and clean a string representation of moves.

    This function standardizes move notation by:
    - Removing whitespace and unnecessary characters
    - Converting alternative notations to standard ones
    - Standardizing the casing of slice moves

    Args:
        moves: A string of moves to clean.

    Returns:
        The cleaned and normalized move string.

    """
    moves = moves.strip().translate(CLEAN_CHARS)

    return SPACES.sub(' ', moves).replace("2'", '2')


def split_moves(moves: str) -> list[Move]:
    """
    Split a string of moves into individual Move objects.

    The boundaries between the moves are those of the MOVE_SPLIT pattern.

    Args:
        moves: A string containing one or more moves.

    Returns:
        A list of Move objects parsed from the string.

    """
    return [
        Move(s)
        for x in split_tokens(moves)
        if (s := x.strip())
    ]


def check_moves(moves: list[Move]) -> bool:
    """
    Validate a list of Move objects.

    Checks that each move has a valid base move, layer, modifier and
    time.
    Logs detailed error messages for any invalid moves found.

    Args:
        moves: A list of Move objects to validate.

    Returns:
        True if all moves are valid, False otherwise.

    """
    for move in moves:
        if not move.is_valid:
            if logger.isEnabledFor(logging.ERROR):  # pragma: no cover
                move_string = ' '.join(str(m) for m in moves)
                if not move.is_valid_move:
                    logger.error(
                        '%r -> %r is not a valid move',
                        move_string, str(move),
                    )
                elif not move.is_valid_modifier:
                    logger.error(
                        '%r -> %r has an invalid modifier',
                        move_string, str(move),
                    )
                elif not move.is_valid_layer:
                    logger.error(
                        '%r -> %r has an invalid layer',
                        move_string, str(move),
                    )
                else:
                    logger.error(
                        '%r -> %r has an invalid time',
                        move_string, str(move),
                    )
            return False

    return True


def parse_moves(
        raw_moves: Iterable[Move | str] | Move | str,
        *,
        trust_input: bool = True,
) -> Algorithm:
    """
    Parse raw move data into an Algorithm object.

    This function handles different input types; it cleans and
    validates them only when trust_input is False:
    - If raw_moves is already an Algorithm, it's returned as-is
    - If raw_moves is a list, its items are joined by spaces into a string
    - Strings are split into moves and converted to an Algorithm;
      with trust_input=False they are first cleaned (backticks, colons,
      2' ...) and the moves are validated
    - Supports multiline input and removes comments starting with //
    - Supports parenthesis inversions (R U)'
    - Supports parenthesis multipliers (R U)3
    - Supports commutators [A, B] and conjugates [A: B]

    Args:
        raw_moves: The moves to parse, as a string, iterable, or Algorithm.
        trust_input: If True, trust the input and skip cleaning
            and validation steps.

    Returns:
        An Algorithm object containing the parsed moves.

    Examples:
        (R U R' U')3 becomes R U R' U' R U R' U' R U R' U'
        (R U R' U')' becomes U R U' R' (inversion)
        (R U R' U')3' becomes U R U' R' U R U' R' U R U' R'
            (multiply then invert)
        [A, B] becomes A B A' B' (commutator)
        [A: B] becomes A B A' (conjugate)
        ([R, U])3 becomes R U R' U' R U R' U' R U R' U'
        ((R U)')2 becomes U' R' U' R' (inversion then multiplier)
        [[R: U], D] becomes R U R' D R U' R' D'
        [F: [U, R]] becomes F U R U' R' F'

        Multiline with comments:

        "R U R' U'  // first part
         D' R D     // second part" becomes R U R' U' D' R D

    Raises:
        InvalidMoveError: If trust_input is False and the input contains
            invalid moves, or if its brackets and parentheses expand
            beyond MAX_EXPANDED_MOVES or the budget of the text.

    """
    if isinstance(raw_moves, Algorithm):
        return raw_moves

    if isinstance(raw_moves, Move) and raw_moves.is_valid:
        return Algorithm([raw_moves])

    if isinstance(raw_moves, str | Move):
        raw_moves_str = str(raw_moves)
    else:
        raw_moves_str = ' '.join(str(m) for m in raw_moves)

    raw_moves_str = clean_multiline_and_comments(raw_moves_str)

    if not trust_input:
        # Before the expansions, whose patterns only read a plain quote
        raw_moves_str = raw_moves_str.translate(APOSTROPHE_CHARS)

    expanded_moves = raw_moves_str
    if '[' in raw_moves_str or '(' in raw_moves_str:
        with expansion_budget(raw_moves_str):
            # First expand commutators/conjugates so modifiers work on
            # simple moves
            expanded_moves = expand_commutators_and_conjugates(expanded_moves)
            # Then expand multipliers and inversions
            expanded_moves = expand_parenthesis_multipliers_and_inversions(
                expanded_moves,
            )

    if not trust_input:
        moves = split_moves(clean_moves(expanded_moves))
    else:
        moves = split_moves(expanded_moves)

    if not trust_input and not check_moves(moves):
        error = f'{ raw_moves!r } contains invalid move'
        raise InvalidMoveError(error)

    return Algorithm(moves)


def parse_moves_last_layer(
        raw_moves: Iterable[Move | str] | Move | str,
        *,
        trust_input: bool = True,
) -> Algorithm:
    """
    Parse moves for last layer (LL) algorithms.

    Similar to parse_moves, but also removes typical setup and restoration
    moves (y and U rotations) from the beginning and end of the algorithm.
    This is useful for standardizing last layer algorithms, which often
    include such moves for convenience.

    Args:
        raw_moves: The moves to parse, as a string, iterable, or Algorithm.
        trust_input: If True, trust the input and skip cleaning
            and validation steps.

    Returns:
        An Algorithm with leading/trailing y and U moves removed.

    """
    algo = parse_moves(raw_moves, trust_input=trust_input)

    return algo.transform(
        trim_moves('y'),
        trim_moves(AUF_CHAR),
        to_fixpoint=True,
    )

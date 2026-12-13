"""
Parsing and expansion functions for commutator and conjugate notation.

Commutator [A, B] = A B A' B'
Conjugate [A: B] = A B A'

Examples:
    >>> expand_commutators_and_conjugates('[R, U]')
    "R U R' U'"
    >>> expand_commutators_and_conjugates('[R: U]')
    "R U R'"

"""
import re

from cubing_algs.annotations import RegexPattern
from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.constants import MOVE_SPLIT
from cubing_algs.exceptions import InvalidBracketError
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import InvalidOperatorError
from cubing_algs.transform.invert import invert_moves

BRACKET_PATTERN: RegexPattern = re.compile(r'[\[\]]')


def find_innermost_brackets(text: str) -> tuple[int, int] | None:
    """
    Find the position of the innermost (deepest nested) brackets.

    Args:
        text: A string potentially containing nested brackets.

    Returns:
        A tuple of (start_index, end_index) for the innermost brackets,
        or None if no brackets found.

    """
    max_depth = 0
    current_depth = 0
    innermost_start = -1
    innermost_end = -1

    i = 0
    while i < len(text):
        if text[i] == '[':
            current_depth += 1
            if current_depth > max_depth:  # pragma: no branch
                max_depth = current_depth
                innermost_start = i
        elif text[i] == ']':
            if current_depth == max_depth and innermost_start != -1:
                innermost_end = i
                return (innermost_start, innermost_end)
            current_depth -= 1
        i += 1

    return None


def split_on_separator(text: str, separator: str) -> tuple[str, str] | None:
    """
    Split text on separator, but only if the separator is at the top level
    (not inside nested brackets).

    Args:
        text: The string to split.
        separator: The character to split on.

    Returns:
        A tuple of (before_separator, after_separator), or None if
        separator not found at top level.

    """
    bracket_depth = 0

    for i, char in enumerate(text):
        if char == '[':
            bracket_depth += 1
        elif char == ']':
            bracket_depth -= 1
        elif char == separator and bracket_depth == 0:
            return (text[:i], text[i + 1:])

    return None


def invert_moves_str(old_moves: str) -> str:
    """
    Invert an algorithm string (reverse order and invert each move).

    Args:
        old_moves: A string representing a sequence of moves.

    Returns:
        The inverted algorithm string.

    """
    # ruff: ignore[import-outside-top-level]
    from cubing_algs.parsing import parse_moves

    algo = parse_moves(old_moves, trust_input=False)

    return str(algo.transform(invert_moves))


def expand_bracket(content: str) -> str:
    """
    Expand the content of one bracket, free of nested brackets.

    Commutator [A, B] = A B A' B'
    Conjugate [A: B] = A B A'

    When both `:` and `,` appear in the content (e.g. `A: B, C`), `:`
    takes precedence and the content is read as a conjugate of `A` and
    `B, C`.

    Args:
        content: The text between a bracket and its closing bracket,
            its nested brackets already expanded.

    Returns:
        The expanded move string.

    Raises:
        InvalidOperatorError: If the content holds neither `:` nor `,`.

    """
    colon_split = split_on_separator(content, ':')
    if colon_split is not None:
        a_part, b_part = (part.strip() for part in colon_split)
        return f'{ a_part } { b_part } { invert_moves_str(a_part) }'

    comma_split = split_on_separator(content, ',')
    if comma_split is not None:
        a_part, b_part = (part.strip() for part in comma_split)
        return (
            f'{ a_part } { b_part } '
            f'{ invert_moves_str(a_part) } { invert_moves_str(b_part) }'
        )

    msg = f'Invalid operator in { content!r }'
    raise InvalidOperatorError(msg)


def expand_commutators_and_conjugates(moves: str) -> str:
    """
    Expand commutators [A, B] and conjugates [A: B] in a move string.

    Commutator [A, B] = A B A' B'
    Conjugate [A: B] = A B A'

    When both `:` and `,` appear at the same bracket level (e.g.
    `[A: B, C]`), `:` takes precedence and the expression is parsed as
    a conjugate of `A` and `B, C`.

    The string is read once, left to right: each bracket is expanded
    when it closes, inside the text of the bracket that holds it, by
    expand_bracket, which raises InvalidOperatorError on a bracket
    holding neither `:` nor `,`.

    Args:
        moves: A string containing move sequences with commutator and/or
            conjugate notation.

    Returns:
        The expanded move string with all commutators and conjugates resolved.

    Raises:
        InvalidBracketError: If brackets are malformed.
        InvalidMoveError: If the brackets add more than MAX_EXPANDED_MOVES
            moves; each level doubling at most the moves of the one it
            holds, the expansion stops before it grows any further.

    """
    # The pieces of text of the brackets still open, the outermost first
    stack: list[list[str]] = [[]]
    position = 0
    stray_closing = False
    # Moves added by the brackets so far
    added = 0

    for match in BRACKET_PATTERN.finditer(moves):
        stack[-1].append(moves[position:match.start()])
        position = match.end()

        if match.group() == '[':
            if stray_closing:
                msg = f'Malformed bracket in { moves!r }'
                raise InvalidBracketError(msg)
            stack.append([])
        elif len(stack) > 1:
            content = ''.join(stack.pop())
            expanded = expand_bracket(content)
            added += (
                len(MOVE_SPLIT.findall(expanded))
                - len(MOVE_SPLIT.findall(content))
            )
            if added > MAX_EXPANDED_MOVES:
                msg = f'Brackets add more than { MAX_EXPANDED_MOVES } moves'
                raise InvalidMoveError(msg)
            stack[-1].append(f' { expanded } ')
        else:
            # A closing bracket that opens nothing is left as text,
            # unless another bracket opens after it
            stray_closing = True
            stack[-1].append(']')

    if len(stack) > 1:
        msg = f'Malformed bracket in { moves!r }'
        raise InvalidBracketError(msg)

    stack[0].append(moves[position:])

    return ''.join(stack[0]).strip()

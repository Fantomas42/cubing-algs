"""
The work a text of moves may ask for while its notation expands.

Expanding a bracket or a group reads and copies what it holds, once per
level of nesting, and inverting a part parses it again as a text of its
own. The budget is opened by the outermost expansion and found again by
the ones it calls: all of them draw on the same one.
"""
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

from cubing_algs.constants import MAX_COPIED_CHARS
from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.constants import MAX_TEXT_COPIES
from cubing_algs.exceptions import InvalidMoveError


class ExpansionBudget:
    """Characters the expansion of one text may still read and copy."""

    def __init__(self, text: str) -> None:
        """Open the budget of a text, larger for a longer one."""
        self.size = max(
            MAX_COPIED_CHARS * MAX_EXPANDED_MOVES,
            MAX_TEXT_COPIES * len(text),
        )
        self.left = self.size

    def spend(self, chars: int) -> None:
        """
        Count characters about to be read or copied.

        Args:
            chars: The number of characters.

        Raises:
            InvalidMoveError: If the text asks for more than its budget.

        """
        self.left -= chars
        if self.left < 0:
            msg = f'Expansion copies more than { self.size } chars'
            raise InvalidMoveError(msg)


# The budget of the text being expanded, if any: each thread has its own
CURRENT_BUDGET: ContextVar[ExpansionBudget | None] = ContextVar(
    'current_budget', default=None,
)


@contextmanager
def expansion_budget(text: str) -> Generator[ExpansionBudget]:
    """
    Give the budget of the text being expanded, opened if there is none.

    Args:
        text: The text to expand, or a part of the one being expanded.

    Yields:
        The budget, closed by the call that opened it.

    """
    budget = CURRENT_BUDGET.get()
    if budget is not None:
        yield budget
        return

    budget = ExpansionBudget(text)
    token = CURRENT_BUDGET.set(budget)
    try:
        yield budget
    finally:
        CURRENT_BUDGET.reset(token)

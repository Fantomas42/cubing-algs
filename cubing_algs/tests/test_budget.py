"""Tests for the budget of work shared by the expansions of a text."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from cubing_algs.budget import CURRENT_BUDGET
from cubing_algs.budget import ExpansionBudget
from cubing_algs.budget import expansion_budget
from cubing_algs.commutator_conjugate import expand_bracket
from cubing_algs.constants import MAX_COPIED_CHARS
from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.constants import MAX_TEXT_COPIES
from cubing_algs.exceptions import CubingAlgsError
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.parenthesis import apply_multiplier
from cubing_algs.parsing import parse_moves

# Characters a text of up to 40,000 may have expanded. Written out, not
# computed: raising the constants it comes from slows every refusal down
COMMON_BUDGET = 320_000


def count_expanded_chars(moves: str, *, trust_input: bool) -> int:
    """
    Count the characters expanded before a text is refused.

    They are counted where they are read and copied, not where they are
    spent: an expansion that no longer draws on the budget still counts.

    Args:
        moves: The text, which must be refused.
        trust_input: Passed on to parse_moves.

    Returns:
        The characters expanded by the brackets and the groups.

    Raises:
        AssertionError: If the text is accepted.

    """
    expanded = 0

    def counted_bracket(content: str) -> str:
        nonlocal expanded
        expanded += len(content)
        return expand_bracket(content)

    def counted_multiplier(content: str, multiplier: int) -> str:
        nonlocal expanded
        expanded += (len(content) + 1) * multiplier
        return apply_multiplier(content, multiplier)

    with (
            patch(
                'cubing_algs.commutator_conjugate.expand_bracket',
                counted_bracket,
            ),
            patch(
                'cubing_algs.parenthesis.apply_multiplier',
                counted_multiplier,
            ),
    ):
        try:
            parse_moves(moves, trust_input=trust_input)
        except CubingAlgsError:
            return expanded

    msg = f'Not refused, after { expanded } characters'
    raise AssertionError(msg)


class ExpansionBudgetTestCase(unittest.TestCase):
    """Tests for the budget itself."""

    def test_size(self) -> None:
        """Test that only a long text has a budget above the common one."""
        common = MAX_COPIED_CHARS * MAX_EXPANDED_MOVES
        length = common // MAX_TEXT_COPIES

        self.assertEqual(ExpansionBudget('R U').size, common)
        self.assertEqual(ExpansionBudget('R' * length).size, common)
        self.assertEqual(
            ExpansionBudget('R' * length * 2).size, common * 2,
        )

    def test_spend(self) -> None:
        """Test that a budget can be spent whole, and not beyond."""
        budget = ExpansionBudget('R')
        budget.spend(budget.size)

        self.assertEqual(budget.left, 0)
        with self.assertRaises(InvalidMoveError):
            budget.spend(1)

    def test_shared_by_nested_expansions(self) -> None:
        """Test that the outermost expansion opens and closes the budget."""
        with expansion_budget('R') as outer:
            with expansion_budget('U') as inner:
                self.assertIs(inner, outer)
            self.assertIs(CURRENT_BUDGET.get(), outer)

        self.assertIsNone(CURRENT_BUDGET.get())


class SharedWorkTestCase(unittest.TestCase):
    """Tests for the work of a whole text, its inverted parts included."""

    def test_extreme_texts_are_refused_at_once(self) -> None:
        """
        Test that no level nor bracket gets a budget of its own.

        The work is counted, not timed: a loaded machine or the coverage
        tracer changes the seconds, never the characters. Without the
        shared budget, these texts expand from 16 to 160 million of them.
        """
        for name, moves in (
                ('cancelled', '[' * 400 + '((R)9999)0' * 12 + ':]' * 400),
                ('nested', '[U:' * 8000 + 'R' + ']' * 8000),
                ('side by side', "[(((R)9999)')0:]" * 400),
                ('inverted groups', '(R ' * 8000 + ")'" * 8000),
        ):
            for trust_input in (True, False):
                with self.subTest(name=name, trust_input=trust_input):
                    expanded = count_expanded_chars(
                        moves, trust_input=trust_input,
                    )

                    self.assertGreater(expanded, 0)
                    self.assertLessEqual(expanded, COMMON_BUDGET)

    def test_reasonable_nesting_expands(self) -> None:
        """Test that nesting far beyond any real notation still expands."""
        result = parse_moves('[U:' * 200 + 'R' + ']' * 200, trust_input=False)

        self.assertEqual(
            str(result),
            ' '.join(['U'] * 200 + ['R'] + ["U'"] * 200),
        )

    def test_each_text_has_its_own_budget(self) -> None:
        """Test that a text spends nothing of the next, refused or not."""
        costly = '((R)9999)0' * 12
        refused = "[(((R)9999)')0:]" * 400

        for _ in range(4):
            parse_moves(costly)
            with self.assertRaises(InvalidMoveError):
                parse_moves(refused)
            self.assertIsNone(CURRENT_BUDGET.get())

    def test_threads_do_not_share_a_budget(self) -> None:
        """Test that texts parsed at once by several threads all expand."""
        threads = 8
        moves = '((R)9999)0' * 12 + 'U'
        barrier = Barrier(threads)

        def parse(_: int) -> str:
            barrier.wait()
            return str(parse_moves(moves))

        with ThreadPoolExecutor(threads) as executor:
            results = list(executor.map(parse, range(threads)))

        self.assertEqual(results, ['U'] * threads)

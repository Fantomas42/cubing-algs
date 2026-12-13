"""Tests for commutator and conjugate notation parsing."""
import time
import unittest
from unittest import mock

from cubing_algs.commutator_conjugate import expand_bracket
from cubing_algs.commutator_conjugate import expand_commutators_and_conjugates
from cubing_algs.commutator_conjugate import find_innermost_brackets
from cubing_algs.commutator_conjugate import invert_moves_str
from cubing_algs.commutator_conjugate import split_on_separator
from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.exceptions import InvalidBracketError
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import InvalidOperatorError


class TestFindInnermostBrackets(unittest.TestCase):
    """Tests for finding innermost brackets in notation strings."""

    def test_no_brackets(self) -> None:
        """Should return None when no brackets are present."""
        self.assertIsNone(find_innermost_brackets("R U R' U'"))

    def test_single_level_brackets(self) -> None:
        """Should find brackets at depth 1."""
        result = find_innermost_brackets("[R U R']")
        self.assertEqual(result, (0, 7))

    def test_nested_brackets(self) -> None:
        """Should find the deepest nested brackets."""
        result = find_innermost_brackets('[[R U], D]')
        self.assertEqual(result, (1, 5))  # Inner brackets [R U]

    def test_multiple_nested_brackets(self) -> None:
        """Should find first occurrence of deepest brackets."""
        result = find_innermost_brackets('[[R U], [D F]]')
        self.assertEqual(result, (1, 5))  # First inner brackets [R U]

    def test_complex_nesting(self) -> None:
        """Should handle complex nested structures."""
        result = find_innermost_brackets('[A [B [C D] E] F]')
        self.assertEqual(result, (6, 10))  # Innermost [C D]

    def test_empty_brackets(self) -> None:
        """Should handle empty brackets."""
        result = find_innermost_brackets('[]')
        self.assertEqual(result, (0, 1))

    def test_malformed_brackets_opening_only(self) -> None:
        """Should return None for malformed brackets (opening only)."""
        self.assertIsNone(find_innermost_brackets('[R U'))

    def test_malformed_brackets_closing_only(self) -> None:
        """Should return None for malformed brackets (closing only)."""
        self.assertIsNone(find_innermost_brackets('R U]'))


class TestSplitOnSeparator(unittest.TestCase):
    """Tests for splitting notation strings on separators."""

    def test_no_separator(self) -> None:
        """Should return None when separator is not found."""
        self.assertIsNone(split_on_separator("R U R'", ','))

    def test_top_level_comma(self) -> None:
        """Should split on comma at top level."""
        result = split_on_separator('R U, D F', ',')
        self.assertEqual(result, ('R U', ' D F'))

    def test_top_level_colon(self) -> None:
        """Should split on colon at top level."""
        result = split_on_separator('R U: D F', ':')
        self.assertEqual(result, ('R U', ' D F'))

    def test_separator_inside_brackets(self) -> None:
        """Should not split on separator inside brackets."""
        self.assertIsNone(split_on_separator('R [U, D] F', ','))

    def test_nested_brackets_with_separator(self) -> None:
        """Should handle nested brackets with separator inside."""
        self.assertIsNone(split_on_separator('[[R, U], D]', ','))

    def test_multiple_separators_top_level(self) -> None:
        """Should split on first occurrence at top level."""
        result = split_on_separator('A, B, C', ',')
        self.assertEqual(result, ('A', ' B, C'))

    def test_separator_at_beginning(self) -> None:
        """Should handle separator at beginning."""
        result = split_on_separator(',R U', ',')
        self.assertEqual(result, ('', 'R U'))

    def test_separator_at_end(self) -> None:
        """Should handle separator at end."""
        result = split_on_separator('R U,', ',')
        self.assertEqual(result, ('R U', ''))


class TestInvertMoves(unittest.TestCase):
    """Tests for inverting move sequences."""

    def test_invert_moves_str(self) -> None:
        """
        Should create algorithm, transform with invert_moves,
        and return string.
        """
        result = invert_moves_str("R U R' U'")
        self.assertEqual(result, "U R U' R'")
        self.assertIsInstance(result, str)


# ruff: ignore[too-many-public-methods]
class TestExpandCommutatorsAndConjugates(unittest.TestCase):
    """Tests for expanding commutator and conjugate notation."""

    def test_simple_commutator(self) -> None:
        """Should expand simple commutator [A, B] to A B A' B'."""
        result = expand_commutators_and_conjugates('[R U, D F]')
        expected = "R U D F U' R' F' D'"
        self.assertEqual(result.strip(), expected)

    def test_simple_conjugate(self) -> None:
        """Should expand simple conjugate [A: B] to A B A'."""
        result = expand_commutators_and_conjugates('[R: U]')
        expected = "R U R'"
        self.assertEqual(result.strip(), expected)

    def test_long_commutator(self) -> None:
        """Should expand long commutator."""
        result = expand_commutators_and_conjugates("[R B, U R U']")
        expected = "R B U R U' B' R' U R' U'"
        self.assertEqual(result.strip(), expected)

    def test_long_conjugate(self) -> None:
        """Should expand long conjugate."""
        result = expand_commutators_and_conjugates("[R B: U R U']")
        expected = "R B U R U' B' R'"
        self.assertEqual(result.strip(), expected)

    def test_long_commutator_no_space(self) -> None:
        """Should expand long commutator without spaces."""
        result = expand_commutators_and_conjugates("[RB,URU']")
        expected = "RB URU' B' R' U R' U'"
        self.assertEqual(result.strip(), expected)

    def test_long_conjugate_space(self) -> None:
        """Should expand long conjugate without spaces."""
        result = expand_commutators_and_conjugates("[RB:URU']")
        expected = "RB URU' B' R'"
        self.assertEqual(result.strip(), expected)

    def test_nested_commutator(self) -> None:
        """Should handle nested commutators."""
        result = expand_commutators_and_conjugates('[[R, U], D]')
        # Inner commutator [R, U] expands to "R U R' U'"
        # Then outer commutator with D
        self.assertEqual("R U R' U' D U R U' R' D'", result)

    def test_no_brackets(self) -> None:
        """Should return unchanged string when no brackets."""
        result = expand_commutators_and_conjugates("R U R' U'")
        self.assertEqual(result, "R U R' U'")

    def test_malformed_bracket_raises_error(self) -> None:
        """Should raise InvalidBracketError for malformed brackets."""
        with self.assertRaises(InvalidBracketError) as context:
            expand_commutators_and_conjugates("[R U R'")
        self.assertIn('Malformed bracket', str(context.exception))

    def test_invalid_operator_raises_error(self) -> None:
        """Should raise InvalidOperatorError for invalid operators."""
        with self.assertRaises(InvalidOperatorError) as context:
            expand_commutators_and_conjugates('[R U | D F]')
        self.assertIn('Invalid operator', str(context.exception))

    def test_empty_bracket_parts(self) -> None:
        """Should handle empty bracket parts."""
        result = expand_commutators_and_conjugates('[, D]')
        expected = "D  D'"
        self.assertEqual(result.strip(), expected)

    def test_multiple_brackets_same_level(self) -> None:
        """Should handle multiple brackets at same level."""
        result = expand_commutators_and_conjugates('[R, U] [D, F]')
        # Should expand both commutators
        self.assertIn("R U R' U'", result)
        self.assertIn("D F D' F'", result)

    def test_mixed_operators(self) -> None:
        """Should handle mix of commutators and conjugates."""
        result = expand_commutators_and_conjugates('[R: U] [D, F]')
        # Should have conjugate (R U R') and commutator (D F D' F')
        self.assertIn("R U R'", result)
        self.assertIn("D F D' F'", result)

    def test_nested_setup_expansion(self) -> None:
        """Should expand a bracket nested in the setup of another."""
        result = expand_commutators_and_conjugates('[[R, U]: D]')
        self.assertEqual(result.split(), [
            'R', 'U', "R'", "U'", 'D', 'U', 'R', "U'", "R'",
        ])

    def test_colon_takes_precedence_over_comma(self) -> None:
        """Should read [A: B, C] as the conjugate of A and B C."""
        result = expand_commutators_and_conjugates('[R: U, F]')
        self.assertEqual(result.split(), ['R', 'U,', 'F', "R'"])

    def test_trailing_closing_bracket_is_kept(self) -> None:
        """Should leave a closing bracket after the last bracket as text."""
        result = expand_commutators_and_conjugates('[R, U]]')
        self.assertEqual(result, "R U R' U' ]")

    def test_closing_bracket_before_opening_raises_error(self) -> None:
        """Should refuse a closing bracket that opens nothing before one."""
        with self.assertRaises(InvalidBracketError):
            expand_commutators_and_conjugates('R] [U, F]')

    def test_unclosed_outer_bracket_raises_error(self) -> None:
        """Should refuse an outer bracket left open around a closed one."""
        with self.assertRaises(InvalidBracketError):
            expand_commutators_and_conjugates('[[R, U]')

    def test_long_sequence_expands_in_one_pass(self) -> None:
        """Should expand thousands of brackets without rescanning the text."""
        moves = '[R: U]' * 8000

        start = time.perf_counter()
        result = expand_commutators_and_conjugates(moves)
        elapsed = time.perf_counter() - start

        self.assertEqual(len(result.split()), 24000)
        self.assertLess(elapsed, 3.0)

    def expansion_sizes(self, moves: str) -> list[int]:
        """
        Expand moves expected to cross the bound, and measure the work.

        Returns:
            The number of moves of every bracket expanded on the way.

        """
        sizes: list[int] = []

        def measured(content: str) -> str:
            expanded = expand_bracket(content)
            sizes.append(len(expanded.split()))
            return expanded

        with (
                mock.patch(
                    'cubing_algs.commutator_conjugate.expand_bracket',
                    side_effect=measured,
                ),
                self.assertRaises(InvalidMoveError),
        ):
            expand_commutators_and_conjugates(moves)

        return sizes

    def test_nested_commutators_beyond_the_bound(self) -> None:
        """
        Should refuse brackets doubling the moves level after level.

        The work is counted rather than timed: the expansion must stop at
        the level crossing the bound, however deep the nesting goes, and
        never build more than twice the moves the bound allows.
        """
        for depth in (14, 24):
            moves = 'R'
            for _ in range(depth):
                moves = f'[{ moves }, U]'

            with self.subTest(depth=depth):
                sizes = self.expansion_sizes(moves)

                self.assertLess(len(sizes), depth)
                self.assertLessEqual(max(sizes), 2 * MAX_EXPANDED_MOVES)

    def test_side_by_side_commutators_beyond_the_bound(self) -> None:
        """Should count the moves added by every bracket of the text."""
        moves = '[R, U]' * (MAX_EXPANDED_MOVES // 2 + 1)

        with self.assertRaises(InvalidMoveError):
            expand_commutators_and_conjugates(moves)

    def test_nested_commutators_within_the_bound(self) -> None:
        """Should expand nested brackets adding fewer moves than allowed."""
        moves = 'R'
        for _ in range(10):
            moves = f'[{ moves }, U]'

        result = expand_commutators_and_conjugates(moves)

        self.assertEqual(len(result.split()), 3070)


class TestEdgeCases(unittest.TestCase):
    """Tests for edge cases in commutator and conjugate parsing."""

    def test_empty_string(self) -> None:
        """Should handle empty strings gracefully."""
        self.assertIsNone(find_innermost_brackets(''))
        self.assertIsNone(split_on_separator('', ','))
        self.assertEqual(expand_commutators_and_conjugates(''), '')

    def test_whitespace_handling(self) -> None:
        """Should handle whitespace in brackets."""
        result_find = find_innermost_brackets('[ R U ]')
        self.assertEqual(result_find, (0, 6))

        result_split = split_on_separator(' R U , D F ', ',')
        self.assertEqual(result_split, (' R U ', ' D F '))

    def test_single_character_moves(self) -> None:
        """Should handle single character moves."""
        result = expand_commutators_and_conjugates('[R, U]')
        expected = " R U R' U' "
        self.assertEqual(result.strip(), expected.strip())

    def test_deeply_nested_brackets(self) -> None:
        """Should handle deeply nested bracket structures."""
        nested = '[[[[[A]]]]]'
        result = find_innermost_brackets(nested)
        self.assertEqual(result, (4, 6))  # Innermost [A]

"""Tests for multiplier and inversion notation parsing."""
import unittest
from unittest.mock import patch

from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.parenthesis import apply_multiplier
from cubing_algs.parenthesis import (
    expand_parenthesis_multipliers_and_inversions,
)


# ruff: ignore[too-many-public-methods]
class ExpandParenthesisMultipliersTestCase(unittest.TestCase):
    """Tests for the expand_parenthesis_multipliers_and_inversions function."""

    def test_simple_multiplier(self) -> None:
        """Test simple parenthesis multiplier."""
        moves = '(R U)3'
        expected = 'R U R U R U'
        result = expand_parenthesis_multipliers_and_inversions(moves)
        self.assertEqual(result, expected)

    def test_complex_multiplier(self) -> None:
        """Test multiplier with complex move sequence."""
        moves = "(R U R' U')3"
        expected = "R U R' U' R U R' U' R U R' U'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_with_spaces(self) -> None:
        """Test multiplier with extra spaces."""
        moves = "( R U R' U' )3"
        expected = "R U R' U' R U R' U' R U R' U'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_without_spaces(self) -> None:
        """Test multiplier without extra spaces."""
        moves = "(RUR'U')3"
        expected = "RUR'U' RUR'U' RUR'U'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_in_sequence(self) -> None:
        """Test multiplier in middle of sequence."""
        moves = "R (U R')2 U"
        expected = "R U R' U R' U"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiple_multipliers(self) -> None:
        """Test multiple multipliers in one sequence."""
        moves = '(R U)2 (F R)2'
        expected = 'R U R U F R F R'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_nested_multipliers(self) -> None:
        """Test nested parenthesis multipliers."""
        moves = '((R U)2)3'
        expected = 'R U R U R U R U R U R U'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_with_single_move(self) -> None:
        """Test multiplier with single move."""
        moves = '(R)4'
        expected = 'R R R R'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_with_wide_moves(self) -> None:
        """Test multiplier with wide moves."""
        moves = '(Rw U)2'
        expected = 'Rw U Rw U'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_zero(self) -> None:
        """Test multiplier with zero (edge case)."""
        moves = "R (U R')0 F"
        expected = 'R  F'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_one(self) -> None:
        """Test multiplier with one."""
        moves = '(R U)1'
        expected = 'R U'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_no_multiplier(self) -> None:
        """Test that parentheses without numbers are left unchanged."""
        moves = '(R U) R'
        expected = '(R U) R'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_no_parentheses(self) -> None:
        """Test string without parentheses."""
        moves = "R U R' U'"
        expected = "R U R' U'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    # Inversion tests
    def test_simple_inversion(self) -> None:
        """Test simple parenthesis inversion."""
        moves = "(R U)'"
        expected = "U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_complex_inversion(self) -> None:
        """Test inversion with complex move sequence."""
        moves = "(R U R' U')'"
        expected = "U R U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_complex_inversion_without_spaces(self) -> None:
        """Test multiplier without extra spaces."""
        moves = "(RUR'U')'"
        expected = "U R U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_inversion_with_double_moves(self) -> None:
        """Test inversion with R2 moves (should stay R2)."""
        moves = "(R U2 R')'"
        expected = "R U2 R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_inversion_single_move(self) -> None:
        """Test inversion with single move."""
        moves = "(R)'"
        expected = "R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_inversion_single_prime_move(self) -> None:
        """Test inversion with single prime move."""
        moves = "(R')'"
        expected = 'R'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiple_inversions(self) -> None:
        """Test multiple inversions in sequence."""
        moves = "(R U)' (F D)'"
        expected = "U' R' D' F'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    # Multiplier then inversion tests
    def test_multiplier_then_inversion(self) -> None:
        """Test multiplier followed by inversion."""
        moves = "(R U R' U')3'"
        expected = "U R U' R' U R U' R' U R U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_simple_multiplier_then_inversion(self) -> None:
        """Test simple multiplier then inversion."""
        moves = "(R U)2'"
        expected = "U' R' U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_simple_multiplier_then_inversion_without_spaces(self) -> None:
        """Test simple multiplier then inversion without spaces."""
        moves = "(RU)2'"
        expected = "U' R' U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_single_move_multiplier_then_inversion(self) -> None:
        """Test single move with multiplier then inversion."""
        moves = "(R)3'"
        expected = "R' R' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    # Nested inversion tests
    def test_nested_inversion_then_multiplier(self) -> None:
        """Test nested: inversion inside, then multiplier outside."""
        moves = "((R U)')2"
        expected = "U' R' U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_nested_multiplier_then_inversion(self) -> None:
        """Test nested: multiplier inside, then inversion outside."""
        moves = "((R U)2)'"
        expected = "U' R' U' R'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_double_nested_inversion(self) -> None:
        """Test double inversion (should cancel out)."""
        moves = "((R U)')'"
        expected = 'R U'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    # Edge cases
    def test_empty_parenthesis_inversion(self) -> None:
        """Test empty parenthesis with inversion."""
        moves = "()'"
        expected = ''
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_inversion_with_wide_moves(self) -> None:
        """Test inversion with wide moves."""
        moves = "(Rw U)'"
        expected = "U' Rw'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_inversion_in_sequence(self) -> None:
        """Test inversion in middle of sequence."""
        moves = "R (U R')' F"
        expected = "R R U' F"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_multiplier_up_to_the_bound(self) -> None:
        """Test that a multiplier adding as many moves as allowed expands."""
        moves = f'(R){ MAX_EXPANDED_MOVES + 1 }'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(len(result.split()), MAX_EXPANDED_MOVES + 1)

    def test_multiplier_beyond_the_bound(self) -> None:
        """Test that a multiplier adding too many moves is refused."""
        with self.assertRaises(InvalidMoveError):
            expand_parenthesis_multipliers_and_inversions(
                f'(R){ MAX_EXPANDED_MOVES + 2 }',
            )

    def multiplied_sizes(self, moves: str) -> list[int]:
        """
        Expand moves expected to cross the bound, and measure the work.

        Each multiplication is measured on its arguments, before it is
        built: one planned beyond the bound fails the test right there,
        so a regression is caught before it takes gigabytes.

        Returns:
            The number of moves of every multiplication built on the way.

        """
        sizes: list[int] = []

        def measured(content: str, multiplier: int) -> str:
            size = len(content.split()) * multiplier
            if size > MAX_EXPANDED_MOVES:
                self.fail(f'{ size } moves multiplied past the bound')
            sizes.append(size)
            return apply_multiplier(content, multiplier)

        with (
                patch(
                    'cubing_algs.parenthesis.apply_multiplier',
                    side_effect=measured,
                ),
                self.assertRaises(InvalidMoveError),
        ):
            expand_parenthesis_multipliers_and_inversions(moves)

        return sizes

    def test_unbounded_multipliers_are_refused_at_once(self) -> None:
        """
        Test that a multiplier asking for gigabytes is refused at once.

        The work is counted rather than timed: whatever is multiplied
        before the refusal stays within the bound, all of it together.
        """
        for moves in (
                '(R)999999999',
                "(R)999999999'",
                '((((R)99)99)99)99',
                '(R)' + '9' * 5000,
                '(R U)4000 (R U)4000',
        ):
            with self.subTest(moves=moves[:20]):
                sizes = self.multiplied_sizes(moves)

                self.assertLessEqual(sum(sizes), MAX_EXPANDED_MOVES)

    def test_multiplier_with_leading_zeros(self) -> None:
        """Test that the zeros before a multiplier are not digits counted."""
        moves = '(R U)0000002'
        expected = 'R U R U'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(result, expected)

    def test_moves_removed_give_room_to_others(self) -> None:
        """Test that the bound counts the moves added, net of those removed."""
        moves = f'({ "R " * MAX_EXPANDED_MOVES })0 (U){ MAX_EXPANDED_MOVES }'
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(len(result.split()), MAX_EXPANDED_MOVES)

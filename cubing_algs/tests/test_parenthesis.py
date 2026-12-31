"""Tests for multiplier and inversion notation parsing."""
import unittest
from unittest.mock import patch

from cubing_algs.constants import MAX_COPIED_CHARS
from cubing_algs.constants import MAX_EXPANDED_MOVES
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.parenthesis import MODIFIER_PASSES
from cubing_algs.parenthesis import PARENTHESIS_PATTERN
from cubing_algs.parenthesis import apply_multiplier
from cubing_algs.parenthesis import (
    expand_parenthesis_multipliers_and_inversions,
)
from cubing_algs.parenthesis import join_group
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.counting import LINEAR_GROWTH
from cubing_algs.tests.counting import CountedPattern
from cubing_algs.tests.counting import ReadCounter
from cubing_algs.tokens import count_moves


def count_read(moves: str, expected: str) -> int:
    """
    Count what is read of a text while its groups expand.

    The patterns, the count of the moves and the copies are counted by
    their characters, a group joined by its pieces too: thousands of
    parentheses hold next to no character between them.

    Args:
        moves: The text to parse.
        expected: The moves it must expand to.

    Returns:
        The characters and the pieces read.

    Raises:
        AssertionError: If the text expands to anything else.

    """
    counter = ReadCounter()

    with patch.multiple(
            'cubing_algs.parenthesis',
            PARENTHESIS_PATTERN=CountedPattern(PARENTHESIS_PATTERN, counter),
            MODIFIER_PASSES=tuple(
                CountedPattern(pattern, counter)
                for pattern in MODIFIER_PASSES
            ),
            count_moves=counter.counted(count_moves, len),
            apply_multiplier=counter.counted(
                apply_multiplier,
                lambda content, multiplier: len(content) * multiplier,
            ),
            join_group=counter.counted(
                join_group,
                lambda texts: sum(
                    1 + sum(map(len, pieces)) for pieces in texts
                ),
            ),
    ):
        result = str(parse_moves(moves, trust_input=False))

    if result != expected:
        msg = f'Expanded to { result[:80] }'
        raise AssertionError(msg)

    return counter.read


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

    def copied_chars(self, moves: str, *, trust_input: bool) -> int:
        """
        Parse moves expected to copy too much, and measure the copies.

        As in multiplied_sizes, a copy planned beyond the bound fails
        the test before it is built.

        Returns:
            The number of characters of all the multiplications built.

        """
        bound = MAX_COPIED_CHARS * max(MAX_EXPANDED_MOVES, len(moves))
        copied = 0

        def measured(content: str, multiplier: int) -> str:
            nonlocal copied
            copied += len(content) * multiplier
            if copied > bound:
                self.fail(f'{ copied } characters copied past the bound')
            return apply_multiplier(content, multiplier)

        with (
                patch(
                    'cubing_algs.parenthesis.apply_multiplier',
                    side_effect=measured,
                ),
                self.assertRaises(InvalidMoveError),
        ):
            parse_moves(moves, trust_input=trust_input)

        return copied

    def test_contents_without_move_are_bounded(self) -> None:
        """Test that what is copied is bounded, be it made of moves or not."""
        bound = MAX_COPIED_CHARS * MAX_EXPANDED_MOVES
        for moves in (
                '((Q)99999)9999',
                '((( 7 )99999)99999)99999',
                '(Q)99999 (Q)99999',
                f'(R{ " " * 5000 }R)4000',
                f'(R@{ "1" * 5000 })9999',
        ):
            for trust_input in (True, False):
                with self.subTest(moves=moves[:24], trust_input=trust_input):
                    copied = self.copied_chars(moves, trust_input=trust_input)

                    self.assertLessEqual(copied, bound)

    def test_content_without_move_within_the_bound(self) -> None:
        """Test that a content without move still expands below the bound."""
        result = expand_parenthesis_multipliers_and_inversions('(Q)3')

        self.assertEqual(result, 'Q Q Q')

    def test_timed_moves_up_to_the_bound(self) -> None:
        """Test that the longest moves are not refused for their length."""
        moves = f"(2-3Rw2@1234567890){ MAX_EXPANDED_MOVES + 1 }'"
        result = expand_parenthesis_multipliers_and_inversions(moves)

        self.assertEqual(len(result.split()), MAX_EXPANDED_MOVES + 1)

    def test_nested_groups_copying_again_and_again(self) -> None:
        """Test that the copies of each level of nesting are added up."""
        for modifier in ("'", '1'):
            moves = f'{ "(" * 1600 }{ "R " * 2500 }{ f"){ modifier }" * 1600 }'

            with self.subTest(modifier=modifier):
                copied = self.copied_chars(moves, trust_input=True)

                self.assertGreater(copied, 2 * len(moves))

    def test_long_sequence_expands_without_rescanning(self) -> None:
        """Test that twice the groups are twice the work, not four times."""
        short, long = (
            count_read("(R U)'" * groups, ' '.join(["U' R'"] * groups))
            for groups in (2000, 4000)
        )

        self.assertGreater(short, 0)
        self.assertLess(long / short, LINEAR_GROWTH)

    def test_groups_without_modifier_in_a_modified_one(self) -> None:
        """Test that a group expands whatever groups it holds."""
        for moves, expected in (
                ('((R U) F)2', 'R U F R U F'),
                ("(R (U))'", "U' R'"),
                ('((R U)(F))2', 'R U F R U F'),
                ('((R U))2', 'R U R U'),
                ("((R U) F)2'", "F' U' R' F' U' R'"),
                ('((((R) U)) F)2', 'R U F R U F'),
                ("(((R)' U)2 (F))2", "R' U R' U F R' U R' U F"),
                ('((R)(2U))2', 'R 2U R 2U'),
                ('(())2 R', 'R'),
        ):
            for trust_input in (True, False):
                with self.subTest(moves=moves, trust_input=trust_input):
                    result = parse_moves(moves, trust_input=trust_input)

                    self.assertEqual(str(result), expected)

    def test_groups_without_modifier_on_their_own(self) -> None:
        """Test that groups no modifier reaches are left to cleaning."""
        for moves in ('(R U)', '((R U) F)', '(R)(U)', '((R U) F'):
            with self.subTest(moves=moves):
                result = expand_parenthesis_multipliers_and_inversions(moves)

                self.assertEqual(result, moves)

    def test_layer_number_before_a_group_without_modifier(self) -> None:
        """Test that a group gives its moves no layer, held or not."""
        for moves in ('3(U)', '(3(U))2'):
            with self.subTest(moves=moves), self.assertRaises(
                    InvalidMoveError,
            ):
                parse_moves(moves, trust_input=False)

    def test_deep_groups_without_modifier(self) -> None:
        """Test that the bare groups are removed once, however deep."""
        for modifier, expected in (('', 'R'), ('2', 'R R'), ("'", "R'")):
            with self.subTest(modifier=modifier):
                short, long = (
                    count_read(
                        f'{ "(" * depth }R{ ")" * depth }{ modifier }',
                        expected,
                    )
                    for depth in (1000, 2000)
                )

                self.assertGreater(short, 0)
                self.assertLess(long / short, LINEAR_GROWTH)

    def test_groups_that_touch(self) -> None:
        """
        Test that what a group leaves never modifies what it follows.

        A layer number or a quote stays apart from the parenthesis, the
        multiplier or the move before it. A group that leaves nothing
        lets the modifier after it reach the group before.
        """
        for moves, expected in (
                ('(R)(2)1', '(R) 2'),
                ('(R)(3U)2', '(R) 3U 3U'),
                ("(R)(3U)'", "(R) 3U'"),
                ("(R)2(3U)1'", "R R 3U'"),
                ('(R)2(2U)2', 'R R 2U 2U'),
                ('R(2U)2', 'R 2U 2U'),
                ('R (2U)2', 'R 2U 2U'),
                ("R(2-3Uw)'", "R 2-3Uw'"),
                ('R@1(2U)2', 'R@1 2U 2U'),
                ('((2U)2 R)2', '2U 2U R 2U 2U R'),
                ('3(U)2', '3U U'),
                ("(R)2()1''", "R' R'"),
                ("(R)()1'()1'2", 'R R'),
                ("(R)(')1", "(R) '"),
                ('((R)(2)1)3', 'R 2 R 2 R 2'),
                ('((R)(U)2)3', 'R U U R U U R U U'),
                ('((R U))2', 'R U R U'),
                ('R)2 (U', 'R)2 (U'),
        ):
            with self.subTest(moves=moves):
                result = expand_parenthesis_multipliers_and_inversions(moves)

                self.assertEqual(result, expected)

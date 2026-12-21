"""Tests for algorithm parsing functions."""
import ast
import unicodedata
import unittest
from pathlib import Path

from cubing_algs.exceptions import InvalidBracketError
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import InvalidOperatorError
from cubing_algs.move import Move
from cubing_algs.parsing import check_moves
from cubing_algs.parsing import clean_moves
from cubing_algs.parsing import clean_multiline_and_comments
from cubing_algs.parsing import parse_moves
from cubing_algs.parsing import parse_moves_last_layer
from cubing_algs.parsing import split_moves

README = Path(__file__).resolve().parents[2] / 'README.md'


class CleanMovesTestCase(unittest.TestCase):
    """Tests for the clean_moves function."""

    def test_clean_moves(self) -> None:
        """Test clean moves."""
        # ruff: ignore[ambiguous-unicode-character-string]
        moves = "R2 L2  (y):F B2' e U R` U’  "
        expect = "R2 L2 y F B2 E U R' U'"
        self.assertEqual(clean_moves(moves), expect)

    def test_clean_moves_exact_output(self) -> None:
        """Test the exact output, spaces left by brackets included."""
        cases = {
            '[R, U]': ' R U ',
            '[R U: F] U': ' R U F U',
            '(R U)2': ' R U 2',
            'm s e X Y Z': 'M S E x y z',
            'R2\u2019 U2`': 'R2 U2',
            'R\u00a0U\u2003F\tB\nD': 'R U F B D',
            '   ': '',
            '': '',
        }
        for moves, expect in cases.items():
            with self.subTest(moves=moves):
                self.assertEqual(clean_moves(moves), expect)


class SplitMovesTestCase(unittest.TestCase):
    """Tests for the split_moves function."""

    def test_split_moves(self) -> None:
        """Test split moves."""
        moves = "R2L2yFB2EU'R'U'"
        expect = ['R2', 'L2', 'y', 'F', 'B2', 'E', "U'", "R'", "U'"]
        self.assertEqual(split_moves(moves), expect)

    def test_split_big_moves(self) -> None:
        """Test split big moves."""
        moves = "3R 3Uw' 3b 2-3Dw 3-4d"
        expect = ['3R', "3Uw'", '3b', '2-3Dw', '3-4d']
        self.assertEqual(split_moves(moves), expect)

        moves = "3R3Uw'3b2-3Dw3-4d"
        expect = ['3R', "3Uw'", '3b', '2-3Dw', '3-4d']
        self.assertEqual(split_moves(moves), expect)

    def test_split_timed_moves(self) -> None:
        """Test split timed moves."""
        moves = "3R 3Uw'@1500 3b 2-3Dw 3-4d"
        expect = ['3R', "3Uw'@1500", '3b', '2-3Dw', '3-4d']
        self.assertEqual(split_moves(moves), expect)

    def test_split_timed_pauses(self) -> None:
        """Test split timed pauses."""
        moves = "3R 3Uw'@1500 .@2000 3b 2-3Dw 3-4d"
        expect = ['3R', "3Uw'@1500", '.@2000', '3b', '2-3Dw', '3-4d']
        self.assertEqual(split_moves(moves), expect)

    def test_split_timed_moves_with_pauses(self) -> None:
        """Test split timed moves with pauses."""
        moves = "3R 3Uw'@1500 . 3b 2-3Dw 3-4d"
        expect = ['3R', "3Uw'@1500", '.', '3b', '2-3Dw', '3-4d']
        self.assertEqual(split_moves(moves), expect)


class CheckMovesTestCase(unittest.TestCase):
    """Tests for the check_moves function."""

    def test_check_moves(self) -> None:
        """Test check moves."""
        moves = split_moves('R2 L2')
        self.assertTrue(check_moves(moves))

    def test_check_moves_invalid_move(self) -> None:
        """Test check moves invalid move."""
        moves = [Move('T2'), Move('R')]
        self.assertFalse(check_moves(moves))

    def test_check_moves_invalid_time(self) -> None:
        """Test check moves refuses a time too long to be read."""
        moves = [Move('R@0'), Move('U@' + '9' * 20)]
        self.assertFalse(check_moves(moves))

    def test_check_moves_invalid_wide_standard_move(self) -> None:
        """Test check moves invalid wide standard move."""
        moves = [Move('Rw')]
        self.assertTrue(check_moves(moves))
        moves = [Move('Rw3')]
        self.assertFalse(check_moves(moves))
        moves = [Move("Rw2'")]
        self.assertFalse(check_moves(moves))

    def test_check_moves_invalid_wide_sign_move(self) -> None:
        """Test check moves invalid wide sign move."""
        moves = [Move('r')]
        self.assertTrue(check_moves(moves))
        moves = [Move('r3')]
        self.assertFalse(check_moves(moves))
        moves = [Move("r2'")]
        self.assertFalse(check_moves(moves))

    def test_check_moves_invalid_modifier(self) -> None:
        """Test check moves invalid modifier."""
        moves = [Move('R5')]
        self.assertFalse(check_moves(moves))

    def test_check_moves_invalid_too_long(self) -> None:
        """Test check moves invalid too long."""
        moves = [Move("R2'")]
        self.assertFalse(check_moves(moves))

    def test_check_moves_invalid_layer(self) -> None:
        """Test check moves invalid layer."""
        moves = [Move('2-4R')]
        self.assertFalse(check_moves(moves))

    def test_check_moves_logs_spaced_moves(self) -> None:
        """Test the logged algorithm keeps a space between its moves."""
        for raw, expected in (
                ('R U2 Q', "'R U2 Q' -> 'Q' is not a valid move"),
                ('R U2 R5', "'R U2 R5' -> 'R5' has an invalid modifier"),
                ('R U2 2-4R', "'R U2 2-4R' -> '2-4R' has an invalid layer"),
        ):
            moves = [Move(move) for move in raw.split()]
            with self.subTest(raw=raw):
                with self.assertLogs('cubing_algs.parsing', 'ERROR') as logs:
                    self.assertFalse(check_moves(moves))

                self.assertEqual(
                    logs.output,
                    [f'ERROR:cubing_algs.parsing:{expected}'],
                )


# ruff: ignore[too-many-public-methods]
class ParseMovesTestCase(unittest.TestCase):
    """Tests for the parse_moves function."""

    def test_parse_moves(self) -> None:
        """Test parse moves."""
        moves = 'R2 L2'
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_with_pauses(self) -> None:
        """Test parse moves with pauses."""
        moves = 'R2 . L2 .'
        expect = ['R2', '.', 'L2', '.']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

        moves = 'R2 ... L2 .'
        expect = ['R2', '.', '.', '.', 'L2', '.']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_list(self) -> None:
        """Test parse list."""
        moves = ['R2 L2']
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

        moves = ['R2', 'L2']
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_list_numbered_layers(self) -> None:
        """Test parse list keeps a move apart from a numbered layer."""
        expect = ['L', '2B']
        self.assertEqual(
            parse_moves(['L', '2B']),
            expect,
        )
        self.assertEqual(
            parse_moves((Move('L'), Move('2B'))),
            expect,
        )
        self.assertEqual(
            parse_moves(['L', '2B'], trust_input=False),
            expect,
        )

    def test_parse_tuple(self) -> None:
        """Test parse tuple of moves."""
        moves = (Move('R2'), Move('L2'))
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_generator(self) -> None:
        """Test parse generator of moves."""
        moves = (Move(m) for m in ('R2', 'L2'))
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_mixed_iterable(self) -> None:
        """Test parse tuple mixing Move and str."""
        moves = (Move('R2'), 'L2')
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_invalid(self) -> None:
        """Test parse moves invalid."""
        moves = 'R2 T2'
        self.assertRaises(
            InvalidMoveError,
            parse_moves, moves,
            trust_input=False,
        )

    def test_parse_moves_invalid_malformed(self) -> None:
        """Test parse moves rejects malformed layers and times."""
        for moves in ('R@', '@12', '-Rw', '2-Rw', '0R', '0Rw', '4-3Rw'):
            with self.subTest(moves=moves):
                self.assertRaises(
                    InvalidMoveError,
                    parse_moves, moves,
                    trust_input=False,
                )

    def test_parse_moves_invalid_time_too_long(self) -> None:
        """Test parse moves refuses a time no reader could convert."""
        for digits in (20, 309, 5000):
            with self.subTest(digits=digits):
                self.assertRaises(
                    InvalidMoveError,
                    parse_moves, 'R@0 U@' + '9' * digits,
                    trust_input=False,
                )

        self.assertEqual(
            parse_moves('R@' + '9' * 19, trust_input=False)[0].timed,
            int('9' * 19),
        )

    def test_parse_moves_invalid_giant_layer(self) -> None:
        """Test parse moves refuses a layer beyond the largest cube."""
        for moves in (
                '21Rw', '999999999Rw', '1-999999999Rw', '9' * 5000 + 'Rw',
        ):
            with self.subTest(moves=moves[:20]):
                self.assertRaises(
                    InvalidMoveError,
                    parse_moves, moves,
                    trust_input=False,
                )

    def test_parse_moves_unbounded_expansion(self) -> None:
        """Test parse moves refuses a notation expanding without end."""
        for moves in (
                '(R)999999999',
                '((((R)99)99)99)99',
                '(R)' + '9' * 5000,
                '[' * 14 + 'R' + ', U]' * 14,
        ):
            for trust_input in (True, False):
                with self.subTest(moves=moves[:20], trust_input=trust_input):
                    self.assertRaises(
                        InvalidMoveError,
                        parse_moves, moves,
                        trust_input=trust_input,
                    )

    def test_parse_moves_long_plain_sequence(self) -> None:
        """Test parse moves takes a long sequence that expands nothing."""
        algo = parse_moves('R U ' * 15000, trust_input=False)

        self.assertEqual(len(algo), 30000)

    def test_parse_moves_invalid_case_but_corrected(self) -> None:
        """Test parse moves invalid case but corrected."""
        moves = ['R2', 'X2']
        expect = ['R2', 'x2']
        self.assertEqual(
            parse_moves(moves, trust_input=False),
            expect,
        )

        moves = ['R2', 'm2']
        expect = ['R2', 'M2']
        self.assertEqual(
            parse_moves(moves, trust_input=False),
            expect,
        )

    def test_parse_moves_list_moves(self) -> None:
        """Test parse moves list moves."""
        moves = 'R2 L2'
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_algorithm(self) -> None:
        """Test parse moves algorithm."""
        moves = 'R2 L2'
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves(parse_moves(moves)),
            expect,
        )

    def test_parse_moves_move(self) -> None:
        """Test parse moves Move."""
        moves = Move('R2')
        expect = ['R2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_move_valid_checked(self) -> None:
        """Test parse moves valid Move with input checking."""
        moves = Move('R2')
        expect = ['R2']
        self.assertEqual(
            parse_moves(moves, trust_input=False),
            expect,
        )

    def test_parse_moves_move_invalid(self) -> None:
        """Test parse moves invalid Move."""
        moves = Move('T2')

        self.assertRaises(
            InvalidMoveError,
            parse_moves,
            moves,
            trust_input=False,
        )

    def test_parse_moves_move_invalid_trusted(self) -> None:
        """Test parse moves invalid Move with trusted input."""
        moves = Move('T2')
        expect = ['T2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_iterable_move_invalid(self) -> None:
        """Test parse moves iterable mixing valid and invalid Moves."""
        moves = (Move('R2'), Move('T2'))

        self.assertRaises(
            InvalidMoveError,
            parse_moves,
            moves,
            trust_input=False,
        )

        expect = ['R2', 'T2']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_conjugate(self) -> None:
        """Test parse moves conjugate."""
        moves = 'F [R, U] F'
        expect = ['F', 'R', 'U', "R'", "U'", 'F']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

        moves = 'F[R,U]F'
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_conjugate_malformed(self) -> None:
        """Test parse moves conjugate malformed."""
        moves = 'F [R, U F'

        self.assertRaises(
            InvalidBracketError,
            parse_moves, moves,
            trust_input=False,
        )

    def test_parse_moves_conjugate_invalid_moves(self) -> None:
        """Test parse moves conjugate invalid moves."""
        moves = 'F [T, U] F'

        self.assertRaises(
            InvalidMoveError,
            parse_moves, moves,
            trust_input=False,
        )

        self.assertRaises(
            InvalidMoveError,
            parse_moves, moves,
            trust_input=True,
        )

    def test_parse_moves_conjugate_nested(self) -> None:
        """Test parse moves conjugate nested."""
        moves = 'F [[R, U], B] F'
        expect = [
            'F',
            'R', 'U', "R'", "U'",
            'B',
            'U', 'R', "U'", "R'",
            "B'",
            'F',
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_commutator(self) -> None:
        """Test parse moves commutator."""
        moves = 'F [R: U] F'
        expect = ['F', 'R', 'U', "R'", 'F']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

        moves = 'F[R:U]F'
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_commutator_malformed(self) -> None:
        """Test parse moves commutator malformed."""
        moves = 'F [R: U F'

        self.assertRaises(
            InvalidBracketError,
            parse_moves, moves,
            trust_input=False,
        )

    def test_parse_moves_commutator_invalid_moves(self) -> None:
        """Test parse moves commutator invalid moves."""
        moves = 'F [T: U] F'

        self.assertRaises(
            InvalidMoveError,
            parse_moves, moves,
            trust_input=False,
        )

        self.assertRaises(
            InvalidMoveError,
            parse_moves, moves,
            trust_input=True,
        )

    def test_parse_moves_commutator_nested(self) -> None:
        """Test parse moves commutator nested."""
        moves = 'F [[R: U]: B] F'
        expect = [
            'F',
            'R', 'U', "R'",
            'B',
            'R', "U'", "R'",
            'F',
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_invalid_operator(self) -> None:
        """Test parse moves invalid operator."""
        moves = 'F [R; U] F'

        self.assertRaises(
            InvalidOperatorError,
            parse_moves, moves,
            trust_input=False,
        )

    def test_parse_moves_complex_1(self) -> None:
        """Test parse moves complex 1."""
        moves = '[[R: U], D] B [F: [U, R]]'
        expect = [
            'R', 'U', "R'", 'D',
            'R', "U'", "R'", "D'",
            'B',
            'F', 'U', 'R', "U'", "R'", "F'",
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_complex_2(self) -> None:
        """Test parse moves complex 2."""
        moves = '[[R F: U L], D] B'
        expect = [
            'R', 'F', 'U', 'L', "F'", "R'",
            'D',
            'R', 'F', "L'", "U'", "F'", "R'",
            "D'",
            'B',
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_simple_multiplier(self) -> None:
        """Test parse moves with simple multiplier."""
        moves = "(R U R' U')3"
        expect = [
            'R', 'U', "R'", "U'",
            'R', 'U', "R'", "U'",
            'R', 'U', "R'", "U'",
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_multiplier_with_commutator(self) -> None:
        """Test parse moves with multiplier and commutator."""
        moves = '([R, U])3'
        expect = [
            'R', 'U', "R'", "U'",
            'R', 'U', "R'", "U'",
            'R', 'U', "R'", "U'",
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_multiplier_with_conjugate(self) -> None:
        """Test parse moves with multiplier and conjugate."""
        moves = '([R: U])2'
        expect = [
            'R', 'U', "R'",
            'R', 'U', "R'",
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_commutator_with_multiplier_inside(self) -> None:
        """Test parse moves with commutator containing multiplier."""
        moves = "[(R U)2, R']"
        expect = [
            'R', 'U', 'R', 'U',
            "R'",
            "U'", "R'", "U'", "R'",
            'R',
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_nested_multipliers(self) -> None:
        """Test parse moves with nested multipliers."""
        moves = '((R U)2)2'
        expect = [
            'R', 'U', 'R', 'U',
            'R', 'U', 'R', 'U',
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_multiple_multipliers(self) -> None:
        """Test parse moves with multiple multipliers."""
        moves = '(R U)2 (F R)2'
        expect = [
            'R', 'U', 'R', 'U',
            'F', 'R', 'F', 'R',
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_simple_inversion(self) -> None:
        """Test parse moves with simple inversion."""
        moves = "(R U)'"
        expect = ["U'", "R'"]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_complex_inversion(self) -> None:
        """Test parse moves with complex inversion."""
        moves = "(R U R' U')'"
        expect = ['U', 'R', "U'", "R'"]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_multiplier_then_inversion(self) -> None:
        """Test parse moves with multiplier then inversion."""
        moves = "(R U)2'"
        expect = ["U'", "R'", "U'", "R'"]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_commutator_then_inversion(self) -> None:
        """Test parse moves with commutator then inversion."""
        moves = "([R, U])'"
        expect = ['U', 'R', "U'", "R'"]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_conjugate_then_inversion(self) -> None:
        """Test parse moves with conjugate then inversion."""
        moves = "([R: U])'"
        expect = ['R', "U'", "R'"]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_commutator_multiplier_inversion(self) -> None:
        """Test parse moves with commutator, multiplier, and inversion."""
        moves = "([R, U])2'"
        expect = [
            'U', 'R', "U'", "R'",
            'U', 'R', "U'", "R'",
        ]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_nested_inversion(self) -> None:
        """Test parse moves with nested inversion."""
        moves = "((R U)')2"
        expect = ["U'", "R'", "U'", "R'"]
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_double_inversion(self) -> None:
        """Test parse moves with double inversion (cancels out)."""
        moves = "((R U)')'"
        expect = ['R', 'U']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_inversion_in_sequence(self) -> None:
        """Test parse moves with inversion in middle of sequence."""
        moves = "F (R U)' D"
        expect = ['F', "U'", "R'", 'D']
        self.assertEqual(
            parse_moves(moves),
            expect,
        )

    def test_parse_moves_apostrophe_variants_after_parenthesis(self) -> None:
        """Test apostrophe variants invert a parenthesis like a quote."""
        cases = {
            '(R U)2\u2019': "(R U)2'",
            '(R U)2`': "(R U)2'",
            '(R U)\u2019': "(R U)'",
            '(R U)`': "(R U)'",
            '(R U R\u2019 U\u2019)2\u2019': "(R U R' U')2'",
            '([R, U\u2019])\u2019': "([R, U'])'",
        }
        for moves, reference in cases.items():
            with self.subTest(moves=moves):
                self.assertEqual(
                    parse_moves(moves, trust_input=False),
                    parse_moves(reference, trust_input=False),
                )


def control_characters(text: str) -> list[str]:
    """
    Collect the control characters of a text.

    Args:
        text: The text to inspect.

    Returns:
        The control characters of the text, in order.

    """
    return [char for char in text if unicodedata.category(char) == 'Cc']


class ParseMovesTouchingTokensTestCase(unittest.TestCase):
    """Tests for times and groups written without a space between them."""

    def test_two_times(self) -> None:
        """Test that a second time is refused as an invalid move."""
        for moves in ('@1@1', 'R@1@1', 'R @1@1 U', '(@1@1)2'):
            with (
                    self.subTest(moves=moves),
                    self.assertRaises(InvalidMoveError),
            ):
                parse_moves(moves, trust_input=False)

    def test_groups_of_layered_moves(self) -> None:
        """Test that a layer number is not read as a modifier."""
        for moves, expected in (
                ('(R)(3U)2', 'R 3U 3U'),
                ("(R)(3U)'", "R 3U'"),
                ('R(2U)2', 'R 2U 2U'),
                ('(R)2(2U)2', 'R R 2U 2U'),
        ):
            with self.subTest(moves=moves):
                self.assertEqual(
                    str(parse_moves(moves, trust_input=False)),
                    expected,
                )


class ParseMovesControlCharactersTestCase(unittest.TestCase):
    """Refused input must reach neither the log nor a message raw."""

    hostile_moves = (
        'R \x1bc Q',
        'R \x1bP1$r\x1b\\ Q',
        'R \x07 Q',
        'R \x9b2J Q',
        'R \x1b]0;title\x07 Q',
    )

    def test_invalid_move_is_escaped(self) -> None:
        """Test the log and the message of an invalid move are escaped."""
        for moves in self.hostile_moves:
            with (
                self.subTest(moves=moves),
                self.assertLogs('cubing_algs.parsing', 'ERROR') as logs,
                self.assertRaises(InvalidMoveError) as context,
            ):
                parse_moves(moves, trust_input=False)

            for line in logs.output:
                self.assertEqual(control_characters(line), [])
            self.assertEqual(
                control_characters(str(context.exception)), [],
            )

    def test_malformed_bracket_is_escaped(self) -> None:
        """Test the message of a malformed bracket is escaped."""
        with self.assertRaises(InvalidBracketError) as context:
            parse_moves('[R \x1bP1$r\x07 U', trust_input=False)

        self.assertIn('Malformed bracket', str(context.exception))
        self.assertEqual(control_characters(str(context.exception)), [])

    def test_invalid_operator_is_escaped(self) -> None:
        """Test the message of an invalid operator is escaped."""
        with self.assertRaises(InvalidOperatorError) as context:
            parse_moves('[R \x1bc U]', trust_input=False)

        self.assertIn('Invalid operator', str(context.exception))
        self.assertEqual(control_characters(str(context.exception)), [])


def readme_calls(title: str) -> list[ast.Call]:
    """
    Collect the parse_moves calls of a commented block of the README.

    Args:
        title: The comment that opens the block, without its `# `.

    Returns:
        The parse_moves calls of the block, up to its first blank line.

    """
    text = README.read_text(encoding='utf-8')
    block = text.split(f'# {title}\n', 1)[1].split('\n\n', 1)[0]

    return [
        node
        for node in ast.walk(ast.parse(block))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == 'parse_moves'
    ]


class ReadmeParsingExamplesTestCase(unittest.TestCase):
    """The parsing examples of the README keep their promise."""

    def test_multiple_formats_give_valid_moves(self) -> None:
        """Each multiple formats example parses into valid moves only."""
        calls = readme_calls('Parsing multiple formats')
        self.assertEqual(len(calls), 4)

        for call in calls:
            args = [ast.literal_eval(arg) for arg in call.args]
            kwargs = {
                str(keyword.arg): ast.literal_eval(keyword.value)
                for keyword in call.keywords
            }
            with self.subTest(args=args, kwargs=kwargs):
                algo = parse_moves(*args, **kwargs)
                self.assertTrue(
                    all(move.is_valid for move in algo),
                    [str(move) for move in algo],
                )


class ParseMovesLastLayerTestCase(unittest.TestCase):
    """Tests for the parse_moves_last_layer function."""

    def test_parse_moves_last_layer(self) -> None:
        """Test parse moves last layer."""
        moves = 'R2 L2'
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves_last_layer(moves),
            expect,
        )

    def test_parse_moves_last_layer_cleaned(self) -> None:
        """Test parse moves last layer cleaned."""
        moves = 'U R2 L2 y'
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves_last_layer(moves),
            expect,
        )

    def test_parse_moves_last_layer_cleaned_advanced(self) -> None:
        """Test parse moves last layer cleaned."""
        moves = "U' y  R2 L2 U y2"
        expect = ['R2', 'L2']
        self.assertEqual(
            parse_moves_last_layer(moves),
            expect,
        )


# ruff: ignore[too-many-public-methods]
class CleanMultilineAndCommentsTestCase(unittest.TestCase):
    """Tests for cleaning multiline text and removing comments."""

    def test_simple_text_without_comments_or_newlines_fast_path(self) -> None:
        """Test the fast path when no comments or newlines are present."""
        text = "R U R' U'"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U'")

    def test_simple_text_with_spaces_only(self) -> None:
        """Test text with only spaces but no comments or newlines."""
        text = "R  U   R'    U'"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R  U   R'    U'")

    def test_single_line_with_comment_at_end(self) -> None:
        """Test removing comment from end of single line."""
        text = "R U R' U' // This is a comment"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U'")

    def test_single_line_with_comment_at_start(self) -> None:
        """Test line starting with comment."""
        text = '// This is a comment'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, '')

    def test_single_line_comment_only_no_moves(self) -> None:
        """Test line with only comment and whitespace."""
        text = '   // Just a comment   '
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, '')

    def test_single_line_with_comment_in_middle(self) -> None:
        """Test comment appearing in middle of moves."""
        text = "R U // comment here R' U'"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, 'R U')

    def test_multiple_comment_markers_in_line(self) -> None:
        """Test line with multiple // markers."""
        text = 'R U // first comment // second comment'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, 'R U')

    def test_multiline_without_comments(self) -> None:
        """Test multiline text without any comments."""
        text = "R U R' U'\nD' R D\nF R F'"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U' D' R D F R F'")

    def test_multiline_with_comments(self) -> None:
        """Test multiline text with comments on each line."""
        text = (
            "R U R' U' // first part\n"
            "D' R D // second part\n"
            "F R F' // third part"
        )
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U' D' R D F R F'")

    def test_multiline_with_some_comments(self) -> None:
        """Test multiline where only some lines have comments."""
        text = "R U R' U' // with comment\nD' R D\nF R F' // another comment"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U' D' R D F R F'")

    def test_multiline_with_empty_lines(self) -> None:
        """Test multiline with empty lines that should be ignored."""
        text = "R U R' U'\n\nD' R D\n   \nF R F'"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U' D' R D F R F'")

    def test_multiline_with_comment_only_lines(self) -> None:
        """Test multiline with lines containing only comments."""
        text = (
            "R U R' U'\n"
            "// This is just a comment\n"
            "D' R D\n"
            "// Another comment\n"
            "F R F'"
        )
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U' D' R D F R F'")

    def test_multiline_mixed_empty_and_comment_lines(self) -> None:
        """Test complex multiline with empty lines, comments, and moves."""
        text = """R U R' U' // setup

        // This is a comment line
        D' R D

        // Another comment

        F R F' // finish"""
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R U R' U' D' R D F R F'")

    def test_whitespace_only_before_comment(self) -> None:
        """Test line with only whitespace before comment."""
        text = 'R U\n   // whitespace before comment\nD R'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, 'R U D R')

    def test_whitespace_preservation_within_moves(self) -> None:
        """Test that whitespace between moves is preserved appropriately."""
        text = "R  U   R'\nD    R     D"
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, "R  U   R' D    R     D")

    def test_empty_string(self) -> None:
        """Test empty string input."""
        text = ''
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, '')

    def test_whitespace_only_string(self) -> None:
        """Test string with only whitespace."""
        text = '   \n  \n   '
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, '')

    def test_newline_only_string(self) -> None:
        """Test string with only newlines."""
        text = '\n\n\n'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, '')

    def test_comment_markers_only(self) -> None:
        """Test string with only comment markers."""
        text = '//\n//\n//'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, '')

    def test_single_newline_character(self) -> None:
        """Test string that is just a newline character."""
        text = '\n'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, '')

    def test_comment_with_no_space_after_marker(self) -> None:
        """Test comment marker directly followed by text."""
        text = 'R U//comment\nD R'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, 'R U D R')

    def test_moves_after_comment_removal_with_extra_spaces(self) -> None:
        """Test extra spaces are handled correctly after comment removal."""
        text = 'R U   // comment with spaces\n   D R   // another comment'
        result = clean_multiline_and_comments(text)
        self.assertEqual(result, 'R U D R')


class ParseMovesMultilineIntegrationTestCase(unittest.TestCase):
    """Tests for multiline move parsing integration."""

    def test_parse_moves_multiline_basic(self) -> None:
        """Test basic multiline parsing integration."""
        multiline_moves = """R U R' U'
        D' R D"""
        single_line_moves = "R U R' U' D' R D"

        multiline_result = parse_moves(multiline_moves)
        single_line_result = parse_moves(single_line_moves)

        self.assertEqual(multiline_result, single_line_result)
        expected = ['R', 'U', "R'", "U'", "D'", 'R', 'D']
        self.assertEqual(list(multiline_result), expected)

    def test_parse_moves_multiline_with_comments(self) -> None:
        """Test multiline parsing with comments."""
        multiline_moves = """R U R' U' // first pair
        D' R D // second pair
        F R F' // third pair"""
        single_line_moves = "R U R' U' D' R D F R F'"

        multiline_result = parse_moves(multiline_moves)
        single_line_result = parse_moves(single_line_moves)

        self.assertEqual(multiline_result, single_line_result)
        expected = ['R', 'U', "R'", "U'", "D'", 'R', 'D', 'F', 'R', "F'"]
        self.assertEqual(list(multiline_result), expected)

    def test_parse_moves_multiline_complex_scramble(self) -> None:
        """Test parsing a complex multiline scramble with comments."""
        scramble = """R2 U2 R2 D2 F2 U2 L2 U2 R2 // cross edges
        B' R' F R B R' F' R // F2L-1
        U' R U R' U R U R' // F2L-2
        U2 R U R' U R U' R' // F2L-3
        U R U' R' F R F' // F2L-4 + OLL
        R U R' F' R U R' U' R' F R2 U' R' U' // PLL"""

        expected_moves = [
            'R2', 'U2', 'R2', 'D2', 'F2', 'U2', 'L2', 'U2', 'R2',
            "B'", "R'", 'F', 'R', 'B', "R'", "F'", 'R',
            "U'", 'R', 'U', "R'", 'U', 'R', 'U', "R'",
            'U2', 'R', 'U', "R'", 'U', 'R', "U'", "R'",
            'U', 'R', "U'", "R'", 'F', 'R', "F'",
            'R', 'U', "R'", "F'", 'R', 'U', "R'", "U'", "R'", 'F', 'R2', "U'",
            "R'", "U'",
        ]

        result = parse_moves(scramble)
        self.assertEqual(list(result), expected_moves)

    def test_parse_moves_multiline_with_empty_lines(self) -> None:
        """Test multiline parsing with empty lines."""
        multiline_moves = """R U R' U'

        D' R D

        F R F'"""

        result = parse_moves(multiline_moves)
        expected = ['R', 'U', "R'", "U'", "D'", 'R', 'D', 'F', 'R', "F'"]
        self.assertEqual(list(result), expected)

    def test_parse_moves_multiline_comment_only_lines(self) -> None:
        """Test multiline parsing with comment-only lines."""
        multiline_moves = """R U R' U'
        // This is just a comment
        D' R D
        // Another comment line
        F R F'"""

        result = parse_moves(multiline_moves)
        expected = ['R', 'U', "R'", "U'", "D'", 'R', 'D', 'F', 'R', "F'"]
        self.assertEqual(list(result), expected)

    def test_parse_moves_multiline_with_commutators(self) -> None:
        """Test multiline parsing with commutators and comments."""
        multiline_moves = """F [R, U] F' // setup and commutator
        D' R D // additional moves"""

        result = parse_moves(multiline_moves)
        expected = ['F', 'R', 'U', "R'", "U'", "F'", "D'", 'R', 'D']
        self.assertEqual(list(result), expected)

    def test_parse_moves_multiline_with_conjugates(self) -> None:
        """Test multiline parsing with conjugates and comments."""
        multiline_moves = """[R: U R U'] // conjugate
        F R F' // more moves"""

        result = parse_moves(multiline_moves)
        expected = ['R', 'U', 'R', "U'", "R'", 'F', 'R', "F'"]
        self.assertEqual(list(result), expected)

    def test_parse_moves_backward_compatibility_single_line(self) -> None:
        """Test that single line input still works exactly as before."""
        single_line = "R U R' U' D' R D F R F'"
        result = parse_moves(single_line)
        expected = ['R', 'U', "R'", "U'", "D'", 'R', 'D', 'F', 'R', "F'"]
        self.assertEqual(list(result), expected)

    def test_parse_moves_backward_compatibility_with_existing_comments(
            self) -> None:
        """Test backward compatibility when comments were in single line."""
        moves_with_comment = "R U R' U' // this should work"
        result = parse_moves(moves_with_comment)
        expected = ['R', 'U', "R'", "U'"]
        self.assertEqual(list(result), expected)

    def test_parse_moves_multiline_trust_input(self) -> None:
        """Test multiline parsing with trust_input enabled."""
        multiline_moves = """R U R' U' // first part
        D' R D // second part"""

        result = parse_moves(multiline_moves, trust_input=True)
        expected = ['R', 'U', "R'", "U'", "D'", 'R', 'D']
        self.assertEqual(list(result), expected)

    def test_parse_moves_multiline_no_trust_input(self) -> None:
        """Test multiline parsing with trust_input disabled."""
        multiline_moves = """R U R' U' // first part
        D' R D // second part"""

        result = parse_moves(multiline_moves, trust_input=False)
        expected = ['R', 'U', "R'", "U'", "D'", 'R', 'D']
        self.assertEqual(list(result), expected)

    def test_parse_moves_multiline_with_pauses(self) -> None:
        """Test multiline parsing with pause notation."""
        multiline_moves = """R U . R' U' // with pause
        D' R D . // ending pause"""

        result = parse_moves(multiline_moves)
        expected = ['R', 'U', '.', "R'", "U'", "D'", 'R', 'D', '.']
        self.assertEqual(list(result), expected)

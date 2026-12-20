"""Tests for wide move transformation functions."""
import unittest

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import REWIDE_MOVES
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform import wide
from cubing_algs.transform.degrip import degrip_moves
from cubing_algs.transform.wide import rewide
from cubing_algs.transform.wide import rewide_3x3x3_moves
from cubing_algs.transform.wide import rewide_timed_3x3x3_moves
from cubing_algs.transform.wide import unwide_rotation_3x3x3_moves
from cubing_algs.transform.wide import unwide_slice_3x3x3_moves
from cubing_algs.vcube import VCube


def final_state(algorithm: Algorithm, size: int) -> str | None:
    """
    Play an algorithm on a solved cube of the given size.

    Args:
        algorithm: The moves to play.
        size: The size of the cube.

    Returns:
        The facelets of the cube, or None when the cube refuses a move.

    """
    cube = VCube(size=size)
    try:
        cube.rotate(algorithm)
    except InvalidMoveError:
        return None
    return cube.state


# ruff: ignore[too-many-public-methods]
class TransformWideTestCase(unittest.TestCase):
    """Tests for wide move transformations."""

    def test_unwide_rotation_moves(self) -> None:
        """Test unwide rotation moves."""
        provide = parse_moves('f r u')
        expect = parse_moves('B z L x D y')

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_rotation_moves_standard(self) -> None:
        """Test unwide rotation moves standard."""
        provide = parse_moves('Fw Rw Uw')
        expect = parse_moves('B z L x D y')

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_rotation_moves_part_two(self) -> None:
        """Test unwide rotation moves part two."""
        provide = parse_moves('b l d')
        expect = parse_moves("F z' R x' U y'")

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_rotation_moves_part_two_standard(self) -> None:
        """Test unwide rotation moves part two standard."""
        provide = parse_moves('Bw Lw Dw')
        expect = parse_moves("F z' R x' U y'")

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_rotation_moves_part_three(self) -> None:
        """Test unwide rotation moves part three."""
        provide = parse_moves('r F u b')
        expect = parse_moves("L x F D y F z'")

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_rotation_moves_part_three_standard(self) -> None:
        """Test unwide rotation moves part three standard."""
        provide = parse_moves('Rw F Uw b')
        expect = parse_moves("L x F D y F z'")

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_rotation_moves_cleaned(self) -> None:
        """Test unwide rotation moves cleaned."""
        provide = parse_moves('f r u')
        expect = parse_moves('B D B')

        result = degrip_moves(
            unwide_rotation_3x3x3_moves(
                provide,
            ),
        )

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_rotation_moves_cleaned_part_two(self) -> None:
        """Test unwide rotation moves cleaned part two."""
        provide = parse_moves('b l d')
        expect = parse_moves('F D B')

        result = degrip_moves(
            unwide_rotation_3x3x3_moves(
                provide,
            ),
        )

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_slice_moves(self) -> None:
        """Test unwide slice moves."""
        provide = parse_moves('f r u')
        expect = parse_moves("F S R M' U E'")

        result = unwide_slice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_slice_moves_standard(self) -> None:
        """Test unwide slice moves standard."""
        provide = parse_moves('Fw Rw Uw')
        expect = parse_moves("F S R M' U E'")

        result = unwide_slice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_slice_moves_part_two(self) -> None:
        """Test unwide slice moves part two."""
        provide = parse_moves('b l d')
        expect = parse_moves("B S' L M D E")

        result = unwide_slice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_slice_moves_part_three(self) -> None:
        """Test unwide slice moves part three."""
        provide = parse_moves('r F u b')
        expect = parse_moves("R M' F U E' B S'")

        result = unwide_slice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_timed_moves(self) -> None:
        """Test unwide timed moves."""
        provide = parse_moves('f@1 r@2 u@3')
        expect = parse_moves('B@1 z@1 L@2 x@2 D@3 y@3')

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unwide_timed_pauses(self) -> None:
        """Test unwide timed pauses."""
        provide = parse_moves('f@1 .@2 r@3 u@4')
        expect = parse_moves('B@1 z@1 .@2 L@3 x@3 D@4 y@4')

        result = unwide_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_moves(self) -> None:
        """Test rewide moves."""
        provide = parse_moves('L x')
        expect = parse_moves('r')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_moves_alt(self) -> None:
        """Test rewide moves alt."""
        provide = parse_moves('x L')
        expect = parse_moves('r')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_moves_mixed(self) -> None:
        """Test rewide moves mixed."""
        provide = parse_moves('L x f')
        expect = parse_moves('r f')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_moves_mixed_big_moves(self) -> None:
        """Test rewide moves mixed big moves."""
        provide = parse_moves('L x 2F')
        expect = parse_moves('r 2F')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        provide = parse_moves('2L x 2F')
        expect = parse_moves('2L x 2F')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_moves_mixed_timed_moves(self) -> None:
        """Test rewide moves mixed timed moves."""
        provide = parse_moves('L@1 x@2 F@3')
        expect = parse_moves('r@1 F@3')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        provide = parse_moves("L'@1 x'@2 F@3")
        expect = parse_moves("r'@1 F@3")

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_moves_mixed_timed_moves_timed_pauses(self) -> None:
        """Test rewide moves mixed timed moves timed pauses."""
        provide = parse_moves('L@1 x@2 .@3 F@4')
        expect = parse_moves('r@1 .@3 F@4')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        provide = parse_moves('L@1 x@2 F@3 .@4')
        expect = parse_moves('r@1 F@3 .@4')

        result = rewide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_max(self) -> None:
        """Test rewide max."""
        provide = parse_moves('L x')

        self.assertEqual(
            rewide(provide, {}, 0),
            provide,
        )


class TransformWideTimedTestCase(unittest.TestCase):
    """Tests for timed wide move transformations."""

    def test_rewide_timed_moves(self) -> None:
        """Test rewide timed moves."""
        provide = parse_moves('L@0 x@30 F')
        expect = parse_moves('r@0 F')

        result = rewide_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_timed_moves_alt(self) -> None:
        """Test rewide timed moves alt."""
        provide = parse_moves('x@0 L@30 F')
        expect = parse_moves('r@0 F')

        result = rewide_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_timed_moves_failed(self) -> None:
        """Test rewide timed moves failed."""
        provide = parse_moves('L@10 x@30 F')

        result = rewide_timed_3x3x3_moves(10)(provide)

        self.assertEqual(
            result,
            provide,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_rewide_timed_moves_failed_zero_move(self) -> None:
        """Test rewide timed moves failed zero move."""
        provide = parse_moves('L@0 x@30 F')

        result = rewide_timed_3x3x3_moves(10)(provide)

        self.assertEqual(
            result,
            provide,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))


class TransformWideEquivalenceTestCase(unittest.TestCase):
    """Tests for wide move equivalence verification."""

    def test_equivalences(self) -> None:
        """Test equivalences."""
        for moves, equivalence in REWIDE_MOVES.items():
            with self.subTest(moves=moves, equivalence=equivalence):
                cube_a = VCube()
                cube_a.rotate(parse_moves(moves))

                cube_b = VCube()
                cube_b.rotate(parse_moves(equivalence))

                self.assertEqual(cube_a.state, cube_b.state)


class TransformWideCubeSizeTestCase(unittest.TestCase):
    """Tests that the wide conversions say they hold on a 3x3x3 only."""

    CASES = (
        (rewide_3x3x3_moves, 'x2 R2'),
        (unwide_rotation_3x3x3_moves, "Fw' Rw U"),
        (unwide_slice_3x3x3_moves, "Rw U Fw'"),
    )

    def test_names_say_3x3x3(self) -> None:
        """Each conversion says 3x3x3 in its name, with no alias."""
        names = (
            'unwide_slice_3x3x3_moves',
            'unwide_rotation_3x3x3_moves',
            'rewide_3x3x3_moves',
            'rewide_timed_3x3x3_moves',
        )
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(hasattr(wide, name))
                self.assertFalse(
                    hasattr(wide, name.replace('_3x3x3', '')),
                )

    def test_docstrings_say_3x3x3_only(self) -> None:
        """Each conversion built on the 3x3x3 tables says so."""
        functions = (
            unwide_slice_3x3x3_moves,
            unwide_rotation_3x3x3_moves,
            rewide_3x3x3_moves,
            rewide_timed_3x3x3_moves,
        )
        for function in functions:
            with self.subTest(function=function.__name__):
                self.assertIn('3x3x3 only', function.__doc__ or '')

    def test_same_state_on_3x3x3(self) -> None:
        """Each conversion keeps the state of a 3x3x3."""
        for function, moves in self.CASES:
            with self.subTest(function=function.__name__, moves=moves):
                algorithm = parse_moves(moves)
                expected = final_state(algorithm, 3)

                self.assertIsNotNone(expected)
                self.assertEqual(
                    final_state(function(algorithm), 3), expected,
                )

    def test_other_state_on_bigger_cubes(self) -> None:
        """
        Each conversion changes or breaks the state of a bigger cube.

        This pins the 3x3x3 limit the docstrings state: turn it round
        the day the conversions learn the size of the cube.
        """
        for function, moves in self.CASES:
            for size in (4, 5, 6):
                with self.subTest(
                        function=function.__name__, moves=moves, size=size,
                ):
                    algorithm = parse_moves(moves)
                    expected = final_state(algorithm, size)
                    result = final_state(function(algorithm), size)

                    self.assertFalse(
                        expected is not None and result == expected,
                    )

"""Tests for slice move transformation functions."""
import unittest

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import RESLICE_MOVES
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform import slice as slice_module
from cubing_algs.transform.slice import reslice
from cubing_algs.transform.slice import reslice_3x3x3_moves
from cubing_algs.transform.slice import reslice_e_3x3x3_moves
from cubing_algs.transform.slice import reslice_e_timed_3x3x3_moves
from cubing_algs.transform.slice import reslice_m_3x3x3_moves
from cubing_algs.transform.slice import reslice_m_timed_3x3x3_moves
from cubing_algs.transform.slice import reslice_s_3x3x3_moves
from cubing_algs.transform.slice import reslice_s_timed_3x3x3_moves
from cubing_algs.transform.slice import reslice_timed_3x3x3_moves
from cubing_algs.transform.slice import unslice_rotation_3x3x3_moves
from cubing_algs.transform.slice import unslice_wide_3x3x3_moves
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


class TransformSliceTestCase(unittest.TestCase):
    """Tests for slice move transformations."""

    def test_unslice_rotation_moves(self) -> None:
        """Test unslice rotation moves."""
        provide = parse_moves('M2 U S E')
        expect = parse_moves("L2 R2 x2 U F' B z D' U y'")

        result = unslice_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unslice_wide_moves(self) -> None:
        """Test unslice wide moves."""
        provide = parse_moves('M2 U S E')
        expect = parse_moves("r2 R2 U f F' u' U")

        result = unslice_wide_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unslice_timed_moves(self) -> None:
        """Test unslice timed moves."""
        provide = parse_moves('M2@1 U@2 S@3 E@4')
        expect = parse_moves(
            "L2@1 R2@1 x2@1 U@2 F'@3 B@3 z@3 D'@4 U@4 y'@4",
        )

        result = unslice_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unslice_timed_moves_pauses(self) -> None:
        """Test unslice timed moves pauses."""
        provide = parse_moves('M2@1 .@2 U@3 S@4 E@5')
        expect = parse_moves(
            "L2@1 R2@1 x2@1 .@2 U@3 F'@4 B@4 z@4 D'@5 U@5 y'@5",
        )

        result = unslice_rotation_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_moves(self) -> None:
        """Test reslice moves."""
        provide = parse_moves("U' D")
        expect = parse_moves("E' y'")

        result = reslice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_moves_alt(self) -> None:
        """Test reslice moves alt."""
        provide = parse_moves("D U'")
        expect = parse_moves("E' y'")

        result = reslice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_moves_wide(self) -> None:
        """Test reslice moves wide."""
        provide = parse_moves("r' R")
        expect = parse_moves('M')

        result = reslice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_moves_wide_alt(self) -> None:
        """Test reslice moves wide alt."""
        provide = parse_moves("R r'")
        expect = parse_moves('M')

        result = reslice_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_e_moves(self) -> None:
        """Test reslice e moves."""
        provide = parse_moves("U' D F")
        expect = parse_moves("E' y' F")

        result = reslice_e_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_e_moves_doubled(self) -> None:
        """Test reslice e moves."""
        provide = parse_moves('U2 D2 F')
        expect = parse_moves('E2 y2 F')

        result = reslice_e_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_moves(self) -> None:
        """Test reslice m moves."""
        provide = parse_moves("L' R F")
        expect = parse_moves('M x F')

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_moves_double(self) -> None:
        """Test reslice m moves double."""
        provide = parse_moves('R2 L2 F')
        expect = parse_moves('M2 x2 F')

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_moves_timed(self) -> None:
        """Test reslice m moves timed."""
        provide = parse_moves("L'@100 R@200 F@300")
        expect = parse_moves('M@100 x@100 F@300')

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_moves_complete_timed(self) -> None:
        """Test reslice m moves complete timed."""
        provide = parse_moves("L'@100 R@200 x'@300 F@400")
        expect = parse_moves('M@100 F@400')

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_moves_big(self) -> None:
        """Test reslice m moves big."""
        provide = parse_moves("L' R 2F")
        expect = parse_moves('M x 2F')

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        provide = parse_moves("2L' R 2F")
        expect = parse_moves("2L' R 2F")

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_moves_big_timed(self) -> None:
        """Test reslice m moves big timed."""
        provide = parse_moves("L' R 2F@200")
        expect = parse_moves('M x 2F@200')

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        provide = parse_moves("2L'@100 R@200 2F@300")
        expect = parse_moves("2L'@100 R@200 2F@300")

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_moves_big_timed_pauses(self) -> None:
        """Test reslice m moves big timed pauses."""
        provide = parse_moves("L' . R 2F@200")
        expect = parse_moves("L' . R 2F@200")

        result = reslice_m_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_s_moves(self) -> None:
        """Test reslice s moves."""
        provide = parse_moves("B' F F")
        expect = parse_moves("S' z F")

        result = reslice_s_3x3x3_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_max(self) -> None:
        """Test reslice max."""
        provide = parse_moves("U' D")

        self.assertEqual(
            reslice(provide, {}, 0),
            provide,
        )


# ruff: ignore[too-many-public-methods]
class TransformSliceTimedTestCase(unittest.TestCase):
    """Tests for timed slice move transformations."""

    def test_reslice_timed_moves(self) -> None:
        """Test reslice timed moves."""
        provide = parse_moves("U'@100 D@150")
        expect = parse_moves("E'@100 y'@100")

        result = reslice_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_failed(self) -> None:
        """Test reslice timed moves failed."""
        provide = parse_moves("U'@100 D@150")

        result = reslice_timed_3x3x3_moves(10)(provide)

        self.assertEqual(
            result,
            provide,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_failed_zero_move(self) -> None:
        """Test reslice timed moves failed zero move."""
        provide = parse_moves("U'@0 D@150")

        result = reslice_timed_3x3x3_moves(10)(provide)

        self.assertEqual(
            result,
            provide,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_chained(self) -> None:
        """Test reslice timed moves chained."""
        provide = parse_moves(
            "F@21031 "
            "B'@23249 F@23279 "
            "B'@23520 F@23520 "
            "D@23789 "
            "R@24060 L'@24060 "
            "L'@24300 R@24301 "
            "U'@24809 R'@25499 "
            "L@25529 D@26309 "
            "U'@26311 U'@26639 "
            "D@26640 L@27089 "
            "R'@27090 D@27780",
        )
        expect = parse_moves(
            "F@21031 "
            "B'@23249 F@23279 "
            "S'@23520 z@23520 "
            "D@23789 "
            "M@24060 x@24060 "
            "M@24300 x@24300 "
            "U'@24809 R'@25499 "
            "L@25529 "
            "E'@26309 y'@26309 "
            "E'@26639 y'@26639 "
            "M'@27089 x'@27089 "
            "D@27780",
        )

        result = reslice_timed_3x3x3_moves(20)(provide)
        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        expect = parse_moves(
            "F@21031 "
            "S'@23249 z@23249 "
            "S'@23520 z@23520 "
            "D@23789 "
            "M@24060 x@24060 "
            "M@24300 x@24300 "
            "U'@24809 "
            "M'@25499 x'@25499 "
            "E'@26309 y'@26309 "
            "E'@26639 y'@26639 "
            "M'@27089 x'@27089 "
            "D@27780",
        )

        result = reslice_timed_3x3x3_moves(50)(provide)
        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_without_time(self) -> None:
        """Test reslice timed moves without time."""
        provide = parse_moves("U' D")
        expect = parse_moves("E'y'")

        result = reslice_timed_3x3x3_moves()(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_timed_moves(self) -> None:
        """Test reslice m timed moves."""
        provide = parse_moves("L'@0 R@30 F@70")
        expect = parse_moves('M@0 x@0 F@70')

        result = reslice_m_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_complete_timed_moves(self) -> None:
        """Test reslice m complete timed moves."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")
        expect = parse_moves('M@0 F@70')

        result = reslice_m_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        provide = parse_moves("L'@0 x'@30 R@60 F@70")

        result = reslice_m_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

        provide = parse_moves("x'@0 L'@30 R@60 F@70")

        result = reslice_m_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_complete_timed_moves_alt(self) -> None:
        """Test reslice m complete timed moves alt."""
        expect = parse_moves('M@0 F@70')
        move_tests = [
            ["L'@0 R@30 x'@60 F@70"],
            ["R@0 L'@30 x'@60 F@70"],
            ["x'@0 L'@30 R@60 F@70"],
            ["x'@0 R@30 L'@60 F@70"],
            ["L'@0 x'@30 R@60 F@70"],
            ["R@0 x'@30 L'@60 F@70"],
        ]

        for moves in move_tests:
            provide = parse_moves(moves)

            result = reslice_m_timed_3x3x3_moves(50)(provide)

            self.assertEqual(
                result,
                expect,
            )

            for m in result:
                self.assertTrue(isinstance(m, Move))

    def test_reslice_m_complete_timed_moves_failed(self) -> None:
        """Test reslice m complete timed moves failed."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")

        result = reslice_m_timed_3x3x3_moves(10)(provide)

        self.assertEqual(
            result,
            provide,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_s_timed_moves(self) -> None:
        """Test reslice s timed moves."""
        provide = parse_moves("B'@0 F@30 F@70")
        expect = parse_moves("S'@0 z@0 F@70")

        result = reslice_s_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_e_timed_moves(self) -> None:
        """Test reslice e timed moves."""
        provide = parse_moves("U'@0 D@30 F@70")
        expect = parse_moves("E'@0 y'@0 F@70")

        result = reslice_e_timed_3x3x3_moves(50)(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_timed_moves_pattern_lengths_two_only(self) -> None:
        """Test reslice m timed moves pattern lengths two only."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")
        expect = parse_moves("M@0 x@0 x'@60 F@70")

        result = reslice_m_timed_3x3x3_moves(50, pattern_lengths=(2,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_timed_moves_pattern_lengths_three_only(self) -> None:
        """Test reslice m timed moves pattern lengths three only."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")
        expect = parse_moves('M@0 F@70')

        result = reslice_m_timed_3x3x3_moves(50, pattern_lengths=(3,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_timed_moves_pattern_lengths_three_no_match(
        self,
    ) -> None:
        """Test reslice m timed moves pattern lengths three no match."""
        provide = parse_moves("L'@0 R@30 F@70")
        expect = parse_moves("L'@0 R@30 F@70")

        result = reslice_m_timed_3x3x3_moves(50, pattern_lengths=(3,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_timed_moves_pattern_lengths_two_three(self) -> None:
        """Test reslice m timed moves pattern lengths two three."""
        provide = parse_moves("L'@0 R@30 F@70")
        expect = parse_moves('M@0 x@0 F@70')

        result = reslice_m_timed_3x3x3_moves(
            50, pattern_lengths=(2, 3),
        )(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_m_timed_moves_pattern_lengths_two_three_complete(
        self,
    ) -> None:
        """Test reslice m timed moves pattern lengths two three complete."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")
        expect = parse_moves("M@0 x@0 x'@60 F@70")

        result = reslice_m_timed_3x3x3_moves(
            50, pattern_lengths=(2, 3),
        )(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_s_timed_moves_pattern_lengths_two_only(self) -> None:
        """Test reslice s timed moves pattern lengths two only."""
        provide = parse_moves("B'@0 F@30 z'@60 U@70")
        expect = parse_moves("S'@0 z@0 z'@60 U@70")

        result = reslice_s_timed_3x3x3_moves(50, pattern_lengths=(2,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_s_timed_moves_pattern_lengths_three_only(self) -> None:
        """Test reslice s timed moves pattern lengths three only."""
        provide = parse_moves("B'@0 F@30 z'@60 U@70")
        expect = parse_moves("S'@0 U@70")

        result = reslice_s_timed_3x3x3_moves(50, pattern_lengths=(3,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_s_timed_moves_pattern_lengths_three_no_match(
        self,
    ) -> None:
        """Test reslice s timed moves pattern lengths three no match."""
        provide = parse_moves("B'@0 F@30 U@70")
        expect = parse_moves("B'@0 F@30 U@70")

        result = reslice_s_timed_3x3x3_moves(50, pattern_lengths=(3,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_e_timed_moves_pattern_lengths_two_only(self) -> None:
        """Test reslice e timed moves pattern lengths two only."""
        provide = parse_moves("D'@0 U@30 y'@60 F@70")
        expect = parse_moves("E@0 y@0 y'@60 F@70")

        result = reslice_e_timed_3x3x3_moves(50, pattern_lengths=(2,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_e_timed_moves_pattern_lengths_three_only(self) -> None:
        """Test reslice e timed moves pattern lengths three only."""
        provide = parse_moves("D'@0 U@30 y'@60 F@70")
        expect = parse_moves('E@0 F@70')

        result = reslice_e_timed_3x3x3_moves(50, pattern_lengths=(3,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_e_timed_moves_pattern_lengths_three_no_match(
        self,
    ) -> None:
        """Test reslice e timed moves pattern lengths three no match."""
        provide = parse_moves("U'@0 D@30 F@70")
        expect = parse_moves("U'@0 D@30 F@70")

        result = reslice_e_timed_3x3x3_moves(50, pattern_lengths=(3,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_two_only(self) -> None:
        """Test reslice timed moves pattern lengths two only."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")
        expect = parse_moves("M@0 x@0 x'@60 F@70")

        result = reslice_timed_3x3x3_moves(50, pattern_lengths=(2,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_three_only(self) -> None:
        """Test reslice timed moves pattern lengths three only."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")
        expect = parse_moves('M@0 F@70')

        result = reslice_timed_3x3x3_moves(50, pattern_lengths=(3,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_two_three(self) -> None:
        """Test reslice timed moves pattern lengths two three."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")
        expect = parse_moves("M@0 x@0 x'@60 F@70")

        result = reslice_timed_3x3x3_moves(50, pattern_lengths=(2, 3))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_multiple_patterns(
        self,
    ) -> None:
        """Test reslice timed moves pattern lengths multiple patterns."""
        provide = parse_moves(
            "L'@0 R@30 "
            "B'@100 F@130 "
            "U'@200 D@230 "
            "F@300",
        )
        expect = parse_moves(
            "M@0 x@0 "
            "S'@100 z@100 "
            "E'@200 y'@200 "
            "F@300",
        )

        result = reslice_timed_3x3x3_moves(50, pattern_lengths=(2,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_mixed_matches(self) -> None:
        """Test reslice timed moves pattern lengths mixed matches."""
        provide = parse_moves(
            "L'@0 R@30 x'@60 "
            "B'@100 F@130 "
            "F@200",
        )
        expect = parse_moves(
            "M@0 x@0 x'@60 "
            "S'@100 z@100 "
            "F@200",
        )

        result = reslice_timed_3x3x3_moves(50, pattern_lengths=(2,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_default_vs_two_only(
        self,
    ) -> None:
        """Test reslice timed moves pattern lengths default vs two only."""
        provide = parse_moves("L'@0 R@30 x'@60 F@70")

        expect_default = parse_moves('M@0 F@70')
        result_default = reslice_timed_3x3x3_moves(50)(provide)
        self.assertEqual(result_default, expect_default)

        expect_two_only = parse_moves("M@0 x@0 x'@60 F@70")
        result_two_only = reslice_timed_3x3x3_moves(
            50, pattern_lengths=(2,),
        )(provide)
        self.assertEqual(result_two_only, expect_two_only)

    def test_reslice_m_timed_moves_pattern_lengths_wide_moves(self) -> None:
        """Test reslice m timed moves pattern lengths wide moves."""
        provide = parse_moves("R@0 r'@30 F@70")
        expect = parse_moves('M@0 F@70')

        result = reslice_m_timed_3x3x3_moves(50, pattern_lengths=(2,))(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_empty_tuple(self) -> None:
        """Test reslice timed moves pattern lengths empty tuple."""
        provide = parse_moves("L'@0 R@30 F@70")
        expect = parse_moves("L'@0 R@30 F@70")

        result = reslice_timed_3x3x3_moves(50, pattern_lengths=())(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_reslice_timed_moves_pattern_lengths_order_matters(self) -> None:
        """Test reslice timed moves pattern lengths order matters."""
        provide = parse_moves("L'@0 R@30 x'@50 U'@100 D@130 y@150 F@200")

        expect_three_two = parse_moves("M@0 E'@100 F@200")
        result_three_two = reslice_timed_3x3x3_moves(
            50, pattern_lengths=(3, 2),
        )(provide)
        self.assertEqual(result_three_two, expect_three_two)

        expect_two_three = parse_moves(
            "M@0 x@0 x'@50 E'@100 y'@100 y@150 F@200",
        )
        result_two_three = reslice_timed_3x3x3_moves(
            50, pattern_lengths=(2, 3),
        )(provide)
        self.assertEqual(result_two_three, expect_two_three)


class TransformSliceEquivalenceTestCase(unittest.TestCase):
    """Tests for slice move equivalence verification."""

    def test_equivalences(self) -> None:
        """Test equivalences."""
        for moves, equivalence in RESLICE_MOVES.items():
            with self.subTest(moves=moves, equivalence=equivalence):
                cube_a = VCube()
                cube_a.rotate(parse_moves(moves))

                cube_b = VCube()
                cube_b.rotate(parse_moves(equivalence))

                self.assertEqual(cube_a.state, cube_b.state)


class TransformSliceCubeSizeTestCase(unittest.TestCase):
    """Tests that the slice conversions say they hold on a 3x3x3 only."""

    CASES = (
        (unslice_wide_3x3x3_moves, "M U S'"),
        (unslice_rotation_3x3x3_moves, "M U S'"),
        (reslice_m_3x3x3_moves, "R L' x'"),
        (reslice_s_3x3x3_moves, "F' B z"),
        (reslice_e_3x3x3_moves, "U D' y'"),
        (reslice_3x3x3_moves, "R L' x' F' B z U D' y'"),
    )

    def test_names_say_3x3x3(self) -> None:
        """Each conversion says 3x3x3 in its name, with no alias."""
        names = (
            'unslice_wide_3x3x3_moves',
            'unslice_rotation_3x3x3_moves',
            'reslice_m_3x3x3_moves',
            'reslice_s_3x3x3_moves',
            'reslice_e_3x3x3_moves',
            'reslice_3x3x3_moves',
            'reslice_m_timed_3x3x3_moves',
            'reslice_s_timed_3x3x3_moves',
            'reslice_e_timed_3x3x3_moves',
            'reslice_timed_3x3x3_moves',
        )
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(hasattr(slice_module, name))
                self.assertFalse(
                    hasattr(slice_module, name.replace('_3x3x3', '')),
                )

    def test_docstrings_say_3x3x3_only(self) -> None:
        """Each conversion built on the 3x3x3 tables says so."""
        functions = (
            unslice_wide_3x3x3_moves,
            unslice_rotation_3x3x3_moves,
            reslice_m_3x3x3_moves,
            reslice_s_3x3x3_moves,
            reslice_e_3x3x3_moves,
            reslice_3x3x3_moves,
            reslice_m_timed_3x3x3_moves,
            reslice_s_timed_3x3x3_moves,
            reslice_e_timed_3x3x3_moves,
            reslice_timed_3x3x3_moves,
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

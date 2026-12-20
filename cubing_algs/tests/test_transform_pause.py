"""Tests for pause transformation functions."""
import unittest

from cubing_algs.constants import MAX_PAUSES_PER_GAP
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.pause import pause_moves
from cubing_algs.transform.pause import unpause_moves


class TransformUnpauseTestCase(unittest.TestCase):
    """Tests for removing pauses from algorithms."""

    def test_unpause_moves(self) -> None:
        """Test unpause moves."""
        provide = parse_moves(
            "F@1 R@2 .@3 U2@4 F'@5",
        )
        expect = parse_moves("F@1 R@2 U2@4 F'@5")

        result = unpause_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_unpause_moves_untimed(self) -> None:
        """Test unpause moves untimed."""
        provide = parse_moves(
            "F@1 R . U2 F'@4",
        )
        expect = parse_moves("F@1 R U2 F'@4")

        result = unpause_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))


class TransformPauseTestCase(unittest.TestCase):
    """Tests for adding pauses to algorithms based on timing."""

    def test_pause_moves(self) -> None:
        """Test pause moves."""
        provide = parse_moves(
            "F@0 R@300 U2@1300 F'@1450",
        )
        expect = parse_moves(
            "F@0 R@300 .@800 U2@1300 F'@1450",
        )

        result = pause_moves()(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_pause_moves_empty(self) -> None:
        """Test pause moves empty."""
        provide = parse_moves('')

        result = pause_moves()(provide)

        self.assertEqual(
            result,
            provide,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_pause_moves_untimed(self) -> None:
        """Test pause moves untimed."""
        provide = parse_moves(
            "F R U2 F'",
        )
        expect = parse_moves(
            "F R U2 F'",
        )

        result = pause_moves()(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_pause_moves_untimed_partial(self) -> None:
        """Test pause moves untimed partial."""
        provide = parse_moves(
            "F@0 R@300 U2@1300 F'",
        )
        expect = parse_moves(
            "F@0 R@300 U2@1300 F'",
        )

        result = pause_moves()(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))


class TransformPauseConfigTestCase(unittest.TestCase):
    """Tests for pause configuration with custom thresholds."""

    def test_pause_moves(self) -> None:
        """Test pause moves."""
        provide = parse_moves(
            "F@0 R@300 U2@1300 F'@1450",
        )
        expect = parse_moves(
            "F@0 R@300 .@800 U2@1300 F'@1450",
        )

        result = provide.transform(pause_moves())

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_pause_moves_configured(self) -> None:
        """Test pause moves configured."""
        provide = parse_moves(
            "F@0 R@300 U2@1300 F'@1450",
        )
        expect = parse_moves(
            "F@0 R@300 .@800 U2@1300 F'@1450",
        )

        result = provide.transform(pause_moves(300, 2))

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_pause_moves_configured_multiple(self) -> None:
        """Test pause moves configured multiple."""
        provide = parse_moves(
            "F@0 R@300 U2@1300 F'@1450",
        )
        expect = parse_moves(
            "F@0 R@300 .@800 .@1200 U2@1300 F'@1450",
        )

        result = provide.transform(pause_moves(200, 2, multiple=True))

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_pause_moves_multiple_capped(self) -> None:
        """Test multiple pauses are capped in a long gap, centered."""
        provide = parse_moves('F@0 R@10000')
        expect = parse_moves(
            'F@0 .@3400 .@3800 .@4200 .@4600 .@5000 '
            '.@5400 .@5800 .@6200 .@6600 .@7000 R@10000',
        )

        result = provide.transform(pause_moves(200, 2, multiple=True))

        self.assertEqual(
            result,
            expect,
        )

    def test_pause_moves_multiple_huge_gap(self) -> None:
        """Test a gap of years does not expand into billions of pauses."""
        provide = parse_moves('R@0 U@400000000000')

        result = provide.transform(pause_moves(200, 2, multiple=True))

        self.assertEqual(len(result), 2 + MAX_PAUSES_PER_GAP)

    def test_pause_moves_threshold_not_positive(self) -> None:
        """Test a zero or negative threshold is refused."""
        for speed, factor in ((0, 2), (200, 0), (-200, 2)):
            with (
                self.subTest(speed=speed, factor=factor),
                self.assertRaises(ValueError),
            ):
                pause_moves(speed, factor)

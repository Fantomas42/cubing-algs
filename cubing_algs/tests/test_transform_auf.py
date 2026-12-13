"""Tests for AUF transformation functions."""
import unittest

from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.auf import remove_auf_moves


class TransformRemoveAUFTestCase(unittest.TestCase):
    """Tests for AUF removal transformation."""

    def test_remove_auf_moves_pre_one(self) -> None:
        """Test remove auf moves pre one."""
        provide = parse_moves('U F R B')
        expect = parse_moves('L F R')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_pre_one_prime(self) -> None:
        """Test remove auf moves pre one prime."""
        provide = parse_moves("U' F R B")
        expect = parse_moves('R B L')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_pre_one_double(self) -> None:
        """Test remove auf moves pre one double."""
        provide = parse_moves('U2 F R B')
        expect = parse_moves('B L F')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_post_one(self) -> None:
        """Test remove auf moves post one."""
        provide = parse_moves('F R B U')
        expect = parse_moves('L F R')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_post_one_prime(self) -> None:
        """Test remove auf moves post one prime."""
        provide = parse_moves("F R B U'")
        expect = parse_moves('R B L')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_pre_post_double(self) -> None:
        """Test remove auf moves pre post double."""
        provide = parse_moves('F R B U2')
        expect = parse_moves('B L F')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_pre_pause_double(self) -> None:
        """Test remove auf moves pre pause double."""
        provide = parse_moves('U . U F R B')
        expect = parse_moves('B L F')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_post_pause_double(self) -> None:
        """Test remove auf moves post pause double."""
        provide = parse_moves('F R B U . U')
        expect = parse_moves('B L F')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_pre_pause_cancel(self) -> None:
        """Test remove auf moves pre pause cancel."""
        provide = parse_moves("U . U' F R B")
        expect = parse_moves('F R B')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_post_pause_cancel(self) -> None:
        """Test remove auf moves post pause cancel."""
        provide = parse_moves("F R B U . U'")
        expect = parse_moves('F R B')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_double_cancel(self) -> None:
        """Test remove auf moves double cancel."""
        provide = parse_moves('U U F R B U2')
        expect = parse_moves('F R B')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_pre_post(self) -> None:
        """Test remove auf moves pre post."""
        provide = parse_moves('U F R B U2')
        expect = parse_moves('R B L')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_pre_post_paused(self) -> None:
        """Test remove auf moves pre post paused."""
        provide = parse_moves('U F R B U . U')
        expect = parse_moves('R B L')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_keeps_layered_moves(self) -> None:
        """Wide and inner U moves are not AUF and stay in place."""
        for moves in (
                "u' R U R'",
                "Uw2 R U R'",
                "2U R U R'",
                "R U R' u",
                "3Uw R U R' 2-3Uw'",
        ):
            with self.subTest(moves=moves):
                provide = parse_moves(moves)

                result = remove_auf_moves(provide)

                self.assertEqual(result, provide)

    def test_remove_auf_moves_stops_at_layered_move(self) -> None:
        """Only the outer U moves before a wide U move count as AUF."""
        provide = parse_moves("U u' R U R'")
        expect = parse_moves("u' F U F'")

        result = remove_auf_moves(provide)

        self.assertEqual(result, expect)

    def test_remove_auf_moves_outer_layer_prefixed(self) -> None:
        """A U move with an explicit outer layer prefix is an AUF."""
        provide = parse_moves("1U R U R' U'")
        expect = parse_moves("R U R'")

        result = remove_auf_moves(provide)

        self.assertEqual(result, expect)

    def test_remove_auf_moves_empty(self) -> None:
        """Test remove auf moves empty."""
        provide = parse_moves('')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            provide,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

    def test_remove_auf_moves_all_auf(self) -> None:
        """Test remove auf moves when algorithm is entirely AUF moves."""
        provide = parse_moves("U U' U2")
        expect = parse_moves('')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

    def test_remove_auf_moves_pauses_between_non_auf(self) -> None:
        """Test pauses and AUF between non-AUF moves are not trimmed."""
        provide = parse_moves('F . U . B')
        expect = parse_moves('F . U . B')

        result = remove_auf_moves(provide)

        self.assertEqual(
            result,
            expect,
        )

        for m in result:
            self.assertTrue(isinstance(m, Move))

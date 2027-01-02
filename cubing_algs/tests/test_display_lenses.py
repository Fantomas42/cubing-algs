"""Tests for what the lenses tell of each move."""
import unittest

from cubing_algs.cases import get_collection
from cubing_algs.display.highlight import find_highlights
from cubing_algs.display.lenses import Lens
from cubing_algs.display.lenses import Role
from cubing_algs.display.lenses import mark_effect
from cubing_algs.display.lenses import mark_hands
from cubing_algs.display.lenses import mark_structure
from cubing_algs.parsing import parse_moves


class LensesTestCase(unittest.TestCase):
    """Tests for the marks of the lenses."""

    def test_effect(self) -> None:
        """The move closing a place counts with those leaving it open."""
        self.assertEqual(
            [mark.role for mark in mark_effect(parse_moves("U F U F' U"))],
            [
                Role.OPEN_1, Role.OPEN_3, Role.OPEN_3, Role.OPEN_3,
                Role.PLAIN,
            ],
        )

    def test_hands(self) -> None:
        """A regrip is on the move it is needed for."""
        self.assertEqual(
            [mark.role for mark in mark_hands(parse_moves("R U' . U2 D y L"))],
            [
                Role.RIGHT, Role.LEFT, Role.PAUSE, Role.EITHER,
                Role.LEFT_REGRIP, Role.EITHER_REGRIP, Role.LEFT,
            ],
        )

    def test_structure(self) -> None:
        """A conjugate is split down to its commutator."""
        for moves, expected in (
                ('R D', [Role.PLAIN] * 2),
                ("F R . U R' U' F' D", [
                    Role.SETUP, Role.PART_A, Role.PAUSE, Role.PART_B,
                    Role.PART_A_UNDONE, Role.PART_B_UNDONE,
                    Role.SETUP_UNDONE, Role.PLAIN,
                ]),
                ("F@1 R@2 F'@3", [
                    Role.SETUP, Role.ACTION, Role.SETUP_UNDONE,
                ]),
        ):
            with self.subTest(moves=moves):
                self.assertEqual(
                    [mark.role for mark in mark_structure(parse_moves(moves))],
                    expected,
                )

    def test_every_move_is_covered(self) -> None:
        """Each lens tells something of every move, in their order."""
        for name in ('OLL', 'PLL', 'LSE'):
            for case in get_collection(name).cases.values():
                algorithm = case.main_algorithm
                for lens in Lens:
                    with self.subTest(case=case.name, lens=lens):
                        self.assertEqual(
                            [
                                place
                                for found in find_highlights(algorithm, lens)
                                for place in range(found.start, found.end)
                            ],
                            list(range(len(algorithm))),
                        )

"""Tests for the slots an algorithm opens."""
import unittest

from cubing_algs.cases import get_collection
from cubing_algs.display.slot_map import PLACES
from cubing_algs.display.slot_map import compute_slot_map
from cubing_algs.display.slot_map import draw_slot_map
from cubing_algs.exceptions import NotSupportedCubeSizeError
from cubing_algs.parsing import parse_moves
from cubing_algs.vcube import VCube


class SlotMapTestCase(unittest.TestCase):
    """Tests for the places open after each move."""

    def check(self, moves: str, *expected: str) -> None:
        """Compare the places open before the moves, then after each."""
        with self.subTest(moves=moves):
            slot_map = compute_slot_map(parse_moves(moves))
            self.assertEqual(
                [' '.join(sorted(state)) for state in (
                    slot_map.before, *slot_map.steps,
                )],
                list(expected),
            )

    def test_places(self) -> None:
        """Each slot is two pieces of its faces, the cross four of D."""
        state = VCube().state
        for name, pieces in PLACES.items():
            with self.subTest(name=name):
                colors = [
                    {state[facelet] for facelet in piece} for piece in pieces
                ]
                if name == 'cross':
                    self.assertEqual(len(colors), 4)
                    self.assertTrue(all('D' in piece for piece in colors))
                else:
                    self.assertEqual(colors, [{'D', *name}, set(name)])

    def test_sexy_move(self) -> None:
        """The back slot is closed first, the front one stays open."""
        self.check(
            "R U R' U'",
            'FR', 'BR FR cross', 'BR FR cross', '', '',
        )
        self.check(
            "R U2 R' U' R U' R'",
            '', 'BR FR cross', 'BR FR cross', 'FR', 'FR', 'BR FR cross',
            'BR FR cross', '',
        )

    def test_last_layer(self) -> None:
        """What only turns U opens nothing."""
        self.check('U U2', '', '', '')

    def test_rotations(self) -> None:
        """The slots keep the name they have before the first move."""
        self.check("y R y'", 'BL BR cross', 'BL BR cross', '', '')
        slots = compute_slot_map(parse_moves("x R' U R' D2 R U' R' D2 R2"))
        self.assertFalse(slots.before)
        self.assertFalse(slots.steps[0])
        self.assertFalse(slots.steps[-1])

    def test_pauses_and_times(self) -> None:
        """A pause leaves everything as it is."""
        self.check(
            'R@1 . R2@2', 'BR FR cross', 'BR FR cross', 'BR FR cross', '',
        )

    def test_wide_moves(self) -> None:
        """A wide move opens the side it turns, undone by it or not."""
        self.check(
            "r U2 r'", 'FR cross', 'BR FR cross', 'BR FR cross', '',
        )
        # This V perm ends turned by its d'
        slots = compute_slot_map(
            parse_moves("R' U R' d' R' F' R2 U' R' U R' F R F"),
        )
        self.assertFalse(slots.before)
        self.assertFalse(slots.steps[-1])

    def test_cases_end_with_whole_layers(self) -> None:
        """Whatever the algorithm, and a last layer begins with them."""
        for name in ('OLL', 'PLL', 'F2L', 'CMLL'):
            for case in get_collection(name).cases.values():
                algorithm = case.main_algorithm
                if not len(algorithm):
                    continue
                with self.subTest(collection=name, case=case.name):
                    slots = compute_slot_map(algorithm)
                    self.assertFalse(slots.steps[-1])
                    if name in {'OLL', 'PLL'}:
                        self.assertFalse(slots.before)

    def test_cuts(self) -> None:
        """Only between two openings, where the second one begins."""
        for moves, cuts in (
                ("F R U R' U' F'", []),
                ("F R U R' U' F' U f R U R' U' f' U", [6]),
                ("F R U' R' U' R U R' F' R U R' U' R' F R F'", [9]),
                ('U', []),
                ('', []),
        ):
            with self.subTest(moves=moves):
                self.assertEqual(
                    compute_slot_map(parse_moves(moves)).cuts, cuts,
                )

    def test_bigger_cubes(self) -> None:
        """The slots are those of a 3x3x3."""
        algorithm = parse_moves('3Rw U')
        with self.assertRaises(NotSupportedCubeSizeError):
            compute_slot_map(algorithm)
        self.assertEqual(draw_slot_map(algorithm), [])


class DrawSlotMapTestCase(unittest.TestCase):
    """Tests for the drawing under the moves."""

    def test_draw(self) -> None:
        """The marks are under their move, the bar goes through."""
        self.assertEqual(
            draw_slot_map(parse_moves("F R U R' U' F' F R U R' U' F'")),
            [
                "       F R U R' U' F' │ F R U R' U' F'",
                'FR     ■ ■ ■ ■  ■     │ ■ ■ ■ ■  ■',
                'FL     ■ ■ ■ ■  ■     │ ■ ■ ■ ■  ■',
                'BR       ■ ■          │   ■ ■',
                'cross  ■ ■ ■ ■  ■     │ ■ ■ ■ ■  ■',
            ],
        )

    def test_nothing_to_draw(self) -> None:
        """Without a cross to begin with, or with nothing open."""
        for moves in ('', 'U', "M' U M' U2 M U M", "R U F' D2 L B R2 D"):
            with self.subTest(moves=moves):
                self.assertEqual(draw_slot_map(parse_moves(moves)), [])

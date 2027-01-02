"""Tests for the triggers named by the syntax highlighting."""
import unittest

from cubing_algs.display.vocabulary import find_triggers
from cubing_algs.display.vocabulary import trigger_forms
from cubing_algs.ergonomics import find_trigger_patterns
from cubing_algs.parsing import parse_moves
from cubing_algs.triggers import TRIGGER_PATTERNS


class FindTriggersTestCase(unittest.TestCase):
    """Tests for the way an algorithm is cut into triggers."""

    def check(self, *cases: tuple[str, list[tuple[str, int, int]]]) -> None:
        """Compare the name and the places of every trigger."""
        for moves, expected in cases:
            with self.subTest(moves=moves):
                self.assertEqual(
                    [
                        (found.name, found.start, found.end)
                        for found in find_triggers(parse_moves(moves))
                    ],
                    expected,
                )

    def test_catalogue_keeps_its_names(self) -> None:
        """Every form of the catalogue alone is its own trigger."""
        for pattern in TRIGGER_PATTERNS:
            for moves in (
                    pattern.moves,
                    *(variation.moves for variation in pattern.variations),
            ):
                self.check((moves, [(pattern.name, 0, len(moves.split()))]))

    def test_t_perm(self) -> None:
        """Its own trigger ends it, not the sexy move overlapping it."""
        self.check(("R U R' U' R' F R2 U' R' U' R U R' F'", [
            ('Sexy Move', 0, 4), ('T-Perm Trigger', 10, 14),
        ]))

    def test_other_faces(self) -> None:
        """A trigger is named on any face, a slot on the sides only."""
        self.check(
            ("F U F'", [('Slot Extract', 0, 3)]),
            ("R D R'", []),
            ("U R U'", []),
            ("R D R' D'", [('Sexy Move', 0, 4)]),
            ("R F R' F R F2 R'", [('Sune', 0, 7)]),
        )

    def test_turned_triggers_take_the_rest(self) -> None:
        """They do not break apart one of the catalogue."""
        self.check(
            # Not the two halves of Sunes found on the back face
            ("R' U R U R' U' R U'", [
                ('Slot Insert', 0, 3), ('Slot Extract', 4, 7),
            ]),
            ("U R U' R'", [('Slot Insert', 1, 4)]),
        )

    def test_never_begins_with_an_adjustment(self) -> None:
        """A U or a D before a slot is not in the trigger."""
        self.assertFalse(
            [form for form in trigger_forms() if form[0][0] in 'UD'],
        )

    def test_wide_slots(self) -> None:
        """In both notations."""
        self.check(
            ("r U' r'", [('Slot Wide', 0, 3)]),
            ("Lw' U2 Lw", [('Slot Wide', 0, 3)]),
            ("r U r' U'", [('Wide Sexy', 0, 4)]),
        )

    def test_m_u_chains(self) -> None:
        """They end on an M, however long they are."""
        self.check(
            ("M' U", []),
            ("M' U M", [('M-U Chain', 0, 3)]),
            ("U M2 U M U2 M' U M2 U", [('M-U Chain', 1, 8)]),
            ("M' U M' U' R U R'", [
                ('M-U Chain', 0, 3), ('Slot Extract', 4, 7),
            ]),
        )

    def test_pauses_and_times(self) -> None:
        """They are not in the way, and the pauses have no place."""
        self.check(("R@1 . U@2 R'@3 .", [('Slot Extract', 0, 3)]), ('', []))

    def test_ergonomics_are_apart(self) -> None:
        """The scores do not know the words of the highlighting."""
        for moves in ("r U r'", "M' U M", "R D R' D'"):
            with self.subTest(moves=moves):
                algorithm = parse_moves(moves)
                self.assertTrue(find_triggers(algorithm))
                self.assertEqual(find_trigger_patterns(algorithm), [])

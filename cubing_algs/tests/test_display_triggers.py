"""Tests for the colored triggers."""
import os
import unittest
from unittest import mock

from cubing_algs.display.triggers import RESET
from cubing_algs.display.triggers import SLOT_INK
from cubing_algs.display.triggers import TRIGGER_INKS
from cubing_algs.display.triggers import UNDERLINE
from cubing_algs.display.triggers import highlight_notation
from cubing_algs.display.triggers import trigger_legend
from cubing_algs.parsing import parse_moves
from cubing_algs.triggers import TRIGGER_PATTERNS

SEXY = TRIGGER_INKS['Sexy Move']
SLEDGE = TRIGGER_INKS['Sledgehammer']


class InksTestCase(unittest.TestCase):
    """Tests for the color of each trigger."""

    def test_every_trigger_has_its_ink(self) -> None:
        """A trigger added to the catalogue needs a color."""
        self.assertEqual(
            set(TRIGGER_INKS), {pattern.name for pattern in TRIGGER_PATTERNS},
        )

    def test_only_the_slots_share_one(self) -> None:
        """Two other triggers are never of the same color."""
        inks = [
            ink for name, ink in TRIGGER_INKS.items()
            if not name.startswith('Slot ')
        ]
        self.assertEqual(len(set(inks)), len(inks))
        self.assertNotIn(SLOT_INK, inks)


@mock.patch.dict(os.environ, {'COLORTERM': 'truecolor'}, clear=True)
class HighlightTestCase(unittest.TestCase):
    """Tests for the colored algorithms."""

    def test_highlight(self) -> None:
        """What is in no trigger keeps the color of the terminal."""
        for moves, expected in (
                ('', ''),
                ('D2', 'D2'),
                ("F R U R' U' F'", f"F { SEXY }R U R' U'{ RESET } F'"),
                ("R' F R F' D", f"{ SLEDGE }R' F R F'{ RESET } D"),
                ("D R U R'", f"D { SLOT_INK }R U R'{ RESET }"),
        ):
            with self.subTest(moves=moves):
                self.assertEqual(parse_moves(moves).highlight(), expected)

    def test_notation_is_kept(self) -> None:
        """Wide moves, pauses and times are written as they were."""
        wide = TRIGGER_INKS['Wide Sexy']
        for moves, expected in (
                ("r U r' U'", f"{ wide }r U r' U'{ RESET }"),
                ("Rw U Rw' U'", f"{ wide }Rw U Rw' U'{ RESET }"),
                (". R U . R' U' .", f". { SEXY }R U . R' U'{ RESET } ."),
                ("R@1 U@2 R'@3 U'", f"{ SEXY }R@1 U@2 R'@3 U'{ RESET }"),
        ):
            with self.subTest(moves=moves):
                self.assertEqual(parse_moves(moves).highlight(), expected)

    def test_same_triggers_in_a_row(self) -> None:
        """One slot trigger out of two is underlined when they touch."""
        slot = f"{ SLOT_INK }R U R'{ RESET }"
        under = f"{ SLOT_INK }{ UNDERLINE }L' U' L{ RESET }"

        self.assertEqual(
            parse_moves("R U R' L' U' L R U R'").highlight(),
            f'{ slot } { under } { slot }',
        )
        self.assertNotIn(
            UNDERLINE, parse_moves("R U R' D L' U' L").highlight(),
        )

    def test_notation(self) -> None:
        """No trigger goes over a bracket."""
        self.assertEqual(
            highlight_notation("[F: R U R' U'] D [R U, R' U']"),
            f"[F: { SEXY }R U R' U'{ RESET }] D [R U, R' U']",
        )

    def test_legend(self) -> None:
        """Each trigger is named once, in the order of the catalogue."""
        algorithms = [
            parse_moves(moves) for moves in ("R' F R F'", "R U R' U'", 'D')
        ]
        self.assertEqual(
            trigger_legend([*algorithms, *algorithms]),
            [
                f"Sexy Move     { SEXY }R U R' U'{ RESET }",
                f"Sledgehammer  { SLEDGE }R' F R F'{ RESET }",
            ],
        )
        self.assertEqual(trigger_legend(algorithms[2:]), [])


@mock.patch.dict(os.environ, {'TERM': 'dumb'}, clear=True)
class WithoutColorsTestCase(unittest.TestCase):
    """Tests in a terminal without colors."""

    def test_plain(self) -> None:
        """The text is the one of the algorithm, without a legend."""
        algorithm = parse_moves("R U R' . U'")
        self.assertEqual(algorithm.highlight(), str(algorithm))
        self.assertEqual(highlight_notation('[R, U]'), '[R, U]')
        self.assertEqual(trigger_legend([algorithm]), [])

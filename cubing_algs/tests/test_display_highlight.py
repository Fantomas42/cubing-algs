"""Tests for the syntax highlighting of the algorithms."""
import os
import re
import unittest
from unittest import mock

from cubing_algs.display.highlight import BRACKET_INKS
from cubing_algs.display.highlight import INDEXED_INKS
from cubing_algs.display.highlight import RESET
from cubing_algs.display.highlight import ROLE_INKS
from cubing_algs.display.highlight import SLOT_INK
from cubing_algs.display.highlight import TIME_INK
from cubing_algs.display.highlight import TRIGGER_INKS
from cubing_algs.display.highlight import UNDERLINE
from cubing_algs.display.highlight import find_highlights
from cubing_algs.display.highlight import highlight_notation
from cubing_algs.display.highlight import role_legend
from cubing_algs.display.highlight import trigger_legend
from cubing_algs.display.lenses import Lens
from cubing_algs.display.lenses import Role
from cubing_algs.display.vocabulary import TRIGGER_MOVES
from cubing_algs.parsing import parse_moves
from cubing_algs.vcube import VCube

SEXY = TRIGGER_INKS['Sexy Move']
SLEDGE = TRIGGER_INKS['Sledgehammer']
PAUSE = ROLE_INKS[Role.PAUSE]


class InksTestCase(unittest.TestCase):
    """Tests for the color of each trigger."""

    def test_every_trigger_has_its_ink(self) -> None:
        """A trigger added to the catalogue needs a color."""
        self.assertEqual(
            set(TRIGGER_INKS), set(TRIGGER_MOVES),
        )

    def test_only_the_slots_share_one(self) -> None:
        """Two other triggers are never of the same color."""
        inks = [
            ink for name, ink in TRIGGER_INKS.items()
            if not name.startswith('Slot ')
        ]
        self.assertEqual(len(set(inks)), len(inks))
        self.assertNotIn(SLOT_INK, inks)

    def test_every_role_has_its_ink(self) -> None:
        """A role added needs a color, the triggers having their own."""
        self.assertEqual(set(ROLE_INKS), set(Role) - {Role.TRIGGER})
        self.assertEqual(len(set(ROLE_INKS.values())), len(ROLE_INKS))


class FindHighlightsTestCase(unittest.TestCase):
    """Tests for the role of each move."""

    def check(self, *cases: tuple[str, list[tuple[str, str]]]) -> None:
        """Compare the moves and the label of every highlight."""
        for moves, expected in cases:
            with self.subTest(moves=moves):
                algorithm = parse_moves(moves)
                highlights = find_highlights(algorithm)
                self.assertEqual(
                    [
                        (str(algorithm[found.start:found.end]), found.label)
                        for found in highlights
                    ],
                    expected,
                )

    def test_kind_of_the_move(self) -> None:
        """A move alone is told by its kind, in both notations."""
        self.check(
            ('', []),
            ('R D', [('R D', '')]),
            ('r Rw 3Rw', [('r Rw 3Rw', 'Wide move')]),
            ('M E2 2R 2-3Rw', [('M E2 2R 2-3Rw', 'Slice move')]),
            ("R x y' z2 D", [
                ('R', ''), ('x', 'Rotation x'), ("y'", 'Rotation y'),
                ('z2', 'Rotation z'), ('D', ''),
            ]),
            ('R . D', [('R', ''), ('.', 'Pause'), ('D', '')]),
        )

    def test_aufs(self) -> None:
        """Only the outer U at both ends are, and not those of a trigger."""
        self.check(
            ("U R U R' U' U2", [
                ('U', 'Pre-AUF'), ("R U R'", 'Sexy Move'),
                ("U' U2", 'Merging moves'),
            ]),
            ("U2 R U R' U'", [('U2', 'Pre-AUF'), ("R U R' U'", 'Sexy Move')]),
            ("R D U'", [('R D', ''), ("U'", 'Post-AUF')]),
            ('R U D', [('R U D', '')]),
            ('u R Uw', [('u', 'Wide move'), ('R', ''), ('Uw', 'Wide move')]),
            ('U . U R', [
                ('U', 'Pre-AUF'), ('.', 'Pause'), ('U', 'Pre-AUF'), ('R', ''),
            ]),
        )

    def test_aufs_through_rotations(self) -> None:
        """A rotation changes the name of the U layer."""
        self.check(
            ('y U R', [
                ('y', 'Rotation y'), ('U', 'Pre-AUF'), ('R', ''),
            ]),
            ('x U R', [('x', 'Rotation x'), ('U R', '')]),
        )
        # Where the rotations take the U face, as the cube itself tells
        for rotation in ('x', "x'", 'x2', 'y', "y'", 'y2', 'z', "z'", 'z2'):
            cube = VCube()
            cube.rotate(rotation)
            after = 'URFDLB'[cube.state[4::9].index('U')]
            before = cube.state[4]
            for moves, place, role in (
                    (f'{ rotation } { after }2 M', 1, Role.PRE_AUF),
                    (f'M { before }2 { rotation }', 1, Role.POST_AUF),
            ):
                with self.subTest(moves=moves):
                    found = find_highlights(parse_moves(moves))[place]
                    self.assertEqual(found.role, role)

    def test_without_aufs(self) -> None:
        """Each end can be left out."""
        algorithm = parse_moves('U R U')
        self.assertEqual(
            [found.role for found in find_highlights(
                algorithm, pre_auf=False,
            )],
            [Role.PLAIN, Role.POST_AUF],
        )
        self.assertEqual(
            [found.role for found in find_highlights(
                algorithm, post_auf=False,
            )],
            [Role.PRE_AUF, Role.PLAIN],
        )

    def test_merging_moves(self) -> None:
        """They are told even between two triggers, not when recorded."""
        self.check(
            ("R U R' R U' R'", [
                ('R U', 'Slot Extract'), ("R' R", 'Merging moves'),
                ("U' R'", 'Slot Insert'),
            ]),
            ('D F F2 F D', [
                ('D', ''), ('F F2 F', 'Merging moves'), ('D', ''),
            ]),
            ("D y y' D", [
                ('D', ''), ("y y'", 'Merging moves'), ('D', ''),
            ]),
            ('R L R . R r 2R', [
                ('R L R', ''), ('.', 'Pause'), ('R', ''),
                ('r', 'Wide move'), ('2R', 'Slice move'),
            ]),
            ('R@1 R@2', [('R@1 R@2', '')]),
        )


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
                (". R U . R' U' .", (
                    f"{ PAUSE }.{ RESET } { SEXY }R U . R' U'{ RESET } "
                    f'{ PAUSE }.{ RESET }'
                )),
                ("R@1 U@2 R'@3 U'", (
                    f'{ SEXY }R{ RESET }{ TIME_INK }@1{ RESET } '
                    f'{ SEXY }U{ RESET }{ TIME_INK }@2{ RESET } '
                    f"{ SEXY }R'{ RESET }{ TIME_INK }@3{ RESET } "
                    f"{ SEXY }U'{ RESET }"
                )),
                ('D@1', f'D{ TIME_INK }@1{ RESET }'),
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
        """No trigger goes over a bracket, which is colored by depth."""
        opened, colon, comma, closed = (
            f'{ BRACKET_INKS[0] }{ text }{ RESET }' for text in '[:,]'
        )
        self.assertEqual(
            highlight_notation("[F: R U R' U'] D [R U, R' U']"),
            f"{ opened }F{ colon } { SEXY }R U R' U'{ RESET }{ closed } D "
            f"{ opened }R U{ comma } R' U'{ closed }",
        )

    def test_depth_of_the_notation(self) -> None:
        """A separator has the color of its brackets, the fifth the first."""
        inks = re.findall(
            r'(\x1b\[[\d;]+m)[\[\],:]',
            highlight_notation('[D: [D: [D: [D: [D, F]]]]]'),
        )
        down = [ink for ink in BRACKET_INKS for _ in range(2)]
        self.assertEqual(
            inks,
            [*down, *[BRACKET_INKS[0]] * 3, *reversed(BRACKET_INKS)],
        )

    def test_aufs_of_the_notation(self) -> None:
        """A U in the brackets, or next to them, adjusts nothing."""
        pre, post = ROLE_INKS[Role.PRE_AUF], ROLE_INKS[Role.POST_AUF]
        for notation, aufs in (
                ('[R, U]', []),
                ('U [R, U] U2', [f'{ pre }U', f'{ post }U2']),
                ('D U [R, U] U2 D', []),
                ('[R, D] U [R, D]', []),
                ('U R U', [f'{ pre }U', f'{ post }U']),
        ):
            with self.subTest(notation=notation):
                found = re.findall(
                    r'(\x1b\[4;[\d;]+m[^\x1b]+)', highlight_notation(notation),
                )
                self.assertEqual(found, aufs)

    def test_scramble(self) -> None:
        """Without AUFs, the U of both ends are plain."""
        self.assertEqual(parse_moves('U R U').highlight(aufs=False), 'U R U')

    def test_inks_of_256_colors(self) -> None:
        """The rotations have other inks when the terminal has not theirs."""
        algorithm = parse_moves('x R')
        self.assertEqual(
            algorithm.highlight(),
            f'{ ROLE_INKS[Role.ROTATION_X] }x{ RESET } R',
        )
        with mock.patch.dict(
                os.environ, {'TERM': 'xterm-256color'}, clear=True,
        ):
            self.assertEqual(
                algorithm.highlight(),
                f'{ INDEXED_INKS[Role.ROTATION_X] }x{ RESET } R',
            )

    def test_effect(self) -> None:
        """A bar is where the first two layers are whole again."""
        three, four = ROLE_INKS[Role.OPEN_3], ROLE_INKS[Role.OPEN_4]
        half = (
            f"{ three }F{ RESET } { four }R U R'{ RESET } "
            f"{ three }U' F'{ RESET }"
        )
        self.assertEqual(
            parse_moves("F R U R' U' F' F R U R' U' F'").highlight('effect'),
            f'{ half } { TIME_INK }│{ RESET } { half }',
        )

    def test_regrip_is_underlined(self) -> None:
        """The hand keeps its color."""
        self.assertEqual(
            parse_moves('R L').highlight('hands'),
            f'{ ROLE_INKS[Role.RIGHT] }R{ RESET } '
            f'{ ROLE_INKS[Role.LEFT_REGRIP] }L{ RESET }',
        )

    def test_unknown_lens(self) -> None:
        """Only what a lens is for can be asked."""
        with self.assertRaises(ValueError):
            parse_moves('R').highlight('taste')

    def test_lenses_change_no_move(self) -> None:
        """But for the bars, the text is the one of the algorithm."""
        algorithm = parse_moves("F R@1 U . R' U' F' y f R U R' U' f'")
        for lens in Lens:
            with self.subTest(lens=lens):
                text = re.sub(
                    r'\x1b\[[\d;]+m', '', algorithm.highlight(lens),
                )
                self.assertEqual(text.replace('│ ', ''), str(algorithm))

    def test_legend_of_a_lens(self) -> None:
        """It names what the lens tells."""
        self.assertEqual(
            role_legend(parse_moves("F R F'"), 'structure', color=False),
            ['Setup         F', 'Action        R', "Setup undone  F'"],
        )

    def test_role_legend(self) -> None:
        """Each role is named once, with its first moves."""
        algorithm = parse_moves("U r D l R U R' U'")
        pre, wide = ROLE_INKS[Role.PRE_AUF], ROLE_INKS[Role.WIDE]
        self.assertEqual(
            role_legend(algorithm),
            [
                f'Pre-AUF    { pre }U{ RESET }',
                f'Wide move  { wide }r{ RESET }',
                f"Sexy Move  { SEXY }R U R' U'{ RESET }",
            ],
        )
        self.assertEqual(
            role_legend(algorithm, color=False),
            ['Pre-AUF    U', 'Wide move  r', "Sexy Move  R U R' U'"],
        )
        self.assertEqual(role_legend(parse_moves('R D')), [])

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
        self.assertEqual(
            role_legend(algorithm), ["Sexy Move  R U R' . U'"],
        )

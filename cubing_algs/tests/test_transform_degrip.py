"""Tests for degrip transformation functions."""
# ruff: file-ignore[multiple-spaces-after-comma, line-too-long]
import random
import unittest
from collections.abc import Callable
from functools import partial
from unittest.mock import patch

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import INNER_MOVES
from cubing_algs.constants import ROTATIONS
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.counting import LINEAR_GROWTH
from cubing_algs.tests.counting import ReadCounter
from cubing_algs.transform.degrip import DEGRIP_FULL
from cubing_algs.transform.degrip import DEGRIP_X
from cubing_algs.transform.degrip import DEGRIP_Y
from cubing_algs.transform.degrip import DEGRIP_Z
from cubing_algs.transform.degrip import degrip
from cubing_algs.transform.degrip import degrip_full_moves
from cubing_algs.transform.degrip import degrip_moves
from cubing_algs.transform.degrip import degrip_x_moves
from cubing_algs.transform.degrip import degrip_y_moves
from cubing_algs.transform.degrip import degrip_z_moves
from cubing_algs.transform.degrip import grip_table
from cubing_algs.transform.degrip import has_grip
from cubing_algs.transform.offset import PARSED_OFFSET_TABLES
from cubing_algs.transform.offset import compose_offset_tables
from cubing_algs.transform.offset import offset_moves
from cubing_algs.transform.offset import rotate_move
from cubing_algs.transform.rotation import remove_ending_rotations
from cubing_algs.transform.size import compress_moves
from cubing_algs.vcube import VCube


def count_moves_read(grips: int) -> int:
    """
    Count the moves read while thousands of grips are absorbed.

    Args:
        grips: The number of times a sequence of two grips is repeated.

    Returns:
        The moves rotated, and those whose name is read.

    Raises:
        AssertionError: If a grip is left before a turn.

    """
    provide = parse_moves(f'(x y R){ grips }')
    counter = ReadCounter()
    counted_rotation = counter.counted(rotate_move, lambda _move, _table: 1)
    untimed = vars(Move)['untimed'].func

    with (
            patch('cubing_algs.transform.degrip.rotate_move', counted_rotation),
            patch('cubing_algs.transform.offset.rotate_move', counted_rotation),
            patch.object(
                Move, 'untimed',
                property(counter.counted(untimed, lambda _move: 1)),
            ),
    ):
        degripped = degrip_full_moves(provide)

    rotations = [move.is_rotation_move for move in degripped]
    if rotations != [False] * grips + [True] * grips * 2:
        msg = f'Degripped to { degripped[:20] }'
        raise AssertionError(msg)

    return counter.read


def reference_degrip(
        old_moves: Algorithm,
        config: dict[str, Callable[[Algorithm], Algorithm]],
) -> Algorithm:
    """
    Degrip one grip per pass, as degrip did before its single walk.

    Kept as the oracle of the single walk: quadratic in the number of
    grips, it rewrites the rest of the algorithm at each grip.

    Returns:
        The algorithm with its grips absorbed.

    """
    result = old_moves

    while True:
        _gripped, prefix, suffix, gripper = has_grip(result, config)

        if not suffix:
            return result

        degripped = Algorithm([*config[gripper](suffix), Move(gripper)])

        if not has_grip(degripped, config)[0]:
            return Algorithm(prefix + degripped)

        result = prefix + degripped


class TransformDegripTestCase(unittest.TestCase):
    """Tests for degrip transformations that remove cube rotations."""

    maxDiff = None

    def check_basic_grip_degrip(self, provide: Move, expect: Move, dimension: str,
                                function: Callable[[Algorithm], Algorithm],
                                *, invert: bool) -> None:
        """Check basic grip/degrip transformation."""
        if invert:
            provide_algo = parse_moves(f"{ dimension }'{ provide }{ dimension }")
        else:
            provide_algo = parse_moves(f"{ dimension }{ provide }{ dimension }'")

        expect_algo = parse_moves(str(expect))

        with self.subTest(provide=provide, expect=expect):
            degripped = remove_ending_rotations(
                function(provide_algo),
            )

            self.assertEqual(
                degripped,
                remove_ending_rotations(
                    expect_algo,
                ),
            )

            cube_provided = VCube()
            cube_provided.rotate(provide_algo)
            cube_expected = VCube()
            cube_expected.rotate(expect_algo)

            self.assertEqual(
                cube_provided.state,
                cube_expected.state,
            )

    def check_degrip(self, provide: str, expect: str,
                     function: Callable[[Algorithm], Algorithm],
                     name: str) -> None:
        """Check degrip transformation produces expected result."""
        provide_algo = parse_moves(provide)
        expect_algo = parse_moves(expect)

        with self.subTest(name=name, provide=provide, expect=expect):

            degripped = compress_moves(
                remove_ending_rotations(
                    function(provide_algo),
                ),
            )

            self.assertEqual(
                degripped,
                compress_moves(
                    remove_ending_rotations(
                        expect_algo,
                    ),
                ),
            )
            for m in degripped:
                self.assertTrue(isinstance(m, Move))

            cube_provided = VCube()
            cube_provided.rotate(provide_algo)
            cube_expected = VCube()
            cube_expected.rotate(expect_algo)

            self.assertEqual(
                cube_provided.state,
                cube_expected.state,
            )

    def test_basic_x_grip_degrip(self) -> None:
        """Test basic x grip degrip."""
        for raw_move, raw_expected in zip(
                ('R', 'F', 'U', 'L', 'B', 'D', 'M', 'S', 'E', 'x', 'y', 'z'),
                ('R', 'D', 'F', 'L', 'U', 'B', 'M', 'E', "S'", 'x', 'z', "y'"),
                strict=True,
        ):
            move = Move(raw_move)
            expected = Move(raw_expected)

            self.check_basic_grip_degrip(
                move, expected,
                'x', degrip_x_moves,
                invert=False,
            )
            self.check_basic_grip_degrip(
                move.inverted, expected.inverted,
                'x', degrip_x_moves,
                invert=False,
            )

            if move not in ROTATIONS + INNER_MOVES:
                self.check_basic_grip_degrip(
                    move.lower(), expected.lower(),
                    'x', degrip_x_moves,
                    invert=False,
                )

        for raw_move, raw_expected in zip(
                ('R', 'F', 'U', 'L', 'B', 'D', 'M', 'S', 'E', 'x', 'y', 'z'),
                ('R', 'U', 'B', 'L', 'D', 'F', 'M', "E'", 'S', 'x', "z'", 'y'),
                strict=True,
        ):
            move = Move(raw_move)
            expected = Move(raw_expected)

            self.check_basic_grip_degrip(
                move, expected,
                'x', degrip_x_moves,
                invert=True,
            )
            self.check_basic_grip_degrip(
                move.inverted, expected.inverted,
                'x', degrip_x_moves,
                invert=True,
            )

            if move not in ROTATIONS + INNER_MOVES:
                self.check_basic_grip_degrip(
                    move.lower(), expected.lower(),
                    'x', degrip_x_moves,
                    invert=True,
                )

    def test_basic_y_grip_degrip(self) -> None:
        """Test basic y grip degrip."""
        for raw_move, raw_expected in zip(
                ('R', 'F', 'U', 'L', 'B', 'D', 'M', 'S', 'E', 'x', 'y', 'z'),
                ('B', 'R', 'U', 'F', 'L', 'D', 'S', "M'", 'E', "z'", 'y', 'x'),
                strict=True,
        ):
            move = Move(raw_move)
            expected = Move(raw_expected)

            self.check_basic_grip_degrip(
                move, expected,
                'y', degrip_y_moves,
                invert=False,
            )
            self.check_basic_grip_degrip(
                move.inverted, expected.inverted,
                'y', degrip_y_moves,
                invert=False,
            )
            if move not in ROTATIONS + INNER_MOVES:
                self.check_basic_grip_degrip(
                    move.lower(), expected.lower(),
                    'y', degrip_y_moves,
                    invert=False,
                )

        for raw_move, raw_expected in zip(
                ('R', 'F', 'U', 'L', 'B', 'D', 'M', 'S', 'E', 'x', 'y', 'z'),
                ('F', 'L', 'U', 'B', 'R', 'D', "S'", 'M', 'E', 'z', 'y', "x'"),
                strict=True,
        ):
            move = Move(raw_move)
            expected = Move(raw_expected)

            self.check_basic_grip_degrip(
                move, expected,
                'y', degrip_y_moves,
                invert=True,
            )
            self.check_basic_grip_degrip(
                move.inverted, expected.inverted,
                'y', degrip_y_moves,
                invert=True,
            )
            if move not in ROTATIONS + INNER_MOVES:
                self.check_basic_grip_degrip(
                    move.lower(), expected.lower(),
                    'y', degrip_y_moves,
                    invert=True,
                )

    def test_basic_z_grip_degrip(self) -> None:
        """Test basic z grip degrip."""
        for raw_move, raw_expected in zip(
                ('R', 'F', 'U', 'L', 'B', 'D', 'M', 'S', 'E', 'x', 'y', 'z'),
                ('U', 'F', 'L', 'D', 'B', 'R', 'E', 'S', "M'", 'y', "x'", 'z'),
                strict=True,
        ):
            move = Move(raw_move)
            expected = Move(raw_expected)

            self.check_basic_grip_degrip(
                move, expected,
                'z', degrip_z_moves,
                invert=False,
            )
            self.check_basic_grip_degrip(
                move.inverted, expected.inverted,
                'z', degrip_z_moves,
                invert=False,
            )
            if move not in ROTATIONS + INNER_MOVES:
                self.check_basic_grip_degrip(
                    move.lower(), expected.lower(),
                    'z', degrip_z_moves,
                    invert=False,
                )

        for raw_move, raw_expected in zip(
                ('R', 'F', 'U', 'L', 'B', 'D', 'M', 'S', 'E', 'x', 'y', 'z'),
                ('D', 'F', 'R', 'U', 'B', 'L', "E'", 'S', 'M', "y'", 'x', 'z'),
                strict=True,
        ):
            move = Move(raw_move)
            expected = Move(raw_expected)

            self.check_basic_grip_degrip(
                move, expected,
                'z', degrip_z_moves,
                invert=True,
            )
            self.check_basic_grip_degrip(
                move.inverted, expected.inverted,
                'z', degrip_z_moves,
                invert=True,
            )
            if move not in ROTATIONS + INNER_MOVES:
                self.check_basic_grip_degrip(
                    move.lower(), expected.lower(),
                    'z', degrip_z_moves,
                    invert=True,
                )

    def test_start_degrip_x(self) -> None:
        """Test start degrip x."""
        basic_moves = 'RF'
        provide = 'x' + basic_moves
        expect = 'RDx'

        self.check_degrip(
            provide, expect,
            degrip_x_moves,
            'Start Degrip X',
        )

    def test_end_degrip_x(self) -> None:
        """Test end degrip x."""
        basic_moves = 'RF'
        provide = basic_moves + 'x'
        expect = 'RFx'

        self.check_degrip(
            provide, expect,
            degrip_x_moves,
            'End Degrip X',
        )

    def test_middle_degrip_x(self) -> None:
        """Test middle degrip x."""
        provide = 'R' + 'x' + 'F'
        expect = 'RDx'

        self.check_degrip(
            provide, expect,
            degrip_x_moves,
            'Middle Degrip X',
        )

    def test_degrip_x(self) -> None:
        """Test degrip x."""
        base_algo = "RUR'U'"

        for prefix, suffix, expect, name in [
                ('', '',               "RUR'U'",             'No Degrip'),
                ('x', '',              "RFR'F'x",            'Start'),
                ('', "x'",             "RUR'U'x'",           'End'),
                ('x', "x'",            "RFR'F'",             'Start/End'),
                ("x'", 'x',            "RBR'B'",             'Start/End/Revert'),
                ('Rx', '',             "R2FR'F'x",           'Prefix'),
                ('RUFLDBx', '',        "RUFLDBRFR'F'x",      'Prefix Bis'),
                ("RUFLDBx'", '',       "RUFLDBRBR'B'x'",     'Prefix Bis Inverted'),
                ('', "x'R",            "RUR'U'Rx'",          'Suffix'),
                ('', "x'RUFLDB",       "RUR'U'RBULFDx'",     'Suffix Bis'),
                ('', 'xRUFLDB',        "RUR'U'RFDLBUx",      'Suffix Bis Inverted'),
                ('Fx', "x'F'",         "FRFR'F2",            'Enclosed'),
                ('FRUx', "x'F'R'U'",   "FRURFR'F2R'U'",      'Enclosed Bis'),
                ("FRUx'", "xF'R'U'",   "FRURBR'B'F'R'U'",    'Enclosed Bis Inverted'),
                ("FRUx'", "x'F'R'U'",  "FRURBR'B2R'D'x2",    'Enclosed Bis Double'),
                ('Rx', "x'FRUxFRU",    'R2FUDRFx',           'Triple'),
                ("Rx'", "x'FRUx'FRU",  'R2BD2RFx',           'Triple Bis'),
        ]:
            algo = f'{ prefix }{ base_algo }{ suffix }'
            self.check_degrip(
                algo,
                expect,
                degrip_x_moves,
                name,
            )

    def test_degrip_y(self) -> None:
        """Test degrip y."""
        base_algo = "RUR'U'"

        for prefix, suffix, expect, name in [
                ('', '',               "RUR'U'",             'No Degrip'),
                ('y', '',              "BUB'U'y",            'Start'),
                ('', "y'",             "RUR'U'y'",           'End'),
                ('y', "y'",            "BUB'U'",             'Start/End'),
                ("y'", 'y',            "FUF'U'",             'Start/End/Revert'),
                ('Ry', '',             "RBUB'U'y",           'Prefix'),
                ('RUFLDBy', '',        "RUFLDB2UB'U'y",      'Prefix Bis'),
                ("RUFLDBy'", '',       "RUFLDBFUF'U'y'",     'Prefix Bis Inverted'),
                ('', "y'R",            "RUR'U'Fy'",          'Suffix'),
                ('', "y'RUFLDB",       "RUR'U'FULBDRy'",     'Suffix Bis'),
                ('', 'yRUFLDB',        "RUR'U'BURFDLy",      'Suffix Bis Inverted'),
                ('Fy', "y'F'",         "FBUB'U'F'",          'Enclosed'),
                ('FRUy', "y'F'R'U'",   "FRUBUB'U'F'R'U'",    'Enclosed Bis'),
                ("FRUy'", "yF'R'U'",   "FRUFUF'U'F'R'U'",    'Enclosed Bis Inverted'),
                ("FRUy'", "y'F'R'U'",  "FRUFUF'U'B'L'U'y2",  'Enclosed Bis Double'),
                ('Ry', "y'FRUyFRU",    "RBUB'U'FRURBUy",     'Triple'),
        ]:
            algo = f'{ prefix }{ base_algo }{ suffix }'
            self.check_degrip(
                algo,
                expect,
                degrip_y_moves,
                name,
            )

    def test_degrip_z(self) -> None:
        """Test degrip z."""
        base_algo = "RUR'U'"

        for prefix, suffix, expect, name in [
                ('', '',               "RUR'U'",             'No Degrip'),
                ('z', '',              "ULU'L'z",            'Start'),
                ('', "z'",             "RUR'U'z'",           'End'),
                ('z', "z'",            "ULU'L'",             'Start/End'),
                ("z'", 'z',            "DRD'R'",             'Start/End/Revert'),
                ('Rz', '',             "RULU'L'z",           'Prefix'),
                ('RUFLDBz', '',        "RUFLDBULU'L'z",      'Prefix Bis'),
                ("RUFLDBz'", '',       "RUFLDBDRD'R'z'",     'Prefix Bis Inverted'),
                ('', "z'R",            "RUR'U'Dz'",          'Suffix'),
                ('', "z'RUFLDB",       "RUR'U'DRFULBz'",     'Suffix Bis'),
                ('', 'zRUFLDB',        "RUR'LFDRBz",         'Suffix Bis Inverted'),
                ('Fz', "z'F'",         "FULU'L'F'",          'Enclosed'),
                ('FRUz', "z'F'R'U'",   "FRU2LU'L'F'R'U'",    'Enclosed Bis'),
                ("FRUz'", "zF'R'U'",   "FRUDRD'R'F'R'U'",    'Enclosed Bis Inverted'),
                ("FRUz'", "z'F'R'U'",  "FRUDRD'R'F'L'D'z2",  'Enclosed Bis Double'),
                ('Rz', "z'FRUzFRU",    "RULU'L'FRUFULz",     'Triple'),
        ]:
            algo = f'{ prefix }{ base_algo }{ suffix }'
            self.check_degrip(
                algo,
                expect,
                degrip_z_moves,
                name,
            )

    # ruff: disable[unnecessary-str-join]
    def test_multi_degrip_full_moves(self) -> None:
        """Test multi degrip full moves."""
        self.check_degrip(
            ''.join(['y2', 'z2', 'M2', "D'", 'M2', 'D2', 'M2', "D'", 'M2', 'z2']),
            ''.join(['M2', "U'", 'M2', 'U2', 'M2', "U'", 'M2', 'z2', 'y2', 'z2']),
            degrip_full_moves,
            'Multi move degrip OK',
        )

        self.check_degrip(
            ''.join(['z2', 'y2', 'z2', 'M2', "U'", 'M2', 'U2', 'M2', "U'", 'M2']),
            ''.join(['M2', "U'", 'M2', 'U2', 'M2', "U'", 'M2', 'z2', 'y2', 'z2']),
            degrip_full_moves,
            'Multi move degrip KO',
        )
    # ruff: enable[unnecessary-str-join]

    def test_degrip_full_moves(self) -> None:
        """Test degrip full moves."""
        for provide, expect, name in [
                ("RUR'U'", "RUR'U'", 'No Degrip'),
                ("R2U'R'URU'x'U'z'U'RU'R'U'rB", "R2U'R'URU'B'R'FR'F'R'fDz'y'", 'Complex 1'),
                ("x'U'R'UL'U'R2U'R'U2r", "B'R'BL'B'R2B'R'B2rx'", 'Complex 2'),
        ]:
            self.check_degrip(
                provide,
                expect,
                degrip_full_moves,
                name,
            )

    def test_degrip_full_moves_commutatives(self) -> None:
        """Test degrip full moves commutatives."""
        for provide, expect, name in [
                ("y RUR'U'", "BUB'U' y", 'Com 1'),
                ("y' z RUR'U'", "UBU'B' y' z", 'Com 2'),
        ]:
            self.check_degrip(
                provide,
                expect,
                degrip_full_moves,
                name,
            )

    def test_degrip_big_moves(self) -> None:
        """Test degrip big moves."""
        provide = parse_moves('z2 3R')
        expect = parse_moves('3L')

        self.assertEqual(
            remove_ending_rotations(
                degrip_full_moves(provide),
            ),
            expect,
        )

        provide = parse_moves("z2 3R'")
        expect = parse_moves("3L'")

        self.assertEqual(
            remove_ending_rotations(
                degrip_full_moves(provide),
            ),
            expect,
        )

        provide = parse_moves('z2 3R2')
        expect = parse_moves('3L2')

        self.assertEqual(
            remove_ending_rotations(
                degrip_full_moves(provide),
            ),
            expect,
        )

    def test_degrip_big_moves_timed(self) -> None:
        """Test degrip big moves timed."""
        provide = parse_moves('z2@100 3R@200')
        expect = parse_moves('3L@200')

        self.assertEqual(
            remove_ending_rotations(
                degrip_full_moves(provide),
            ),
            expect,
        )

        provide = parse_moves("z2@100 3R'@200")
        expect = parse_moves("3L'@200")

        self.assertEqual(
            remove_ending_rotations(
                degrip_full_moves(provide),
            ),
            expect,
        )

        provide = parse_moves('z2@100 3R2@200')
        expect = parse_moves('3L2@200')

        self.assertEqual(
            remove_ending_rotations(
                degrip_full_moves(provide),
            ),
            expect,
        )

    def test_degrip_big_moves_timed_paused(self) -> None:
        """Test degrip big moves timed paused."""
        provide = parse_moves('z2@100 .@150 3R@200')
        expect = parse_moves('.@150 3L@200')

        self.assertEqual(
            remove_ending_rotations(
                degrip_full_moves(provide),
            ),
            expect,
        )

    def test_degrip_direct_big_moves_timed_paused(self) -> None:
        """Test degrip_moves."""
        provide = parse_moves('z2@100 .@150 3R@200')
        expect = parse_moves('.@150 3L@200')

        self.assertEqual(
            degrip_moves(provide),
            expect,
        )


class DegripSingleWalkTestCase(unittest.TestCase):
    """Tests for the single walk of degrip against one grip per pass."""

    def assert_same_moves(self, provide: Algorithm,
                          config: dict[str, Callable[[Algorithm], Algorithm]],
                          ) -> None:
        """Check degrip gives the reference result, move by move."""
        with self.subTest(provide=str(provide), config=sorted(config)):
            self.assertEqual(
                [str(move) for move in degrip(provide, config)],
                [str(move) for move in reference_degrip(provide, config)],
            )

    def test_degrip_matches_reference(self) -> None:
        """Test the single walk against one grip per pass, move by move."""
        cases = [
            "y2 z2 M2 D' M2 D2 M2 D' M2 z2",
            "z2 y2 z2 M2 U' M2 U2 M2 U' M2",
            "R2 U' R' U R U' x' U' z' U' R U' R' U' r B",
            "x' U' R' U L' U' R2 U' R' U2 r",
            "y' z R U R' U'",
            'x R U x F D',
            'z2@100 .@150 3R@200',
            'x y z',
            'R x',
            '',
        ]
        bases = (
            'R', 'U', 'F', 'L', 'D', 'B', 'r', 'u', 'Rw', 'Fw', '3Rw', '2L',
            'M', 'E', 'S', 'x', 'y', 'z', 'x', 'y', 'z', 'x', 'y', 'z', '.',
        )
        moves = [
            base if base == '.' else base + turn
            for base in bases
            for turn in ('', "'", '2')
        ]
        # ruff: ignore[suspicious-non-cryptographic-random-usage]
        generator = random.Random(10)
        cases.extend(
            ' '.join(generator.choices(moves, k=generator.randint(1, 24)))
            for _ in range(300)
        )

        for config in (DEGRIP_X, DEGRIP_Y, DEGRIP_Z, DEGRIP_FULL):
            for moves_str in cases:
                self.assert_same_moves(parse_moves(moves_str), config)

    def test_degrip_custom_config_matches_reference(self) -> None:
        """Test a config of its own grip functions against the reference."""
        config: dict[str, Callable[[Algorithm], Algorithm]] = {
            'y': partial(offset_moves, rotation='y', count=3),
            'z2': partial(offset_moves, rotation="z'", count=2),
        }

        for moves_str in ("y R U z2 F y' D", 'R y U y z2 L z2 B', 'y z2'):
            self.assert_same_moves(parse_moves(moves_str), config)

    def test_grip_table(self) -> None:
        """Test the table read back from a grip function."""
        x_table = PARSED_OFFSET_TABLES['x']

        self.assertEqual(grip_table(DEGRIP_X['x']), x_table)
        self.assertEqual(
            grip_table(DEGRIP_X['x2']),
            compose_offset_tables(x_table, x_table),
        )
        self.assertEqual(
            grip_table(DEGRIP_Y["y'"]), PARSED_OFFSET_TABLES["y'"],
        )

    def test_degrip_many_grips_in_linear_time(self) -> None:
        """Test thousands of grips are absorbed without rescanning."""
        # Both within MAX_EXPANDED_MOVES
        short, long = (count_moves_read(grips) for grips in (1600, 3200))

        self.assertGreater(short, 0)
        self.assertLess(long / short, LINEAR_GROWTH)

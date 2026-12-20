"""Tests for solver functions."""
import math
import unittest
from functools import partial
from unittest.mock import patch

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import SOLVED_CO
from cubing_algs.constants import SOLVED_CP
from cubing_algs.constants import SOLVED_EO
from cubing_algs.constants import SOLVED_EP
from cubing_algs.exceptions import CornerTwistError
from cubing_algs.exceptions import EdgeFlipError
from cubing_algs.exceptions import FaceletsColorCountError
from cubing_algs.exceptions import FaceletsOrientationError
from cubing_algs.exceptions import InvalidFaceletsSolveError
from cubing_algs.exceptions import MissingCornerError
from cubing_algs.exceptions import MissingEdgeError
from cubing_algs.exceptions import PermutationParityError
from cubing_algs.exceptions import SolutionNotFoundError
from cubing_algs.extensions import twophase
from cubing_algs.extensions.rotate import rotate_moves
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.solver import DEFAULT_MAX_LENGTH
from cubing_algs.solver import MAX_LENGTH
from cubing_algs.solver import cubies_to_cubies_algorithm
from cubing_algs.solver import facelets_to_facelets_algorithm
from cubing_algs.solver import facelets_to_facelets_partial
from cubing_algs.solver import facelets_to_facelets_phases
from cubing_algs.vcube import VCube

SCRAMBLE = "D2 R' D' F2 B D R2 D2 R' F2 D' F2 U' B2 L2 U2 D R2 U"

SUPERFLIP = "U R2 F B R B2 R U2 L B2 R U' D' R2 F R' L B2 U2 F2"


def swap(facelets: str, first: int, second: int) -> str:
    """
    Exchange two facelets of a cube.

    Returns:
        The facelets with the two positions exchanged.

    """
    letters = list(facelets)
    letters[first], letters[second] = letters[second], letters[first]
    return ''.join(letters)


class FaceletsToFaceletsAlgorithmTestCase(unittest.TestCase):
    """Tests for facelets_to_facelets_algorithm function."""

    def test_single_move_r(self) -> None:
        """Test solving single R move returns R'."""
        source = VCube()
        source.rotate('R')

        algorithm = facelets_to_facelets_algorithm(
            source.state,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), "R'")

    def test_single_move_u(self) -> None:
        """Test solving single U move returns U'."""
        source = VCube()
        source.rotate('U')

        algorithm = facelets_to_facelets_algorithm(
            source.state,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), "U'")

    def test_double_move_r2(self) -> None:
        """Test solving R2 returns R2."""
        source = VCube()
        source.rotate('R2')

        algorithm = facelets_to_facelets_algorithm(
            source.state,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), 'R2')

    def test_sexy_move(self) -> None:
        """Test solving sexy move R U R' U' returns U R U' R'."""
        source = VCube()
        source.rotate("R U R' U'")

        algorithm = facelets_to_facelets_algorithm(
            source.state,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), "U R U' R'")

    def test_sledgehammer(self) -> None:
        """Test solving sledgehammer R' F R F' returns F R' F' R."""
        source = VCube()
        source.rotate("R' F R F'")

        algorithm = facelets_to_facelets_algorithm(
            source.state,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), "F R' F' R")

    def test_sune(self) -> None:
        """Test solving sune R U R' U R U2 R'."""
        source = VCube()
        source.rotate("R U R' U R U2 R'")

        algorithm = facelets_to_facelets_algorithm(
            source.state,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), "R U2 R' U' R U' R'")

    def test_double_moves(self) -> None:
        """Test solving R2 U2 R U2 R2."""
        source = VCube()
        source.rotate('R2 U2 R U2 R2')

        algorithm = facelets_to_facelets_algorithm(
            source.state,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), "R2 U2 R' U2 R2")

    def test_kociemba_exception(self) -> None:
        """
        Test solved to solved, known to provide invalid results.

        https://github.com/muodov/kociemba/issues/56
        """
        algorithm = facelets_to_facelets_algorithm(
            SOLVED_FACELETS_3x3x3,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(algorithm), '')

    def test_invalid_facelets_raises_error(self) -> None:
        """Test that invalid facelets raise InvalidFaceletsSolveError."""
        invalid_facelets = 'U' * 54

        with self.assertRaises(InvalidFaceletsSolveError) as context:
            facelets_to_facelets_algorithm(
                invalid_facelets,
                SOLVED_FACELETS_3x3x3,
            )

        self.assertIsInstance(context.exception, FaceletsColorCountError)
        self.assertEqual(
            str(context.exception),
            'The source facelets do not hold 9 facelets of each color',
        )

    def test_unsolvable_cubes_raise_precise_errors(self) -> None:
        """Test that each cause has its error, naming the faulty cube."""
        solved = SOLVED_FACELETS_3x3x3
        unsolvable = (
            (FaceletsColorCountError, f'R{ solved[1:] }',
             'do not hold 9 facelets of each color'),
            (FaceletsOrientationError, rotate_moves(solved, 'y'),
             'is not held in UF orientation'),
            (MissingEdgeError, swap(solved, 10, 41),
             'does not hold each of the 12 edges exactly once'),
            (EdgeFlipError, swap(solved, 5, 10),
             'has a flipped edge'),
            (MissingCornerError, swap(solved, 20, 11),
             'does not hold each of the 8 corners exactly once'),
            (CornerTwistError, swap(swap(solved, 8, 9), 8, 20),
             'has a twisted corner'),
            (PermutationParityError, swap(swap(solved, 5, 7), 10, 19),
             'has two pieces exchanged'),
        )
        for error, cube, message in unsolvable:
            for side, source, destination in (
                    ('source', cube, solved),
                    ('destination', solved, cube),
            ):
                with (
                        self.subTest(error.__name__, side=side),
                        self.assertRaises(error) as context,
                ):
                    facelets_to_facelets_algorithm(source, destination)
                self.assertTrue(str(context.exception).startswith(
                    f'The { side } ',
                ))
                self.assertIn(message, str(context.exception))

    def test_unsolvable_cubes_are_invalid_facelets(self) -> None:
        """Test that every solver error is an InvalidFaceletsSolveError."""
        for error in (
                FaceletsColorCountError, FaceletsOrientationError,
                MissingEdgeError, EdgeFlipError, MissingCornerError,
                CornerTwistError, PermutationParityError,
                SolutionNotFoundError,
        ):
            with self.subTest(error.__name__):
                self.assertTrue(
                    issubclass(error, InvalidFaceletsSolveError),
                )

    def test_invalid_destination_raises_error(self) -> None:
        """Test that invalid destination facelets raise error."""
        invalid_facelets = (
            'RRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBBRRRRRRRRR'
        )

        with self.assertRaises(InvalidFaceletsSolveError):
            facelets_to_facelets_algorithm(
                SOLVED_FACELETS_3x3x3,
                invalid_facelets,
            )

    def test_malformed_facelets_length(self) -> None:
        """Test that facelets with wrong length raise error."""
        short_facelets = 'UUU'

        with self.assertRaises(InvalidFaceletsSolveError):
            facelets_to_facelets_algorithm(
                short_facelets,
                SOLVED_FACELETS_3x3x3,
            )

    def test_empty_facelets(self) -> None:
        """Test that empty facelets raise error."""
        empty_facelets = ''

        with self.assertRaises(InvalidFaceletsSolveError):
            facelets_to_facelets_algorithm(
                empty_facelets,
                SOLVED_FACELETS_3x3x3,
            )

    def test_malformed_facelets_never_reach_the_solver(self) -> None:
        """
        Test that the solver is never called with malformed facelets.

        Kociemba reads 54 bytes whatever the length of its arguments.
        """
        solved = SOLVED_FACELETS_3x3x3

        malformed = {
            'empty': '',
            'single': 'U',
            'too short': solved[:-1],
            'too long': f'{ solved }U',
            'two by two': VCube(size=2).state,
            'four by four': VCube(size=4).state,
            'unknown character': f'X{ solved[1:] }',
            'lower case': solved.lower(),
            'not ascii': f'É{ solved[1:] }',
            'masked': VCube(f'{ solved[:-1] }0', check=False).state,
        }

        for name, facelets in malformed.items():
            for source, destination in (
                    (facelets, solved),
                    (solved, facelets),
            ):
                with (
                        self.subTest(name, source=source),
                        patch('cubing_algs.solver.solve') as solve,
                ):
                    with self.assertRaises(InvalidFaceletsSolveError):
                        facelets_to_facelets_algorithm(source, destination)

                    solve.assert_not_called()

    def test_malformed_facelets_message(self) -> None:
        """Test that the error tells which facelets are expected."""
        with (
                patch('cubing_algs.solver.solve'),
                self.assertRaisesRegex(
                    InvalidFaceletsSolveError,
                    'Facelets must be 54 characters among U R F D L B',
                ),
        ):
            facelets_to_facelets_algorithm('U', SOLVED_FACELETS_3x3x3)

    def test_masked_cube_to_algorithm(self) -> None:
        """Test that an unchecked masked cube never reaches the solver."""
        masked = VCube(f'{ SOLVED_FACELETS_3x3x3[:-1] }0', check=False)

        with patch('cubing_algs.solver.solve') as solve:
            with self.assertRaises(InvalidFaceletsSolveError):
                VCube().to_algorithm(masked)

            solve.assert_not_called()

    def test_well_formed_facelets_reach_the_solver(self) -> None:
        """Test that only the format is checked before the solver."""
        facelets = 'U' * 54

        with patch(
                'cubing_algs.solver.solve', return_value=('R', 'U2'),
        ) as solve:
            algorithm = facelets_to_facelets_algorithm(
                facelets,
                SOLVED_FACELETS_3x3x3,
            )

        solve.assert_called_once_with(
            facelets, SOLVED_FACELETS_3x3x3, DEFAULT_MAX_LENGTH, 1000,
            DEFAULT_MAX_LENGTH, 6,
        )
        self.assertEqual(str(algorithm), 'R U2')


class FaceletsToFaceletsPhasesTestCase(unittest.TestCase):
    """Tests for facelets_to_facelets_phases and the search limits."""

    def setUp(self) -> None:
        """Scramble a cube."""
        self.scrambled = rotate_moves(SOLVED_FACELETS_3x3x3, SCRAMBLE)

    def test_phases(self) -> None:
        """Test that the phases are those of kociemba 1.2.1."""
        phase1, phase2 = facelets_to_facelets_phases(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(phase1), "U2 F' R B2 R2 D R2 D2 F2 D' R'")
        self.assertEqual(str(phase2), "D' B2 R2 U' B2 U R2 D2 F2 D'")

    def test_algorithm_searches_every_orientation(self) -> None:
        """Test that the algorithm comes from a wider search."""
        phase1, phase2 = facelets_to_facelets_phases(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
        )
        algorithm = facelets_to_facelets_algorithm(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(
            str(algorithm),
            "U' R2 D' U2 L2 B2 U F2 D F2 R D2 R2 D' B' F2 D R D2",
        )
        self.assertLess(len(algorithm), len(phase1 + phase2))
        self.assertEqual(
            rotate_moves(self.scrambled, str(algorithm)),
            SOLVED_FACELETS_3x3x3,
        )

    def test_solved_phases(self) -> None:
        """Test that a solved cube has two empty phases."""
        phase1, phase2 = facelets_to_facelets_phases(
            SOLVED_FACELETS_3x3x3,
            SOLVED_FACELETS_3x3x3,
        )

        self.assertEqual(str(phase1), '')
        self.assertEqual(str(phase2), '')

    def test_phase2_moves(self) -> None:
        """Test that phase 2 only turns U, D and half turns."""
        _, phase2 = facelets_to_facelets_phases(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
        )

        for move in phase2:
            with self.subTest(move=str(move)):
                self.assertTrue(
                    move.base_move in {'U', 'D'} or move.is_double,
                )

    def test_max_length(self) -> None:
        """Test that the solution is no longer than max_length."""
        algorithm = facelets_to_facelets_algorithm(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
            max_length=20,
        )

        self.assertLessEqual(len(algorithm), 20)
        self.assertEqual(
            rotate_moves(self.scrambled, str(algorithm)),
            SOLVED_FACELETS_3x3x3,
        )

    def test_max_length_too_low(self) -> None:
        """Test that no solution within max_length raises an error."""
        with self.assertRaisesRegex(
                SolutionNotFoundError,
                'No solution of at most 3 moves',
        ):
            facelets_to_facelets_algorithm(
                rotate_moves(SOLVED_FACELETS_3x3x3, "R U F' L"),
                SOLVED_FACELETS_3x3x3,
                max_length=3,
            )

    def test_time_budget(self) -> None:
        """Test that a time budget never lengthens the solution."""
        first = facelets_to_facelets_algorithm(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
        )
        improved = facelets_to_facelets_algorithm(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
            time_budget=0.2,
        )

        self.assertLessEqual(len(improved), len(first))
        self.assertEqual(
            rotate_moves(self.scrambled, str(improved)),
            SOLVED_FACELETS_3x3x3,
        )

    def test_time_budget_runs_out(self) -> None:
        """Test that a search out of budget raises an error."""
        with self.assertRaisesRegex(
                SolutionNotFoundError,
                'No solution found within 0.05 seconds',
        ):
            facelets_to_facelets_algorithm(
                rotate_moves(SOLVED_FACELETS_3x3x3, SUPERFLIP),
                SOLVED_FACELETS_3x3x3,
                max_length=19,
                time_budget=0.05,
            )

    def test_zero_time_budget(self) -> None:
        """Test that a zero time budget gives the first solution."""
        self.assertEqual(
            facelets_to_facelets_algorithm(
                self.scrambled,
                SOLVED_FACELETS_3x3x3,
                time_budget=0,
            ),
            facelets_to_facelets_algorithm(
                self.scrambled,
                SOLVED_FACELETS_3x3x3,
            ),
        )

    def test_default_time_limit(self) -> None:
        """Test that a search given no limit ends, without a solution."""
        cube = VCube()
        cube.rotate(SUPERFLIP)
        solved = VCube()

        for name, search in (
                ('phases', partial(facelets_to_facelets_phases,
                                   cube.state, solved.state)),
                ('algorithm', partial(facelets_to_facelets_algorithm,
                                      cube.state, solved.state)),
                ('partial', partial(facelets_to_facelets_partial,
                                    cube.state, solved.state)),
                ('cubies', partial(cubies_to_cubies_algorithm,
                                   cube.cubies[:4], solved.cubies[:4])),
                ('vcube', partial(cube.to_algorithm, solved)),
        ):
            for time_budget in (None, 0):
                with (
                        self.subTest(name, time_budget=time_budget),
                        patch('cubing_algs.solver.DEFAULT_TIME_LIMIT', 0.05),
                        self.assertRaisesRegex(
                            SolutionNotFoundError,
                            'No solution found within 0.05 seconds',
                        ),
                ):
                    search(max_length=19, time_budget=time_budget)

    def test_limits_of_the_native_search(self) -> None:
        """Test that the default limit does not ask for the shortest."""
        for time_budget, target_length, expected in (
                (None, None, (24, 1000, 24)),
                (0, None, (24, 1000, 24)),
                (0.5, None, (24, 0.5, 0)),
                (math.inf, None, (24, math.inf, 0)),
                (None, 19, (24, 0, 19)),
        ):
            with (
                    self.subTest(time_budget=time_budget,
                                 target_length=target_length),
                    patch('cubing_algs.solver.solve',
                          return_value=('', '')) as solve,
            ):
                facelets_to_facelets_phases(
                    self.scrambled,
                    SOLVED_FACELETS_3x3x3,
                    time_budget=time_budget,
                    target_length=target_length,
                )
                self.assertEqual(solve.call_args.args[2:5], expected)

    def test_invalid_limits(self) -> None:
        """Test that out of range limits raise ValueError."""
        for max_length, time_budget, target_length in (
                (-1, None, None), (31, None, None), (24, -1.0, None),
                (24, math.nan, None), (24, None, -1), (24, None, 31),
        ):
            with (
                    self.subTest(max_length=max_length,
                                 time_budget=time_budget,
                                 target_length=target_length),
                    self.assertRaises(ValueError),
            ):
                facelets_to_facelets_phases(
                    self.scrambled,
                    SOLVED_FACELETS_3x3x3,
                    max_length=max_length,
                    time_budget=time_budget,
                    target_length=target_length,
                )

    def test_longest_max_length(self) -> None:
        """Test that the bound checked is the one of the native solver."""
        self.assertEqual(MAX_LENGTH, twophase.MAX_LENGTH)

        self.assertEqual(
            facelets_to_facelets_phases(
                SOLVED_FACELETS_3x3x3,
                SOLVED_FACELETS_3x3x3,
                max_length=MAX_LENGTH,
            ),
            (Algorithm(), Algorithm()),
        )

        with self.assertRaisesRegex(
                ValueError,
                f'max_length must be between 0 and { MAX_LENGTH }',
        ):
            facelets_to_facelets_phases(
                SOLVED_FACELETS_3x3x3,
                SOLVED_FACELETS_3x3x3,
                max_length=MAX_LENGTH + 1,
            )

    def test_limit_refused_by_the_native_solver(self) -> None:
        """Test that a limit only the native solver refuses is told."""
        with (
                patch('cubing_algs.solver.MAX_LENGTH', MAX_LENGTH + 2),
                self.assertRaisesRegex(
                    ValueError,
                    f'max_length must be between 0 and { MAX_LENGTH }',
                ),
        ):
            facelets_to_facelets_phases(
                SOLVED_FACELETS_3x3x3,
                SOLVED_FACELETS_3x3x3,
                max_length=MAX_LENGTH + 1,
            )

    def test_unlimited_time_budget(self) -> None:
        """Test that math.inf searches until the shortest solution."""
        source = rotate_moves(SOLVED_FACELETS_3x3x3, "R U F' L D2")

        for function in (
                facelets_to_facelets_algorithm,
                facelets_to_facelets_phases,
        ):
            with self.subTest(function=function.__name__):
                solution = function(
                    source,
                    SOLVED_FACELETS_3x3x3,
                    time_budget=math.inf,
                )
                moves = (
                    solution if isinstance(solution, Algorithm)
                    else solution[0] + solution[1]
                )
                self.assertEqual(len(moves), 5)
                self.assertEqual(
                    rotate_moves(source, str(moves)),
                    SOLVED_FACELETS_3x3x3,
                )

    def test_target_length(self) -> None:
        """Test that the search stops on a solution short enough."""
        phase1, phase2 = facelets_to_facelets_phases(
            self.scrambled,
            SOLVED_FACELETS_3x3x3,
            target_length=20,
        )

        self.assertLessEqual(len(phase1 + phase2), 20)
        self.assertEqual(
            rotate_moves(self.scrambled, str(phase1 + phase2)),
            SOLVED_FACELETS_3x3x3,
        )

    def test_shortest_solution(self) -> None:
        """Test that a target length of 0 asks for the shortest one."""
        source = rotate_moves(SOLVED_FACELETS_3x3x3, "R U R' U'")

        algorithm = facelets_to_facelets_algorithm(
            source,
            SOLVED_FACELETS_3x3x3,
            target_length=0,
        )

        self.assertEqual(len(algorithm), 4)

    def test_vcube_relays_the_limits(self) -> None:
        """Test that VCube.to_algorithm relays the limits."""
        cube = VCube()
        cube.rotate("R U F' L")

        with self.assertRaises(SolutionNotFoundError):
            VCube().to_algorithm(cube, max_length=3)

        algorithm = VCube().to_algorithm(cube, time_budget=0.05)
        self.assertEqual(str(algorithm), "R U F' L")

        algorithm = VCube().to_algorithm(cube, target_length=0)
        self.assertEqual(str(algorithm), "R U F' L")


class CubiesToCubiesAlgorithmTestCase(unittest.TestCase):
    """Tests for cubies_to_cubies_algorithm function."""

    def test_single_move_r_cubies(self) -> None:
        """Test solving single R move from cubies returns R'."""
        source_cube = VCube()
        source_cube.rotate('R')

        cp, co, ep, eo, _ = source_cube.cubies
        source = (cp, co, ep, eo)
        destination = (list(SOLVED_CP), list(SOLVED_CO),
                       list(SOLVED_EP), list(SOLVED_EO))

        algorithm = cubies_to_cubies_algorithm(source, destination)

        self.assertEqual(str(algorithm), "R'")

    def test_double_move_r2_cubies(self) -> None:
        """Test solving R2 from cubies returns R2."""
        source_cube = VCube()
        source_cube.rotate('R2')

        cp, co, ep, eo, _ = source_cube.cubies
        source = (cp, co, ep, eo)
        destination = (list(SOLVED_CP), list(SOLVED_CO),
                       list(SOLVED_EP), list(SOLVED_EO))

        algorithm = cubies_to_cubies_algorithm(source, destination)

        self.assertEqual(str(algorithm), 'R2')

    def test_sexy_move_cubies(self) -> None:
        """Test solving sexy move from cubies returns U R U' R'."""
        source_cube = VCube()
        source_cube.rotate("R U R' U'")

        cp, co, ep, eo, _ = source_cube.cubies
        source = (cp, co, ep, eo)
        destination = (list(SOLVED_CP), list(SOLVED_CO),
                       list(SOLVED_EP), list(SOLVED_EO))

        algorithm = cubies_to_cubies_algorithm(source, destination)

        self.assertEqual(str(algorithm), "U R U' R'")

    def test_sune_cubies(self) -> None:
        """Test solving sune from cubies."""
        source_cube = VCube()
        source_cube.rotate("R U R' U R U2 R'")

        cp, co, ep, eo, _ = source_cube.cubies
        source = (cp, co, ep, eo)
        destination = (list(SOLVED_CP), list(SOLVED_CO),
                       list(SOLVED_EP), list(SOLVED_EO))

        algorithm = cubies_to_cubies_algorithm(source, destination)

        self.assertEqual(str(algorithm), "R U2 R' U' R U' R'")

    def test_cubies_relay_the_limits(self) -> None:
        """Test that cubies_to_cubies_algorithm relays the limits."""
        source_cube = VCube()
        source_cube.rotate("R U F' L")

        cp, co, ep, eo, _ = source_cube.cubies
        destination = (list(SOLVED_CP), list(SOLVED_CO),
                       list(SOLVED_EP), list(SOLVED_EO))

        with self.assertRaises(SolutionNotFoundError):
            cubies_to_cubies_algorithm(
                (cp, co, ep, eo), destination, max_length=3,
            )

        algorithm = cubies_to_cubies_algorithm(
            (cp, co, ep, eo), destination, target_length=0,
        )
        self.assertEqual(len(algorithm), 4)

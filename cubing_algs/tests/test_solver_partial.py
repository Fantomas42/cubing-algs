"""
Tests for the partial solver, the facelets of a cube known in part.

The lengths are checked against a breadth-first search written here on
facelets strings, sharing nothing with the solver but the moves.
"""
import math
import random
import unittest
from functools import cache
from unittest.mock import patch

from cubing_algs import masks
from cubing_algs.exceptions import CornerTwistError
from cubing_algs.exceptions import FaceletsColorCountError
from cubing_algs.exceptions import FaceletsOrientationError
from cubing_algs.exceptions import InvalidFaceletsSolveError
from cubing_algs.exceptions import NotSupportedCubeSizeError
from cubing_algs.exceptions import PartialFaceletsError
from cubing_algs.exceptions import SolutionNotFoundError
from cubing_algs.extensions.rotate import rotate_move
from cubing_algs.extensions.rotate import rotate_moves
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.solver import MAX_LENGTH
from cubing_algs.solver import facelets_to_facelets_algorithm
from cubing_algs.solver import facelets_to_facelets_partial
from cubing_algs.vcube import VCube

SOLVED = SOLVED_FACELETS_3x3x3

MOVES = tuple(
    f'{ face }{ turn }'
    for face in 'URFDLB'
    for turn in ('', '2', "'")
)

# The four white stickers alone, and with the stickers next to them
WHITE_STICKERS = {1, 3, 5, 7}
WHITE_EDGES = WHITE_STICKERS | {10, 19, 37, 46}

# The cross, and the corner and edge of the front right slot
X_CROSS_MASK = masks.union_masks(
    masks.CROSS_BOTTOM_MASK, masks.F2L_FR_MASK,
)

SCRAMBLE = "D2 R' D' F2 B D R2 D2 R' F2 D' F2 U' B2 L2 U2 D R2 U"


def keep(facelets: str, known: set[int]) -> str:
    """
    Hide the facelets of a cube but a few.

    Returns:
        The facelets, '?' in place of those out of the known positions.

    """
    return ''.join(
        facelet if i in known else '?'
        for i, facelet in enumerate(facelets)
    )


def apply_mask(facelets: str, mask: str) -> str:
    """
    Hide the facelets of a cube a mask leaves out.

    Returns:
        The facelets, '?' where the mask holds '0'.

    """
    return keep(facelets, {i for i, bit in enumerate(mask) if bit == '1'})


def matches(facelets: str, pattern: str) -> bool:
    """
    Compare a cube with a pattern.

    Returns:
        True when every known facelet of the pattern is on the cube.

    """
    return all(
        known in {'?', facelet}
        for facelet, known in zip(facelets, pattern, strict=True)
    )


def scrambled_cubes(count: int, seed: int = 20261218) -> list[str]:
    """
    Scramble cubes, the same at every run.

    Returns:
        The facelets of the cubes, held in UF.

    """
    generator = random.Random(seed)  # ruff: ignore[suspicious-non-cryptographic-random-usage]

    return [
        rotate_moves(SOLVED, ' '.join(generator.choices(MOVES, k=40)))
        for _ in range(count)
    ]


@cache
def distances(goal: str) -> dict[str, int]:
    """
    Search every state of a pattern, from the pattern itself.

    Returns:
        The number of moves between the goal and each of its states.

    """
    found = {goal: 0}
    frontier = [goal]
    while frontier:
        following = []
        for state in frontier:
            for move in MOVES:
                child = rotate_move(state, move, 3)
                if child not in found:
                    found[child] = found[state] + 1
                    following.append(child)
        frontier = following

    return found


class CrossTestCase(unittest.TestCase):
    """The white cross, whose shortest solutions are all known."""

    goals = (
        ('free', keep(SOLVED, WHITE_STICKERS), 7),
        ('aligned', keep(SOLVED, WHITE_EDGES), 8),
    )

    def check_source(self, goal: str, farthest: int) -> None:
        """
        Solve a cross from states at every distance of it.

        Args:
            goal: The cross, every other facelet unknown.
            farthest: How many moves away the furthest states are.

        """
        generator = random.Random(1)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
        known = distances(goal)
        self.assertEqual(max(known.values()), farthest)
        for distance in range(farthest + 1):
            states = [s for s, d in known.items() if d == distance]
            for state in generator.sample(states, min(len(states), 15)):
                with self.subTest(state=state):
                    algorithm, is_fallback = (
                        facelets_to_facelets_partial(state, SOLVED)
                    )
                    self.assertFalse(is_fallback)
                    self.assertEqual(len(algorithm), distance)
                    self.assertEqual(
                        rotate_moves(state, str(algorithm)), goal,
                    )

    def test_wildcards_in_the_source_of_a_free_cross(self) -> None:
        """Test the length of the cross whose sides are unknown."""
        _, goal, farthest = self.goals[0]
        self.check_source(goal, farthest)

    def test_wildcards_in_the_source_of_an_aligned_cross(self) -> None:
        """Test the length of the cross whose sides are known."""
        _, goal, farthest = self.goals[1]
        self.check_source(goal, farthest)

    def test_wildcards_in_the_destination(self) -> None:
        """Test the length of the cross of scrambled cubes."""
        for name, goal, _ in self.goals:
            known = distances(goal)
            for cube in scrambled_cubes(40):
                # The white stickers of the cube, wherever they are
                white = {
                    i for i in range(54)
                    if cube[i] == 'U' and i % 9 % 2 == 1
                }
                if name == 'aligned':
                    white |= {self.partner(i) for i in white}
                with self.subTest(name, cube=cube):
                    algorithm, is_fallback = facelets_to_facelets_partial(
                        cube, goal,
                    )
                    self.assertFalse(is_fallback)
                    self.assertEqual(
                        len(algorithm), known[keep(cube, white)],
                    )
                    self.assertTrue(
                        matches(rotate_moves(cube, str(algorithm)), goal),
                    )

    @staticmethod
    def partner(facelet: int) -> int:
        """
        Find the other facelet of an edge.

        Returns:
            The position of the other facelet.

        """
        edges = (
            (5, 10), (7, 19), (3, 37), (1, 46), (32, 16), (28, 25),
            (30, 43), (34, 52), (23, 12), (21, 41), (50, 39), (48, 14),
        )
        return next(
            edge[1 - edge.index(facelet)]
            for edge in edges if facelet in edge
        )

    def test_same_length_both_ways(self) -> None:
        """Test that the side of the wildcards leaves the length."""
        goal = keep(SOLVED, WHITE_EDGES)
        for cube in scrambled_cubes(10, seed=2):
            with self.subTest(cube=cube):
                # From the cross to the cube, then from the cube to it
                there, _ = facelets_to_facelets_partial(goal, cube)
                back, _ = facelets_to_facelets_partial(cube, goal)

                self.assertEqual(len(there), len(back))
                reached = rotate_moves(goal, str(there))
                self.assertTrue(matches(cube, reached))


class PartialSolutionTestCase(unittest.TestCase):
    """Solutions of patterns of every kind."""

    def test_masks(self) -> None:
        """Test that every mask of the package is reached."""
        goals = {
            name: mask for name, mask in vars(masks).items()
            if name.endswith('_MASK')
        }
        self.assertGreater(len(goals), 15)

        for name, mask in goals.items():
            goal = apply_mask(SOLVED, mask)
            for cube in scrambled_cubes(2, seed=len(name)):
                with self.subTest(name, cube=cube):
                    algorithm, _ = facelets_to_facelets_partial(cube, goal)
                    self.assertTrue(
                        matches(rotate_moves(cube, str(algorithm)), goal),
                    )
                    self.assertLessEqual(len(algorithm), 24)

    def test_random_patterns(self) -> None:
        """Test patterns of any facelets, between scrambled cubes."""
        generator = random.Random(3)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
        cubes = scrambled_cubes(24, seed=4)
        for source, destination in zip(
                cubes[::2], cubes[1::2], strict=True,
        ):
            known = set(generator.sample(range(54), 8))
            with self.subTest(source=source, destination=destination):
                goal = keep(destination, known)
                algorithm, _ = facelets_to_facelets_partial(source, goal)
                self.assertTrue(
                    matches(rotate_moves(source, str(algorithm)), goal),
                )

                start = keep(source, known)
                algorithm, _ = facelets_to_facelets_partial(
                    start, destination,
                )
                self.assertTrue(matches(
                    destination, rotate_moves(start, str(algorithm)),
                ))

    def test_everything_unknown(self) -> None:
        """Test that a pattern of wildcards asks for no move."""
        cube = scrambled_cubes(1)[0]

        self.assertEqual(
            facelets_to_facelets_partial(cube, '?' * 54), ([], False),
        )
        self.assertEqual(
            facelets_to_facelets_partial('?' * 54, cube), ([], False),
        )

    def test_nothing_unknown(self) -> None:
        """Test that complete cubes get the solution of the two phases."""
        cube = rotate_moves(SOLVED, SCRAMBLE)

        self.assertEqual(
            facelets_to_facelets_partial(cube, SOLVED),
            (facelets_to_facelets_algorithm(cube, SOLVED), True),
        )

    def test_already_solved(self) -> None:
        """Test that a pattern already there asks for no move."""
        goal = apply_mask(SOLVED, masks.F2L_MASK)

        self.assertEqual(
            facelets_to_facelets_partial(
                rotate_moves(SOLVED, "R U R' U R U2 R'"), goal,
            ), ([], False),
        )

    def test_unknown_centers(self) -> None:
        """Test that the centers may be known or not."""
        cube = scrambled_cubes(1)[0]
        centers = {4, 13, 22, 31, 40, 49}

        self.assertEqual(
            facelets_to_facelets_partial(cube, keep(SOLVED, WHITE_EDGES)),
            facelets_to_facelets_partial(
                cube, keep(SOLVED, WHITE_EDGES | centers),
            ),
        )

    def test_one_piece(self) -> None:
        """Test a single sticker, of an edge then of a corner."""
        for position, facelets in (
                (7, rotate_moves(SOLVED, 'F')),
                (8, rotate_moves(SOLVED, 'R')),
        ):
            goal = keep(SOLVED, {position})
            with self.subTest(position=position):
                algorithm, _ = facelets_to_facelets_partial(facelets, goal)
                self.assertEqual(len(algorithm), 1)
                self.assertTrue(matches(
                    rotate_moves(facelets, str(algorithm)), goal,
                ))


class ImpossiblePatternTestCase(unittest.TestCase):
    """Patterns no cube can show, refused before any search."""

    def assert_impossible(self, pattern: str) -> None:
        """Check that a pattern is refused on both sides."""
        cube = scrambled_cubes(1)[0]
        for side, source, destination in (
                ('source', pattern, cube),
                ('destination', cube, pattern),
        ):
            with (
                    self.subTest(side=side),
                    patch('cubing_algs.solver.search_partial') as search,
            ):
                with self.assertRaisesRegex(
                        PartialFaceletsError, f'The { side } ',
                ):
                    facelets_to_facelets_partial(source, destination)
                search.assert_not_called()

    def test_five_white_edges(self) -> None:
        """Test that a fifth white edge is refused."""
        pattern = list(keep(SOLVED, WHITE_STICKERS))
        pattern[28] = 'U'

        self.assert_impossible(''.join(pattern))

    def test_impossible_piece(self) -> None:
        """Test that an edge both white and yellow is refused."""
        pattern = list('?' * 54)
        pattern[5] = 'U'
        pattern[10] = 'D'

        self.assert_impossible(''.join(pattern))

    def test_mirrored_corner(self) -> None:
        """Test that a corner with two stickers exchanged is refused."""
        pattern = list('?' * 54)
        pattern[8], pattern[9], pattern[20] = 'U', 'F', 'R'

        self.assert_impossible(''.join(pattern))

    def test_twisted_corner(self) -> None:
        """Test that a twisted corner is refused, all the rest known."""
        corners = {
            i for i in range(54) if i % 9 in {0, 2, 6, 8}
        }
        pattern = list(keep(SOLVED, corners))
        pattern[8], pattern[9], pattern[20] = 'F', 'U', 'R'

        self.assert_impossible(''.join(pattern))

    def test_flipped_edge(self) -> None:
        """Test that a flipped edge is refused, all the rest known."""
        edges = {i for i in range(54) if i % 9 % 2 == 1}
        pattern = list(keep(SOLVED, edges))
        pattern[5], pattern[10] = 'R', 'U'

        self.assert_impossible(''.join(pattern))

    def test_exchanged_edges(self) -> None:
        """Test that two edges exchanged are refused, the rest known."""
        pattern = list(SOLVED)
        pattern[10], pattern[19] = 'F', 'R'
        # The only unknown facelet can be deduced from the others
        pattern[0] = '?'

        self.assert_impossible(''.join(pattern))


class PartialErrorsTestCase(unittest.TestCase):
    """Arguments the partial solver refuses."""

    def test_wildcards_on_both_sides(self) -> None:
        """Test that only one cube can be known in part."""
        goal = keep(SOLVED, WHITE_EDGES)

        with self.assertRaisesRegex(PartialFaceletsError, 'both'):
            facelets_to_facelets_partial(goal, goal)

        self.assertTrue(
            issubclass(PartialFaceletsError, InvalidFaceletsSolveError),
        )

    def test_malformed_facelets(self) -> None:
        """Test that malformed facelets are refused on both sides."""
        for facelets in ('', '?', '?' * 53, '?' * 55, 'X' + '?' * 53,
                         'u' + '?' * 53, 'É' + '?' * 53):
            for source, destination in (
                    (facelets, SOLVED), (SOLVED, facelets),
            ):
                with (
                        self.subTest(facelets, source=source),
                        self.assertRaisesRegex(
                            InvalidFaceletsSolveError,
                            r'54 characters among U R F D L B \?',
                        ),
                ):
                    facelets_to_facelets_partial(source, destination)

    def test_invalid_complete_cube(self) -> None:
        """Test that the complete cube is checked, and named."""
        goal = keep(SOLVED, WHITE_EDGES)
        twisted = list(SOLVED)
        twisted[8], twisted[9], twisted[20] = 'F', 'U', 'R'
        for error, cube in (
                (FaceletsColorCountError, 'U' * 54),
                (FaceletsOrientationError, rotate_moves(SOLVED, 'y')),
                (CornerTwistError, ''.join(twisted)),
        ):
            for side, source, destination in (
                    ('source', cube, goal), ('destination', goal, cube),
            ):
                with (
                        self.subTest(error.__name__, side=side),
                        self.assertRaisesRegex(error, f'The { side } '),
                ):
                    facelets_to_facelets_partial(source, destination)

    def test_misplaced_center(self) -> None:
        """Test that a known center out of UF is refused."""
        for side, source, destination in (
                ('source', '????D' + '?' * 49, SOLVED),
                ('destination', SOLVED, '????D' + '?' * 49),
        ):
            with (
                    self.subTest(side=side),
                    self.assertRaisesRegex(
                        FaceletsOrientationError, f'The { side } ',
                    ),
            ):
                facelets_to_facelets_partial(source, destination)

    def test_invalid_limits(self) -> None:
        """Test that out of range limits raise ValueError."""
        goal = keep(SOLVED, WHITE_EDGES)
        for max_length, time_budget in (
                (-1, None), (31, None), (24, -1.0), (24, math.nan),
        ):
            with (
                    self.subTest(max_length=max_length,
                                 time_budget=time_budget),
                    self.assertRaises(ValueError),
            ):
                facelets_to_facelets_partial(
                    SOLVED, goal,
                    max_length=max_length, time_budget=time_budget,
                )


class PartialLimitsTestCase(unittest.TestCase):
    """The limits of the search, and the two phases past them."""

    def setUp(self) -> None:
        """Scramble a cube."""
        self.cube = rotate_moves(SOLVED, SCRAMBLE)
        self.f2l = apply_mask(SOLVED, masks.F2L_MASK)

    def test_max_length(self) -> None:
        """Test that a solution too long is not searched."""
        goal = keep(SOLVED, WHITE_EDGES)
        length = len(facelets_to_facelets_partial(self.cube, goal).algorithm)

        self.assertEqual(
            len(facelets_to_facelets_partial(
                self.cube, goal, max_length=length,
            ).algorithm), length,
        )
        with self.assertRaisesRegex(
                SolutionNotFoundError,
                f'No solution of at most { length - 1 } moves',
        ):
            facelets_to_facelets_partial(
                self.cube, goal, max_length=length - 1,
            )

    def test_longest_max_length(self) -> None:
        """Test that the partial search takes the bound of the two phases."""
        solution = facelets_to_facelets_partial(
            self.cube, keep(SOLVED, WHITE_EDGES), max_length=MAX_LENGTH,
        )

        self.assertFalse(solution.is_fallback)

    def test_fallback(self) -> None:
        """Test that the F2L ends on the two phases, always the same."""
        with patch(
                'cubing_algs.solver.facelets_to_facelets_algorithm',
                wraps=facelets_to_facelets_algorithm,
        ) as two_phases:
            first = facelets_to_facelets_partial(self.cube, self.f2l)
            second = facelets_to_facelets_partial(self.cube, self.f2l)

        self.assertEqual(two_phases.call_count, 2)
        self.assertEqual(first, second)
        self.assertTrue(first.is_fallback)
        self.assertTrue(matches(
            rotate_moves(self.cube, str(first.algorithm)), self.f2l,
        ))

    def test_fallback_from_a_partial_source(self) -> None:
        """Test the two phases with the wildcards in the source."""
        source = apply_mask(self.cube, masks.F2L_MASK)

        algorithm, is_fallback = facelets_to_facelets_partial(
            source, SOLVED,
        )

        self.assertTrue(is_fallback)
        self.assertTrue(matches(
            SOLVED, rotate_moves(source, str(algorithm)),
        ))

    def test_fallback_too_long(self) -> None:
        """Test that the two phases do not exceed max_length."""
        with self.assertRaisesRegex(
                SolutionNotFoundError,
                'No solution of at most 12 moves found within the budget',
        ):
            facelets_to_facelets_partial(
                self.cube, self.f2l, max_length=12,
            )

    def test_time_budget(self) -> None:
        """Test that a time budget ends on the two phases too."""
        for time_budget in (1e-9, 0.05):
            with self.subTest(time_budget=time_budget):
                algorithm, is_fallback = facelets_to_facelets_partial(
                    self.cube, self.f2l, time_budget=time_budget,
                )
                self.assertTrue(is_fallback)
                self.assertTrue(matches(
                    rotate_moves(self.cube, str(algorithm)), self.f2l,
                ))

    def test_unlimited_time_budget(self) -> None:
        """Test that math.inf never falls back on the two phases."""
        source = rotate_moves(SOLVED, "R U F' L D2 B R' U2")

        with patch(
                'cubing_algs.solver.facelets_to_facelets_algorithm',
        ) as two_phases:
            algorithm, is_fallback = facelets_to_facelets_partial(
                source, self.f2l, time_budget=math.inf,
            )

        two_phases.assert_not_called()
        self.assertFalse(is_fallback)
        self.assertLessEqual(len(algorithm), 8)
        self.assertTrue(matches(
            rotate_moves(source, str(algorithm)), self.f2l,
        ))


class VCubePartialAlgorithmTestCase(unittest.TestCase):
    """Tests for VCube.to_partial_algorithm."""

    def assert_reached(self, cube: VCube, other: VCube, mask: str) -> None:
        """Check the facelets of the mask once the algorithm is applied."""
        algorithm, _ = cube.to_partial_algorithm(other, mask)
        result = cube.copy()
        result.rotate(algorithm)

        self.assertEqual(
            apply_mask(result.state, mask), apply_mask(other.state, mask),
        )

    def test_cross(self) -> None:
        """Test the white cross on top."""
        cube = VCube()
        cube.rotate(SCRAMBLE)

        self.assert_reached(cube, VCube(), masks.CROSS_TOP_MASK)
        algorithm, is_fallback = cube.to_partial_algorithm(
            VCube(), masks.CROSS_TOP_MASK,
        )
        self.assertLessEqual(len(algorithm), 8)
        self.assertFalse(is_fallback)

    def test_fallback(self) -> None:
        """Test that the fallback on the two phases is told."""
        cube = VCube()
        cube.rotate(SCRAMBLE)

        self.assert_reached(cube, VCube(), masks.F2L_MASK)
        self.assertTrue(
            cube.to_partial_algorithm(VCube(), masks.F2L_MASK).is_fallback,
        )

    def test_cubes_held_otherwise(self) -> None:
        """Test that the mask follows the cube as it is held."""
        for held, aimed in (
                ('', 'z2'), ('z2', ''), ('z2', 'z2'), ('x y', "z y'"),
        ):
            cube = VCube()
            cube.rotate(f'{ SCRAMBLE } { held }')
            other = VCube()
            other.rotate(aimed)
            for mask in (
                    masks.CROSS_BOTTOM_MASK, X_CROSS_MASK,
                    masks.FULL_MASK, masks.EMPTY_MASK,
            ):
                with self.subTest(held=held, aimed=aimed, mask=mask):
                    self.assert_reached(cube, other, mask)

    def test_cubes_are_left_untouched(self) -> None:
        """Test that neither cube is turned."""
        cube = VCube()
        cube.rotate('R U z2')
        other = VCube()
        other.rotate('F y')
        states = cube.state, other.state

        cube.to_partial_algorithm(other, masks.CROSS_TOP_MASK)

        self.assertEqual((cube.state, other.state), states)

    def test_limits(self) -> None:
        """Test that the limits are relayed."""
        cube = VCube()
        cube.rotate("R F' L")

        with self.assertRaises(SolutionNotFoundError):
            cube.to_partial_algorithm(
                VCube(), masks.CROSS_TOP_MASK, max_length=1,
            )
        with self.assertRaises(ValueError):
            cube.to_partial_algorithm(
                VCube(), masks.CROSS_TOP_MASK, time_budget=-1,
            )

    def test_invalid_mask(self) -> None:
        """Test that a malformed mask is refused."""
        for mask in ('', '1', '1' * 53, '1' * 55, '2' * 54, '?' * 54):
            with (
                    self.subTest(mask),
                    self.assertRaisesRegex(ValueError, '54 characters'),
            ):
                VCube().to_partial_algorithm(VCube(), mask)

    def test_cube_size(self) -> None:
        """Test that only the 3x3x3 is solved."""
        for cube, other, size in (
                (VCube(size=2), VCube(), 2), (VCube(), VCube(size=4), 4),
        ):
            with (
                    self.subTest(size=cube.size, other=other.size),
                    self.assertRaisesRegex(
                        NotSupportedCubeSizeError,
                        '^to_partial_algorithm is not available '
                        f'on cube with size { size }$',
                    ),
            ):
                cube.to_partial_algorithm(other, masks.CROSS_TOP_MASK)

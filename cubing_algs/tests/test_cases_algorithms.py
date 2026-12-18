"""Every algorithm of a case collection must solve its own case."""
import unittest
from collections.abc import Callable

from cubing_algs.algorithm import Algorithm
from cubing_algs.cases import get_collection
from cubing_algs.cases import list_collections
from cubing_algs.masks import F2L_MASK
from cubing_algs.masks import OLL_MASK
from cubing_algs.masks import union_masks
from cubing_algs.parsing import parse_moves
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.transform.invert import invert_moves
from cubing_algs.vcube import VCube

U_ADJUSTMENTS = ('', 'U', 'U2', "U'")
D_ADJUSTMENTS = ('', 'D', 'D2', "D'")
M_ADJUSTMENTS = ('', 'M', 'M2', "M'")

# The two Roux blocks, the U corners left by CMLL,
# and the U/D stickers of the six edges oriented by LSE.
ROUX_BLOCKS_MASK = (
    '000000000'
    '000111111'
    '000101101'
    '101101101'
    '000111111'
    '000101101'
)
ROUX_CORNERS_MASK = (
    '101000101'
    '101000000'
    '101000000'
    '000000000'
    '101000000'
    '101000000'
)
ROUX_EDGES_MASK = (
    '010101010'
    '000000000'
    '000000000'
    '010000010'
    '000000000'
    '000000000'
)

FaceletsGoal = Callable[[str], bool]
CubeGoal = Callable[[VCube], bool]


def mask_indexes(*masks: str) -> list[int]:
    """
    Return the indexes set in the union of the masks.

    Returns:
        The positions of the '1' of the union.

    """
    return [
        index
        for index, bit in enumerate(union_masks(*masks))
        if bit == '1'
    ]


F2L_INDEXES = mask_indexes(F2L_MASK)
OLL_INDEXES = mask_indexes(F2L_MASK, OLL_MASK)
CMLL_INDEXES = mask_indexes(ROUX_BLOCKS_MASK, ROUX_CORNERS_MASK)
LSE_EDGES_INDEXES = mask_indexes(ROUX_EDGES_MASK)


def solved_on(facelets: str, indexes: list[int]) -> bool:
    """
    Tell whether the facelets match the solved cube on the indexes.

    Returns:
        True when every indexed facelet is solved.

    """
    return all(
        facelets[index] == SOLVED_FACELETS_3x3x3[index]
        for index in indexes
    )


def f2l_solved(facelets: str) -> bool:
    """
    Tell whether the first two layers are solved.

    Returns:
        True when the F2L is solved.

    """
    return solved_on(facelets, F2L_INDEXES)


def oll_solved(facelets: str) -> bool:
    """
    Tell whether the F2L is solved and the U face oriented.

    Returns:
        True when the last layer is oriented.

    """
    return solved_on(facelets, OLL_INDEXES)


def pll_solved(facelets: str) -> bool:
    """
    Tell whether the cube is solved.

    Returns:
        True when the cube is solved.

    """
    return facelets == SOLVED_FACELETS_3x3x3


def cmll_solved(facelets: str) -> bool:
    """
    Tell whether the Roux blocks and the U corners are solved.

    Returns:
        True when the corners of the last layer are solved.

    """
    return solved_on(facelets, CMLL_INDEXES)


def lse_oriented(facelets: str) -> bool:
    """
    Tell whether the CMLL is solved and the six last edges oriented.

    Returns:
        True when every last edge shows its U/D sticker on U or D.

    """
    return cmll_solved(facelets) and all(
        facelets[index] in {'U', 'D'}
        for index in LSE_EDGES_INDEXES
    )


def corners_oriented(cube: VCube) -> bool:
    """
    Tell whether two opposite faces of a 2x2x2 are single-colored.

    Returns:
        True when both layers are oriented.

    """
    faces = [cube.get_face(face) for face in 'URFDLB']
    return any(
        len(set(faces[first])) == 1 and len(set(faces[second])) == 1
        for first, second in ((0, 3), (1, 4), (2, 5))
    )


def cube_solved(cube: VCube) -> bool:
    """
    Tell whether a 2x2x2 is solved, whatever its orientation.

    Returns:
        True when the cube is solved.

    """
    return cube.is_solved


GOALS_3X3X3: dict[str, tuple[FaceletsGoal, tuple[str, ...]]] = {
    'CFOP/F2L': (f2l_solved, ('',)),
    'CFOP/OLL': (oll_solved, ('',)),
    'CFOP/PLL': (pll_solved, ('',)),
    'ROUX/CMLL': (cmll_solved, M_ADJUSTMENTS),
    'ROUX/LSE': (lse_oriented, M_ADJUSTMENTS),
}

GOALS_2X2X2: dict[str, tuple[CubeGoal, tuple[str, ...]]] = {
    'ORTEGA/OLL': (corners_oriented, ('',)),
    'ORTEGA/PBL': (cube_solved, D_ADJUSTMENTS),
}


def solves_3x3x3(
        start: VCube,
        algorithm: str,
        goal: FaceletsGoal,
        adjustments: tuple[str, ...],
) -> bool:
    """
    Tell whether the algorithm brings the start state to the goal.

    Any AUF is allowed before and after the algorithm, then one of
    the adjustments, and the cube is held back with U on top and F
    in front before the goal is checked.

    Returns:
        True when one combination reaches the goal.

    """
    for before in U_ADJUSTMENTS:
        cube = start.copy()
        cube.rotate(before)
        cube.rotate(parse_moves(algorithm))
        for after in U_ADJUSTMENTS:
            for adjustment in adjustments:
                final = cube.copy()
                final.rotate(after)
                final.rotate(adjustment)
                if goal(final.oriented_copy('UF').state):
                    return True
    return False


def solves_2x2x2(
        start: VCube,
        algorithm: str,
        goal: CubeGoal,
        adjustments: tuple[str, ...],
) -> bool:
    """
    Tell whether the algorithm brings the 2x2x2 start state to the goal.

    Any AUF is allowed before and after the algorithm, then one of
    the adjustments; the goals ignore the orientation of the cube.

    Returns:
        True when one combination reaches the goal.

    """
    for before in U_ADJUSTMENTS:
        cube = start.copy()
        cube.rotate(before)
        cube.rotate(parse_moves(algorithm))
        for after in U_ADJUSTMENTS:
            for adjustment in adjustments:
                final = cube.copy()
                final.rotate(after)
                final.rotate(adjustment)
                if goal(final):
                    return True
    return False


def case_start(main: str, size: int) -> VCube:
    """
    Return the state of a case: its main algorithm undone on a solved cube.

    Returns:
        A cube in the state of the case.

    """
    cube = VCube(size=size)
    cube.rotate(invert_moves(parse_moves(main)))
    return cube


class TestCasesAlgorithmsSolveTheirCase(unittest.TestCase):
    """
    Each algorithm must solve the state its case's main algorithm solves.

    AF2L is left out: its cases keep a slot free and the right goal
    is not settled.
    """

    def test_3x3x3_collections(self) -> None:
        """Test the CFOP and Roux collections on a 3x3x3."""
        for name, (goal, adjustments) in GOALS_3X3X3.items():
            for case in get_collection(name).cases.values():
                start = case_start(case.data.get('main', ''), 3)
                for algorithm in case.data.get('algorithms', []):
                    with self.subTest(collection=name, case=case.name,
                                      algorithm=algorithm):
                        self.assertTrue(
                            solves_3x3x3(
                                start, algorithm, goal, adjustments,
                            ),
                        )

    def test_2x2x2_collections(self) -> None:
        """Test the Ortega collections on a 2x2x2."""
        for name, (goal, adjustments) in GOALS_2X2X2.items():
            for case in get_collection(name).cases.values():
                start = case_start(case.data.get('main', ''), 2)
                for algorithm in case.data.get('algorithms', []):
                    with self.subTest(collection=name, case=case.name,
                                      algorithm=algorithm):
                        self.assertTrue(
                            solves_2x2x2(
                                start, algorithm, goal, adjustments,
                            ),
                        )

    def test_neighbour_case_is_refused(self) -> None:
        """Test that the check tells Ua from Ub."""
        cases = get_collection('PLL').cases
        start = case_start(cases['PLL Ub'].data['main'], 3)
        ua_main = cases['PLL Ua'].data['main']

        self.assertTrue(solves_3x3x3(start, "F2 U M' U2 M U F2",
                                     pll_solved, ('',)))
        self.assertFalse(solves_3x3x3(start, ua_main, pll_solved, ('',)))


def order_2x2x2(algorithm: Algorithm) -> int:
    """
    Count the times an algorithm is played to solve a 2x2x2 again.

    `Algorithm.cycles` answers for a 3x3x3, where the edges and the
    centers count.

    Returns:
        The order of the algorithm, however the cube is then held.

    """
    cube = VCube(size=2)
    cube.rotate(algorithm)
    order = 1
    while not cube.is_solved:
        cube.rotate(algorithm)
        order += 1
    return order


class TestOrtegaOptimals(unittest.TestCase):
    """The optimals of a 2x2x2 case are the best of its algorithms."""

    def test_optimals_are_the_best_of_the_listed_algorithms(self) -> None:
        """Test HTM, STM and cycles against the algorithms of each case."""
        checked = 0
        for name in GOALS_2X2X2:
            for case in get_collection(name).cases.values():
                if not case.algorithms:
                    continue
                checked += 1
                metrics = [algo.metrics for algo in case.algorithms]
                orders = [order_2x2x2(algo) for algo in case.algorithms]
                with self.subTest(collection=name, case=case.name):
                    self.assertEqual(
                        (
                            case.optimal_htm,
                            case.optimal_stm,
                            case.optimal_cycles,
                        ),
                        (
                            min(metric.htm for metric in metrics),
                            min(metric.stm for metric in metrics),
                            min(orders) - 1,
                        ),
                    )
        self.assertEqual(checked, 12)

    def test_skipped_cases_have_no_optimal(self) -> None:
        """Test that a case without algorithm keeps null optimals."""
        for name, skipped in (
                ('ORTEGA/OLL', 'OLL Skipped'),
                ('ORTEGA/PBL', 'PBL Skipped'),
        ):
            with self.subTest(collection=name):
                case = get_collection(name).get(skipped)
                self.assertEqual(case.algorithms, [])
                self.assertEqual(case.optimal_htm, 0)
                self.assertEqual(case.optimal_stm, 0)
                self.assertEqual(case.optimal_cycles, 0)


class TestCasesCubeSize(unittest.TestCase):
    """Each case names the size of the cube it belongs to."""

    def test_cube_size_of_every_collection(self) -> None:
        """Test that Ortega is a 2x2x2 method, and the others 3x3x3."""
        for name in list_collections():
            expected = 2 if name in GOALS_2X2X2 else 3
            for case in get_collection(name).cases.values():
                with self.subTest(collection=name, case=case.name):
                    self.assertEqual(case.cube_size, expected)

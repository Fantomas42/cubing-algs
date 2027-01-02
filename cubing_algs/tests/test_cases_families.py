"""Tests for the families of algorithms of a case."""
import unittest

from cubing_algs.cases import Case
from cubing_algs.cases import find_shared_families
from cubing_algs.cases import get_case
from cubing_algs.cases import get_collection
from cubing_algs.cases import sort_case
from cubing_algs.vcube import VCube

SUNE = "R U R' U R U2 R'"
STEPS = ('F2L', 'AF2L', 'OLL', 'PLL')


def build_case(step: str, *algorithms: str) -> Case:
    """
    Build a case, whose main algorithm is the first one.

    Returns:
        The case.

    """
    return Case('CFOP', step, {
        'name': 'Test', 'code': 'T',
        'main': algorithms[0], 'algorithms': list(algorithms),
    })


class SortCaseTestCase(unittest.TestCase):
    """Tests for sort_case."""

    def assert_same_family(self, step: str, *algorithms: str) -> None:
        """Check that the algorithms are all of one family."""
        families, strays = sort_case(build_case(step, *algorithms))[1:]
        self.assertEqual(strays, [])
        self.assertEqual(len(families), 1)
        self.assertEqual(len(families[0].members), len(algorithms))

    def test_rotations_angle_and_ending_do_not_count(self) -> None:
        """The same algorithm written otherwise stays in its family."""
        for other in (
                f'U { SUNE }', f"{ SUNE } U'", f'y { SUNE }',
                f"y2 { SUNE } y'",
                "x R B R' B R B2 R' x'", "x R B R' B R B2 R'",
        ):
            with self.subTest(other=other):
                self.assert_same_family('OLL', SUNE, other)

    def test_another_permutation_is_another_family(self) -> None:
        """Two OLL leaving different PLL are told apart."""
        families = sort_case(
            build_case('OLL', SUNE, "R' U2 R U R' U R"),
        ).families
        self.assertEqual(len(families), 2)

    def test_symmetric_case(self) -> None:
        """A case looking the same from two angles keeps one family."""
        self.assert_same_family(
            'OLL',
            "R' U2 R U R' U' R U R' U R",
            "L' U2 L U L' U' L U L' U L",
        )

    def test_f2l_played_on_another_slot(self) -> None:
        """An F2L inserting the pair from another side is the same."""
        self.assert_same_family('F2L', "R U R'", "y F U F'", "y' f R f'")

    def test_pll_is_sorted_by_angle(self) -> None:
        """The algorithms of a PLL are told apart by their angle."""
        perm = "R U R' U' R' F R2 U' R' U' R U R' F'"
        families = sort_case(
            build_case('PLL', perm, f'U2 {perm}', f'{perm} U', f'y2 {perm}'),
        ).families

        self.assertEqual([len(f.members) for f in families], [2, 2])

    def test_strays(self) -> None:
        """What does not solve the case is in no family."""
        for stray in ("F R U R' U' F'", 'R U', "R U2 R' U' R U' R'"):
            with self.subTest(stray=stray):
                result = sort_case(build_case('OLL', SUNE, stray))
                self.assertEqual([str(a) for a in result.strays], [stray])
                self.assertEqual(len(result.families), 1)

    def test_members_are_sorted_by_ergonomics(self) -> None:
        """The most ergonomic algorithm of a family comes first."""
        for family in sort_case(get_case('OLL', '27')).families:
            scores = [member.score for member in family.members]
            self.assertEqual(scores, sorted(scores, reverse=True))

    def test_case_without_algorithm(self) -> None:
        """A skipped step has no family."""
        result = sort_case(get_case('OLL', 'OLL Skipped'))
        self.assertEqual((result.families, result.strays), ([], []))

    def test_unsupported_step(self) -> None:
        """Another step, or another cube, is refused."""
        for name in ('ROUX/CMLL', 'ORTEGA/OLL'):
            with self.subTest(name=name):
                case = next(iter(get_collection(name).cases.values()))
                with self.assertRaises(ValueError):
                    sort_case(case)


class CollectionsTestCase(unittest.TestCase):
    """Tests over every algorithm of the library."""

    def assert_solved(self, *moves: object) -> None:
        """Check that moves solve a cube, but for the last layer turn."""
        cube = VCube()
        cube.rotate(' '.join(str(part) for part in moves if str(part)))
        cube = cube.oriented_copy('UF')

        for _ in range(4):
            if cube.is_solved:
                return
            cube.rotate('U')

        self.fail(f'{ moves } does not solve the cube')

    def test_every_member_solves_the_cube_of_its_family(self) -> None:
        """Played from its angle, a member leaves at most a U turn."""
        for step in STEPS:
            for case in get_collection(step).cases.values():
                with self.subTest(case=case.name):
                    result = sort_case(case)
                    self.assertEqual(result.strays, [])
                    self.assertEqual(
                        sum(len(f.members) for f in result.families),
                        len(case.algorithms),
                    )
                    for family in result.families:
                        for member in family.members:
                            self.assert_solved(
                                family.setup, member.angle, member.algorithm,
                            )

    def test_families_of_an_oll_show_the_same_case(self) -> None:
        """The cubes of an OLL only differ by the sides of the top."""
        for case in get_collection('OLL').cases.values():
            tops = set()
            for family in sort_case(case).families:
                cube = VCube()
                cube.rotate(family.setup)
                tops.add(''.join(
                    'U' if sticker == 'U' else '-' for sticker in cube.state
                ))
            with self.subTest(case=case.name):
                self.assertLessEqual(len(tops), 1)

    def test_shared_families(self) -> None:
        """Only the AF2L have cases doing the same thing."""
        shared = {
            step: [
                {case.code for case in cases}
                for cases in find_shared_families(
                    sort_case(case)
                    for case in get_collection(step).cases.values()
                )
            ]
            for step in STEPS
        }
        self.assertEqual(shared, {
            'F2L': [], 'OLL': [], 'PLL': [],
            'AF2L': [
                {'02', '05a'}, {'16', '10a'}, {'17', '11a'},
                {'18', '12a'}, {'22', '24'},
            ],
        })

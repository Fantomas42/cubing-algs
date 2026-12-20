"""Tests for the Case class."""
import unittest
from copy import deepcopy
from typing import cast
from unittest.mock import patch

from cubing_algs.algorithm import Algorithm
from cubing_algs.cases.case import BadmephistoData
from cubing_algs.cases.case import Case
from cubing_algs.cases.case import CaseData
from cubing_algs.cases.case import LogiqxAlgorithm
from cubing_algs.cases.case import RecognitionData
from cubing_algs.parsing import parse_moves


class TestCaseInitialization(unittest.TestCase):
    """Test Case initialization."""

    def test_init_with_valid_data(self) -> None:
        """Test Case initialization with valid data."""
        data: CaseData = {
            'name': 'OLL 01',
            'code': '01',
            'description': 'Test case',
            'aliases': ['Runway', 'Blank'],
            'arrows': '',
            'symmetry': 'double',
            'family': 'Point',
            'groups': ['OLL'],
            'status': 'OK',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 3,
            'optimal_htm': 11,
            'optimal_stm': 11,
            'probability': 0.009259259,
            'probability_label': '1/108',
            'main': "R U R' U'",
            'algorithms': ["R U R' U'", "F R U R' U' F'"],
        }

        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.method, 'CFOP')
        self.assertEqual(case.step, 'OLL')
        self.assertEqual(case.data, data)

    def test_init_with_empty_method_step(self) -> None:
        """Test Case initialization with empty method and step."""
        data: CaseData = {
            'name': 'Test',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }

        case = Case('', '', data)

        self.assertEqual(case.method, '')
        self.assertEqual(case.step, '')


class TestCaseProperties(unittest.TestCase):
    """Test Case cached properties."""

    def setUp(self) -> None:
        """Set up test case with sample data."""
        self.data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'description': 'Sune pattern',
            'aliases': ['Sune', 'Anti-Bruno'],
            'arrows': '↻U',
            'symmetry': 'single',
            'family': 'Corner',
            'groups': ['OLL', 'COLL'],
            'status': 'OK',
            'recognition': {
                'cases': [],
                'moves': ['U', 'U2', "U'"],
            },
            'optimal_cycles': 2,
            'optimal_htm': 6,
            'optimal_stm': 6,
            'probability': 0.037037037,
            'probability_label': '1/27',
            'main': "R U R' U R U2 R'",
            'algorithms': [
                "R U R' U R U2 R'",
                "L' U' L U' L' U2 L",
                "y R U R' U R U2 R'",
            ],
        }
        self.case = Case('CFOP', 'OLL', self.data)

    def test_name_property(self) -> None:
        """Test name property returns correct value."""
        self.assertEqual(self.case.name, 'OLL 27')

    def test_code_property(self) -> None:
        """Test code property returns correct value."""
        self.assertEqual(self.case.code, '27')

    def test_description_property(self) -> None:
        """Test description property returns correct value."""
        self.assertEqual(self.case.description, 'Sune pattern')

    def test_aliases_property(self) -> None:
        """Test aliases property returns correct list."""
        self.assertEqual(self.case.aliases, ['Sune', 'Anti-Bruno'])
        self.assertIsInstance(self.case.aliases, list)

    def test_arrows_property(self) -> None:
        """Test arrows property returns correct value."""
        self.assertEqual(self.case.arrows, '↻U')

    def test_symmetry_property(self) -> None:
        """Test symmetry property returns correct value."""
        self.assertEqual(self.case.symmetry, 'single')

    def test_family_property(self) -> None:
        """Test family property returns correct value."""
        self.assertEqual(self.case.family, 'Corner')

    def test_groups_property(self) -> None:
        """Test groups property returns correct list."""
        self.assertEqual(self.case.groups, ['OLL', 'COLL'])
        self.assertIsInstance(self.case.groups, list)

    def test_status_property(self) -> None:
        """Test status property returns correct value."""
        self.assertEqual(self.case.status, 'OK')

    def test_recognition_property(self) -> None:
        """Test recognition property returns correct data."""
        self.assertIsNotNone(self.case.recognition)
        recognition = cast('RecognitionData', self.case.recognition)
        self.assertIsInstance(recognition, dict)
        self.assertIn('cases', recognition)
        self.assertIn('moves', recognition)
        self.assertEqual(recognition['moves'], ['U', 'U2', "U'"])

    def test_optimal_cycles_property(self) -> None:
        """Test optimal_cycles property returns correct value."""
        self.assertEqual(self.case.optimal_cycles, 2)
        self.assertIsInstance(self.case.optimal_cycles, int)

    def test_optimal_htm_property(self) -> None:
        """Test optimal_htm property returns correct value."""
        self.assertEqual(self.case.optimal_htm, 6)
        self.assertIsInstance(self.case.optimal_htm, int)

    def test_optimal_stm_property(self) -> None:
        """Test optimal_stm property returns correct value."""
        self.assertEqual(self.case.optimal_stm, 6)
        self.assertIsInstance(self.case.optimal_stm, int)

    def test_probability_property(self) -> None:
        """Test probability property returns correct value."""
        self.assertAlmostEqual(self.case.probability, 0.037037037, places=6)
        self.assertIsInstance(self.case.probability, float)

    def test_probability_label_property(self) -> None:
        """Test probability_label property returns correct value."""
        self.assertEqual(self.case.probability_label, '1/27')


class TestCaseAlgorithmProperties(unittest.TestCase):
    """Test Case algorithm-related properties."""

    def setUp(self) -> None:
        """Set up test case with sample data."""
        self.data: CaseData = {
            'name': 'Test Case',
            'code': '01',
            'description': 'Test',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': "R U R' U'",
            'algorithms': [
                "R U R' U'",
                "F R U R' U' F'",
                'R U2 R2 F R F2 U2 F',
            ],
        }
        self.case = Case('CFOP', 'OLL', self.data)

    def test_main_algorithm_property(self) -> None:
        """Test main_algorithm property returns Algorithm."""
        main_algo = self.case.main_algorithm
        self.assertIsInstance(main_algo, Algorithm)
        self.assertEqual(str(main_algo), "R U R' U'")

    def test_algorithms_property(self) -> None:
        """Test algorithms property returns list of Algorithms."""
        algorithms = self.case.algorithms
        self.assertIsInstance(algorithms, list)
        self.assertEqual(len(algorithms), 3)

        for algo in algorithms:
            self.assertIsInstance(algo, Algorithm)

        self.assertEqual(str(algorithms[0]), "R U R' U'")
        self.assertEqual(str(algorithms[1]), "F R U R' U' F'")
        self.assertEqual(str(algorithms[2]), 'R U2 R2 F R F2 U2 F')

    def test_algorithms_property_empty_list(self) -> None:
        """Test algorithms property with empty algorithms list."""
        data: CaseData = {
            'name': 'Empty',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        algorithms = case.algorithms
        self.assertIsInstance(algorithms, list)
        self.assertEqual(len(algorithms), 0)

    def test_setup_algorithms_property(self) -> None:
        """Test setup_algorithms property returns mirrored algorithms."""
        setup_algos = self.case.setup_algorithms
        self.assertIsInstance(setup_algos, list)
        self.assertEqual(len(setup_algos), 3)

        for algo in setup_algos:
            self.assertIsInstance(algo, Algorithm)

        # Setup algorithms should be inverse (reversed and inverted) versions
        # R U R' U' inverted is U R U' R'
        self.assertEqual(str(setup_algos[0]), "U R U' R'")
        # F R U R' U' F' inverted is F U R U' R' F'
        self.assertEqual(str(setup_algos[1]), "F U R U' R' F'")
        # R U2 R2 F R F2 U2 F inverted is F' U2 F2 R' F' R2 U2 R'
        self.assertEqual(str(setup_algos[2]), "F' U2 F2 R' F' R2 U2 R'")

    def test_setup_algorithms_property_empty_list(self) -> None:
        """Test setup_algorithms property with empty algorithms list."""
        data: CaseData = {
            'name': 'Empty',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        setup_algos = case.setup_algorithms
        self.assertIsInstance(setup_algos, list)
        self.assertEqual(len(setup_algos), 0)


class TestCaseStringMethods(unittest.TestCase):
    """Test Case string representation methods."""

    def test_str_method(self) -> None:
        """Test __str__ returns correct format."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(str(case), 'Case OLL 27')

    def test_str_with_different_names(self) -> None:
        """Test __str__ with different case names."""
        data: CaseData = {
            'name': 'PLL Ja',
            'code': 'Ja',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'PLL', data)

        self.assertEqual(str(case), 'Case PLL Ja')

    def test_repr_method(self) -> None:
        """Test __repr__ returns correct format."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        expected = "Case('CFOP', 'OLL', {'name': 'OLL 27'})"
        self.assertEqual(repr(case), expected)

    def test_repr_with_different_method_step(self) -> None:
        """Test __repr__ with different method and step."""
        data: CaseData = {
            'name': 'Test Name',
            'code': '01',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('Roux', 'CMLL', data)

        expected = "Case('Roux', 'CMLL', {'name': 'Test Name'})"
        self.assertEqual(repr(case), expected)


class TestCaseOptionalProperties(unittest.TestCase):
    """Test Case optional properties (badmephisto, logiqx, sarah, two-phase)."""

    def test_badmephisto_property_present(self) -> None:
        """Test badmephisto property when data is present."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'description': 'Sune',
            'aliases': ['Sune'],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
            'badmephisto': {
                'algos': ["R U R' U R U2 R'"],
                'comment': 'Easy algorithm',
                'difficulty': 1,
                'uid': 'oll27',
            },
        }
        case = Case('CFOP', 'OLL', data)

        self.assertIsNotNone(case.badmephisto)
        badmephisto = cast('BadmephistoData', case.badmephisto)
        self.assertIn('algos', badmephisto)
        self.assertIn('comment', badmephisto)
        self.assertIn('difficulty', badmephisto)
        self.assertIn('uid', badmephisto)
        self.assertIsInstance(badmephisto['algos'][0], Algorithm)
        self.assertEqual(badmephisto['comment'], 'Easy algorithm')
        self.assertEqual(badmephisto['difficulty'], 1)
        self.assertEqual(badmephisto['uid'], 'oll27')

    def test_badmephisto_property_missing(self) -> None:
        """Test badmephisto property when data is missing."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertIsNone(case.badmephisto)

    def test_logiqx_property_present(self) -> None:
        """Test logiqx property when data is present."""
        data: CaseData = {
            'name': 'PLL Aa',
            'code': 'Aa',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
            'logiqx': [
                {
                    'algo': "x R' U R' D2 R U' R' D2 R2 x'",
                    'description': 'Standard algorithm',
                },
                {
                    'algo': "R' F R' B2 R F' R' B2 R2",
                    'description': 'Alternative',
                    'variations': [
                        {
                            'algo': "y R' F R' B2 R F' R' B2 R2 y'",
                            'description': 'With rotation',
                            'tags': ['rotation'],
                        },
                    ],
                },
            ],
        }
        case = Case('CFOP', 'PLL', data)

        self.assertIsNotNone(case.logiqx)
        logiqx = cast('list[LogiqxAlgorithm]', case.logiqx)
        self.assertIsInstance(logiqx, list)
        self.assertEqual(len(logiqx), 2)
        self.assertEqual(logiqx[0]['algo'], "x R' U R' D2 R U' R' D2 R2 x'")
        self.assertEqual(logiqx[0]['description'], 'Standard algorithm')
        self.assertEqual(logiqx[1]['algo'], "R' F R' B2 R F' R' B2 R2")
        self.assertIn('variations', logiqx[1])

    def test_logiqx_property_missing(self) -> None:
        """Test logiqx property when data is missing."""
        data: CaseData = {
            'name': 'PLL Aa',
            'code': 'Aa',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'PLL', data)

        self.assertIsNone(case.logiqx)

    def test_sarah_pll_skips_property_present(self) -> None:
        """Test sarah_pll_skips property when data is present."""
        data: CaseData = {
            'name': 'OLL 21',
            'code': '21',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
            'sarah': {
                'U': 'PLL skip',
                "U'": 'Ua perm',
                'U2': 'Ub perm',
            },
        }
        case = Case('CFOP', 'OLL', data)

        self.assertIsNotNone(case.sarah_pll_skips)
        sarah = cast('dict[str, str]', case.sarah_pll_skips)
        self.assertIsInstance(sarah, dict)
        self.assertEqual(sarah['U'], 'PLL skip')
        self.assertEqual(sarah["U'"], 'Ua perm')
        self.assertEqual(sarah['U2'], 'Ub perm')

    def test_sarah_pll_skips_property_missing(self) -> None:
        """Test sarah_pll_skips property when data is missing."""
        data: CaseData = {
            'name': 'OLL 21',
            'code': '21',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertIsNone(case.sarah_pll_skips)

    def test_two_phase_algorithms_property_present(self) -> None:
        """Test two_phase_algorithms property when data is present."""
        # Note: 'two-phase' key has hyphen, cast bypasses TypedDict
        data = cast('CaseData', {
            'name': 'OLL 27',
            'code': '27',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
            'two-phase': ["R U R' U'", "F R U R' U' F'"],
        })
        case = Case('CFOP', 'OLL', data)

        two_phase = case.two_phase_algorithms
        self.assertIsInstance(two_phase, list)
        self.assertEqual(len(two_phase), 2)
        self.assertIsInstance(two_phase[0], Algorithm)
        self.assertIsInstance(two_phase[1], Algorithm)
        self.assertEqual(str(two_phase[0]), "R U R' U'")
        self.assertEqual(str(two_phase[1]), "F R U R' U' F'")

    def test_two_phase_algorithms_property_missing(self) -> None:
        """Test two_phase_algorithms property when data is missing."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        two_phase = case.two_phase_algorithms
        self.assertIsInstance(two_phase, list)
        self.assertEqual(len(two_phase), 0)


class TestCaseEdgeCases(unittest.TestCase):
    """Test Case edge cases and boundary conditions."""

    def test_empty_aliases_list(self) -> None:
        """Test case with empty aliases list."""
        data: CaseData = {
            'name': 'No Aliases',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.aliases, [])
        self.assertIsInstance(case.aliases, list)

    def test_empty_groups_list(self) -> None:
        """Test case with empty groups list."""
        data: CaseData = {
            'name': 'No Groups',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.groups, [])
        self.assertIsInstance(case.groups, list)

    def test_zero_probability(self) -> None:
        """Test case with zero probability."""
        data: CaseData = {
            'name': 'Zero Prob',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '0',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.probability, 0.0)
        self.assertEqual(case.probability_label, '0')

    def test_high_optimal_values(self) -> None:
        """Test case with high optimal values."""
        data: CaseData = {
            'name': 'High Values',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 100,
            'optimal_htm': 50,
            'optimal_stm': 45,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.optimal_cycles, 100)
        self.assertEqual(case.optimal_htm, 50)
        self.assertEqual(case.optimal_stm, 45)

    def test_empty_recognition_data(self) -> None:
        """Test case with empty recognition data."""
        data: CaseData = {
            'name': 'Empty Recognition',
            'code': '00',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertIsNotNone(case.recognition)
        recognition = cast('RecognitionData', case.recognition)
        self.assertEqual(recognition['cases'], [])
        self.assertEqual(recognition['moves'], [])

    def test_empty_string_fields(self) -> None:
        """Test case with empty string fields."""
        data: CaseData = {
            'name': '',
            'code': '',
            'description': '',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('', '', data)

        self.assertEqual(case.name, '')
        self.assertEqual(case.code, '')
        self.assertEqual(case.description, '')
        self.assertEqual(case.arrows, '')
        self.assertEqual(case.symmetry, '')
        self.assertEqual(case.family, '')
        self.assertEqual(case.status, '')

    def test_cached_property_accessed_multiple_times(self) -> None:
        """Test cached properties return same value on multiple accesses."""
        data: CaseData = {
            'name': 'Cached Test',
            'code': '01',
            'description': 'Testing caching',
            'aliases': ['Alias1'],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 5,
            'optimal_htm': 10,
            'optimal_stm': 8,
            'probability': 0.5,
            'probability_label': '1/2',
            'main': 'R U R',
            'algorithms': ['R U R', 'F U F'],
        }
        case = Case('CFOP', 'OLL', data)

        name1 = case.name
        name2 = case.name
        self.assertIs(name1, name2)

    def test_algorithms_are_parsed_once(self) -> None:
        """Test that the copies handed out come from a single parsing."""
        data: CaseData = {
            'name': 'Parsed Test',
            'code': '01',
            'main': 'R U R',
            'algorithms': ['R U R', 'F U F'],
            'badmephisto': {
                'algos': ['R U R'],
                'comment': '',
                'difficulty': 1,
                'uid': '1',
            },
        }
        case = Case('CFOP', 'OLL', data)

        with patch(
                'cubing_algs.cases.case.parse_moves',
                wraps=parse_moves,
        ) as parse:
            for _ in range(3):
                self.assertEqual(str(case.main_algorithm), 'R U R')
                self.assertEqual(len(case.algorithms), 2)
                self.assertEqual(len(case.setup_algorithms), 2)
                self.assertIsNotNone(case.badmephisto)

        self.assertEqual(parse.call_count, 4)


class TestCaseSharesNothing(unittest.TestCase):
    """Test that modifying what a case returned never changes the case."""

    def setUp(self) -> None:
        """Build a case supplying every kind of algorithm."""
        data = {
            'name': 'Shared Test',
            'code': '01',
            'main': 'R U R',
            'algorithms': ['R U R', 'F U F'],
            'badmephisto': {
                'algos': ['R U R', 'F U F'],
                'comment': 'Comment',
                'difficulty': 1,
                'uid': '1',
            },
            'logiqx': [
                {
                    'algo': 'R U R',
                    'description': 'Main',
                    'tags': ['2H'],
                    'variations': [
                        {
                            'algo': 'F U F',
                            'description': 'Variation',
                            'tags': ['OH'],
                        },
                    ],
                },
            ],
            'sarah': [{'algo': 'R U R', 'mask': 'rob'}],
            'two-phase': ['R U R', 'F U F'],
        }
        self.case = Case('CFOP', 'OLL', cast('CaseData', data))

    def spoil(self, value: object) -> None:
        """Modify in place everything that can be, at every depth."""
        if isinstance(value, Algorithm):
            value += 'U'
        elif isinstance(value, dict):
            for item in value.values():
                self.spoil(item)
            value['algo'] = 'spoiled'
        elif isinstance(value, list):
            for item in value:
                self.spoil(item)
            value.append('spoiled')

    def test_no_property_shares_what_it_returns(self) -> None:
        """Test that the next reader gets the algorithms untouched."""
        for name in (
                'main_algorithm',
                'algorithms',
                'setup_algorithms',
                'badmephisto',
                'two_phase_algorithms',
                'logiqx',
                'sarah_pll_skips',
        ):
            with self.subTest(name=name):
                returned = getattr(self.case, name)
                expected = deepcopy(returned)

                self.spoil(returned)

                self.assertNotEqual(returned, expected)
                self.assertEqual(getattr(self.case, name), expected)

    def test_the_algorithms_do_not_spoil_the_setups(self) -> None:
        """Test that the setups derive from the case, not from a reader."""
        self.spoil(self.case.algorithms)

        self.assertEqual(
            [str(algorithm) for algorithm in self.case.setup_algorithms],
            ["R' U' R'", "F' U' F'"],
        )


class TestCasePrettyName(unittest.TestCase):
    """Test Case pretty_name property."""

    def test_pretty_name_with_aliases(self) -> None:
        """Test pretty_name includes first alias in parentheses."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'description': 'Sune pattern',
            'aliases': ['Sune', 'Anti-Bruno'],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.pretty_name, 'OLL 27 (Sune)')

    def test_pretty_name_without_aliases(self) -> None:
        """Test pretty_name returns just name when no aliases."""
        data: CaseData = {
            'name': 'OLL 01',
            'code': '01',
            'description': 'Test case',
            'aliases': [],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.pretty_name, 'OLL 01')

    def test_pretty_name_with_single_alias(self) -> None:
        """Test pretty_name with exactly one alias."""
        data: CaseData = {
            'name': 'PLL Aa',
            'code': 'Aa',
            'description': '',
            'aliases': ['Aa perm'],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'PLL', data)

        self.assertEqual(case.pretty_name, 'PLL Aa (Aa perm)')

    def test_pretty_name_with_multiple_aliases_uses_first(self) -> None:
        """Test pretty_name uses only first alias when multiple exist."""
        data: CaseData = {
            'name': 'OLL 21',
            'code': '21',
            'description': '',
            'aliases': ['Headlights', 'Bowtie', 'Bruno'],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.pretty_name, 'OLL 21 (Headlights)')

    def test_pretty_name_cached(self) -> None:
        """Test pretty_name is cached properly."""
        data: CaseData = {
            'name': 'Test',
            'code': '01',
            'description': '',
            'aliases': ['Alias'],
            'arrows': '',
            'symmetry': '',
            'family': '',
            'groups': [],
            'status': '',
            'recognition': {'cases': [], 'moves': []},
            'optimal_cycles': 0,
            'optimal_htm': 0,
            'optimal_stm': 0,
            'probability': 0.0,
            'probability_label': '',
            'main': '',
            'algorithms': [],
        }
        case = Case('CFOP', 'OLL', data)

        name1 = case.pretty_name
        name2 = case.pretty_name
        self.assertIs(name1, name2)


class TestCaseCubingFacheUrl(unittest.TestCase):
    """Test Case cubing_fache_url property."""

    def test_cubing_fache_url_oll(self) -> None:
        """Test cubing_fache_url generates correct URL for OLL case."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(
            case.cubing_fache_url,
            'https://cubing.fache.fr/OLL/27.html',
        )

    def test_cubing_fache_url_pll(self) -> None:
        """Test cubing_fache_url generates correct URL for PLL case."""
        data: CaseData = {
            'name': 'PLL Aa',
            'code': 'Aa',
        }
        case = Case('CFOP', 'PLL', data)

        self.assertEqual(
            case.cubing_fache_url,
            'https://cubing.fache.fr/PLL/Aa.html',
        )

    def test_cubing_fache_url_coll(self) -> None:
        """Test cubing_fache_url returns empty for unsupported COLL step."""
        data: CaseData = {
            'name': 'COLL AS 1',
            'code': 'AS-1',
        }
        case = Case('CFOP', 'COLL', data)

        self.assertEqual(
            case.cubing_fache_url,
            '',
        )

    def test_cubing_fache_url_cached(self) -> None:
        """Test cubing_fache_url is cached properly."""
        data: CaseData = {
            'name': 'OLL 01',
            'code': '01',
        }
        case = Case('CFOP', 'OLL', data)

        url1 = case.cubing_fache_url
        url2 = case.cubing_fache_url
        self.assertTrue(url1)
        self.assertIs(url1, url2)


class TestCaseMinimalData(unittest.TestCase):
    """Test Case instantiation with minimal data (only name and code)."""

    def test_minimal_case_instantiation(self) -> None:
        """Test creating a Case with only required fields."""
        data: CaseData = {
            'name': 'Test Case',
            'code': 'TC-1',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.name, 'Test Case')
        self.assertEqual(case.code, 'TC-1')
        self.assertEqual(case.method, 'CFOP')
        self.assertEqual(case.step, 'OLL')

    def test_minimal_case_string_defaults(self) -> None:
        """Test that optional string fields return empty strings."""
        data: CaseData = {
            'name': 'Minimal',
            'code': 'MIN',
        }
        case = Case('CFOP', 'PLL', data)

        self.assertEqual(case.description, '')
        self.assertEqual(case.arrows, '')
        self.assertEqual(case.symmetry, '')
        self.assertEqual(case.family, '')
        self.assertEqual(case.status, '')
        self.assertEqual(case.probability_label, '')

    def test_minimal_case_list_defaults(self) -> None:
        """Test that optional list fields return empty lists."""
        data: CaseData = {
            'name': 'Minimal',
            'code': 'MIN',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.aliases, [])
        self.assertEqual(case.groups, [])
        self.assertEqual(case.algorithms, [])
        self.assertEqual(case.setup_algorithms, [])
        self.assertEqual(case.two_phase_algorithms, [])

    def test_minimal_case_numeric_defaults(self) -> None:
        """Test that optional numeric fields return 0."""
        data: CaseData = {
            'name': 'Minimal',
            'code': 'MIN',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.optimal_cycles, 0)
        self.assertEqual(case.optimal_htm, 0)
        self.assertEqual(case.optimal_stm, 0)
        self.assertEqual(case.probability, 0)

    def test_minimal_case_optional_object_defaults(self) -> None:
        """Test that optional object fields return None."""
        data: CaseData = {
            'name': 'Minimal',
            'code': 'MIN',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertIsNone(case.recognition)
        self.assertIsNone(case.badmephisto)
        self.assertIsNone(case.logiqx)
        self.assertIsNone(case.sarah_pll_skips)

    def test_minimal_case_main_algorithm(self) -> None:
        """Test that main_algorithm returns empty Algorithm when missing."""
        data: CaseData = {
            'name': 'Minimal',
            'code': 'MIN',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertIsInstance(case.main_algorithm, Algorithm)
        self.assertEqual(str(case.main_algorithm), '')

    def test_minimal_case_pretty_name(self) -> None:
        """Test pretty_name with minimal data (no aliases)."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.pretty_name, 'OLL 27')

    def test_minimal_case_with_alias(self) -> None:
        """Test pretty_name includes first alias when provided."""
        data: CaseData = {
            'name': 'OLL 27',
            'code': '27',
            'aliases': ['Sune'],
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(case.pretty_name, 'OLL 27 (Sune)')

    def test_minimal_case_str_repr(self) -> None:
        """Test __str__ and __repr__ with minimal data."""
        data: CaseData = {
            'name': 'Test Case',
            'code': 'TC-1',
        }
        case = Case('CFOP', 'OLL', data)

        self.assertEqual(str(case), 'Case Test Case')
        self.assertEqual(
            repr(case),
            "Case('CFOP', 'OLL', {'name': 'Test Case'})",
        )

    def test_minimal_case_cubing_fache_url(self) -> None:
        """Test cubing_fache_url works with minimal data."""
        data: CaseData = {
            'name': 'F2L Case',
            'code': 'F2L-1',
        }
        case = Case('CFOP', 'F2L', data)

        self.assertEqual(
            case.cubing_fache_url,
            'https://cubing.fache.fr/F2L/F2L-1.html',
        )

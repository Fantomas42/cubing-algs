"""
Tests for algorithm structure analysis.

The golden fixture was generated from the structure search it was
rewritten from: the main algorithm of every case, random scrambles and
random nested structures, analyzed by cubing_algs/structure.py at 3be3e6f.
Two entries were regenerated when the search was bounded (SEC-004). In one
of 92 moves, setups being capped at 20 moves, a setup of 20 moves now stands
where one of 21 was found. In one of 150 moves, actions being capped at 60
moves, five structures stand where a single commutator was found, the second
part of which had 74 moves.
"""
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from cubing_algs.algorithm import Algorithm
from cubing_algs.structure import EFFICIENCY_EXCELLENT_AVG_MOVES
from cubing_algs.structure import EFFICIENCY_EXCELLENT_RATIO
from cubing_algs.structure import EFFICIENCY_FAIR_AVG_MOVES
from cubing_algs.structure import EFFICIENCY_GOOD_AVG_MOVES
from cubing_algs.structure import EFFICIENCY_GOOD_RATIO
from cubing_algs.structure import LONG_ALGO_MIN_SCORE
from cubing_algs.structure import MAX_ACTION_LENGTH
from cubing_algs.structure import MAX_SETUP_LENGTH
from cubing_algs.structure import MoveIndex
from cubing_algs.structure import Structure
from cubing_algs.structure import build_move_index
from cubing_algs.structure import build_structure
from cubing_algs.structure import calculate_efficiency_rating
from cubing_algs.structure import calculate_max_setup_length
from cubing_algs.structure import calculate_min_score
from cubing_algs.structure import calculate_nesting_depth
from cubing_algs.structure import classify_commutator
from cubing_algs.structure import classify_conjugate
from cubing_algs.structure import compress
from cubing_algs.structure import compress_recursive
from cubing_algs.structure import compute_structure
from cubing_algs.structure import compute_structure_stats
from cubing_algs.structure import count_all_structures
from cubing_algs.structure import detect_move_cancellations
from cubing_algs.structure import detect_structures
from cubing_algs.structure import find_commutator
from cubing_algs.structure import full_score_action_length
from cubing_algs.structure import inverse_at
from cubing_algs.structure import inverse_sequence
from cubing_algs.structure import score_structure
from cubing_algs.transform.timing import time_moves

FIXTURES = Path(__file__).parent / 'fixtures' / 'structure_golden.json'
GOLDEN = json.loads(FIXTURES.read_text())['algorithms']

COUNTS = (
    'total_structures', 'conjugate_count', 'commutator_count',
    'max_nesting_depth', 'nested_structure_count',
)


class SimpleConjugatesTestCase(unittest.TestCase):
    """Tests for simple conjugate detection."""

    def test_basic_conjugate(self) -> None:
        """Test basic conjugate."""
        algo = Algorithm.parse_moves("R U R'")
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'conjugate')
        self.assertEqual(str(structures[0].setup), 'R')
        self.assertEqual(str(structures[0].action), 'U')

    def test_conjugate_with_longer_setup(self) -> None:
        """Test conjugate with longer setup."""
        algo = Algorithm.parse_moves("R U R U' U R' U'")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)
        self.assertTrue(
            any(s.type in {'conjugate', 'commutator'} for s in structures),
        )

    def test_conjugate_with_longer_action(self) -> None:
        """Test conjugate with longer action."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'conjugate')
        self.assertEqual(str(structures[0].setup), 'F')
        self.assertEqual(str(structures[0].action), "R U R' U'")

    def test_conjugate_double_setup(self) -> None:
        """Test conjugate double setup."""
        algo = Algorithm.parse_moves('R2 U R2')
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'conjugate')
        self.assertEqual(str(structures[0].setup), 'R2')
        self.assertEqual(str(structures[0].action), 'U')

    def test_conjugate_prime_setup(self) -> None:
        """Test conjugate prime setup."""
        algo = Algorithm.parse_moves("R' U R")
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'conjugate')
        self.assertEqual(str(structures[0].setup), "R'")
        self.assertEqual(str(structures[0].action), 'U')


class SimpleCommutatorsTestCase(unittest.TestCase):
    """Tests for simple commutator detection."""

    def test_basic_commutator(self) -> None:
        """Test basic commutator."""
        algo = Algorithm.parse_moves("R U R' U'")
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')
        self.assertEqual(str(structures[0].setup), 'R')
        self.assertEqual(str(structures[0].action), 'U')

    def test_commutator_longer_parts(self) -> None:
        """Test commutator longer parts."""
        algo = Algorithm.parse_moves("R U R' U' R U' R' U")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)

    def test_commutator_niklas(self) -> None:
        """Test commutator niklas."""
        algo = Algorithm.parse_moves("R U' L' U R' U' L U")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)
        self.assertTrue(any(s.type == 'commutator' for s in structures))

    def test_commutator_double_moves(self) -> None:
        """Test commutator double moves."""
        algo = Algorithm.parse_moves("R2 U R2 U'")
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')
        self.assertEqual(str(structures[0].setup), 'R2')
        self.assertEqual(str(structures[0].action), 'U')


class NestedStructuresTestCase(unittest.TestCase):
    """Tests for nested structure detection."""

    def test_conjugate_with_commutator_action(self) -> None:
        """Test conjugate with commutator action."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        compressed = compress(algo, min_score=0)

        self.assertIn('[', compressed)

    def test_commutator_with_conjugate_parts(self) -> None:
        """Test commutator with conjugate parts."""
        algo = Algorithm.parse_moves("R U R' D R U' R' D'")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)

    def test_repeated_commutator(self) -> None:
        """Test repeated commutator."""
        algo = Algorithm.parse_moves("R U R' U' R U R' U'")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)

    def test_double_nested_conjugate(self) -> None:
        """Test double nested conjugate."""
        algo = Algorithm.parse_moves("R U D U' R'")
        compressed = compress(algo, min_score=0)

        self.assertTrue('[' in compressed or len(compressed) > 0)


class ComplexAlgorithmsTestCase(unittest.TestCase):
    """Tests for complex algorithm structure detection."""

    def test_sexy_move(self) -> None:
        """Test sexy move."""
        algo = Algorithm.parse_moves("R U R' U'")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')
        compressed = compress(algo, min_score=0)
        self.assertIn('[', compressed)
        self.assertIn(']', compressed)

    def test_sledgehammer(self) -> None:
        """Test sledgehammer."""
        algo = Algorithm.parse_moves("R' F R F'")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')
        compressed = compress(algo, min_score=0)
        self.assertIn('[', compressed)
        self.assertIn(']', compressed)

    def test_t_perm(self) -> None:
        """Test t perm."""
        algo = Algorithm.parse_moves("R U R' U' R' F R2 U' R' U' R U R' F'")
        compressed = compress(algo, min_score=5)

        self.assertGreater(len(compressed), 0)

    def test_sune(self) -> None:
        """Test sune."""
        algo = Algorithm.parse_moves("R U R' U R U2 R'")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)

    def test_y_perm(self) -> None:
        """Test y perm."""
        algo = Algorithm.parse_moves(
            "F R U' R' U' R U R' F' R U R' U' R' F R F'",
        )
        compressed = compress(algo, min_score=5)

        self.assertGreater(len(compressed), 0)

    def test_jb_perm(self) -> None:
        """Test jb perm."""
        algo = Algorithm.parse_moves("R U R' F' R U R' U' R' F R2 U' R'")
        compressed = compress(algo, min_score=5)
        self.assertGreater(len(compressed), 0)


class CompressionQualityTestCase(unittest.TestCase):
    """Tests for compression quality metrics."""

    def test_no_false_positives(self) -> None:
        """Test no false positives."""
        algo = Algorithm.parse_moves('R U F D L B')
        structures = detect_structures(algo, min_score=5)

        self.assertEqual(len(structures), 0)

    def test_compression_shorter(self) -> None:
        """Test compression shorter."""
        test_cases = [
            "R U R'",
            "R U R' U'",
            "F R U R' U' F'",
            "R U' L' U R' U' L U",
        ]

        for moves in test_cases:
            with self.subTest(moves=moves):
                algo = Algorithm.parse_moves(moves)
                compressed = compress(algo, min_score=0)

                self.assertGreater(len(compressed), 0)

    def test_score_quality(self) -> None:
        """Test score quality."""
        algo1 = Algorithm.parse_moves("F R U R' U' F'")
        structures1 = detect_structures(algo1, min_score=0)

        algo2 = Algorithm.parse_moves("R U R'")
        structures2 = detect_structures(algo2, min_score=0)

        self.assertGreater(structures1[0].score, structures2[0].score)


class EdgeCasesTestCase(unittest.TestCase):
    """Tests for edge cases in structure detection."""

    def test_empty_algorithm(self) -> None:
        """Test empty algorithm."""
        algo = Algorithm([])
        structures = detect_structures(algo)

        self.assertEqual(len(structures), 0)
        self.assertEqual(compress(algo), '')

    def test_single_move(self) -> None:
        """Test single move."""
        algo = Algorithm.parse_moves('R')
        structures = detect_structures(algo)

        self.assertEqual(len(structures), 0)
        self.assertEqual(compress(algo), 'R')

    def test_two_moves(self) -> None:
        """Test two moves."""
        algo = Algorithm.parse_moves('R U')
        structures = detect_structures(algo)

        self.assertEqual(len(structures), 0)

    def test_max_setup_length(self) -> None:
        """Test max setup length."""
        algo = Algorithm.parse_moves("R U F D L B R' U' F' D' L' B'")
        structures1 = detect_structures(algo, max_setup_len=3)
        structures2 = detect_structures(algo, max_setup_len=10)

        self.assertGreaterEqual(len(structures2), len(structures1))

    def test_min_score_filter(self) -> None:
        """Test min score filter."""
        algo = Algorithm.parse_moves("R U R' U'")
        structures_low = detect_structures(algo, min_score=0)
        structures_high = detect_structures(algo, min_score=50)

        self.assertLessEqual(len(structures_high), len(structures_low))

    def test_non_overlapping(self) -> None:
        """Test non overlapping."""
        algo = Algorithm.parse_moves("R U R' U' F D F' D'")
        structures = detect_structures(algo, min_score=0)

        for i, s1 in enumerate(structures):
            for s2 in structures[i + 1:]:
                self.assertTrue(s1.end <= s2.start or s1.start >= s2.end)


class CompressTestCase(unittest.TestCase):
    """Tests for structure compression."""

    def test_compress_basic(self) -> None:
        """Test compress basic."""
        algo = Algorithm.parse_moves("R U R' U'")
        result = compress(algo, min_score=0)

        self.assertIn('[', result)
        self.assertIn(',', result)
        self.assertIn(']', result)

    def test_compress_conjugate(self) -> None:
        """Test compress conjugate."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        result = compress(algo, min_score=0)

        self.assertIn('[', result)
        self.assertIn(']', result)

    def test_compress_with_extra_moves(self) -> None:
        """Test compress with extra moves."""
        algo = Algorithm.parse_moves("D R U R' U' D'")
        result = compress(algo, min_score=0)

        self.assertGreater(len(result), 0)
        self.assertTrue('D' in result or '[' in result)

    def test_compress_multiple_structures(self) -> None:
        """Test compress multiple structures."""
        algo = Algorithm.parse_moves("R U R' U' F D F' D'")
        result = compress(algo, min_score=0)

        self.assertIn('[', result)


class StructureDataclassTestCase(unittest.TestCase):
    """Tests for structure data class."""

    def test_structure_optional_fields(self) -> None:
        """What is not told of a structure claims nothing."""
        struct = Structure(
            type='conjugate',
            setup=Algorithm.parse_moves('R'),
            action=Algorithm.parse_moves('U'),
            start=0,
            end=3,
            score=10.0,
            classification='simple',
        )

        self.assertFalse(struct.has_cancellations)
        self.assertEqual(struct.move_count, 0)
        self.assertFalse(struct.is_pure)

    def test_structure_str_conjugate(self) -> None:
        """Test structure str conjugate."""
        setup = Algorithm.parse_moves('R')
        action = Algorithm.parse_moves('U')
        struct = Structure(
            type='conjugate',
            setup=setup,
            action=action,
            start=0,
            end=3,
            score=10.0,
            classification='simple',
        )

        self.assertEqual(str(struct), '[R: U]')

    def test_structure_str_commutator(self) -> None:
        """Test structure str commutator."""
        setup = Algorithm.parse_moves('R')
        action = Algorithm.parse_moves('U')
        struct = Structure(
            type='commutator',
            setup=setup,
            action=action,
            start=0,
            end=4,
            score=10.0,
            classification='A9',
        )

        self.assertEqual(str(struct), '[R, U]')


class RealWorldExamplesTestCase(unittest.TestCase):
    """Tests with real-world algorithm examples."""

    def test_f2l_pair_1(self) -> None:
        """Test f2l pair 1."""
        algo = Algorithm.parse_moves("U R U' R'")
        compressed = compress(algo, min_score=0)

        self.assertGreater(len(compressed), 0)

    def test_f2l_pair_2(self) -> None:
        """Test f2l pair 2."""
        algo = Algorithm.parse_moves("R U R' U' R U R'")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)

    def test_oll_algorithm(self) -> None:
        """Test oll algorithm."""
        algo = Algorithm.parse_moves("R U2 R' U' R U' R'")
        compressed = compress(algo, min_score=5)

        self.assertGreater(len(compressed), 0)

    def test_edge_flip(self) -> None:
        """Test edge flip."""
        algo = Algorithm.parse_moves("M U M' U'")
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')

    def test_corner_twist(self) -> None:
        """Test corner twist."""
        algo = Algorithm.parse_moves("R' D' R D R' D' R D")
        structures = detect_structures(algo, min_score=0)

        self.assertGreaterEqual(len(structures), 1)


class ComputeStructureTestCase(unittest.TestCase):
    """Tests for structure computation."""

    def test_compute_structure_basic(self) -> None:
        """Test compute structure basic."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertEqual(struct.original, "R U R' U'")
        self.assertEqual(struct.original_length, 4)
        self.assertGreaterEqual(struct.total_structures, 1)
        self.assertGreaterEqual(struct.commutator_count, 1)

    def test_detect_structures_timed(self) -> None:
        """
        Test that detect_structures is safe when called directly.

        It is public API: compute_structure is not the only entry point.
        """
        algo = Algorithm.parse_moves("R U R' U'")
        timed = algo.transform(time_moves(150))

        self.assertEqual(
            len(detect_structures(timed, None, None)),
            len(detect_structures(algo, None, None)),
        )

    def test_compute_structure_timed(self) -> None:
        """Test that timed moves do not prevent structure detection."""
        algo = Algorithm.parse_moves("R@0 U@150 R'@300 U'@450")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.total_structures, 1)
        self.assertGreaterEqual(struct.commutator_count, 1)

    def test_timing_does_not_change_structure_analysis(self) -> None:
        """
        Test that timing an algorithm leaves the analysis untouched.

        Move equality includes timestamps, so the inverse-sequence
        lookups behind structure detection silently find nothing on
        timed algorithms unless timing is dropped first.
        """
        algo = Algorithm.parse_moves("R U R' U' R' F R F'")
        timed = algo.transform(time_moves(150))

        self.assertEqual(compute_structure(timed), compute_structure(algo))

    def test_compute_structure_timed_reports_untimed_original(self) -> None:
        """Test that the reported original notation drops the timing."""
        algo = Algorithm.parse_moves("R@0 U@150 R'@300 U'@450")
        struct = compute_structure(algo, min_score=0)

        self.assertEqual(struct.original, "R U R' U'")
        self.assertEqual(struct.original_length, 4)

    def test_compute_structure_empty(self) -> None:
        """Test compute structure empty."""
        algo = Algorithm([])
        struct = compute_structure(algo)

        self.assertEqual(struct.original, '')
        self.assertEqual(struct.compressed, '')
        self.assertEqual(struct.total_structures, 0)
        self.assertEqual(struct.conjugate_count, 0)
        self.assertEqual(struct.commutator_count, 0)
        self.assertEqual(struct.original_length, 0)
        self.assertEqual(struct.compression_ratio, 0.0)

    def test_compute_structure_no_structure(self) -> None:
        """Test compute structure no structure."""
        algo = Algorithm.parse_moves('R U F')
        struct = compute_structure(algo, min_score=50)

        self.assertEqual(struct.total_structures, 0)
        self.assertEqual(struct.uncovered_moves, 3)
        self.assertEqual(struct.coverage_ratio, 0.0)

    def test_compute_structure_conjugate(self) -> None:
        """Test compute structure conjugate."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.total_structures, 1)
        self.assertGreaterEqual(struct.conjugate_count, 1)
        self.assertIn('[', struct.compressed)
        self.assertIn(':', struct.compressed)

    def test_compute_structure_commutator(self) -> None:
        """Test compute structure commutator."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.total_structures, 1)
        self.assertGreaterEqual(struct.commutator_count, 1)
        self.assertIn('[', struct.compressed)
        self.assertIn(',', struct.compressed)

    def test_compute_structure_compression_ratio(self) -> None:
        """Test compute structure compression ratio."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.compression_ratio, 0.0)
        self.assertLessEqual(struct.compression_ratio, 1.0)

    def test_compute_structure_scores(self) -> None:
        """Test compute structure scores."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        if struct.total_structures > 0:
            self.assertGreater(struct.average_structure_score, 0.0)
            self.assertGreater(struct.best_structure_score, 0.0)
            self.assertGreaterEqual(
                struct.best_structure_score,
                struct.average_structure_score,
            )

    def test_compute_structure_setup_action_lengths(self) -> None:
        """Test compute structure setup action lengths."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        if struct.total_structures > 0:
            self.assertGreaterEqual(struct.shortest_setup_length, 1)
            self.assertGreaterEqual(
                struct.longest_setup_length,
                struct.shortest_setup_length,
            )
            self.assertGreaterEqual(
                struct.average_setup_length,
                struct.shortest_setup_length,
            )
            self.assertLessEqual(
                struct.average_setup_length,
                struct.longest_setup_length,
            )

            self.assertGreaterEqual(struct.shortest_action_length, 1)
            self.assertGreaterEqual(
                struct.longest_action_length,
                struct.shortest_action_length,
            )
            self.assertGreaterEqual(
                struct.average_action_length,
                struct.shortest_action_length,
            )
            self.assertLessEqual(
                struct.average_action_length,
                struct.longest_action_length,
            )

    def test_compute_structure_coverage(self) -> None:
        """Test compute structure coverage."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.coverage_ratio, 0.0)
        self.assertLessEqual(struct.coverage_ratio, 1.0)
        self.assertGreaterEqual(struct.uncovered_moves, 0)
        self.assertLessEqual(struct.uncovered_moves, struct.original_length)

    def test_compute_structure_nesting(self) -> None:
        """Test compute structure nesting."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.max_nesting_depth, 0)
        self.assertGreaterEqual(struct.nested_structure_count, 0)

    def test_compute_structure_structures_list(self) -> None:
        """Test compute structure structures list."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertEqual(len(struct.structures), struct.total_structures)
        if struct.total_structures > 0:
            for s in struct.structures:
                self.assertIn(s.type, ('conjugate', 'commutator'))
                self.assertGreaterEqual(len(s.setup), 1)
                self.assertGreaterEqual(len(s.action), 1)
                self.assertGreater(s.score, 0.0)

    def test_algorithm_structure_property(self) -> None:
        """Test algorithm structure property."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = algo.structure

        self.assertTrue(hasattr(struct, 'original'))
        self.assertTrue(hasattr(struct, 'compressed'))
        self.assertTrue(hasattr(struct, 'total_structures'))
        self.assertEqual(struct.original, "R U R' U'")

    def test_structure_t_perm(self) -> None:
        """Test structure t perm."""
        algo = Algorithm.parse_moves("R U R' U' R' F R2 U' R' U' R U R' F'")
        struct = compute_structure(algo, min_score=5)

        self.assertEqual(struct.original_length, 14)
        self.assertGreaterEqual(struct.total_structures, 0)
        self.assertIsNotNone(struct.compressed)

    def test_structure_count_accuracy(self) -> None:
        """Test structure count accuracy."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertEqual(struct.total_structures, (
            struct.conjugate_count + struct.commutator_count
        ))

    def test_structure_multiple_patterns(self) -> None:
        """Test structure multiple patterns."""
        algo = Algorithm.parse_moves("R U R' U' F D F' D'")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.total_structures, 1)
        if struct.total_structures > 1:
            for i, s1 in enumerate(struct.structures):
                for s2 in struct.structures[i + 1:]:
                    self.assertTrue(s1.end <= s2.start or s1.start >= s2.end)


class StructureClassificationsTestCase(unittest.TestCase):
    """Tests for structure classification."""

    def test_pure_commutator_detection(self) -> None:
        """Test pure commutator detection."""
        algo = Algorithm.parse_moves("R U R' U' R U R' U'")
        struct = compute_structure(algo, min_score=0)

        if struct.total_structures > 0:
            has_pure = any(s.is_pure for s in struct.structures)
            if has_pure:
                self.assertGreaterEqual(struct.pure_commutator_count, 1)

    def test_classification_fields(self) -> None:
        """Test classification fields."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        if struct.total_structures > 0:
            for s in struct.structures:
                self.assertIsInstance(s.classification, str)
                self.assertGreater(s.move_count, 0)
                self.assertIsInstance(s.has_cancellations, bool)
                self.assertIsInstance(s.is_pure, bool)

    def test_nested_conjugate_detection(self) -> None:
        """Test nested conjugate detection."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        if struct.total_structures > 0:
            self.assertIsInstance(struct.nested_conjugate_count, int)

    def test_simple_conjugate_detection(self) -> None:
        """Test simple conjugate detection."""
        algo = Algorithm.parse_moves("R U R'")
        struct = compute_structure(algo, min_score=0)

        if struct.total_structures > 0:
            self.assertIsInstance(struct.simple_conjugate_count, int)

    def test_cancellation_detection(self) -> None:
        """Test cancellation detection."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertIsInstance(struct.structures_with_cancellations, int)
        self.assertGreaterEqual(struct.structures_with_cancellations, 0)

    def test_efficiency_rating(self) -> None:
        """Test efficiency rating."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertIn(struct.efficiency_rating, [
            'N/A', 'Excellent', 'Good', 'Fair', 'Poor',
        ])

    def test_average_move_count(self) -> None:
        """Test average move count."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertIsInstance(struct.average_move_count, float)
        if struct.total_structures > 0:
            self.assertGreater(struct.average_move_count, 0)

    def test_new_structure_data_fields(self) -> None:
        """Test new structure data fields."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        self.assertTrue(hasattr(struct, 'pure_commutator_count'))
        self.assertTrue(hasattr(struct, 'a9_commutator_count'))
        self.assertTrue(hasattr(struct, 'nested_conjugate_count'))
        self.assertTrue(hasattr(struct, 'simple_conjugate_count'))
        self.assertTrue(hasattr(struct, 'structures_with_cancellations'))
        self.assertTrue(hasattr(struct, 'average_move_count'))
        self.assertTrue(hasattr(struct, 'efficiency_rating'))

    def test_structure_object_new_fields(self) -> None:
        """Test structure object new fields."""
        algo = Algorithm.parse_moves("R U R' U'")
        structures = detect_structures(algo, min_score=0)

        if structures:
            s = structures[0]
            self.assertTrue(hasattr(s, 'classification'))
            self.assertTrue(hasattr(s, 'has_cancellations'))
            self.assertTrue(hasattr(s, 'move_count'))
            self.assertTrue(hasattr(s, 'is_pure'))


class NestedStructureCountingTestCase(unittest.TestCase):
    """Test that nested structures are correctly counted."""

    def test_nested_structures_counted_t_perm(self) -> None:
        """T-Perm has nested conjugates that should be counted."""
        algo = Algorithm.parse_moves("R U R' F' R U R' U' R' F R2 U' R'")

        # With min_score=3.0, structures with nesting are detected
        struct = compute_structure(algo, min_score=3.0)
        # The compressed form shows nested structures like:
        # [R: [U: [R': F'] U R']] F R2 U' R'
        # Optimizations may find different valid decompositions
        # (e.g., 2-3 structures)
        # At minimum, we expect multiple nested conjugates
        self.assertGreaterEqual(struct.total_structures, 2)
        self.assertGreaterEqual(struct.conjugate_count, 2)
        self.assertEqual(struct.commutator_count, 0)

        # With higher min_score=5.0, structures still meet the threshold
        # (the bug fix now correctly counts nested structures)
        struct_filtered = compute_structure(algo, min_score=5.0)
        self.assertGreaterEqual(struct_filtered.total_structures, 2)
        self.assertGreaterEqual(struct_filtered.conjugate_count, 2)

    def test_nested_structures_counted_sexy_f(self) -> None:
        """F [R, U] F' counts outer conjugate and inner commutator."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        # This should detect:
        # 1. Outer conjugate [F: R U R' U']
        # 2. Inner commutator [R, U] within the action
        self.assertGreaterEqual(struct.total_structures, 2)
        self.assertGreaterEqual(struct.conjugate_count, 1)
        self.assertGreaterEqual(struct.commutator_count, 1)

    def test_simple_structure_count_matches(self) -> None:
        """Simple algorithms without nesting: count = len(structures)."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        # Simple commutator, no nesting
        self.assertEqual(struct.total_structures, len(struct.structures))
        self.assertEqual(struct.total_structures, 1)
        self.assertEqual(struct.commutator_count, 1)
        self.assertEqual(struct.conjugate_count, 0)

    def test_total_equals_sum_of_types(self) -> None:
        """Total structures should equal sum of conjugates and commutators."""
        test_cases = [
            "R U R' U'",  # Simple commutator
            "F R U R' U' F'",  # Nested
            "R U R' F' R U R' U' R' F R2 U' R'",  # T-Perm with nesting
        ]

        for moves in test_cases:
            with self.subTest(moves=moves):
                algo = Algorithm.parse_moves(moves)
                struct = compute_structure(algo, min_score=0)

                self.assertEqual(
                    struct.total_structures,
                    struct.conjugate_count + struct.commutator_count,
                    f'Total should equal sum for: {moves}',
                )


class HelperFunctionTestCase(unittest.TestCase):
    """Test helper functions for structure detection."""

    def test_calculate_max_setup_length_short_algo(self) -> None:
        """Test max setup length for very short algorithms."""
        # For algo of length 3, max setup should be 2 (minimum)
        self.assertEqual(calculate_max_setup_length(3), 2)
        self.assertEqual(calculate_max_setup_length(4), 2)
        self.assertEqual(calculate_max_setup_length(5), 2)

    def test_calculate_max_setup_length_medium_algo(self) -> None:
        """Test max setup length for medium algorithms."""
        # For algo of length 9, max setup should be 3
        self.assertEqual(calculate_max_setup_length(9), 3)
        # For algo of length 12, max setup should be 4
        self.assertEqual(calculate_max_setup_length(12), 4)

    def test_calculate_max_setup_length_long_algo(self) -> None:
        """Test max setup length for long algorithms."""
        # For algo of length 30, max setup should be 10
        self.assertEqual(calculate_max_setup_length(30), 10)

    def test_calculate_max_setup_length_capped(self) -> None:
        """Test max setup length stops growing with very long algorithms."""
        self.assertEqual(calculate_max_setup_length(60), 20)
        self.assertEqual(calculate_max_setup_length(1600), 20)

    def test_calculate_max_setup_length_boundary(self) -> None:
        """Test boundary cases for max setup length."""
        # Length 0 should still return minimum
        self.assertEqual(calculate_max_setup_length(0), 2)
        # Length 1 should still return minimum
        self.assertEqual(calculate_max_setup_length(1), 2)

    def test_calculate_min_score_short_algo(self) -> None:
        """Test min score for short algorithms."""
        # Algorithms < 6 moves should have very low threshold
        self.assertEqual(calculate_min_score(3), 0.1)
        self.assertEqual(calculate_min_score(5), 0.1)

    def test_calculate_min_score_medium_algo(self) -> None:
        """Test min score for medium algorithms."""
        # Algorithms 6-12 moves should have medium threshold
        self.assertEqual(calculate_min_score(6), 3.0)
        self.assertEqual(calculate_min_score(10), 3.0)
        self.assertEqual(calculate_min_score(12), 3.0)

    def test_calculate_min_score_long_algo(self) -> None:
        """Test min score for long algorithms."""
        # Algorithms > 12 moves should have high threshold
        self.assertEqual(calculate_min_score(13), 5.0)
        self.assertEqual(calculate_min_score(20), 5.0)

    def test_calculate_min_score_boundary(self) -> None:
        """Test boundary cases for min score."""
        # Test exact boundary values
        self.assertEqual(calculate_min_score(0), 0.1)
        self.assertEqual(calculate_min_score(6), 3.0)
        self.assertEqual(calculate_min_score(12), 3.0)
        self.assertEqual(calculate_min_score(13), 5.0)

    def test_inverse_sequence_basic(self) -> None:
        """Test inverse sequence for basic algorithm."""
        algo = Algorithm.parse_moves('R U')
        inverse = inverse_sequence(algo)

        self.assertEqual(str(inverse), "U' R'")

    def test_inverse_sequence_complex(self) -> None:
        """Test inverse sequence for complex algorithm."""
        algo = Algorithm.parse_moves("R U R' U'")
        inverse = inverse_sequence(algo)

        self.assertEqual(str(inverse), "U R U' R'")

    def test_inverse_sequence_double_moves(self) -> None:
        """Test inverse sequence with double moves."""
        algo = Algorithm.parse_moves('R2 U2')
        inverse = inverse_sequence(algo)

        self.assertEqual(str(inverse), 'U2 R2')

    def test_inverse_sequence_empty(self) -> None:
        """Test inverse of empty algorithm."""
        algo = Algorithm([])
        inverse = inverse_sequence(algo)

        self.assertEqual(len(inverse), 0)

    def test_detect_move_cancellations_same_face(self) -> None:
        """Test cancellation detection for same face moves."""
        algo1 = Algorithm.parse_moves('R')
        algo2 = Algorithm.parse_moves("R'")

        self.assertTrue(detect_move_cancellations(algo1, algo2))

    def test_detect_move_cancellations_different_face(self) -> None:
        """Test no cancellation for different face moves."""
        algo1 = Algorithm.parse_moves('R')
        algo2 = Algorithm.parse_moves('U')

        self.assertFalse(detect_move_cancellations(algo1, algo2))

    def test_detect_move_cancellations_empty_first(self) -> None:
        """Test cancellation detection with empty first sequence."""
        algo1 = Algorithm([])
        algo2 = Algorithm.parse_moves('R')

        self.assertFalse(detect_move_cancellations(algo1, algo2))

    def test_detect_move_cancellations_empty_second(self) -> None:
        """Test cancellation detection with empty second sequence."""
        algo1 = Algorithm.parse_moves('R')
        algo2 = Algorithm([])

        self.assertFalse(detect_move_cancellations(algo1, algo2))

    def test_detect_move_cancellations_both_empty(self) -> None:
        """Test cancellation detection with both sequences empty."""
        algo1 = Algorithm([])
        algo2 = Algorithm([])

        self.assertFalse(detect_move_cancellations(algo1, algo2))

    def test_detect_move_cancellations_double_move(self) -> None:
        """Test cancellation detection with double moves."""
        algo1 = Algorithm.parse_moves('R2')
        algo2 = Algorithm.parse_moves('R')

        # Should detect same face
        self.assertTrue(detect_move_cancellations(algo1, algo2))


class ClassifyCommutatorTestCase(unittest.TestCase):
    """Test commutator classification system."""

    def test_classify_pure_commutator(self) -> None:
        """Test classification of pure 8-move commutator (2+2+2+2)."""
        setup = Algorithm.parse_moves('R U')
        action = Algorithm.parse_moves('F D')

        classification = classify_commutator(setup, action)
        self.assertEqual(classification, 'pure')

    def test_classify_a9_commutator_with_cancellation(self) -> None:
        """Test classification of A9 (10 moves with cancellation)."""
        # This would be 10 moves (2+3+2+3) with actual cancellation
        # Setup ends with R, action starts with R -> cancellation
        setup = Algorithm.parse_moves('U R')
        action = Algorithm.parse_moves('R F D')

        classification = classify_commutator(setup, action)
        # Total moves = 2*2 + 3*2 = 10, has cancellation at R/R
        self.assertEqual(classification, 'A9')

    def test_classify_orthogonal_commutator(self) -> None:
        """Test classification of orthogonal 10-move without cancellation."""
        # 10 moves total (2+3+2+3), no cancellation
        setup = Algorithm.parse_moves('R U')
        action = Algorithm.parse_moves('F D L')

        classification = classify_commutator(setup, action)
        self.assertEqual(classification, 'orthogonal')

    def test_classify_extended_commutator(self) -> None:
        """Test classification of extended commutator (>10 moves)."""
        setup = Algorithm.parse_moves('R U F')
        action = Algorithm.parse_moves('D L B')

        classification = classify_commutator(setup, action)
        # Total moves = 3*2 + 3*2 = 12 moves
        self.assertEqual(classification, 'extended')

    def test_classify_commutator_other(self) -> None:
        """Test classification of other commutator types."""
        # Less than 8 moves
        setup = Algorithm.parse_moves('R')
        action = Algorithm.parse_moves('U')

        classification = classify_commutator(setup, action)
        # Total moves = 1*2 + 1*2 = 4 moves (not pure, not 10)
        self.assertEqual(classification, 'other')

    def test_classify_commutator_a_prime_b_prime_cancellation(self) -> None:
        """
        Test that cancellation at the A'|B' boundary is detected.

        [U F, R L U'] = U F R L U' F' U' | U L' R'  (10 moves)
        Boundaries:
          A|B : last(A)=F,  first(B)=R  → no cancellation  (different faces)
          B|A': last(B)=U', first(A')=F' → no cancellation  (different faces)
          A'|B': last(A')=U', first(B')=U → cancellation    (same face: U)
        Without the A'|B' check this is misclassified as 'orthogonal'.
        """
        setup = Algorithm.parse_moves('U F')
        action = Algorithm.parse_moves("R L U'")

        classification = classify_commutator(setup, action)
        self.assertEqual(classification, 'A9')

    def test_build_commutator_has_cancellations_a_prime_b_prime(self) -> None:
        """
        Test that a commutator structure has cancellations at A'|B'.

        Same commutator as above: the Structure.has_cancellations field must
        be True even when the only cancellation is at A'|B'.
        """
        algo = Algorithm.parse_moves("U F R L U' F' U' U L' R'")
        candidate = find_commutator(build_move_index(algo), 0, max_part_len=4)

        self.assertIsNotNone(candidate)
        assert candidate is not None  # ruff: ignore[assert]
        self.assertTrue(build_structure(algo, candidate).has_cancellations)


class ClassifyConjugateTestCase(unittest.TestCase):
    """Test conjugate classification system."""

    def test_classify_simple_conjugate(self) -> None:
        """Test classification of simple conjugate (1-2 move setup)."""
        setup = Algorithm.parse_moves('R')
        action = Algorithm.parse_moves('U D F')

        classification = classify_conjugate(setup, action)
        self.assertEqual(classification, 'simple')

    def test_classify_simple_conjugate_two_moves(self) -> None:
        """Test classification of simple conjugate with 2-move setup."""
        setup = Algorithm.parse_moves('R U')
        action = Algorithm.parse_moves('F D L')

        classification = classify_conjugate(setup, action)
        self.assertEqual(classification, 'simple')

    def test_classify_nested_conjugate(self) -> None:
        """Test classification of nested conjugate."""
        setup = Algorithm.parse_moves('F')
        # Action contains a commutator [R, U]
        action = Algorithm.parse_moves("R U R' U'")

        classification = classify_conjugate(setup, action)
        self.assertEqual(classification, 'nested')

    def test_classify_multi_setup_conjugate(self) -> None:
        """Test classification of multi-setup conjugate (3+ move setup)."""
        setup = Algorithm.parse_moves('R U F')
        action = Algorithm.parse_moves('D L')

        classification = classify_conjugate(setup, action)
        self.assertEqual(classification, 'multi-setup')

    def test_classify_standard_conjugate(self) -> None:
        """Test classification of standard conjugate."""
        # This case doesn't fit other categories - not very common
        # Would need a 3+ move setup that doesn't contain nested structures
        # and the action doesn't contain structures either
        setup = Algorithm.parse_moves('R U F')
        action = Algorithm.parse_moves('D')

        classification = classify_conjugate(setup, action)
        # With 3-move setup and no nested structure in 1-move action
        self.assertIn(classification, ['multi-setup', 'standard'])


class ScoreStructureTestCase(unittest.TestCase):
    """Test structure scoring function."""

    def test_score_structure_basic(self) -> None:
        """Test basic structure scoring."""
        setup = Algorithm.parse_moves('R')
        action = Algorithm.parse_moves('U')

        score = score_structure(len(setup), len(action))
        self.assertGreater(score, 0.0)

    def test_score_structure_zero_setup(self) -> None:
        """Test score with zero-length setup."""
        setup = Algorithm([])
        action = Algorithm.parse_moves('U')

        score = score_structure(len(setup), len(action))
        self.assertEqual(score, 0.0)
        # [, U] = U U' would compress, to nothing meaningful
        self.assertEqual(
            score_structure(len(setup), len(action), is_commutator=True), 0.0,
        )

    def test_score_structure_zero_action(self) -> None:
        """Test score with zero-length action."""
        setup = Algorithm.parse_moves('R')
        action = Algorithm([])

        score = score_structure(len(setup), len(action))
        self.assertEqual(score, 0.0)

    def test_score_structure_both_zero(self) -> None:
        """Test score with both zero-length."""
        setup = Algorithm([])
        action = Algorithm([])

        score = score_structure(len(setup), len(action))
        self.assertEqual(score, 0.0)

    def test_score_structure_longer_action_better(self) -> None:
        """Test that longer actions score better."""
        setup = Algorithm.parse_moves('R')
        action1 = Algorithm.parse_moves('U')
        action2 = Algorithm.parse_moves('U F D')

        score1 = score_structure(len(setup), len(action1))
        score2 = score_structure(len(setup), len(action2))

        self.assertGreater(score2, score1)

    def test_score_structure_setup_penalty(self) -> None:
        """Test that long setups relative to action are penalized."""
        # Short setup, long action
        setup1 = Algorithm.parse_moves('R')
        action1 = Algorithm.parse_moves('U F D L')

        # Long setup, short action
        setup2 = Algorithm.parse_moves('R U F D')
        action2 = Algorithm.parse_moves('L')

        score1 = score_structure(len(setup1), len(action1))
        score2 = score_structure(len(setup2), len(action2))

        # Shorter setup with longer action should score better
        self.assertGreater(score1, score2)

    def test_score_commutator_higher_than_conjugate(self) -> None:
        """
        Test that commutator scores higher than conjugate for same parts.

        Commutator [A, B] = A B A' B' saves |A|+|B| moves from 2|A|+2|B|
        (50% compression), while conjugate [A: B] = A B A' saves |A| moves
        from 2|A|+|B| (less than 50%).
        """
        setup = Algorithm.parse_moves('R')
        action = Algorithm.parse_moves('U')

        conj_score = score_structure(len(setup), len(action))
        comm_score = score_structure(
            len(setup), len(action), is_commutator=True,
        )

        self.assertGreater(comm_score, conj_score)

    def test_score_commutator_compression_ratio(self) -> None:
        """
        Test that commutator compression ratio is always 50%.

        [A, B] = A B A' B' has 2|A|+2|B| moves, bracket notation uses
        |A|+|B|, so the compression ratio is always 0.5.
        """
        setup = Algorithm.parse_moves('R U')
        action = Algorithm.parse_moves('F D')

        # Manually compute expected score
        # compression_ratio = 0.5 (always for commutators)
        expected = 0.5 * 0.2 * 1.0 * 100
        score = score_structure(len(setup), len(action), is_commutator=True)

        self.assertAlmostEqual(score, expected)

    def test_pure_commutator_beats_longer(self) -> None:
        """
        Pure commutator bonus makes it outscore
        a longer commutator at the same setup length.
        """
        setup = Algorithm.parse_moves('R U')
        pure_action = Algorithm.parse_moves('F D')      # [2,2] → is_pure
        longer_action = Algorithm.parse_moves('F D B L')  # [2,4]

        pure_score = score_structure(
            len(setup), len(pure_action),
            is_commutator=True, is_pure=True,
        )
        longer_score = score_structure(
            len(setup), len(longer_action),
            is_commutator=True,
        )

        self.assertGreater(pure_score, longer_score)

    def test_pure_flag_has_no_effect_on_conjugate(self) -> None:
        """is_pure bonus only applies to commutators (is_commutator=True)."""
        setup = Algorithm.parse_moves('R U')
        action = Algorithm.parse_moves('F D')

        base = score_structure(len(setup), len(action))
        with_pure = score_structure(len(setup), len(action), is_pure=True)

        self.assertAlmostEqual(base, with_pure)


class MoveIndexTestCase(unittest.TestCase):
    """Test the move index used by the structure search."""

    def test_build_move_index(self) -> None:
        """Test moves, inverses and positions of the index."""
        index = build_move_index(Algorithm.parse_moves("R U2 R' U'"))

        self.assertEqual(index.moves, ['R', 'U2', "R'", "U'"])
        self.assertEqual(index.inverses, ["R'", 'U2', 'R', 'U'])
        self.assertEqual(
            index.positions, {'R': [0], 'U2': [1], "R'": [2], "U'": [3]},
        )

    def test_build_move_index_repeated_moves(self) -> None:
        """Test that positions list every occurrence in order."""
        index = build_move_index(Algorithm.parse_moves("R U R U R'"))

        self.assertEqual(index.positions['R'], [0, 2])
        self.assertEqual(index.positions['U'], [1, 3])

    def test_build_move_index_empty(self) -> None:
        """Test the index of an empty algorithm."""
        index = build_move_index(Algorithm())

        self.assertEqual(index.moves, [])
        self.assertEqual(index.positions, {})

    def test_inverse_at(self) -> None:
        """Test the inverse of a sub-sequence."""
        index = build_move_index(Algorithm.parse_moves('R U F D'))

        self.assertEqual(inverse_at(index, 0, 2), ["U'", "R'"])
        self.assertEqual(inverse_at(index, 1, 3), ["D'", "F'", "U'"])

    def test_inverse_at_matches_inverse_sequence(self) -> None:
        """Test that inverse_at agrees with inverse_sequence."""
        algo = Algorithm.parse_moves("R U2 M' x Rw' . F")
        index = build_move_index(algo)

        self.assertEqual(
            inverse_at(index, 0, len(algo)),
            [move.data for move in inverse_sequence(algo)],
        )


class EfficiencyRatingTestCase(unittest.TestCase):
    """Test efficiency rating calculation."""

    def test_efficiency_rating_na(self) -> None:
        """Test N/A rating when no structures."""
        rating = calculate_efficiency_rating(0, 0, 0.0, 0)
        self.assertEqual(rating, 'N/A')

    def test_efficiency_rating_excellent(self) -> None:
        """Test Excellent rating for pure/A9 commutators."""
        # 75% pure/A9, avg 8 moves
        rating = calculate_efficiency_rating(3, 1, 8.0, 4)
        self.assertEqual(rating, 'Excellent')

    def test_efficiency_rating_good(self) -> None:
        """Test Good rating for mix of efficient structures."""
        rating = calculate_efficiency_rating(1, 1, 10.0, 4)
        self.assertEqual(rating, 'Good')

    def test_efficiency_rating_good_by_avg_moves(self) -> None:
        """Test Good rating based on low average moves."""
        # Only 25% pure/A9 but very low avg moves
        rating = calculate_efficiency_rating(1, 0, 9.0, 4)
        self.assertEqual(rating, 'Good')

    def test_efficiency_rating_fair(self) -> None:
        """Test Fair rating for average efficiency."""
        # Low pure/A9 ratio but reasonable avg moves
        rating = calculate_efficiency_rating(0, 1, 11.0, 4)
        self.assertEqual(rating, 'Fair')

    def test_efficiency_rating_poor(self) -> None:
        """Test Poor rating for inefficient structures."""
        # No pure/A9, high avg moves
        rating = calculate_efficiency_rating(0, 0, 15.0, 4)
        self.assertEqual(rating, 'Poor')

    def test_efficiency_rating_on_the_thresholds(self) -> None:
        """Test that each rating includes its thresholds."""
        excellent = round(EFFICIENCY_EXCELLENT_RATIO * 100)
        good = round(EFFICIENCY_GOOD_RATIO * 100)
        poor_avg = EFFICIENCY_FAIR_AVG_MOVES + 1
        for efficient, avg_moves, expected in (
                (excellent, EFFICIENCY_EXCELLENT_AVG_MOVES, 'Excellent'),
                (excellent - 1, EFFICIENCY_EXCELLENT_AVG_MOVES, 'Good'),
                (good, poor_avg, 'Good'),
                (good - 1, poor_avg, 'Poor'),
                (0, EFFICIENCY_GOOD_AVG_MOVES, 'Good'),
                (0, EFFICIENCY_FAIR_AVG_MOVES, 'Fair'),
                (0, poor_avg, 'Poor'),
        ):
            with self.subTest(efficient=efficient, avg_moves=avg_moves):
                self.assertEqual(
                    calculate_efficiency_rating(efficient, 0, avg_moves, 100),
                    expected,
                )


class DetectConjugateEdgeCasesTestCase(unittest.TestCase):
    """Test edge cases in conjugate detection."""

    def test_nothing_between_is_no_structure(self) -> None:
        """Test that a move and its inverse hold no action."""
        algo = Algorithm.parse_moves("R R'")

        self.assertEqual(detect_structures(algo, min_score=0), [])

    def test_detect_conjugate_early_termination(self) -> None:
        """Test early termination with very high score."""
        # Create a structure with high score that triggers early termination
        algo = Algorithm.parse_moves("R U F D L B U' F' D' L' B' R'")
        structures = detect_structures(algo, min_score=0)

        # Should detect at least one structure without exhaustive search
        self.assertGreaterEqual(len(structures), 0)

    def test_detect_conjugate_max_setup_limit(self) -> None:
        """Test that max_setup_len is respected."""
        algo = Algorithm.parse_moves("R U F D L U' F' D' L' R'")

        # With very small max_setup, might not detect some structures
        structures_small = detect_structures(algo, max_setup_len=1)
        structures_large = detect_structures(algo, max_setup_len=5)

        # Larger limit should find at least as many structures
        self.assertGreaterEqual(len(structures_large), len(structures_small))


class DetectCommutatorEdgeCasesTestCase(unittest.TestCase):
    """Test edge cases in commutator detection."""

    def test_nothing_between_is_no_commutator(self) -> None:
        """Test that a move and its inverse hold no B part."""
        for moves in ("R R'", "R R' U R'"):
            with self.subTest(moves=moves):
                index = build_move_index(Algorithm.parse_moves(moves))

                self.assertIsNone(find_commutator(index, 0, 2))

    def test_max_part_length_excluded_above(self) -> None:
        """Test that a commutator [R U, F D] needs two moves allowed."""
        index = build_move_index(Algorithm.parse_moves("R U F D U' R' D' F'"))

        self.assertIsNone(find_commutator(index, 0, 1))
        self.assertIsNotNone(find_commutator(index, 0, 2))

    def test_first_part_longer_than_the_second(self) -> None:
        """Test that [R U F, D] is found, with less than three times A."""
        index = build_move_index(Algorithm.parse_moves("R U F D F' U' R' D'"))

        found = find_commutator(index, 0, 3)

        if found is None:
            self.fail('The commutator should be found')
        self.assertEqual((found.setup_len, found.action_len), (3, 1))

    def test_shortest_parts_win_on_equal_scores(self) -> None:
        """Test that B weighs fully from 10 moves, whatever the A part."""
        # Half turns: every A and every B give a commutator
        index = build_move_index(Algorithm.parse_moves('(R2)60'))

        found = find_commutator(index, 0, 5)

        if found is None:
            self.fail('A commutator should be found')
        self.assertEqual((found.setup_len, found.action_len), (1, 10))

    def test_detect_commutator_max_part_length(self) -> None:
        """Test commutator detection with max part length constraint."""
        algo = Algorithm.parse_moves("R U F R' U' F'")

        structures = detect_structures(algo, max_setup_len=3, min_score=0)

        # Should detect commutator even with constraints
        if len(structures) > 0:
            self.assertIn(structures[0].type, ['commutator', 'conjugate'])

    def test_detect_commutator_early_termination(self) -> None:
        """Test early termination for commutators."""
        algo = Algorithm.parse_moves("R U R' U' F D F' D'")

        structures = detect_structures(algo, min_score=0)

        # Should find both commutators efficiently
        self.assertGreaterEqual(len(structures), 1)


class NestedLevelsTestCase(unittest.TestCase):
    """Test the count and the depth of nested structures, level by level."""

    # [D: [F: [R, U]] L], three levels of one structure each
    CHAIN = "D F R U R' U' F' L D'"

    def nested_structures(self) -> dict[str, list[Structure]]:
        """
        Nest the three levels of CHAIN in the setup, or in the action.

        Returns:
            The structure holding them, by the part which does.

        """
        chain = Algorithm.parse_moves(self.CHAIN)
        move = Algorithm.parse_moves('B')
        return {
            part: [
                Structure(
                    type='conjugate',
                    setup=setup,
                    action=action,
                    start=0,
                    end=len(setup) * 2 + len(action),
                    score=10.0,
                    classification='nested',
                ),
            ]
            for part, setup, action in (
                ('setup', chain, move), ('action', move, chain),
            )
        }

    def test_count_stops_at_the_depth_asked(self) -> None:
        """Each level allowed adds its structure, with its type."""
        for part, structures in self.nested_structures().items():
            for max_depth, expected in (
                    (0, (1, 1, 0)),
                    (1, (2, 2, 0)),
                    (2, (3, 3, 0)),
                    (3, (4, 3, 1)),
                    (10, (4, 3, 1)),
            ):
                with self.subTest(part=part, max_depth=max_depth):
                    self.assertEqual(
                        count_all_structures(structures, max_depth),
                        expected,
                    )

    def test_depth_stops_at_the_depth_asked(self) -> None:
        """Each level allowed adds one to the depth."""
        for part, structures in self.nested_structures().items():
            for max_depth, expected in (
                    (0, (1, 0)), (1, (2, 1)), (2, (3, 1)),
                    (3, (4, 1)), (10, (4, 1)),
            ):
                with self.subTest(part=part, max_depth=max_depth):
                    self.assertEqual(
                        calculate_nesting_depth(
                            structures, max_depth=max_depth,
                        ),
                        expected,
                    )

    def test_no_structure_has_no_depth(self) -> None:
        """Nothing to search, even where the search stops."""
        self.assertEqual(calculate_nesting_depth([], max_depth=0), (0, 0))


class CountAllStructuresTestCase(unittest.TestCase):
    """Test counting of all structures including nested."""

    def test_count_all_structures_max_depth_limit(self) -> None:
        """Test that max depth limit is respected."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        # Count with depth limit of 1 (should not recurse into nested)
        total1, _, _ = count_all_structures(structures, max_depth=1)

        # Count with higher depth limit
        total2, _, _ = count_all_structures(structures, max_depth=10)

        # Higher depth should find more structures (or equal)
        self.assertGreaterEqual(total2, total1)

    def test_count_all_structures_empty_list(self) -> None:
        """Test counting with empty structure list."""
        total, conj, comm = count_all_structures([])

        self.assertEqual(total, 0)
        self.assertEqual(conj, 0)
        self.assertEqual(comm, 0)

    def test_count_all_structures_with_cache(self) -> None:
        """Test counting with cache."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        cache: dict[str, list[Structure]] = {}
        total, _, _ = count_all_structures(
            structures, structure_cache=cache,
        )

        # Cache should be populated
        self.assertGreaterEqual(len(cache), 0)
        self.assertGreaterEqual(total, len(structures))


class CalculateNestingDepthTestCase(unittest.TestCase):
    """Test nesting depth calculation."""

    def test_calculate_nesting_depth_simple(self) -> None:
        """Test nesting depth for simple non-nested structure."""
        algo = Algorithm.parse_moves("R U R' U'")
        structures = detect_structures(algo, min_score=0)

        max_depth, nested_count = calculate_nesting_depth(structures)

        # Simple commutator has depth 1, no nested structures
        self.assertEqual(max_depth, 1)
        self.assertEqual(nested_count, 0)

    def test_calculate_nesting_depth_nested(self) -> None:
        """Test nesting depth for nested structure."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        max_depth, nested_count = calculate_nesting_depth(structures)

        # Should have depth >= 1 and at least some nested structures
        self.assertGreaterEqual(max_depth, 1)
        self.assertGreaterEqual(nested_count, 0)

    def test_calculate_nesting_depth_empty(self) -> None:
        """Test nesting depth for empty structure list."""
        max_depth, nested_count = calculate_nesting_depth([])

        self.assertEqual(max_depth, 0)
        self.assertEqual(nested_count, 0)

    def test_calculate_nesting_depth_with_cache(self) -> None:
        """Test nesting depth calculation with cache."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        cache: dict[str, list[Structure]] = {}
        max_depth, _ = calculate_nesting_depth(structures, cache)

        # Cache should be populated
        self.assertGreaterEqual(len(cache), 0)
        self.assertGreaterEqual(max_depth, 1)

    def test_calculate_nesting_depth_respects_max_depth(self) -> None:
        """Test that max depth guard stops recursion."""
        # F [R, U] F' has nesting depth 2 normally
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        # With max_depth=0, recursion stops immediately
        depth_capped, nested_capped = calculate_nesting_depth(
            structures, max_depth=0, current_depth=0,
        )
        self.assertEqual(depth_capped, 1)
        self.assertEqual(nested_capped, 0)

        # With default max_depth, should find deeper nesting
        depth_full, _ = calculate_nesting_depth(structures)
        self.assertGreaterEqual(depth_full, depth_capped)


class CompressRecursiveTestCase(unittest.TestCase):
    """Test recursive compression with caching."""

    def test_compress_recursive_with_cache(self) -> None:
        """Test that compress uses cache for nested structures."""
        algo = Algorithm.parse_moves("F R U R' U' F'")

        # Compress with min_score=0 to ensure detection
        compressed = compress(algo, min_score=0)

        # Should contain structure notation
        self.assertIn('[', compressed)
        self.assertIn(']', compressed)

    def test_compress_recursive_no_structures(self) -> None:
        """Test compression when no structures detected."""
        algo = Algorithm.parse_moves('R U F')

        compressed = compress(algo, min_score=50)

        # Should return original moves
        self.assertEqual(compressed, 'R U F')

    def test_compress_single_structure_fast_path(self) -> None:
        """Test fast path for single structure."""
        algo = Algorithm.parse_moves("R U R'")

        compressed = compress(algo, min_score=0)

        # Should handle single structure efficiently
        self.assertIn('[', compressed)


class DetectStructuresMaxDepthTestCase(unittest.TestCase):
    """Test max_depth parameter in detect_structures."""

    def test_detect_structures_max_depth_parameter(self) -> None:
        """Test that max_depth parameter exists and works."""
        algo = Algorithm.parse_moves("F R U R' U' F'")

        # Should accept max_depth parameter
        structures = detect_structures(algo, min_score=0)

        # Should still detect structures
        self.assertGreaterEqual(len(structures), 0)


class ComputeStructureAdditionalTestCase(unittest.TestCase):
    """Additional test cases for compute_structure."""

    def test_compute_structure_coverage_partial(self) -> None:
        """Test coverage calculation with partial coverage."""
        algo = Algorithm.parse_moves("R U R' U' F D")

        struct = compute_structure(algo, min_score=0)

        # Should have partial coverage (commutator covers first 4 moves)
        if struct.total_structures > 0:
            self.assertGreater(struct.coverage_ratio, 0.0)
            self.assertLess(struct.coverage_ratio, 1.0)
            self.assertGreater(struct.uncovered_moves, 0)

    def test_compute_structure_exact_statistics(self) -> None:
        """
        Test every statistic over two disjoint structures.

        A free move stands before each structure, and nothing is equal
        between the two: a sum, a product or a position taken for a mean
        or a length gives another value.
        """
        algo = Algorithm.parse_moves("D F R U R' U' F' B R U F U U' R' U' F'")

        struct = compute_structure(algo)
        conjugate, commutator = struct.structures

        self.assertEqual(struct.compressed, 'D [F: [R, U]] B [R U, F U]')
        self.assertEqual((conjugate.start, conjugate.end), (1, 7))
        self.assertEqual((commutator.start, commutator.end), (8, 16))

        # The scores depend on the calibration, their mean does not
        self.assertNotEqual(conjugate.score, commutator.score)
        self.assertAlmostEqual(
            struct.average_structure_score,
            (conjugate.score + commutator.score) / 2,
        )
        self.assertEqual(
            struct.best_structure_score,
            max(conjugate.score, commutator.score),
        )

        # Setups F and R U, actions R U R' U' and F U
        self.assertEqual(struct.shortest_setup_length, 1)
        self.assertEqual(struct.longest_setup_length, 2)
        self.assertEqual(struct.average_setup_length, 1.5)
        self.assertEqual(struct.shortest_action_length, 2)
        self.assertEqual(struct.longest_action_length, 4)
        self.assertEqual(struct.average_action_length, 3.0)

        # 6 and 8 moves out of 16
        self.assertEqual(struct.average_move_count, 7.0)
        self.assertEqual(struct.coverage_ratio, 14 / 16)
        self.assertEqual(struct.uncovered_moves, 2)

        self.assertEqual(struct.nested_conjugate_count, 1)
        self.assertEqual(struct.simple_conjugate_count, 0)
        self.assertEqual(struct.pure_commutator_count, 1)
        self.assertEqual(struct.a9_commutator_count, 0)
        # U U' between F U and its setup undone
        self.assertEqual(struct.structures_with_cancellations, 1)

        # 26 characters written for 38
        self.assertEqual(struct.compressed_notation_char_length, 26)
        self.assertAlmostEqual(struct.compression_ratio, 1 - 26 / 38)

    def test_simple_conjugates_counted(self) -> None:
        """Test that two conjugates of short setup are both counted."""
        algo = Algorithm.parse_moves("D F U D2 B F' R2 L F2 D B2 L' U'")

        struct = compute_structure(algo)

        self.assertEqual(
            struct.compressed, "D [F: U D2 B] R2 [L: F2 D B2] U'",
        )
        self.assertEqual(struct.simple_conjugate_count, 2)
        self.assertEqual(struct.nested_conjugate_count, 0)

    def test_no_structure_has_no_statistics(self) -> None:
        """Test that every statistic of no structure is 0, unrated."""
        stats = compute_structure_stats([])

        self.assertEqual(set(stats[:-1]), {0})
        self.assertEqual(stats.efficiency_rating, 'N/A')

    def test_empty_algorithm_is_not_covered(self) -> None:
        """Test that nothing is covered of an algorithm without moves."""
        struct = compute_structure(Algorithm.parse_moves(''))

        self.assertEqual(struct.coverage_ratio, 0.0)
        self.assertEqual(struct.compression_ratio, 0.0)

    def test_compute_structure_multiple_structures_stats(self) -> None:
        """Test statistics with multiple structures."""
        algo = Algorithm.parse_moves("R U R' U' F D F' D'")

        struct = compute_structure(algo, min_score=0)

        if struct.total_structures > 1:
            # Should have valid setup/action statistics
            self.assertGreater(struct.average_setup_length, 0)
            self.assertGreater(struct.average_action_length, 0)
            self.assertGreaterEqual(
                struct.longest_setup_length,
                struct.shortest_setup_length,
            )
            self.assertGreaterEqual(
                struct.longest_action_length,
                struct.shortest_action_length,
            )


class ClassificationIntegrationTestCase(unittest.TestCase):
    """Integration tests for classification system."""

    def test_pure_commutator_full_flow(self) -> None:
        """Test full flow of pure commutator detection and classification."""
        algo = Algorithm.parse_moves("R U R' U'")
        struct = compute_structure(algo, min_score=0)

        # Should detect as commutator
        self.assertGreaterEqual(struct.commutator_count, 1)

        # Check classification fields are populated
        if struct.structures:
            s = struct.structures[0]
            self.assertEqual(s.type, 'commutator')
            self.assertIn(
                s.classification, ['pure', 'other', 'A9', 'orthogonal'],
            )
            self.assertIsInstance(s.has_cancellations, bool)
            self.assertGreater(s.move_count, 0)

    def test_a9_commutator_detection(self) -> None:
        """Test detection of A9 commutator pattern."""
        # Create a 10-move commutator with cancellation potential
        algo = Algorithm.parse_moves("R U F R' U' F'")
        structures = detect_structures(algo, min_score=0)

        if structures:
            # Check that classification is set
            self.assertIsNotNone(structures[0].classification)

    def test_nested_conjugate_classification_flow(self) -> None:
        """Test full flow of nested conjugate classification."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        struct = compute_structure(algo, min_score=0)

        # Should detect nested structure
        self.assertGreaterEqual(struct.total_structures, 1)

        # Check nested count fields
        self.assertIsInstance(struct.nested_conjugate_count, int)
        self.assertGreaterEqual(struct.nested_conjugate_count, 0)

    def test_efficiency_rating_integration(self) -> None:
        """Test efficiency rating calculation in full flow."""
        test_cases = [
            ("R U R' U'", ['Excellent', 'Good', 'Fair', 'Poor', 'N/A']),
            ("F R U R' U' F'", ['Excellent', 'Good', 'Fair', 'Poor', 'N/A']),
        ]

        for moves, expected_ratings in test_cases:
            with self.subTest(moves=moves):
                algo = Algorithm.parse_moves(moves)
                struct = compute_structure(algo, min_score=0)

                self.assertIn(struct.efficiency_rating, expected_ratings)


class NestingDepthGuardTestCase(unittest.TestCase):
    """Test that classify_conjugate has a recursion depth guard."""

    def test_classify_conjugate_respects_max_depth(self) -> None:
        """At max depth, classify_conjugate skips nested detection."""
        setup = Algorithm.parse_moves('F')
        # Action contains a commutator [R, U] - normally classified 'nested'
        action = Algorithm.parse_moves("R U R' U'")

        # At depth 0, should detect nested structure
        normal = classify_conjugate(setup, action, nesting_depth=0)
        self.assertEqual(normal, 'nested')

        # At max depth, should skip nested detection and fall through
        capped = classify_conjugate(setup, action, nesting_depth=10)
        self.assertEqual(capped, 'simple')

    def test_classify_conjugate_timed_action(self) -> None:
        """A timed action is untimed before the nested search."""
        setup = Algorithm.parse_moves('F')
        action = Algorithm.parse_moves("R U R' U'").transform(time_moves(150))

        self.assertTrue(action.has_times)
        self.assertEqual(classify_conjugate(setup, action), 'nested')

    def test_classify_conjugate_depth_propagates(self) -> None:
        """Detection at the default depth finds the nested structure."""
        # F [R [U, D] R'] F' - nested conjugate containing a commutator
        algo = Algorithm.parse_moves("F R U D U' D' R' F'")
        # Should detect structures at default depth without error
        structures = detect_structures(algo, min_score=0)
        self.assertGreaterEqual(len(structures), 1)


class SharedCacheTestCase(unittest.TestCase):
    """Test that compute_structure shares cache across compress and counting."""

    def test_compress_accepts_precomputed_structures(self) -> None:
        """compress() with structures skips redundant detect_structures."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        # Passing pre-computed structures should produce same result
        result_normal = compress(algo, min_score=0)
        result_precomputed = compress(
            algo, min_score=0, structures=structures,
        )
        self.assertEqual(result_normal, result_precomputed)

    def test_compress_uses_shared_cache(self) -> None:
        """compress() populates a shared structure_cache."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)
        cache: dict[str, list[Structure]] = {}

        compress(
            algo, min_score=0,
            structures=structures,
            structure_cache=cache,
        )

        # Cache should be populated with nested structure lookups
        self.assertGreater(len(cache), 0)

    def test_compute_structure_shares_cache(self) -> None:
        """compute_structure result is consistent (shared cache correctness)."""
        algo = Algorithm.parse_moves("F R U R' U' F'")

        struct = compute_structure(algo, min_score=0)

        # Verify compressed output matches standalone compress
        standalone = compress(algo, min_score=0)
        self.assertEqual(struct.compressed, standalone)

        # Verify counts are consistent
        self.assertEqual(
            struct.total_structures,
            struct.conjugate_count + struct.commutator_count,
        )


class PureCommutatorComputeTestCase(unittest.TestCase):
    """Test pure commutator counting in compute_structure."""

    def test_pure_commutator_counted(self) -> None:
        """Test that pure commutators (2+2) are counted."""
        # [R U, F D] = R U F D U' R' D' F'
        algo = Algorithm.parse_moves("R U F D U' R' D' F'")
        struct = compute_structure(algo, min_score=0)

        self.assertEqual(struct.pure_commutator_count, 1)
        self.assertTrue(struct.structures[0].is_pure)
        self.assertEqual(struct.structures[0].classification, 'pure')


class A9CommutatorComputeTestCase(unittest.TestCase):
    """Test A9 commutator counting in compute_structure."""

    def test_a9_commutator_counted(self) -> None:
        """Test that A9 commutators are counted."""
        # [U R, R F D] has cancellation at R/R boundary
        algo = Algorithm.parse_moves("U R R F D R' U' D' F' R'")
        struct = compute_structure(algo, min_score=0)

        self.assertEqual(struct.a9_commutator_count, 1)
        self.assertEqual(struct.structures[0].classification, 'A9')

    def test_cancellation_counted(self) -> None:
        """Test that structures with cancellations are counted."""
        algo = Algorithm.parse_moves("U R R F D R' U' D' F' R'")
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(struct.structures_with_cancellations, 1)


class CompressRecursiveDirectTestCase(unittest.TestCase):
    """Test compress_recursive called directly without cache."""

    def test_compress_recursive_without_cache(self) -> None:
        """Test compress_recursive initializes cache when None."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        # Call without structure_cache (default None)
        result = compress_recursive(algo, structures, 0)

        self.assertIn('[', result)
        self.assertIn(']', result)

    def test_compress_recursive_without_offset(self) -> None:
        """Test that the structures are placed in the algorithm itself."""
        algo = Algorithm.parse_moves("F R U R' U' F'")
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(compress_recursive(algo, structures), '[F: [R, U]]')


class SetupSubStructureTestCase(unittest.TestCase):
    """Test structures whose setup contains sub-structures."""

    def test_compress_recursive_with_setup_structures(self) -> None:
        """Test recursive compression of setup containing sub-structures."""
        # R U R' U' F D L U R U' R' has setup="R U R'" containing [R: U]
        algo = Algorithm.parse_moves("R U R' U' F D L U R U' R'")
        compressed = compress(algo, min_score=0)

        # Should recursively compress setup
        self.assertIn('[', compressed)

    def test_count_all_structures_with_setup_nesting(self) -> None:
        """Test that nested setup structures are counted."""
        algo = Algorithm.parse_moves("R U R' U' F D L U R U' R'")
        structures = detect_structures(algo, min_score=0)

        total, conj, comm = count_all_structures(structures)

        # Should find more structures than top-level
        self.assertGreater(total, len(structures))
        self.assertEqual(total, conj + comm)


class CommutatorEarlyTerminationTestCase(unittest.TestCase):
    """Test early termination in commutator detection."""

    def test_high_score_commutator_early_termination(self) -> None:
        """Test that high-scoring commutator triggers early termination."""
        # [R U, F D L B F D L B F D] scores 50.0 (>= threshold)
        algo = Algorithm.parse_moves(
            "R U F D L B F D L B F D U' R' D' F' B' L' D' F' B' L' D' F'",
        )
        structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')
        self.assertGreaterEqual(structures[0].score, 50.0)


class MultiSetupConjugateComputeTestCase(unittest.TestCase):
    """Test multi-setup conjugate in compute_structure."""

    def test_multi_setup_conjugate_falls_through(self) -> None:
        """Test conjugate with multi-setup classification."""
        # setup=4, action=8 scores 20.0, higher than shorter setups
        # [R U F D: L B U F D L B U] = R U F D L B U F D L B U D' F' U' R'
        algo = Algorithm.parse_moves(
            "R U F D L B U F D L B U D' F' U' R'",
        )
        struct = compute_structure(algo, min_score=0)

        self.assertGreaterEqual(len(struct.structures), 1)
        has_multi = any(
            s.classification == 'multi-setup' for s in struct.structures
        )
        self.assertTrue(has_multi)


class OverlappingStructuresTestCase(unittest.TestCase):
    """Test compress with overlapping structures."""

    def test_overlapping_structures_filtered(self) -> None:
        """Test that overlapping structures are filtered in compress."""
        algo = Algorithm.parse_moves("R U R' U' F D F' D'")

        # Create overlapping structures manually
        s1 = Structure(
            type='commutator',
            setup=Algorithm.parse_moves('R'),
            action=Algorithm.parse_moves('U'),
            start=0, end=4, score=10.0,
            classification='other',
        )
        s2 = Structure(
            type='commutator',
            setup=Algorithm.parse_moves('U'),
            action=Algorithm.parse_moves("R'"),
            start=1, end=5, score=8.0,  # Overlaps with s1
            classification='other',
        )
        s3 = Structure(
            type='commutator',
            setup=Algorithm.parse_moves('F'),
            action=Algorithm.parse_moves('D'),
            start=4, end=8, score=10.0,
            classification='other',
        )

        # Compress with overlapping structures - s2 should be filtered out
        for structures in ([s1, s2, s3], [s3, s2, s1]):
            with self.subTest(starts=[s.start for s in structures]):
                self.assertEqual(
                    compress(algo, structures=structures),
                    '[R, U] [F, D]',
                )


class CompressRecursiveCacheHitTestCase(unittest.TestCase):
    """Test cache hit path in compress_recursive."""

    def test_cache_hit_for_repeated_setup(self) -> None:
        """Test cache used for repeated setup."""
        # Two conjugates with the same setup: R X R' + R Y R'
        algo = Algorithm.parse_moves("R U R' R D R'")
        structures = detect_structures(algo, min_score=0)

        # Pre-populate cache with setup structures
        cache: dict[str, list[Structure]] = {}
        if structures:
            cache[str(structures[0].setup)] = []

        result = compress(
            algo, min_score=0, structures=structures,
            structure_cache=cache,
        )

        self.assertGreater(len(result), 0)


class CommutatorScoreBranchTestCase(unittest.TestCase):
    """Test the score comparison branch in find_commutator."""

    def test_commutator_score_comparison(self) -> None:
        """Test that lower-scoring commutators don't replace higher ones."""
        # R U R' U' has commutator at a_len=1, b_len=1 (score X)
        # The detection also tries a_len=1, b_len=2 etc. which may not match
        # but exercises the inner loop branches
        algo = Algorithm.parse_moves("R U R' U'")
        structures = detect_structures(algo, min_score=0)

        # Should find the best commutator
        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')

    def test_find_commutator_returns_best_score_not_last(self) -> None:
        """
        Test that find_commutator keeps the highest-scoring match,
        not the last one found.

        R U R U R U U' R' U' R' U' R' has two valid commutators at position 0:
        - [2,4]: setup=[R,U], action=[R,U,R,U] → score=20
          (found first, a_len=2)
        - [4,2]: setup=[R,U,R,U], action=[R,U]  → score=5
          (found last, a_len=4)

        Without the guard the iteration overwrites the best with the last,
        returning score=5.
        """
        algo = Algorithm.parse_moves("R U R U R U U' R' U' R' U' R'")
        result = find_commutator(build_move_index(algo), 0, max_part_len=4)

        self.assertIsNotNone(result)
        assert result is not None  # ruff: ignore[assert]
        self.assertEqual(result.setup_len, 2)
        self.assertGreater(result.score, 15.0)


class CommutatorOnlyBranchTestCase(unittest.TestCase):
    """Tests for the commutator-only branch in detect_structures."""

    def test_commutator_only_when_conjugate_absent(self) -> None:
        """When find_conjugate returns None, commutator is used as best."""
        algo = Algorithm.parse_moves("R U R' U'")

        with patch('cubing_algs.structure.find_conjugate', return_value=None):
            structures = detect_structures(algo, min_score=0)

        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0].type, 'commutator')


# MoveIndex is typed with lists, which a UserList is not
# ruff: ignore[subclass-builtin]
class CountingList(list[str]):
    """Moves of an index, counting those the search reads."""

    read = 0

    def __getitem__(self, key: Any) -> Any:  # ruff: ignore[any-type]
        """
        Read one move, or a slice of them, and count them.

        Returns:
            What the list holds there.

        """
        item = super().__getitem__(key)
        CountingList.read += len(item) if isinstance(key, slice) else 1
        return item


def count_moves_read(algo: Algorithm) -> int:
    """
    Count the moves the structure analysis of an algorithm reads.

    Args:
        algo: The algorithm to analyse, which must hold a structure.

    Returns:
        The moves read in the indexes of the algorithm and of its parts.

    Raises:
        AssertionError: If no structure is found.

    """
    def counting_index(algo: Algorithm) -> MoveIndex:
        index = build_move_index(algo)
        return index._replace(
            moves=CountingList(index.moves),
            inverses=CountingList(index.inverses),
        )

    CountingList.read = 0
    with patch('cubing_algs.structure.build_move_index', counting_index):
        if not algo.structure.total_structures:
            msg = 'No structure found'
            raise AssertionError(msg)

    return CountingList.read


class SearchBoundTestCase(unittest.TestCase):
    """The search of a position stops where no better score can follow."""

    def test_long_algorithms_are_analysed_in_linear_time(self) -> None:
        """
        Twice the moves take about twice the work, not four times.

        The work is counted, not timed: a loaded machine or the coverage
        tracer changes the seconds, never the moves read. They double here,
        and grow by 3.9 at least on one of the two algorithms once
        MAX_ACTION_LENGTH no longer bounds the conjugates, or the
        commutators.
        """
        # 2,000 then 4,000 moves, far beyond the longest action
        for moves, repeat in (("R U R' U'", 500), ('R2 U2', 1000)):
            with self.subTest(moves=moves):
                short, long = (
                    count_moves_read(
                        Algorithm.parse_moves(f'{moves} ' * times),
                    )
                    for times in (repeat, repeat * 2)
                )

                self.assertGreater(short, 0)
                self.assertLess(long / short, 2.75)

    def test_no_better_score_past_the_full_score_length(self) -> None:
        """Past that length, a longer action never scores higher."""
        for is_commutator in (True, False):
            for setup_len in range(1, MAX_SETUP_LENGTH + 1):
                with self.subTest(
                        is_commutator=is_commutator, setup_len=setup_len,
                ):
                    scores = [
                        score_structure(
                            setup_len, action_len,
                            is_commutator=is_commutator,
                        )
                        for action_len in range(
                            full_score_action_length(setup_len),
                            MAX_ACTION_LENGTH + 1,
                        )
                    ]

                    self.assertEqual(scores, sorted(scores, reverse=True))

    def test_repeated_half_turns_cost_a_bounded_work(self) -> None:
        """
        The moves read for each move stay few on the costliest shape.

        A half turn is its own inverse: A' is found everywhere, B' almost
        never, and each trial compares the whole of B. The search reads
        2,800 moves per move here, and 36,000 with actions of 360 moves.
        """
        algo = Algorithm.parse_moves('((R2)40 B)24')

        self.assertLess(count_moves_read(algo) / len(algo), 5000)

    def test_conjugates_lost_to_the_longest_action(self) -> None:
        """
        From a setup of 4 moves, the bound leaves good conjugates out.

        With a shorter setup, a conjugate past the bound scores under the
        minimum of long algorithms: nothing is lost.
        """
        self.assertEqual(
            [
                setup_len
                for setup_len in range(1, MAX_SETUP_LENGTH + 1)
                if score_structure(
                    setup_len, MAX_ACTION_LENGTH + 1,
                ) >= LONG_ALGO_MIN_SCORE
            ],
            list(range(4, MAX_SETUP_LENGTH + 1)),
        )

    def test_longest_conjugate_action(self) -> None:
        """Past the bound, the conjugate is no longer detected."""
        setup = Algorithm.parse_moves('R U F L')
        for action_len, expected in (
                (MAX_ACTION_LENGTH, [(4, MAX_ACTION_LENGTH)]),
                (MAX_ACTION_LENGTH + 1, []),
        ):
            with self.subTest(action_len=action_len):
                action = ' '.join(('D', 'B')[i % 2] for i in range(action_len))
                algo = Algorithm.parse_moves(
                    f'{setup} {action} {inverse_sequence(setup)}',
                )

                self.assertEqual(
                    [
                        (len(s.setup), len(s.action))
                        for s in detect_structures(algo)
                    ],
                    expected,
                )

    def test_longest_commutator_action(self) -> None:
        """Past the bound, a shorter conjugate stands for the commutator."""
        for action_len, expected in (
                (MAX_ACTION_LENGTH, ['commutator']),
                (MAX_ACTION_LENGTH + 1, ['conjugate']),
        ):
            with self.subTest(action_len=action_len):
                action = Algorithm.parse_moves(
                    ' '.join(('U', 'D')[i % 2] for i in range(action_len)),
                )
                algo = Algorithm.parse_moves(
                    f"R {action} R' {inverse_sequence(action)}",
                )

                self.assertEqual(
                    [s.type for s in detect_structures(algo)],
                    expected,
                )


class GoldenStructureTestCase(unittest.TestCase):
    """Every analysis matches the search the module was rewritten from."""

    def test_golden_structures(self) -> None:
        """Compressed notation, counts and structures are unchanged."""
        for moves, expected in GOLDEN.items():
            with self.subTest(moves=moves):
                data = compute_structure(Algorithm.parse_moves(moves))

                self.assertEqual(data.compressed, expected['compressed'])
                for count in COUNTS:
                    self.assertEqual(getattr(data, count), expected[count])
                self.assertEqual(
                    [
                        [
                            s.type, s.start, s.end, str(s.setup),
                            str(s.action), s.score, s.classification,
                            s.has_cancellations, s.is_pure,
                        ]
                        for s in data.structures
                    ],
                    expected['structures'],
                )

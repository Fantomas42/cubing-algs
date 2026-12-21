"""Tests for memorability analysis."""
import unittest
from typing import ClassVar
from unittest.mock import patch

from cubing_algs.algorithm import Algorithm
from cubing_algs.memory import CHUNK_VARIETY_PENALTY
from cubing_algs.memory import FACE_FAMILIARITY
from cubing_algs.memory import MILLER_HARD_CHUNKS
from cubing_algs.memory import WEIGHT_CHUNK
from cubing_algs.memory import WEIGHT_FACE_FAMILIARITY
from cubing_algs.memory import WEIGHT_FLOW
from cubing_algs.memory import WEIGHT_LENGTH
from cubing_algs.memory import WEIGHT_MOVE_FAMILIARITY
from cubing_algs.memory import WEIGHT_REPETITION
from cubing_algs.memory import WEIGHT_STRUCTURE
from cubing_algs.memory import MemoryData
from cubing_algs.memory import compute_chunk_score
from cubing_algs.memory import compute_face_familiarity_score
from cubing_algs.memory import compute_flow_memory_score
from cubing_algs.memory import compute_length_score
from cubing_algs.memory import compute_memory
from cubing_algs.memory import compute_move_familiarity_score
from cubing_algs.memory import compute_repetition_score
from cubing_algs.memory import compute_structure_score
from cubing_algs.memory import compute_unfamiliar_percent
from cubing_algs.memory import find_repeated_subsequences
from cubing_algs.memory import get_memory_rating
from cubing_algs.transform.timing import time_moves


class LengthScoreTestCase(unittest.TestCase):
    """Tests for compute_length_score."""

    def test_zero_moves(self) -> None:
        """Zero moves should give very high score."""
        score = compute_length_score(0)
        self.assertGreater(score, 0.95)

    def test_short_algorithm(self) -> None:
        """Short algorithm (4 HTM) → ~0.9."""
        score = compute_length_score(4)
        self.assertGreater(score, 0.8)
        self.assertLess(score, 0.97)

    def test_medium_algorithm(self) -> None:
        """Medium algorithm (12 HTM) → ~0.5."""
        score = compute_length_score(12)
        self.assertAlmostEqual(score, 0.5, delta=0.01)

    def test_long_algorithm(self) -> None:
        """Long algorithm (20 HTM) → ~0.1."""
        score = compute_length_score(20)
        self.assertLess(score, 0.15)

    def test_very_long_algorithm(self) -> None:
        """Very long algorithm → approaches 0."""
        score = compute_length_score(30)
        self.assertLess(score, 0.05)
        self.assertGreaterEqual(score, 0.0)

    def test_monotonically_decreasing(self) -> None:
        """Score should decrease with move count."""
        scores = [compute_length_score(i) for i in range(25)]
        for i in range(1, len(scores)):
            self.assertLess(scores[i], scores[i - 1])

    def test_past_what_a_float_holds(self) -> None:
        """An exponential past a float is a score of zero, not an error."""
        for stm in (2039, 2040, 10_000):
            with self.subTest(stm=stm):
                self.assertLess(compute_length_score(stm), 1e-300)
                self.assertGreaterEqual(compute_length_score(stm), 0.0)

    def test_analysis_of_a_long_algorithm(self) -> None:
        """The whole analysis of 2 040 moves goes through."""
        algorithm = Algorithm.parse_moves('(R U)1020')

        self.assertEqual(algorithm.memory.length_score, 0.0)
        self.assertIn('memory', algorithm.to_dict())


class ChunkScoreTestCase(unittest.TestCase):
    """Tests for compute_chunk_score."""

    def test_single_chunk(self) -> None:
        """Single chunk should be easy."""
        score = compute_chunk_score(1, 1)
        self.assertGreater(score, 0.8)

    def test_miller_easy(self) -> None:
        """5 chunks should be moderate."""
        score = compute_chunk_score(5, 1)
        self.assertAlmostEqual(score, 0.6, delta=0.05)

    def test_miller_hard(self) -> None:
        """9 chunks should be hard."""
        score = compute_chunk_score(9, 1)
        self.assertAlmostEqual(score, 0.2, delta=0.05)

    def test_beyond_miller(self) -> None:
        """Beyond 9 chunks → very hard."""
        score = compute_chunk_score(12, 1)
        self.assertLess(score, 0.15)

    def test_each_chunk_beyond_miller_costs_the_same(self) -> None:
        """The score goes on from the one of 9 chunks, step by step."""
        at_limit, one_more, two_more = (
            compute_chunk_score(MILLER_HARD_CHUNKS + extra, 1)
            for extra in range(3)
        )
        self.assertGreater(two_more, 0.0)
        self.assertGreater(at_limit, one_more)
        self.assertAlmostEqual(at_limit - one_more, one_more - two_more)

    def test_variety_penalty(self) -> None:
        """More distinct triggers should decrease score."""
        score_1 = compute_chunk_score(5, 1)
        score_3 = compute_chunk_score(5, 3)
        self.assertLess(score_3, score_1)

    def test_each_trigger_beyond_one_costs_the_penalty(self) -> None:
        """No trigger and one trigger cost nothing, each other the same."""
        without_penalty = compute_chunk_score(1, 1)
        for distinct_triggers, penalties in ((0, 0), (1, 0), (2, 1), (4, 3)):
            with self.subTest(distinct_triggers=distinct_triggers):
                self.assertAlmostEqual(
                    without_penalty - compute_chunk_score(
                        1, distinct_triggers,
                    ),
                    penalties * CHUNK_VARIETY_PENALTY,
                )

    def test_ends_of_the_scale(self) -> None:
        """Nothing to remember scores 1, far too many chunks score 0."""
        self.assertEqual(compute_chunk_score(0, 0), 1.0)
        self.assertEqual(compute_chunk_score(20, 1), 0.0)
        self.assertEqual(compute_chunk_score(20, 5), 0.0)

    def test_floored_at_0(self) -> None:
        """Score should not go below 0."""
        score = compute_chunk_score(20, 5)
        self.assertGreaterEqual(score, 0.0)

    def test_negative_chunks_capped_at_1(self) -> None:
        """Defensive: a negative chunk count must not break the 0-1 range."""
        score = compute_chunk_score(-2, 1)
        self.assertLessEqual(score, 1.0)


class StructureScoreTestCase(unittest.TestCase):
    """Tests for compute_structure_score."""

    def test_no_structure(self) -> None:
        """No structure → score 0."""
        score = compute_structure_score(0.0, 0.0, has_structure=False)
        self.assertEqual(score, 0.0)

    def test_full_coverage(self) -> None:
        """Full coverage + high compression → maximum score."""
        score = compute_structure_score(1.0, 1.0, has_structure=True)
        self.assertEqual(score, 1.0)

    def test_coverage_and_compression_share_the_scale(self) -> None:
        """Coverage alone and compression alone add up to the maximum."""
        self.assertAlmostEqual(
            compute_structure_score(1.0, 0.0, has_structure=True)
            + compute_structure_score(0.0, 1.0, has_structure=True),
            1.0,
        )

    def test_expanded_notation_costs_nothing(self) -> None:
        """A notation longer than the algorithm counts as no compression."""
        self.assertEqual(
            compute_structure_score(0.5, -1.0, has_structure=True),
            compute_structure_score(0.5, 0.0, has_structure=True),
        )

    def test_partial_coverage(self) -> None:
        """Partial coverage → moderate score."""
        score = compute_structure_score(0.5, 0.3, has_structure=True)
        self.assertGreater(score, 0.2)
        self.assertLess(score, 0.8)

    def test_zero_coverage_with_structure(self) -> None:
        """Zero coverage with structure → score 0."""
        score = compute_structure_score(0.0, 0.0, has_structure=True)
        self.assertEqual(score, 0.0)


class RepetitionScoreTestCase(unittest.TestCase):
    """Tests for find_repeated_subsequences and compute_repetition_score."""

    def test_no_repeats(self) -> None:
        """No repeated subsequences."""
        repeats = find_repeated_subsequences(['R', 'U', 'F', 'L'])
        self.assertEqual(repeats, 0)

    def test_simple_repeat(self) -> None:
        """Detect simple 2-move repeat."""
        moves = ['R', 'U', "R'", "U'", 'R', 'U', "R'", "U'"]
        repeats = find_repeated_subsequences(moves)
        self.assertGreater(repeats, 0)

    def test_too_short(self) -> None:
        """Too few moves for any repeat."""
        repeats = find_repeated_subsequences(['R', 'U'])
        self.assertEqual(repeats, 0)

    def test_shortest_repeat(self) -> None:
        """Four moves are enough to play a pair of moves twice."""
        self.assertEqual(find_repeated_subsequences(['R', 'U', 'R', 'U']), 1)

    def test_repeats_counted_for_every_length(self) -> None:
        """
        Both lengths are included, up to the last moves of the list.

        In R U F L R U F L, three pairs, two triplets and the whole half
        are played twice.
        """
        moves = ['R', 'U', 'F', 'L'] * 2
        for min_len, max_len, expected in (
                (2, 2, 3), (3, 3, 2), (4, 4, 1), (2, 3, 5), (2, 4, 6),
        ):
            with self.subTest(min_len=min_len, max_len=max_len):
                self.assertEqual(
                    find_repeated_subsequences(moves, min_len, max_len),
                    expected,
                )

    def test_pattern_longer_than_half_the_moves_is_not_counted(self) -> None:
        """Such a pattern could only repeat by overlapping itself."""
        for moves, expected in (
                # R U and U R twice, not R U R
                ('R U R U R', 2),
                # R U, U R and R U R twice, U R U too, not R U R U
                ('R U R U R U', 5),
        ):
            with self.subTest(moves=moves):
                self.assertEqual(
                    find_repeated_subsequences(moves.split()),
                    expected,
                )

    def test_repetition_score_no_repeats(self) -> None:
        """No repeats → score 0 (no help from repetition)."""
        score = compute_repetition_score(0, 10)
        self.assertEqual(score, 0.0)

    def test_repetition_score_many_repeats(self) -> None:
        """Many repeats → higher score (easier)."""
        score = compute_repetition_score(10, 10)
        self.assertGreater(score, 0.6)

    def test_repetition_score_is_a_share_of_the_length(self) -> None:
        """Under the cap, the score is the repeats per move."""
        self.assertAlmostEqual(compute_repetition_score(3, 10), 0.3)

    def test_repetition_score_capped(self) -> None:
        """Repeats alone cannot push the score beyond the cap."""
        score = compute_repetition_score(100, 10)
        self.assertEqual(score, 0.7)

    def test_repetition_score_zero_stm(self) -> None:
        """Zero STM → nothing to repeat → score 1."""
        score = compute_repetition_score(0, 0)
        self.assertEqual(score, 1.0)


class FaceFamiliarityScoreTestCase(unittest.TestCase):
    """Tests for compute_face_familiarity_score."""

    def test_ru_only(self) -> None:
        """R and U only → high score."""
        algo = Algorithm.parse_moves("R U R' U'")
        moves = [m for m in algo if not m.is_pause]
        score = compute_face_familiarity_score(moves)
        self.assertGreater(score, 0.75)

    def test_all_faces(self) -> None:
        """All 6 faces → minimum score."""
        algo = Algorithm.parse_moves('R U F L D B')
        moves = [m for m in algo if not m.is_pause]
        score = compute_face_familiarity_score(moves)
        self.assertEqual(score, 0.0)

    def test_familiarity_in_range(self) -> None:
        """No face is so familiar that using it lowers the cost."""
        for face, familiarity in FACE_FAMILIARITY.items():
            with self.subTest(face=face):
                self.assertGreaterEqual(familiarity, 0.0)
                self.assertLessEqual(familiarity, 1.0)

    def test_faces_share_the_whole_scale(self) -> None:
        """The costs of the six faces add up to 1: all of them score 0."""
        self.assertAlmostEqual(
            sum(
                1.0 - compute_face_familiarity_score(
                    list(Algorithm.parse_moves(face)),
                )
                for face in FACE_FAMILIARITY
            ),
            1.0,
        )

    def test_empty(self) -> None:
        """No face moves → score 1."""
        score = compute_face_familiarity_score([])
        self.assertEqual(score, 1.0)

    def test_fully_familiar_faces_cost_nothing(self) -> None:
        """Faces with familiarity 1.0 add no unfamiliarity cost."""
        weights = {'R': 1.0, 'U': 1.0, 'F': 1.0, 'L': 0.5, 'D': 0.5, 'B': 0.5}
        algo = Algorithm.parse_moves('R U F')
        moves = [m for m in algo if not m.is_pause]
        with patch('cubing_algs.memory.FACE_FAMILIARITY', weights):
            score = compute_face_familiarity_score(moves)
        # Only the face count cost applies (1 - 3/6 * 0.6 = 0.7)
        self.assertAlmostEqual(score, 0.7, delta=0.01)

    def test_unfamiliar_faces_penalized(self) -> None:
        """B and D moves should score lower than R and U."""
        algo_ru = Algorithm.parse_moves("R U R' U'")
        algo_bd = Algorithm.parse_moves("B D B' D'")
        moves_ru = [m for m in algo_ru if not m.is_pause]
        moves_bd = [m for m in algo_bd if not m.is_pause]
        score_ru = compute_face_familiarity_score(moves_ru)
        score_bd = compute_face_familiarity_score(moves_bd)
        self.assertLess(score_bd, score_ru)


class FlowMemoryScoreTestCase(unittest.TestCase):
    """Tests for compute_flow_memory_score."""

    def test_zero_stm(self) -> None:
        """Zero STM → nothing to interrupt → score 1."""
        score = compute_flow_memory_score(0, 0)
        self.assertEqual(score, 1.0)

    def test_no_interruptions(self) -> None:
        """No interruptions → score 1."""
        score = compute_flow_memory_score(0, 10)
        self.assertEqual(score, 1.0)

    def test_interruptions_are_a_share_of_the_length(self) -> None:
        """The loss follows the interruptions per move."""
        score = compute_flow_memory_score(2, 10)
        self.assertGreater(score, 0.0)
        self.assertLess(score, 1.0)
        self.assertAlmostEqual(compute_flow_memory_score(4, 20), score)
        self.assertAlmostEqual(
            1.0 - score,
            2 * (1.0 - compute_flow_memory_score(1, 10)),
        )

    def test_many_interruptions(self) -> None:
        """Many interruptions → low score."""
        score = compute_flow_memory_score(10, 10)
        self.assertLess(score, 0.5)

    def test_floored_at_0(self) -> None:
        """Score should not go below 0."""
        score = compute_flow_memory_score(100, 10)
        self.assertEqual(score, 0.0)


class MoveFamiliarityScoreTestCase(unittest.TestCase):
    """Tests for compute_move_familiarity_score."""

    def test_all_familiar(self) -> None:
        """All R/U moves → score 1."""
        algo = Algorithm.parse_moves("R U R' U'")
        moves = [m for m in algo if not m.is_pause]
        score = compute_move_familiarity_score(moves)
        self.assertEqual(score, 1.0)

    def test_all_unfamiliar(self) -> None:
        """All B/D moves → score 0."""
        algo = Algorithm.parse_moves("B D B' D'")
        moves = [m for m in algo if not m.is_pause]
        score = compute_move_familiarity_score(moves)
        self.assertEqual(score, 0.0)

    def test_mixed(self) -> None:
        """Mix of familiar and unfamiliar → between 0 and 1."""
        algo = Algorithm.parse_moves('R U B D')
        moves = [m for m in algo if not m.is_pause]
        score = compute_move_familiarity_score(moves)
        self.assertGreater(score, 0.0)
        self.assertLess(score, 1.0)

    def test_empty(self) -> None:
        """No moves → score 1."""
        score = compute_move_familiarity_score([])
        self.assertEqual(score, 1.0)

    def test_rotations_unfamiliar(self) -> None:
        """Rotation moves count as unfamiliar."""
        algo = Algorithm.parse_moves('x y z')
        moves = [m for m in algo if not m.is_pause]
        score = compute_move_familiarity_score(moves)
        self.assertEqual(score, 0.0)

    def test_slice_moves_unfamiliar(self) -> None:
        """Slice moves count as unfamiliar."""
        algo = Algorithm.parse_moves('M E S')
        moves = [m for m in algo if not m.is_pause]
        score = compute_move_familiarity_score(moves)
        self.assertEqual(score, 0.0)

    def test_unfamiliar_percent_empty(self) -> None:
        """No moves → 0% unfamiliar."""
        self.assertEqual(compute_unfamiliar_percent([]), 0.0)

    def test_unfamiliar_percent_mixed(self) -> None:
        """Half unfamiliar moves → 50%."""
        algo = Algorithm.parse_moves('R U B D')
        moves = [m for m in algo if not m.is_pause]
        self.assertEqual(compute_unfamiliar_percent(moves), 0.5)


class MemoryRatingTestCase(unittest.TestCase):
    """Tests for get_memory_rating."""

    def test_trivial(self) -> None:
        """Score 0.8-1.0 → Trivial."""
        self.assertEqual(get_memory_rating(1.0), 'Trivial')
        self.assertEqual(get_memory_rating(0.9), 'Trivial')
        self.assertEqual(get_memory_rating(0.8), 'Trivial')

    def test_easy(self) -> None:
        """Score 0.6-0.8 → Easy."""
        self.assertEqual(get_memory_rating(0.799), 'Easy')
        self.assertEqual(get_memory_rating(0.6), 'Easy')

    def test_moderate(self) -> None:
        """Score 0.4-0.6 → Moderate."""
        self.assertEqual(get_memory_rating(0.599), 'Moderate')
        self.assertEqual(get_memory_rating(0.4), 'Moderate')

    def test_hard(self) -> None:
        """Score 0.2-0.4 → Hard."""
        self.assertEqual(get_memory_rating(0.399), 'Hard')
        self.assertEqual(get_memory_rating(0.2), 'Hard')

    def test_very_hard(self) -> None:
        """Score 0-0.2 → Very Hard."""
        self.assertEqual(get_memory_rating(0.199), 'Very Hard')
        self.assertEqual(get_memory_rating(0.0), 'Very Hard')

    def test_negative_score(self) -> None:
        """Negative score → Very Hard (fallback)."""
        self.assertEqual(get_memory_rating(-1.0), 'Very Hard')


# --- Integration Tests ---


class ComputeMemoryIntegrationTestCase(unittest.TestCase):
    """Integration tests for compute_memory with real algorithms."""

    def test_weights_sum_to_one(self) -> None:
        """The score is a mean: its weights must sum to 1.0."""
        self.assertAlmostEqual(
            WEIGHT_LENGTH
            + WEIGHT_CHUNK
            + WEIGHT_STRUCTURE
            + WEIGHT_REPETITION
            + WEIGHT_FACE_FAMILIARITY
            + WEIGHT_FLOW
            + WEIGHT_MOVE_FAMILIARITY,
            1.0,
        )

    def test_sexy_move(self) -> None:
        """R U R' U' → Trivial (1 trigger, RU only)."""
        algo = Algorithm.parse_moves("R U R' U'")
        mem = algo.memory
        self.assertIsInstance(mem, MemoryData)
        self.assertGreater(mem.memory_score, 0.75)
        self.assertIn(mem.memory_rating, ('Trivial', 'Easy'))

    def test_sune(self) -> None:
        """Sune → Easy."""
        algo = Algorithm.parse_moves("R U R' U R U2 R'")
        mem = algo.memory
        self.assertGreater(mem.memory_score, 0.55)
        self.assertIn(mem.memory_rating, ('Trivial', 'Easy'))

    def test_timing_does_not_change_memory_analysis(self) -> None:
        """
        Test that timing an algorithm leaves every metric untouched.

        Algorithms carrying repetitions are the discriminating ones:
        repetition counting compares move strings, and a timestamp makes
        every move string unique.
        """
        for moves in [
            "R U R' U' R' F R F'",
            'M2 U M2 U2 M2 U M2',
            "R U R' U' R' F R2 U' R' U' R U R' F'",
            "R U R' U R U2 R'",
        ]:
            with self.subTest(moves=moves):
                algo = Algorithm.parse_moves(moves)
                timed = algo.transform(time_moves(150))

                self.assertEqual(compute_memory(timed), compute_memory(algo))

    def test_timed_moves_keep_their_repetitions(self) -> None:
        """Test that repeated patterns are still found on timed moves."""
        algo = Algorithm.parse_moves('M2 U M2 U2 M2 U M2')
        timed = algo.transform(time_moves(150))

        self.assertGreater(compute_memory(timed).repeated_patterns, 0)

    def test_injected_analyses_match_computed(self) -> None:
        """Test that passing the analyses gives the same result."""
        for moves in [
            "R U R' U' R' F R F'",
            'M2 U M2 U2 M2 U M2',
            "R U R' U' R' F R2 U' R' U' R U R' F'",
            "[R U: [R', F]] x y'",
        ]:
            with self.subTest(moves=moves):
                algo = Algorithm.parse_moves(moves)

                self.assertEqual(
                    compute_memory(
                        algo,
                        structure=algo.structure,
                        ergonomics=algo.ergonomics,
                    ),
                    compute_memory(algo),
                )

    def test_t_perm(self) -> None:
        """T-Perm → Moderate."""
        algo = Algorithm.parse_moves("R U R' U' R' F R2 U' R' U' R U R' F'")
        mem = algo.memory
        self.assertGreater(mem.memory_score, 0.35)
        self.assertLess(mem.memory_score, 0.7)

    def test_t_perm_exact_data(self) -> None:
        """T-Perm → the raw data counted by hand, and their scores."""
        mem = Algorithm.parse_moves(
            "R U R' U' R' F R2 U' R' U' R U R' F'",
        ).memory

        self.assertEqual(mem.move_count, 14)
        # Two Sexy Moves of 4 moves, and the 6 moves left alone
        self.assertEqual(mem.distinct_triggers, 1)
        self.assertEqual(mem.trigger_coverage_percent, 8 / 14)
        self.assertEqual(mem.effective_chunks, 2 + 6)
        # R, U and F
        self.assertEqual(mem.distinct_faces, 3)
        self.assertEqual(mem.unfamiliar_move_percent, 0.0)
        self.assertTrue(mem.has_structure)
        # R U, U R', R' U', U' R' and R U R' are each played twice
        self.assertEqual(mem.repeated_patterns, 5)
        self.assertAlmostEqual(mem.repetition_score, 5 / 14)

    def test_memory_score_is_the_weighted_mean(self) -> None:
        """Every sub-score adds its weight to the score, at both ends."""
        for moves in (
                "R U R' U' R' F R2 U' R' U' R U R' F'",
                # Over 0.9, then under 0.1
                "x y x' y'",
                "U2 D' L R' B F' D2 U' L2 R' B2 F' D' U' R' L U' D'",
        ):
            with self.subTest(moves=moves):
                mem = Algorithm.parse_moves(moves).memory

                self.assertAlmostEqual(
                    mem.memory_score,
                    mem.length_score * WEIGHT_LENGTH
                    + mem.chunk_score * WEIGHT_CHUNK
                    + mem.structure_score * WEIGHT_STRUCTURE
                    + mem.repetition_score * WEIGHT_REPETITION
                    + mem.face_familiarity_score * WEIGHT_FACE_FAMILIARITY
                    + mem.flow_score * WEIGHT_FLOW
                    + mem.move_familiarity_score * WEIGHT_MOVE_FAMILIARITY,
                )

    def test_no_structure(self) -> None:
        """Nothing repeated nor undone → no structure, score 0."""
        mem = Algorithm.parse_moves('R U F').memory
        self.assertFalse(mem.has_structure)
        self.assertEqual(mem.structure_score, 0.0)

    def test_empty_algorithm(self) -> None:
        """Empty algorithm → maximum scores, Trivial."""
        algo = Algorithm.parse_moves('')
        mem = compute_memory(algo)
        self.assertEqual(mem.memory_score, 1.0)
        self.assertEqual(mem.memory_rating, 'Trivial')
        self.assertEqual(mem.move_count, 0)
        self.assertEqual(mem.effective_chunks, 0)
        for field in (
            'length_score', 'chunk_score', 'structure_score',
            'repetition_score', 'face_familiarity_score',
            'flow_score', 'move_familiarity_score',
        ):
            self.assertEqual(getattr(mem, field), 1.0, msg=field)
        for field in (
            'distinct_triggers', 'trigger_coverage_percent',
            'distinct_faces', 'has_structure', 'repeated_patterns',
            'unfamiliar_move_percent',
        ):
            self.assertEqual(getattr(mem, field), 0, msg=field)

    def test_single_move(self) -> None:
        """Single move → easy."""
        algo = Algorithm.parse_moves('R')
        mem = algo.memory
        self.assertGreater(mem.memory_score, 0.6)
        self.assertEqual(mem.move_count, 1)

    def test_all_pauses(self) -> None:
        """All-pause algorithm → treated as empty."""
        algo = Algorithm.parse_moves('. . .')
        mem = compute_memory(algo)
        self.assertEqual(mem.memory_score, 1.0)
        self.assertEqual(mem.memory_rating, 'Trivial')

    def test_only_rotations(self) -> None:
        """Only rotations → maximum familiarity penalty."""
        algo = Algorithm.parse_moves("x y z x' y' z'")
        mem = algo.memory
        self.assertEqual(mem.move_familiarity_score, 0.0)
        self.assertEqual(mem.distinct_faces, 0)
        # A rotation is no slice turn: nothing to group, nothing to cover
        self.assertEqual(mem.effective_chunks, 0)
        self.assertEqual(mem.trigger_coverage_percent, 0.0)


# --- Comparison Tests ---


class MemoryComparisonTestCase(unittest.TestCase):
    """Verify relative ordering of memorability."""

    def test_sexy_easier_than_sune(self) -> None:
        """Sexy move should be easier than Sune."""
        sexy = Algorithm.parse_moves("R U R' U'").memory
        sune = Algorithm.parse_moves("R U R' U R U2 R'").memory
        self.assertGreater(sexy.memory_score, sune.memory_score)

    def test_sune_easier_than_t_perm(self) -> None:
        """Sune should be easier than T-Perm."""
        sune = Algorithm.parse_moves("R U R' U R U2 R'").memory
        t_perm = Algorithm.parse_moves(
            "R U R' U' R' F R2 U' R' U' R U R' F'",
        ).memory
        self.assertGreater(sune.memory_score, t_perm.memory_score)

    def test_short_easier_than_long(self) -> None:
        """Short algorithm should be easier than long one."""
        short = Algorithm.parse_moves("R U R'").memory
        long_alg = Algorithm.parse_moves(
            "R U R' U R U2 R' U2 R' F R F' R U R' U' R' F R F'",
        ).memory
        self.assertGreater(short.memory_score, long_alg.memory_score)


# --- Anchor Tests for higher-is-easier semantics ---


class MemorySemanticsAnchorTestCase(unittest.TestCase):
    """Anchor the 0.0-1.0 higher-is-easier semantics of memory scores."""

    def test_sexy_move_scores_high(self) -> None:
        """R U R' U' is very easy to memorize → high score."""
        mem = Algorithm.parse_moves("R U R' U'").memory
        self.assertGreater(mem.memory_score, 0.75)
        self.assertIn(mem.memory_rating, ('Trivial', 'Easy'))

    def test_sune_scores_high(self) -> None:
        """Sune is easy to memorize → score above midpoint."""
        mem = Algorithm.parse_moves("R U R' U R U2 R'").memory
        self.assertGreater(mem.memory_score, 0.55)

    def test_long_multi_face_scores_low(self) -> None:
        """Long algorithm over many faces is hard → low score."""
        mem = Algorithm.parse_moves(
            "F B' D L' B U D' R F' L U2 B' D2 R' F2 L' B2 D' R2 U'",
        ).memory
        self.assertLess(mem.memory_score, 0.4)

    def test_empty_algorithm_scores_max(self) -> None:
        """Nothing to memorize is trivially easy → maximum score."""
        mem = compute_memory(Algorithm.parse_moves(''))
        self.assertEqual(mem.memory_score, 1.0)
        self.assertEqual(mem.memory_rating, 'Trivial')

    def test_unfamiliar_moves_lower_score(self) -> None:
        """Same shape on unfamiliar faces → lower score."""
        familiar = Algorithm.parse_moves("R U R' U'").memory
        unfamiliar = Algorithm.parse_moves("B D B' D'").memory
        self.assertLess(unfamiliar.memory_score, familiar.memory_score)

    def test_easier_algorithms_rank_higher(self) -> None:
        """Sexy > Sune > T-Perm in memorability."""
        sexy = Algorithm.parse_moves("R U R' U'").memory
        sune = Algorithm.parse_moves("R U R' U R U2 R'").memory
        t_perm = Algorithm.parse_moves(
            "R U R' U' R' F R2 U' R' U' R U R' F'",
        ).memory
        self.assertGreater(sexy.memory_score, sune.memory_score)
        self.assertGreater(sune.memory_score, t_perm.memory_score)


# --- Property Tests ---


class MemoryPropertyTestCase(unittest.TestCase):
    """Property-based tests for memory scores."""

    ALGORITHMS: ClassVar[list[str]] = [
        '',
        'R',
        "R U R' U'",
        "R U R' U R U2 R'",
        "R U R' U' R' F R2 U' R' U' R U R' F'",
        "F R U R' U' F'",
        "R' D' R D R' D' R D",
        'x y z',
        'M E S',
        "B D B' D'",
        '. . .',
    ]

    def test_score_in_range(self) -> None:
        """Memory score always in [0, 1]."""
        for alg_str in self.ALGORITHMS:
            with self.subTest(alg=alg_str):
                algo = Algorithm.parse_moves(alg_str)
                mem = compute_memory(algo)
                self.assertGreaterEqual(mem.memory_score, 0.0)
                self.assertLessEqual(mem.memory_score, 1.0)

    def test_rating_always_valid(self) -> None:
        """Rating is always one of the valid strings."""
        valid_ratings = {'Trivial', 'Easy', 'Moderate', 'Hard', 'Very Hard'}
        for alg_str in self.ALGORITHMS:
            with self.subTest(alg=alg_str):
                algo = Algorithm.parse_moves(alg_str)
                mem = compute_memory(algo)
                self.assertIn(mem.memory_rating, valid_ratings)

    def test_sub_scores_in_range(self) -> None:
        """All sub-scores should be in [0, 1]."""
        for alg_str in self.ALGORITHMS:
            with self.subTest(alg=alg_str):
                algo = Algorithm.parse_moves(alg_str)
                mem = compute_memory(algo)
                for field in (
                    'length_score', 'chunk_score', 'structure_score',
                    'repetition_score', 'face_familiarity_score',
                    'flow_score', 'move_familiarity_score',
                ):
                    value = getattr(mem, field)
                    self.assertGreaterEqual(
                        value, 0.0, msg=f'{field}={value} < 0',
                    )
                    self.assertLessEqual(
                        value, 1.0, msg=f'{field}={value} > 1',
                    )

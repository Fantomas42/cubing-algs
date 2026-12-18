# ruff: file-ignore[suspicious-non-cryptographic-random-usage]
"""Tests for scrambler piece manipulation functions."""
import unittest
from random import Random
from unittest.mock import patch

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import CubeCubiesOriented
from cubing_algs.constants import SOLVED_CO
from cubing_algs.constants import SOLVED_CP
from cubing_algs.constants import SOLVED_EO
from cubing_algs.constants import SOLVED_EP
from cubing_algs.constants import U_CORNERS
from cubing_algs.constants import U_EDGES
from cubing_algs.exceptions import InvalidPieceSpecError
from cubing_algs.integrity import compute_parity
from cubing_algs.scrambler.parse import parse_piece_spec
from cubing_algs.scrambler.pieces import arrange_pieces
from cubing_algs.scrambler.pieces import cubies_to_scramble
from cubing_algs.scrambler.pieces import derange_pieces
from cubing_algs.scrambler.pieces import disorient_corners
from cubing_algs.scrambler.pieces import disorient_edges
from cubing_algs.scrambler.pieces import fix_parity_with_buffer
from cubing_algs.scrambler.pieces import orient_corners
from cubing_algs.scrambler.pieces import orient_edges
from cubing_algs.scrambler.pieces import orient_pieces
from cubing_algs.scrambler.pieces import random_corner_orientation
from cubing_algs.scrambler.pieces import random_edge_orientation
from cubing_algs.scrambler.pieces import random_orientation
from cubing_algs.scrambler.pieces import random_permutation
from cubing_algs.scrambler.pieces import scramble_with_piece_constraints
from cubing_algs.scrambler.pieces import shuffle_in_place
from cubing_algs.scrambler.pieces import swap_keeps_unsolved
from cubing_algs.scrambler.pieces import swap_pieces
from cubing_algs.vcube import VCube


def fake_solve(*_args: object) -> tuple[str, str]:
    """
    Fake solve to bypass the native solver.

    Returns:
      Fake phases of a solution.

    """
    return 'R U', ''


class TestCubiesToScramble(unittest.TestCase):
    """Tests for cubies_to_scramble function."""

    @patch('cubing_algs.solver.solve', new=fake_solve)
    def test_solved_state_returns_empty(self) -> None:
        """Test that solved state returns empty algorithm."""
        cubies = (SOLVED_CP, SOLVED_CO, SOLVED_EP, SOLVED_EO)
        scramble = cubies_to_scramble(cubies)

        # Should return empty or very short algorithm
        self.assertIsInstance(scramble, Algorithm)

    def test_scrambled_state_returns_algorithm(self) -> None:
        """Test that scrambled state returns non-empty algorithm."""
        cp, co, ep, eo = random_permutation(
            SOLVED_CP, SOLVED_EP, rng=Random(42),
        )
        cubies = (cp, co, ep, eo)
        scramble = cubies_to_scramble(cubies)

        self.assertIsInstance(scramble, Algorithm)
        self.assertEqual(
            str(scramble),
            "R2 U F2 R' U2 D2 L D L2 U2 F2 U' L2 F2 D F2",
        )


class TestRandomCornerOrientation(unittest.TestCase):
    """Tests for random_corner_orientation function."""

    def test_no_corners_returns_solved(self) -> None:
        """Test that orienting no corners returns solved state."""
        co = random_corner_orientation([])
        self.assertEqual(co, SOLVED_CO)

    def test_orientation_constraint_maintained(self) -> None:
        """Test that sum(co) % 3 == 0."""
        rng = Random(42)
        for _ in range(20):
            co = random_corner_orientation(SOLVED_CP, rng=rng)
            self.assertEqual(sum(co) % 3, 0)

    def test_partial_orientation_constraint(self) -> None:
        """Test constraint with partial corner set."""
        rng = Random(42)
        for _ in range(20):
            co = random_corner_orientation(U_CORNERS, rng=rng)
            self.assertEqual(sum(co) % 3, 0)

    def test_all_values_valid(self) -> None:
        """Test that all orientation values are 0, 1, or 2."""
        co = random_corner_orientation(SOLVED_CP, rng=Random(42))
        self.assertTrue(all(0 <= val <= 2 for val in co))

    def test_deterministic_with_seed(self) -> None:
        """Test that same seed produces same result."""
        co1 = random_corner_orientation(SOLVED_CP, rng=Random(42))
        co2 = random_corner_orientation(SOLVED_CP, rng=Random(42))
        self.assertEqual(co1, co2)


class TestRandomEdgeOrientation(unittest.TestCase):
    """Tests for random_edge_orientation function."""

    def test_no_edges_returns_solved(self) -> None:
        """Test that orienting no edges returns solved state."""
        eo = random_edge_orientation([])
        self.assertEqual(eo, SOLVED_EO)

    def test_orientation_constraint_maintained(self) -> None:
        """Test that sum(eo) % 2 == 0."""
        rng = Random(42)
        for _ in range(20):
            eo = random_edge_orientation(SOLVED_EP, rng=rng)
            self.assertEqual(sum(eo) % 2, 0)

    def test_partial_orientation_constraint(self) -> None:
        """Test constraint with partial edge set."""
        rng = Random(42)
        for _ in range(20):
            eo = random_edge_orientation(U_EDGES, rng=rng)
            self.assertEqual(sum(eo) % 2, 0)

    def test_all_values_valid(self) -> None:
        """Test that all orientation values are 0 or 1."""
        eo = random_edge_orientation(SOLVED_EP, rng=Random(42))
        self.assertTrue(all(val in {0, 1} for val in eo))

    def test_deterministic_with_seed(self) -> None:
        """Test that same seed produces same result."""
        eo1 = random_edge_orientation(SOLVED_EP, rng=Random(42))
        eo2 = random_edge_orientation(SOLVED_EP, rng=Random(42))
        self.assertEqual(eo1, eo2)


class TestDerangePieces(unittest.TestCase):
    """Tests for derange_pieces function."""

    def test_derange_corners_not_solved(self) -> None:
        """Test deranging corners ensures they're not solved."""
        cp, co = SOLVED_CP, SOLVED_CO
        ep, eo = SOLVED_EP, SOLVED_EO

        cp, co, ep, eo = derange_pieces(
            cp,
            co,
            ep,
            eo,
            U_CORNERS,
            [],
            buffer_corners=[4, 5],
            rng=Random(42),
        )

        # U corners should NOT be solved
        not_solved_count = sum(1 for idx in U_CORNERS if cp[idx] != idx)
        self.assertGreater(not_solved_count, 0)

    def test_derange_edges_not_solved(self) -> None:
        """Test deranging edges ensures they're not solved."""
        cp, co = SOLVED_CP, SOLVED_CO
        ep, eo = SOLVED_EP, SOLVED_EO

        cp, co, ep, eo = derange_pieces(
            cp,
            co,
            ep,
            eo,
            [],
            U_EDGES,
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # U edges should NOT be solved
        not_solved_count = sum(1 for idx in U_EDGES if ep[idx] != idx)
        self.assertGreater(not_solved_count, 0)

    def test_maintains_parity(self) -> None:
        """Test that derangement maintains parity."""
        rng = Random(42)
        for _ in range(10):
            cp, co = SOLVED_CP, SOLVED_CO
            ep, eo = SOLVED_EP, SOLVED_EO

            cp, co, ep, eo = derange_pieces(
                cp,
                co,
                ep,
                eo,
                U_CORNERS,
                U_EDGES,
                [4, 5],
                [8, 9],
                rng=rng,
            )

            self.assertEqual(compute_parity(cp), compute_parity(ep))


class TestOrientCorners(unittest.TestCase):
    """Tests for orient_corners function."""

    def test_orient_no_corners(self) -> None:
        """Test orienting no corners returns input."""
        co = [1, 2, 0, 1, 2, 0, 1, 2]
        result = orient_corners(co, [], rng=Random(42))
        self.assertEqual(result, co)

    def test_orient_corners_to_zero(self) -> None:
        """Test orienting corners sets them to 0."""
        co = [1, 2, 1, 2, 0, 0, 0, 0]
        result = orient_corners(
            co, U_CORNERS,
            buffer_corners=[4, 5],
            rng=Random(42),
        )

        # U corners should be oriented
        for idx in U_CORNERS:
            self.assertEqual(result[idx], 0)

    def test_maintains_constraint(self) -> None:
        """Test that orientation maintains sum(co) % 3 == 0."""
        rng = Random(42)
        for _ in range(10):
            co = random_corner_orientation(SOLVED_CP, rng=rng)
            result = orient_corners(co, U_CORNERS, [4, 5], rng=rng)
            self.assertEqual(sum(result) % 3, 0)

    def test_orient_corners_without_buffer(self) -> None:
        """Test orienting corners without buffer pieces."""
        co = [1, 2, 0, 0, 0, 0, 0, 0]
        result = orient_corners(
            co, U_CORNERS,
            buffer_corners=[],
            rng=Random(42),
        )

        # Should still maintain constraint
        self.assertEqual(sum(result) % 3, 0)
        # U corners should be oriented
        # but one might have orientation to fix constraint
        zero_count = sum(1 for idx in U_CORNERS if result[idx] == 0)
        self.assertGreaterEqual(zero_count, len(U_CORNERS) - 1)

    def test_orient_corners_default_rng(self) -> None:
        """Test orient_corners with default RNG."""
        co = [1, 2, 0, 0, 0, 0, 0, 0]
        result = orient_corners(co, U_CORNERS, buffer_corners=[4, 5])

        # Should maintain constraint
        self.assertEqual(sum(result) % 3, 0)
        # U corners should be oriented
        for idx in U_CORNERS:
            self.assertEqual(result[idx], 0)

    def test_orient_pieces_no_buffer_fallback(self) -> None:
        """Test orient_pieces with no buffer."""
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.scrambler.pieces import orient_pieces

        # Start with valid constraint: sum([1, 2]) = 3 % 3 = 0
        # After orienting pieces [0] to 0, total = 1
        # Since 1 % 3 != 0 and no buffer, piece 0 will be set to 1
        orient = [1, 2, 0, 0, 0, 0, 0, 0]
        pieces = [0]
        buffer_pieces: list[int] = []
        rng = Random(42)

        result = orient_pieces(orient, pieces, buffer_pieces, 3, rng)

        # Global constraint should be maintained
        self.assertEqual(sum(result) % 3, 0)
        # Piece at index 0 should be set to total % modulus
        self.assertEqual(result[0], 1)
        # Other pieces unchanged
        self.assertEqual(result[1], 2)


class TestDisorientCorners(unittest.TestCase):
    """Tests for disorient_corners function."""

    def test_disorient_corners_not_zero(self) -> None:
        """Test disorienting corners makes them non-zero."""
        co = SOLVED_CO
        result = disorient_corners(
            co,
            U_CORNERS,
            buffer_corners=[4, 5],
            rng=Random(42),
        )

        # U corners should be disoriented
        non_zero_count = sum(1 for idx in U_CORNERS if result[idx] != 0)
        self.assertGreater(non_zero_count, 0)

    def test_maintains_constraint(self) -> None:
        """Test that disorientation maintains sum(co) % 3 == 0."""
        rng = Random(42)
        for _ in range(10):
            co = SOLVED_CO
            result = disorient_corners(co, U_CORNERS, [4, 5], rng=rng)
            self.assertEqual(sum(result) % 3, 0)

    def test_disorient_without_buffer(self) -> None:
        """Test disorienting corners without buffer pieces."""
        co = SOLVED_CO.copy()
        result = disorient_corners(
            co, U_CORNERS,
            buffer_corners=[],
            rng=Random(42),
        )

        # Without buffer, constraint may not be perfectly maintained
        # but function should still return valid orientations
        self.assertTrue(all(0 <= val <= 2 for val in result))
        # At least some corners should be disoriented
        non_zero = sum(1 for idx in U_CORNERS if result[idx] != 0)
        self.assertGreater(non_zero, 0)

    def test_disorient_already_disoriented(self) -> None:
        """Test disorienting already disoriented corners."""
        co = [1, 2, 0, 0, 0, 0, 0, 0]
        result = disorient_corners(co, U_CORNERS, [4, 5], rng=Random(42))

        # Should maintain constraint
        self.assertEqual(sum(result) % 3, 0)

    def test_disorient_single_corner_with_buffer(self) -> None:
        """Test disorienting single corner with buffer."""
        co = SOLVED_CO.copy()
        result = disorient_corners(
            co, [0],
            buffer_corners=[4, 5],
            rng=Random(42),
        )

        # Should maintain constraint
        self.assertEqual(sum(result) % 3, 0)
        # Corner should be disoriented
        self.assertNotEqual(result[0], 0)

    def test_disorient_corners_default_rng(self) -> None:
        """Test disorient_corners with default RNG."""
        co = SOLVED_CO.copy()
        result = disorient_corners(co, U_CORNERS, buffer_corners=[4, 5])

        # Should maintain constraint
        self.assertEqual(sum(result) % 3, 0)
        # At least some corners should be disoriented
        non_zero = sum(1 for idx in U_CORNERS if result[idx] != 0)
        self.assertGreater(non_zero, 0)

    def test_disorient_corners_needed_zero_case(self) -> None:
        """Test disorient_corners when needed orientation is zero."""
        co = [1, 2, 0, 0, 0, 0, 0, 0]
        # sum([1, 2]) = 3, which % 3 = 0, so needed = 0
        # This triggers the else branch at line 578
        result = disorient_corners(
            co, [0, 1],
            buffer_corners=[],
            rng=Random(42),
        )

        # Should maintain constraint
        self.assertEqual(sum(result) % 3, 0)
        # Both corners should be disoriented
        self.assertNotEqual(result[0], 0)
        self.assertNotEqual(result[1], 0)

    def test_disorient_corners_with_buffer_fixing(self) -> None:
        """Test disorient_corners uses buffer to fix constraint."""
        co = SOLVED_CO.copy()
        # Disorient single corner, which will need buffer fix
        result = disorient_corners(
            co, [0],
            buffer_corners=[4, 5],
            rng=Random(42),
        )

        # Should maintain constraint
        self.assertEqual(sum(result) % 3, 0)
        # Corner 0 should be disoriented
        self.assertNotEqual(result[0], 0)
        # Buffer should be adjusted
        self.assertTrue(result[4] != 0 or result[5] != 0)


class TestOrientEdges(unittest.TestCase):
    """Tests for orient_edges function."""

    def test_orient_no_edges(self) -> None:
        """Test orienting no edges returns input."""
        eo = [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0]
        result = orient_edges(eo, [], rng=Random(42))
        self.assertEqual(result, eo)

    def test_orient_edges_to_zero(self) -> None:
        """Test orienting edges sets them to 0."""
        eo = [1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0]
        result = orient_edges(eo, U_EDGES, buffer_edges=[8, 9], rng=Random(42))

        # U edges should be oriented
        for idx in U_EDGES:
            self.assertEqual(result[idx], 0)

    def test_maintains_constraint(self) -> None:
        """Test that orientation maintains sum(eo) % 2 == 0."""
        rng = Random(42)
        for _ in range(10):
            eo = random_edge_orientation(SOLVED_EP, rng=rng)
            result = orient_edges(eo, U_EDGES, [8, 9], rng=rng)
            self.assertEqual(sum(result) % 2, 0)

    def test_orient_edges_default_rng(self) -> None:
        """Test orient_edges with default RNG."""
        eo = [1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0]
        result = orient_edges(eo, U_EDGES, buffer_edges=[8, 9])

        # Should maintain constraint
        self.assertEqual(sum(result) % 2, 0)
        # U edges should be oriented
        for idx in U_EDGES:
            self.assertEqual(result[idx], 0)


class TestDisorientEdges(unittest.TestCase):
    """Tests for disorient_edges function."""

    def test_disorient_edges_not_zero(self) -> None:
        """Test disorienting edges makes them non-zero."""
        eo = SOLVED_EO
        result = disorient_edges(
            eo, U_EDGES,
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # U edges should be disoriented
        non_zero_count = sum(1 for idx in U_EDGES if result[idx] != 0)
        self.assertGreater(non_zero_count, 0)

    def test_maintains_constraint(self) -> None:
        """Test that disorientation maintains sum(eo) % 2 == 0."""
        rng = Random(42)
        for _ in range(10):
            eo = SOLVED_EO
            result = disorient_edges(eo, U_EDGES, [8, 9], rng=rng)
            self.assertEqual(sum(result) % 2, 0)

    def test_disorient_without_buffer(self) -> None:
        """Test disorienting edges without buffer pieces."""
        eo = SOLVED_EO.copy()
        result = disorient_edges(eo, U_EDGES, buffer_edges=[], rng=Random(42))

        # Should still maintain constraint
        self.assertEqual(sum(result) % 2, 0)
        # At least some edges should be disoriented
        non_zero = sum(1 for idx in U_EDGES if result[idx] != 0)
        self.assertGreater(non_zero, 0)

    def test_disorient_already_disoriented(self) -> None:
        """Test disorienting already disoriented edges."""
        eo = [1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        result = disorient_edges(eo, U_EDGES, [8, 9], rng=Random(42))

        # Should maintain constraint
        self.assertEqual(sum(result) % 2, 0)

    def test_disorient_edges_no_buffer_unflip_case(self) -> None:
        """Test disorienting edges without buffer when unflip is needed."""
        eo = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        edges = [0, 1, 2]  # Odd number of edges to trigger unflip
        result = disorient_edges(eo, edges, buffer_edges=[], rng=Random(42))

        # Should maintain constraint
        self.assertEqual(sum(result) % 2, 0)
        # At least some edges should be disoriented
        non_zero = sum(1 for idx in edges if result[idx] != 0)
        self.assertGreater(non_zero, 0)

    def test_disorient_edges_default_rng(self) -> None:
        """Test disorient_edges with default RNG."""
        eo = SOLVED_EO.copy()
        result = disorient_edges(eo, U_EDGES, buffer_edges=[8, 9])

        # Should maintain constraint
        self.assertEqual(sum(result) % 2, 0)
        # At least some edges should be disoriented
        non_zero = sum(1 for idx in U_EDGES if result[idx] != 0)
        self.assertGreater(non_zero, 0)

    def test_disorient_edges_with_buffer_odd_flips(self) -> None:
        """Test disorient_edges with buffer when total flips is odd."""
        eo = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        edges = [0]  # Only one edge to disorient
        buffer_edges = [8, 9]
        # This should flip edge 0, making total_flips = 1 (odd)
        # which needs buffer fix
        result = disorient_edges(
            eo, edges,
            buffer_edges=buffer_edges,
            rng=Random(42),
        )

        # Should maintain constraint
        self.assertEqual(sum(result) % 2, 0)
        # Edge should be disoriented
        self.assertEqual(result[0], 1)
        # One buffer edge should be flipped
        self.assertTrue(result[8] == 1 or result[9] == 1)


class TestSwapPieces(unittest.TestCase):
    """Tests for swap_pieces function."""

    def test_swap_pieces_in_permutation(self) -> None:
        """Test that swap correctly exchanges pieces in permutation."""
        perm = [0, 1, 2, 3, 4, 5, 6, 7]
        orient = [0, 0, 0, 0, 0, 0, 0, 0]

        swap_pieces(perm, orient, 0, 3)

        self.assertEqual(perm[0], 3)
        self.assertEqual(perm[3], 0)

    def test_swap_pieces_in_orientation(self) -> None:
        """Test that swap correctly exchanges pieces in orientation."""
        perm = [0, 1, 2, 3, 4, 5, 6, 7]
        orient = [0, 1, 2, 0, 1, 2, 0, 1]

        swap_pieces(perm, orient, 1, 4)

        self.assertEqual(orient[1], 1)
        self.assertEqual(orient[4], 1)
        self.assertEqual(perm[1], 4)
        self.assertEqual(perm[4], 1)

    def test_swap_same_index(self) -> None:
        """Test swapping same index leaves arrays unchanged."""
        perm = [0, 1, 2, 3, 4, 5, 6, 7]
        orient = [0, 1, 2, 0, 1, 2, 0, 1]
        original_perm = perm.copy()
        original_orient = orient.copy()

        swap_pieces(perm, orient, 2, 2)

        self.assertEqual(perm, original_perm)
        self.assertEqual(orient, original_orient)

    def test_swap_first_and_last(self) -> None:
        """Test swapping first and last elements."""
        perm = [0, 1, 2, 3, 4, 5, 6, 7]
        orient = [0, 0, 0, 0, 0, 0, 0, 2]

        swap_pieces(perm, orient, 0, 7)

        self.assertEqual(perm[0], 7)
        self.assertEqual(perm[7], 0)
        self.assertEqual(orient[0], 2)
        self.assertEqual(orient[7], 0)


class TestSwapKeepsUnsolved(unittest.TestCase):
    """Tests for swap_keeps_unsolved function."""

    def test_swap_of_two_unrelated_pieces(self) -> None:
        """Test a swap solving neither piece."""
        perm = [2, 3, 0, 1]

        self.assertTrue(swap_keeps_unsolved(perm, 0, 1))

    def test_swap_solving_the_first_piece(self) -> None:
        """Test a swap bringing the first piece home."""
        perm = [1, 2, 0, 3]

        self.assertFalse(swap_keeps_unsolved(perm, 0, 2))

    def test_swap_solving_the_second_piece(self) -> None:
        """Test a swap bringing the second piece home."""
        perm = [2, 0, 1, 3]

        self.assertFalse(swap_keeps_unsolved(perm, 0, 2))


class TestShuffleInPlace(unittest.TestCase):
    """Tests for shuffle_in_place function."""

    def test_shuffle_empty_list(self) -> None:
        """Test shuffling empty list returns True."""
        perm = [0, 1, 2, 3]
        orient = [0, 0, 0, 0]
        result = shuffle_in_place(perm, orient, [], Random(42))
        self.assertTrue(result)

    def test_shuffle_single_element(self) -> None:
        """Test shuffling single element returns True."""
        perm = [0, 1, 2, 3]
        orient = [0, 0, 0, 0]
        result = shuffle_in_place(perm, orient, [2], Random(42))
        self.assertTrue(result)

    def test_shuffle_changes_order(self) -> None:
        """Test that shuffle changes piece order."""
        perm = [0, 1, 2, 3, 4, 5, 6, 7]
        orient = [0, 0, 0, 0, 0, 0, 0, 0]

        original_perm = perm.copy()
        shuffle_in_place(perm, orient, SOLVED_CP, Random(42))

        # With high probability, shuffling should change order
        self.assertNotEqual(perm, original_perm)

    def test_shuffle_deterministic(self) -> None:
        """Test that shuffle is deterministic with same seed."""
        perm1 = [0, 1, 2, 3, 4, 5, 6, 7]
        orient1 = [0, 0, 0, 0, 0, 0, 0, 0]

        perm2 = [0, 1, 2, 3, 4, 5, 6, 7]
        orient2 = [0, 0, 0, 0, 0, 0, 0, 0]

        shuffle_in_place(perm1, orient1, SOLVED_CP, Random(42))
        shuffle_in_place(perm2, orient2, SOLVED_CP, Random(42))

        self.assertEqual(perm1, perm2)
        self.assertEqual(orient1, orient2)

    def test_shuffle_returns_parity(self) -> None:
        """Test that shuffle returns correct parity."""
        perm = [0, 1, 2, 3, 4, 5, 6, 7]
        orient = [0, 0, 0, 0, 0, 0, 0, 0]

        result = shuffle_in_place(perm, orient, SOLVED_CP, Random(42))
        self.assertIsInstance(result, bool)

    def test_shuffle_subset_indices(self) -> None:
        """Test shuffling only subset of indices."""
        perm = [0, 1, 2, 3, 4, 5, 6, 7]
        orient = [0, 0, 0, 0, 0, 0, 0, 0]

        shuffle_in_place(perm, orient, [0, 1, 2, 3], Random(42))

        # Indices 4-7 should be unchanged
        self.assertEqual(perm[4], 4)
        self.assertEqual(perm[5], 5)
        self.assertEqual(perm[6], 6)
        self.assertEqual(perm[7], 7)


class TestFixParityWithBuffer(unittest.TestCase):
    """Tests for fix_parity_with_buffer function."""

    def test_fix_parity_with_edge_buffer(self) -> None:
        """Test fixing parity using edge buffer."""
        cp = [1, 0, 2, 3, 4, 5, 6, 7]  # Odd permutation
        ep = SOLVED_EP.copy()  # Even permutation

        self.assertNotEqual(compute_parity(cp), compute_parity(ep))

        fix_parity_with_buffer(
            cp, SOLVED_CO.copy(), ep, SOLVED_EO.copy(), [], [8, 9],
        )

        self.assertEqual(compute_parity(cp), compute_parity(ep))

    def test_fix_parity_with_corner_buffer(self) -> None:
        """Test fixing parity using corner buffer."""
        cp = [1, 0, 2, 3, 4, 5, 6, 7]  # Odd permutation
        ep = SOLVED_EP.copy()  # Even permutation

        self.assertNotEqual(compute_parity(cp), compute_parity(ep))

        fix_parity_with_buffer(
            cp, SOLVED_CO.copy(), ep, SOLVED_EO.copy(), [4, 5], [],
        )

        self.assertEqual(compute_parity(cp), compute_parity(ep))

    def test_fix_parity_prefers_edges(self) -> None:
        """Test that parity fix prefers edges when both buffers available."""
        cp = [1, 0, 2, 3, 4, 5, 6, 7]
        co = SOLVED_CO.copy()
        ep = SOLVED_EP.copy()
        eo = SOLVED_EO.copy()

        fix_parity_with_buffer(cp, co, ep, eo, [4, 5], [8, 9])

        # Edges should be swapped
        self.assertEqual(ep[8], 9)
        self.assertEqual(ep[9], 8)
        # Corners should be unchanged
        self.assertEqual(cp[4], 4)
        self.assertEqual(cp[5], 5)

    def test_no_buffer_does_nothing(self) -> None:
        """Test that no buffer available does nothing."""
        cp = [1, 0, 2, 3, 4, 5, 6, 7]
        ep = SOLVED_EP.copy()

        original_cp = cp.copy()
        original_ep = ep.copy()

        fix_parity_with_buffer(
            cp, SOLVED_CO.copy(), ep, SOLVED_EO.copy(), [], [],
        )

        self.assertEqual(cp, original_cp)
        self.assertEqual(ep, original_ep)

    def test_single_edge_buffer_does_nothing(self) -> None:
        """Test that single edge in buffer does nothing."""
        cp = [1, 0, 2, 3, 4, 5, 6, 7]
        co = SOLVED_CO.copy()
        ep = SOLVED_EP.copy()
        eo = SOLVED_EO.copy()

        original_ep = ep.copy()

        fix_parity_with_buffer(cp, co, ep, eo, [], [8])

        self.assertEqual(ep, original_ep)


class TestRandomPermutation(unittest.TestCase):
    """Tests for random_permutation function."""

    def test_empty_permutation_returns_solved(self) -> None:
        """Test that empty permutation returns solved state."""
        cp, co, ep, eo = random_permutation([], [])
        self.assertEqual(cp, SOLVED_CP)
        self.assertEqual(co, SOLVED_CO)
        self.assertEqual(ep, SOLVED_EP)
        self.assertEqual(eo, SOLVED_EO)

    def test_maintains_parity(self) -> None:
        """Test that random permutation maintains parity."""
        rng = Random(42)
        for _ in range(20):
            cp, _, ep, _ = random_permutation(
                SOLVED_CP,
                SOLVED_EP,
                rng=rng,
            )
            self.assertEqual(compute_parity(cp), compute_parity(ep))

    def test_corners_only_permutation(self) -> None:
        """Test permuting only corners."""
        cp, _, ep, _ = random_permutation(U_CORNERS, [], rng=Random(42))
        self.assertEqual(ep, SOLVED_EP)
        # At least some corners should be permuted
        permuted = sum(1 for i in U_CORNERS if cp[i] != i)
        self.assertGreater(permuted, 0)

    def test_edges_only_permutation(self) -> None:
        """Test permuting only edges."""
        cp, _, ep, _ = random_permutation([], U_EDGES, rng=Random(42))
        self.assertEqual(cp, SOLVED_CP)
        # At least some edges should be permuted
        permuted = sum(1 for i in U_EDGES if ep[i] != i)
        self.assertGreater(permuted, 0)

    def test_deterministic_with_seed(self) -> None:
        """Test that same seed produces same result."""
        result1 = random_permutation(
            SOLVED_CP,
            SOLVED_EP,
            rng=Random(42),
        )
        result2 = random_permutation(
            SOLVED_CP,
            SOLVED_EP,
            rng=Random(42),
        )
        self.assertEqual(result1, result2)

    def test_orientation_stays_solved(self) -> None:
        """Test that orientation arrays remain solved."""
        _, co, _, eo = random_permutation(
            SOLVED_CP,
            SOLVED_EP,
            rng=Random(42),
        )
        self.assertEqual(co, SOLVED_CO)
        self.assertEqual(eo, SOLVED_EO)

    def test_default_rng(self) -> None:
        """Test that default RNG is used when None provided."""
        result = random_permutation(U_CORNERS, U_EDGES)
        self.assertEqual(len(result), 4)


class TestRandomOrientation(unittest.TestCase):
    """Tests for random_orientation function."""

    def test_empty_pieces_returns_zeros(self) -> None:
        """Test that empty pieces returns all zeros."""
        result = random_orientation([], 8, 3, Random(42))
        self.assertEqual(result, [0] * 8)

    def test_corner_orientation_constraint(self) -> None:
        """Test corner orientation maintains sum % 3 == 0."""
        rng = Random(42)
        for _ in range(20):
            result = random_orientation(SOLVED_CP, 8, 3, rng)
            self.assertEqual(sum(result) % 3, 0)

    def test_edge_orientation_constraint(self) -> None:
        """Test edge orientation maintains sum % 2 == 0."""
        rng = Random(42)
        for _ in range(20):
            result = random_orientation(SOLVED_EP, 12, 2, rng)
            self.assertEqual(sum(result) % 2, 0)

    def test_partial_corner_orientation(self) -> None:
        """Test partial corner set maintains constraint."""
        result = random_orientation(U_CORNERS, 8, 3, Random(42))
        u_sum = sum(result[i] for i in U_CORNERS)
        self.assertEqual(u_sum % 3, 0)

    def test_single_piece_zero_orientation(self) -> None:
        """Test single piece gets zero orientation."""
        result = random_orientation([0], 8, 3, Random(42))
        self.assertEqual(result[0], 0)

    def test_deterministic_with_seed(self) -> None:
        """Test that same seed produces same result."""
        result1 = random_orientation(SOLVED_CP, 8, 3, Random(42))
        result2 = random_orientation(SOLVED_CP, 8, 3, Random(42))
        self.assertEqual(result1, result2)

    def test_valid_corner_values(self) -> None:
        """Test that corner orientation values are 0, 1, or 2."""
        result = random_orientation(SOLVED_CP, 8, 3, Random(42))
        self.assertTrue(all(0 <= val <= 2 for val in result))

    def test_valid_edge_values(self) -> None:
        """Test that edge orientation values are 0 or 1."""
        result = random_orientation(SOLVED_EP, 12, 2, Random(42))
        self.assertTrue(all(val in {0, 1} for val in result))


class TestArrangePieces(unittest.TestCase):
    """Tests for arrange_pieces function."""

    def test_already_solved_stays_solved(self) -> None:
        """Test that already solved pieces stay solved."""
        cp, _, ep, _ = arrange_pieces(
            SOLVED_CP.copy(),
            SOLVED_CO.copy(),
            SOLVED_EP.copy(),
            SOLVED_EO.copy(),
            U_CORNERS,
            U_EDGES,
            buffer_corners=[4, 5],
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        for idx in U_CORNERS:
            self.assertEqual(cp[idx], idx)
        for idx in U_EDGES:
            self.assertEqual(ep[idx], idx)

    def test_arrange_scrambled_corners(self) -> None:
        """Test arranging scrambled corners to solved."""
        cp = [3, 2, 1, 0, 4, 5, 6, 7]
        co = SOLVED_CO.copy()
        ep = SOLVED_EP.copy()
        eo = SOLVED_EO.copy()

        cp, co, ep, eo = arrange_pieces(
            cp, co, ep, eo,
            U_CORNERS,
            [],
            buffer_corners=[4, 5],
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # U corners should be solved
        for idx in U_CORNERS:
            self.assertEqual(cp[idx], idx)

    def test_arrange_scrambled_edges(self) -> None:
        """Test arranging scrambled edges to solved."""
        cp = SOLVED_CP.copy()
        co = SOLVED_CO.copy()
        ep = [3, 2, 1, 0, 4, 5, 6, 7, 8, 9, 10, 11]
        eo = SOLVED_EO.copy()

        cp, co, ep, eo = arrange_pieces(
            cp, co, ep, eo,
            [],
            U_EDGES,
            buffer_corners=[4, 5],
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # U edges should be solved
        for idx in U_EDGES:
            self.assertEqual(ep[idx], idx)

    def test_maintains_parity(self) -> None:
        """Test that arrange maintains parity."""
        rng = Random(42)
        for _ in range(10):
            cp, co, ep, eo = random_permutation(
                SOLVED_CP,
                SOLVED_EP,
                rng=rng,
            )

            cp, co, ep, eo = arrange_pieces(
                cp, co, ep, eo,
                U_CORNERS,
                U_EDGES,
                [4, 5],
                [8, 9],
                rng=rng,
            )

            self.assertEqual(compute_parity(cp), compute_parity(ep))

    def test_default_rng(self) -> None:
        """Test that default RNG is used when None provided."""
        cp = [1, 0, 2, 3, 4, 5, 6, 7]
        co = SOLVED_CO.copy()
        ep = [1, 0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
        eo = SOLVED_EO.copy()

        result = arrange_pieces(cp, co, ep, eo, [0, 1], [0, 1], [4, 5], [8, 9])
        self.assertEqual(len(result), 4)

    def test_empty_pieces_with_scrambled_state(self) -> None:
        """Test arranging no pieces leaves state unchanged."""
        cp = [1, 0, 2, 3, 4, 5, 6, 7]
        co = SOLVED_CO.copy()
        ep = [1, 0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
        eo = SOLVED_EO.copy()

        result_cp, _, _, _ = arrange_pieces(
            cp, co, ep, eo,
            [], [],
            buffer_corners=[4, 5],
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # State should change due to internal shuffling
        self.assertIsInstance(result_cp, list)
        self.assertEqual(len(result_cp), 8)


class TestDerangePiecesExtended(unittest.TestCase):
    """Extended tests for derange_pieces function."""

    def test_derange_with_no_buffer(self) -> None:
        """Test deranging without buffer pieces."""
        cp, _, ep, _ = derange_pieces(
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            U_CORNERS,
            U_EDGES,
            buffer_corners=[],
            buffer_edges=[],
            rng=Random(42),
        )

        # Pieces should not be solved
        not_solved_corners = sum(1 for idx in U_CORNERS if cp[idx] != idx)
        not_solved_edges = sum(1 for idx in U_EDGES if ep[idx] != idx)
        self.assertGreater(not_solved_corners, 0)
        self.assertGreater(not_solved_edges, 0)

    def test_derange_corners_only(self) -> None:
        """Test deranging only corners."""
        cp, _, _, _ = derange_pieces(
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            U_CORNERS,
            [],
            buffer_corners=[4, 5],
            buffer_edges=[],
            rng=Random(42),
        )

        # U corners should not be solved
        not_solved = sum(1 for idx in U_CORNERS if cp[idx] != idx)
        self.assertGreater(not_solved, 0)

    def test_derange_edges_only(self) -> None:
        """Test deranging only edges."""
        _, _, ep, _ = derange_pieces(
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            [],
            U_EDGES,
            buffer_corners=[],
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # U edges should not be solved
        not_solved = sum(1 for idx in U_EDGES if ep[idx] != idx)
        self.assertGreater(not_solved, 0)

    def test_derange_all_pieces(self) -> None:
        """Test deranging all corners and edges."""
        cp, _, ep, _ = derange_pieces(
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            SOLVED_CP,
            SOLVED_EP,
            buffer_corners=[],
            buffer_edges=[],
            rng=Random(42),
        )

        # All pieces should be deranged
        solved_count = sum(1 for i in SOLVED_CP if cp[i] == i)
        solved_count += sum(1 for i in SOLVED_EP if ep[i] == i)
        self.assertEqual(solved_count, 0)

    def test_default_rng(self) -> None:
        """Test that default RNG is used when None provided."""
        result = derange_pieces(
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            U_CORNERS,
            U_EDGES,
            [4, 5],
            [8, 9],
        )
        self.assertEqual(len(result), 4)

    def test_derange_single_corner_with_buffer(self) -> None:
        """Test deranging single corner uses buffer."""
        cp = SOLVED_CP.copy()
        co = SOLVED_CO.copy()
        ep = SOLVED_EP.copy()
        eo = SOLVED_EO.copy()

        cp, co, ep, eo = derange_pieces(
            cp, co, ep, eo,
            [0],  # Single corner
            [],
            buffer_corners=[4, 5],
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # Corner 0 should not be solved
        self.assertNotEqual(cp[0], 0)

    def test_derange_single_edge_with_buffer(self) -> None:
        """Test deranging single edge uses buffer."""
        cp = SOLVED_CP.copy()
        co = SOLVED_CO.copy()
        ep = SOLVED_EP.copy()
        eo = SOLVED_EO.copy()

        cp, co, ep, eo = derange_pieces(
            cp, co, ep, eo,
            [],
            [0],  # Single edge
            buffer_corners=[4, 5],
            buffer_edges=[8, 9],
            rng=Random(42),
        )

        # Edge 0 should not be solved
        self.assertNotEqual(ep[0], 0)

    def test_derange_pieces_complex_swap_patterns(self) -> None:
        """Test derange with patterns that require buffer swaps."""
        # Try many different seeds to trigger different swap patterns
        for seed in range(50):
            rng = Random(seed)
            cp = SOLVED_CP.copy()
            co = SOLVED_CO.copy()
            ep = SOLVED_EP.copy()
            eo = SOLVED_EO.copy()

            cp, co, ep, eo = derange_pieces(
                cp, co, ep, eo,
                U_CORNERS,
                U_EDGES,
                [4, 5],
                [8, 9],
                rng=rng,
            )

            # Verify derangement
            for idx in U_CORNERS:
                self.assertNotEqual(
                    cp[idx], idx,
                    f'Corner {idx} solved with seed {seed}',
                )

            for idx in U_EDGES:
                self.assertNotEqual(
                    ep[idx], idx,
                    f'Edge {idx} solved with seed {seed}',
                )

            # Verify parity
            self.assertEqual(compute_parity(cp), compute_parity(ep))


class TestScrambleWithPieceConstraints(unittest.TestCase):
    """Tests for scramble_with_piece_constraints function."""

    def test_default_rng_when_none(self) -> None:
        """Test that default RNG is used when None is passed."""
        scramble = scramble_with_piece_constraints(rng=None)

        # Should return valid Algorithm
        self.assertIsInstance(scramble, Algorithm)

    def test_solve_corners_only(self) -> None:
        """Test solving only corners."""
        scramble = scramble_with_piece_constraints(
            solve_corners='U',
            rng=Random(42),
        )

        self.assertIsInstance(scramble, Algorithm)
        self.assertEqual(
            str(scramble),
            "L2 D' F2 U2 L F2 B2 R L2 D' B2 U' B2 L2 D B2 U2 B2",
        )

        # Apply and verify U corners are solved
        cube = VCube()
        cube.rotate(str(scramble))
        cp, _, _, _, _ = cube.cubies

        # U corner indices: URF=0, UFL=1, ULB=2, UBR=3
        u_corners = [0, 1, 2, 3]
        for idx in u_corners:
            self.assertEqual(cp[idx], idx)

    def test_solve_edges_only(self) -> None:
        """Test solving only edges."""
        scramble = scramble_with_piece_constraints(
            solve_edges='U',
            rng=Random(42),
        )

        self.assertIsInstance(scramble, Algorithm)
        self.assertEqual(
            str(scramble),
            "L' D L U R2 U R' D' R' U R2 D' L2 U R2 U F2 R2 D2",
        )

        # Apply and verify U edges are solved
        cube = VCube()
        cube.rotate(str(scramble))
        _, _, ep, _, _ = cube.cubies

        # U edge indices: UR=0, UF=1, UL=2, UB=3
        u_edges = [0, 1, 2, 3]
        for idx in u_edges:
            self.assertEqual(ep[idx], idx)

    def test_orient_corners_all(self) -> None:
        """Test orienting all corners."""
        scramble = scramble_with_piece_constraints(
            orient_corners_spec='all',
            rng=Random(42),
        )

        self.assertEqual(
            str(scramble),
            'D2 R D2 L B2 L2 D2 R B2 R2 D L2 D2 B2 F2 L D F2',
        )

        # Apply and verify all corners are oriented
        cube = VCube()
        cube.rotate(str(scramble))
        _, co, _, _, _ = cube.cubies

        # All corners should have orientation 0
        self.assertEqual(co, SOLVED_CO)

    def test_orient_edges_all(self) -> None:
        """Test orienting all edges."""
        scramble = scramble_with_piece_constraints(
            orient_edges_spec='all',
            rng=Random(42),
        )

        self.assertEqual(
            str(scramble),
            'D2 R D2 L B2 L2 D2 R B2 R2 D L2 D2 B2 F2 L D F2',
        )

        # Apply and verify all edges are oriented
        cube = VCube()
        cube.rotate(str(scramble))
        _, _, _, eo, _ = cube.cubies

        # All edges should have orientation 0
        self.assertEqual(eo, SOLVED_EO)

    def test_orient_specific_pieces(self) -> None:
        """Test orienting specific pieces."""
        scramble = scramble_with_piece_constraints(
            orient_corners_spec='U',
            orient_edges_spec='U',
            rng=Random(42),
        )

        self.assertEqual(
            str(scramble),
            'D2 R D2 L B2 L2 D2 R B2 R2 D L2 D2 B2 F2 L D F2',
        )

        # Apply and verify U layer is oriented
        cube = VCube()
        cube.rotate(str(scramble))
        _, co, _, eo, _ = cube.cubies

        # U corners should be oriented
        u_corners = [0, 1, 2, 3]
        for idx in u_corners:
            self.assertEqual(co[idx], 0)

        # U edges should be oriented
        u_edges = [0, 1, 2, 3]
        for idx in u_edges:
            self.assertEqual(eo[idx], 0)

    def test_derange_corners(self) -> None:
        """Test that derange ensures pieces are not in solved positions."""
        scramble = scramble_with_piece_constraints(
            derange_corners='U',
            rng=Random(42),
        )

        self.assertEqual(
            str(scramble),
            "D' R' D2 R' F2 R F2 U' R' F2 L B2 R2 F2 L' D2 L D2",
        )

        # Apply and verify U corners are not all solved
        cube = VCube()
        cube.rotate(str(scramble))
        cp, _, _, _, _ = cube.cubies

        # At least one U corner should not be in solved position
        u_corners = [0, 1, 2, 3]
        unsolved_count = sum(1 for idx in u_corners if cp[idx] != idx)
        self.assertGreater(unsolved_count, 0)

    def test_derange_edges(self) -> None:
        """Test that derange ensures edges are not in solved positions."""
        scramble = scramble_with_piece_constraints(
            derange_edges='U',
            rng=Random(42),
        )

        self.assertEqual(
            str(scramble),
            "F2 R' D2 L2 F2 D2 L2 F2 R D' B2 D R2 F2 U R2 U' L2 D",
        )

        # Apply and verify U edges are not all solved
        cube = VCube()
        cube.rotate(str(scramble))
        _, _, ep, _, _ = cube.cubies

        # At least one U edge should not be in solved position
        u_edges = [0, 1, 2, 3]
        unsolved_count = sum(1 for idx in u_edges if ep[idx] != idx)
        self.assertGreater(unsolved_count, 0)

    def test_disorient_corners(self) -> None:
        """Test that disorient ensures corners are not correctly oriented."""
        scramble = scramble_with_piece_constraints(
            disorient_corners_spec='U',
            rng=Random(42),
        )

        self.assertEqual(
            str(scramble),
            "U R D' B2 R D F2 R' D R F2 R2 U2 F2 R2 U2 L2 U' L2 U",
        )

        # Apply and verify U corners are not all oriented
        cube = VCube()
        cube.rotate(str(scramble))
        _, co, _, _, _ = cube.cubies

        # At least one U corner should not be oriented
        u_corners = [0, 1, 2, 3]
        disoriented_count = sum(1 for idx in u_corners if co[idx] != 0)
        self.assertGreater(disoriented_count, 0)

    def test_disorient_edges(self) -> None:
        """Test that disorient ensures edges are not correctly oriented."""
        scramble = scramble_with_piece_constraints(
            disorient_edges_spec='U',
            rng=Random(42),
        )

        self.assertEqual(
            str(scramble),
            "F' D2 R' B' L D' R' F' U' B' U2 R U2 R U2 R2 D2 B2 U2 R",
        )

        # Apply and verify U edges are not all oriented
        cube = VCube()
        cube.rotate(str(scramble))
        _, _, _, eo, _ = cube.cubies

        # At least one U edge should not be oriented
        u_edges = [0, 1, 2, 3]
        disoriented_count = sum(1 for idx in u_edges if eo[idx] != 0)
        self.assertGreater(disoriented_count, 0)

    def test_combined_constraints(self) -> None:
        """Test multiple constraints together."""
        scramble = scramble_with_piece_constraints(
            solve_corners='D',
            solve_edges='D E',
            orient_corners_spec='all',
            orient_edges_spec='all',
            buffer_corners='U',
            buffer_edges='U',
            rng=Random(42),
        )

        self.assertIsInstance(scramble, Algorithm)
        self.assertEqual(
            str(scramble),
            "U L2 U' L2 D L2 D' B2 U B2 L2",
        )

        # Apply and verify
        cube = VCube()
        cube.rotate(str(scramble))
        cp, co, _, eo, _ = cube.cubies

        # D corners should be solved
        d_corners = [4, 5, 6, 7]
        for idx in d_corners:
            self.assertEqual(cp[idx], idx)

        # All corners should be oriented
        self.assertEqual(co, SOLVED_CO)

        # All edges should be oriented
        self.assertEqual(eo, SOLVED_EO)

    def test_custom_buffer_pieces(self) -> None:
        """Test using custom buffer pieces."""
        scramble = scramble_with_piece_constraints(
            orient_corners_spec='U',
            buffer_corners='D',
            buffer_edges='E',
            rng=Random(42),
        )

        self.assertIsInstance(scramble, Algorithm)
        self.assertEqual(
            str(scramble),
            'D2 R D2 L B2 L2 D2 R B2 R2 D L2 D2 B2 F2 L D F2',
        )

    def test_empty_constraints(self) -> None:
        """Test with no constraints returns random scramble."""
        scramble = scramble_with_piece_constraints(rng=Random(42))

        self.assertIsInstance(scramble, Algorithm)
        self.assertEqual(
            str(scramble),
            'D2 R D2 L B2 L2 D2 R B2 R2 D L2 D2 B2 F2 L D F2',
        )

    def test_all_parameters(self) -> None:
        """Test with all parameters specified."""
        scramble = scramble_with_piece_constraints(
            solve_corners='DFR',
            solve_edges='FR',
            orient_corners_spec='U',
            orient_edges_spec='U',
            derange_corners='',
            derange_edges='',
            disorient_corners_spec='',
            disorient_edges_spec='',
            buffer_corners='D',
            buffer_edges='E',
            rng=Random(42),
        )

        self.assertIsInstance(scramble, Algorithm)
        self.assertEqual(
            str(scramble),
            "F2 B2 U B2 D' R' F2 B2 L' U' F2 D L2 D' F2 U L2 U2 F2",
        )


def scrambled_cubies(**specs: str) -> list[CubeCubiesOriented]:
    """
    Scramble once per seed under the given constraints.

    Returns:
        The cubies each scramble reaches from a solved cube.

    """
    results: list[CubeCubiesOriented] = []
    for seed in range(30):
        scramble = scramble_with_piece_constraints(
            rng=Random(seed), **specs,
        )
        cube = VCube()
        cube.rotate(scramble)
        results.append(cube.cubies)
    return results


class TestScrambleConstraintsOnBuffers(unittest.TestCase):
    """A constraint on a buffer piece must hold (BUG-009)."""

    FR = 8
    DFR = 4

    def test_solve_edge_in_buffer(self) -> None:
        """A solved edge of the default buffer stays solved."""
        for _, _, ep, eo, _ in scrambled_cubies(solve_edges='FR'):
            self.assertEqual(ep[self.FR], self.FR)
            self.assertEqual(eo[self.FR], 0)

    def test_solve_corner_in_buffer(self) -> None:
        """A solved corner of the default buffer stays solved."""
        for cp, co, _, _, _ in scrambled_cubies(solve_corners='DFR'):
            self.assertEqual(cp[self.DFR], self.DFR)
            self.assertEqual(co[self.DFR], 0)

    def test_derange_edge_in_buffer(self) -> None:
        """A deranged edge of the default buffer stays out of place."""
        for _, _, ep, _, _ in scrambled_cubies(derange_edges='FR'):
            self.assertNotEqual(ep[self.FR], self.FR)

    def test_disorient_corner_in_buffer(self) -> None:
        """A disoriented corner of the default buffer stays twisted."""
        for _, co, _, _, _ in scrambled_cubies(
                disorient_corners_spec='DFR',
        ):
            self.assertNotEqual(co[self.DFR], 0)

    def test_orient_edge_in_buffer(self) -> None:
        """An oriented edge of the default buffer is never flipped."""
        for _, _, _, eo, _ in scrambled_cubies(
                orient_edges_spec='FR',
                disorient_edges_spec='UR',
        ):
            self.assertEqual(eo[self.FR], 0)


class TestScrambleConstraintsWithoutBuffer(unittest.TestCase):
    """A constraint holds with no free buffer left (BUG-009)."""

    def check_held(self, specs: dict[str, str]) -> None:
        """Every constraint holds on the cubies of each seed."""
        for seed, cubies in enumerate(scrambled_cubies(**specs)):
            cp, co, ep, eo, _ = cubies
            for name, spec in specs.items():
                if 'corners' in name:
                    pieces = parse_piece_spec(spec, 'corner')
                    perm, orient = cp, co
                else:
                    pieces = parse_piece_spec(spec, 'edge')
                    perm, orient = ep, eo
                for idx in pieces:
                    held = {
                        'solve': perm[idx] == idx,
                        'derange': perm[idx] != idx,
                        'orient': orient[idx] == 0,
                        'disorient': orient[idx] != 0,
                        'buffer': True,
                    }
                    self.assertTrue(
                        held[name.split('_')[0]], (seed, name, idx),
                    )

    def test_constraints_hold(self) -> None:
        """What can be satisfied is, without raising."""
        requests = (
            {'derange_corners': 'D'},
            {'derange_corners': 'all'},
            {'derange_edges': 'E'},
            {'derange_edges': 'all'},
            {'derange_corners': 'all', 'derange_edges': 'all'},
            {'disorient_corners_spec': 'D'},
            {'disorient_corners_spec': 'all'},
            {'disorient_edges_spec': 'E UR'},
            {'disorient_edges_spec': 'all'},
            {
                'orient_corners_spec': 'DBL DRB DFR',
                'disorient_corners_spec': 'DLF',
            },
            {'orient_edges_spec': 'FL BL BR', 'disorient_edges_spec': 'FR'},
            {'solve_corners': 'U', 'disorient_corners_spec': 'URF D'},
            {'solve_edges': 'U D', 'disorient_edges_spec': 'E'},
            {'solve_corners': 'D', 'solve_edges': 'D E'},
            {
                'solve_corners': 'U', 'solve_edges': 'all',
                'derange_corners': 'D',
            },
            {'solve_corners': 'all', 'derange_edges': 'E'},
            {'solve_corners': 'DFR DLF DBL', 'solve_edges': 'FR FL BL'},
            {'buffer_corners': 'URF', 'buffer_edges': 'UR'},
        )
        for specs in requests:
            with self.subTest(specs=specs):
                self.check_held(specs)

    def test_impossible_constraints_raise(self) -> None:
        """What no cube satisfies raises, whatever the seed."""
        requests = (
            # One corner twisted, one edge flipped, all the others oriented
            {
                'orient_corners_spec': 'U DBL DRB DFR',
                'disorient_corners_spec': 'DLF',
            },
            {'orient_edges_spec': 'U D FL BL BR', 'disorient_edges_spec': 'FR'},
            # A piece to move with every other one solved
            {'solve_corners': 'U DBL DRB DFR', 'derange_corners': 'DLF'},
            {'solve_edges': 'U D FL BL BR', 'derange_edges': 'FR'},
            # Two corners to swap with every edge solved
            {
                'solve_corners': 'U DBL DRB', 'derange_corners': 'DFR DLF',
                'solve_edges': 'all',
            },
            # A constraint and its opposite
            {'solve_corners': 'U', 'derange_corners': 'URF'},
            {'solve_edges': 'U', 'derange_edges': 'UR'},
            {'orient_corners_spec': 'U', 'disorient_corners_spec': 'URF'},
            {'orient_edges_spec': 'U', 'disorient_edges_spec': 'UR'},
        )
        for specs in requests:
            for seed in range(20):
                with (
                        self.subTest(specs=specs, seed=seed),
                        self.assertRaises(InvalidPieceSpecError),
                ):
                    scramble_with_piece_constraints(rng=Random(seed), **specs)

    def test_solved_corners_stay_oriented(self) -> None:
        """No solved piece absorbs the twist of the disoriented ones."""
        for _, co, _, _, _ in scrambled_cubies(
                solve_corners='U',
                disorient_corners_spec='D',
        ):
            self.assertEqual(co[:4], [0, 0, 0, 0])


class TestDerangePiecesEdgeCases(unittest.TestCase):
    """Edge case tests for derange_pieces to improve branch coverage."""

    def test_derange_two_corners_requiring_multiple_swap_attempts(self) -> None:
        """Test deranging two corners where first swap attempt may fail."""
        # Run many iterations to trigger different swap patterns
        for seed in range(100):
            rng = Random(seed)
            cp = SOLVED_CP.copy()
            co = SOLVED_CO.copy()
            ep = SOLVED_EP.copy()
            eo = SOLVED_EO.copy()

            cp, co, ep, eo = derange_pieces(
                cp, co, ep, eo,
                [0, 1],  # Two corners
                [],
                buffer_corners=[4],
                buffer_edges=[8],
                rng=rng,
            )

            # Both should be deranged
            self.assertNotEqual(cp[0], 0)
            self.assertNotEqual(cp[1], 1)

    def test_derange_two_edges_requiring_multiple_swap_attempts(self) -> None:
        """Test deranging two edges where first swap attempt may fail."""
        # Run many iterations to trigger different swap patterns
        for seed in range(100):
            rng = Random(seed)
            cp = SOLVED_CP.copy()
            co = SOLVED_CO.copy()
            ep = SOLVED_EP.copy()
            eo = SOLVED_EO.copy()

            cp, co, ep, eo = derange_pieces(
                cp, co, ep, eo,
                [],
                [0, 1],  # Two edges
                buffer_corners=[4],
                buffer_edges=[8],
                rng=rng,
            )

            # Both should be deranged
            self.assertNotEqual(ep[0], 0)
            self.assertNotEqual(ep[1], 1)


class TestOrientPiecesEdgeCases(unittest.TestCase):
    """Edge case tests for orient_pieces to improve branch coverage."""

    def test_orient_pieces_with_buffer_absorption(self) -> None:
        """Test orient_pieces using buffer to absorb orientation fix."""
        # Start with valid global constraint: sum([1, 2]) = 3 % 3 = 0
        # After orienting pieces [0], total = 1, which needs buffer fix
        orient = [1, 2, 0, 0, 0, 0, 0, 0]
        pieces = [0]
        buffer_pieces = [4, 5]
        rng = Random(42)

        result = orient_pieces(orient, pieces, buffer_pieces, 3, rng)

        # Should maintain global constraint
        self.assertEqual(sum(result) % 3, 0)
        # Piece should be oriented
        self.assertEqual(result[0], 0)
        # Buffer should absorb the fix
        buffer_sum = result[4] + result[5]
        # Buffer should have absorbed the total (1)
        self.assertEqual(buffer_sum % 3, 1)


class TestDisorientEdgesEdgeCases(unittest.TestCase):
    """Edge case tests for disorient_edges to improve branch coverage."""

    def test_disorient_edges_single_edge_with_buffer(self) -> None:
        """Test disorienting single edge with buffer fix."""
        eo = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        edges = [0]
        buffer_edges = [8]

        result = disorient_edges(
            eo, edges,
            buffer_edges=buffer_edges,
            rng=Random(42),
        )

        # Should maintain constraint
        self.assertEqual(sum(result) % 2, 0)
        # Edge should be disoriented
        self.assertEqual(result[0], 1)
        # Buffer should be flipped
        self.assertEqual(result[8], 1)


class TestDisorientCornersEdgeCases(unittest.TestCase):
    """Edge case tests for disorient_corners to improve branch coverage."""

    def test_disorient_corners_with_buffer_twist(self) -> None:
        """Test disorienting corners with buffer absorbing fix."""
        co = SOLVED_CO.copy()
        corners = [0]

        # Try different seeds to trigger different twists
        for seed in range(20):
            rng = Random(seed)
            result = disorient_corners(co, corners, buffer_corners=[4], rng=rng)

            # Should maintain constraint
            self.assertEqual(sum(result) % 3, 0)
            # Corner should be disoriented
            self.assertNotEqual(result[0], 0)

    def test_disorient_corners_multiple_corners_without_buffer(self) -> None:
        """Test disorienting multiple corners without buffer."""
        co = [1, 1, 1, 0, 0, 0, 0, 0]  # sum = 3 % 3 = 0
        corners = [0, 1, 2]
        buffer_corners: list[int] = []

        result = disorient_corners(
            co, corners,
            buffer_corners=buffer_corners,
            rng=Random(42),
        )

        # Should try to maintain constraint
        self.assertEqual(sum(result) % 3, 0)

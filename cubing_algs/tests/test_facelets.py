"""Tests for facelet and cubie conversion functions."""
import sys
import threading
import unittest
from itertools import product

from cubing_algs.constants import SOLVED_CO
from cubing_algs.constants import SOLVED_CP
from cubing_algs.constants import SOLVED_EO
from cubing_algs.constants import SOLVED_EP
from cubing_algs.constants import SOLVED_SO
from cubing_algs.facelets import CACHE
from cubing_algs.facelets import CORNER_LOOKUP
from cubing_algs.facelets import EDGE_LOOKUP
from cubing_algs.facelets import clear_cache
from cubing_algs.facelets import cubies_to_facelets
from cubing_algs.facelets import disable_cache
from cubing_algs.facelets import enable_cache
from cubing_algs.facelets import facelets_to_cubies
from cubing_algs.facelets import get_cache_info
from cubing_algs.masks import F2L_MASK
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.vcube import VCube


class CubiesToFaceletsTestCase(unittest.TestCase):
    """Tests for converting cubie representation to facelet representation."""

    def test_cubies_to_facelets_solved(self) -> None:
        """Test cubies to facelets solved."""
        cp = SOLVED_CP
        co = SOLVED_CO
        ep = SOLVED_EP
        eo = SOLVED_EO
        so = SOLVED_SO
        facelets = 'UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB'

        self.assertEqual(
            cubies_to_facelets(
                cp, co,
                ep, eo,
                so,
            ),
            facelets,
        )

    def test_cubies_to_facelets_solved_oriented(self) -> None:
        """Test cubies to facelets solved oriented."""
        cp = SOLVED_CP
        co = SOLVED_CO
        ep = SOLVED_EP
        eo = SOLVED_EO
        so = [3, 4, 2, 0, 1, 5]
        facelets = (
            'DDDDDDDDD'
            'LLLLLLLLL'
            'FFFFFFFFF'
            'UUUUUUUUU'
            'RRRRRRRRR'
            'BBBBBBBBB'
        )

        self.assertEqual(
            cubies_to_facelets(
                cp, co,
                ep, eo,
                so,
            ),
            facelets,
        )

    def test_cubies_to_facelets(self) -> None:
        """Test cubies to facelets."""
        cp = [0, 5, 2, 1, 7, 4, 6, 3]
        co = [1, 2, 0, 2, 1, 1, 0, 2]
        ep = [1, 9, 2, 3, 11, 8, 6, 7, 4, 5, 10, 0]
        eo = [1, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0]
        so = SOLVED_SO
        facelets = 'UUFUUFLLFUUURRRRRRFFRFFDFFDRRBDDBDDBLLDLLDLLDLBBUBBUBB'

        self.assertEqual(
            cubies_to_facelets(
                cp, co,
                ep, eo,
                so,
            ),
            facelets,
        )

    def test_cubies_to_facelets_oriented(self) -> None:
        """Test cubies to facelets oriented."""
        cp = [4, 0, 1, 3, 7, 5, 6, 2]
        co = [2, 0, 0, 1, 1, 0, 0, 2]
        ep = [8, 0, 1, 2, 11, 5, 6, 7, 4, 9, 10, 3]
        eo = SOLVED_EO
        so = [2, 1, 3, 5, 4, 0]
        facelets = 'FFRFFDFFDRRURRURRURRBDDBDDBBBUBBUBBLDDDLLLLLLFLLFUUFUU'

        self.assertEqual(
            cubies_to_facelets(
                cp, co,
                ep, eo,
                so,
            ),
            facelets,
        )


class FaceletsToCubiesTestCase(unittest.TestCase):
    """Tests for converting facelet representation to cubie representation."""

    def test_facelets_to_cubies_solved(self) -> None:
        """Test facelets to cubies solved."""
        cp = SOLVED_CP
        co = SOLVED_CO
        ep = SOLVED_EP
        eo = SOLVED_EO
        so = SOLVED_SO
        facelets = 'UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB'

        self.assertEqual(
            facelets_to_cubies(facelets),
            (
                cp, co,
                ep, eo,
                so,
            ),
        )

    def test_facelets_to_cubies(self) -> None:
        """Test facelets to cubies."""
        cp = [0, 5, 2, 1, 7, 4, 6, 3]
        co = [1, 2, 0, 2, 1, 1, 0, 2]
        ep = [1, 9, 2, 3, 11, 8, 6, 7, 4, 5, 10, 0]
        eo = [1, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0]
        so = SOLVED_SO
        facelets = 'UUFUUFLLFUUURRRRRRFFRFFDFFDRRBDDBDDBLLDLLDLLDLBBUBBUBB'

        self.assertEqual(
            facelets_to_cubies(facelets),
            (
                cp, co,
                ep, eo,
                so,
            ),
        )

    def test_facelets_to_cubies_oriented(self) -> None:
        """Test facelets to cubies oriented."""
        cp = [4, 0, 1, 3, 7, 5, 6, 2]
        co = [2, 0, 0, 1, 1, 0, 0, 2]
        ep = [8, 0, 1, 2, 11, 5, 6, 7, 4, 9, 10, 3]
        eo = SOLVED_EO
        so = [2, 1, 3, 5, 4, 0]
        facelets = 'FFRFFDFFDRRURRURRURRBDDBDDBBBUBBUBBLDDDLLLLLLFLLFUUFUU'

        self.assertEqual(
            facelets_to_cubies(facelets),
            (
                cp, co,
                ep, eo,
                so,
            ),
        )


class CubiesToFaceletsCustomStateTestCase(unittest.TestCase):
    """Tests for the custom_state parameter in cubies_to_facelets function."""

    def test_custom_state_basic_functionality(self) -> None:
        """Test that custom_state parameter works with basic cube states."""
        # Solved state
        cp = SOLVED_CP
        co = SOLVED_CO
        ep = SOLVED_EP
        eo = SOLVED_EO
        so = SOLVED_SO

        # Custom state with different pattern
        # (54 chars, each face has its color)
        custom_state = 'LLLLLLLLLFFFFFFFFFUUUUUUUUURRRRRRRRRBBBBBBBBBDDDDDDDDD'

        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        # Should return the custom state since cube is solved
        self.assertEqual(result, custom_state)

    def test_custom_state_vs_standard_solved(self) -> None:
        """Test that scheme=None behaves same as no scheme for solved cube."""
        cp = SOLVED_CP
        co = SOLVED_CO
        ep = SOLVED_EP
        eo = SOLVED_EO
        so = SOLVED_SO

        result_standard = cubies_to_facelets(cp, co, ep, eo, so)
        result_custom_none = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=None,
        )

        self.assertEqual(result_standard, result_custom_none)

    def test_custom_state_with_moves_r_turn(self) -> None:
        """Test that moves applied to scheme produce correct transformations."""
        # Create a custom pattern with unique centers (54 chars)
        custom_state = 'UUURUUUUURRRURURRRFFFFFFFFFDDDLDDDDDLLLBLLLLLBBBFBBBBB'

        # Apply R move to the custom state using VCube
        cube = VCube(custom_state, check=False)
        cube.rotate('R')
        expected_after_r = cube.state

        # Get cubie representation of R move applied to solved cube
        solved_cube = VCube()
        solved_cube.rotate('R')
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_after_r)

    def test_custom_state_with_moves_f_turn(self) -> None:
        """Test F move on custom state."""
        # Use a pattern with clear face identification
        custom_state = (
            'UUUUUUUUU'
            'RRRRRRRRR'
            'FFFFFFFFF'
            'DDDDDDDDD'
            'LLLLLLLLL'
            'BBBBBBBBB'
        )

        # Apply F move to custom state using VCube
        cube = VCube(custom_state)
        cube.rotate('F')
        expected_after_f = cube.state

        # Get cubie representation of F move applied to solved cube
        solved_cube = VCube()
        solved_cube.rotate('F')
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_after_f)

    def test_custom_state_with_moves_f_z2_turn(self) -> None:
        """Test F z2 moves on custom state."""
        # Use a pattern with clear face identification
        custom_state = (
            'UUUUUUUUU'
            'RRRRRRRRR'
            'FFFFFFFFF'
            'DDDDDDDDD'
            'LLLLLLLLL'
            'BBBBBBBBB'
        )

        # Apply F then rotation move to custom state using VCube
        cube = VCube(custom_state)
        cube.rotate('F z2')
        expected_after_moves = cube.state

        # Get cubie representation of F z2 applied to solved cube
        solved_cube = VCube()
        solved_cube.rotate('F z2')
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_after_moves)

    def test_custom_state_with_complex_moves_orientation(self) -> None:
        """Test complex move on custom state."""
        # Use a pattern with clear face identification
        custom_state = (
            '000000000'
            'RRRRRRRRR'
            '000000000'
            'LLLLLLLLL'
            '000000000'
            '000000000'
        )

        # Apply moves to custom state using VCube
        cube = VCube(custom_state, check=False)
        cube.rotate('F R U2 D2 L2 z2 x y')
        expected_after_moves = cube.state

        # Get cubie representation of moves applied to solved cube
        solved_cube = VCube()
        solved_cube.rotate('F R U2 D2 L2 z2 x y')
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_after_moves)

    def test_custom_state_tracked_with_complex_moves_orientation(self) -> None:
        """Test F move on custom state."""
        # Use a pattern with clear face identification
        custom_state = ''.join([chr(ord('A') + i) for i in range(54)])

        # Apply moves to custom state using VCube
        cube = VCube(custom_state, check=False)
        cube.rotate('F R U2 D2 L2 z2 y')
        expected_after_moves = cube.state

        # Get cubie representation of moves applied to solved cube
        solved_cube = VCube()
        solved_cube.rotate('F R U2 D2 L2 z2 y')
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_after_moves)

    def test_custom_state_with_move_sequence(self) -> None:
        """Test that a sequence of moves on scheme produces correct result."""
        # Use pattern for easy tracking with valid cube characters (54 chars)
        custom_state = 'UUURUUUUURRRURURRRFFFFFFFFFDDDLDDDDDLLLBLLLLLBBBFBBBBB'
        move_sequence = "R U R' U'"

        # Apply moves to custom state using VCube
        cube = VCube(custom_state, check=False)
        cube.rotate(move_sequence)
        expected_result = cube.state

        # Get cubie representation after applying moves to solved cube
        solved_cube = VCube()
        solved_cube.rotate(move_sequence)
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state using cubies_to_facelets
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_result)

    def test_custom_state_mask_with_move_sequence(self) -> None:
        """Test that a sequence of moves on scheme produces correct result."""
        # Use mask for easy tracking with valid cube characters (54 chars)
        custom_state = F2L_MASK
        move_sequence = "R U R' U'"

        # Apply moves to custom state using VCube
        cube = VCube(custom_state, check=False)
        cube.rotate(move_sequence)
        expected_result = cube.state

        # Get cubie representation after applying moves to solved cube
        solved_cube = VCube()
        solved_cube.rotate(move_sequence)
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state using cubies_to_facelets
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_result)

    def test_custom_state_with_complex_algorithm(self) -> None:
        """Test custom_state with a more complex algorithm."""
        # Create a distinctive pattern with valid cube characters (54 chars)
        custom_state = 'UUURUUUUURRRURURRRFFFFFFFFFDDDLDDDDDLLLBLLLLLBBBFBBBBB'

        # Apply Sune algorithm: R U R' U R U2 R'
        algorithm = "R U R' U R U2 R'"

        # Apply algorithm to custom state using VCube
        cube = VCube(custom_state, check=False)
        cube.rotate(algorithm)
        expected_result = cube.state

        # Get cubie representation after applying algorithm to solved cube
        solved_cube = VCube()
        solved_cube.rotate(algorithm)
        cp, co, ep, eo, so = solved_cube.cubies

        # Apply same transformation to custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )

        self.assertEqual(result, expected_result)

    def test_custom_state_inverse_consistency(self) -> None:
        """
        Test that applying moves and their inverse
        returns to original scheme.
        """
        custom_state = 'UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB'

        # Apply R and then R'
        cube = VCube()
        cube.rotate("R R'")  # Should return to solved
        cp, co, ep, eo, so = cube.cubies

        # Should get back the original custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )
        self.assertEqual(result, custom_state)

        # Test with sequence that returns to solved
        cube = VCube()
        cube.rotate('R R R R')  # Four R moves return to solved
        cp, co, ep, eo, so = cube.cubies

        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=custom_state,
        )
        self.assertEqual(result, custom_state)

    def test_custom_state_scrambled_to_scrambled(self) -> None:
        """Test transforming one custom state to another through moves."""
        # Start with one custom pattern (valid cube characters, 54 chars)
        scheme = 'UUURUUUUURRRURURRRFFFFFFFFFDDDLDDDDDLLLBLLLLLBBBFBBBBB'

        # Apply some moves to get the transformation
        cube = VCube()
        cube.rotate('R U F')
        cp, co, ep, eo, so = cube.cubies

        # Apply this transformation to our custom state
        result = cubies_to_facelets(
            cp, co, ep, eo, so,
            scheme=scheme,
        )

        # Verify by applying same moves to VCube with scheme
        verification_cube = VCube(scheme, check=False)
        verification_cube.rotate('R U F')
        expected = verification_cube.state

        self.assertEqual(result, expected)


class TestFaceletsOptimizationCoverage(unittest.TestCase):
    """
    Test cases to achieve complete coverage
    of the optimized facelets module.
    """

    @staticmethod
    def setUp() -> None:
        """Set up test fixtures."""
        clear_cache()
        enable_cache()

    @staticmethod
    def tearDown() -> None:
        """Clean up after tests."""
        clear_cache()
        enable_cache()

    def test_cache_management_functions(self) -> None:
        """Test all cache management utility functions."""
        # Test initial state
        info = get_cache_info()
        self.assertEqual(info['facelets_cached'], 0)
        self.assertEqual(info['cubies_cached'], 0)
        self.assertEqual(info['max_size'], 512)
        self.assertTrue(info['enabled'])

        # Add some items to cache
        facelets_to_cubies(SOLVED_FACELETS_3x3x3)
        cubies_to_facelets(
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            SOLVED_SO,
        )

        info = get_cache_info()
        self.assertGreater(info['facelets_cached'], 0)
        self.assertGreater(info['cubies_cached'], 0)

        # Test cache clearing
        clear_cache()
        info = get_cache_info()
        self.assertEqual(info['facelets_cached'], 0)
        self.assertEqual(info['cubies_cached'], 0)

        # Test cache disable/enable
        disable_cache()
        info = get_cache_info()
        self.assertFalse(info['enabled'])

        # Operations should not be cached when disabled
        facelets_to_cubies(SOLVED_FACELETS_3x3x3)
        info = get_cache_info()
        self.assertEqual(info['facelets_cached'], 0)

        enable_cache()
        info = get_cache_info()
        self.assertTrue(info['enabled'])

    def test_cache_eviction_facelets(self) -> None:
        """Test cache eviction when max size is reached for facelets cache."""
        # Set a small cache size
        original_max_size = CACHE.max_size
        CACHE.max_size = 2

        try:
            # Fill cache beyond max size using valid states
            cube = VCube()

            states = [SOLVED_FACELETS_3x3x3]

            # Generate valid states
            moves = ['R', 'U', 'F']
            for move in moves:
                cube.rotate(move)
                states.append(cube.state)

            for state in states:
                facelets_to_cubies(state)

            # Check that cache size is limited
            info = get_cache_info()
            self.assertLessEqual(info['facelets_cached'], 2)

        finally:
            CACHE.max_size = original_max_size

    def test_cache_eviction_cubies(self) -> None:
        """Test cache eviction when max size is reached for cubies cache."""
        # Set a small cache size
        original_max_size = CACHE.max_size
        CACHE.max_size = 2

        try:
            # Fill cache beyond max size
            cubies_states = [
                (
                    SOLVED_CP,
                    SOLVED_CO,
                    SOLVED_EP,
                    SOLVED_EO,
                    SOLVED_SO,
                ),
                (
                    SOLVED_CP,
                    [1, 0, 0, 0, 0, 0, 0, 0],
                    SOLVED_EP,
                    SOLVED_EO,
                    SOLVED_SO,
                ),
                (
                    SOLVED_CP,
                    [2, 0, 0, 0, 0, 0, 0, 0],
                    SOLVED_EP,
                    SOLVED_EO,
                    SOLVED_SO,
                ),
            ]

            for cubies_state in cubies_states:
                cubies_to_facelets(*cubies_state)

            # Check that cache size is limited
            info = get_cache_info()
            self.assertLessEqual(info['cubies_cached'], 2)

        finally:
            CACHE.max_size = original_max_size

    def test_corner_fallback_logic(self) -> None:
        """Test fallback logic for invalid corner states."""
        # Save original lookup
        original_lookup = CORNER_LOOKUP.copy()

        try:
            # Clear the lookup to force fallback
            CORNER_LOOKUP.clear()

            # Now all corner lookups will fail and use fallback
            result = facelets_to_cubies(SOLVED_FACELETS_3x3x3)

            # Should still work with fallback logic
            self.assertEqual(len(result), 5)
            self.assertEqual(len(result[0]), 8)  # cp
            self.assertEqual(len(result[1]), 8)  # co

        finally:
            # Restore original lookup
            CORNER_LOOKUP.clear()
            CORNER_LOOKUP.update(original_lookup)

    def test_edge_fallback_logic(self) -> None:
        """Test fallback logic for invalid edge states."""
        # Save original lookup
        original_lookup = EDGE_LOOKUP.copy()

        try:
            # Clear the lookup to force fallback
            EDGE_LOOKUP.clear()

            # Now all edge lookups will fail and use fallback
            result = facelets_to_cubies(SOLVED_FACELETS_3x3x3)

            # Should still work with fallback logic
            self.assertEqual(len(result), 5)
            self.assertEqual(len(result[2]), 12)  # ep
            self.assertEqual(len(result[3]), 12)  # eo

        finally:
            # Restore original lookup
            EDGE_LOOKUP.clear()
            EDGE_LOOKUP.update(original_lookup)

    def test_edge_fallback_flipped_orientation(self) -> None:
        """Test fallback logic for flipped edge orientation case."""
        # Create a cube with a flipped edge
        cube = VCube()
        cube.rotate('F')  # This creates a flipped edge

        # Save original lookup
        original_lookup = EDGE_LOOKUP.copy()

        try:
            # Clear the lookup to force fallback
            EDGE_LOOKUP.clear()

            # This should use fallback and hit the flipped edge case
            result = facelets_to_cubies(cube.state)

            # Should still work with fallback logic
            self.assertEqual(len(result), 5)
            self.assertEqual(len(result[2]), 12)  # ep
            self.assertEqual(len(result[3]), 12)  # eo

            # Check that at least one edge has orientation 1 (flipped)
            self.assertTrue(any(eo == 1 for eo in result[3]))

        finally:
            # Restore original lookup
            EDGE_LOOKUP.clear()
            EDGE_LOOKUP.update(original_lookup)

    def test_cache_hit_paths(self) -> None:
        """Test cache hit paths explicitly."""
        # Clear cache first
        clear_cache()

        info = get_cache_info()
        self.assertEqual(info['cubies_cached'], 0)
        self.assertEqual(info['facelets_cached'], 0)

        # First call - cache miss
        result1 = facelets_to_cubies(SOLVED_FACELETS_3x3x3)
        info = get_cache_info()
        self.assertEqual(info['facelets_cached'], 1)

        # Second call - cache hit
        result2 = facelets_to_cubies(SOLVED_FACELETS_3x3x3)
        self.assertEqual(result1, result2)

        info = get_cache_info()
        self.assertEqual(info['facelets_cached'], 1)

        # Test cubies_to_facelets cache hit
        cubies_args = (
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            SOLVED_SO,
        )

        # First call - cache miss
        result3 = cubies_to_facelets(*cubies_args)
        info = get_cache_info()
        self.assertEqual(info['cubies_cached'], 1)

        # Second call - cache hit
        result4 = cubies_to_facelets(*cubies_args)
        self.assertEqual(result3, result4)

        info = get_cache_info()
        self.assertEqual(info['cubies_cached'], 1)

    def test_cubies_to_facelets_with_scheme(self) -> None:
        """Test cubies_to_facelets with custom scheme parameter."""
        cubies_args = (
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            SOLVED_SO,
        )

        # Test with None scheme (default path)
        result1 = cubies_to_facelets(*cubies_args, scheme=None)

        # Test with custom scheme
        custom_scheme = 'W' * 54  # All white
        result2 = cubies_to_facelets(*cubies_args, scheme=custom_scheme)

        # Results should be different
        self.assertNotEqual(result1, result2)

    def test_cache_disabled_paths(self) -> None:
        """
        Test that cache operations work correctly
        when caching is disabled.
        """
        disable_cache()

        # Operations should not use cache
        result1 = facelets_to_cubies(SOLVED_FACELETS_3x3x3)
        result2 = facelets_to_cubies(SOLVED_FACELETS_3x3x3)

        # Results should be identical but cache should remain empty
        self.assertEqual(result1, result2)
        info = get_cache_info()
        self.assertEqual(info['facelets_cached'], 0)
        self.assertFalse(info['enabled'])

        # Test cubies_to_facelets
        cubies_args = (
            SOLVED_CP,
            SOLVED_CO,
            SOLVED_EP,
            SOLVED_EO,
            SOLVED_SO,
        )

        result3 = cubies_to_facelets(*cubies_args)
        result4 = cubies_to_facelets(*cubies_args)

        self.assertEqual(result3, result4)
        info = get_cache_info()
        self.assertEqual(info['cubies_cached'], 0)

    def test_corner_orientation_modulo(self) -> None:
        """Test corner orientation modulo operation in fallback logic."""
        # Create a state that will trigger the fallback logic
        # and test the ori % 3 operation
        invalid_state = list(SOLVED_FACELETS_3x3x3)

        # Create an invalid corner configuration
        invalid_state[8] = 'U'
        invalid_state[9] = 'U'  # Same color, will trigger fallback
        invalid_state[20] = 'F'

        invalid_state_str = ''.join(invalid_state)

        result = facelets_to_cubies(invalid_state_str)
        # The result should have valid corner orientations (0, 1, or 2)
        for co in result[1]:  # Corner orientations
            self.assertIn(co, [0, 1, 2])

    def test_cubies_returned_are_not_the_cached_ones(self) -> None:
        """Test that modifying returned cubies leaves the cache intact."""
        for _ in range(2):  # A cache miss, then a cache hit
            cp, co, *_ = VCube().cubies
            cp[0], cp[1] = 1, 0
            co[0] = 2

        self.assertEqual(
            VCube().cubies,
            (SOLVED_CP, SOLVED_CO, SOLVED_EP, SOLVED_EO, SOLVED_SO),
        )
        self.assertTrue(VCube().check_integrity())

    def test_cache_eviction_is_thread_safe(self) -> None:
        """Test that threads converting many states never fail to evict."""
        self.addCleanup(sys.setswitchinterval, sys.getswitchinterval())

        states = set()
        for moves in product(['R', "U'", 'F2', 'L', "D'", 'B2'], repeat=5):
            cube = VCube()
            cube.rotate(' '.join(moves))
            states.add(cube.state)
        ordered = sorted(states)
        self.assertGreater(len(ordered), 8 * CACHE.max_size // 2)

        errors: list[Exception] = []

        def convert_states(worker: int) -> None:
            mine = ordered[worker::8]
            try:
                for _ in range(3):
                    for state in mine:
                        cubies = facelets_to_cubies(state)
                        cubies_to_facelets(*cubies)
            # ruff: ignore[catch-exception-or-base-exception]
            except Exception as error:
                errors.append(error)

        sys.setswitchinterval(1e-6)
        threads = [
            threading.Thread(target=convert_states, args=(worker,))
            for worker in range(8)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(errors, [])
        info = get_cache_info()
        self.assertLessEqual(info['facelets_cached'], CACHE.max_size)
        self.assertLessEqual(info['cubies_cached'], CACHE.max_size)

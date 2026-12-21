"""Tests for the Move class."""
import sys
import threading
import unittest
from types import TracebackType
from unittest.mock import patch

from cubing_algs.move import MOVE_CACHE_SIZE
from cubing_algs.move import Move


class MoveTestCase(unittest.TestCase):  # ruff: ignore[too-many-public-methods]
    """Tests for the Move class and its properties."""

    def test_base_move(self) -> None:
        """Test base move."""
        self.assertEqual(Move('U').base_move, 'U')
        self.assertEqual(Move('x2').base_move, 'x')
        self.assertEqual(Move('Uw').base_move, 'U')
        self.assertEqual(Move('u').base_move, 'U')
        self.assertEqual(Move('.').base_move, '.')
        self.assertEqual(Move("2-4u'@200").base_move, 'U')
        self.assertEqual(Move("2-4Uw'@200").base_move, 'U')

    def test_raw_base_move(self) -> None:
        """Test raw base move."""
        self.assertEqual(Move('U').raw_base_move, 'U')
        self.assertEqual(Move('x2').raw_base_move, 'x')
        self.assertEqual(Move('Uw').raw_base_move, 'Uw')
        self.assertEqual(Move('u').raw_base_move, 'u')
        self.assertEqual(Move("u'").raw_base_move, 'u')
        self.assertEqual(Move("2-4u'@200").raw_base_move, 'u')
        self.assertEqual(Move("2-4Uw'@200").raw_base_move, 'Uw')
        self.assertEqual(Move('.').raw_base_move, '.')

    def test_modifier(self) -> None:
        """Test modifier."""
        self.assertEqual(Move('U').modifier, '')
        self.assertEqual(Move('x2').modifier, '2')
        self.assertEqual(Move('Uw').modifier, '')
        self.assertEqual(Move('Uw2').modifier, '2')
        self.assertEqual(Move('.').modifier, '')

    def test_is_valid(self) -> None:
        """Test is valid."""
        self.assertTrue(Move('U').is_valid)
        self.assertTrue(Move('u').is_valid)
        self.assertTrue(Move('u2').is_valid)
        self.assertTrue(Move('Uw').is_valid)
        self.assertFalse(Move('T').is_valid)
        self.assertFalse(Move('uw').is_valid)
        self.assertFalse(Move('Ux').is_valid)
        self.assertFalse(Move("U2'").is_valid)
        self.assertFalse(Move('3-4R').is_valid)
        self.assertTrue(Move('3-4Rw').is_valid)
        self.assertTrue(Move('2Dw2').is_valid)
        self.assertTrue(Move('2Dw2@200').is_valid)
        self.assertTrue(Move('.').is_valid)

    def test_is_valid_move(self) -> None:
        """Test is valid move."""
        self.assertTrue(Move('U').is_valid_move)
        self.assertTrue(Move('u').is_valid_move)
        self.assertTrue(Move('Uw').is_valid_move)
        self.assertFalse(Move('T').is_valid_move)
        self.assertFalse(Move('uw').is_valid_move)
        self.assertTrue(Move('.').is_valid_move)

    def test_is_valid_modifier(self) -> None:
        """Test is valid modifier."""
        self.assertTrue(Move('U').is_valid_modifier)
        self.assertTrue(Move('U2').is_valid_modifier)
        self.assertTrue(Move("U'").is_valid_modifier)
        self.assertTrue(Move('Uw2').is_valid_modifier)
        self.assertTrue(Move("Uw'").is_valid_modifier)
        self.assertFalse(Move("U2'").is_valid_modifier)
        self.assertFalse(Move("Uw2'").is_valid_modifier)
        self.assertTrue(Move('.').is_valid_modifier)

    def test_is_valid_layer(self) -> None:
        """Test is valid layer."""
        self.assertTrue(Move('3Rw').is_valid_layer)
        self.assertTrue(Move('3R').is_valid_layer)
        self.assertTrue(Move('3-4Rw').is_valid_layer)
        self.assertTrue(Move('3-4r').is_valid_layer)
        self.assertFalse(Move('3-4R').is_valid_layer)
        self.assertFalse(Move('2-3-4R').is_valid_layer)
        self.assertTrue(Move('2Dw2').is_valid_layer)
        self.assertTrue(Move('3-4Rw').is_valid_layer)
        self.assertTrue(Move('.').is_valid_layer)
        self.assertTrue(Move('2-2Rw').is_valid_layer)
        self.assertTrue(Move('01R').is_valid_layer)
        self.assertFalse(Move('0R').is_valid_layer)
        self.assertFalse(Move('0Rw').is_valid_layer)
        self.assertFalse(Move('0-2Rw').is_valid_layer)
        self.assertFalse(Move('4-3Rw').is_valid_layer)
        self.assertFalse(Move('2-Rw').is_valid_layer)
        self.assertFalse(Move('-Rw').is_valid_layer)
        self.assertFalse(Move('-2Rw').is_valid_layer)

    def test_is_valid_layer_bounded(self) -> None:
        """Test that a layer is refused beyond the largest cube."""
        for move in ('20Rw', '20R', '1-20Rw', '19-20r', '020Rw'):
            with self.subTest(move=move):
                self.assertTrue(Move(move).is_valid_layer)

        for move in (
                '21Rw', '21R', '1-21Rw', '21-22Rw', '100Rw',
                '999999999Rw', '1-999999999Rw', '9' * 5000 + 'Rw',
        ):
            with self.subTest(move=move[:20]):
                self.assertFalse(Move(move).is_valid_layer)

    def test_is_double(self) -> None:
        """Test is double."""
        self.assertFalse(Move('U').is_double)
        self.assertFalse(Move("U'").is_double)
        self.assertTrue(Move('U2').is_double)
        self.assertFalse(Move('.').is_double)

    def test_quarter_turns(self) -> None:
        """Test quarter_turns returns 1, -1, 2, or 0."""
        self.assertEqual(Move('U').quarter_turns, 1)
        self.assertEqual(Move("U'").quarter_turns, -1)
        self.assertEqual(Move('U2').quarter_turns, 2)
        self.assertEqual(Move('.').quarter_turns, 0)

    def test_is_clockwise(self) -> None:
        """Test is clockwise."""
        self.assertTrue(Move('U').is_clockwise)
        self.assertFalse(Move("U'").is_clockwise)
        self.assertFalse(Move('.').is_clockwise)
        self.assertFalse(Move('U2').is_clockwise)

    def test_is_counter_clockwise(self) -> None:
        """Test is counter clockwise."""
        self.assertTrue(Move("U'").is_counter_clockwise)
        self.assertFalse(Move('U').is_counter_clockwise)
        self.assertFalse(Move('.').is_counter_clockwise)
        self.assertFalse(Move('U2').is_counter_clockwise)

    def test_is_pause(self) -> None:
        """Test is pause."""
        self.assertFalse(Move('U').is_pause)
        self.assertFalse(Move('x').is_pause)
        self.assertTrue(Move('.').is_pause)
        self.assertTrue(Move('.@100').is_pause)

    def test_is_rotation_move(self) -> None:
        """Test is rotation move."""
        self.assertFalse(Move('U').is_rotation_move)
        self.assertFalse(Move('.').is_rotation_move)
        self.assertTrue(Move('x').is_rotation_move)

    def test_is_rotational_move(self) -> None:
        """Test is rotational move."""
        self.assertFalse(Move('U').is_rotational_move)
        self.assertFalse(Move('.').is_rotational_move)
        self.assertTrue(Move('x').is_rotational_move)
        self.assertTrue(Move('M').is_rotational_move)

    def test_is_face_move(self) -> None:
        """Test is face move."""
        self.assertFalse(Move('x').is_face_move)
        self.assertFalse(Move('.').is_face_move)
        self.assertTrue(Move('F').is_face_move)

    def test_is_inner_move(self) -> None:
        """Test is inner move."""
        self.assertFalse(Move('R').is_inner_move)
        self.assertFalse(Move('.').is_inner_move)
        self.assertTrue(Move('M').is_inner_move)
        self.assertTrue(Move('2L').is_inner_move)
        self.assertTrue(Move('2-3Lw').is_inner_move)
        self.assertFalse(Move('1-3Lw').is_inner_move)
        self.assertFalse(Move('0-3Lw').is_inner_move)

    def test_is_outer_move(self) -> None:
        """Test is outer move."""
        self.assertFalse(Move('x').is_outer_move)
        self.assertFalse(Move('M').is_outer_move)
        self.assertTrue(Move('R').is_outer_move)
        self.assertTrue(Move('r2').is_outer_move)
        self.assertFalse(Move('.').is_outer_move)
        self.assertFalse(Move('2L').is_outer_move)
        self.assertFalse(Move('2-3Lw').is_outer_move)
        self.assertTrue(Move('1-3Lw').is_outer_move)
        self.assertTrue(Move('0-3Lw').is_outer_move)

    def test_is_wide_move(self) -> None:
        """Test is wide move."""
        self.assertFalse(Move('x').is_wide_move)
        self.assertFalse(Move('R').is_wide_move)
        self.assertTrue(Move('r2').is_wide_move)
        self.assertTrue(Move('rw2').is_wide_move)
        self.assertTrue(Move('Rw2').is_wide_move)
        self.assertFalse(Move('.').is_wide_move)

    def test_is_layered(self) -> None:
        """Test is layered."""
        self.assertFalse(Move('x').is_layered)
        self.assertFalse(Move('R').is_layered)
        self.assertFalse(Move('.').is_layered)
        self.assertTrue(Move('2R').is_layered)
        self.assertTrue(Move('2Rw').is_layered)
        self.assertTrue(Move('2r').is_layered)
        self.assertTrue(Move('4Rw').is_layered)
        self.assertTrue(Move('3-4Rw').is_layered)
        self.assertTrue(Move('r2').is_layered)

    def test_is_timed(self) -> None:
        """Test is timed."""
        self.assertFalse(Move('x').is_timed)
        self.assertFalse(Move('R').is_timed)
        self.assertFalse(Move('.').is_timed)
        self.assertTrue(Move('x@500').is_timed)
        self.assertTrue(Move('R@500').is_timed)
        self.assertTrue(Move('2R@500').is_timed)
        self.assertTrue(Move('2Rw@500').is_timed)
        self.assertTrue(Move('2r@500').is_timed)
        self.assertTrue(Move('4Rw@500').is_timed)
        self.assertTrue(Move('3-4Rw@500').is_timed)
        self.assertTrue(Move('r2@500').is_timed)
        self.assertTrue(Move('.@500').is_timed)

    def test_is_standard_move(self) -> None:
        """Test is standard move."""
        self.assertTrue(Move('x').is_standard_move)
        self.assertTrue(Move('R').is_standard_move)
        self.assertTrue(Move('.').is_standard_move)
        self.assertTrue(Move('uw').is_standard_move)
        self.assertTrue(Move('xw').is_standard_move)
        self.assertTrue(Move('xw2').is_standard_move)
        self.assertTrue(Move('Rw').is_standard_move)
        self.assertTrue(Move('Rw2').is_standard_move)
        self.assertFalse(Move('u2').is_standard_move)
        self.assertFalse(Move("u'").is_standard_move)
        self.assertFalse(Move("u'@100").is_standard_move)
        self.assertFalse(Move("2-4u'@100").is_standard_move)

    def test_is_sign_move(self) -> None:
        """Test is sign move."""
        self.assertFalse(Move('x').is_sign_move)
        self.assertFalse(Move('R').is_sign_move)
        self.assertFalse(Move('.').is_sign_move)
        self.assertFalse(Move('uw').is_sign_move)
        self.assertFalse(Move('xw').is_sign_move)
        self.assertFalse(Move('xw2').is_sign_move)
        self.assertFalse(Move('Rw').is_sign_move)
        self.assertFalse(Move('Rw2').is_sign_move)
        self.assertTrue(Move('u2').is_sign_move)
        self.assertTrue(Move("u'").is_sign_move)
        self.assertTrue(Move("u'@100").is_sign_move)
        self.assertTrue(Move("2-4u'@100").is_sign_move)

    def test_inverted(self) -> None:
        """Test inverted."""
        self.assertEqual(Move('R').inverted, Move("R'"))
        self.assertEqual(Move("R'").inverted, Move('R'))
        self.assertEqual(Move("x'").inverted, Move('x'))
        self.assertEqual(Move('R2').inverted, Move('R2'))
        self.assertEqual(Move('3R2').inverted, Move('3R2'))
        self.assertEqual(Move('3R@200').inverted, Move("3R'@200"))
        self.assertEqual(Move('.').inverted, Move('.'))

    def test_doubled(self) -> None:
        """Test doubled."""
        self.assertEqual(Move('R').doubled, Move('R2'))
        self.assertEqual(Move("R'").doubled, Move('R2'))
        self.assertEqual(Move("x'").doubled, Move('x2'))
        self.assertEqual(Move('R2').doubled, Move('R'))
        self.assertEqual(Move('3R2').doubled, Move('3R'))
        self.assertEqual(Move('3R2@200').doubled, Move('3R@200'))
        self.assertEqual(Move('.').doubled, Move('.'))

    def test_to_sign(self) -> None:
        """Test to sign."""
        self.assertEqual(Move('R').to_sign, Move('R'))
        self.assertEqual(Move('x').to_sign, Move('x'))
        self.assertEqual(Move('r').to_sign, Move('r'))
        self.assertEqual(Move('r2').to_sign, Move('r2'))
        self.assertEqual(Move('r@200').to_sign, Move('r@200'))
        self.assertEqual(Move('.').to_sign, Move('.'))

    def test_to_standard(self) -> None:
        """Test to standard."""
        self.assertEqual(Move('R').to_standard, Move('R'))
        self.assertEqual(Move('x').to_standard, Move('x'))
        self.assertEqual(Move('r').to_standard, Move('Rw'))
        self.assertEqual(Move('r2').to_standard, Move('Rw2'))
        self.assertEqual(Move('r@200').to_standard, Move('Rw@200'))
        self.assertEqual(Move('.').to_standard, Move('.'))

    def test_unlayered(self) -> None:
        """Test unlayered."""
        self.assertEqual(Move('R').unlayered, Move('R'))
        self.assertEqual(Move('2R').unlayered, Move('R'))
        self.assertEqual(Move('2-4Rw').unlayered, Move('Rw'))
        self.assertEqual(Move('2-4r').unlayered, Move('r'))
        self.assertEqual(Move('Rw').unlayered, Move('Rw'))
        self.assertEqual(Move('4Rw').unlayered, Move('Rw'))
        self.assertEqual(Move('u').unlayered, Move('u'))
        self.assertEqual(Move('2u').unlayered, Move('u'))
        self.assertEqual(Move('4u@200').unlayered, Move('u@200'))
        self.assertEqual(Move('.').unlayered, Move('.'))

    def test_untimed(self) -> None:
        """Test untimed."""
        self.assertEqual(Move('R').untimed, Move('R'))
        self.assertEqual(Move('2R').untimed, Move('2R'))
        self.assertEqual(Move('2-4Rw').untimed, Move('2-4Rw'))
        self.assertEqual(Move('R@100').untimed, Move('R'))
        self.assertEqual(Move('2R@100').untimed, Move('2R'))
        self.assertEqual(Move('2-4Rw@100').untimed, Move('2-4Rw'))
        self.assertEqual(Move('.@100').untimed, Move('.'))

    def test_layer(self) -> None:
        """Test layer."""
        self.assertEqual(Move('R').layer, '')
        self.assertEqual(Move('.').layer, '')

        self.assertEqual(Move('2R').layer, '2')

        self.assertEqual(Move('2Rw').layer, '2')
        self.assertEqual(Move('2r').layer, '2')

        self.assertEqual(Move('3Rw').layer, '3')
        self.assertEqual(Move('3r').layer, '3')

        self.assertEqual(Move('3-4Rw').layer, '3-4')
        self.assertEqual(Move('3-4r').layer, '3-4')

        self.assertEqual(Move('1-3-4r').layer, '1-3-4')

        self.assertEqual(Move('2Dw2').layer, '2')

    def test_big_moves_standard(self) -> None:
        """Test big moves standard."""
        move = Move('3Rw')

        self.assertEqual(move.layer, '3')
        self.assertEqual(move.to_sign, Move('3r'))
        self.assertEqual(move.to_standard, Move('3Rw'))
        self.assertEqual(move.doubled, Move('3Rw2'))
        self.assertEqual(move.inverted, Move("3Rw'"))
        self.assertEqual(move.unlayered, Move('Rw'))
        self.assertEqual(move.raw_base_move, 'Rw')
        self.assertEqual(move.base_move, 'R')
        self.assertEqual(move.modifier, '')
        self.assertFalse(move.is_sign_move)
        self.assertFalse(move.is_timed)
        self.assertTrue(move.is_layered)
        self.assertTrue(move.is_wide_move)
        self.assertTrue(move.is_outer_move)
        self.assertFalse(move.is_inner_move)
        self.assertTrue(move.is_face_move)
        self.assertFalse(move.is_rotation_move)
        self.assertTrue(move.is_clockwise)
        self.assertFalse(move.is_counter_clockwise)
        self.assertFalse(move.is_double)

    def test_big_moves_sign(self) -> None:
        """Test big moves sign."""
        move = Move('3r')

        self.assertEqual(move.layer, '3')
        self.assertEqual(move.to_sign, Move('3r'))
        self.assertEqual(move.to_standard, Move('3Rw'))
        self.assertEqual(move.doubled, Move('3r2'))
        self.assertEqual(move.inverted, Move("3r'"))
        self.assertEqual(move.unlayered, Move('r'))
        self.assertEqual(move.raw_base_move, 'r')
        self.assertEqual(move.base_move, 'R')
        self.assertEqual(move.modifier, '')
        self.assertTrue(move.is_sign_move)
        self.assertFalse(move.is_timed)
        self.assertTrue(move.is_layered)
        self.assertTrue(move.is_wide_move)
        self.assertTrue(move.is_outer_move)
        self.assertFalse(move.is_inner_move)
        self.assertTrue(move.is_face_move)
        self.assertFalse(move.is_rotation_move)
        self.assertTrue(move.is_clockwise)
        self.assertFalse(move.is_counter_clockwise)
        self.assertFalse(move.is_double)

    def test_layers(self) -> None:
        """Test layers."""
        self.assertEqual(Move('R').layers, range(1))
        self.assertEqual(Move('2R').layers, range(1, 2))

        self.assertEqual(Move('Rw').layers, range(2))
        self.assertEqual(Move('r').layers, range(2))

        self.assertEqual(Move('2Rw').layers, range(2))
        self.assertEqual(Move('2r').layers, range(2))

        self.assertEqual(Move('3Rw').layers, range(3))
        self.assertEqual(Move('3r').layers, range(3))

        self.assertEqual(Move('3-4Rw').layers, range(2, 4))
        self.assertEqual(Move('3-4r').layers, range(2, 4))

        self.assertEqual(Move('2-4r').layers, range(1, 4))

        self.assertEqual(Move('2Dw2').layers, range(2))

    def test_layers_of_a_giant_layer(self) -> None:
        """Test that the layers of a trusted giant layer are never listed."""
        move = Move('999999999Rw')

        self.assertEqual(move.layers, range(999999999))
        self.assertFalse(move.is_inner_move)
        self.assertTrue(Move('2-999999999Rw').is_inner_move)

    def test_repr(self) -> None:
        """Test repr returns Move('...') form."""
        self.assertEqual(repr(Move('R')), "Move('R')")
        self.assertEqual(repr(Move('Rw2')), "Move('Rw2')")
        self.assertEqual(repr(Move("R'")), "Move(\"R'\")")

    def test_two_times(self) -> None:
        """Test that a move with two times is read, as an invalid one."""
        for text in ('R@1@1', '@1@1', 'R@@1', '3Rw2@1@2'):
            with self.subTest(text=text):
                move = Move(text)

                self.assertTrue(move.is_timed)
                self.assertFalse(move.is_valid)

    def test_is_valid_time(self) -> None:
        """Test that a time is valid only as a short run of digits."""
        for text in ('R', '.', 'R@0', 'R@1500', '.@100', 'R@' + '9' * 19):
            with self.subTest(text=text):
                self.assertTrue(Move(text).is_valid_time)
                self.assertTrue(Move(text).is_valid)

        for text in ('R@', 'R@12a', 'R@١٢', 'R@' + '9' * 20, 'R@' + '9' * 5000):
            with self.subTest(text=text):
                self.assertFalse(Move(text).is_valid_time)
                self.assertFalse(Move(text).is_valid)

    def test_timed(self) -> None:
        """Test timed."""
        self.assertEqual(Move('R').time, '')
        self.assertEqual(Move('R').timed, 0)

        self.assertEqual(Move('.').time, '')
        self.assertEqual(Move('.').timed, 0)

        self.assertEqual(Move('R@1500').time, '@1500')
        self.assertEqual(Move('R@1500').timed, 1500)

        self.assertEqual(Move('2-4r@200').time, '@200')
        self.assertEqual(Move('2-4r@200').timed, 200)

        self.assertEqual(Move('.@100').time, '@100')
        self.assertEqual(Move('.@100').timed, 100)

    def test_build(self) -> None:
        """Test build helper assembles moves from overridden components."""
        m = Move("3-4Rw'@200")
        self.assertEqual(m.build(), Move("3-4Rw'@200"))
        self.assertEqual(m.build(modifier=''), Move('3-4Rw@200'))
        self.assertEqual(m.build(modifier='2'), Move('3-4Rw2@200'))
        self.assertEqual(m.build(layer=''), Move("Rw'@200"))
        self.assertEqual(m.build(time=''), Move("3-4Rw'"))
        self.assertEqual(m.build(move='Uw'), Move("3-4Uw'@200"))

    def test_cache_identity_same_string(self) -> None:
        """Test that Move returns the same instance for the same string."""
        self.assertIs(Move('R'), Move('R'))
        self.assertIs(Move("R'"), Move("R'"))
        self.assertIs(Move('Rw2'), Move('Rw2'))

    def test_cache_identity_different_strings(self) -> None:
        """Test that distinct move strings produce distinct instances."""
        self.assertIsNot(Move('R'), Move('U'))
        self.assertIsNot(Move('R'), Move("R'"))

    def test_cache_identity_via_inverted(self) -> None:
        """Test that inverted.inverted returns the original cached instance."""
        m = Move('R')
        self.assertIs(m.inverted.inverted, m)

    def test_cache_identity_via_doubled(self) -> None:
        """Test that doubled.doubled returns the original cached instance."""
        m = Move('R')
        self.assertIs(m.doubled.doubled, m)

    def test_cache_skips_timed_moves(self) -> None:
        """Test that timed moves, unique by nature, are not cached."""
        cache = Move._cache  # ruff: ignore[private-member-access]
        before = len(cache)

        for timestamp in range(10_000):
            Move(f'R@{ timestamp }')

        self.assertEqual(len(cache), before)
        self.assertEqual(Move('R@100'), Move('R@100'))

    def test_cache_is_bounded(self) -> None:
        """Test that the cache keeps a bounded number of moves."""
        cache = Move._cache  # ruff: ignore[private-member-access]
        self.addCleanup(cache.update, dict(cache))
        self.addCleanup(cache.clear)

        for index in range(MOVE_CACHE_SIZE + 1_000):
            Move(f'Q{ index }Z')

        self.assertEqual(len(cache), MOVE_CACHE_SIZE)
        self.assertIs(Move('R'), Move('R'))

    def test_cache_eviction_is_thread_safe(self) -> None:
        """Test that threads filling a full cache never fail to evict."""
        cache = Move._cache  # ruff: ignore[private-member-access]
        self.addCleanup(cache.update, dict(cache))
        self.addCleanup(cache.clear)
        self.addCleanup(sys.setswitchinterval, sys.getswitchinterval())

        for index in range(MOVE_CACHE_SIZE):
            Move(f'P{ index }Z')

        errors: list[Exception] = []

        def create_moves(worker: int) -> None:
            try:
                for index in range(5_000):
                    Move(f'Q{ worker }-{ index }Z')
            # ruff: ignore[catch-exception-or-base-exception]
            except Exception as error:
                errors.append(error)

        sys.setswitchinterval(1e-6)
        threads = [
            threading.Thread(target=create_moves, args=(worker,))
            for worker in range(8)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(errors, [])
        self.assertEqual(len(cache), MOVE_CACHE_SIZE)

    def test_cache_miss_rechecked_under_lock(self) -> None:
        """Test that a move cached while waiting for the lock is reused."""
        cache = Move._cache  # ruff: ignore[private-member-access]
        self.addCleanup(cache.update, dict(cache))
        self.addCleanup(cache.clear)
        cached = Move('R')

        class RacingLock:
            """Lock under which another thread has just cached the move."""

            def __enter__(self) -> None:
                cache['Q-race-Z'] = cached

            def __exit__(
                self,
                kind: type[BaseException] | None,
                error: BaseException | None,
                traceback: TracebackType | None,
            ) -> None:
                return None

        with patch.object(Move, '_cache_lock', RacingLock()):
            self.assertIs(Move('Q-race-Z'), cached)

    def test_cache_preserves_cached_properties(self) -> None:
        """Test that cached properties are shared across identical moves."""
        m1 = Move('F2')
        _ = m1.is_double
        m2 = Move('F2')
        self.assertIs(m1, m2)
        self.assertTrue(m2.is_double)

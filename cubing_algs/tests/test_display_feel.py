"""
Tests for the curves a layer turns along.

What every one of them owes is that nothing jumps: it leaves from where
the layer is, ends where the move lands, and never moves the layer by
more than its own speed says.
"""
import math
import unittest
from itertools import pairwise

from cubing_algs.display.feel import ease
from cubing_algs.display.feel import magnetic
from cubing_algs.display.feel import robot
from cubing_algs.display.feel import spring
from cubing_algs.display.feel import steepest
from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.options import FEELS
from cubing_algs.display.options import Feel
from cubing_algs.vcube import VCube

STEPS = 1000


class TestEase(unittest.TestCase):
    """Tests for the easing of a turn."""

    def test_the_ends_are_left_where_they_are(self) -> None:
        """Test that easing changes neither the start nor the end."""
        self.assertAlmostEqual(ease(0.0), 0.0)
        self.assertAlmostEqual(ease(1.0), 1.0)

    def test_the_middle_is_left_where_it_is(self) -> None:
        """Test that half way through a turn is half way round."""
        self.assertAlmostEqual(ease(0.5), 0.5)

    def test_the_turn_starts_and_ends_slowly(self) -> None:
        """Test that the first tenth covers less ground than the middle."""
        self.assertLess(ease(0.1), 0.1)
        self.assertGreater(ease(0.9), 0.9)


class TestCurves(unittest.TestCase):
    """Tests for what every curve owes, and for what each one is."""

    def test_the_ends_are_exact(self) -> None:
        """Test that a move lands where it goes, to the last bit."""
        for name, feel in FEELS.items():
            with self.subTest(feel=name):
                self.assertEqual(feel.curve(0.0), 0.0)
                self.assertEqual(feel.curve(1.0), 1.0)

    def test_beyond_the_ends_nothing_moves(self) -> None:
        """Test that an out of range share of time is clamped."""
        for name, feel in FEELS.items():
            with self.subTest(feel=name):
                self.assertEqual(feel.curve(-1.0), 0.0)
                self.assertEqual(feel.curve(2.0), 1.0)

    def test_no_curve_jumps(self) -> None:
        """Test that a thousandth of the time is a small step, anywhere."""
        for name, feel in FEELS.items():
            reached = [feel.curve(step / STEPS) for step in range(STEPS + 1)]
            fastest = max(
                abs(after - before) for before, after in pairwise(reached)
            )

            with self.subTest(feel=name):
                self.assertLess(fastest, 0.01)
                self.assertAlmostEqual(
                    steepest(feel.curve), fastest * STEPS, delta=0.4,
                )

    def test_the_magnets_catch_then_ring(self) -> None:
        """Test that a layer leaves late, goes a little too far, and back."""
        reached = [magnetic(step / STEPS) for step in range(STEPS + 1)]

        self.assertLess(magnetic(0.1), ease(0.1))
        self.assertGreater(max(reached), 1.01)
        self.assertLess(max(reached), 1.04)
        self.assertLess(min(reached[reached.index(max(reached)):]), 1.0)

    def test_a_spring_goes_well_past_its_end(self) -> None:
        """Test that it starts at once, and swings around where it goes."""
        reached = [spring(step / STEPS) for step in range(STEPS + 1)]

        self.assertGreater(spring(0.1), 0.3)
        self.assertGreater(max(reached), 1.1)
        self.assertLess(max(reached), 1.2)

    def test_a_robot_is_even_then_waits(self) -> None:
        """Test that a layer turns at one speed, and stops dead."""
        self.assertAlmostEqual(robot(0.2), 2.0 * robot(0.1))
        self.assertLess(robot(0.45), 1.0)
        self.assertEqual(robot(0.5), 1.0)

    def test_a_curve_missing_an_end_is_refused(self) -> None:
        """Test that a layer is never left short of where it goes."""
        for name, curve in {
                'late': lambda share: share / 2,
                'early': lambda share: 1.0 - share / 2,
                'nowhere': lambda _share: math.nan,
        }.items():
            with self.subTest(curve=name), self.assertRaises(ValueError):
                Feel(name, curve)


class TestTurningAlongACurve(unittest.TestCase):
    """Tests for the scenes a curve leads to."""

    def test_a_retimed_turn_does_not_move(self) -> None:
        """Test that a turn made shorter stays where it is, past its end."""
        for name, feel in FEELS.items():
            for share in (0.1, 0.24, 0.5, 0.7, 0.9):
                animation = Animation(VCube(), 'R', duration=0.2, feel=feel)
                before = animation.advance(0.2 * share)
                animation.retime(0.07)

                with self.subTest(feel=name, share=share):
                    after = animation.scene

                    self.assertAlmostEqual(
                        animation.elapsed / animation.step, share,
                    )

                    for one, other in zip(
                            before.instances, after.instances, strict=True,
                    ):
                        for first, second in zip(
                                one.model.values, other.model.values,
                                strict=True,
                        ):
                            self.assertAlmostEqual(first, second)

    def test_a_robot_waits_on_a_single_scene(self) -> None:
        """Test that a layer which stopped is not drawn again and again."""
        animation = Animation(
            VCube(), 'R', duration=1.0, feel=FEELS['robot'],
        )
        waiting = animation.advance(0.6)

        self.assertIs(animation.advance(0.2), waiting)
        self.assertIsNot(animation.advance(0.3), waiting)

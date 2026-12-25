"""Tests for the camera going where the moves are best seen."""
import math
import unittest
from itertools import product

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.director import AIMS
from cubing_algs.display.gl.director import ANTICIPATION
from cubing_algs.display.gl.director import View
from cubing_algs.display.gl.director import aimed
from cubing_algs.display.gl.director import follow
from cubing_algs.display.gl.director import steer
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.transforms import AXIS_Y
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.options import FEELS
from cubing_algs.display.options import SCENERIES
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.vcube import VCube

HOME = View.of('')


def direction(view: View) -> Vec3:
    """
    Tell from which side of the cube a view looks.

    Returns:
        The way from the center of the cube to the camera.

    """
    camera = DEFAULT_PRESENTATION.camera(1.0)
    steer(camera, view)

    return camera.position.normalized()


class TestAims(unittest.TestCase):
    """Tests for where each move is seen from."""

    def test_the_face_turning_is_seen(self) -> None:
        """Test that the camera is well on the side of every face."""
        for face, basis in zip('URFDLB', FACE_BASES, strict=True):
            with self.subTest(face=face):
                self.assertGreater(
                    direction(AIMS[face]).dot(basis.normal), 0.3,
                )

    def test_a_move_is_seen_a_little_before_it_starts(self) -> None:
        """Test the way there, the way back, and what waits behind."""
        for clock, moves, aim in (
                (0.0, '', HOME),
                (0.0, 'L', AIMS['L']),
                (0.0, "Lw'", AIMS['L']),
                (0.0, 'M2', AIMS['M']),
                (0.0, 'x', HOME),
                (0.0, '. .', HOME),
                (0.0, 'R@0 .@100', AIMS['R']),
                (0.0, 'R@0 B@2000', AIMS['R']),
                (1.5, 'R@0 B@2000', HOME),
                (2.0 - ANTICIPATION + 0.01, 'R@0 B@2000', AIMS['B']),
                (5.0, 'R@0 B@2000', HOME),
        ):
            animation = Animation(VCube(), moves)
            animation.advance(clock)

            with self.subTest(clock=clock, moves=moves):
                self.assertEqual(aimed(animation, HOME), aim)

    def test_a_cube_held_some_other_way_is_followed(self) -> None:
        """Test that the face is seen wherever it is held."""
        held = Quat.from_axis_angle(AXIS_Y, math.pi / 2)

        for face, basis in zip('URFDLB', FACE_BASES, strict=True):
            view = aimed(
                Animation(VCube(), face), HOME, orientation=held,
            )

            with self.subTest(face=face):
                self.assertGreater(
                    direction(view).dot(held.rotate(basis.normal)), 0.3,
                )
                self.assertLessEqual(abs(view.yaw - HOME.yaw), math.pi)


class TestFollow(unittest.TestCase):
    """Tests for the way from a view to another."""

    def test_the_way_does_not_depend_on_the_frames(self) -> None:
        """Test that one step of a second is worth sixty small ones."""
        whole = follow(HOME, AIMS['B'], 0.5)
        view = HOME

        for _ in range(60):
            view = follow(view, AIMS['B'], 0.5 / 60)

        self.assertAlmostEqual(view.yaw, whole.yaw)
        self.assertAlmostEqual(view.pitch, whole.pitch)

    def test_it_gets_there(self) -> None:
        """Test that the end is reached exactly, and kept."""
        view = HOME

        for _ in range(200):
            view = follow(view, AIMS['D'], 1 / 60)

        self.assertEqual(view, AIMS['D'])
        self.assertEqual(follow(view, view, 1.0), view)

    def test_a_camera_stays_as_far_as_it_was(self) -> None:
        """Test that only the side it looks from changes."""
        camera = DEFAULT_PRESENTATION.camera(1.0)
        distance = camera.position.length()

        for view in AIMS.values():
            steer(camera, view)

            self.assertAlmostEqual(camera.position.length(), distance)


class TestDirectedPicture(StudioTestCase):
    """Tests for the pictures taken from where a director goes."""

    def test_the_cube_is_never_cut(self) -> None:
        """Test the edges of the picture, a layer on its way round."""
        # A cube fits its picture to the pixel: a smaller one would have
        # its corners smoothed over the edge
        picture = Presentation(image_size=512)
        side = picture.image_size

        for size, (move, view) in product((3, 6), AIMS.items()):
            if size == 6 and move in 'MES':
                continue

            animation = Animation(
                VCube(size=size), move, picture, feel=FEELS['spring'],
            )
            scene = animation.advance(animation.duration * 0.2)
            camera = picture.camera(scene.geometry.radius)
            steer(camera, view)
            alpha = render_scene(
                scene, camera, picture, context=self.context,
            )[COLOR_CHANNELS - 1::COLOR_CHANNELS]

            with self.subTest(size=size, move=move):
                self.assertTrue(any(alpha))
                self.assertFalse(any(
                    alpha[:side] + alpha[-side:]
                    + alpha[::side] + alpha[side - 1::side],
                ))

    def test_no_ground_is_seen_from_below(self) -> None:
        """Test that the way down to a ``D`` meets nothing on its way."""
        picture = Presentation(image_size=48, scenery=SCENERIES['day'])
        scene = Animation(VCube(), '', picture).scene
        bare = Presentation(image_size=48)

        for step in range(1, 9):
            view = follow(HOME, AIMS['D'], step / 4)
            camera = picture.camera(scene.geometry.radius)
            steer(camera, view)
            grounded = render_scene(
                scene, camera, picture, context=self.context,
            )
            middle = (24 * 48 + 24) * COLOR_CHANNELS
            alone = render_scene(scene, camera, bare, context=self.context)

            with self.subTest(pitch=math.degrees(view.pitch)):
                for channel in range(COLOR_CHANNELS):
                    self.assertAlmostEqual(
                        grounded[middle + channel], alone[middle + channel],
                        delta=12,
                    )

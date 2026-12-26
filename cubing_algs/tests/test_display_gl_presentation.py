"""Tests for the presentation objects of the GPU rendering backend."""
import math
import unittest
from dataclasses import replace
from typing import TYPE_CHECKING

from cubing_algs.display import gl
from cubing_algs.display.gl.constants import ANIMATION_LOOP
from cubing_algs.display.gl.constants import BOUNDING_RADIUS
from cubing_algs.display.gl.constants import CLASSIC_LOOK
from cubing_algs.display.gl.constants import DEFAULT_LOOK
from cubing_algs.display.gl.constants import FRAME_RATE
from cubing_algs.display.gl.constants import HOLD_END
from cubing_algs.display.gl.constants import HOLD_START
from cubing_algs.display.gl.constants import MOVE_DURATION
from cubing_algs.display.gl.constants import POSTER_LIMIT
from cubing_algs.display.gl.constants import RENDER_SIZE
from cubing_algs.display.gl.constants import STUDIO_LOOK
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import STUDIO_PALETTE
from cubing_algs.display.palettes import PALETTES

if TYPE_CHECKING:
    from cubing_algs.display.options import AnimationOptions

# How far two angles may differ and still be the same one.
TOLERANCE = 1e-9


class TestPresentationDefaults(unittest.TestCase):
    """Tests for what a presentation asks for when asked nothing."""

    def test_the_default_is_the_library_default(self) -> None:
        """Test that an empty presentation draws the plain picture."""
        presentation = Presentation()

        self.assertEqual(presentation.palette, '')
        self.assertEqual(presentation.mode, '')
        self.assertEqual(presentation.mask, '')
        self.assertEqual(presentation.rotation, '')
        self.assertEqual(presentation.distance, 0.0)
        self.assertEqual(presentation.image_size, RENDER_SIZE)
        self.assertEqual(presentation.look, DEFAULT_LOOK)
        self.assertEqual(presentation.orientation, IDENTITY)

    def test_the_shared_default_is_the_empty_one(self) -> None:
        """Test that the module constant is the plain presentation."""
        self.assertEqual(DEFAULT_PRESENTATION, Presentation())

    def test_a_variant_is_one_replace_away(self) -> None:
        """Test that a presentation is frozen and copies cleanly."""
        variant = replace(DEFAULT_PRESENTATION, mode='oll')

        self.assertEqual(variant.mode, 'oll')
        self.assertEqual(DEFAULT_PRESENTATION.mode, '')
        self.assertEqual(variant.palette, DEFAULT_PRESENTATION.palette)

    def test_a_presentation_cannot_be_written_to(self) -> None:
        """Test that nothing changes a presentation under its caller."""
        with self.assertRaises(AttributeError):
            DEFAULT_PRESENTATION.mode = 'oll'  # type: ignore[misc]


class TestFromOptions(unittest.TestCase):
    """Tests for the one door turning options into objects."""

    def test_no_option_is_the_default(self) -> None:
        """Test that nothing said, or said empty, is the plain picture."""
        self.assertEqual(Presentation.from_options({}), Presentation())
        self.assertEqual(Playback.from_options({}), Playback())
        self.assertEqual(
            Presentation.from_options({
                'mode': '', 'image_size': 0, 'material': '', 'lighting': '',
            }),
            Presentation(),
        )

    def test_options_land_in_their_field(self) -> None:
        """Test that each object takes its options and leaves the others."""
        look = Look(ambient=0.1)
        options: AnimationOptions = {
            'orientation': 'DF',
            'mode': 'oll',
            'image_size': 64,
            'lighting': look,
            'material': 'stickers',
            'move_duration': 0.5,
            'hold_start': 0.0,
            'loop': 3,
            'feel': 'smooth',
        }

        self.assertEqual(
            Presentation.from_options(options),
            Presentation(
                mode='oll',
                image_size=64,
                look=look,
                material=MATERIALS['stickers'],
            ),
        )
        self.assertEqual(
            Playback.from_options(options),
            Playback(duration=0.5, hold_start=0.0, loop=3),
        )

    def test_a_loop_no_file_can_say_is_refused(self) -> None:
        """Test that the bounds of a GIF are checked before any drawing."""
        for loop in (-1, 65536):
            with self.subTest(loop=loop), self.assertRaises(ValueError):
                Playback.from_options({'loop': loop})


class TestPresentationSize(unittest.TestCase):
    """Tests for the size a presentation hands to a framebuffer."""

    def test_the_size_is_square(self) -> None:
        """Test that an image size becomes the pair moderngl asks for."""
        self.assertEqual(Presentation(image_size=256).size, (256, 256))

    def test_the_default_size_is_the_render_one(self) -> None:
        """Test that nothing said means the default render size."""
        self.assertEqual(
            DEFAULT_PRESENTATION.size,
            (RENDER_SIZE, RENDER_SIZE),
        )

    def test_a_size_nothing_is_drawn_at(self) -> None:
        """Test that an image has pixels, and a poster not too many."""
        for side in (0, -4):
            with (
                    self.subTest(side=side),
                    self.assertRaisesRegex(ValueError, '1 pixel wide'),
            ):
                Presentation(image_size=side)

        self.assertEqual(
            Presentation(image_size=POSTER_LIMIT, quality='poster').size,
            (POSTER_LIMIT, POSTER_LIMIT),
        )

        with self.assertRaisesRegex(ValueError, 'poster'):
            Presentation(image_size=POSTER_LIMIT + 1, quality='poster')

    def test_zero_is_the_default_size(self) -> None:
        """Test that the option left at zero still means the default."""
        self.assertEqual(
            Presentation.from_options({'image_size': 0}), Presentation(),
        )


class TestPresentationPieces(unittest.TestCase):
    """Tests for what a lighting and a material settle together."""

    def test_the_studio_brings_its_palette(self) -> None:
        """Test that only a palette left out is chosen by the light."""
        classic = Presentation(look=CLASSIC_LOOK)

        self.assertEqual(Presentation().colors, STUDIO_PALETTE)
        self.assertEqual(Presentation(palette='neon').colors, 'neon')
        self.assertEqual(classic.colors, '')
        self.assertIn(STUDIO_PALETTE, PALETTES)

    def test_only_classic_stickers_keep_the_chamfer(self) -> None:
        """Test that anything else is drawn with rounded pieces."""
        for look in (CLASSIC_LOOK, STUDIO_LOOK):
            for material in MATERIALS.values():
                presentation = Presentation(look=look, material=material)

                with self.subTest(look=look.shading, material=material.name):
                    self.assertEqual(
                        presentation.geometry(3).rounded,
                        look.is_studio
                        or not material.printed
                        or bool(material.pattern),
                    )


class TestPresentationCamera(unittest.TestCase):
    """Tests for the camera a presentation frames a cube with."""

    def test_the_rotation_reaches_the_camera(self) -> None:
        """Test that the rotation string is the one the camera reads."""
        camera = Presentation(rotation='y90').camera(BOUNDING_RADIUS)

        self.assertAlmostEqual(camera.yaw, math.radians(90), delta=TOLERANCE)

    def test_the_distance_reaches_the_camera(self) -> None:
        """Test that a distance given by hand is the one used."""
        camera = Presentation(distance=6.0).camera(BOUNDING_RADIUS)

        self.assertEqual(camera.distance, 6.0)

    def test_the_radius_frames_the_cube_it_is_given(self) -> None:
        """Test that a wider sphere is framed with a wider angle."""
        presentation = Presentation()

        self.assertGreater(
            presentation.camera(2.0).fov,
            presentation.camera(1.0).fov,
        )


class TestPlayback(unittest.TestCase):
    """Tests for how an animation is paced."""

    def test_the_default_is_the_library_default(self) -> None:
        """Test that an empty playback runs at the library pace."""
        playback = Playback()

        self.assertEqual(playback.frame_rate, FRAME_RATE)
        self.assertEqual(playback.duration, MOVE_DURATION)
        self.assertEqual(playback.loop, ANIMATION_LOOP)
        self.assertEqual(playback.hold_start, HOLD_START)
        self.assertEqual(playback.hold_end, HOLD_END)

    def test_the_shared_default_is_the_empty_one(self) -> None:
        """Test that the module constant is the plain playback."""
        self.assertEqual(DEFAULT_PLAYBACK, Playback())

    def test_a_playback_cannot_be_written_to(self) -> None:
        """Test that nothing changes a playback under its caller."""
        with self.assertRaises(AttributeError):
            DEFAULT_PLAYBACK.loop = 3  # type: ignore[misc]

    def test_a_pace_nothing_plays_at_is_refused(self) -> None:
        """Test that time goes forward, and a shutter opens for a share."""
        nan = float('nan')

        for speed in (0.0, -1.0, float('inf'), nan):
            with self.subTest(speed=speed), self.assertRaises(ValueError):
                Playback(speed=speed)

        for shutter in (-0.1, 1.1, nan):
            with self.subTest(shutter=shutter), self.assertRaises(ValueError):
                Playback(shutter=shutter)

        for hold in (-1.0, nan):
            with self.subTest(hold=hold):
                with self.assertRaisesRegex(ValueError, 'first image is held'):
                    Playback(hold_start=hold)

                with self.assertRaisesRegex(ValueError, 'last image is held'):
                    Playback(hold_end=hold)


class TestPlaybackDurations(unittest.TestCase):
    """Tests for how long each frame of an animation is shown."""

    def test_both_ends_are_held(self) -> None:
        """Test that the states an animation starts and ends on last."""
        playback = Playback(frame_rate=25.0, hold_start=0.8, hold_end=1.2)

        self.assertEqual(
            playback.durations(4),
            [0.8, 0.04, 0.04, 1.2],
        )

    def test_a_single_frame_is_held_as_the_end(self) -> None:
        """Test that a state reached by no move takes the last hold."""
        playback = Playback(frame_rate=25.0, hold_start=0.8, hold_end=1.2)

        self.assertEqual(playback.durations(1), [1.2])

    def test_no_frame_lasts_nothing(self) -> None:
        """Test that an empty animation has nothing to show."""
        self.assertEqual(Playback().durations(0), [])

    def test_a_hold_shorter_than_a_frame_is_ignored(self) -> None:
        """Test that a null hold plays the animation straight through."""
        playback = Playback(frame_rate=25.0, hold_start=0.0, hold_end=0.01)

        self.assertEqual(playback.durations(3), [0.04, 0.04, 0.04])


class TestPresentationLook(unittest.TestCase):
    """Tests for the look a presentation carries."""

    def test_a_look_travels_with_the_presentation(self) -> None:
        """Test that a variant look rides along rather than beside."""
        look = Look(ambient=0.1)
        presentation = Presentation(look=look)

        self.assertEqual(presentation.look, look)
        self.assertNotEqual(presentation.look, DEFAULT_LOOK)


class TestPublicDoor(unittest.TestCase):
    """Tests for what the sub-module hands to an outside caller."""

    def test_everything_a_render_needs_is_exported(self) -> None:
        """Test that a picture can be described without a deep import."""
        for name in ('Presentation', 'Playback', 'Look'):
            with self.subTest(name=name):
                self.assertIn(name, gl.__all__)
                self.assertTrue(hasattr(gl, name))

    def test_the_exported_classes_are_the_ones_of_the_modules(self) -> None:
        """Test that the door opens onto the very same classes."""
        self.assertIs(gl.Presentation, Presentation)
        self.assertIs(gl.Playback, Playback)
        self.assertIs(gl.Look, Look)

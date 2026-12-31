"""Tests for the options every 3D rendering is described with."""
import re
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import unittest
from dataclasses import replace
from unittest import mock

from cubing_algs.display import look
from cubing_algs.display.constants import DISTANCE
from cubing_algs.display.constants import ROTATION
from cubing_algs.display.gl import constants
from cubing_algs.display.gl.constants import VIEWER_SIZE
from cubing_algs.display.gl.filmstrip import STRIP_COLUMNS
from cubing_algs.display.gl.filmstrip import STRIP_SIZE
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.terminal import TERMINAL_PLAYBACK
from cubing_algs.display.gl.wall import WALL_IMAGE_SIZE
from cubing_algs.display.gl.web import PAGE_SIZE
from cubing_algs.display.look import Look
from cubing_algs.display.options import DEFAULT_VOICE
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.options import RENAMED
from cubing_algs.display.options import SCENERIES
from cubing_algs.display.options import SHAPES
from cubing_algs.display.options import STUDIO_PALETTE
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import CubeOptions
from cubing_algs.display.options import FingerprintOptions
from cubing_algs.display.options import Material
from cubing_algs.display.options import ModelOptions
from cubing_algs.display.options import MosaicPageOptions
from cubing_algs.display.options import MotionOptions
from cubing_algs.display.options import PageOptions
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import PlayOptions
from cubing_algs.display.options import Scenery
from cubing_algs.display.options import SoundOptions
from cubing_algs.display.options import StillModelOptions
from cubing_algs.display.options import StripOptions
from cubing_algs.display.options import Voice
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import check_options
from cubing_algs.display.options import land_options
from cubing_algs.display.options import option_names
from cubing_algs.display.options import resolve_option
from cubing_algs.exceptions import CubingAlgsError
from cubing_algs.exceptions import UnknownOptionError

KINDS: tuple[type, ...] = (
    FingerprintOptions,
    CubeOptions, PictureOptions, StripOptions, MotionOptions,
    PlayOptions, AnimationOptions, WindowOptions, StillModelOptions,
    ModelOptions, SoundOptions, PageOptions, MosaicPageOptions,
)

# What a mere import of the library, or of its command line, loads none of
HEAVY = ('moderngl', 'glfw', 'PIL', 'cubing_algs.display.gl')


class TestDeclarations(unittest.TestCase):
    """Tests for an option being declared the same way everywhere."""

    def test_every_option_is_in_both_places(self) -> None:
        """Test that OPTIONS and the typed dictionaries name the same."""
        typed = {name for kind in KINDS for name in option_names(kind)}

        self.assertEqual(typed, set(OPTIONS))

    def test_every_option_is_documented(self) -> None:
        """Test that the docstring declaring an option describes it."""
        documentation = '\n'.join(str(kind.__doc__) for kind in KINDS)

        for name, option in OPTIONS.items():
            with self.subTest(name=name):
                self.assertIn(f'``{ name }``', documentation)
                self.assertTrue(option.summary)

            for value in option.values:
                with self.subTest(name=name, value=value):
                    self.assertIn(f'``{ value }``', documentation)

    def test_a_named_value_knows_its_name(self) -> None:
        """Test that a value is registered under the name it carries."""
        for name, option in OPTIONS.items():
            for key, value in option.values.items():
                with self.subTest(name=name, key=key):
                    self.assertEqual(getattr(value, 'name', key), key)

    def test_the_default_comes_first(self) -> None:
        """Test that the help of an option opens on its default value."""
        presentation = Presentation()
        playback = Playback()

        for name, option in OPTIONS.items():
            if not option.values:
                continue

            if name == 'voice':
                # A sound is played on it, and no picture holds one
                self.assertEqual(
                    next(iter(option.values.values())), DEFAULT_VOICE,
                )
                continue

            field = RENAMED.get(name, name)
            holder = (
                playback if name in {'feel', 'camera'} else presentation
            )

            with self.subTest(name=name):
                self.assertEqual(
                    next(iter(option.values.values())),
                    getattr(holder, field),
                )

    def test_the_help_lists_the_values(self) -> None:
        """Test that a value added to a registry is in the help."""
        with mock.patch.dict(MATERIALS, {'gold': Material('gold')}):
            self.assertIn('marble, gold', OPTIONS['material'].help)

        self.assertNotIn('gold', OPTIONS['material'].help)
        self.assertEqual(OPTIONS['mask'].help, 'Display mask')

    def test_the_help_opens_on_the_default_told_from_the_others(self) -> None:
        """Test how a value left out is said, named or not."""
        self.assertEqual(
            OPTIONS['lighting'].help,
            'How the light falls: studio (default), classic',
        )
        self.assertEqual(
            OPTIONS['speed'].help,
            'How fast everything goes, 0.5 for twice as slow (default: 1)',
        )

    def test_the_defaults_said_are_the_real_ones(self) -> None:
        """Test the words of the help against what is drawn."""
        playback = Playback()
        real = {
            'image_size': (
                Presentation().image_size, STRIP_SIZE, WALL_IMAGE_SIZE,
                PAGE_SIZE,
            ),
            'distance': (DISTANCE,),
            'columns': (STRIP_COLUMNS,),
            'shutter': (playback.shutter,),
            'speed': (playback.speed,),
            'move_duration': (playback.duration,),
            'frame_rate': (playback.frame_rate,),
            'loop': (playback.loop, TERMINAL_PLAYBACK.loop),
            'hold_start': (playback.hold_start,),
            'hold_end': (playback.hold_end,),
        }

        for name, values in real.items():
            with self.subTest(name=name):
                self.assertEqual(
                    [float(number) for number in re.findall(
                        r'[\d.]+', OPTIONS[name].default,
                    )],
                    list(values),
                )

        self.assertEqual(
            OPTIONS['window_size'].default, '{}x{}'.format(*VIEWER_SIZE),
        )
        self.assertIn(ROTATION, OPTIONS['rotation'].default)
        self.assertIn(STUDIO_PALETTE, OPTIONS['palette'].default)


class TestVoice(unittest.TestCase):
    """Tests for an instrument of one's own."""

    def test_an_unknown_wave_is_refused(self) -> None:
        """Test that the waves there are get listed."""
        with self.assertRaisesRegex(UnknownOptionError, 'triangle'):
            Voice('flute', 'square', 1.0, 1.0, 5000.0, 5000.0)

    def test_a_number_of_nothing_is_refused(self) -> None:
        """Test that a sound is never divided by zero."""
        fields = ('pitch', 'ring', 'bright', 'dull')

        for place, field in enumerate(fields):
            for value in (0.0, -1.0, float('nan'), float('inf')):
                numbers = [1.0] * len(fields)
                numbers[place] = value

                with (
                        self.subTest(field=field, value=value),
                        self.assertRaisesRegex(ValueError, field),
                ):
                    Voice('flute', 'sine', *numbers)


class TestScenery(unittest.TestCase):
    """Tests for a scenery of one's own."""

    def test_an_unknown_backdrop_is_refused(self) -> None:
        """Test that the backdrops there are get listed."""
        with self.assertRaisesRegex(UnknownOptionError, 'space'):
            Scenery('mine', '#ffffff', backdrop='jungle')

    def test_a_room_takes_a_ground(self) -> None:
        """Test that walls of no color are refused."""
        with self.assertRaisesRegex(ValueError, 'ground'):
            Scenery('mine', backdrop='room')

    def test_only_nothing_is_transparent(self) -> None:
        """Test that a ground or a backdrop fills the picture."""
        for name, scenery in SCENERIES.items():
            with self.subTest(scenery=name):
                self.assertEqual(scenery.opaque, name != 'none')


class TestCheckOptions(unittest.TestCase):
    """Tests for the options an output refuses."""

    def test_the_closest_name_is_given(self) -> None:
        """Test that a typo is answered with the option it stands for."""
        with self.assertRaises(UnknownOptionError) as caught:
            check_options(PictureOptions, {'materiel': 'x'})

        self.assertIn('did you mean "material"?', str(caught.exception))
        self.assertIn('image_size', str(caught.exception))
        self.assertIsInstance(caught.exception, CubingAlgsError)
        self.assertIsInstance(caught.exception, ValueError)

    def test_the_options_of_the_output_pass(self) -> None:
        """Test that every option of an output is accepted by it."""
        for kind in KINDS:
            with self.subTest(kind=kind.__name__):
                check_options(kind, dict.fromkeys(option_names(kind)))

    def test_the_option_of_another_output_is_refused(self) -> None:
        """Test that a frame rate means nothing to a window."""
        with self.assertRaises(UnknownOptionError):
            check_options(WindowOptions, {'frame_rate': 25.0})


class TestResolveOption(unittest.TestCase):
    """Tests for a value given by name or as it is."""

    def test_a_name_and_a_value_are_the_same(self) -> None:
        """Test that a registered value goes by its name."""
        material = MATERIALS['stickers']

        self.assertIs(resolve_option('material', 'stickers'), material)
        self.assertIs(resolve_option('material', material), material)

    def test_a_variant_is_taken_as_it_is(self) -> None:
        """Test that a value tuned by hand is not replaced."""
        variant = replace(look.DEFAULT_LOOK, ambient=0.1)

        self.assertIs(resolve_option('lighting', variant), variant)

    def test_an_unknown_name_is_refused(self) -> None:
        """Test that no unknown value falls back on the default."""
        for value in ('sticker', Material('sticker')):
            with (
                    self.subTest(value=value),
                    self.assertRaisesRegex(
                        UnknownOptionError, 'did you mean "stickers"',
                    ),
            ):
                resolve_option('material', value)

    def test_a_name_close_to_nothing_lists_them_all(self) -> None:
        """Test that a name like no other still says what exists."""
        with self.assertRaises(UnknownOptionError) as caught:
            resolve_option('material', 'zzz')

        self.assertNotIn('did you mean', str(caught.exception))
        self.assertIn('Available: stickerless, stickers', str(caught.exception))

    def test_a_value_of_another_kind_is_refused(self) -> None:
        """Test that a shape is not a material."""
        for value in (SHAPES['cube'], 3):
            with self.subTest(value=value), self.assertRaises(TypeError):
                resolve_option('material', value)

    def test_a_number_must_be_finite(self) -> None:
        """Test that a pace never ending is refused."""
        for value in (float('nan'), float('inf')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                resolve_option('frame_rate', value)

    def test_a_whole_number_must_hold_in_a_float(self) -> None:
        """Test that an integer no float holds is refused by its name."""
        # Past 4 300 digits, Python refuses to write the number itself
        for digits in (400, 5000):
            for name in ('distance', 'speed', 'move_duration', 'image_size'):
                with (
                    self.subTest(name=name, digits=digits),
                    self.assertRaisesRegex(ValueError, f'{ name } must be'),
                ):
                    resolve_option(name, 10 ** digits)

    def test_a_finite_number_is_kept_as_it_is(self) -> None:
        """Test that a number is handed back untouched."""
        self.assertEqual(resolve_option('frame_rate', 50.0), 50.0)


class TestLandOptions(unittest.TestCase):
    """Tests for options turned into fields."""

    def test_only_the_fields_are_kept(self) -> None:
        """Test that empty and foreign options are left out."""
        self.assertEqual(
            land_options(
                {
                    'lighting': 'classic', 'mode': '', 'mask': None,
                    'loop': 0, 'distance': 3.0,
                },
                {'look', 'mode', 'mask', 'loop'},
            ),
            {'look': look.CLASSIC_LOOK, 'loop': 0},
        )


class TestLook(unittest.TestCase):
    """Tests for the look keeping the address it was first given."""

    def test_the_backend_shares_the_look_of_the_options(self) -> None:
        """Test that both modules hold the very same objects."""
        self.assertIs(constants.Look, Look)

        for name in (
                'CLASSIC_LOOK', 'CORE_COLOR', 'DEFAULT_LOOK',
                'RENDER_SAMPLES', 'STUDIO_LOOK', 'blended', 'lerp',
        ):
            with self.subTest(name=name):
                self.assertIs(getattr(constants, name), getattr(look, name))


class TestImports(unittest.TestCase):
    """Tests for the options costing nothing to who draws nothing."""

    def test_nothing_of_the_backend_is_loaded(self) -> None:
        """Test that the library and its command line load no backend."""
        script = (
            'import sys; import cubing_algs.cli; '
            'cubing_algs.cli.build_parser(); '
            f'print([name for name in { HEAVY } if name in sys.modules])'
        )
        # ruff: ignore[subprocess-without-shell-equals-true]
        done = subprocess.run(
            [sys.executable, '-c', script],
            capture_output=True, text=True, check=True,
        )

        self.assertEqual(done.stdout.strip(), '[]')


class TestTypes(unittest.TestCase):
    """Tests for the options reaching a type checker."""

    def test_an_animation_is_a_picture(self) -> None:
        """Test that what a picture takes, an animation and a window do."""
        picture = set(option_names(PictureOptions))

        self.assertLess(picture, set(option_names(AnimationOptions)))
        self.assertLess(picture, set(option_names(WindowOptions)))
        self.assertLess(
            set(option_names(CubeOptions)), picture,
        )

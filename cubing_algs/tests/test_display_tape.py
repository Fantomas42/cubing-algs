"""Tests for the pictures written down instead of drawn."""
import re
import struct
import unittest
from importlib.util import find_spec
from typing import Any
from unittest import mock

from cubing_algs.display.gl import states
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.glsl import PROGRAMS
from cubing_algs.display.gl.glsl import program_sources
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.recording import Recording
from cubing_algs.display.gl.recording import record_film
from cubing_algs.display.gl.tape import INSTANCES
from cubing_algs.display.gl.tape import NOWHERE
from cubing_algs.display.gl.tape import SUM_KIND
from cubing_algs.display.gl.tape import Reel
from cubing_algs.display.gl.tape import Tape
from cubing_algs.display.gl.tape import extent
from cubing_algs.display.gl.tape import paints
from cubing_algs.display.gl.tape import plain
from cubing_algs.display.options import PageOptions
from cubing_algs.vcube import VCube

RECORDING = 'cubing_algs.display.gl.recording'

# Pictures going through every pass there is, or nearly.
PICTURES: tuple[PageOptions, ...] = (
    {'material': 'glass', 'scenery': 'day', 'shutter': 0.5},
    {'material': 'lava', 'quality': 'poster', 'scenery': 'night'},
    {'drawing': 'comic', 'trails': 'R U'},
    {'material': 'hologram', 'quality': 'poster', 'drawing': 'riso'},
    {'lighting': 'classic', 'material': 'stickers', 'drawing': 'pixel'},
)


def tapes_of(options: PageOptions) -> dict[str, Any]:
    """
    Record a cube playing two moves, for its tapes.

    Args:
        options: The options of the picture.

    Returns:
        The tapes, by name.

    """
    told: dict[str, Any] = {**record(options).told}
    tapes: dict[str, Any] = told['tapes']

    return tapes


def record(options: PageOptions) -> Recording:
    """
    Record a cube playing two moves.

    Args:
        options: The options of the picture.

    Returns:
        The recording.

    """
    playback = Playback.from_options(options)
    film = Film.of(
        VCube(), 'R U', Presentation.from_options(options), playback,
    )

    return Recording.of(
        lambda reel: [record_film(reel, film)], shutter=playback.shutter,
    )


def blank_tape() -> Tape:
    """
    Take a tape nothing is written on.

    Returns:
        The tape, of a picture whose pieces are ``b'cube'``.

    """
    return Tape(Reel(), [b'cube'], {'veil': {0.5: ('veil',)}})


class TestStates(unittest.TestCase):
    """Tests for the words OpenGL is driven with."""

    @unittest.skipUnless(find_spec('moderngl'), 'moderngl is not installed')
    def test_they_are_the_ones_of_moderngl(self) -> None:
        """Test that a number is not another one there."""
        import moderngl  # ruff: ignore[import-outside-top-level]

        for name, value in vars(states).items():
            if name.isupper():
                with self.subTest(name=name):
                    self.assertEqual(value, getattr(moderngl, name))


class TestValues(unittest.TestCase):
    """Tests for the values of the programs, as they are written."""

    def test_plain(self) -> None:
        """Test that numbers are told however they are given."""
        self.assertEqual(plain(value=True), 1)
        self.assertEqual(plain(0.1), 0.1)
        self.assertEqual(plain([1, (0.5, 2)]), (1, (0.5, 2)))
        self.assertEqual(plain(struct.pack('<2f', 1.5, -2.0)), (1.5, -2.0))

        with self.assertRaisesRegex(TypeError, 'takes numbers'):
            plain('red')

    def test_extent(self) -> None:
        """Test that a size is told from the one of the picture."""
        self.assertEqual(extent((1000, 700)), ('picture', 1))
        self.assertEqual(extent((2000, 1400)), ('picture', 2))
        self.assertEqual(extent((366, 256)), ('high', 256))
        self.assertEqual(extent((512, 512)), ('fixed', 512, 512))

    def test_paints(self) -> None:
        """Test that the only program giving no color is known."""
        self.assertEqual(
            [name for name in PROGRAMS if not paints(name)], ['depth'],
        )


class TestTape(unittest.TestCase):
    """Tests for a context writing down what it is asked."""

    def test_a_mask_waits_for_its_framebuffer(self) -> None:
        """Test that a mask is without effect until it is used."""
        tape = blank_tape()
        target = tape.simple_framebuffer((8, 8), 4)
        target.use()
        array = tape.vertex_array(tape.program(*program_sources('copy')), [])
        target.color_mask = (False, False, False, False)
        array.render(vertices=3)
        target.clear(depth=0.0)
        target.color_mask = (True, True, True, True)
        array.render(vertices=3)
        target.use()
        array.render(vertices=3)

        self.assertEqual(
            [step['mask'] for step in tape.steps if isinstance(step, dict)],
            [(1,) * 4, (0,) * 4, (0,) * 4, (1,) * 4],
        )

    def test_a_depth_is_drawn_without_its_colors(self) -> None:
        """Test that the renderer masks them, not the tape alone."""
        with mock.patch(
                'cubing_algs.display.gl.tape.paints', return_value=True,
        ):
            tapes = tapes_of({'trails': 'R'})

        self.assertEqual(
            {
                step['mask']
                for tape in tapes.values()
                for step in tape['steps']
                if isinstance(step, dict) and step.get('program') == 'depth'
            },
            {(0, 0, 0, 0)},
        )

    def test_the_samples_of_a_poster_are_kept(self) -> None:
        """Test that nothing clears them, and that a tile is no step."""
        tape = blank_tape()
        sums = tape.framebuffer([tape.texture((8, 8), 4, dtype=SUM_KIND)])
        array = tape.vertex_array(
            tape.program(*program_sources('poster-plain')), [],
        )
        sums.use()
        sums.clear()
        array.render(vertices=3)
        self.assertEqual(tape.steps, [])

        tape.viewport = NOWHERE
        array.render(vertices=3)
        step: dict[str, Any]
        step, = (kept for kept in tape.steps if isinstance(kept, dict))

        self.assertEqual(
            (step['do'], step['live']['sample_index']),
            ('trace', ('sample',)),
        )

    def test_values(self) -> None:
        """Test that a value known by a name is written by it."""
        tape = blank_tape()
        tape.simple_framebuffer((8, 8), 4).use()
        program = tape.program(*program_sources('glass-far'))
        array = tape.vertex_array(program, [
            (tape.buffer(reserve=4, dynamic=True), '1f/i', 'in_cell'),
        ])

        self.assertIsNone(program.get('nothing', None))
        self.assertTrue(array.placed)

        for value in (0.5, 0.25):
            program['veil'].value = value
            array.render()

        first, second = (
            step for step in tape.steps if isinstance(step, dict)
        )
        self.assertEqual(first['live'], {'veil': ('veil',)})
        self.assertEqual(second['live'], {})
        self.assertEqual(tape.reel.values, [{}, {'veil': 0.25}])
        self.assertEqual(first['buffers'], ((INSTANCES, '1f/i', 'in_cell'),))
        self.assertEqual(tape.reel.programs, ['glass-far'])

    def test_triangles_are_32_bits_numbers(self) -> None:
        """Test that no other index is written down."""
        tape = blank_tape()

        with self.assertRaisesRegex(ValueError, 'takes 4 bytes, got 2'):
            tape.vertex_array(
                tape.program(*program_sources('copy')), [],
                tape.buffer(b'xx'), 2,
            )

    def test_buffers_are_kept_once(self) -> None:
        """Test that two pictures share a mesh."""
        tape = blank_tape()

        self.assertEqual(tape.buffer(b'mesh').number, 0)
        self.assertEqual(tape.buffer(b'ball').number, 1)
        self.assertEqual(tape.buffer(b'mesh').number, 0)

        for held in (tape.buffer(b'mesh'), tape.texture((8, 8), 4)):
            held.release()

        tape.finish()


class TestLiveValues(unittest.TestCase):
    """Tests for what changes in a picture being told by its name."""

    def test_nothing_of_the_moment_is_written(self) -> None:
        """Test that a recording made otherwise is the same one."""
        for options in PICTURES:
            first = record(options)

            with (
                    mock.patch(f'{ RECORDING }.PICTURE', (1300, 900)),
                    mock.patch(
                        'cubing_algs.display.gl.tape.PICTURE', (1300, 900),
                    ),
                    mock.patch(f'{ RECORDING }.ASTRAY', 0.013),
                    mock.patch(f'{ RECORDING }.STRANGE_TIME', 2000.0),
                    mock.patch(f'{ RECORDING }.STRANGE_AXIS', 300),
                    mock.patch(f'{ RECORDING }.STRANGE_LAYER', 500),
                    mock.patch(f'{ RECORDING }.RAISED', 0.4),
                    mock.patch(f'{ RECORDING }.LOWERED', -1.1),
                    self.subTest(options=options),
            ):
                self.assertEqual(first.pack(), record(options).pack())

    def test_every_texture_read_is_made(self) -> None:
        """Test that a step only names what its tape holds."""
        for options in PICTURES:
            for name, tape in tapes_of(options).items():
                with self.subTest(options=options, tape=name):
                    held = len(tape['textures'])

                    for step in tape['steps']:
                        self.assertTrue(all(
                            number < held
                            for number in step.get('reads', {}).values()
                        ))

    def test_the_script_knows_every_step_and_value(self) -> None:
        """Test that what is written is what the page plays."""
        from cubing_algs.display.gl.web import read_web  # ruff: ignore[import-outside-top-level]

        cases = set(re.findall(r"case '([\w-]+)'", read_web('player.js')))
        met = {
            word
            for options in PICTURES
            for tape in tapes_of(options).values()
            for step in tape['steps']
            for word in (
                step['do'],
                *(tag[0] for tag in step.get('live', {}).values()),
            )
        }

        # The light is followed apart from the other steps
        self.assertEqual(met - cases, {'trace'})

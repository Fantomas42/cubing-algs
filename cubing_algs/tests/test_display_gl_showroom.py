"""
Tests for the showroom, the window every look is a key away in.

The window is opened for real and never shown, as in the tests of the
host. What the terminal is told is run, both the Python and the command
line, and compared with what the window holds.
"""
import io
import shlex
import unittest
from collections import Counter
from contextlib import chdir
from contextlib import redirect_stdout
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from typing import Any
from typing import cast
from unittest import mock

from cubing_algs.cli import main
from cubing_algs.display.exhibit import COMMAND
from cubing_algs.display.exhibit import Exhibit
from cubing_algs.display.exhibit import axes
from cubing_algs.display.exhibit import chosen
from cubing_algs.display.gl.context import select_glfw_variant
from cubing_algs.display.gl.pipeline import build_program
from cubing_algs.display.gl.showroom import ShowroomHost
from cubing_algs.display.gl.showroom import showroom_help
from cubing_algs.display.options import DIRECTOR
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SHAPES
from cubing_algs.display.options import Material
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.tests.gpu import Ledger
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.test_display_gl_host import hidden_window
from cubing_algs.tests.test_display_gl_host import requires_window
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.options import PictureOptions

# What is registered for the time of a test, on every axis at once.
GOLD = {'gold': Material('gold', metalness=1.0)}

# Seconds after which a cube is closed again, and every move landed.
SETTLED = 10.0


def code_of(told: str) -> tuple[str, str]:
    """
    Read the code the terminal was given last.

    Args:
        told: What was written.

    Returns:
        The Python, and the command line.

    """
    last = told.rpartition('\n--- ')[2]
    python, _, command = last.partition('\n')[2].strip().rpartition('\n')

    return python, command


@requires_window
class ShowroomTestCase(unittest.TestCase):
    """A showroom whose window is opened, and hidden."""

    def setUp(self) -> None:
        """Open the window of a showroom, and listen to the terminal."""
        select_glfw_variant()
        self.enterContext(mock.patch(
            'cubing_algs.display.gl.host.create_window', hidden_window,
        ))
        self.enterContext(
            mock.patch('glfw.get_key_name', return_value=None),
        )
        self.terminal = self.enterContext(redirect_stdout(io.StringIO()))
        self.host = self.open()

    def open(self, algorithm: str = 'R U', size: int = 3) -> ShowroomHost:
        """
        Open the window of a showroom.

        Args:
            algorithm: What is played in it.
            size: Size of its cube.

        Returns:
            The host.

        """
        host = ShowroomHost.of(algorithm, size)
        host.viewer.window_size = (96, 96)
        host.open()
        self.addCleanup(host.close)

        return host

    def press(self, *names: str, shift: bool = False) -> None:
        """
        Press some keys, one frame being drawn after each.

        Args:
            names: The keys, as glfw names them.
            shift: Whether Shift is held down.

        """
        import glfw  # ruff: ignore[import-outside-top-level]

        for name in names:
            self.host.on_key(
                None, getattr(glfw, f'KEY_{ name }'), 0, glfw.PRESS,
                glfw.MOD_SHIFT if shift else 0,
            )
            self.host.tick()

    def rest(self) -> None:
        """Let every move land."""
        viewer = self.host.viewer

        while viewer.pending or not viewer.animation.finished:
            viewer.advance(1.0)


class TestWalking(ShowroomTestCase):
    """Tests for the keys changing what is drawn."""

    def test_every_value_is_reached_both_ways(self) -> None:
        """Test that a digit goes round its axis, and Shift back."""
        for number, (name, values) in enumerate(axes().items(), start=1):
            for shift in (False, True):
                seen = []

                for _ in values:
                    self.press(str(number), shift=shift)
                    seen.append(self.host.picked[name])

                expected = [*values[1:], values[0]]

                with self.subTest(option=name, shift=shift):
                    self.assertEqual(
                        seen, [*reversed(values)] if shift else expected,
                    )
                    self.assertEqual(chosen(self.host.picked), {})

    def test_the_arrows_reach_every_axis(self) -> None:
        """Test that an axis without a digit is reached all the same."""
        for name, values in axes().items():
            with self.subTest(option=name):
                self.assertEqual(self.host.axis, name)
                self.press('RIGHT', 'RIGHT', 'LEFT')
                self.assertEqual(self.host.picked[name], values[1])

            self.press('DOWN')

        self.assertEqual(self.host.axis, 'material')
        self.press('UP')
        self.assertEqual(self.host.axis, 'camera')

    def test_what_is_picked_is_drawn(self) -> None:
        """Test that the picture follows, from the same place."""
        viewer = self.host.viewer
        viewer.drag(30.0, 10.0)
        placed = viewer.camera.position

        self.press('1', '2')

        self.assertIs(viewer.presentation.material, MATERIALS['stickers'])
        self.assertIs(viewer.presentation.shape, SHAPES['balls'])
        self.assertIs(
            viewer.require_stage().renderer.geometry, viewer.geometry,
        )
        self.assertEqual(viewer.camera.position, placed)

    def test_a_registered_value_is_on_its_axis(self) -> None:
        """Test that a value added to a registry is met in the window."""
        with mock.patch.dict(MATERIALS, GOLD):
            self.press('1', shift=True)

            self.assertEqual(
                self.host.viewer.presentation.material, GOLD['gold'],
            )
            self.assertIn("material='gold'", self.terminal.getvalue())
            self.assertIn('gold', showroom_help())

    def test_an_open_cube(self) -> None:
        """Test that apart opens the cube, and that TAB is left alone."""
        self.press('2', shift=True)
        self.assertTrue(self.host.viewer.exploded)

        self.press('TAB', '1')
        self.assertFalse(self.host.viewer.exploded)

        self.press('TAB', '2')
        self.assertFalse(self.host.viewer.exploded)

    def test_lots(self) -> None:
        """Test that a combination is drawn at random, defaults included."""
        # ruff: ignore[suspicious-non-cryptographic-random-usage]
        self.host.rng = Random(1)
        combinations = []

        for _ in range(4):
            self.press('N')
            combinations.append(chosen(self.host.picked))

        self.assertEqual(len({str(kept) for kept in combinations}), 4)
        self.assertTrue(all(
            0 < len(kept) < len(axes()) for kept in combinations
        ))

    def test_back_to_the_start(self) -> None:
        """Test that Home undoes everything, the camera included."""
        start = self.host.viewer.camera.position

        self.press('1', '2', '9')
        self.host.viewer.drag(50.0, 0.0)
        self.assertEqual(self.host.viewer.playback.camera, DIRECTOR)
        self.press('HOME')

        self.assertEqual(chosen(self.host.picked), {})
        self.assertEqual(self.host.viewer.camera.position, start)

    def test_the_other_keys_are_the_ones_of_any_window(self) -> None:
        """Test that a face still turns, and that F12 writes the image."""
        import glfw  # ruff: ignore[import-outside-top-level]

        self.rest()
        self.press('L')
        self.host.on_key(None, glfw.KEY_1, 0, glfw.REPEAT, 0)
        self.rest()

        self.assertEqual(self.host.viewer.cube.history, ['R', 'U', 'L'])
        self.assertEqual(chosen(self.host.picked), {})

        with TemporaryDirectory() as directory, mock.patch(
                'cubing_algs.display.gl.viewer.screenshot_path',
                return_value=Path(directory) / 'seen.png',
        ):
            self.press('F12')
            self.assertTrue((Path(directory) / 'seen.png').exists())

        self.press('F1')
        self.assertTrue(
            self.terminal.getvalue().endswith(f'{ showroom_help() }\n'),
        )


class TestMoving(ShowroomTestCase):
    """Tests for the algorithm, and for the cube it leaves."""

    def test_the_algorithm_is_played(self) -> None:
        """Test that it is when the window opens, and on Enter."""
        for _ in range(2):
            self.assertTrue(self.host.exhibit().played)
            self.rest()
            self.assertEqual(self.host.viewer.cube.history, ['R', 'U'])
            self.assertFalse(self.host.exhibit().played)
            self.press('ENTER')

    def test_another_look_keeps_the_cube(self) -> None:
        """Test that what was under way is finished, and nothing lost."""
        self.host.tick()
        self.press('1')

        self.assertEqual(self.host.viewer.cube.history, ['R', 'U'])
        self.assertTrue(self.host.viewer.animation.finished)

    def test_another_motion_is_seen_on_a_moving_cube(self) -> None:
        """Test that the algorithm is played again to show it."""
        self.rest()
        self.press('8')

        self.assertFalse(self.host.viewer.animation.finished)

    def test_a_move_the_cube_cannot_play(self) -> None:
        """Test that it is said before any window opens."""
        with self.assertRaisesRegex(InvalidMoveError, '2x2 cannot play M'):
            ShowroomHost.of('M', 2)

        self.assertEqual(ShowroomHost.of('').exhibit().moves, '')


class TestCode(ShowroomTestCase):
    """Tests running what the terminal is told."""

    def looks(self) -> list[tuple[str, Exhibit, VCube]]:
        """
        Go through a few looks, still and moving.

        Returns:
            What the terminal was told of each, what the window showed, and
            its cube.

        """
        host = self.host
        seen = [(host.shortcuts, host.exhibit(), host.viewer.cube.copy())]

        for keys in ('14', 'L5', '8', ('ENTER',), 'N', ('HOME',)):
            self.press(*keys)
            seen.append((
                self.terminal.getvalue(), host.exhibit(),
                host.viewer.cube.copy(),
            ))

        return seen

    def test_both_give_the_picture_of_the_window(self) -> None:
        """Test the Python and the command line against the library."""
        # ruff: ignore[suspicious-non-cryptographic-random-usage]
        self.host.rng = Random(5)
        looks = self.looks()
        # Another context is current from here on
        self.host.close()

        for told, exhibit, cube in looks:
            python, command = code_of(told)

            with (
                    self.subTest(command=command),
                    TemporaryDirectory() as directory, chdir(directory),
                    shared_context(),
            ):
                path = Path('cube.webp' if exhibit.moving else 'cube.png')

                exec(python, {})  # ruff: ignore[exec]
                written = path.read_bytes()
                path.unlink()

                self.assertTrue(command.startswith(f'{ COMMAND } '))
                self.assertEqual(main(shlex.split(command)[3:]), 0)
                self.assertEqual(written, path.read_bytes())

                if not exhibit.moving:
                    options = cast('PictureOptions', exhibit.options)
                    self.assertEqual(written, cube.render(**options))

        self.assertEqual(
            {exhibit.moving for _, exhibit, _ in looks}, {True, False},
        )


class TestResources(ShowroomTestCase):
    """Tests for what a change of look leaves behind."""

    def names(self) -> dict[str, int]:
        """
        Read the next names the driver gives, the lowest ones it has free.

        Returns:
            The one of a buffer, of a texture, of a framebuffer, of a
            program and of a vertex array.

        """
        context = self.host.context
        assert context is not None  # ruff: ignore[assert]

        texture = context.texture((1, 1), 4)
        program = build_program(context, 'copy')
        probes: dict[str, Any] = {
            'buffer': context.buffer(b'none'),
            'texture': texture,
            'framebuffer': context.framebuffer([texture]),
            'program': program,
            'vertex_array': context.vertex_array(program, []),
        }
        names = {kind: probe.glo for kind, probe in probes.items()}

        for probe in reversed(probes.values()):
            probe.release()

        return names

    def go_round(self) -> None:
        """
        Wear every material, shape, scenery, drawing and quality.

        Each one is drawn moving, then twice standing still: a poster only
        builds its passes once the same picture is asked for again. Left to
        the clock, the first round went without them on a fast machine, the
        cube still closing, and a slow one built them in the second.
        """
        for digit, name in enumerate(axes(), start=1):
            if name in {'feel', 'camera'}:
                continue

            for _ in axes()[name]:
                self.press(str(digit))
                self.host.viewer.frame(SETTLED)
                self.host.viewer.frame(0.0)

    def test_nothing_piles_up_on_the_gpu(self) -> None:
        """
        Test that what a look built is given back, or used again.

        What is left is told by what built it.
        """
        context = self.host.viewer.require_stage().context
        ledger = Ledger()
        self.enterContext(ledger.watching(context))

        self.go_round()
        names, before = self.names(), ledger.left()

        self.go_round()
        self.go_round()
        after = ledger.left()

        told = '\n'.join(['', 'Left on the GPU by the last two rounds:', *(
            f'{ count } { kind }, by { origin }'
            for (kind, origin), count in (after - before).items()
        )])

        # By kind alone: a target may be built again from another place
        self.assertEqual(
            Counter(kind for kind, _ in after.elements()),
            Counter(kind for kind, _ in before.elements()),
            told,
        )
        self.assertEqual(self.names(), names, told)
        self.assertEqual(context.error, 'GL_NO_ERROR')

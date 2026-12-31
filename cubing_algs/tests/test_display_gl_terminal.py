"""Tests for the cubes the GPU draws in a terminal, a false one."""
import io
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import time
import unittest
from contextlib import redirect_stdout
from functools import partial
from typing import TYPE_CHECKING
from typing import Any
from unittest import mock

from cubing_algs.display.gl.context import GLContextError
from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.seal import identicon
from cubing_algs.display.gl.terminal import SHOW_CURSOR
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.pseudo_terminal import Page
from cubing_algs.tests.pseudo_terminal import open_terminal
from cubing_algs.tests.pseudo_terminal import pseudo_terminal
from cubing_algs.tests.pseudo_terminal import read_piece
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable


def probe_gpu() -> bool:
    """
    Tell whether this machine can create an OpenGL context.

    Returns:
        True when the GPU tests can run.

    """
    try:
        context = create_standalone_context()
    except GLContextError:  # pragma: no cover
        return False

    context.release()

    return True


requires_gpu = unittest.skipUnless(
    probe_gpu(),
    'no OpenGL context available on this machine',
)


class TestRefusals(unittest.TestCase):
    """Tests for what is refused before anything is drawn."""

    def test_an_option_of_another_output_is_refused(self) -> None:
        """Test that no option is left out without a word."""
        cube, duel = VCube(), Duel(VCube(), 'R L', 'L R')
        wall = Mosaic((('UURRFFDDL',),))

        calls: tuple[tuple[Callable[..., None], dict[str, Any]], ...] = (
            (cube.show_3d, {'speed': 2.0}),
            (partial(cube.play_3d, 'R'), {'lossless': True}),
            (duel.show_3d, {'speed': 2.0}),
            (duel.play_3d, {'dither': True}),
            (wall.show_3d, {'mode': 'oll'}),
        )

        for call, options in calls:
            with (
                    self.subTest(options=options),
                    self.assertRaises(UnknownOptionError),
            ):
                call(**options)

    def test_a_wrong_move_leaves_the_terminal_alone(self) -> None:
        """Test that nothing is written before the moves are right."""
        with pseudo_terminal() as seen, self.assertRaises(InvalidMoveError):
            VCube(size=2).play_3d('5Rw')

        self.assertEqual(seen.written, '')


@requires_gpu
class TestTerminal(unittest.TestCase):
    """Tests for what is left on the screen."""

    @classmethod
    def setUpClass(cls) -> None:
        """Draw on a single context."""
        cls.enterClassContext(shared_context())

    def test_a_cube_takes_the_room_there_is(self) -> None:
        """Test the size of a picture in terminals of several sizes."""
        for (columns, rows), asked, side in (
                ((60, 20), 0, 38), ((20, 40), 0, 20),
                ((60, 20), 12, 12),
        ):
            with self.subTest(columns=columns, rows=rows, asked=asked):
                with pseudo_terminal(columns, rows) as seen:
                    VCube().show_3d(image_size=asked)

                page = Page.read(seen.written)

                self.assertEqual(page.row, side // 2)
                self.assertEqual(
                    {len(line) for line in page.text}, {side},
                )

    def test_the_colors_are_the_ones_of_the_cube(self) -> None:
        """Test the middle of the three faces that are seen."""
        with pseudo_terminal(80, 41) as seen:
            VCube().show_3d()

        page = Page.read(seen.written)
        seen_colors = [
            tuple(map(int, page.lines[row][column].ink.split(';')))
            for row, column in ((11, 40), (26, 24), (26, 56))
        ]
        up, front, right = seen_colors

        self.assertGreater(min(up), 180)
        self.assertGreater(front[1], 2 * front[0])
        self.assertGreater(right[0], 2 * right[1])

    def test_an_animation_ends_on_the_cube_it_leads_to(self) -> None:
        """Test the last image against the one of a still cube."""
        with pseudo_terminal(40, 12) as played:
            parse_moves('R U').play_3d(speed=4.0, hold_end=0.1, hold_start=0.1)

        with pseudo_terminal(40, 12) as shown:
            cube = parse_moves('R U').show_3d(impact_mask=False)

        self.assertEqual(
            Page.read(played.written).lines, Page.read(shown.written).lines,
        )
        self.assertFalse(Page.read(played.written).hidden)
        self.assertEqual(cube.history, ['R', 'U'])

    def test_a_file_is_given_the_last_image(self) -> None:
        """Test that what is redirected holds a single picture."""
        with redirect_stdout(io.StringIO()) as played:
            parse_moves('R U').play_3d(image_size=20)

        with redirect_stdout(io.StringIO()) as shown:
            parse_moves('R U').show_3d(impact_mask=False, image_size=20)

        self.assertEqual(played.getvalue(), shown.getvalue())

    def test_true_images_are_drawn_larger(self) -> None:
        """Test what a terminal showing true images is given."""
        with pseudo_terminal(100, 40, (10, 20), TERM='xterm-kitty') as seen:
            VCube().show_3d()

        self.assertIn('s=512,v=512', seen.written)
        self.assertEqual(Page.read(seen.written).row, 26)

    def test_a_duel_is_told_under_its_cubes(self) -> None:
        """Test the captions, the clocks and the legend."""
        duel = Duel(
            VCube(), 'R L', 'L R', labels=('Mine', 'Theirs'),
        )

        with pseudo_terminal(80, 24) as shown:
            duel.show_3d(overlay='mobility')

        page = Page.read(shown.written)
        told = '\n'.join(page.text)

        self.assertRegex(told, 'Mine +Theirs')
        self.assertRegex(told, r'0 █{12} \d')
        self.assertLess(page.row, 24)

        with pseudo_terminal(80, 24) as played:
            duel.play_3d(speed=8.0, hold_start=0.1, hold_end=0.1)

        self.assertRegex('\n'.join(Page.read(played.written).text), 'Theirs')
        self.assertTrue(played.written.endswith(SHOW_CURSOR))

    def test_a_wall_fills_the_width(self) -> None:
        """Test a wall wider than it is high."""
        with pseudo_terminal(60, 40) as seen:
            Mosaic((('UURRFFDDL', 'BLBLULRFD'),)).show_3d()

        page = Page.read(seen.written)

        self.assertEqual(max(map(len, page.text)), 60)
        self.assertEqual(page.row, 15)

    def test_a_seal_is_shown_and_made(self) -> None:
        """Test that a seal has its own look in a terminal."""
        seal = identicon('cubing-algs')

        with pseudo_terminal(30, 12) as shown:
            seal.show_3d()

        with pseudo_terminal(30, 12) as played:
            seal.play_3d(speed=20.0, hold_start=0.1, hold_end=0.1)

        self.assertTrue(Page.read(shown.written).lines)
        self.assertTrue(played.written.endswith(SHOW_CURSOR))

    def test_ctrl_c_gives_the_terminal_back(self) -> None:
        """Test a true interruption, of a true process."""
        reader, writer = open_terminal()
        self.addCleanup(os.close, reader)
        process = subprocess.Popen(
            [
                sys.executable, '-m', 'cubing_algs', 'animate', 'R U',
                '--terminal', '--loop', '0', '--image-size', '16',
            ],
            stdin=subprocess.DEVNULL, stdout=writer, stderr=subprocess.PIPE,
            env={**os.environ, 'TERM': 'xterm-256color'},
        )
        os.close(writer)
        self.addCleanup(process.kill)
        written = b''
        stopped = False
        end = time.monotonic() + 30.0

        while time.monotonic() < end:
            piece = read_piece(reader)

            if not piece:
                break

            written += piece

            if not stopped and written.count(b'\x1b[8A') > 3:
                process.send_signal(signal.SIGINT)
                stopped = True

        _, complaint = process.communicate(timeout=30)

        self.assertEqual((process.returncode, complaint), (130, b''))
        self.assertTrue(written.decode().endswith(SHOW_CURSOR))


class TestDuelOptions(unittest.TestCase):
    """Tests for the hands a duel is lent, without any of them."""

    def test_a_break_gives_the_terminal_back(self) -> None:
        """Test that what breaks while drawing leaves the cursor there."""
        with (
                pseudo_terminal() as seen,
                mock.patch(
                    'cubing_algs.display.gl.terminal.film_studio',
                ) as studio,
                self.assertRaises(RuntimeError),
        ):
            studio.return_value.__enter__.return_value.side_effect = (
                RuntimeError
            )
            studio.return_value.__exit__.return_value = False
            VCube().play_3d('R')

        self.assertTrue(seen.written.endswith(SHOW_CURSOR))

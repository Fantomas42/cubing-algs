"""Tests for pictures shown where the text goes, whoever draws them."""
import base64
import io
import os
import unittest
import zlib
from unittest import mock

from cubing_algs.display.gl import terminal
from cubing_algs.display.gl.duel import Artist
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.duel_terminal import Billboard
from cubing_algs.display.gl.duel_terminal import write_sides
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.terminal import HIDE_CURSOR
from cubing_algs.display.gl.terminal import SHOW_CURSOR
from cubing_algs.display.gl.terminal import USUAL_CELL
from cubing_algs.display.gl.terminal import Screen
from cubing_algs.display.gl.terminal import Shown
from cubing_algs.display.gl.terminal import cell_size
from cubing_algs.display.gl.terminal import shows_images
from cubing_algs.display.gl.terminal import terminal_playback
from cubing_algs.display.gl.terminal import write_blocks
from cubing_algs.tests.pseudo_terminal import Letter
from cubing_algs.tests.pseudo_terminal import Page
from cubing_algs.tests.pseudo_terminal import pseudo_terminal
from cubing_algs.vcube import VCube

RED = (255, 0, 0, 255)
BLUE = (0, 0, 255, 255)
CLEAR = (9, 9, 9, 0)


def plain(color: tuple[int, ...], width: int = 4, height: int = 4) -> Shown:
    """
    Make a picture of one color.

    Returns:
        The picture.

    """
    return Shown(bytes(color) * width * height, (width, height))


class TestBlocks(unittest.TestCase):
    """Tests for a picture drawn with characters."""

    def test_a_character_holds_two_pixels(self) -> None:
        """Test every way a character is seen through."""
        # Bottom row first
        rows = [BLUE, BLUE, CLEAR, CLEAR], [RED, CLEAR, RED, CLEAR]
        pixels = b''.join(bytes(color) for row in rows for color in row)
        line, = write_blocks(pixels, (4, 2))

        page = Page.read(line + '.\n')

        self.assertEqual(list(page.lines[0].values()), [
            Letter('▀', '255;0;0', '0;0;255'),
            Letter('▄', '0;0;255'),
            Letter('▀', '255;0;0'),
            Letter(' '),
            # What comes next is as the terminal had it
            Letter('.'),
        ])

    def test_a_color_is_told_once(self) -> None:
        """Test that a line of one color is not a line of sequences."""
        line, = write_blocks(plain(RED, 50, 2).pixels, (50, 2))

        self.assertEqual(line.count('\x1b'), 2)

    def test_an_odd_height_is_filled(self) -> None:
        """Test that the last row stands on the terminal itself."""
        lines = write_blocks(plain(RED, 1, 3).pixels, (1, 3))

        self.assertEqual(len(lines), 2)
        self.assertEqual(
            Page.read(lines[1]).lines[0][0], Letter('▀', '255;0;0'),
        )


class TestPseudoTerminal(unittest.TestCase):
    """Tests for the false terminal the other tests write to."""

    def test_an_empty_piece_is_the_end(self) -> None:
        """Test a closed terminal read as macOS does, without an error."""
        with (
                mock.patch(
                    'os.read', side_effect=[b'seen', b'', OSError],
                ) as read,
                pseudo_terminal() as seen,
        ):
            pass

        self.assertEqual(read.call_count, 2)
        self.assertEqual(seen.written, 'seen')

    def test_a_machine_without_one_skips_the_test(self) -> None:
        """Test that Windows, which has none, is no failure."""
        with (
                mock.patch.dict('sys.modules', {'pty': None}),
                self.assertRaises(unittest.SkipTest),
                pseudo_terminal(),
        ):
            pass


class TestScreen(unittest.TestCase):
    """Tests for what is known of where a picture is going."""

    def test_the_images_are_announced(self) -> None:
        """Test which terminals are given true images."""
        for environment, expected in (
                ({'TERM': 'xterm-kitty'}, True),
                ({'TERM': 'xterm-ghostty'}, True),
                ({'TERM': 'xterm-256color', 'TERM_PROGRAM': 'WezTerm'}, True),
                ({'TERM': 'xterm-256color', 'TERM_PROGRAM': 'ghostty'}, True),
                ({'TERM': 'xterm-256color'}, False),
                # A program run from a Kitty inherits this from it
                ({'TERM': 'screen', 'KITTY_WINDOW_ID': '1'}, False),
                ({}, False),
        ):
            with self.subTest(environment=environment):
                self.assertEqual(shows_images(environment), expected)

    def test_a_terminal_is_measured(self) -> None:
        """Test that its size and the one of a character are read."""
        with pseudo_terminal(50, 20, (9, 18), TERM='xterm-kitty'):
            screen = Screen.of()

        self.assertEqual((screen.columns, screen.rows), (50, 20))
        self.assertEqual(screen.cell, (9, 18))
        self.assertTrue(screen.live)
        self.assertTrue(screen.images)

    def test_what_a_terminal_does_not_tell_is_usual(self) -> None:
        """Test that a terminal knowing nothing of itself is used."""
        with pseudo_terminal(0, 0, TERM='xterm-kitty'):
            screen = Screen.of()

        self.assertEqual((screen.columns, screen.rows), (80, 24))
        self.assertEqual(screen.cell, USUAL_CELL)

    def test_a_machine_without_these_modules(self) -> None:
        """Test that Windows is given the usual character."""
        with mock.patch.dict('sys.modules', {'fcntl': None}):
            self.assertEqual(cell_size(io.StringIO()), USUAL_CELL)

    def test_a_file_is_no_terminal(self) -> None:
        """Test that nobody watches a file, whatever the terminal is."""
        with mock.patch.dict(
                os.environ, {'TERM': 'xterm-kitty', 'COLUMNS': '33'},
        ):
            screen = Screen.of(io.StringIO())

        self.assertFalse(screen.live)
        self.assertFalse(screen.images)
        self.assertEqual(screen.columns, 33)

    def test_a_dumb_terminal_is_a_file(self) -> None:
        """Test that a terminal moving no cursor is asked to move none."""
        with pseudo_terminal(TERM='dumb'):
            self.assertFalse(Screen.of().live)

    def test_a_picture_fits(self) -> None:
        """Test the size a picture is given, asked for or not."""
        stream = io.StringIO()
        live = Screen(stream, 80, 24, live=True)
        file = Screen(stream, 80, 24)
        images = Screen(stream, 80, 24, (10, 20), live=True, images=True)

        for screen, asked, lines, across, expected in (
                (live, 0, 0, 1.0, 46), (live, 20, 0, 1.0, 20),
                (live, 512, 0, 1.0, 46), (live, 0, 3, 1.0, 40),
                (live, 0, 0, 2.0, 40), (live, 0, 99, 1.0, 1),
                (file, 0, 0, 1.0, 80), (file, 512, 0, 1.0, 80),
                (images, 0, 0, 1.0, 460), (images, 100, 0, 1.0, 100),
        ):
            with self.subTest(screen=screen, asked=asked, lines=lines):
                self.assertEqual(
                    screen.fit(across, asked=asked, lines=lines), expected,
                )

        large = Screen(stream, 400, 200, (10, 20), live=True, images=True)

        self.assertEqual(large.fit(), 512)
        self.assertEqual(large.fit(asked=900), 900)


class Clock:
    """A clock going forward when something sleeps or draws."""

    def __init__(self) -> None:
        """Start at some time."""
        self.now = 100.0

    def perf_counter(self) -> float:
        """
        Tell the time.

        Returns:
            It, in seconds.

        """
        return self.now

    def sleep(self, seconds: float) -> None:
        """Let some time pass."""
        self.now += seconds


class TestPlay(unittest.TestCase):
    """Tests for an animation played in place."""

    def setUp(self) -> None:
        """Hold the clock."""
        self.clock = Clock()
        self.enterContext(mock.patch.object(terminal, 'time', self.clock))
        self.playback = Playback(
            frame_rate=10.0, hold_start=0.0, hold_end=0.0, loop=1,
        )
        self.drawn: list[str] = []
        self.cost = 0.0

    def draw(self, image: str) -> Shown:
        """
        Draw an image, which takes some time.

        Returns:
            It, a color standing for each one.

        """
        self.drawn.append(image)
        self.clock.sleep(self.cost)

        return plain((ord(image), 0, 0, 255))._replace(lines=(image,))

    def play(self, film: str, term: str = 'xterm-256color') -> str:
        """
        Play some images in a terminal, a letter being one.

        Returns:
            What was written.

        """
        with pseudo_terminal(TERM=term) as seen:
            # The very same object is the very same image
            Screen.of().play(list(film), len(film), self.draw, self.playback)

        return seen.written

    def test_it_stays_in_place(self) -> None:
        """Test that the last image is alone on the screen."""
        written = self.play('abc')
        page = Page.read(written)

        self.assertEqual(self.drawn, ['a', 'b', 'c'])
        self.assertEqual(page.text, ['▀▀▀▀', '▀▀▀▀', 'c'])
        self.assertEqual(page.lines[0][0].ink, f'{ ord("c") };0;0')
        self.assertFalse(page.hidden)
        self.assertEqual(written.count(HIDE_CURSOR), 1)
        self.assertAlmostEqual(self.clock.now, 100.3)

    def test_what_did_not_change_is_not_drawn_again(self) -> None:
        """Test that a layer at rest costs nothing."""
        self.play('aabba')

        self.assertEqual(self.drawn, ['a', 'b', 'a'])
        self.assertAlmostEqual(self.clock.now, 100.5)

    def test_it_keeps_its_pace(self) -> None:
        """Test that late images are skipped, but for the last one."""
        self.cost = 0.25
        self.play('abcdefgh')

        self.assertEqual(self.drawn[0], 'a')
        self.assertEqual(self.drawn[-1], 'h')
        self.assertLess(len(self.drawn), 6)
        # Drawing the first one is not a part of it. One may be drawn past
        # its time, and then the last one is
        self.assertLess(self.clock.now, 100.0 + 0.8 + 3 * 0.25)

    def test_it_plays_again(self) -> None:
        """Test that it loops as many times as it is told to."""
        self.playback = Playback(
            frame_rate=10.0, hold_start=0.0, hold_end=0.0, loop=3,
        )
        self.play('ab')

        self.assertEqual(self.drawn, list('ababab'))

    def test_the_cursor_is_given_back(self) -> None:
        """Test what is left when it is stopped, or when it breaks."""
        self.playback = Playback(
            frame_rate=10.0, hold_start=0.0, hold_end=0.0, loop=0,
        )

        for error in (KeyboardInterrupt, RuntimeError):
            # For ever, until something happens
            stopped = mock.Mock(side_effect=[None, None, None, error])

            with self.subTest(error=error):
                with (
                        pseudo_terminal() as seen,
                        self.assertRaises(error),
                        mock.patch.object(self.clock, 'sleep', stopped),
                ):
                    Screen.of().play(
                        ['a', 'b'], 2, lambda _image: plain(RED),
                        self.playback,
                    )

                self.assertTrue(seen.written.endswith(SHOW_CURSOR))
                page = Page.read(seen.written)
                self.assertFalse(page.hidden)
                # Whatever is written next comes under the picture
                self.assertEqual((page.row, page.column), (2, 0))
                self.assertEqual((page.ink, page.paper), ('', ''))

    def test_a_file_holds_the_last_image(self) -> None:
        """Test that nothing moves in what is redirected."""
        stream = io.StringIO()
        Screen(stream, 80, 24).play(
            iter('abc'), 3, self.draw, self.playback,
        )

        self.assertEqual(self.drawn, ['c'])
        self.assertNotIn('\x1b[?', stream.getvalue())
        self.assertNotRegex(stream.getvalue(), r'\x1b\[\d*[ABK]')
        self.assertEqual(self.clock.now, 100.0)

    def test_true_images_take_the_place_of_one_another(self) -> None:
        """Test what a terminal showing true images is sent."""
        written = self.play('abc', 'xterm-kitty')
        page = Page.read(written)

        self.assertEqual(len(page.images), 1)
        data, = page.images.values()
        self.assertEqual(
            zlib.decompress(base64.b64decode(data)),
            plain((ord('c'), 0, 0, 255)).pixels,
        )
        self.assertEqual(page.text[-1], 'c')
        # The new one is there before the old one goes
        self.assertLess(
            written.index('i=', written.index('a=T', 40)),
            written.index('a=d'),
        )

    def test_a_large_image_is_cut(self) -> None:
        """Test that no piece is longer than what a terminal takes."""
        noise = b''.join(
            zlib.crc32(bytes([place % 256, place // 256])).to_bytes(4, 'big')
            for place in range(64 * 64)
        )

        with pseudo_terminal(TERM='xterm-kitty') as seen:
            Screen.of().put(Shown(noise, (64, 64)))

        pieces = seen.written.split('\x1b_G')[1:]

        self.assertGreater(len(pieces), 3)
        self.assertTrue(all(
            len(piece.split(';')[1].split('\x1b')[0]) <= 4096
            for piece in pieces
        ))
        self.assertTrue(all('m=1;' in piece for piece in pieces[:-1]))
        self.assertIn('m=0;', pieces[-1])

        data, = Page.read(seen.written).images.values()
        rows = zlib.decompress(base64.b64decode(data))
        # From the top, where a picture of the library starts at the bottom
        self.assertEqual(rows[:256], noise[-256:])

    def test_images_never_share_a_number(self) -> None:
        """Test that two pictures shown in a row both stay."""
        with pseudo_terminal(TERM='xterm-kitty') as seen:
            for color in (RED, BLUE):
                Screen.of().put(plain(color))

        self.assertEqual(len(Page.read(seen.written).images), 2)


class TestPlayback(unittest.TestCase):
    """Tests for how many times a terminal plays an animation."""

    def test_it_plays_once_unless_told(self) -> None:
        """Test that a terminal is not held for ever by default."""
        self.assertEqual(terminal_playback({}).loop, 1)
        self.assertEqual(terminal_playback({'loop': 0}).loop, 0)
        self.assertEqual(terminal_playback({'loop': 3, 'speed': 2}).speed, 2)


class TestDuelText(unittest.TestCase):
    """Tests for what is written under a duel."""

    def test_a_terminal_too_narrow_still_shows_a_duel(self) -> None:
        """Test that the room of the text and of the pictures settles."""
        sides = Duel(VCube(), 'R M', 'M R').contenders()

        for columns, rows in ((80, 24), (20, 24), (3, 5), (200, 60)):
            with self.subTest(columns=columns, rows=rows):
                screen = Screen(io.StringIO(), columns, rows, live=True)
                drawn = Billboard(
                    screen, Artist.of(64, sides, (None, None)), 0,
                )

                self.assertLessEqual(2 * drawn.side, columns + 1)
                self.assertEqual(
                    drawn.artist.board.size, (
                        drawn.artist.board.size[0], drawn.side,
                    ),
                )

    def test_a_clock_does_not_move_the_picture(self) -> None:
        """Test that as many lines are written whatever the time."""
        sides = Duel(
            VCube(), "R U R' U'" * 6, 'M', check=False,
        ).contenders()
        heights = {
            len(write_sides(sides, (clock, clock), 18))
            for clock in (0.0, 1.0, 9.0)
        }

        self.assertEqual(len(heights), 1)

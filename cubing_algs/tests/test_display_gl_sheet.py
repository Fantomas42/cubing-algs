"""Tests for the pictures and the captions put together."""
import unittest

from cubing_algs.display.gl.overlay import legend
from cubing_algs.display.gl.sheet import CLEAR
from cubing_algs.display.gl.sheet import DARK_INK
from cubing_algs.display.gl.sheet import LIGHT_INK
from cubing_algs.display.gl.sheet import Band
from cubing_algs.display.gl.sheet import Paper
from cubing_algs.display.gl.sheet import Sheet
from cubing_algs.display.gl.sheet import band_height
from cubing_algs.display.gl.sheet import caption_size
from cubing_algs.display.gl.sheet import number_text
from cubing_algs.display.gl.sheet import write_band
from cubing_algs.display.options import OVERLAYS

RED = b'\xff\x00\x00\xff'
BLUE = b'\x00\x00\xff\xff'
WHITE = b'\xff\xff\xff\xff'
BLACK = b'\x00\x00\x00\xff'

T_PERM = "R U R' U' R' F R2 U' R' U' R U R' F'"


def colors_of(sheet: Sheet) -> set[bytes]:
    """
    List the colors of a sheet.

    Args:
        sheet: The sheet.

    Returns:
        Each one that is there, four channels.

    """
    return {
        bytes(sheet.pixels[start:start + 4])
        for start in range(0, len(sheet.pixels), 4)
    }


class TestSheet(unittest.TestCase):
    """Tests for what is laid on a sheet, and where."""

    def test_a_sheet_starts_clear(self) -> None:
        """Test that nothing is there until something is laid."""
        self.assertEqual(Sheet(2, 3).pixels, CLEAR * 6)
        self.assertEqual(Sheet(2, 3).size, (2, 3))

    def test_the_top_row_is_the_last_one(self) -> None:
        """Test that a sheet is written as OpenGL reads an image."""
        sheet = Sheet(2, 2)
        sheet.fill((1, 0, 1, 1), RED)

        self.assertEqual(sheet.pixels, CLEAR * 3 + RED)

    def test_a_picture_keeps_its_way_up(self) -> None:
        """Test that what is laid is what it was, where it is asked."""
        sheet = Sheet(3, 3)
        sheet.lay(RED * 2 + BLUE * 2, (2, 2), 1, 0)

        self.assertEqual(
            sheet.pixels,
            CLEAR * 3 + CLEAR + RED * 2 + CLEAR + BLUE * 2,
        )

    def test_a_text_past_the_border_is_left_out(self) -> None:
        """Test that a letter cut by a side does not come back by another."""
        for left, top in ((-3, 0), (6, 0), (0, -4), (0, 5), (-20, -20)):
            with self.subTest(left=left, top=top):
                whole = Sheet(60, 60)
                whole.write(
                    'U', 20 + left, 20 + top, 12, Paper(WHITE, busy=False),
                )
                sheet = Sheet(12, 12)
                sheet.write('U', left, top, 12, Paper(WHITE, busy=False))

                for row in range(12):
                    self.assertEqual(
                        sheet.pixels[sheet.place(0, row):][:12 * 4],
                        whole.pixels[whole.place(20, 20 + row):][:12 * 4],
                    )

    def test_a_clear_paper_has_its_letters_outlined(self) -> None:
        """Test that a caption is read whatever the sheet is laid on."""
        sheet = Sheet(40, 50)
        sheet.write('R', 5, 5, 36)

        self.assertLessEqual({CLEAR, DARK_INK, LIGHT_INK}, colors_of(sheet))


class TestPaper(unittest.TestCase):
    """Tests for what is written on."""

    def test_the_ink_stands_out(self) -> None:
        """Test that a light paper is written on in dark, and so on."""
        for color, ink in (
                (WHITE, DARK_INK), (BLACK, LIGHT_INK), (CLEAR, DARK_INK),
        ):
            with self.subTest(color=color):
                self.assertEqual(Paper(color).inks[0], ink)
                self.assertNotEqual(Paper(color).inks[1], ink)

    def test_the_paper_is_the_corner_of_the_picture(self) -> None:
        """Test that a background is read from under the picture."""
        size = (32, 32)
        plain = RED * 32 * 4 + BLUE * 32 * 28

        self.assertEqual(Paper.around(plain, size), Paper(RED, busy=False))

    def test_a_picture_without_background_is_clear(self) -> None:
        """Test that nothing is known of what is behind a cube alone."""
        self.assertEqual(Paper.around(CLEAR * 64, (8, 8)), Paper())

    def test_a_shutter_leaves_a_background_opaque(self) -> None:
        """Test that a bit lost in adding moments up changes nothing."""
        self.assertEqual(
            Paper.around(b'\x64\x64\x64\xfe' * 64, (8, 8)),
            Paper(b'\x64\x64\x64\xff', busy=False),
        )

    def test_dots_make_a_busy_paper(self) -> None:
        """Test that a screen of dots is one color, to be outlined on."""
        paper = Paper.around((RED + BLUE) * 512, (32, 32))

        self.assertEqual(paper, Paper(b'\x80\x00\x80\xff', busy=True))
        self.assertFalse(paper.plain.busy)
        self.assertTrue(Paper().plain.busy)


class TestCaptions(unittest.TestCase):
    """Tests for the size of what is written, and for the legends."""

    def test_a_caption_follows_its_picture(self) -> None:
        """Test that letters are readable from a thumbnail to a page."""
        self.assertEqual(
            [caption_size(side) for side in (16, 128, 256, 512, 1024)],
            [12, 12, 20, 39, 79],
        )

    def test_a_bound_is_written_short(self) -> None:
        """Test that a count has no decimals, and an effort some."""
        self.assertEqual(number_text(7), '7')
        self.assertEqual(number_text(7.0), '7')
        self.assertEqual(number_text(0.4), '0.40')

    def test_a_legend_shows_its_ramp(self) -> None:
        """Test that every value of a count is in the legend."""
        for name in ('mobility', 'cycles', 'impact'):
            with self.subTest(overlay=name):
                shown = legend(T_PERM, name)
                sheet = Sheet(256, band_height(3, 12))
                write_band(
                    sheet, Band(0, 0, *sheet.size, 12), ['T perm'], shown,
                    Paper(WHITE, busy=False),
                )

                for value in range(int(shown.high) + 1):
                    self.assertIn(
                        bytes.fromhex(shown.color(value)[1:]) + b'\xff',
                        colors_of(sheet),
                    )

    def test_a_measure_is_a_whole_ramp(self) -> None:
        """Test that what is not counted goes through every color."""
        shown = legend(T_PERM, 'ergonomics')
        sheet = Sheet(256, band_height(2, 12))
        sheet.show_legend(shown, (0, 0, 256), 12)

        self.assertGreater(len(colors_of(sheet)), 40)

    def test_a_narrow_legend_holds(self) -> None:
        """Test that a legend stays in the room it is given."""
        for name in [name for name in OVERLAYS if name != 'none']:
            shown = legend(T_PERM, name)

            for width in (8, 30, 64):
                with self.subTest(overlay=name, width=width):
                    sheet = Sheet(width, band_height(2, 12))
                    sheet.show_legend(shown, (0, 0, width), 12)

                    self.assertEqual(
                        len(sheet.pixels), width * sheet.height * 4,
                    )

    def test_a_legend_of_nothing(self) -> None:
        """Test that an algorithm of no move has a legend all the same."""
        shown = legend('', 'mobility')
        sheet = Sheet(128, band_height(2, 12))
        sheet.show_legend(shown, (0, 0, 128), 12)

        self.assertIn(
            bytes.fromhex(shown.color(0)[1:]) + b'\xff', colors_of(sheet),
        )

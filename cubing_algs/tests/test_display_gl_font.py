"""Tests for the letters of the captions."""
import string
import sys
import unittest
from unittest import mock

from cubing_algs.display.gl.font import BASELINE_SHARE
from cubing_algs.display.gl.font import cut_text
from cubing_algs.display.gl.font import draw_text
from cubing_algs.display.gl.font import drawable
from cubing_algs.display.gl.font import line_height
from cubing_algs.display.gl.font import load_font
from cubing_algs.display.gl.font import text_width
from cubing_algs.display.gl.font import wrap_text

INK = b'\x10\x20\x30\xff'
OUTLINE = b'\xf0\xe0\xd0\xff'

SIZES = (12, 18, 39)


class TestFont(unittest.TestCase):
    """Tests for the font, which is the one of Pillow."""

    def setUp(self) -> None:
        """Forget the fonts that were read."""
        load_font.cache_clear()
        self.addCleanup(load_font.cache_clear)

    def test_the_font_is_the_one_of_pillow(self) -> None:
        """Test that no font is held here, nor taken from the machine."""
        self.assertEqual(load_font(18).getname(), ('Aileron', 'Regular'))

    def test_pillow_is_asked_for(self) -> None:
        """Test that a caption without Pillow says what to install."""
        with (
                mock.patch.dict(sys.modules, {'PIL': None}),
                self.assertRaisesRegex(ImportError, 'requires Pillow'),
        ):
            text_width('R', 18)

    def test_an_old_pillow_is_refused(self) -> None:
        """Test that a Pillow from before its font is told to be old."""
        for error in (TypeError, ImportError):
            with (
                    self.subTest(error=error),
                    mock.patch('PIL.ImageFont.load_default', side_effect=error),
                    self.assertRaisesRegex(ImportError, '10.1 or later'),
            ):
                load_font(18)

    def test_the_digits_are_as_wide(self) -> None:
        """Test that a clock does not shake as it runs."""
        for size in SIZES:
            with self.subTest(size=size):
                self.assertEqual(
                    len({text_width(digit, size) for digit in string.digits}),
                    1,
                )

    def test_every_ascii_character_is_drawn(self) -> None:
        """Test that no key of a keyboard gives the box of an unknown one."""
        unknown = bytes(load_font(39).getmask('\u2603'))

        for letter in (*string.printable.split()[0], '\u00b7', '\u2026'):
            with self.subTest(letter=letter):
                self.assertNotEqual(
                    bytes(load_font(39).getmask(letter)), unknown,
                )


class TestDrawable(unittest.TestCase):
    """Tests for the text brought down to the letters there are."""

    def test_an_accent_is_dropped(self) -> None:
        """Test that a name keeps its letters, however it is written."""
        self.assertEqual(drawable('Ren\u00e9e \u0152uf'), 'Renee OEuf')
        self.assertEqual(drawable('Rene\u0301e'), 'Renee')

    def test_a_prime_is_one_however_it_is_typed(self) -> None:
        """Test that a typographic prime is the one of a move."""
        self.assertEqual(drawable("R\u2019 U\u2032 F'"), "R' U' F'")

    def test_a_blank_is_a_space(self) -> None:
        """Test that an end of line does not give a box."""
        self.assertEqual(drawable('a\nb\tc\u00a0d'), 'a b c d')

    def test_a_size_is_written_with_a_letter(self) -> None:
        """Test that a cross the font has not is no box."""
        self.assertEqual(drawable('3\u00d73'), '3x3')


class TestText(unittest.TestCase):
    """Tests for the lines of a caption."""

    def test_the_picture_is_as_large_as_told(self) -> None:
        """Test that a text is measured as it is written."""
        for text in ('', 'R', "R' U2", '2.92 s', '\u2603'):
            for size in SIZES:
                for reach in (0, 2):
                    with self.subTest(text=text, size=size, reach=reach):
                        self.assertEqual(
                            draw_text(text, size, INK, OUTLINE, reach).size,
                            (
                                text_width(text, size) + 2 * reach,
                                line_height(size) + 2 * reach,
                            ),
                        )

    def test_a_line_holds_its_letters(self) -> None:
        """Test that no letter is cut by the line above nor under."""
        for size in SIZES:
            baseline = round(size * BASELINE_SHARE)
            box = load_font(size).getbbox(string.printable[:94], anchor='ls')

            with self.subTest(size=size):
                self.assertGreaterEqual(baseline + box[1], 0)
                self.assertLessEqual(baseline + box[3], line_height(size))

    def test_a_half_tone_is_of_the_ink(self) -> None:
        """Test that the edge of a letter is no mix with black."""
        drawn = draw_text('RUS', 18, INK, OUTLINE).tobytes()
        pixels = {drawn[at:at + 4] for at in range(0, len(drawn), 4)}

        self.assertGreater(len({pixel[3] for pixel in pixels}), 2)

        for pixel in pixels:
            for channel, wanted in zip(pixel[:3], INK, strict=False):
                self.assertAlmostEqual(channel, wanted, delta=1)

    def test_an_outline_is_drawn_around(self) -> None:
        """Test that both inks are there once there is an outline."""
        drawn = draw_text('R', 18, INK, OUTLINE, 2).tobytes()
        pixels = {drawn[at:at + 4] for at in range(0, len(drawn), 4)}

        self.assertLessEqual({INK, OUTLINE}, pixels)

    def test_a_text_is_cut_to_its_room(self) -> None:
        """Test that what is missing is told by an ellipsis."""
        self.assertEqual(cut_text('R U', 100, 12), 'R U')

        cut = cut_text('Jperm by the book', 60, 12)

        self.assertTrue(cut.endswith('\u2026'))
        self.assertTrue(cut.startswith('Jperm'))
        self.assertLessEqual(text_width(cut, 12), 60)
        self.assertEqual(cut_text('Jperm', 1, 12), '\u2026')

    def test_a_text_is_wrapped_between_its_words(self) -> None:
        """Test that no line goes past its room, and no word is lost."""
        text = "R U R' U' R' F R2 U' R' U' R U R' F'"
        lines = wrap_text(text, 60, 12)

        self.assertGreater(len(lines), 2)
        self.assertEqual(' '.join(lines), text)

        for line in lines:
            self.assertLessEqual(text_width(line, 12), 60)

    def test_the_lines_may_be_counted(self) -> None:
        """Test that what is past the last line is told to be missing."""
        lines = wrap_text("R U R' U' R' F R2 U' R' U' R U R' F'", 60, 12, 2)

        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith('\u2026'))
        self.assertEqual(wrap_text('R U', 60, 12, 2), ['R U'])

    def test_a_number_stays_with_its_unit(self) -> None:
        """Test that a no-break space is not where a line ends."""
        self.assertEqual(
            wrap_text('in 2.92\u00a0s', 40, 12), ['in', '2.92\u00a0s'],
        )

    def test_nothing_makes_no_line(self) -> None:
        """Test that an empty name takes no room."""
        self.assertEqual(wrap_text(' ', 60, 12), [])

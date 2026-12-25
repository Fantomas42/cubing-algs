"""Tests for the letters of the captions."""
import string
import unittest

from cubing_algs.display.gl.font import LETTER_HEIGHT
from cubing_algs.display.gl.font import LETTERS
from cubing_algs.display.gl.font import Line
from cubing_algs.display.gl.font import cut_text
from cubing_algs.display.gl.font import draw_letter
from cubing_algs.display.gl.font import draw_text
from cubing_algs.display.gl.font import drawable
from cubing_algs.display.gl.font import text_width
from cubing_algs.display.gl.font import wrap_text


def art(line: Line) -> list[str]:
    """
    Show what is written, for a failure to be read.

    Args:
        line: What is written.

    Returns:
        A string per row, a letter being made of ``#``.

    """
    return [
        f'{ row:0{ line.width }b}'.replace('0', '.').replace('1', '#')
        for row in line.rows
    ]


class TestLetters(unittest.TestCase):
    """Tests for the letters themselves."""

    def test_a_letter_is_the_one_drawn(self) -> None:
        """Test that an R is one, its line left empty under it."""
        self.assertEqual(art(draw_letter('R', 1)), [
            '####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#',
            '.....',
        ])

    def test_every_ascii_character_is_drawn(self) -> None:
        """Test that no key of a keyboard gives an empty box."""
        for code in range(ord('!'), ord('~') + 1):
            with self.subTest(letter=chr(code)):
                self.assertIn(chr(code), LETTERS)

    def test_no_letter_is_taken_for_another(self) -> None:
        """Test that two letters never look the same, at any scale."""
        for scale in range(1, 9):
            with self.subTest(scale=scale):
                self.assertEqual(
                    len({draw_letter(letter, scale) for letter in LETTERS}),
                    len(LETTERS),
                )

    def test_a_face_keeps_its_corners(self) -> None:
        """Test that a D smoothed is still no O."""
        for scale in (2, 4, 8):
            with self.subTest(scale=scale):
                self.assertTrue(art(draw_letter('D', scale))[0][0] == '#')
                self.assertTrue(art(draw_letter('O', scale))[0][0] == '.')

    def test_a_slope_is_smoothed(self) -> None:
        """Test that a slash twice as large has no notch."""
        slash = art(draw_letter('/', 2))

        self.assertGreater(
            ''.join(slash).count('#'), 4 * ''.join(
                art(draw_letter('/', 1)),
            ).count('#'),
        )

    def test_the_digits_are_as_wide(self) -> None:
        """Test that a clock does not shake as it runs."""
        self.assertEqual(
            {draw_letter(digit, 1).width for digit in string.digits}, {5},
        )

    def test_a_scale_is_a_number_of_pixels(self) -> None:
        """Test that every scale is the size it says."""
        for scale in range(1, 10):
            with self.subTest(scale=scale):
                line = draw_letter('U', scale)

                self.assertEqual(line.width, 5 * scale)
                self.assertEqual(len(line.rows), LETTER_HEIGHT * scale)

    def test_an_unknown_character_is_a_box(self) -> None:
        """Test that a snowman is told apart from nothing."""
        self.assertEqual(draw_letter('\u2603', 2), draw_letter('\u4e00', 2))
        self.assertTrue(any(draw_letter('\u2603', 2).rows))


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


class TestText(unittest.TestCase):
    """Tests for the lines of a caption."""

    def test_the_width_is_the_one_drawn(self) -> None:
        """Test that a text is measured as it is written."""
        for text in ('', 'R', "R' U2", '2.92 s', '\u2603'):
            for scale in (1, 2, 3):
                with self.subTest(text=text, scale=scale):
                    self.assertEqual(
                        text_width(text, scale), draw_text(text, scale).width,
                    )

    def test_the_runs_are_the_dots(self) -> None:
        """Test that what is drawn is every dot, and nothing else."""
        line = draw_text("R'", 1)
        rows = [['.'] * line.width for _ in line.rows]

        for row, start, end in line.runs():
            rows[row][start:end] = '#' * (end - start)

        self.assertEqual([''.join(row) for row in rows], art(line))

    def test_an_outline_surrounds_every_dot(self) -> None:
        """Test that a dot is outlined on its eight sides."""
        self.assertEqual(
            art(Line(1, (1,)).widened(1)), ['###', '###', '###'],
        )
        self.assertEqual(art(Line(1, (1,)).widened(2)), ['#####'] * 5)

    def test_a_text_is_cut_to_its_room(self) -> None:
        """Test that what is missing is told by an ellipsis."""
        self.assertEqual(cut_text('R U', 100, 1), 'R U')

        cut = cut_text('Jperm by the book', 40, 1)

        self.assertTrue(cut.endswith('\u2026'))
        self.assertTrue(cut.startswith('Jperm'))
        self.assertLessEqual(text_width(cut, 1), 40)
        self.assertEqual(cut_text('Jperm', 1, 1), '\u2026')

    def test_a_text_is_wrapped_between_its_words(self) -> None:
        """Test that no line goes past its room, and no word is lost."""
        text = "R U R' U' R' F R2 U' R' U' R U R' F'"
        lines = wrap_text(text, 60, 1)

        self.assertGreater(len(lines), 2)
        self.assertEqual(' '.join(lines), text)

        for line in lines:
            self.assertLessEqual(text_width(line, 1), 60)

    def test_the_lines_may_be_counted(self) -> None:
        """Test that what is past the last line is told to be missing."""
        lines = wrap_text("R U R' U' R' F R2 U' R' U' R U R' F'", 60, 1, 2)

        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith('\u2026'))
        self.assertEqual(wrap_text('R U', 60, 1, 2), ['R U'])

    def test_a_number_stays_with_its_unit(self) -> None:
        """Test that a no-break space is not where a line ends."""
        self.assertEqual(
            wrap_text('in 2.92\u00a0s', 35, 1), ['in', '2.92\u00a0s'],
        )

    def test_nothing_makes_no_line(self) -> None:
        """Test that an empty name takes no room."""
        self.assertEqual(wrap_text(' ', 60, 1), [])

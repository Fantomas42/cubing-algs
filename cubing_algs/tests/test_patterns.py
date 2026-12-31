"""Tests for cube pattern recognition and generation."""
import unittest

from cubing_algs.exceptions import InvalidPatternNameError
from cubing_algs.move import Move
from cubing_algs.patterns import ALPHABET
from cubing_algs.patterns import PATTERNS
from cubing_algs.patterns import get_letter
from cubing_algs.patterns import get_pattern
from cubing_algs.patterns import list_letters
from cubing_algs.patterns import list_patterns
from cubing_algs.vcube import VCube

# The front of each letter, 'X' being its green stickers, '.' the red ones
LETTER_DRAWINGS: dict[str, str] = {
    'A': '.X. XXX X.X',
    'B': 'XX. XXX XXX',
    'C': 'XXX X.. XXX',
    'D': 'XX. X.X XX.',
    'E': 'XXX XX. XXX',
    'F': 'XXX XX. X..',
    'G': 'XX. X.X XXX',
    'H': 'X.X XXX X.X',
    'I': 'XXX .X. XXX',
    'J': 'XXX ..X XX.',
    'K': 'X.X XX. X.X',
    'L': 'X.. X.. XXX',
    'M': 'XX. .XX ..X',
    'N': 'XXX X.X X.X',
    'O': 'XXX X.X XXX',
    'P': 'XXX XXX X..',
    'Q': 'XX. XX. .XX',
    'R': 'XX. XXX X.X',
    'S': '.XX .X. XX.',
    'T': 'XXX .X. .X.',
    'U': 'X.X X.X XXX',
    'V': 'X.X X.X .X.',
    'W': 'X.. XX. .XX',
    'X': 'X.X .X. X.X',
    'Y': 'X.X .X. .X.',
    'Z': 'XX. .X. .XX',
}


class PatternsTestCase(unittest.TestCase):
    """Tests for cube pattern recognition and generation."""

    def test_patterns_size(self) -> None:
        """Test patterns size."""
        self.assertEqual(
            len(PATTERNS.keys()),
            68,
        )

    def test_get_pattern(self) -> None:
        """Test get pattern."""
        pattern = get_pattern('DontCrossLine')

        self.assertEqual(
            len(pattern), 6,
        )

        for m in pattern:
            self.assertTrue(isinstance(m, Move))

    def test_get_pattern_inexistant(self) -> None:
        """Test get pattern inexistant."""
        with self.assertRaises(InvalidPatternNameError):
            get_pattern('El Matadore')

    def test_list_patterns(self) -> None:
        """Test list patterns returns all pattern names."""
        names = list_patterns()

        self.assertEqual(len(names), 68)
        self.assertIn('DontCrossLine', names)
        self.assertIn('Superflip', names)


class LetterTestCase(unittest.TestCase):
    """Tests for cube letter and generation."""

    def test_alphabet_size(self) -> None:
        """Test patterns size."""
        self.assertEqual(
            len(ALPHABET.keys()),
            26,
        )

    def test_get_letter(self) -> None:
        """Test get letter."""
        pattern = get_letter('A')

        self.assertEqual(
            len(pattern), 9,
        )

        for m in pattern:
            self.assertTrue(isinstance(m, Move))

    def test_get_letter_inexistant(self) -> None:
        """Test get letter inexistant."""
        with self.assertRaises(InvalidPatternNameError):
            get_letter('5')

    def test_list_letters(self) -> None:
        """Test list letters returns all letter names."""
        names = list_letters()

        self.assertEqual(len(names), 26)
        self.assertIn('A', names)
        self.assertIn('Z', names)

    def test_letters_drawing(self) -> None:
        """Test each letter is drawn in green on red, under a plain top."""
        self.assertEqual(list(ALPHABET), list(LETTER_DRAWINGS))

        for letter, drawing in LETTER_DRAWINGS.items():
            with self.subTest(letter=letter):
                cube = VCube()
                cube.rotate(get_letter(letter))

                front = drawing.replace(' ', '')
                front = front.replace('X', 'F').replace('.', 'R')
                top = 'D' if letter == 'S' else 'U'

                self.assertEqual(cube.state[18:27], front)
                self.assertEqual(cube.state[:9], top * 9)

    def test_letters_are_distinct(self) -> None:
        """Test no two letters show the same front."""
        fronts = set()
        for letter in ALPHABET:
            cube = VCube()
            cube.rotate(get_letter(letter))
            fronts.add(cube.state[18:27])

        self.assertEqual(len(fronts), len(ALPHABET))

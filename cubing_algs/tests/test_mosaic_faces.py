"""
Tests for the moves showing any face on the front of a cube.

Nothing here draws: these are kept out of the tests of the GL backend,
which are run once more, one after the other, without its extra.
"""
import random
import unittest
from collections.abc import Callable
from itertools import permutations

from cubing_algs.constants import FACE_ORDER
from cubing_algs.display.gl.mosaic import FRONT_FACE
from cubing_algs.display.gl.mosaic import solve_face
from cubing_algs.vcube import VCube

# The faces drawn at random, and how many tests share them.
RANDOM_FACES = 500
SHARES = 10


def shown_by(moves: str) -> str:
    """
    Play moves on a solved cube.

    Returns:
        The nine letters its front then shows.

    """
    cube = VCube()
    cube.rotate(moves)

    return cube.state[FRONT_FACE]


class TestFaces(unittest.TestCase):
    """Tests for the moves of the faces, each one being played."""

    def check(self, face: str) -> None:
        """
        Play the moves of a face.

        Args:
            face: The face.

        """
        moves, _ = solve_face(face)

        with self.subTest(face=face):
            self.assertEqual(shown_by(moves), face)

    def test_plain_faces(self) -> None:
        """Test that a face of one color only turns the cube."""
        for letter in FACE_ORDER:
            self.check(letter * 9)

    def test_checkerboards(self) -> None:
        """Test two colors taking turns, whatever the center."""
        for one, other in permutations(FACE_ORDER, 2):
            self.check((one + other) * 4 + one)

    def test_a_single_other_sticker(self) -> None:
        """Test a face plain but for one sticker, its center included."""
        for one, other in ('UD', 'FR', 'LB'):
            for place in range(9):
                self.check(one * place + other + one * (8 - place))

    def check_share(self, share: int) -> None:
        """
        Play a share of the faces drawn at random.

        Args:
            share: Which one, out of ``SHARES``.

        """
        # ruff: ignore[suspicious-non-cryptographic-random-usage]
        drawn = random.Random(11)
        faces = [
            ''.join(drawn.choices(FACE_ORDER, k=9))
            for _ in range(RANDOM_FACES)
        ]

        for face in faces[share::SHARES]:
            self.check(face)


def random_share(share: int) -> Callable[[TestFaces], None]:
    """
    Write the test of a share of the random faces.

    Returns:
        The test, a method of ``TestFaces``.

    """
    def test(case: TestFaces) -> None:
        """Test that any face is reached."""
        case.check_share(share)

    return test


# Some twenty seconds together, for the workers of a parallel run to share
for number in range(SHARES):
    setattr(TestFaces, f'test_random_faces_{ number }', random_share(number))

"""Tests for the orientation of the cubes without fixed centers."""
import unittest
from itertools import product

from cubing_algs.constants import ORIENTATION_FACE_MOVES
from cubing_algs.solved_state import get_solved_facelets
from cubing_algs.vcube import VCube

# No move turns the whole cube: it stays held in UF
SCRAMBLES = {
    2: "L D' B2 L U' R' D F2 2R' U",
    4: "R Uw2 F' Rw U' 2-3Lw R2 3Uw' F 3Rw",
    6: "3Rw Uw2 F' 5Rw U' 3Fw2 R2 2-5Uw' F Rw",
}


def build_cube(size: int, moves: str) -> VCube:
    """
    Build a cube and play moves on it.

    Returns:
        The cube once the moves are played.

    """
    cube = VCube(size=size)
    cube.rotate(moves)

    return cube


class EvenCubeOrientationTestCase(unittest.TestCase):
    """Tests for the orientation of an even cube."""

    def test_oriented_copy_is_the_cube_rotated(self) -> None:
        """Each of the 24 orientations is the scramble, then rotated."""
        for size, scramble in SCRAMBLES.items():
            cube = build_cube(size, scramble)
            for orientation, moves in ORIENTATION_FACE_MOVES.items():
                with self.subTest(size=size, orientation=orientation):
                    expected = build_cube(size, f'{ scramble } { moves }')
                    copy = cube.oriented_copy(orientation)

                    self.assertEqual(copy.state, expected.state)
                    self.assertEqual(copy.orientation, orientation)
                    self.assertEqual(expected.orientation, orientation)
                    self.assertEqual(copy.oriented_copy('UF').state, cube.state)

    def test_wide_moves_covering_every_layer(self) -> None:
        """A wide move of all the layers is the rotation of its axis."""
        axes = (('R', 'x'), ('L', "x'"), ('U', 'y'), ('D', "y'"), ('F', 'z'),
                ('B', "z'"))
        turns = (('', 1), ('2', 2), ("2'", 2), ("'", 3))
        for size, scramble in SCRAMBLES.items():
            for layer, (face, axis), (modifier, count) in product(
                    ('', '2', '1-2') if size == 2 else
                    (f'{ size }', f'1-{ size }', f'01-0{ size }'),
                    axes, turns,
            ):
                expected = build_cube(
                    size, f'{ scramble } { " ".join([axis] * count) }',
                )
                for base in (f'{ face }w', face.lower()):
                    move = f'{ layer }{ base }{ modifier }'
                    with self.subTest(size=size, move=move):
                        cube = build_cube(size, f'{ scramble } { move }')

                        self.assertEqual(cube.state, expected.state)
                        self.assertEqual(
                            cube.orientation, expected.orientation,
                        )

    def test_moves_leaving_a_layer(self) -> None:
        """A move leaving a layer in place does not turn the cube."""
        for size, moves in (
                (2, ('2R', '1Rw', '1r', '2-2Rw')),
                (4, ('Rw', 'r', '3Rw', '2-4Rw', '4R')),
                (14, ('4Rw', '1-4r', '13Rw', '2-14Rw')),
        ):
            for move in moves:
                with self.subTest(size=size, move=move):
                    cube = build_cube(size, f'U { move }')
                    self.assertEqual(cube.orientation, 'UF')

    def test_bare_state(self) -> None:
        """Solved, a state tells how it is held; scrambled, it is in UF."""
        for size, scramble in SCRAMBLES.items():
            with self.subTest(size=size):
                cube = VCube(build_cube(size, 'z2').state, size=size)
                self.assertEqual(cube.orientation, 'DF')
                self.assertEqual(
                    cube.oriented_copy('UF').state, get_solved_facelets(size),
                )

                cube.rotate(scramble)
                self.assertEqual(cube.orientation, 'DF')

                bare = VCube(cube.state, size=size)
                self.assertEqual(bare.orientation, 'UF')
                self.assertEqual(bare.oriented_copy('UF').state, cube.state)

    def test_cube_solved_by_layer_moves(self) -> None:
        """Two halves turned together leave a solved cube, read as such."""
        cube = build_cube(2, "R L'")
        self.assertEqual(cube.orientation, 'FD')

        oriented = cube.oriented_copy('UF')
        self.assertEqual(oriented.state, get_solved_facelets(2))

        oriented.rotate('R U')
        self.assertEqual(oriented.orientation, 'UF')

    def test_copy_keeps_the_orientation(self) -> None:
        """A copy is held as its source, the history left out or not."""
        for size, scramble in SCRAMBLES.items():
            source = build_cube(size, f"{ scramble } x y'")
            for full in (False, True):
                with self.subTest(size=size, full=full):
                    cube = source.copy(full=full)

                    self.assertEqual(cube.orientation, source.orientation)
                    self.assertEqual(
                        cube.history, source.history if full else [],
                    )

    def test_orientation_agrees_with_the_history(self) -> None:
        """What rotate() and undo() keep is what the history tells."""
        for size, scramble in SCRAMBLES.items():
            cube = VCube(size=size)
            for move in f"{ scramble } x { size }Uw' F z2 R".split():
                with self.subTest(size=size, move=move):
                    cube.rotate(f'{ move } y F')
                    cube.undo(2)
                    replayed = VCube(
                        cube.state, size=size, history=cube.history,
                    )

                    self.assertEqual(cube.orientation, replayed.orientation)

    def test_rotate_without_history(self) -> None:
        """A rotation left out of the history still turns the cube."""
        for size, scramble in SCRAMBLES.items():
            with self.subTest(size=size):
                cube = build_cube(size, scramble)
                cube.rotate('z2', history=False)

                self.assertEqual(cube.orientation, 'DF')


class BrokenCentersTestCase(unittest.TestCase):
    """Tests for an odd cube whose centers are not those of a cube."""

    def test_copy_is_not_oriented(self) -> None:
        """A missing center, or two opposed ones, leave the copy as is."""
        solved = VCube().state
        for old, new in (('UF', 'RF'), ('FD', 'DF')):
            with self.subTest(old=old, new=new):
                state = solved.translate(str.maketrans(old, new))
                cube = VCube(state, check=False)

                self.assertEqual(cube.oriented_copy('UF').state, state)

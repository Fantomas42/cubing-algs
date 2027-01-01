"""Tests for an algorithm drawn move after move."""
import struct
import sys
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.filmstrip import STEADY
from cubing_algs.display.gl.filmstrip import Grid
from cubing_algs.display.gl.filmstrip import draw_strip
from cubing_algs.display.gl.filmstrip import halfway
from cubing_algs.display.gl.font import load_font
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.trails import trace
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.test_display_gl_api import requires_gpu
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.tests.rendering_matrix import Options

SMALL = 48

# The same moves, with and without what a still picture does not show.
MOVES = 'R U'
PAUSED = 'R@0 . U@900'


def png_size(data: bytes) -> tuple[int, int]:
    """
    Read the size of a PNG image.

    Args:
        data: The bytes of the image.

    Returns:
        Its width and height, in pixels.

    """
    width, height = struct.unpack('>II', data[16:24])

    return width, height


class TestHalfway(unittest.TestCase):
    """Tests for what each drawing shows."""

    def test_every_move_is_named_and_turned(self) -> None:
        """Test that a drawing is the cube on its way to the next state."""
        cube = VCube()
        presentation = Presentation()
        stops = list(halfway(Animation(cube, 'R M2', presentation)))

        self.assertEqual([name for name, _ in stops], ['R', 'M2'])

        for _, scene in stops:
            self.assertNotIn(scene, (
                Animation(cube, '', presentation).scene,
                Animation(cube, 'R', presentation).scene,
            ))

    def test_a_half_turn_is_stopped_on_its_way(self) -> None:
        """Test that a half turn is seen turning, as far as a quarter."""
        single, double = (
            next(halfway(Animation(
                VCube(), moves, Presentation(), feel=STEADY,
            )))[1].instances for moves in ('R', 'R2')
        )

        for one, other in zip(single, double, strict=True):
            for near, far in zip(
                    one.model.values, other.model.values, strict=True,
            ):
                self.assertAlmostEqual(near, far)

    def test_a_pause_is_not_drawn(self) -> None:
        """Test that what turns nothing is no drawing."""
        stops = halfway(Animation(VCube(), 'R . U', Presentation()))

        self.assertEqual([name for name, _ in stops], ['R', 'U'])

    def test_no_move_is_the_cube_alone(self) -> None:
        """Test that an empty algorithm still has something to show."""
        animation = Animation(VCube(), '', Presentation())

        self.assertEqual(list(halfway(animation)), [('', animation.scene)])


class TestGrid(unittest.TestCase):
    """Tests for where the drawings go."""

    def test_the_rows_follow_one_another(self) -> None:
        """Test that nine drawings make three rows, the last one short."""
        grid = Grid.of(9, 4, 128)

        self.assertEqual((grid.columns, grid.rows), (4, 3))
        self.assertEqual((grid.width, grid.height), (518, 388))
        self.assertEqual(
            [grid.corner(number) for number in (0, 3, 4, 8)],
            [(0, 0), (390, 0), (0, 130), (0, 260)],
        )

    def test_a_short_algorithm_takes_no_empty_room(self) -> None:
        """Test that a row is no wider than what it holds."""
        self.assertEqual(Grid.of(2, 4, 64).width, 129)


class TestStripOptions(unittest.TestCase):
    """Tests for the public methods, nothing being drawn."""

    def setUp(self) -> None:
        """Put a mock in place of what draws."""
        self.strip = self.enterContext(
            mock.patch('cubing_algs.display.gl.strip', return_value=b'PNG'),
        )

    def test_the_defaults(self) -> None:
        """Test that a drawing is smaller than an image, four in a row."""
        given: list[Options] = [{}, {'image_size': None, 'columns': None}]

        for options in given:
            with self.subTest(options=options):
                self.assertEqual(VCube().strip('R', **options), b'PNG')

                _cube, _moves, picture, columns = self.strip.call_args.args
                self.assertEqual((picture.image_size, columns), (256, 4))

    def test_the_options_are_handed_over(self) -> None:
        """Test that an algorithm is drawn on a solved cube."""
        moves = parse_moves('R U')
        moves.strip(4, columns=0, palette='neon', orientation='DF')
        cube, played, picture, columns = self.strip.call_args.args

        self.assertTrue(cube.is_equal(
            VCube(size=4).oriented_copy('DF'),
        ))
        self.assertEqual((played, columns), (moves, 0))
        self.assertEqual(picture.palette, 'neon')
        self.assertEqual(picture.mask, '')

    def test_the_impact_is_shown_when_asked(self) -> None:
        """Test that the facelets left alone are dimmed."""
        moves = parse_moves('R U')
        moves.strip(impact_mask=True)

        self.assertTrue(self.strip.call_args.args[2].mask)

    def test_an_option_of_an_animation_is_refused(self) -> None:
        """Test that a frame rate means nothing here."""
        with self.assertRaises(UnknownOptionError):
            VCube().strip('R', frame_rate=12.5)  # type: ignore[call-arg]


class TestRefused(unittest.TestCase):
    """Tests for what is refused before anything is drawn."""

    def test_a_strip_has_a_column(self) -> None:
        """Test that no column is an error."""
        for columns in (0, -1):
            with (
                    self.subTest(columns=columns),
                    self.assertRaisesRegex(ValueError, 'one column'),
            ):
                draw_strip(VCube(), 'R', columns=columns)

    def test_a_move_the_cube_cannot_take(self) -> None:
        """Test that the last move is checked as the others are."""
        with self.assertRaises(InvalidMoveError):
            draw_strip(VCube(size=2), 'R M')


@requires_gpu
class TestStrip(unittest.TestCase):
    """Tests for the strip itself."""

    @classmethod
    def setUpClass(cls) -> None:
        """Draw every strip on a single context."""
        cls.enterClassContext(shared_context())

    def test_the_size_is_the_one_of_the_grid(self) -> None:
        """Test that rows are added as moves are."""
        for moves, columns, size in (
                ('', 4, (48, 48)), ('R', 4, (48, 48)),
                ("R U R' U' M", 4, (195, 97)), ('R U', 1, (48, 97)),
        ):
            with self.subTest(moves=moves, columns=columns):
                self.assertEqual(
                    png_size(VCube().strip(
                        moves, image_size=SMALL, columns=columns,
                    )), size,
                )

    def test_the_pauses_are_left_out(self) -> None:
        """Test that a pause and a timestamp draw nothing."""
        cube = VCube()

        self.assertEqual(
            cube.strip(PAUSED, image_size=SMALL),
            cube.strip(MOVES, image_size=SMALL),
        )

    def test_the_cube_is_left_alone(self) -> None:
        """Test that a strip plays on a copy."""
        cube = VCube()
        cube.strip('R U', image_size=SMALL)

        self.assertTrue(cube.is_solved)

    def test_a_drawing_is_the_same_alone(self) -> None:
        """Test that a move is drawn as if it were the only one."""
        picture = Presentation(image_size=SMALL)
        both = draw_strip(VCube(), 'R U', picture)
        alone = draw_strip(VCube(), 'R', picture)

        for row in range(SMALL):
            start = both.place(0, row)
            self.assertEqual(
                both.pixels[start:start + SMALL * 4],
                alone.pixels[alone.place(0, row):][:SMALL * 4],
            )

    def test_an_overlay_comes_with_its_legend(self) -> None:
        """Test that a band is added, and only then."""
        plain = VCube().strip('R U', image_size=SMALL)
        told = VCube().strip('R U', image_size=SMALL, overlay='mobility')

        self.assertEqual(png_size(plain), (97, 48))
        self.assertEqual(png_size(told), (97, 48 + 36))

    def test_pillow_is_asked_for_before_drawing(self) -> None:
        """Test that a strip that cannot be captioned is not drawn."""
        load_font.cache_clear()
        self.addCleanup(load_font.cache_clear)

        with (
                mock.patch.dict(sys.modules, {'PIL': None}),
                mock.patch(
                    'cubing_algs.display.gl.filmstrip.render_film',
                ) as drawn,
                self.assertRaisesRegex(ImportError, 'requires Pillow'),
        ):
            VCube().strip('R U', image_size=SMALL)

        drawn.assert_not_called()

    def test_the_trails_are_traced_once(self) -> None:
        """Test that what is laid around the cube is not worked out again."""
        with mock.patch(
                'cubing_algs.display.gl.animation.trace', wraps=trace,
        ) as traced:
            VCube().strip(MOVES, image_size=SMALL, trails='R U')

        self.assertEqual(traced.call_count, 1)

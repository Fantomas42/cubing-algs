"""Tests for the cubes of a wall, from their pieces to their picture."""
import math
import struct
import unittest
from typing import TYPE_CHECKING
from typing import cast

from cubing_algs.constants import FACE_ORDER
from cubing_algs.display.gl import poster
from cubing_algs.display.gl.poster import folded
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.scene import build_color
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.wall import BLOCK_SIDE
from cubing_algs.display.gl.wall import CUBE_PITCH
from cubing_algs.display.gl.wall import TURNED
from cubing_algs.display.gl.wall import WALL_LIMIT
from cubing_algs.display.gl.wall import WallGeometry
from cubing_algs.display.gl.wall import WallPresentation
from cubing_algs.display.image import ImageDisplay
from cubing_algs.display.options import DEFAULT_SHAPE
from cubing_algs.display.options import DRAWINGS
from cubing_algs.display.options import SHAPES
from cubing_algs.exceptions import MosaicError
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.rendering_matrix import Options
from cubing_algs.tests.test_display_gl_api import requires_gpu
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.options import MosaicOptions

# Two rows of three cubes, no two of which are alike.
WALL = (
    ('URFDLBURF', 'BLDFRUBLD', 'UUUURUUUU'),
    ('LLLLLLLLL', 'FRFRFRFRF', 'DBDBDBDBD'),
)


def presentation(columns: int, rows: int, **options: object) -> (
        WallPresentation
):
    """
    Describe the picture of a wall.

    Returns:
        The picture.

    """
    return WallPresentation.of(
        columns, rows, cast('MosaicOptions', {'palette': 'studio', **options}),
    )


def wall(columns: int, rows: int, **options: object) -> WallGeometry:
    """
    Build the pieces of a wall.

    Returns:
        The pieces.

    """
    return presentation(columns, rows, **options).wall()


class TestGeometry(unittest.TestCase):
    """Tests for where the pieces stand."""

    def test_only_the_front_is_there(self) -> None:
        """Test nine pieces a cube, and a block behind what is solid."""
        for options, pieces in (
                ({}, 60), ({'material': 'glass'}, 54),
                ({'material': 'hologram'}, 54), ({'shape': 'apart'}, 54),
        ):
            with self.subTest(options=options):
                self.assertEqual(
                    len(wall(3, 2, **options).cubies), pieces,
                )

    def test_a_wall_is_the_size_of_a_cube(self) -> None:
        """Test that its longest side goes from -1 to 1."""
        for columns, rows in ((1, 1), (3, 2), (2, 7), (44, 33)):
            built = wall(columns, rows)
            sides = [cubie.center.x for cubie in built.cubies]
            heights = [cubie.center.y for cubie in built.cubies]
            edge = 1 / 3

            with self.subTest(columns=columns, rows=rows):
                self.assertAlmostEqual(max(
                    max(sides) + edge, max(heights) + edge,
                ) * built.scale, 1.0)
                self.assertAlmostEqual(min(sides), -max(sides))
                self.assertAlmostEqual(
                    built.extent.x, (max(sides) + edge) * built.scale,
                )

    def test_a_wall_goes_as_low_as_its_corner(self) -> None:
        """Test the lowest point, upright, leaning and open."""
        built = wall(3, 2)
        lean = Vec3(0.0, math.cos(0.5), math.sin(0.5))
        corners = built.corners()

        for upward in (Vec3(0.0, 1.0, 0.0), lean, Vec3(1.0, 0.0, 0.0)):
            with self.subTest(upward=upward):
                self.assertAlmostEqual(
                    built.lowest(upward, 0.0),
                    min(upward.dot(corner) for corner in corners),
                )

        self.assertAlmostEqual(
            built.lowest(lean, 0.5), 1.5 * built.lowest(lean, 0.0),
        )
        self.assertAlmostEqual(built.radius_at(0.5), 1.5 * built.reach)
        self.assertEqual(built.cavity, 0.0)
        self.assertLess(built.core, 0.001)

    def test_a_twisted_wall_leans_out(self) -> None:
        """Test that what bends out of the wall is framed."""
        flat = wall(3, 2).corners()[-1]
        bent = wall(3, 2, shape='twisted').corners()[-1]

        self.assertGreater(bent.z, flat.z)


class TestScene(unittest.TestCase):
    """Tests for how the pieces are painted."""

    def test_the_stickers_are_the_ones_of_the_faces(self) -> None:
        """Test that the front of each piece has the color of its letter."""
        scene = presentation(3, 2).scene(WALL)
        display = ImageDisplay(VCube(), 'studio')
        expected = [
            build_color(display.get_sticker_fill(letter, '1'))
            for row in WALL for face in row for letter in face
        ]

        self.assertEqual(
            [instance.colors[2] for instance in scene.instances[:54]],
            expected,
        )

    def test_a_ball_is_of_one_color(self) -> None:
        """Test that only a printed one shows its plastic aside."""
        for material, colors in (('stickerless', 1), ('stickers', 2)):
            scene = presentation(
                3, 2, shape='balls', material=material,
            ).scene(WALL)

            with self.subTest(material=material):
                self.assertEqual(
                    len(set(scene.instances[0].colors)), colors,
                )

    def test_no_block_goes_out_of_the_wall(self) -> None:
        """Test that the ones on the edge stop where the pieces do."""
        for columns, rows in ((1, 1), (3, 2)):
            scene = presentation(columns, rows).scene(
                [line[:columns] for line in WALL[:rows]],
            )
            half, extent = scene.geometry.half, scene.geometry.extent
            corners = [
                instance.model.transform_point(Vec3(half, half, half))
                for instance in scene.instances[9 * columns * rows:]
            ]

            with self.subTest(columns=columns, rows=rows):
                self.assertAlmostEqual(
                    max(corner.x for corner in corners), extent.x,
                )
                self.assertAlmostEqual(
                    max(corner.y for corner in corners), extent.y,
                )

    def test_blocks_leave_no_hole_where_four_cubes_meet(self) -> None:
        """Test that their rounded corners run into one another."""
        cut = DEFAULT_SHAPE.rounding * (1 - math.sqrt(0.5))

        self.assertGreater(BLOCK_SIDE * (1 - cut), CUBE_PITCH / 2)

    def test_a_cube_is_turned_as_a_whole(self) -> None:
        """Test the turns of the patterns, all of them being real ones."""
        self.assertEqual(len(set(TURNED)), 24)

        for turned in TURNED:
            rows = [[
                math.copysign(1, value) if abs(value) == axis else 0
                for axis in (1, 2, 3)
            ] for value in turned]
            (a, b, c), (d, e, f), (g, h, i) = rows

            with self.subTest(turned=turned):
                self.assertEqual(
                    a * (e * i - f * h) - b * (d * i - f * g)
                    + c * (d * h - e * g), 1,
                )

        anchors = [
            instance.anchor
            for instance in presentation(3, 2).scene(WALL).instances
        ]
        self.assertEqual(len(set(anchors[:9])), 1)
        self.assertNotEqual(anchors[0], anchors[9])
        self.assertNotEqual(anchors[0], anchors[27])


class TestPresentation(unittest.TestCase):
    """Tests for the picture of a wall."""

    def test_the_picture_has_the_proportions_of_the_wall(self) -> None:
        """Test its size, the longest side being the one asked for."""
        for columns, rows, size in (
                (44, 33, (1320, 990)), (2, 4, (660, 1320)),
        ):
            with self.subTest(columns=columns, rows=rows):
                self.assertEqual(presentation(columns, rows).size, size)

        self.assertEqual(presentation(4, 1, image_size=2).size, (2, 1))

    def test_what_is_refused(self) -> None:
        """Test a wall too large, and a light which is not followed."""
        self.assertEqual(presentation(WALL_LIMIT, 1).columns, WALL_LIMIT)

        with self.assertRaisesRegex(MosaicError, 'up to'):
            presentation(WALL_LIMIT, 2)

        for shape in SHAPES:
            with self.subTest(shape=shape):
                if shape in {'pillow', 'twisted'}:
                    with self.assertRaisesRegex(MosaicError, shape):
                        presentation(2, 2, quality='poster', shape=shape)
                else:
                    presentation(2, 2, quality='poster', shape=shape)

    def test_the_whole_wall_is_framed(self) -> None:
        """Test that no corner is out, from anywhere, and that one is near."""
        for rotation in ('', 'y35x-20', 'y80', 'x60z30'):
            for shape in ('cube', 'apart', 'twisted'):
                picture = presentation(5, 2, rotation=rotation, shape=shape)
                camera = picture.framed(2.5)
                matrix = camera.projection() @ camera.view()
                places = [
                    matrix.transform_point(corner)
                    for corner in picture.wall().corners()
                ]
                furthest = max(
                    max(abs(place.x), abs(place.y)) for place in places
                )

                with self.subTest(rotation=rotation, shape=shape):
                    self.assertLess(furthest, 1.0)
                    self.assertGreater(furthest, 0.9)

    def test_a_drawing_is_as_fine_as_the_stickers(self) -> None:
        """Test that lines and dots shrink, and sprites stay readable."""
        for name in ('comic', 'riso'):
            with self.subTest(drawing=name):
                self.assertLess(
                    presentation(9, 9, drawing=name).drawing.pitch,
                    DRAWINGS[name].pitch,
                )

        self.assertAlmostEqual(
            presentation(9, 9, drawing='pixel').drawing.pitch, 1 / 81,
        )
        self.assertEqual(
            presentation(1, 1, drawing='comic').drawing.line,
            DRAWINGS['comic'].line,
        )


class TestTables(unittest.TestCase):
    """Tests for the tables of a poster, longer than a texture is high."""

    def test_a_long_table_goes_on_beside(self) -> None:
        """Test that every row is found where the program reads it."""
        for rows in (1, poster.TABLE_ROWS, 2 * poster.TABLE_ROWS + 3):
            table = b''.join(
                struct.pack('<8f', *(8 * row + part for part in range(8)))
                for row in range(rows)
            )
            (width, high), channels, data = folded(table, 2)
            stride = width * channels

            with self.subTest(rows=rows):
                self.assertLessEqual(high, poster.TABLE_ROWS)
                self.assertEqual(len(data), 4 * stride * high)

                for row in (0, rows // 2, rows - 1):
                    place = 4 * (
                        row % high * stride + 8 * (row // high)
                    )
                    self.assertEqual(
                        struct.unpack_from('<8f', data, place),
                        tuple(8.0 * row + part for part in range(8)),
                    )

    def test_an_empty_table_is_a_texture(self) -> None:
        """Test that nothing to read is still read somewhere."""
        self.assertEqual(folded(b'', 2)[0], (2, 1))


def drawn(options: Options) -> tuple[bytes, int, int]:
    """
    Draw the wall.

    Args:
        options: The options of the picture, by name.

    Returns:
        Its pixels, four channels each, and its size.

    """
    picture = presentation(3, 2, image_size=270, **options)
    width, height = picture.size

    return render_scene(
        picture.scene(WALL), picture.framed(width / height), picture,
    ), width, height


def letters_of(options: Options) -> list[str]:
    """
    Read the letter each sticker of the drawn wall is closest to.

    Args:
        options: The options of the picture, by name.

    Returns:
        The letters, row after row.

    """
    pixels, width, height = drawn(options)
    # The rows of a framebuffer go up
    display = ImageDisplay(VCube(), 'studio')
    inks = {
        letter: [
            channel * 255 for channel in
            build_color(display.get_sticker_fill(letter, '1'))
        ]
        for letter in FACE_ORDER
    }
    places = [
        [
            4 * (
                int((5 - row + 0.4) * height / 6) * width
                + int((column + 0.5) * width / 9)
            )
            for column in range(9)
        ]
        for row in range(6)
    ]

    return [
        ''.join(
            min(inks, key=lambda letter: math.dist(
                inks[letter], pixels[place:place + 3],
            ))
            for place in line
        )
        for line in places
    ]


@requires_gpu
class TestPicture(unittest.TestCase):
    """Tests of the pixels a wall is drawn with."""

    @classmethod
    def setUpClass(cls) -> None:
        """Draw everything on a single context."""
        cls.enterClassContext(shared_context())

    def test_the_picture_is_the_one_of_the_faces(self) -> None:
        """Test every sticker at its place, whatever the quality."""
        expected = [
            ''.join(face[3 * line:3 * line + 3] for face in row)
            for row in WALL for line in range(3)
        ]

        tried: tuple[Options, ...] = (
            {}, {'lighting': 'classic', 'material': 'stickers'},
            {'quality': 'poster'},
        )

        for options in tried:
            with self.subTest(options=options):
                self.assertEqual(letters_of(options), expected)

    def test_nothing_is_seen_between_two_cubes(self) -> None:
        """Test that a wall hides what is behind it."""
        pixels, width, height = drawn({})

        self.assertEqual({
            pixels[4 * (row * width + column) + 3]
            for row in range(12, height - 12)
            for column in range(12, width - 12)
        }, {255})

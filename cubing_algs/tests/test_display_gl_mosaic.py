"""Tests for a picture drawn with cubes."""
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from typing import cast
from unittest import mock

from cubing_algs.constants import FACE_ORDER
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.mosaic import Pixel
from cubing_algs.display.gl.mosaic import reduce_pixels
from cubing_algs.display.gl.mosaic import solve_face
from cubing_algs.display.gl.mosaic import sticker_lights
from cubing_algs.display.gl.mosaic_viewer import MosaicViewer
from cubing_algs.display.gl.overlay import to_light
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.wall import WALL_LIMIT
from cubing_algs.exceptions import MosaicError
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.solver import PartialSolution
from cubing_algs.tests.test_mosaic_faces import shown_by

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable

    from cubing_algs.display.options import MosaicWindowOptions
    from cubing_algs.tests.rendering_matrix import Options

WHITE: Pixel = (255, 255, 255)
BLACK: Pixel = (0, 0, 0)

# A picture that is a program, which Pillow has Ghostscript run.
EPS = b'%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 9 9\n%%EndComments\n'

WALL = (('U' * 9, 'R' * 9), ('F' * 9, 'U' * 9))


def pixel_of(light: Color) -> Pixel:
    """
    Tell how a screen is asked for a light.

    Returns:
        The three channels, from 0 to 255.

    """
    levels = [to_light(value / 255) for value in range(256)]
    red, green, blue = (
        min(range(256), key=lambda value: abs(levels[value] - channel))
        for channel in light
    )

    return red, green, blue


def window(**options: object) -> MosaicViewer:
    """
    Set the window of a small wall up.

    Returns:
        The viewer.

    """
    return MosaicViewer(Mosaic(WALL), cast('MosaicWindowOptions', options))


class TestReduction(unittest.TestCase):
    """Tests for the colors of a picture becoming the ones of a cube."""

    def test_a_color_of_the_cube_is_itself(self) -> None:
        """Test that what needs no reduction is left alone."""
        for palette in ('studio', 'default'):
            lights = sticker_lights(palette)
            rows = [[pixel_of(lights[letter]) for letter in FACE_ORDER]]

            with self.subTest(palette=palette):
                self.assertEqual(
                    reduce_pixels(rows, palette), [''.join(FACE_ORDER)],
                )

    def test_an_area_keeps_its_light(self) -> None:
        """Test that the errors are handed over, and add up to little."""
        lights = sticker_lights('studio')
        red, green, blue = (
            (one + other) / 2
            for one, other in zip(lights['U'], lights['L'], strict=True)
        )
        painted = ''.join(
            reduce_pixels([[pixel_of((red, green, blue))] * 60] * 60),
        )

        self.assertEqual(set(painted), {'U', 'L'})
        self.assertAlmostEqual(
            painted.count('U') / len(painted), 0.5, delta=0.05,
        )

    def test_a_color_out_of_reach_does_not_pile_up(self) -> None:
        """Test that white is drawn at once after a black area."""
        rows = [[BLACK] * 12] * 12 + [[WHITE] * 12] * 3

        self.assertEqual(set(''.join(reduce_pixels(rows)[-2:])), {'U'})


class TestMosaic(unittest.TestCase):
    """Tests for the faces of a wall."""

    def test_stickers_are_read_as_a_face_is(self) -> None:
        """Test that a pixel lands on its sticker of its cube."""
        pixels = [
            [WHITE if (row, column) == (1, 5) else (0, 70, 200)
             for column in range(6)]
            for row in range(3)
        ]
        faces = Mosaic.from_pixels(pixels).faces

        self.assertEqual(len(faces[0]), 2)
        self.assertEqual(faces[0][1][5], 'U')
        self.assertNotIn('U', faces[0][0])

    def test_what_makes_no_wall_is_refused(self) -> None:
        """Test the walls and the pictures of no shape."""
        makers: dict[str, Callable[[], Mosaic]] = {
            'no row': lambda: Mosaic([]),
            'no cube': lambda: Mosaic([[]]),
            'uneven': lambda: Mosaic([['U' * 9], ['U' * 9] * 2]),
            'short face': lambda: Mosaic([['U' * 8]]),
            'no color': lambda: Mosaic([['UUUUXUUUU']]),
            'no pixel': lambda: Mosaic.from_pixels([]),
            'empty rows': lambda: Mosaic.from_pixels([[]] * 3),
            'uneven pixels': lambda: Mosaic.from_pixels(
                [[WHITE] * 3, [WHITE] * 3, [WHITE] * 6],
            ),
            'part of a cube': lambda: Mosaic.from_pixels([[WHITE] * 4] * 3),
            'low': lambda: Mosaic.from_pixels([[WHITE] * 3] * 2),
            'narrow': lambda: Mosaic.from_image('x.png', 0),
        }

        for name, make in makers.items():
            with self.subTest(name), self.assertRaises(MosaicError):
                make()

    def test_cubes_alike_are_gathered(self) -> None:
        """Test that the most common face comes first."""
        mosaic = Mosaic(WALL)

        self.assertEqual(mosaic.size, (2, 2))
        self.assertEqual(list(mosaic.groups.items()), [
            ('U' * 9, ((0, 0), (1, 1))),
            ('R' * 9, ((0, 1),)),
            ('F' * 9, ((1, 0),)),
        ])

    def test_the_assembly_goes_through_the_wall(self) -> None:
        """Test that every cube is counted once, the last step ending it."""
        steps = list(Mosaic(WALL).assembly())

        self.assertEqual([step.done for step in steps], [2, 3, 4])
        self.assertEqual({step.total for step in steps}, {4})

        for step in steps:
            with self.subTest(face=step.face):
                self.assertEqual(
                    shown_by(str(step.solution.algorithm)), step.face,
                )

    def test_a_cube_out_of_the_wall(self) -> None:
        """Test that no place wraps around."""
        for place in ((-1, 0), (0, -1), (2, 0), (0, 2)):
            with self.subTest(place=place), self.assertRaises(IndexError):
                Mosaic(WALL).algorithm(*place)

    def test_an_algorithm_is_free_to_be_modified(self) -> None:
        """Test that the ones of the cubes alike are not shared."""
        mosaic = Mosaic([['URFDLBURF']])
        first = mosaic.algorithm(0, 0).algorithm
        first.append('R')

        self.assertNotEqual(first, mosaic.algorithm(0, 0).algorithm)

    def test_a_face_is_searched_once(self) -> None:
        """Test that two cubes alike take a single search."""
        solve_face.cache_clear()
        mosaic = Mosaic([['UUUUFUUUU'] * 3])

        for column in range(3):
            mosaic.algorithm(0, column)

        self.assertEqual(solve_face.cache_info().misses, 1)

    def test_a_way_that_may_not_be_the_shortest_is_told(self) -> None:
        """Test that what the solver says of its search is kept."""
        solution = PartialSolution(parse_moves("R U R' U'"), is_fallback=True)

        with mock.patch(
                'cubing_algs.display.gl.mosaic.facelets_to_facelets_partial',
                return_value=solution,
        ):
            self.assertEqual(
                solve_face.__wrapped__('UUUUFUUUU'), ("R U R' U'", True),
            )


class TestPhoto(unittest.TestCase):
    """Tests for a photo read by Pillow."""

    def setUp(self) -> None:
        """Make a directory for the photos."""
        self.path = Path(self.enterContext(TemporaryDirectory())) / 'photo.png'

    def write(self, size: tuple[int, int], pixel: bytes) -> Path:
        """
        Write a plain photo.

        Returns:
            Where it is.

        """
        self.path.write_bytes(encode_png(pixel * (size[0] * size[1]), size))

        return self.path

    def test_the_rows_follow_the_proportions(self) -> None:
        """Test how many rows a photo is given, one at least."""
        for size, wall in (
                ((40, 30), (4, 3)), ((30, 60), (4, 8)), ((400, 3), (4, 1)),
        ):
            with self.subTest(size=size):
                mosaic = Mosaic.from_image(
                    self.write(size, bytes((255, 255, 255, 255))), 4,
                )

                self.assertEqual(mosaic.size, wall)
                self.assertEqual(set(mosaic.groups), {'U' * 9})

    def test_what_is_transparent_is_white(self) -> None:
        """Test that a hole is no black area."""
        mosaic = Mosaic.from_image(self.write((9, 9), bytes(4)), 1)

        self.assertEqual(mosaic.faces, (('U' * 9,),))

    def test_pillow_is_asked_for_plainly(self) -> None:
        """Test what is said without Pillow, and that it can be done."""
        with (
                mock.patch.dict(sys.modules, {'PIL': None}),
                self.assertRaisesRegex(ImportError, 'from_pixels'),
        ):
            Mosaic.from_image(self.path)

        with mock.patch.dict(sys.modules, {'PIL': None}):
            self.assertEqual(Mosaic.from_pixels([[WHITE] * 3] * 3).size, (1, 1))

    def test_a_photo_past_the_limit_of_pillow_is_refused(self) -> None:
        """Test that too many pixels are an error of the library."""
        photo = self.write((90, 90), bytes((255, 255, 255, 255)))

        with (
                mock.patch('PIL.Image.MAX_IMAGE_PIXELS', 1000),
                self.assertRaisesRegex(MosaicError, 'smaller.* 2000 pixels'),
        ):
            Mosaic.from_image(photo, 2)

    def test_a_photo_making_too_many_cubes_is_refused(self) -> None:
        """Test that a narrow photo is refused before its wall is made."""
        # ruff: ignore[import-outside-top-level]
        from PIL import Image

        photo = self.write((1, 3000), bytes((255, 255, 255, 255)))

        with (
                mock.patch.object(
                    Image, 'new', side_effect=AssertionError('allocated'),
                ),
                self.assertRaisesRegex(
                    MosaicError, f'{ WALL_LIMIT } cubes, got 44 x 132000',
                ),
        ):
            Mosaic.from_image(photo)

    def test_the_largest_wall_is_read(self) -> None:
        """Test that the limit itself is not refused."""
        with mock.patch('cubing_algs.display.gl.wall.WALL_LIMIT', 12):
            photo = self.write((40, 30), bytes((255, 255, 255, 255)))

            self.assertEqual(Mosaic.from_image(photo, 4).size, (4, 3))

            with self.assertRaises(MosaicError):
                Mosaic.from_image(photo, 5)

    def test_the_photos_of_the_closed_list_are_read(self) -> None:
        """Test every format, and the several pictures a phone may write."""
        # ruff: ignore[import-outside-top-level]
        from PIL import Image

        white = Image.new('RGB', (9, 9), 'white')

        for name in ('JPEG', 'PNG', 'WEBP', 'GIF', 'BMP', 'TIFF', 'MPO'):
            with self.subTest(name=name):
                several = (
                    {'save_all': True, 'append_images': [white]}
                    if name == 'MPO' else {}
                )
                white.save(self.path, name, **several)

                self.assertEqual(
                    Mosaic.from_image(self.path, 1).faces, (('U' * 9,),),
                )

    def test_a_program_named_as_a_photo_is_never_run(self) -> None:
        """Test that a PostScript is refused, and not given to Ghostscript."""
        self.path.write_bytes(EPS)

        with (
                mock.patch('PIL.EpsImagePlugin.gs_binary', 'gs'),
                mock.patch('subprocess.check_call') as launched,
                self.assertRaisesRegex(OSError, 'cannot identify'),
        ):
            Mosaic.from_image(self.path, 1)

        launched.assert_not_called()

    def test_a_format_out_of_the_closed_list_is_refused(self) -> None:
        """Test that what Pillow could read is not enough."""
        # ruff: ignore[import-outside-top-level]
        from PIL import Image

        for name in ('PPM', 'TGA', 'ICO'):
            with self.subTest(name=name):
                Image.new('RGB', (16, 16)).save(self.path, name)

                with self.assertRaisesRegex(OSError, 'cannot identify'):
                    Mosaic.from_image(self.path, 1)


class TestMosaicViewer(unittest.TestCase):
    """Tests for the window of a wall, without any screen."""

    def test_the_window_has_the_proportions_of_the_wall(self) -> None:
        """Test the size, asked for or not."""
        wide = Mosaic([['U' * 9] * 4])

        self.assertEqual(MosaicViewer(wide, {}).window_size, (1100, 275))
        self.assertEqual(
            MosaicViewer(wide, {'window_size': (300, 200)}).window_size,
            (300, 200),
        )

    def test_the_whole_wall_is_seen_in_any_window(self) -> None:
        """Test that a narrow window steps back."""
        viewer = window()
        fov = viewer.camera.fov
        viewer.resize((0, 100))
        self.assertEqual(viewer.camera.fov, fov)
        viewer.resize((100, 400))

        self.assertGreater(viewer.camera.fov, fov)
        self.assertEqual(viewer.camera.aspect, 0.25)

    def test_nothing_turns(self) -> None:
        """Test that a move, an axis or an explosion changes nothing."""
        viewer = window()
        wall = viewer.advance(0.1)
        viewer.show_axes = viewer.exploded = True

        self.assertFalse(viewer.push('R'))
        viewer.reset_cube()
        self.assertIs(viewer.advance(0.5), wall)
        self.assertFalse(viewer.show_axes or viewer.exploded)

    def test_what_lives_goes_on(self) -> None:
        """Test that the time of a living material goes by, at its speed."""
        viewer = window(material='lava', speed=2.0)
        viewer.advance(0.5)

        self.assertEqual(viewer.advance(0.25).time, 1.5)

    def test_the_camera_comes_back(self) -> None:
        """Test that the framing is found again, on a stage or not."""
        viewer = window()
        first = viewer.camera.view()
        viewer.drag(80, 20)
        self.assertNotEqual(viewer.camera.view(), first)
        viewer.reset_camera()

        self.assertEqual(viewer.camera.view(), first)

        viewer.stage = mock.Mock(size=(400, 100))
        viewer.resize((200, 100))
        self.assertEqual(viewer.stage.size, (200, 100))
        viewer.reset_camera()
        self.assertEqual(viewer.camera.aspect, 2.0)

    def test_a_window_is_opened(self) -> None:
        """Test that the help tells no shortcut without a use."""
        shown = StringIO()

        with (
                mock.patch(
                    'cubing_algs.display.gl.host.GlfwHost', autospec=True,
                ) as host,
                redirect_stdout(shown),
        ):
            Mosaic(WALL).view(debug=True)

        host.return_value.run.assert_called_once_with()
        self.assertNotIn('F2', host.call_args.kwargs['shortcuts'])
        self.assertIn('mosaic', host.call_args.kwargs['title'])

    def test_an_option_with_no_meaning_is_refused(self) -> None:
        """Test that what a wall cannot do is never ignored."""
        refused: Options = {
            'mode': 'oll', 'mask': '1' * 54, 'orientation': 'UF',
            'overlay': 'impact', 'trails': 'R', 'sparkle': 1,
        }

        for name, value in refused.items():
            options: Options = {name: value}

            with self.subTest(option=name):
                with self.assertRaises(UnknownOptionError):
                    Mosaic(WALL).render(**options)

                with self.assertRaises(UnknownOptionError):
                    window(**options)

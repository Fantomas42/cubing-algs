"""
Tests for the graphic styles a picture is finished in.

What is checked is what a drawing owes whatever the taste: an edge is
drawn between two pieces whatever their colors, a background stays as
transparent as it was, dots stay where they are, and nothing depends on
the size of the image. How it looks is judged on contact sheets.
"""
import math
import unittest
from dataclasses import replace
from itertools import product
from typing import TYPE_CHECKING
from typing import ClassVar
from unittest import mock

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.drawing import CLOSEST
from cubing_algs.display.gl.drawing import FINE_SIDE
from cubing_algs.display.gl.drawing import blank_material
from cubing_algs.display.gl.drawing import finish_values
from cubing_algs.display.gl.drawing import ink_values
from cubing_algs.display.gl.drawing import trace_scale
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import AxesRenderer
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.staging import Shot
from cubing_algs.display.gl.staging import expose
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.look import STUDIO_LOOK
from cubing_algs.display.options import DRAWINGS
from cubing_algs.display.options import FINISHES
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SCENERIES
from cubing_algs.display.options import SHAPES
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Drawing
from cubing_algs.display.options import Material
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.tests.test_display_gl_staging import furthest
from cubing_algs.tests.test_display_gl_staging import split
from cubing_algs.tests.test_display_gl_studio import FRONT
from cubing_algs.tests.test_display_gl_studio import RIGHT
from cubing_algs.tests.test_display_gl_studio import TOP
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.tests.test_display_gl_studio import pixel_at
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence

SIDE = 144

PLAIN = Presentation(image_size=SIDE)
COMIC, BLUEPRINT, RISO, PIXEL = (
    replace(PLAIN, drawing=DRAWINGS[name])
    for name in ('comic', 'blueprint', 'riso', 'pixel')
)
DRAWN = (COMIC, BLUEPRINT, RISO, PIXEL)

# Flat tones, and nothing laid over them.
TONES = replace(PLAIN, drawing=replace(DRAWINGS['pixel'], pitch=0.0))

# Between two pieces of the same face, then between two sides of a piece.
GROOVES = (
    Vec3(1 / 3, 1.0, 0.0), Vec3(0.0, 1.0, -1 / 3), Vec3(1 / 3, 0.0, 1.0),
    Vec3(1.0, 1 / 3, 0.0),
)
EDGES = (Vec3(0.0, 0.98, 0.98), Vec3(0.98, 0.98, 0.0), Vec3(0.98, 0.0, 0.98))

# The top center taken away.
HOLE = '1' * 4 + '3' + '1' * 49

# How close to the ink, or to the chalk, a line of a pixel comes.
INKED = 90
CHALKED = 110

# How far two pictures of the same thing may be, out of 255, and two dots
# of the same size, which half a rounding of a tone moves the border of.
CLOSE = 2
DOTTED = 12


class TestDrawing(unittest.TestCase):
    """Tests for what a style says of itself."""

    def test_a_style_nobody_can_draw_is_refused(self) -> None:
        """Test that a mistake is told before anything is drawn."""
        with self.assertRaisesRegex(UnknownOptionError, 'did you mean "riso"'):
            Drawing('wrong', 'rizo')

        for wrong in (-0.1, 1.0, math.nan):
            with self.subTest(wrong=wrong):
                with self.assertRaisesRegex(ValueError, 'A line goes'):
                    Drawing('wrong', line=wrong)

                with self.assertRaisesRegex(ValueError, 'A pitch goes'):
                    Drawing('wrong', pitch=wrong)

    def test_every_finish_has_a_style(self) -> None:
        """Test that the registry shows all there is to be drawn."""
        self.assertEqual(
            [drawing.finish for drawing in DRAWINGS.values()], [*FINISHES],
        )

    def test_a_blank_cube_keeps_its_shadow(self) -> None:
        """Test that only the style leaving colors out changes them."""
        glass = MATERIALS['glass']
        blank = blank_material(glass, DRAWINGS['blueprint'])

        self.assertIs(blank_material(glass, DRAWINGS['comic']), glass)
        self.assertEqual((blank.body, blank.halo), (SOLID, 0.0))
        self.assertEqual(blank.shadow, glass.shadow)

    def test_everything_is_a_share_of_the_image(self) -> None:
        """Test that twice an image is twice its dots and its lines."""
        for name in ('comic', 'blueprint', 'riso', 'pixel'):
            drawing = DRAWINGS[name]

            for value in ('ink_reach', 'draw_pitch'):
                small, large = (
                    (ink_values(drawing, size) | finish_values(drawing, size))
                    for size in ((512, 512), (2048, 1024))
                )

                with self.subTest(drawing=name, value=value):
                    if value == 'draw_pitch' or drawing.line:
                        self.assertAlmostEqual(
                            float(str(large[value])),
                            2 * float(str(small[value])),
                        )

    def test_a_thumbnail_is_still_drawn(self) -> None:
        """Test that no line fades out, and no dot beats with the pixels."""
        tiny = (16, 16)

        self.assertGreater(
            float(str(ink_values(DRAWINGS['comic'], tiny)['ink_reach'])), 1.0,
        )
        self.assertEqual(
            finish_values(DRAWINGS['riso'], tiny)['draw_pitch'], CLOSEST,
        )
        self.assertEqual(
            finish_values(DRAWINGS['pixel'], tiny)['draw_pitch'], 1.0,
        )

    def test_a_poster_is_not_traced_at_twice_its_size(self) -> None:
        """Test that the edges of a large image cost no more than it."""
        self.assertEqual(trace_scale((FINE_SIDE, 16)), 2)
        self.assertEqual(trace_scale((16, FINE_SIDE + 1)), 1)

    def test_a_drawing_is_made_on_rounded_pieces(self) -> None:
        """Test that flat tones have the same edges in every lighting."""
        former = replace(
            PLAIN, look=CLASSIC_LOOK, material=MATERIALS['stickers'],
        )

        for drawing in DRAWINGS.values():
            with self.subTest(drawing=drawing.name):
                self.assertIs(
                    replace(former, drawing=drawing).geometry(3).rounded,
                    drawing.flat,
                )

    def test_ink_is_given_some_room(self) -> None:
        """Test that a line around the cube is not cut by the border."""
        self.assertLess(COMIC.fill, 1.0)
        self.assertEqual(RISO.fill, 1.0)

        lava = MATERIALS['lava']

        # The halo of a cube left blank is gone, and its room with it
        self.assertLess(replace(COMIC, material=lava).fill, COMIC.fill)
        self.assertEqual(
            replace(BLUEPRINT, material=lava).fill, BLUEPRINT.fill,
        )


class DrawingTestCase(StudioTestCase):
    """What every picture of a class is drawn with, built once."""

    pipeline: ClassVar[Pipeline]
    renderers: ClassVar[dict[tuple[object, ...], Renderer]]

    @classmethod
    def setUpClass(cls) -> None:
        """Build the passes."""
        super().setUpClass()
        cls.pipeline = Pipeline(cls.context)
        cls.renderers = {}

    @classmethod
    def tearDownClass(cls) -> None:
        """Give everything back."""
        for renderer in cls.renderers.values():
            renderer.release()

        cls.pipeline.release()
        super().tearDownClass()

    def picture(
            self,
            presentation: Presentation,
            *scenes: Scene,
            cube: VCube | None = None,
            axes: bool = False,
    ) -> bytes:
        """
        Draw a cube, as ``render_scene()`` does.

        Args:
            presentation: The picture to make.
            scenes: The moments it is made of, a cube at rest when there
                is none.
            cube: The cube at rest, solved when left out.
            axes: Whether its axes are shown.

        Returns:
            The rows of RGBA pixels, bottom row first.

        """
        size = 3 if cube is None else cube.size
        geometry = presentation.geometry(size)
        moments: Sequence[Scene] = scenes or [build_scene(
            cube or VCube(), presentation.colors, geometry,
            mask=presentation.mask,
        )]
        form = (size, geometry.shape, geometry.half, geometry.rounded)
        renderer = self.renderers.get(form)

        if renderer is None:
            renderer = Renderer.create(self.context, geometry)
            self.renderers[form] = renderer

        target = OffscreenTarget.create(
            self.context, presentation.size, Pipeline.landing_samples(
                presentation.look, presentation.material,
                presentation.scenery, presentation.drawing,
            ),
        )
        shown = AxesRenderer.create(self.context, 1.5) if axes else None

        target.use()
        expose(self.pipeline, renderer, [
            Shot(
                scene, presentation.camera(geometry.radius),
                presentation.look, presentation.orientation,
                presentation.material, presentation.scenery,
                presentation.drawing,
            )
            for scene in moments
        ], straight=True, axes=shown)
        pixels = target.read()

        target.release()

        if shown is not None:
            shown.release()

        return pixels


class TestInk(DrawingTestCase):
    """Tests for the edges, which are the ones of the pieces."""

    @staticmethod
    def darkest(pixels: bytes, point: Vec3, picture: Presentation) -> int:
        """
        Look for ink around a point.

        Args:
            pixels: The rows of the picture.
            point: Where an edge is, in world units.
            picture: How it was made.

        Returns:
            The brightest channel of the darkest pixel there.

        """
        return min(
            max(pixel_at(pixels, point + Vec3(x, y, z), picture)[:3])
            for x, y, z in product((-0.015, 0.0, 0.015), repeat=3)
        )

    def test_an_edge_between_two_pieces_of_a_color_is_drawn(self) -> None:
        """Test the grooves of a solved cube, where colors tell nothing."""
        comic, tones = self.picture(COMIC), self.picture(TONES)
        plan = self.picture(BLUEPRINT)

        for point in GROOVES:
            with self.subTest(point=point):
                self.assertLess(self.darkest(comic, point, COMIC), INKED)
                self.assertGreater(
                    pixel_at(plan, point, BLUEPRINT)[0], CHALKED,
                )

        # There is nothing of the kind in the colors themselves
        self.assertGreater(self.darkest(tones, GROOVES[0], TONES), 180)

    def test_an_edge_between_two_sides_of_a_piece_is_drawn(self) -> None:
        """Test the edges of the cube, the same color on both sides."""
        cube = replace(BLUEPRINT, image_size=2 * SIDE)
        plan = self.picture(cube)

        for point in EDGES:
            with self.subTest(point=point):
                self.assertGreater(max(
                    pixel_at(plan, point + Vec3(x, y, z), cube)[0]
                    for x, y, z in product((-0.02, 0.0, 0.02), repeat=3)
                ), CHALKED)

    def test_colors_have_no_say_in_the_edges(self) -> None:
        """Test that a plan is the same whatever the cube shows."""
        scrambled = VCube()
        scrambled.rotate("R U2 F' L D")

        self.assertEqual(
            self.picture(BLUEPRINT), self.picture(BLUEPRINT, cube=scrambled),
        )
        self.assertEqual(
            self.picture(BLUEPRINT),
            self.picture(replace(BLUEPRINT, mask='0' * 54)),
        )

    def test_a_ball_has_no_edge(self) -> None:
        """Test that only the outline of a ball is drawn."""
        balls = replace(BLUEPRINT, shape=SHAPES['balls'])
        # Halfway from the top to the front of the ball between the two
        away = (2 + math.sqrt(0.5)) / 3

        self.assertLess(pixel_at(
            self.picture(balls), Vec3(0.0, away, away), balls,
        )[0], 90)

    def test_a_hole_is_drawn(self) -> None:
        """Test that what a mask takes away leaves its edges."""
        for drawn, material in product(DRAWN, ('stickerless', 'hologram')):
            picture = replace(drawn, material=MATERIALS[material])

            with self.subTest(drawing=drawn.drawing.name, material=material):
                self.assertNotEqual(
                    self.picture(picture),
                    self.picture(replace(picture, mask=HOLE)),
                )

    def test_a_cube_with_no_heart_is_drawn(self) -> None:
        """Test that a small cube seen through has nothing in its middle."""
        for drawn in (COMIC, BLUEPRINT):
            clear, solid = (
                self.picture(
                    replace(drawn, material=MATERIALS[name]),
                    cube=VCube(size=2),
                )
                for name in ('glass', 'stickerless')
            )

            with self.subTest(drawing=drawn.drawing.name):
                self.assertNotEqual(clear, solid)

    def test_a_large_image_is_inked_too(self) -> None:
        """Test the edges looked for at the very size of the image."""
        with mock.patch('cubing_algs.display.gl.drawing.FINE_SIDE', 16):
            comic = self.picture(COMIC)

        self.assertEqual(self.pipeline.targets['traces'].size, COMIC.size)

        for point in GROOVES:
            with self.subTest(point=point):
                self.assertLess(self.darkest(comic, point, COMIC), INKED)


class TestTones(DrawingTestCase):
    """Tests for what takes the place of the light."""

    def test_a_side_is_of_one_tone(self) -> None:
        """Test that no light is left, whatever the lighting."""
        for look, name in product(
                (STUDIO_LOOK, CLASSIC_LOOK),
                ('stickerless', 'stickers', 'metal', 'clay', 'frosted'),
        ):
            picture = replace(TONES, look=look, material=MATERIALS[name])
            pixels = self.picture(picture)

            for center in (TOP, FRONT, RIGHT):
                shown = {
                    pixel_at(pixels, center + Vec3(
                        center.y * share, center.z * share, center.x * share,
                    ), picture)
                    for share in (-0.2, -0.1, 0.0, 0.1, 0.2)
                }

                with self.subTest(
                        look=look.shading, material=name, center=center,
                ):
                    self.assertEqual(len(shown), 1)

    def test_three_tones_tell_the_sides_apart(self) -> None:
        """Test a cube of a single color, from its top to its right."""
        white = Material('stickerless', tinted=1.0)
        picture = replace(TONES, material=white)
        pixels = self.picture(picture)
        top, front, right = (
            pixel_at(pixels, center, picture)[0]
            for center in (TOP, FRONT, RIGHT)
        )

        self.assertGreater(top, front + 20)
        self.assertGreater(front, right + 20)

    def test_every_material_is_drawn(self) -> None:
        """Test that a material is still told in flat tones."""
        for drawn in (COMIC, PIXEL):
            pictures = {
                self.picture(replace(drawn, material=material))
                for name, material in MATERIALS.items()
                # Their difference is in how they take the light
                if name not in {'frosted', 'iridescent'}
            }

            with self.subTest(drawing=drawn.drawing.name):
                self.assertEqual(len(pictures), len(MATERIALS) - 2)

    def test_a_plan_only_tells_what_is_seen_through(self) -> None:
        """Test that a material changes nothing, unless edges show in it."""
        for look, scenery in product(
                (STUDIO_LOOK, CLASSIC_LOOK), ('none', 'night'),
        ):
            plain = replace(BLUEPRINT, look=look, scenery=SCENERIES[scenery])
            pictures = {
                name: self.picture(replace(plain, material=material))
                for name, material in MATERIALS.items()
            }

            for name, material in MATERIALS.items():
                with self.subTest(
                        look=look.shading, scenery=scenery, material=name,
                ):
                    self.assertIs(
                        furthest(pictures[name], pictures['clay']) <= CLOSE,
                        material.body == SOLID,
                    )


class TestSteady(DrawingTestCase):
    """Tests for a drawing coming out the same every time."""

    def test_the_same_drawing_comes_out_every_time(self) -> None:
        """Test that no pixel is left to what its neighbor never computed."""
        cube = VCube()
        cube.rotate("R2 U F' L D2 B R' U2")

        for drawn, scenery in product(
                (COMIC, BLUEPRINT, PIXEL), ('rose', 'night'),
        ):
            picture = replace(
                drawn, image_size=256, scenery=SCENERIES[scenery],
            )
            pictures = {self.picture(picture, cube=cube) for _ in range(5)}

            with self.subTest(drawing=drawn.drawing.name, scenery=scenery):
                self.assertEqual(len(pictures), 1)


class TestPaper(DrawingTestCase):
    """Tests for what is laid over a picture, and what is left of it."""

    def test_the_background_stays_transparent(self) -> None:
        """Test that the paper is printed under the cube alone."""
        for name, look in product(
                ('stickerless', 'glass', 'lava'), (STUDIO_LOOK, CLASSIC_LOOK),
        ):
            photo = replace(PLAIN, material=MATERIALS[name], look=look)
            covered = self.picture(photo)[3::COLOR_CHANNELS]
            printed = self.picture(
                replace(photo, drawing=RISO.drawing),
            )[3::COLOR_CHANNELS]

            with self.subTest(material=name, look=look.shading):
                self.assertLessEqual(furthest(covered, printed), CLOSE)

        for drawn in DRAWN:
            pixels = self.picture(drawn)

            with self.subTest(drawing=drawn.drawing.name):
                self.assertEqual(pixels[3], 0)
                self.assertEqual(pixel_at(pixels, TOP, drawn)[3], 255)

    def test_a_scenery_fills_the_sheet(self) -> None:
        """Test that a ground is drawn as the rest is, and is opaque."""
        for drawn in DRAWN:
            pictures = [
                self.picture(replace(drawn, scenery=scenery))
                for scenery in SCENERIES.values() if scenery.opaque
            ]

            with self.subTest(drawing=drawn.drawing.name):
                self.assertEqual(len(set(pictures)), len(pictures))

                for pixels in pictures:
                    self.assertEqual(set(pixels[3::COLOR_CHANNELS]), {255})

    def test_every_form_is_drawn(self) -> None:
        """Test that no style undoes a form."""
        for drawn in DRAWN:
            with self.subTest(drawing=drawn.drawing.name):
                self.assertEqual(
                    len({
                        self.picture(replace(drawn, shape=shape))
                        for shape in SHAPES.values()
                    }),
                    len(SHAPES),
                )

    def test_the_dots_stay_in_place(self) -> None:
        """Test that a screen only changes where the picture does."""
        animation = Animation(VCube(), 'R', RISO)
        moments = [
            animation.advance(animation.duration * share)
            for share in (0.3, 0.1)
        ]
        before, after, one, other = (
            split(self.picture(picture, moment))
            for picture in (PLAIN, RISO) for moment in moments
        )
        still = [
            index for index, pixel in enumerate(before)
            if pixel[3] and pixel == after[index]
        ]

        self.assertGreater(len(still), len(before) // 10)
        self.assertGreater(len({one[index] for index in still}), 20)
        # A picture is known to a rounding, and its dots by as much
        self.assertLessEqual(furthest(
            b''.join(one[index] for index in still),
            b''.join(other[index] for index in still),
        ), DOTTED)
        self.assertNotEqual(one, other)

    def test_a_sprite_is_made_of_squares(self) -> None:
        """Test that its pixels are whole, and as many at every size."""
        for size in (72, 144, 288):
            picture = replace(PIXEL, image_size=size)
            pixels = split(self.picture(picture))
            side = size // 72

            with self.subTest(size=size):
                self.assertEqual(
                    pixels,
                    [
                        pixels[
                            row // side * side * size + column // side * side
                        ]
                        for row, column in product(range(size), repeat=2)
                    ],
                )

    def test_a_sprite_cut_by_the_border_is_filled(self) -> None:
        """Test a size no whole number of its pixels makes."""
        picture = replace(PIXEL, image_size=150, scenery=SCENERIES['day'])
        pixels = split(self.picture(picture))

        self.assertEqual({pixel[3] for pixel in pixels}, {255})
        self.assertEqual(pixels[0], pixels[1])

    def test_the_axes_are_shown(self) -> None:
        """Test that a style hides none of the axes of a window."""
        for drawn in DRAWN:
            bare, shown = (
                split(self.picture(drawn, axes=axes)) for axes in (False, True)
            )
            changed = [
                pixel for pixel, before in zip(shown, bare, strict=True)
                if pixel != before
            ]

            with self.subTest(drawing=drawn.drawing.name):
                self.assertGreater(len(changed), 20)

                # A line of a pixel is thinner than a dot, or than a sprite
                if drawn.drawing.line:
                    self.assertGreater(
                        max(green - max(red, blue)
                            for red, green, blue, _ in changed), 60,
                    )


class TestBlurred(DrawingTestCase):
    """Tests for a drawing made of several moments."""

    def test_moments_alike_are_the_same_drawing(self) -> None:
        """Test that ink and dots are laid once, over all of them."""
        for drawn, name in product(DRAWN, ('stickerless', 'glass')):
            picture = replace(drawn, material=MATERIALS[name])
            scene = build_scene(
                VCube(), picture.colors, picture.geometry(3),
            )
            sharp = self.picture(picture, scene)
            blurred = self.picture(picture, scene, scene, scene)

            with self.subTest(drawing=drawn.drawing.name, material=name):
                self.assertLess(
                    sum(
                        abs(a - b)
                        for a, b in zip(sharp, blurred, strict=True)
                    ) / len(sharp),
                    0.5,
                )

    def test_what_turns_is_blurred(self) -> None:
        """Test that each moment inks its share of an edge."""
        for drawn in DRAWN:
            animation = Animation(VCube(), 'U', drawn)
            moments = [
                animation.advance(animation.duration * share)
                for share in (0.45, 0.03, 0.03)
            ]
            ends = {self.picture(drawn, moment) for moment in moments}

            with self.subTest(drawing=drawn.drawing.name):
                self.assertNotIn(self.picture(drawn, *moments), ends)

    def test_a_style_is_applied_once(self) -> None:
        """Test that no screen is averaged with itself."""
        animation = Animation(VCube(), 'U', COMIC)
        moments = [animation.advance(0.05) for _ in range(3)]

        with mock.patch.object(
                Pipeline, 'cover', autospec=True, side_effect=Pipeline.cover,
        ) as passes:
            self.picture(COMIC, *moments)

        names = [call.args[1] for call in passes.call_args_list]

        self.assertEqual(names.count('comic'), 1)
        self.assertEqual(names.count('ink'), len(moments))
        self.assertEqual(names[-1], 'comic')

"""
Tests for the studio lighting, its passes and the rounded pieces.

What is checked is what a picture owes: the colors of the palette, the
shadows where something hides the light, a clean outline. How it looks is
judged on contact sheets, not here.
"""
import math
import unittest
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING
from typing import ClassVar
from unittest import mock

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.context import GLContextError
from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.transforms import AXIS_Y
from cubing_algs.display.gl.transforms import Mat4
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.look import STUDIO_LOOK
from cubing_algs.display.options import MATERIALS
from cubing_algs.tests.gpu import shared_programs
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

IMAGE_SIZE = 128

PLAIN = Presentation(image_size=IMAGE_SIZE)

# Center of the three visible faces of a cube, in world units.
TOP = Vec3(0.0, 1.0, 0.0)
RIGHT = Vec3(1.0, 0.0, 0.0)
FRONT = Vec3(0.0, 0.0, 1.0)


type Pixel = tuple[int, ...]


def probe_gpu() -> bool:
    """
    Tell whether this machine can create an OpenGL context.

    Returns:
        True when the GPU tests can run.

    """
    try:
        context = create_standalone_context()
    except GLContextError:  # pragma: no cover
        return False

    context.release()

    return True


def pixel_at(
        pixels: bytes,
        point: Vec3,
        presentation: Presentation = PLAIN,
) -> Pixel:
    """
    Read the pixel a point of the cube is projected on.

    Args:
        pixels: The rows of the picture, bottom row first.
        point: The point, in world units.
        presentation: The picture, framed on a 3x3x3.

    Returns:
        The four channels of the pixel.

    """
    side = presentation.image_size
    camera = presentation.camera(presentation.geometry(3).radius)
    seen = camera.view_projection().transform_point(point)
    column = int((seen.x + 1.0) / 2.0 * side)
    row = int((seen.y + 1.0) / 2.0 * side)
    start = (row * side + column) * COLOR_CHANNELS

    return tuple(pixels[start:start + COLOR_CHANNELS])


@unittest.skipUnless(
    probe_gpu(),
    'no OpenGL context available on this machine',
)
class StudioTestCase(unittest.TestCase):
    """A context shared by the pictures of a class."""

    context: ClassVar['moderngl.Context']

    @classmethod
    def setUpClass(cls) -> None:
        """Create the headless context every picture is drawn with."""
        cls.context = create_standalone_context()
        cls.enterClassContext(shared_programs(cls.context))

    @classmethod
    def tearDownClass(cls) -> None:
        """Give the context back."""
        cls.context.release()

    def draw(
            self,
            presentation: Presentation = PLAIN,
            change: Callable[[Scene], Scene] = lambda scene: scene,
    ) -> bytes:
        """
        Draw a solved cube.

        Args:
            presentation: The picture to make.
            change: What is done to the scene before it is drawn.

        Returns:
            The rows of RGBA pixels, bottom row first.

        """
        geometry = presentation.geometry(3)
        scene = build_scene(
            VCube(), presentation.colors, geometry, mask=presentation.mask,
        )

        return render_scene(
            change(scene),
            presentation.camera(geometry.radius),
            presentation,
            context=self.context,
        )


class TestStudioColors(StudioTestCase):
    """Tests for what the light does to the colors."""

    def test_a_facelet_keeps_the_hue_of_its_color(self) -> None:
        """Test that white, red and green are still what they are."""
        for name in ('stickerless', 'stickers', 'frosted'):
            material = MATERIALS[name]
            pixels = self.draw(replace(PLAIN, material=material))
            white = pixel_at(pixels, TOP)
            red = pixel_at(pixels, RIGHT)
            green = pixel_at(pixels, FRONT)

            with self.subTest(material=material.name):
                self.assertLess(max(white[:3]) - min(white[:3]), 24)
                self.assertGreater(min(white[:3]), 180)
                self.assertGreater(red[0], 2 * max(red[1:3]))
                self.assertGreater(green[1], 2 * max(green[0], green[2]))

    def test_a_material_changes_the_picture(self) -> None:
        """Test that no two materials are the same, whatever the light."""
        for look in (STUDIO_LOOK, CLASSIC_LOOK):
            pictures = {
                self.draw(replace(PLAIN, look=look, material=material))
                for material in MATERIALS.values()
            }

            with self.subTest(lighting=look.shading):
                self.assertEqual(len(pictures), len(MATERIALS))

    def test_only_stickers_leave_plastic_around(self) -> None:
        """Test that a facelet without sticker is colored to its edge."""
        geometry = PLAIN.geometry(3)
        border = Vec3(geometry.half * 0.93, 1.0, 0.0)
        bare, printed = (
            sum(pixel_at(
                self.draw(replace(PLAIN, material=MATERIALS[name])), border,
            )[:3])
            for name in ('stickerless', 'stickers')
        )

        self.assertGreater(bare, 2 * printed)

    def test_the_exposure_brightens(self) -> None:
        """Test that a longer exposure gives a brighter picture."""
        dim, bright = (
            pixel_at(self.draw(replace(
                PLAIN, look=replace(STUDIO_LOOK, exposure=exposure),
            )), RIGHT)
            for exposure in (0.5, 1.2)
        )

        self.assertGreater(sum(bright[:3]), sum(dim[:3]))

    def test_the_light_comes_from_where_it_is_said(self) -> None:
        """Test that a light moved to the right lights the right face."""
        front, right = (
            pixel_at(self.draw(replace(PLAIN, look=replace(
                STUDIO_LOOK, light_direction=direction,
            ))), RIGHT)
            for direction in ((-0.8, 0.5, 0.4), (0.9, 0.5, 0.2))
        )

        self.assertGreater(sum(right[:3]), sum(front[:3]))

    def test_the_light_stays_when_the_cube_turns(self) -> None:
        """Test that a face takes the shade of the place it comes to."""
        held = self.draw(replace(
            PLAIN, orientation=Quat.from_axis_angle(AXIS_Y, math.pi / 2),
        ))
        still = self.draw()

        # The top is white and stays on top, a quarter turn away
        for channel, value in enumerate(pixel_at(still, TOP)):
            self.assertAlmostEqual(
                pixel_at(held, TOP)[channel], value, delta=2,
            )


class TestStudioShadows(StudioTestCase):
    """Tests for the light hidden by the cube itself."""

    def test_a_groove_is_dark(self) -> None:
        """Test that the bottom of a groove is darker than the facelet."""
        pixels = self.draw()
        darkest = min(
            sum(pixel_at(pixels, Vec3(0.28 + step / 100, 0.99, 0.0))[:3])
            for step in range(12)
        )

        self.assertLess(darkest, 0.8 * sum(pixel_at(pixels, TOP)[:3]))

    def test_a_hole_is_lit_through(self) -> None:
        """Test that a piece taken out no longer hides its neighbors."""
        # The front piece of the top layer, over the center of the front
        hole = '1' * 7 + '3' + '1' * 11 + '3' + '1' * 34
        holed = replace(PLAIN, mask=hole)

        with mock.patch.object(
                Scene, 'occupancy', return_value=b'\xff' * 27,
        ):
            blind = self.draw(holed)

        self.assertGreater(sum(self.draw(holed)), sum(blind))

    def test_a_turning_layer_casts_a_shadow(self) -> None:
        """Test that the corners of a turning layer darken the next one."""
        animation = Animation(VCube(), 'U', PLAIN)
        scene = animation.advance(animation.duration / 2)

        self.assertIsNotNone(scene.turning)

        # Under the corner standing out, where its slanted shadow falls
        under = Vec3(0.0, 0.05, 1.0)
        turned = self.draw(change=lambda _: scene)
        still = self.draw()

        self.assertLess(
            sum(pixel_at(turned, under)[:3]),
            0.9 * sum(pixel_at(still, under)[:3]),
        )

    def test_a_piece_taken_away_is_hidden_by_nothing(self) -> None:
        """Test that pieces thrown open no longer shade each other."""
        def scattered(scene: Scene) -> Scene:
            """
            Open the cube wide.

            Returns:
                The scene of the pieces standing apart.

            """
            return scene.exploded(0.7)

        away = self.draw(change=scattered)

        with mock.patch.object(Scene, 'apart', 0.0):
            core_hidden = self.draw(change=scattered)

        self.assertGreater(sum(away), sum(core_hidden))

    def test_a_scaled_piece_keeps_its_light(self) -> None:
        """Test that a piece shrunk by an effect is lit as it was."""
        def shrunk(scene: Scene) -> Scene:
            """
            Shrink every piece in its place, as an effect does.

            Returns:
                The scene of the smaller pieces.

            """
            return scene.mapped(lambda instance: replace(
                instance, model=instance.model @ Mat4.scaling(0.8),
            ))

        plain = pixel_at(self.draw(), TOP)
        small = pixel_at(self.draw(change=shrunk), TOP.scaled(0.93))

        for channel, value in enumerate(plain):
            self.assertAlmostEqual(small[channel], value, delta=12)


class TestPipeline(StudioTestCase):
    """Tests for the passes between the light and the picture."""

    def test_an_outline_keeps_the_color_of_the_cube(self) -> None:
        """Test that an image has no dark fringe where it is half there."""
        pixels = self.draw()
        whole = [
            pixels[start:start + COLOR_CHANNELS]
            for start in range(0, len(pixels), COLOR_CHANNELS)
        ]
        edges = [pixel for pixel in whole if 60 < pixel[3] < 200]

        self.assertTrue(edges)
        self.assertGreater(
            sorted(max(pixel[:3]) for pixel in edges)[len(edges) // 2], 100,
        )

    def paint(
            self,
            pipeline: Pipeline,
            target: OffscreenTarget,
            *,
            straight: bool = False,
    ) -> bytes:
        """
        Draw a cube through a pipeline, over a blue ground.

        Args:
            pipeline: The passes to go through.
            target: What the picture lands on.
            straight: Whether it is read back as an image.

        Returns:
            The rows of RGBA pixels, bottom row first.

        """
        geometry = PLAIN.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)

        target.use((0.0, 0.0, 1.0, 1.0))

        with pipeline.picture(STUDIO_LOOK, straight=straight):
            renderer.draw(
                build_scene(VCube(), PLAIN.colors, geometry),
                PLAIN.camera(geometry.radius),
            )

        return target.read()

    def create(
            self,
            size: tuple[int, int] = PLAIN.size,
    ) -> OffscreenTarget:
        """
        Build what a picture lands on, released with the test.

        Args:
            size: Its size, in pixels.

        Returns:
            The target.

        """
        target = OffscreenTarget.create(self.context, size, samples=0)
        self.addCleanup(target.release)

        return target

    def test_a_window_keeps_its_ground(self) -> None:
        """Test that a picture is laid over what a window was cleared to."""
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)

        pixels = self.paint(pipeline, self.create())

        self.assertEqual(tuple(pixels[:4]), (0, 0, 255, 255))
        self.assertEqual({pixels[i] for i in range(3, len(pixels), 4)}, {255})

    def test_an_image_replaces_what_was_there(self) -> None:
        """Test that a picture read back is transparent around the cube."""
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)

        pixels = self.paint(pipeline, self.create(), straight=True)

        self.assertEqual(pixels[3], 0)

    def test_the_light_is_kept_until_the_size_changes(self) -> None:
        """Test that a resized window is drawn at its new size."""
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)

        self.paint(pipeline, self.create())
        first = pipeline.light
        self.paint(pipeline, self.create())

        self.assertIs(pipeline.light, first)

        self.paint(pipeline, self.create((64, 48)))

        self.assertIsNot(pipeline.light, first)
        self.assertEqual(
            pipeline.light and pipeline.light.size, (64, 48),
        )

    def test_the_samples_are_limited(self) -> None:
        """Test that a pipeline is never given more than its limit."""
        pipeline = Pipeline(self.context, limit=0)
        self.addCleanup(pipeline.release)

        self.paint(pipeline, self.create())

        if pipeline.light is None:  # pragma: no cover
            self.fail('nothing was lit')

        self.assertEqual(pipeline.light.samples, 0)

    def test_the_classic_lighting_goes_straight_through(self) -> None:
        """Test that nothing is built for a lighting giving colors."""
        pipeline = Pipeline(self.context)

        with pipeline.picture(CLASSIC_LOOK):
            pass

        pipeline.release()

        self.assertIsNone(pipeline.light)
        self.assertEqual(
            Pipeline.landing_samples(CLASSIC_LOOK), CLASSIC_LOOK.samples,
        )
        self.assertEqual(Pipeline.landing_samples(STUDIO_LOOK), 0)

    def test_a_drawing_that_fails_gives_the_window_back(self) -> None:
        """Test that the framebuffer in use is the one there was."""
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)
        target = self.create()
        target.use()

        with (
                self.assertRaises(ValueError),
                pipeline.picture(STUDIO_LOOK),
        ):
            int('not a picture')

        self.assertIs(self.context.fbo, target.framebuffer)

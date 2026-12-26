"""
Tests for the pictures whose light is followed.

What is drawn at random is only looked at where every sample agrees, or
over enough of the picture for the noise to be gone.
"""
from dataclasses import replace
from itertools import pairwise
from typing import ClassVar
from typing import cast
from unittest import TestCase
from unittest import mock

from cubing_algs.display.gl import poster
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.poster import FADED_PATHS
from cubing_algs.display.gl.poster import SMALLEST_TILE
from cubing_algs.display.gl.poster import Box
from cubing_algs.display.gl.poster import Tracer
from cubing_algs.display.gl.poster import Tracing
from cubing_algs.display.gl.poster import inverse_rows
from cubing_algs.display.gl.poster import next_side
from cubing_algs.display.gl.poster import pack_tables
from cubing_algs.display.gl.poster import piece_box
from cubing_algs.display.gl.poster import share_paths
from cubing_algs.display.gl.poster import sort_boxes
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scene import shown_colors
from cubing_algs.display.gl.shapes import pressed
from cubing_algs.display.gl.shapes import twisted
from cubing_algs.display.gl.staging import Shot
from cubing_algs.display.gl.staging import expose
from cubing_algs.display.gl.staging import paint
from cubing_algs.display.gl.trails import trace
from cubing_algs.display.gl.transforms import Mat4
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.viewer import Stage
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.options import DRAWINGS
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import POSTER
from cubing_algs.display.options import SCENERIES
from cubing_algs.display.options import SHAPES
from cubing_algs.display.options import WindowOptions
from cubing_algs.tests.test_display_gl_staging import furthest
from cubing_algs.tests.test_display_gl_staging import split
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.vcube import VCube

SIDE = 64

# The alpha of what hides the background.
OPAQUE = 255

# How long a tile takes when there is time for more, and when there is not.
QUICK = 1e-6
SLOW = 0.5
PLAIN = Presentation(image_size=SIDE)
DAY = replace(PLAIN, scenery=SCENERIES['day'])

EPSILON = 1e-9


class TestShare(TestCase):
    """Tests for what is spent on a picture."""

    def test_nothing_is_spent_in_real_time(self) -> None:
        """Test that only a poster is given samples."""
        self.assertIsNone(share_paths('realtime', 64))
        self.assertEqual(share_paths(POSTER, 64), Tracing(64))

    def test_moments_share_the_samples(self) -> None:
        """Test that no two moments of a picture draw the same ones."""
        self.assertEqual(
            [share_paths(POSTER, 10, number, 3) for number in range(3)],
            [Tracing(4, 0), Tracing(4, 4), Tracing(4, 8)],
        )


class TestTables(TestCase):
    """Tests for the pieces as the program is told them."""

    def test_the_inverse_brings_a_point_back(self) -> None:
        """Test the rows of a matrix turning, moving and scaling."""
        matrix = (
            Mat4.translation(Vec3(1.0, -2.0, 0.5))
            @ Mat4.rotation_x(0.7) @ Mat4.rotation_y(-1.1) @ Mat4.scaling(0.4)
        )
        point = Vec3(0.3, 0.2, -0.9)
        seen = matrix.transform_point(point)

        for row, expected in zip(inverse_rows(matrix), point, strict=True):
            self.assertAlmostEqual(
                Vec3(*row[:3]).dot(seen) + row[3], expected,
            )

    def test_a_flat_piece_is_left_out(self) -> None:
        """Test that a piece shrunk to nothing is nowhere to be met."""
        self.assertEqual(inverse_rows(Mat4.scaling(0.0)), ())

        scene = build_scene(VCube())
        flat = replace(scene, instances=(
            replace(scene.instances[0], model=Mat4.scaling(0.0)),
        ))

        self.assertEqual(pack_tables(flat, Mat4.identity()), (b'', b''))

    def test_a_box_holds_its_piece(self) -> None:
        """Test that no point of a piece is out of its box, bent or not."""
        for shape in SHAPES.values():
            geometry = replace(PLAIN, shape=shape).geometry(3)
            scene = build_scene(VCube(), geometry=geometry)

            for instance in scene.instances:
                box = piece_box(scene, instance, instance.model)

                for vertex in geometry.mesh.vertices:
                    home = instance.cubie.center
                    local = vertex.position

                    if shape.deformed:
                        local = pressed(home + local, shape) - home

                    point = instance.model.transform_point(local)

                    if shape.deformed:
                        point = twisted(point, shape)

                    self.assertTrue(all(
                        low - EPSILON <= value <= high + EPSILON
                        for low, value, high in zip(
                            box.low, point, box.high, strict=True,
                        )
                    ), (shape.name, instance.cubie))

    def test_every_piece_is_reached_through_its_boxes(self) -> None:
        """Test the order the boxes are read in, missed or not."""
        scene = build_scene(VCube(size=4))
        boxes = [
            piece_box(scene, instance, instance.model)
            for instance in scene.instances
        ]
        nodes = sort_boxes(boxes)

        self.assertEqual(len(nodes), 2 * len(boxes) - 1)
        self.assertEqual(
            sorted(number for _, _, number in nodes if number >= 0),
            list(range(len(boxes))),
        )

        for place, (box, following, _) in enumerate(nodes):
            self.assertGreater(following, place)

            for held, _, _ in nodes[place:following]:
                self.assertEqual(
                    Box.around((*box, *held)), box,
                )

        self.assertEqual(nodes[0][1], len(nodes))

    def test_no_piece_has_no_box(self) -> None:
        """Test that a cube with no piece at all is told as such."""
        self.assertEqual(sort_boxes([]), [])


class TestTiles(TestCase):
    """Tests for how a picture is cut."""

    def test_the_side_follows_the_time(self) -> None:
        """Test that a tile shrinks as needed, and grows with care."""
        self.assertEqual(next_side(100, 0.04, 0.01), 50)
        self.assertEqual(next_side(100, 0.0, 0.01), 150)
        self.assertEqual(next_side(8, 1.0, 0.01), SMALLEST_TILE)

    def test_tiles_cover_every_sample_once(self) -> None:
        """Test that no pixel is left out, whatever the time tiles take."""
        for longest in (QUICK, SLOW):
            tracer = Tracer(mock.Mock())
            drawn = [0] * (100 * 70)

            for path, (left, top, width, height) in tracer.cut(
                    (100, 70), Tracing(3, 5),
            ):
                tracer.longest = longest
                self.assertIn(path, (5, 6, 7))

                for row in range(top, top + height):
                    for column in range(left, left + width):
                        drawn[row * 100 + column] += 1

            with self.subTest(longest=longest):
                self.assertEqual(set(drawn), {3})
                self.assertEqual(tracer.done, 3)
                self.assertEqual(tracer.side, 100 if longest == QUICK else 8)

    def test_a_strip_does_not_bring_a_long_tile_back(self) -> None:
        """Test that a side found too long is not taken up again."""
        tracer = Tracer(mock.Mock())
        tracer.side = 100
        sides = []

        for _, (_, _, width, height) in tracer.cut((100, 100), Tracing(6)):
            tracer.longest = max(
                tracer.longest, 2 * poster.TILE_TIME * width * height / 10_000,
            )
            sides.append(width)

        self.assertEqual(sides.count(100), 1)

    def test_nothing_is_drawn_before_a_picture_begins(self) -> None:
        """Test that a tracer with no sum has nothing to add to."""
        pipeline = mock.Mock()
        tracer = Tracer(pipeline)
        tracer.add({}, 0.0)

        pipeline.cover.assert_not_called()
        self.assertEqual(tracer.done, 0)


class PosterTestCase(StudioTestCase):
    """What the tests drawing on the GPU share."""

    pipeline: ClassVar[Pipeline]

    @classmethod
    def setUpClass(cls) -> None:
        """Build what every picture is drawn with, once."""
        super().setUpClass()
        cls.pipeline = Pipeline(cls.context)
        cls.addClassCleanup(cls.context.release)
        cls.addClassCleanup(cls.pipeline.release)

    @classmethod
    def tearDownClass(cls) -> None:
        """Leave the context to what is cleaned up after."""

    def picture(
            self,
            presentation: Presentation,
            paths: int = 16,
            scene: Scene | None = None,
            *,
            see_through: bool = False,
    ) -> bytes:
        """
        Draw a picture whose light is followed.

        Args:
            presentation: The picture to make.
            paths: How many samples a pixel is given, zero for real time.
            scene: What is in it, a solved cube when left out.
            see_through: Whether it is laid over a desktop.

        Returns:
            Its pixels, bottom row first.

        """
        scene = scene or build_scene(
            VCube(), presentation.colors, presentation.geometry(3),
        )
        renderer = Renderer.create(self.context, scene.geometry)
        self.addCleanup(renderer.release)
        target = self.pipeline.aside('image', presentation.size)
        target.use()
        expose(self.pipeline, renderer, [Shot(
            scene, presentation.camera(scene.geometry.radius),
            presentation.look, material=presentation.material,
            scenery=presentation.scenery, drawing=presentation.drawing,
            tracing=Tracing(paths) if paths else None,
            see_through=see_through,
        )], straight=True)

        return target.read()


def mean(pixels: bytes, channel: int) -> float:
    """
    Average a channel over a picture.

    Args:
        pixels: The rows of the picture.
        channel: The number of the channel.

    Returns:
        Its mean, out of 255.

    """
    values = pixels[channel::COLOR_CHANNELS]

    return sum(values) / len(values)


class TestPoster(PosterTestCase):
    """Tests for what is seen in a poster."""

    def test_the_cube_is_the_one_drawn_in_real_time(self) -> None:
        """Test that neither the framing nor the colors move."""
        for shape in SHAPES.values():
            for look in (PLAIN.look, CLASSIC_LOOK):
                presentation = replace(PLAIN, shape=shape, look=look)
                live = split(self.picture(presentation, 0))
                traced = split(self.picture(presentation))

                # Along an outline the two smooth it their own way
                wrong = sum(
                    abs(one[3] - other[3]) > 128
                    for one, other in zip(live, traced, strict=True)
                )
                hues = [
                    max(range(3), key=one.__getitem__)
                    == max(range(3), key=other.__getitem__)
                    for one, other in zip(live, traced, strict=True)
                    if one[3] == other[3] == 255
                    and max(one[:3]) - min(one[:3]) > 90
                ]

                with self.subTest(shape=shape.name, look=look.shading):
                    self.assertLess(wrong, len(live) / 200)
                    self.assertGreater(sum(hues), 0.97 * len(hues))

    def test_the_same_picture_comes_out_twice(self) -> None:
        """Test that nothing is random, nor depends on the tiles."""
        presentation = replace(DAY, material=MATERIALS['glass'])
        first = self.picture(presentation, 4)

        with mock.patch.object(poster, 'FIRST_TILE', 24), mock.patch.object(
                poster, 'next_side', lambda side, *_: side - 3,
        ):
            self.pipeline.tracer = None
            second = self.picture(presentation, 4)

        self.assertEqual(first, second)

    def test_glass_bends_what_is_behind_it(self) -> None:
        """Test that glass is no longer the drawing of it."""
        presentation = replace(DAY, material=MATERIALS['glass'])

        self.assertGreater(
            furthest(self.picture(presentation, 0), self.picture(presentation)),
            60,
        )

    def test_the_background_is_left_transparent(self) -> None:
        """Test what covers a page, the cube with no scenery."""
        for name in ('stickerless', 'glass', 'hologram'):
            pixels = split(self.picture(
                replace(PLAIN, material=MATERIALS[name]),
            ))
            middle = pixels[SIDE * SIDE // 2 + SIDE // 2]

            with self.subTest(material=name):
                # What shines spills a little of it up to the corners
                self.assertLess(pixels[0][3], 40)
                self.assertGreater(middle[3], 100)

                if name == 'stickerless':
                    self.assertEqual(pixels[0], bytes(4))
                    self.assertEqual(middle[3], 255)
                elif name == 'glass':
                    self.assertLess(
                        min(pixel[3] for pixel in pixels if pixel[3] > 128),
                        250,
                    )

    def test_a_ground_is_the_color_of_its_scenery(self) -> None:
        """Test that away from the cube both qualities agree."""
        for name in ('day', 'night', 'red'):
            presentation = replace(PLAIN, scenery=SCENERIES[name])
            live = split(self.picture(presentation, 0))
            traced = split(self.picture(presentation))

            with self.subTest(scenery=name):
                self.assertLessEqual(furthest(live[-1], traced[-1]), 2)
                self.assertEqual({pixel[3] for pixel in traced}, {255})

    def test_a_backdrop_is_the_same_in_both_qualities(self) -> None:
        """Test that a room and space are drawn alike around the cube."""
        for name in ('training', 'training-dark', 'space'):
            for rotation in ('y45x-34', 'y45x40'):
                presentation = replace(
                    PLAIN, scenery=SCENERIES[name], rotation=rotation,
                )
                live = split(self.picture(presentation, 0))
                traced = split(self.picture(presentation))

                with self.subTest(scenery=name, rotation=rotation):
                    self.assertLessEqual(
                        furthest(
                            b''.join(live[-SIDE:]), b''.join(traced[-SIDE:]),
                        ), 2,
                    )

    def test_a_backdrop_is_seen_through_glass(self) -> None:
        """Test that a piece of glass shows what is behind it."""
        glass = replace(PLAIN, material=MATERIALS['glass'])
        dark, light = (
            split(self.picture(replace(glass, scenery=replace(
                SCENERIES['training'], ground=color, ink=color, mark=color,
            ), rotation='y45x40'), 32))
            for color in ('#101010', '#f0f0f0')
        )
        middle = SIDE // 2 * (SIDE + 1)

        self.assertGreater(sum(light[middle][:3]), sum(dark[middle][:3]) + 30)

    def test_a_cube_darkens_its_ground(self) -> None:
        """Test that a shadow falls, and none of what is made of light."""
        solid = split(self.picture(DAY, 64))
        empty = split(self.picture(
            DAY, 64, replace(
                build_scene(VCube(), PLAIN.colors, PLAIN.geometry(3)),
                instances=(),
            ),
        ))
        foot = SIDE // 2 + SIDE * 6

        self.assertLess(sum(solid[foot][:3]), sum(empty[foot][:3]) - 10)

    def test_the_desktop_is_seen_through_the_ground(self) -> None:
        """Test that a window with no background only shows a shadow."""
        for name in ('stickerless', 'glass'):
            pixels = split(self.picture(
                replace(DAY, material=MATERIALS[name]), see_through=True,
            ))

            with self.subTest(material=name):
                self.assertLess(pixels[-1][3], 10)
                self.assertGreater(
                    max(pixel[3] for pixel in pixels), 200,
                )

    def test_what_shines_lights_the_ground(self) -> None:
        """Test that neon shows on a ground too dark to show anything."""
        night = replace(PLAIN, scenery=SCENERIES['night'])

        for name in ('neon', 'hologram'):
            lit = split(self.picture(
                replace(night, material=MATERIALS[name]), 32,
            ))
            dark = split(self.picture(night, 32))
            foot = SIDE // 8 + SIDE * 14

            with self.subTest(material=name):
                self.assertGreater(sum(lit[foot][:3]), sum(dark[foot][:3]))

    def test_no_edge_is_missed_from_afar(self) -> None:
        """
        Test that a rounding is met hundreds of pieces away.

        Solved from the camera, it was lost in the squares of the distance:
        the light went through the edges.
        """
        plain, traced = (
            self.picture(Presentation(image_size=96, distance=300.0), paths)
            for paths in (0, 4)
        )
        row = 96 * COLOR_CHANNELS
        inside = [
            place for place in range(
                row + 2 * COLOR_CHANNELS - 1, len(plain) - row, COLOR_CHANNELS,
            )
            if all(
                plain[place + step] == OPAQUE
                for step in (0, -COLOR_CHANNELS, COLOR_CHANNELS, -row, row)
            )
        ]

        self.assertGreater(len(inside), 4000)
        self.assertEqual({traced[place] for place in inside}, {OPAQUE})

    def test_every_size_is_drawn(self) -> None:
        """Test the cubes with no core, and the ones with many pieces."""
        for size in (2, 7):
            for name in ('stickerless', 'glass', 'hologram'):
                presentation = replace(PLAIN, material=MATERIALS[name])
                scene = build_scene(
                    VCube(size=size), presentation.colors,
                    presentation.geometry(size),
                )
                pixels = self.picture(presentation, 2, scene)

                with self.subTest(size=size, material=name):
                    self.assertGreater(mean(pixels, 3), 40)

    def test_flat_tones_have_no_light_to_follow(self) -> None:
        """Test that a drawing in flat tones is the same in both."""
        for name in ('comic', 'blueprint', 'pixel'):
            presentation = replace(PLAIN, drawing=DRAWINGS[name])

            with self.subTest(drawing=name):
                self.assertLessEqual(furthest(
                    self.picture(presentation, 0),
                    self.picture(presentation, 1),
                ), 1)

    def test_trails_alone_are_no_cube(self) -> None:
        """Test that a fingerprint is the same in both."""
        cube = VCube()
        scene = replace(
            build_scene(cube, PLAIN.colors, PLAIN.geometry(3)),
            instances=(), hidden=True,
            trails=trace('R U', shown_colors(cube, PLAIN.colors, ''), 3),
        )

        self.assertEqual(
            self.picture(PLAIN, 0, scene), self.picture(PLAIN, 1, scene),
        )

    def test_an_interrupted_picture_gives_everything_back(self) -> None:
        """Test that Ctrl-C lands where it was, and leaves nothing."""
        pipeline = Pipeline(self.context)
        renderer = Renderer.create(self.context, PLAIN.geometry(3))
        self.addCleanup(renderer.release)
        target = OffscreenTarget.create(self.context, PLAIN.size, 0)
        self.addCleanup(target.release)
        target.use()
        scene = build_scene(VCube(), PLAIN.colors, PLAIN.geometry(3))
        cover = Pipeline.cover

        def interrupt(
                passes: Pipeline, name: str, values: dict[str, object],
                **options: bool,
        ) -> None:
            """
            Draw a few tiles, then behave as Ctrl-C does.

            Raises:
                KeyboardInterrupt: On the third sample.

            """
            if values.get('sample_index') == 2:
                raise KeyboardInterrupt

            cover(passes, name, values, **options)

        with (
                mock.patch.object(Pipeline, 'cover', interrupt),
                self.assertRaises(KeyboardInterrupt),
        ):
            paint(pipeline, renderer, Shot(
                scene, PLAIN.camera(scene.geometry.radius),
                tracing=Tracing(4),
            ))

        self.assertIs(self.context.fbo, target.framebuffer)
        self.assertEqual(self.context.viewport, (0, 0, SIDE, SIDE))

        tracer = cast('Tracer', pipeline.tracer)
        pipeline.release()

        self.assertIsNone(pipeline.tracer)
        self.assertIsNone(tracer.sums)
        self.assertEqual((tracer.layers, tracer.tables), ((), ()))


class TestWindow(PosterTestCase):
    """Tests for a window left alone, then moved again."""

    def open(self, **options: str | float) -> Viewer:
        """
        Open a viewer on a framebuffer standing for its window.

        Args:
            options: What it is built with.

        Returns:
            The viewer, its stage attached.

        """
        viewer = Viewer.from_options(VCube(), cast(
            'WindowOptions', {'quality': POSTER, **options},
        ))
        target = OffscreenTarget.create(self.context, (SIDE, SIDE), 0)
        self.addCleanup(target.release)
        viewer.attach(Stage.attach(
            self.context, viewer.geometry, (SIDE, SIDE), target.framebuffer,
        ))
        self.addCleanup(viewer.detach)
        viewer.resize((SIDE, SIDE))

        return viewer

    @staticmethod
    def seen(viewer: Viewer, frames: int = 1) -> bytes:
        """
        Let frames go by, and read the last one.

        Args:
            viewer: The viewer.
            frames: How many of them.

        Returns:
            The pixels of the window.

        """
        for _ in range(frames):
            viewer.frame(1 / 60)

        return viewer.require_stage().framebuffer.read(
            components=COLOR_CHANNELS,
        )

    @staticmethod
    def tracer(viewer: Viewer) -> Tracer:
        """
        Give what refines the picture of a window.

        Args:
            viewer: The viewer.

        Returns:
            Its tracer.

        """
        return cast('Tracer', viewer.require_stage().pipeline.tracer)

    def refined(self, viewer: Viewer, paths: int) -> bytes:
        """
        Leave a window alone until enough of its samples are drawn.

        Args:
            viewer: The viewer.
            paths: How many samples are waited for.

        Returns:
            The pixels of the window.

        """
        pixels = self.seen(viewer)
        frames = 1

        while self.tracer(viewer).done < paths:
            self.assertLess(frames, 2000, 'The picture never gets there')
            pixels = self.seen(viewer)
            frames += 1

        return pixels

    def test_a_still_cube_is_refined_and_a_moving_one_is_not(self) -> None:
        """Test the way there, step by step, and the way back."""
        viewer = self.open(scenery='day')
        live = self.seen(viewer)
        self.assertEqual(self.tracer(viewer).done, 0)

        # No jump: the first samples hardly weigh
        steps = [live, self.seen(viewer)]
        steps.extend(
            self.refined(viewer, paths)
            for paths in (FADED_PATHS // 2, FADED_PATHS, 2 * FADED_PATHS)
        )
        gaps = [
            abs(mean(one, 1) - mean(other, 1))
            for one, other in pairwise(steps)
        ]

        self.assertLess(gaps[0], 1.0)
        self.assertLess(max(gaps), 12.0)
        self.assertGreater(furthest(live, steps[-1]), 20)

        viewer.drag(40.0, 0.0)
        moved = self.seen(viewer)
        viewer.presentation = replace(viewer.presentation, quality='realtime')

        self.assertEqual(moved, self.seen(viewer))

    def test_a_settled_picture_costs_no_sample(self) -> None:
        """Test that a window stops working once its picture is done."""
        viewer = self.open()

        with mock.patch.object(poster, 'WINDOW_PATHS', FADED_PATHS):
            settled = self.refined(viewer, FADED_PATHS)
            self.assertEqual(self.seen(viewer, 3), settled)
            self.assertEqual(self.tracer(viewer).done, FADED_PATHS)

    def test_a_turning_layer_is_drawn_in_real_time(self) -> None:
        """Test a cube playing a move, through an open shutter too."""
        for shutter in (0.0, 0.5):
            viewer = self.open(shutter=shutter)
            self.seen(viewer, 3)
            drawn = self.tracer(viewer)
            viewer.push('R')
            before = drawn.done
            self.seen(viewer, 4)

            with self.subTest(shutter=shutter):
                self.assertEqual(drawn.done, before)

    def test_living_materials_keep_moving(self) -> None:
        """Test that what never stands still is never refined."""
        viewer = self.open(material='lava')
        self.seen(viewer, 4)

        self.assertIsNone(self.tracer(viewer).key)

    def test_another_material_is_refined_in_its_turn(self) -> None:
        """Test that a program just compiled takes no picture for its own."""
        viewer = self.open()
        plain = viewer.presentation

        with mock.patch.object(poster, 'WINDOW_PATHS', FADED_PATHS):
            first = self.refined(viewer, FADED_PATHS)

            for name in ('marble', 'hologram'):
                viewer.presentation = replace(
                    plain, material=MATERIALS[name],
                )
                self.seen(viewer)
                viewer.presentation = plain

                with self.subTest(material=name):
                    self.assertEqual(self.refined(viewer, FADED_PATHS), first)

    def test_axes_are_shown_in_a_poster(self) -> None:
        """Test that the axes come and go with the picture still."""
        for name in ('stickerless', 'hologram'):
            viewer = self.open(material=name)

            with mock.patch.object(poster, 'WINDOW_PATHS', FADED_PATHS):
                bare = self.refined(viewer, FADED_PATHS)
                viewer.show_axes = True
                shown = self.seen(viewer)

            with self.subTest(material=name):
                self.assertGreater(furthest(bare, shown), 60)
                self.assertEqual(self.tracer(viewer).done, FADED_PATHS)

    def test_a_screenshot_is_a_whole_poster(self) -> None:
        """Test that a screenshot does not wait for the window."""
        viewer = self.open()

        self.assertEqual(
            viewer.tracing(0, 1, live=False), Tracing(poster.IMAGE_PATHS),
        )
        self.assertEqual(
            viewer.tracing(1, 2, live=False),
            Tracing(poster.IMAGE_PATHS // 2, poster.IMAGE_PATHS // 2),
        )
        self.assertIsNone(viewer.tracing(1, 2, live=True))

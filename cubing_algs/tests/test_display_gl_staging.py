"""
Tests for the ground, the halo, and what is seen through.

What is checked is what holds whatever the taste: a ground never hides a
cube, a halo is right over any background, light adds up in any order.
"""
from contextlib import ExitStack
from dataclasses import replace
from itertools import product
from itertools import starmap
from typing import ClassVar
from unittest import mock

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.poster import Tracing
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scene import shown_colors
from cubing_algs.display.gl.staging import Shot
from cubing_algs.display.gl.staging import draw_calls
from cubing_algs.display.gl.staging import expose
from cubing_algs.display.gl.staging import paint
from cubing_algs.display.gl.trails import trace
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.uniforms import Framing
from cubing_algs.display.gl.viewer import Stage
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.look import STUDIO_LOOK
from cubing_algs.display.options import DRAWINGS
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SCENERIES
from cubing_algs.display.options import SHAPES
from cubing_algs.tests.test_display_gl_studio import FRONT
from cubing_algs.tests.test_display_gl_studio import TOP
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.tests.test_display_gl_studio import pixel_at
from cubing_algs.vcube import VCube

DAY = Presentation(image_size=96, scenery=SCENERIES['day'])

# The orbit the camera is taken around: all the way, over and under.
YAWS = range(0, 360, 45)
PITCHES = (-90, -60, -30, -10, -3, 0, 3, 10, 30, 60, 90)

# What the masks of the first two layers and of the last one leave.
UP_DIM = '0' * 9 + '1' * 45

SHINING = ('neon', 'hologram', 'lava', 'galaxy')


def split(pixels: bytes) -> list[bytes]:
    """
    Cut a picture into its pixels.

    Args:
        pixels: The rows of the picture.

    Returns:
        The four channels of each.

    """
    return [
        pixels[start:start + COLOR_CHANNELS]
        for start in range(0, len(pixels), COLOR_CHANNELS)
    ]


def furthest(first: bytes, second: bytes) -> int:
    """
    Measure the largest difference between two series of channels.

    Args:
        first: The first ones.
        second: The second ones.

    Returns:
        How far the two furthest are, out of 255.

    """
    return max(
        abs(one - other) for one, other in zip(first, second, strict=True)
    )


class TestGround(StudioTestCase):
    """Tests for the ground a cube stands on."""

    renderer: ClassVar[Renderer]
    pipeline: ClassVar[Pipeline]

    @classmethod
    def setUpClass(cls) -> None:
        """Build what every picture is drawn with, once."""
        super().setUpClass()
        cls.renderer = Renderer.create(cls.context, DAY.geometry(3))
        cls.pipeline = Pipeline(cls.context)
        cls.addClassCleanup(cls.context.release)
        cls.addClassCleanup(cls.pipeline.release)
        cls.addClassCleanup(cls.renderer.release)

    @classmethod
    def tearDownClass(cls) -> None:
        """Leave the context to what is cleaned up after."""

    def picture(self, presentation: Presentation, scene: Scene) -> list[bytes]:
        """
        Draw a scene, as ``render_scene()`` does.

        Args:
            presentation: The picture to make.
            scene: What is in it.

        Returns:
            Its pixels, bottom row first.

        """
        size = presentation.size
        target = self.pipeline.aside('image', size)
        target.use()
        paint(self.pipeline, self.renderer, Shot(
            scene, presentation.camera(scene.geometry.radius),
            presentation.look, material=presentation.material,
            scenery=presentation.scenery,
        ), straight=True)

        return split(target.read())

    def check_orbit(self, moves: str, spread: float = 0.0) -> None:
        """
        Go around a cube, and look for anything standing in front of it.

        The cube alone says where it is and what it looks like: wherever
        it covers a pixel, that pixel is to be the same with a ground.

        Args:
            moves: What is being played, stopped halfway.
            spread: How far open the cube is.

        """
        water = replace(DAY, scenery=SCENERIES['water'], image_size=64)
        bare = replace(water, scenery=replace(water.scenery, ground=''))
        animation = Animation(VCube(), moves, water)
        scene = animation.advance(animation.duration / 2).exploded(spread)
        plain = None

        for yaw, pitch in product(YAWS, PITCHES):
            rotation = f'y{ yaw }x{ pitch }'
            grounded = self.picture(replace(water, rotation=rotation), scene)
            alone = self.picture(replace(bare, rotation=rotation), scene)
            around = {
                over
                for over, cube in zip(grounded, alone, strict=True)
                if not cube[3]
            }
            plain = plain or grounded[-1]

            with self.subTest(moves=moves, rotation=rotation):
                self.assertLessEqual(
                    max(
                        furthest(*pair)
                        for pair in zip(grounded, alone, strict=True)
                        if pair[1][3] == 255
                    ),
                    2,
                )

                # From above there is something to be seen of the ground,
                # and from below nothing at all: the camera is under it
                # from ten degrees on
                if pitch >= 10:
                    self.assertEqual(around, {plain})
                elif pitch in {-10, -30, -60}:
                    self.assertGreater(len(around), 50)

    def test_an_orbit_never_shows_it_over_a_still_cube(self) -> None:
        """Test every side of a cube standing on it."""
        self.check_orbit('')

    def test_an_orbit_never_shows_it_over_a_turning_layer(self) -> None:
        """Test every side of a cube whose corners go below it."""
        self.check_orbit('R')

    def test_an_orbit_never_shows_it_over_an_open_cube(self) -> None:
        """Test every side of a cube thrown open."""
        self.check_orbit('F', 0.35)

    def test_every_scenery_takes_every_material(self) -> None:
        """Test the cube and the background, under both lightings."""
        geometry = DAY.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)
        target = OffscreenTarget.create(self.context, (48, 48), samples=0)
        self.addCleanup(target.release)

        for scenery in SCENERIES.values():
            backgrounds = set()
            picture = replace(DAY, scenery=scenery, image_size=48)

            for material, look in product(
                    MATERIALS.values(), (STUDIO_LOOK, CLASSIC_LOOK),
            ):
                target.use()
                paint(pipeline, renderer, Shot(
                    build_scene(VCube(), '', geometry),
                    picture.camera(geometry.radius), look,
                    material=material, scenery=scenery,
                ), straight=True)
                pixels = target.read()
                backgrounds.add(pixels[-COLOR_CHANNELS:])

                with self.subTest(
                        scenery=scenery.name, material=material.name,
                        look=look.shading,
                ):
                    self.assertGreater(
                        sum(pixel_at(pixels, TOP, picture)[:3]), 60,
                    )
                    self.assertGreater(pixel_at(pixels, TOP, picture)[3], 100)

            with self.subTest(scenery=scenery.name):
                self.assertEqual(len(backgrounds), 1)
                self.assertEqual(
                    backgrounds.pop()[3], 255 if scenery.opaque else 0,
                )

    def test_a_backdrop_is_seen_from_everywhere(self) -> None:
        """Test that it stays where its ground is gone, and is opaque."""
        scene = build_scene(VCube(), DAY.colors, DAY.geometry(3))
        plain = replace(DAY, scenery=SCENERIES['day'], rotation='y45x40')
        flat = self.picture(plain, scene)

        self.assertEqual(flat[0], flat[-1])

        for name in ('training', 'training-dark', 'space'):
            for rotation in ('', 'y45x-34', 'x-90', 'y45x40', 'x90'):
                pixels = self.picture(replace(
                    DAY, scenery=SCENERIES[name], rotation=rotation,
                    image_size=128,
                ), scene)
                edge = pixels[:1024] + pixels[-1024:]

                with self.subTest(scenery=name, rotation=rotation):
                    self.assertEqual({pixel[3] for pixel in pixels}, {255})
                    self.assertGreater(len(set(edge)), 3)

    def test_a_cube_floats_in_space(self) -> None:
        """Test that nothing is lit nor reflected under it."""
        scene = build_scene(VCube(), DAY.colors, DAY.geometry(3))
        shiny = replace(SCENERIES['space'], shine=1.0)

        self.assertEqual(
            self.picture(replace(DAY, scenery=shiny), scene),
            self.picture(replace(DAY, scenery=SCENERIES['space']), scene),
        )

    def test_a_ground_may_be_laid_in_space(self) -> None:
        """Test that a ground asked for in the void is drawn there."""
        scene = build_scene(VCube(), DAY.colors, DAY.geometry(3))
        landed = replace(SCENERIES['space'], ground='#b9c4cf')
        void, moon = (
            self.picture(replace(DAY, scenery=scenery), scene)
            for scenery in (SCENERIES['space'], landed)
        )
        foot = DAY.image_size * 8 + DAY.image_size // 2

        self.assertGreater(sum(moon[foot][:3]), sum(void[foot][:3]) + 100)

    def test_the_shadow_and_the_reflection_are_there(self) -> None:
        """Test what the ground is made of, one term after the other."""
        scene = build_scene(VCube(), DAY.colors, DAY.geometry(3))
        dull = replace(DAY.scenery, shine=0.0)
        unlit = replace(DAY.material, shadow=0.0)
        shaded, nothing = (
            self.picture(
                replace(DAY, scenery=dull, material=material), scene,
            )
            for material in (DAY.material, unlit)
        )

        self.assertGreater(
            sum(
                sum(clear) - sum(dark) > 30
                for dark, clear in zip(shaded, nothing, strict=True)
            ),
            200,
        )
        self.assertGreater(
            max(starmap(
                furthest, zip(self.picture(DAY, scene), shaded, strict=True),
            )),
            10,
        )

    def test_the_edge_of_a_shadow_is_soft(self) -> None:
        """Test that a shadow goes away little by little."""
        picture = replace(
            DAY, image_size=192, rotation='y35x-80',
            scenery=replace(DAY.scenery, shine=0.0),
        )
        pixels = self.picture(
            picture, build_scene(VCube(), picture.colors, picture.geometry(3)),
        )
        plain = pixels[-1][2]
        row = [pixel[2] for pixel in pixels[150 * 192:151 * 192]]

        self.assertGreater(
            len({value for value in row if value < plain}), 8,
        )

    def test_a_reflection_is_no_brighter_than_the_cube(self) -> None:
        """Test that no material shines more in the ground than on it."""
        ground = replace(DAY.scenery, ground='#000000', shine=1.0)

        for name in ('stickerless', 'metal', 'iridescent'):
            seen = replace(DAY, material=MATERIALS[name], scenery=ground)
            scene = build_scene(VCube(), seen.colors, seen.geometry(3))
            # The sides of the cube, its top being reflected nowhere
            low = slice(DAY.image_size ** 2 * 45 // 100)
            grounded = self.picture(seen, scene)[low]
            alone = self.picture(
                replace(seen, scenery=replace(ground, ground='')), scene,
            )[low]
            cube, reflection = (
                sorted(
                    sum(pixel[:3])
                    for pixel, covered in zip(grounded, alone, strict=True)
                    if covered[3] == opacity
                )[-400:]
                for opacity in (255, 0)
            )

            with self.subTest(material=name):
                self.assertGreater(sum(reflection), 0.1 * sum(cube))
                self.assertLess(sum(reflection), sum(cube))

    def test_a_desktop_only_takes_the_shadow(self) -> None:
        """Test the ground of a window with nothing behind the cube."""
        geometry = DAY.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)
        target = OffscreenTarget.create(self.context, DAY.size, samples=0)
        self.addCleanup(target.release)
        target.use((0.0, 0.0, 0.0, 0.0))

        paint(pipeline, renderer, Shot(
            build_scene(VCube(), DAY.colors, geometry),
            DAY.camera(geometry.radius),
            material=replace(DAY.material, halo=0.0),
            scenery=replace(DAY.scenery, shine=0.0), see_through=True,
        ))
        pixels = split(target.read())
        shadow = [pixel for pixel in pixels if 0 < pixel[3] < 160]

        self.assertEqual(pixels[-1], b'\x00' * COLOR_CHANNELS)
        self.assertGreater(len(shadow), 200)
        # Nothing but black, which darkens whatever is under it
        self.assertLess(
            sorted(max(pixel[:3]) for pixel in shadow)[len(shadow) // 2], 3,
        )


class TestHalo(StudioTestCase):
    """Tests for the light spilling around a cube."""

    def test_only_what_shines_spills(self) -> None:
        """Test that a halo reaches further than the cube."""
        for name, material in MATERIALS.items():
            picture = replace(DAY, material=material, scenery=SCENERIES['none'])
            covered = sum(
                0 < pixel[3] < 255 for pixel in split(self.draw(picture))
            )

            with self.subTest(material=name):
                if name in SHINING:
                    self.assertGreater(covered, 1000)
                elif name != 'glass':
                    self.assertLess(covered, 1000)

    def test_a_halo_is_right_over_any_background(self) -> None:
        """Test that an image laid over a color is what a window shows."""
        for name, ground in product(SHINING, (0, 255)):
            picture = replace(
                DAY, material=MATERIALS[name], scenery=SCENERIES['none'],
            )
            geometry = picture.geometry(3)
            scene = build_scene(VCube(), picture.colors, geometry)
            renderer = Renderer.create(self.context, geometry)
            pipeline = Pipeline(self.context)
            target = OffscreenTarget.create(self.context, DAY.size, samples=0)
            target.use((ground / 255, ground / 255, ground / 255, 1.0))
            paint(pipeline, renderer, Shot(
                scene, picture.camera(geometry.radius), picture.look,
                material=picture.material,
            ))
            shown = target.read()

            for resource in (target, pipeline, renderer):
                resource.release()

            laid = bytes(
                round((color * alpha + ground * (255 - alpha)) / 255)
                for *colors, alpha in split(self.draw(picture))
                for color in (*colors, 255 if alpha else ground)
            )

            with self.subTest(material=name, ground=ground):
                self.assertLessEqual(
                    max(
                        furthest(one[:3], other[:3])
                        for one, other in zip(
                            split(shown), split(laid), strict=True,
                        )
                    ),
                    2,
                )

    def test_a_halo_ends_inside_the_picture(self) -> None:
        """Test that the border of an image cuts nothing one could see."""
        side = DAY.image_size

        for name in SHINING:
            pixels = split(self.draw(replace(
                DAY, material=MATERIALS[name], scenery=SCENERIES['none'],
            )))
            border = (
                pixels[:side] + pixels[-side:]
                + pixels[::side] + pixels[side - 1::side]
            )

            with self.subTest(material=name):
                self.assertLessEqual(max(pixel[3] for pixel in border), 3)

    def test_a_halo_is_the_same_share_of_any_picture(self) -> None:
        """Test that a larger picture has a halo as wide."""
        small, large = (
            sum(
                20 < pixel[3] < 200
                for pixel in split(self.draw(replace(
                    DAY, image_size=size, material=MATERIALS['neon'],
                    scenery=replace(SCENERIES['none'], fill=0.6),
                )))
            ) / size ** 2
            for size in (64, 256)
        )

        self.assertGreater(large, 0.02)
        self.assertAlmostEqual(small, large, delta=0.02)


class TestSeenThrough(StudioTestCase):
    """Tests for the cubes one looks into."""

    def test_the_order_of_the_pieces_does_not_matter(self) -> None:
        """Test that light is the same sum, whatever comes first."""
        picture = replace(
            DAY, material=MATERIALS['hologram'], scenery=SCENERIES['night'],
        )

        self.assertLessEqual(
            furthest(
                self.draw(picture),
                self.draw(picture, lambda scene: replace(
                    scene, instances=scene.instances[::-1],
                )),
            ),
            2,
        )

    def test_the_hidden_faces_are_seen(self) -> None:
        """Test that the back of a cube shows, unless it is solid."""
        for name, seen in (
                ('hologram', True), ('glass', True), ('stickerless', False),
        ):
            picture = replace(
                DAY, material=MATERIALS[name], scenery=SCENERIES['none'],
            )
            # The left side, which nothing solid ever shows from here
            hidden = replace(picture, mask='1' * 36 + '0' * 9 + '1' * 9)
            changed = sum(starmap(
                lambda one, other: furthest(one, other) > 10,
                zip(
                    split(self.draw(picture)), split(self.draw(hidden)),
                    strict=True,
                ),
            ))

            # A color shows along the outline, where a side is half seen
            with self.subTest(material=name):
                self.assertEqual(changed > 400, seen)

    def test_a_mask_is_read(self) -> None:
        """Test that a facelet put out is told from the ones around."""
        for name, look in product(
                ('neon', 'hologram', 'glass'), (STUDIO_LOOK, CLASSIC_LOOK),
        ):
            picture = replace(
                DAY, material=MATERIALS[name], look=look,
                scenery=SCENERIES['night'],
            )
            lit, dim = (
                self.draw(replace(picture, mask=mask))
                for mask in ('', UP_DIM)
            )

            with self.subTest(material=name, look=look.shading):
                self.assertLess(
                    sum(pixel_at(dim, TOP, picture)[:3]),
                    0.85 * sum(pixel_at(lit, TOP, picture)[:3]),
                )
                self.assertAlmostEqual(
                    sum(pixel_at(dim, FRONT, picture)[:3]),
                    sum(pixel_at(lit, FRONT, picture)[:3]),
                    delta=120,
                )

    def test_a_hole_is_a_hole(self) -> None:
        """Test that a piece taken away leaves nothing of itself."""
        # The corner of the top, the right and the front
        corner = '1' * 8 + '3' + '3' + '1' * 10 + '3' + '1' * 33
        place = Vec3(0.98, 0.98, 0.98)

        for name in ('hologram', 'glass'):
            picture = replace(
                DAY, material=MATERIALS[name], scenery=SCENERIES['night'],
            )
            whole, holed = (
                pixel_at(
                    self.draw(replace(picture, mask=mask)), place, picture,
                )
                for mask in ('', corner)
            )

            with self.subTest(material=name):
                self.assertNotEqual(whole, holed)

    def test_all_that_is_behind_glass_is_seen(self) -> None:
        """Test that the core and the near walls are there, not only told."""
        picture = replace(DAY, material=MATERIALS['glass'])
        module = 'cubing_algs.display.gl.renderer'

        for shape in ('cube', 'balls'):
            shaped = replace(picture, shape=SHAPES[shape])
            whole = self.draw(shaped)

            with self.subTest(shape=shape, without='core'), mock.patch.object(
                    Renderer, 'inner_core', return_value=None,
            ):
                self.assertNotEqual(whole, self.draw(shaped))

            with self.subTest(shape=shape, without='walls'), mock.patch(
                    f'{ module }.WALL_VEIL', 0.0,
            ):
                self.assertNotEqual(whole, self.draw(shaped))

    def test_what_hides_the_axes_is_not_seen(self) -> None:
        """Test that a cube only drawn for its depth leaves no color."""
        for name in ('stickerless', 'glass'):
            picture = replace(
                DAY, material=MATERIALS[name], shape=SHAPES['apart'],
            )
            geometry = picture.geometry(3)
            renderer = Renderer.create(self.context, geometry)
            target = OffscreenTarget.create(self.context, (64, 64), samples=0)
            target.use()
            renderer.draw_hiding(
                build_scene(VCube(), '', geometry),
                Framing.of(picture.camera(geometry.radius), IDENTITY),
                picture.material,
            )

            with self.subTest(material=name):
                self.assertFalse(any(target.framebuffer.read(components=4)))

            target.release()
            renderer.release()

    def test_a_small_cube_has_no_core(self) -> None:
        """Test that nothing is drawn where there is no room for it."""
        for size, name in product((2, 3), ('hologram', 'glass')):
            picture = replace(DAY, material=MATERIALS[name])
            geometry = picture.geometry(size)
            renderer = Renderer.create(self.context, geometry)
            target = OffscreenTarget.create(self.context, (16, 16), samples=0)
            target.use()
            renderer.draw(
                build_scene(VCube(size=size), '', geometry),
                picture.camera(geometry.radius), material=picture.material,
            )

            with self.subTest(size=size, material=name):
                self.assertEqual(renderer.heart is None, size < 3)

            target.release()
            renderer.release()

    def test_a_glass_cube_follows_the_window(self) -> None:
        """Test that what is behind it is drawn at the new size."""
        glass = replace(DAY, material=MATERIALS['glass'])
        geometry = glass.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)

        for size in ((32, 32), (48, 32)):
            target = OffscreenTarget.create(self.context, size, samples=0)
            self.addCleanup(target.release)
            target.use()
            paint(pipeline, renderer, Shot(
                build_scene(VCube(), '', geometry),
                glass.camera(geometry.radius),
                material=glass.material, scenery=glass.scenery,
            ))

            with self.subTest(size=size):
                self.assertEqual(
                    renderer.behind and renderer.behind.size, size,
                )
                self.assertEqual(pipeline.targets['cube'].size, size)


class TestDrawCalls(StudioTestCase):
    """Tests for the draw calls being the ones announced."""

    def test_they_are_counted_as_they_are_made(self) -> None:
        """Test the count of every material, scenery and drawing."""
        geometry = DAY.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)
        target = OffscreenTarget.create(self.context, (16, 16), samples=0)
        self.addCleanup(target.release)
        drawn = type(renderer.brush('depth').vertex_array)
        scene = build_scene(VCube(), '', geometry)
        camera = DAY.camera(geometry.radius)

        trails = trace('R', shown_colors(VCube()))

        for look, material, scenery, drawing, ribbons in product(
                (STUDIO_LOOK, CLASSIC_LOOK), MATERIALS.values(),
                (SCENERIES['none'], SCENERIES['day']), DRAWINGS.values(),
                (None, trails),
        ):
            target.use()

            with mock.patch.object(
                    drawn, 'render', autospec=True,
                    side_effect=drawn.render,
            ) as made:
                expose(pipeline, renderer, [Shot(
                    replace(scene, trails=ribbons), camera, look,
                    material=material, scenery=scenery, drawing=drawing,
                )])

            with self.subTest(
                    look=look.shading, material=material.name,
                    scenery=scenery.name, drawing=drawing.name,
                    trails=bool(ribbons),
            ):
                self.assertEqual(
                    made.call_count,
                    draw_calls(
                        look, material, scenery, drawing,
                        trails=bool(ribbons),
                    ),
                )


class TestStagedViewer(StudioTestCase):
    """Tests for a window with something around its cube."""

    def corner_of(self, background: tuple[float, ...]) -> tuple[bytes, bytes]:
        """
        Draw a frame of a cube on its ground.

        Args:
            background: What the window is cleared to.

        Returns:
            Its first and its last pixels.

        """
        viewer = Viewer(VCube(), scenery='day', window_size=(64, 48))
        target = self.context.simple_framebuffer((64, 48), COLOR_CHANNELS)
        self.addCleanup(target.release)
        stage = Stage.attach(
            self.context, viewer.geometry, viewer.window_size, target,
        )
        red, green, blue, alpha = background
        stage.background = (red, green, blue, alpha)
        viewer.attach(stage)
        self.addCleanup(viewer.detach)
        viewer.show_axes = True
        viewer.frame(0.0)
        pixels = target.read(components=COLOR_CHANNELS)

        return pixels[:COLOR_CHANNELS], pixels[-COLOR_CHANNELS:]

    def test_a_ground_covers_the_window(self) -> None:
        """Test that a window is filled, unless the desktop shows."""
        _, filled = self.corner_of((0.0, 0.0, 0.0, 1.0))
        _, clear = self.corner_of((0.0, 0.0, 0.0, 0.0))

        self.assertEqual(filled[3], 255)
        self.assertGreater(min(filled), 100)
        self.assertEqual(clear, b'\x00' * COLOR_CHANNELS)

    def test_the_report_counts_the_passes(self) -> None:
        """Test that a profile says what a ground costs."""
        viewer = Viewer(VCube(), scenery='day', window_size=(64, 48))
        target = self.context.simple_framebuffer((64, 48), COLOR_CHANNELS)
        self.addCleanup(target.release)
        viewer.attach(Stage.attach(
            self.context, viewer.geometry, viewer.window_size, target,
        ))
        self.addCleanup(viewer.detach)
        viewer.draw()

        self.assertEqual(viewer.profile().draw_calls, 9)

    def test_a_reset_leaves_room_for_the_ground(self) -> None:
        """Test that the framing found again is the one of the scenery."""
        viewer = Viewer(VCube(), scenery='day', window_size=(64, 48))
        framed = replace(viewer.camera)
        viewer.scroll(3.0)
        viewer.reset_camera()

        self.assertEqual(viewer.camera, framed)
        self.assertGreater(
            framed.fov, Viewer(VCube(), window_size=(64, 48)).camera.fov,
        )


class TestPartOfAWindow(StudioTestCase):
    """Tests for a picture landing beside another one."""

    def drawn(
            self,
            picture: Presentation,
            size: tuple[int, int],
            viewport: tuple[int, int, int, int],
    ) -> bytes:
        """
        Draw a cube in a part of a framebuffer.

        Args:
            picture: The picture to make.
            size: Width and height of the framebuffer.
            viewport: The part of it, as moderngl writes one.

        Returns:
            The pixels of that part.

        """
        geometry = picture.geometry(3)
        cube = VCube()
        scene = build_scene(cube, picture.colors, geometry)

        if picture.trails:
            scene = replace(scene, trails=trace(
                picture.trails, shown_colors(cube, picture.colors), 3,
            ))

        with ExitStack() as built:
            target = self.context.simple_framebuffer(size, COLOR_CHANNELS)
            built.callback(target.release)
            renderer = Renderer.create(self.context, geometry)
            built.callback(renderer.release)
            pipeline = Pipeline(self.context, limit=0)
            built.callback(pipeline.release)
            target.use()
            target.clear(0.2, 0.3, 0.4, 1.0)
            self.context.viewport = viewport
            budget = 60.0 if picture.quality == 'poster' else 0.0

            # A window is asked for the same picture until it is refined
            for _ in range(3 if budget else 1):
                expose(pipeline, renderer, [Shot(
                    scene, picture.camera(geometry.radius), picture.look,
                    material=picture.material, scenery=picture.scenery,
                    drawing=picture.drawing,
                    tracing=Tracing(2, budget=budget) if budget else None,
                )])

            self.assertEqual(self.context.viewport, viewport)

            return target.read(viewport, components=COLOR_CHANNELS)

    def test_it_is_the_one_drawn_alone(self) -> None:
        """Test that where a picture lands changes nothing to it."""
        side = 48
        plain = Presentation(image_size=side)
        day = replace(plain, scenery=SCENERIES['day'])
        pictures = {
            'plain': plain,
            'classic': replace(
                plain, look=CLASSIC_LOOK, material=MATERIALS['stickers'],
            ),
            'ground': day,
            'glass': replace(day, material=MATERIALS['glass']),
            'halo': replace(plain, material=MATERIALS['neon']),
            'trails': replace(plain, trails='R U'),
            'poster': replace(plain, quality='poster'),
            'poster ground': replace(day, quality='poster'),
        } | {
            name: replace(day, drawing=drawing)
            for name, drawing in DRAWINGS.items()
        }

        for name, picture in pictures.items():
            alone = self.drawn(picture, (side, side), (0, 0, side, side))
            beside = self.drawn(picture, (130, 90), (69, 31, side, side))

            with self.subTest(picture=name):
                self.assertGreater(len(set(split(alone))), 20)
                # The last bit of an edge may be rounded the other way
                self.assertLess(
                    sum(
                        furthest(*pair) > 2
                        for pair in zip(
                            split(alone), split(beside), strict=True,
                        )
                    ),
                    side,
                )


class TestTargets(StudioTestCase):
    """Tests for what the passes are kept in."""

    def drawn(self, picture: Presentation, *samples: int) -> bytes:
        """
        Draw a cube under one look after the other.

        Args:
            picture: The picture to make.
            samples: The samples of each look.

        Returns:
            The last picture.

        """
        geometry = picture.geometry(3)
        target = OffscreenTarget.create(self.context, DAY.size, samples=0)
        renderer = Renderer.create(self.context, geometry)
        pipeline = Pipeline(self.context)

        for resource in (target, renderer, pipeline):
            self.addCleanup(resource.release)

        for count in samples:
            target.use()
            paint(pipeline, renderer, Shot(
                build_scene(VCube(), picture.colors, geometry),
                picture.camera(geometry.radius),
                replace(picture.look, samples=count),
                material=picture.material, scenery=picture.scenery,
            ), straight=True)

        return target.read()

    def test_a_plain_cube_builds_none(self) -> None:
        """Test that the usual picture pays for nothing new."""
        geometry = DAY.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)
        target = OffscreenTarget.create(self.context, (16, 16), samples=0)
        self.addCleanup(target.release)
        target.use()
        paint(pipeline, renderer, Shot(
            build_scene(VCube(), '', geometry), DAY.camera(geometry.radius),
        ))

        self.assertEqual(pipeline.targets, {})
        self.assertEqual(set(pipeline.covers), {'tone'})

    def test_one_is_kept_until_its_size_changes(self) -> None:
        """Test that a pass is given the target it had."""
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)
        first = pipeline.aside('cube', (8, 8))

        self.assertIs(pipeline.aside('cube', (8, 8)), first)
        self.assertIsNot(pipeline.aside('mirror', (8, 8)), first)

        second = pipeline.aside('cube', (16, 8))

        self.assertIsNot(second, first)
        self.assertEqual(second.size, (16, 8))

    def test_a_look_changed_on_the_way_is_followed(self) -> None:
        """Test that nothing keeps the samples of the look before."""
        for name in ('stickerless', 'glass'):
            picture = replace(DAY, material=MATERIALS[name])
            sharp = self.drawn(picture, 0)

            with self.subTest(material=name):
                self.assertEqual(self.drawn(picture, 4, 0), sharp)
                self.assertNotEqual(self.drawn(picture, 4), sharp)

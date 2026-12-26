"""Tests for the ground of a cube: its place, its shadow, its reflection."""
import math
import unittest
from dataclasses import replace
from itertools import product

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scenery import Ground
from cubing_algs.display.gl.scenery import dimmed_look
from cubing_algs.display.gl.scenery import linear_color
from cubing_algs.display.gl.scenery import scenery_uniforms
from cubing_algs.display.gl.scenery import view_rays
from cubing_algs.display.gl.transforms import AXIS_X
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.look import STUDIO_LOOK
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SCENERIES
from cubing_algs.vcube import VCube

PLAIN = Presentation()

# How the whole cube is held: flat, then leaning on an edge and a corner.
HELD = (
    IDENTITY,
    Quat.from_axis_angle(AXIS_X, math.pi / 4),
    Quat.from_axis_angle(Vec3(1.0, 0.3, 0.4).normalized(), 0.8),
)


def lowest(scene: Scene, orientation: Quat) -> float:
    """
    Look for the lowest point of a cube, vertex after vertex.

    Args:
        scene: The cube.
        orientation: How it is held.

    Returns:
        Its height.

    """
    world = orientation.to_matrix()

    return min(
        (world @ instance.model).transform_point(vertex.position).y
        for instance in scene.instances
        for vertex in scene.geometry.mesh.vertices
    )


class TestGroundPlace(unittest.TestCase):
    """Tests for the height a ground is laid at."""

    def test_the_cube_stands_on_it(self) -> None:
        """Test that it touches a cube, whatever its size and its state."""
        for size, spread, orientation in product((2, 3, 5), (0.0, 0.35), HELD):
            scene = build_scene(
                VCube(size=size), '', PLAIN.geometry(size),
            ).exploded(spread)
            ground = Ground.under(scene, STUDIO_LOOK, orientation)

            with self.subTest(size=size, spread=spread, held=orientation):
                self.assertAlmostEqual(
                    ground.height, lowest(scene, orientation), delta=0.01,
                )

    def test_it_stays_put_when_a_layer_turns(self) -> None:
        """Test that a move does not make the cube hop."""
        animation = Animation(VCube(), 'R', PLAIN)
        still = Ground.under(animation.advance(0.0), STUDIO_LOOK)
        turning = animation.advance(animation.duration / 2)

        self.assertEqual(Ground.under(turning, STUDIO_LOOK), still)

    def test_an_emptied_cube_has_one(self) -> None:
        """Test that a cube whose pieces are all gone breaks nothing."""
        scene = build_scene(VCube(), '', PLAIN.geometry(3))

        self.assertEqual(
            Ground.under(scene.emptied(), STUDIO_LOOK),
            Ground.under(scene, STUDIO_LOOK),
        )


class TestGroundProjections(unittest.TestCase):
    """Tests for the two places a cube is drawn from for its ground."""

    def setUp(self) -> None:
        """Lay a ground under a cube."""
        self.scene = build_scene(VCube(), '', PLAIN.geometry(3))
        self.ground = Ground.under(self.scene, STUDIO_LOOK)

    def test_a_shadow_falls_along_the_light(self) -> None:
        """Test that a point and its shadow are drawn at one place."""
        light = Vec3(*STUDIO_LOOK.light_direction).normalized()

        for corner in product((-1.0, 1.0), repeat=3):
            point = Vec3(*corner)
            way = (point.y - self.ground.height) / light.y
            shadow = self.ground.shadow.transform_point(
                point - light.scaled(way),
            )
            drawn = self.ground.shadow.transform_point(point)

            with self.subTest(corner=corner):
                self.assertAlmostEqual(drawn.x, shadow.x)
                self.assertAlmostEqual(drawn.y, shadow.y)
                self.assertAlmostEqual(shadow.z, -1.0)
                self.assertAlmostEqual(
                    (drawn.z + 1.0) / 2 * self.ground.reach, way,
                )

    def test_a_shadow_fits_in_its_picture(self) -> None:
        """Test that no light, however low, casts one out of it."""
        for height in (-1.0, 0.0, 0.1, 0.5, 4.0):
            look = replace(STUDIO_LOOK, light_direction=(0.9, height, 0.3))
            ground = Ground.under(self.scene, look)

            for corner in product((-0.95, 0.95), repeat=3):
                drawn = ground.shadow.transform_point(Vec3(*corner))

                with self.subTest(height=height, corner=corner):
                    self.assertLess(max(map(abs, drawn)), 1.0 + 1e-6)

    def test_a_reflection_is_as_deep_as_the_point_is_high(self) -> None:
        """Test that the ground is halfway to a reflection."""
        point = Vec3(0.3, 0.7, -0.2)
        mirrored = self.ground.reflection().transform_point(point)

        self.assertEqual((mirrored.x, mirrored.z), (point.x, point.z))
        self.assertAlmostEqual(
            (mirrored.y + point.y) / 2, self.ground.height,
        )


class TestSceneryLight(unittest.TestCase):
    """Tests for the colors and the light a scenery brings."""

    def test_the_ground_is_read_as_light(self) -> None:
        """Test that a color of a screen becomes what a lamp gives."""
        red, green, blue = linear_color('#ff8005')

        self.assertAlmostEqual(red, 1.0)
        self.assertAlmostEqual(green, 0.2159, places=4)
        self.assertAlmostEqual(blue, 5 / 255 / 12.92)

    def test_no_ground_gives_no_light(self) -> None:
        """Test that a cube standing on nothing has a black one."""
        self.assertEqual(linear_color(''), (0.0, 0.0, 0.0))

    def test_the_shaders_know_a_backdrop_by_its_place(self) -> None:
        """Test what each kind of scenery is told as."""
        for name, told in {
                'none': (False, False, 0), 'day': (True, True, 0),
                'training': (True, True, 1), 'space': (False, True, 2),
        }.items():
            values = scenery_uniforms(SCENERIES[name])

            with self.subTest(scenery=name):
                self.assertEqual(
                    (
                        values['grounded'], values['surrounded'],
                        values['backdrop'],
                    ),
                    told,
                )

    def test_a_scenery_and_a_material_dim_the_light(self) -> None:
        """Test that both shares are taken off, whatever the lighting."""
        neon, night = MATERIALS['neon'], SCENERIES['night']

        for look in (STUDIO_LOOK, CLASSIC_LOOK):
            dimmed = dimmed_look(look, neon, night)

            with self.subTest(look=look.shading):
                self.assertAlmostEqual(
                    dimmed.exposure, look.exposure * neon.lit * night.key,
                )
                self.assertIs(dimmed, dimmed_look(look, neon, night))


class TestViewRays(unittest.TestCase):
    """Tests for what the camera sees through a point of a picture."""

    def test_a_ray_goes_through_what_is_drawn_there(self) -> None:
        """Test that a ray is the inverse of the projection."""
        point = Vec3(0.4, -0.9, 0.7)

        for rotation, aspect in product(('', 'x-80', 'y30x25z10'), (1, 1.8)):
            camera = OrbitCamera.from_rotation(rotation, 4.0, aspect=aspect)
            seen = camera.view_projection().transform_point(point)
            rays = view_rays(camera)
            ray = Vec3(*(
                rays[axis] * seen.x + rays[3 + axis] * seen.y + rays[6 + axis]
                for axis in range(3)
            ))

            with self.subTest(rotation=rotation, aspect=aspect):
                self.assertAlmostEqual(
                    ray.normalized().dot(
                        (point - camera.position).normalized(),
                    ),
                    1.0,
                )

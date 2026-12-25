"""
Tests for the forms a cube is given.

The camera and the ground are told where a bent cube goes by the functions
of ``shapes``, the picture by the vertex shader: both are held together
here, on the pixels. The rest is what no form may lose: its outline whole
in the image, its light, its holes, and a move landing where it ends.
"""
import math
import unittest
from collections import Counter
from dataclasses import replace
from itertools import product
from unittest import mock

from cubing_algs.display.gl import animation as animation_module
from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.animation import turned_scene
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import EXPLODE_SPREAD
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scenery import Ground
from cubing_algs.display.gl.shapes import pressed
from cubing_algs.display.gl.shapes import twisted
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.look import STUDIO_LOOK
from cubing_algs.display.options import DEFAULT_SHAPE
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SCENERIES
from cubing_algs.display.options import SHAPES
from cubing_algs.display.options import Shape
from cubing_algs.tests.test_display_gl_geometry import triangles
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.vcube import VCube

SIZES = range(1, 8)
PLAIN = Presentation(image_size=96)

# Every form but the plain one, and both ways of bending at once.
FORMS = [
    *(shape for shape in SHAPES.values() if shape != DEFAULT_SHAPE),
    Shape('all', pillow=1.27, twist=0.5, spread=0.3),
]

# The most two pictures of a landing differ by, on average, out of 255. A
# bent piece is made of flat triangles, cut along another diagonal once it
# is the one of another place: its outline moves by a part of a pixel.
LANDED = 0.3

# Held as it comes, then two other ways.
UPRIGHT = Quat(1.0, 0.0, 0.0, 0.0)
HELD = (
    UPRIGHT,
    Quat.from_axis_angle(Vec3(1.0, 0.0, 0.4).normalized(), 0.9),
    Quat.from_axis_angle(Vec3(0.2, 0.5, 1.0).normalized(), 2.3),
)

# The front center taken away, and the pieces the core is seen between.
HOLE = '1' * 22 + '3' + '1' * 31

# What the last layer shows, the rest being dimmed, and the other way round.
SIDES = '111000000' * 2
OLL = f'{ "1" * 9 }{ SIDES }{ "0" * 9 }{ SIDES }'
F2L = OLL.translate(str.maketrans('01', '10'))


def places(scene: Scene) -> list[Vec3]:
    """
    Locate every vertex of a cube, as the vertex shader does.

    Args:
        scene: The cube.

    Returns:
        Where each stands, before the cube is held in any way.

    """
    shape = scene.geometry.shape
    # A mesh repeats a corner once per triangle meeting there
    points = {
        tuple(vertex.position): vertex.position
        for vertex in scene.geometry.mesh.vertices
    }.values()

    return [
        twisted(
            instance.model.transform_point(
                pressed(instance.cubie.center + point, shape)
                - instance.cubie.center,
            ),
            shape,
        )
        for instance in scene.instances
        for point in points
    ]


def solved(size: int, picture: Presentation) -> Scene:
    """
    Build the scene of a solved cube.

    Args:
        size: Size of the cube.
        picture: The picture it is for.

    Returns:
        Its scene.

    """
    return build_scene(
        VCube(size=size), picture.colors, picture.geometry(size),
        mask=picture.mask,
    )


def box(pixels: bytes, side: int) -> tuple[int, int, int, int]:
    """
    Measure what is drawn in a picture.

    Args:
        pixels: Its rows, bottom row first.
        side: Its side.

    Returns:
        The first and last columns, then the first and last rows, holding
        anything at all.

    """
    drawn = [
        divmod(index, side)
        for index, alpha in enumerate(pixels[3::COLOR_CHANNELS])
        if alpha > 127  # Half of the pixel
    ]
    rows, columns = zip(*drawn, strict=True)

    return min(columns), max(columns), min(rows), max(rows)


class TestShape(unittest.TestCase):
    """Tests for what a form says of itself."""

    def test_a_form_no_piece_can_take_is_refused(self) -> None:
        """Test that a mistake is told before anything is drawn."""
        for wrong in (
                {'rounding': 0.0}, {'rounding': 1.2}, {'rounding': math.nan},
                {'pillow': 1.0}, {'pillow': -2.0}, {'pillow': math.nan},
                {'spread': -0.1}, {'spread': math.nan},
        ):
            with self.subTest(**wrong), self.assertRaises(ValueError):
                Shape('wrong', **wrong)

    def test_a_closed_form_is_the_same_one(self) -> None:
        """Test that closing a cube changes nothing else."""
        self.assertIs(SHAPES['balls'].closed, SHAPES['balls'])
        self.assertEqual(
            Shape('x', twist=0.3, spread=0.5).closed, Shape('x', twist=0.3),
        )

    def test_the_former_cube_keeps_its_mesh_when_open(self) -> None:
        """Test that only the forms of a piece need rounded ones."""
        former = replace(
            PLAIN, look=CLASSIC_LOOK, material=MATERIALS['stickers'],
        )

        for name, rounded in (
                ('cube', False), ('apart', False), ('balls', True),
                ('pillow', True), ('twisted', True),
        ):
            with self.subTest(shape=name):
                self.assertIs(
                    replace(former, shape=SHAPES[name]).geometry(3).rounded,
                    rounded,
                )


class TestShapedGeometry(unittest.TestCase):
    """Tests for the pieces of every form, and the room they take."""

    @staticmethod
    def geometries() -> list[CubeGeometry]:
        """
        Build every form at every size.

        Returns:
            The pieces of each.

        """
        return [
            replace(PLAIN, shape=shape).geometry(size)
            for shape, size in product(FORMS, SIZES)
        ]

    def test_the_meshes_are_watertight(self) -> None:
        """Test that no crack is left, and no triangle is flat."""
        for mesh in {
                id(geometry.mesh): geometry.mesh
                for geometry in self.geometries()
        }.values():
            edges: Counter[frozenset[tuple[float, ...]]] = Counter()
            inward = 0

            for corners in triangles(mesh):
                first, second, third = (corner.position for corner in corners)
                normal = (second - first).cross(third - first)
                inward += normal.dot(first) <= 0.0

                for start, end in (
                        (first, second), (second, third), (third, first),
                ):
                    edges[frozenset((tuple(start), tuple(end)))] += 1

            with self.subTest(triangles=mesh.triangle_count):
                self.assertEqual(set(edges.values()), {2})
                self.assertEqual(inward, 0)

    def test_the_sphere_holds_the_cube_and_no_more(self) -> None:
        """Test that no form is cut, nor drawn smaller for nothing."""
        for shape, size in product(FORMS, (1, 2, 3, 4)):
            scene = solved(size, replace(PLAIN, shape=shape))
            farthest = max(point.length() for point in places(scene))

            with self.subTest(shape=shape.name, size=size):
                self.assertGreaterEqual(
                    scene.geometry.radius, farthest - 1e-9,
                )
                self.assertLess(scene.geometry.radius, 1.003 * farthest)

    def test_the_core_touches_the_balls(self) -> None:
        """Test that it fills what they leave, and shows through none."""
        for size in SIZES:
            geometry = replace(PLAIN, shape=SHAPES['balls']).geometry(size)
            closest = min(cubie.center.length() for cubie in geometry.cubies)

            with self.subTest(size=size):
                self.assertGreater(geometry.core, 0.0)
                self.assertLess(geometry.core, 1.0)

                if size > 1:
                    self.assertAlmostEqual(
                        geometry.core + geometry.half, closest,
                    )

    def test_the_ground_touches_the_cube(self) -> None:
        """Test that no form sinks in its ground, nor floats over it."""
        for shape, size in product(FORMS, (2, 3)):
            scene = solved(size, replace(PLAIN, shape=shape))
            points = places(scene)
            # The outline runs straight between two pieces flown apart
            delta = 0.04 if shape.deformed and shape.spread else 0.02

            for held in HELD:
                world = held.to_matrix()
                lowest = min(world.transform_point(point).y for point in points)

                with self.subTest(shape=shape.name, size=size, held=held):
                    self.assertAlmostEqual(
                        Ground.under(scene, STUDIO_LOOK, held).height, lowest,
                        delta=delta,
                    )


class TestShapedPicture(StudioTestCase):
    """Tests for what the shaders make of the forms."""

    def picture(self, scene: Scene, presentation: Presentation) -> bytes:
        """
        Draw a scene.

        Args:
            scene: The cube.
            presentation: The picture to make.

        Returns:
            The rows of RGBA pixels, bottom row first.

        """
        return render_scene(
            scene, presentation.camera(scene.geometry.radius), presentation,
            context=self.context,
        )

    def check_place(self, *, turned: bool) -> None:
        """
        Hold the outline of every form to where its vertices are.

        Args:
            turned: Whether a layer is halfway through its turn.

        """
        side = 128
        world = HELD[1].to_matrix()

        for shape in FORMS:
            picture = replace(
                PLAIN, shape=shape, image_size=side, orientation=HELD[1],
            )
            animation = Animation(VCube(), 'R', picture)
            scene = animation.advance(turned * animation.duration / 2)
            camera = picture.camera(scene.geometry.radius)
            projected = camera.view_projection() @ world
            seen = [
                projected.transform_point(point) for point in places(scene)
            ]
            expected = [
                (bound(axis) + 1.0) / 2.0 * side
                for axis, bound in (
                    ([point.x for point in seen], min),
                    ([point.x for point in seen], max),
                    ([point.y for point in seen], min),
                    ([point.y for point in seen], max),
                )
            ]

            with self.subTest(shape=shape.name):
                for drawn, place in zip(
                        box(self.picture(scene, picture), side), expected,
                        strict=True,
                ):
                    self.assertAlmostEqual(drawn + 0.5, place, delta=1.5)

    def test_the_picture_is_where_it_was_computed(self) -> None:
        """Test that the shader bends a cube as the camera is told."""
        self.check_place(turned=False)

    def test_a_turn_is_where_it_was_computed(self) -> None:
        """Test that a layer turning is bent the same way."""
        self.check_place(turned=True)

    def test_nothing_is_cut(self) -> None:
        """Test that the border of an image is empty, layers turning."""
        for shape, size, held in product(SHAPES.values(), (2, 3, 7), HELD):
            picture = replace(PLAIN, shape=shape, orientation=held)
            animation = Animation(VCube(size=size), 'R', picture)
            pixels = self.picture(
                animation.advance(animation.duration / 2), picture,
            )
            left, right, bottom, top = box(pixels, picture.image_size)

            with self.subTest(shape=shape.name, size=size, held=held):
                self.assertGreater(min(left, bottom), 0)
                self.assertLess(max(right, top), picture.image_size - 1)

    def check_options(self, plain: Presentation) -> None:
        """
        Draw every form with every material, scenery and mask.

        No two forms may give the same picture.

        Args:
            plain: The picture of the plain cube.

        """
        for option in (
                *(replace(plain, material=each) for each in MATERIALS.values()),
                *(replace(plain, scenery=each) for each in SCENERIES.values()),
                *(replace(plain, mask=each) for each in (HOLE, OLL, F2L)),
        ):
            pictures = {
                self.picture(solved(3, picture), picture)
                for picture in (
                    replace(option, shape=shape) for shape in SHAPES.values()
                )
            }

            with self.subTest(
                    material=option.material.name,
                    scenery=option.scenery.name, mask=option.mask,
            ):
                self.assertEqual(len(pictures), len(SHAPES))

    def test_a_form_is_seen_in_the_studio(self) -> None:
        """Test that no option undoes a form under the studio lighting."""
        self.check_options(replace(PLAIN, image_size=64))

    def test_a_form_is_seen_in_the_classic_light(self) -> None:
        """Test that no option undoes a form under the classic lighting."""
        self.check_options(replace(PLAIN, image_size=64, look=CLASSIC_LOOK))

    def test_a_hole_is_dug_in_every_form(self) -> None:
        """Test that a piece taken away is seen missing."""
        for shape, look in product(FORMS, (STUDIO_LOOK, CLASSIC_LOOK)):
            whole = replace(PLAIN, shape=shape, look=look)
            holed = replace(whole, mask=HOLE)

            with self.subTest(shape=shape.name, light=look.shading):
                self.assertNotEqual(
                    self.picture(solved(3, whole), whole),
                    self.picture(solved(3, holed), holed),
                )

    def landing(self, shape: Shape, size: int, move: str) -> float:
        """
        Compare the last moment of a turn to the cube it lands on.

        The veins of the marble are part of it: they are to stay on their
        piece, bent as it is.

        Args:
            shape: The form of the cube.
            size: Size of the cube.
            move: What is played, once a first move has landed.

        Returns:
            The mean difference of a channel, out of 255.

        """
        picture = replace(PLAIN, material=MATERIALS['marble'], shape=shape)
        animation = Animation(VCube(size=size), f'U { move }', picture)
        animation.advance(animation.step)
        turn = animation.turn

        if turn is None:  # pragma: no cover
            self.fail('nothing turns')

        ended = replace(
            turned_scene(animation.resting, turn, 1.0), turning=None,
        )
        animation.advance(animation.step)

        return sum(
            abs(one - other)
            for one, other in zip(
                self.picture(ended, picture),
                self.picture(animation.scene, picture),
                strict=True,
            )
        ) / picture.image_size ** 2 / COLOR_CHANNELS

    def test_a_landing_cannot_be_seen(self) -> None:
        """Test that a move ends on the very cube drawn next."""
        for shape in FORMS:
            for size, move in ((3, 'R'), (3, "M'"), (3, 'x'), (5, '3Fw')):
                with self.subTest(shape=shape.name, size=size, move=move):
                    self.assertLess(self.landing(shape, size, move), LANDED)

    def test_a_landing_is_seen_without_anchor(self) -> None:
        """Test that the check above sees a pattern left behind."""
        with mock.patch.object(
                animation_module, 'turned_anchors',
                side_effect=lambda anchors, *_: anchors,
        ):
            for shape in FORMS:
                with self.subTest(shape=shape.name):
                    self.assertGreater(
                        self.landing(shape, 3, 'x'), 2 * LANDED,
                    )


class TestOpenCube(unittest.TestCase):
    """Tests for the one setting opening a cube, in an image or a window."""

    @staticmethod
    def settle(viewer: Viewer) -> None:
        """
        Let a cube reach the state it is asked for.

        Args:
            viewer: Its viewer.

        """
        for _frame in range(20):
            viewer.advance(0.1)

    def test_a_window_opens_as_far_as_an_image(self) -> None:
        """Test that TAB and ``shape='apart'`` show the same cube."""
        viewer = Viewer(VCube())
        viewer.exploded = True
        self.settle(viewer)
        still = solved(3, replace(PLAIN, shape=SHAPES['apart']))

        self.assertEqual(EXPLODE_SPREAD, SHAPES['apart'].spread)
        self.assertEqual(
            [instance.model for instance in viewer.scene.instances],
            [instance.model for instance in still.instances],
        )

    def test_a_viewer_starts_on_an_open_cube(self) -> None:
        """Test that it is open at once, framed whole, and only once."""
        picture = replace(PLAIN, shape=SHAPES['apart'])
        viewer = Viewer(VCube(), shape='apart', window_size=picture.size)

        self.assertTrue(viewer.exploded)
        self.assertEqual(
            [instance.model for instance in viewer.scene.instances],
            [instance.model for instance in solved(3, picture).instances],
        )
        self.assertEqual(
            viewer.camera, picture.camera(viewer.geometry.radius),
        )

    def test_a_viewer_closes_it_without_moving_the_camera(self) -> None:
        """Test that TAB does to it what it does to any cube."""
        viewer = Viewer(VCube(), shape='apart')
        camera = replace(viewer.camera)
        viewer.exploded = False
        self.settle(viewer)

        self.assertEqual(viewer.spread, 0.0)
        self.assertEqual(viewer.camera, camera)
        self.assertEqual(
            [instance.model for instance in viewer.scene.instances],
            [instance.model for instance in solved(3, PLAIN).instances],
        )

    def test_a_form_opens_as_far_as_it_says(self) -> None:
        """Test that a spread of one's own is the one TAB uses."""
        viewer = Viewer(VCube(), shape=replace(SHAPES['apart'], spread=0.2))
        viewer.exploded = False
        self.settle(viewer)
        viewer.exploded = True
        self.settle(viewer)

        self.assertEqual(viewer.spread, 0.2)

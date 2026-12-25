"""
Tests for the materials, their patterns, and what moves them.

A pattern is carved in a piece: whatever is played, a vein stays on the
piece it was on. That is checked twice, on the numbers a scene holds and
on the pixels the shader makes of them.
"""
import unittest
from collections.abc import Iterator
from dataclasses import replace
from functools import cache
from itertools import combinations
from itertools import pairwise
from itertools import product
from unittest import mock

from cubing_algs.display.gl import animation as animation_module
from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.animation import turned_scene
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.renderer import render_frames
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.scene import Anchor
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.viewer import Stage
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.look import STUDIO_LOOK
from cubing_algs.display.options import DEFAULT_FEEL
from cubing_algs.display.options import FEELS
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import PATTERNS
from cubing_algs.display.options import Feel
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.tests.test_display_gl_studio import pixel_at
from cubing_algs.tests.test_display_gl_studio import probe_gpu
from cubing_algs.vcube import VCube

MARBLE = Presentation(image_size=96, material=MATERIALS['marble'])
LAVA = Presentation(image_size=48, material=MATERIALS['lava'])

PATTERNED = [
    material for material in MATERIALS.values() if material.pattern
]
LIVING = [material for material in MATERIALS.values() if material.flow]

# What is played on a 3x3x3 and on a 5x5x5: faces, then slices, wide
# moves, half turns and rotations of the whole cube.
PLAYED = (
    (3, "R U R' U'"),
    (3, "M U2 x E' Rw y2 S z' D"),
    (5, "R U R' U'"),
    (5, "3Rw U2 x M' 2R 3-4Fw' y2 S z' D"),
)

# Seconds between two frames, and the furthest a point of a cube goes
# meanwhile: the corner of a half turn, at its fastest.
STEP = 0.02
FURTHEST = 0.45

# Where a point of the pattern is seen: its place in the world, and the
# colors of the sides it is on.
type Seen = dict[tuple[float, ...], tuple[Vec3, tuple[object, ...]]]


def carved(point: Vec3, anchor: Anchor) -> Vec3:
    """
    Read where a point was when its piece was given its pattern.

    What the vertex shader does, written again.

    Args:
        point: Its place on the cube at rest.
        anchor: How its piece has turned since.

    Returns:
        The place its pattern is read at.

    """
    return Vec3(*[
        point[abs(axis) - 1] * (1 if axis > 0 else -1) for axis in anchor
    ])


@cache
def corner_colors(
        colors: tuple[Color, ...],
        corner: Vec3,
) -> tuple[Color, ...]:
    """
    List the colors of the sides a corner of a piece is on.

    Args:
        colors: The colors of the piece, face by face.
        corner: The corner, from its middle.

    Returns:
        The colors, sorted.

    """
    return tuple(sorted(
        color
        for color, basis in zip(colors, FACE_BASES, strict=True)
        if basis.normal.dot(corner) > 0
    ))


def seen_points(scene: Scene) -> Seen:
    """
    Locate the corners of every piece, by the pattern drawn on them.

    Args:
        scene: The cube.

    Returns:
        What is seen of each point, by the place its pattern is read at.

    """
    half = scene.geometry.half
    seen: Seen = {}

    for instance in scene.instances:
        for signs in product((-half, half), repeat=3):
            corner = Vec3(*signs)
            place = carved(instance.cubie.center + corner, instance.anchor)
            seen[tuple([round(value, 4) + 0.0 for value in place])] = (
                instance.model.transform_point(corner),
                corner_colors(tuple(instance.colors), corner),
            )

    return seen


def longest_jump(
        size: int,
        moves: str,
        feel: Feel = DEFAULT_FEEL,
        step: float = STEP,
) -> float:
    """
    Follow every point of the pattern of a cube while moves are played.

    Args:
        size: Size of the cube.
        moves: What is played on it.
        feel: How its layers turn.
        step: Seconds between two frames.

    Returns:
        The furthest a point went from one frame to the next, infinite
        when one of them vanished or changed colors.

    """
    cube = VCube(size=size)
    cube.rotate("R U F' L2 D B'")
    animation = Animation(cube, moves, MARBLE, feel=feel)
    frames = map(seen_points, animation.play(1 / step))
    longest = 0.0

    for before, after in pairwise(frames):
        if before.keys() != after.keys():
            return float('inf')

        for place, (point, colors) in before.items():
            reached, shown = after[place]

            if shown != colors:
                return float('inf')

            longest = max(longest, (reached - point).length())

    return longest


def difference(first: bytes, second: bytes) -> float:
    """
    Measure how far two pictures are from one another.

    Args:
        first: The pixels of the first one.
        second: The ones of the second.

    Returns:
        The mean difference of a channel, out of 255.

    """
    return sum(
        abs(one - other) for one, other in zip(first, second, strict=True)
    ) / len(first)


def front_mean(pixels: bytes, picture: Presentation) -> list[float]:
    """
    Average what is seen of the front of a cube.

    Args:
        pixels: The rows of the picture, bottom row first.
        picture: How it was made.

    Returns:
        The three channels of the average.

    """
    seen = [
        pixel_at(pixels, Vec3(x / 5, y / 5, 1.0), picture)
        for x, y in product(range(-4, 5), repeat=2)
    ]

    return [
        sum(pixel[channel] for pixel in seen) / len(seen)
        for channel in range(COLOR_CHANNELS - 1)
    ]


class TestPatternAnchor(unittest.TestCase):
    """Tests for the pattern going wherever its piece does."""

    def test_a_pattern_follows_its_piece(self) -> None:
        """Test that no point of a pattern ever jumps, landings included."""
        for size, moves in PLAYED:
            with self.subTest(size=size, moves=moves):
                self.assertLess(longest_jump(size, moves), FURTHEST)

    def test_a_pattern_follows_its_piece_along_every_curve(self) -> None:
        """Test that no landing jumps, even from past where it lands."""
        for name in FEELS.keys() - {DEFAULT_FEEL.name}:
            # More often: a spring is five times as fast as a hand
            with self.subTest(feel=name):
                self.assertLess(
                    longest_jump(3, 'R U2', FEELS[name], STEP / 8), FURTHEST,
                )

    def test_a_pattern_left_behind_jumps(self) -> None:
        """Test that the check above sees a pattern that is not anchored."""
        with mock.patch.object(
                animation_module, 'turned_anchors',
                side_effect=lambda anchors, *_: anchors,
        ):
            for size, moves in PLAYED:
                with self.subTest(size=size, moves=moves):
                    self.assertGreater(longest_jump(size, moves), FURTHEST)

    def test_a_piece_dug_out_is_followed_too(self) -> None:
        """Test that a hole does not lose the pieces standing around it."""
        pierced = replace(MARBLE, mask='3' * 9 + '1' * 45)
        animation = Animation(VCube(), "R U R' U'", pierced)
        *_, last = animation.play()

        self.assertEqual(len(last.instances), 25)
        self.assertEqual(
            {
                instance.cubie: instance.anchor
                for instance in last.instances
            }.items() - animation.anchors.items(),
            set(),
        )

    def test_a_plain_material_follows_nothing(self) -> None:
        """Test that a cube with no pattern does not pay for one."""
        with mock.patch.object(
                animation_module, 'turned_anchors',
        ) as turned:
            animation = Animation(VCube(), 'R U')
            animation.advance(2.0)

        self.assertTrue(animation.finished)
        turned.assert_not_called()


class TestLivingMaterial(unittest.TestCase):
    """Tests for the time a material changes with."""

    def test_time_goes_by_on_a_still_cube(self) -> None:
        """Test that a living material is another scene at every moment."""
        animation = Animation(VCube(), '', LAVA)
        first = animation.advance(0.5)
        second = animation.advance(0.25)

        self.assertEqual((first.time, second.time), (0.5, 0.75))
        self.assertIs(first.instances, second.instances)

    def test_time_goes_by_while_a_layer_turns(self) -> None:
        """Test that a turn does not stop the time of the material."""
        animation = Animation(VCube(), 'R', LAVA)

        self.assertEqual(animation.advance(0.1).time, 0.1)

    def test_a_still_material_is_the_same_scene(self) -> None:
        """Test that a pattern standing still is not drawn again."""
        frozen = replace(LAVA, material=replace(LAVA.material, flow=0.0))

        for presentation in (MARBLE, frozen):
            animation = Animation(VCube(), '', presentation)

            self.assertIs(animation.advance(0.5), animation.advance(0.5))


class TestMaterial(unittest.TestCase):
    """Tests for what a material may be made of."""

    def test_an_unknown_pattern_is_refused(self) -> None:
        """Test that a pattern the shader does not know is told at once."""
        with self.assertRaisesRegex(
                UnknownOptionError, 'did you mean "marble"',
        ):
            replace(MATERIALS['marble'], pattern='marbel')

    def test_an_unknown_body_is_refused(self) -> None:
        """Test that a mass nobody can draw is told at once."""
        with self.assertRaisesRegex(
                UnknownOptionError, 'did you mean "glass"',
        ):
            replace(MATERIALS['glass'], body='glas')

    def test_every_pattern_has_a_material(self) -> None:
        """Test that nothing the shader draws is out of reach."""
        self.assertEqual(
            {material.pattern for material in MATERIALS.values()},
            set(PATTERNS),
        )

    def test_a_pattern_is_drawn_on_rounded_pieces(self) -> None:
        """Test that patterned stickers leave the mesh of the plain ones."""
        printed = replace(MATERIALS['marble'], printed=True)

        for material, rounded in (
                (printed, True), (MATERIALS['stickers'], False),
        ):
            presentation = Presentation(look=CLASSIC_LOOK, material=material)

            self.assertIs(presentation.geometry(3).rounded, rounded)


class TestMaterialPicture(StudioTestCase):
    """Tests for what the shaders make of the materials."""

    def picture(
            self,
            scene: Scene,
            presentation: Presentation,
    ) -> bytes:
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

    def landing(self, size: int, move: str, picture: Presentation) -> float:
        """
        Compare the last moment of a turn to the cube it lands on.

        Args:
            size: Size of the cube.
            move: What is played, once a first move has landed.
            picture: The picture to make.

        Returns:
            The mean difference of a channel, out of 255.

        """
        animation = Animation(VCube(size=size), f'U { move }', picture)
        animation.advance(animation.step)
        turn = animation.turn

        if turn is None:  # pragma: no cover
            self.fail('nothing turns')

        ended = replace(
            turned_scene(animation.resting, turn, 1.0), turning=None,
        )
        animation.advance(animation.step)

        return difference(
            self.picture(ended, picture),
            self.picture(replace(animation.scene, time=0.0), picture),
        )

    def test_a_landing_cannot_be_seen(self) -> None:
        """Test that the shader draws the same pattern once a move landed."""
        for material in PATTERNED:
            for size, move in ((3, 'R'), (3, "M'"), (3, 'y2'), (5, '3Fw')):
                with self.subTest(
                        material=material.name, size=size, move=move,
                ):
                    self.assertLess(
                        self.landing(
                            size, move, replace(MARBLE, material=material),
                        ),
                        0.1,
                    )

    def test_a_curve_past_its_end_is_drawn_without_a_jump(self) -> None:
        """Test what hides what, on both sides of where a layer lands."""
        picture = Presentation(image_size=64)
        steps = (0.98, 0.999, 1.0, 1.001, 1.02)

        for move in ('R', 'M', 'U2'):
            animation = Animation(VCube(), move, picture)
            turn = animation.turn

            if turn is None:  # pragma: no cover
                self.fail('nothing turns')

            drawn = [
                self.picture(
                    turned_scene(animation.resting, turn, reached), picture,
                )
                for reached in steps
            ]
            animation.advance(1.0)
            drawn.append(self.picture(animation.scene, picture))

            with self.subTest(move=move):
                self.assertLess(difference(drawn[1], drawn[2]), 0.5)
                self.assertLess(difference(drawn[2], drawn[3]), 0.5)
                self.assertLess(difference(drawn[2], drawn[5]), 0.3)
                self.assertLess(
                    difference(drawn[2], drawn[4]),
                    2.0 * difference(drawn[0], drawn[2]) + 0.3,
                )

    def test_a_landing_is_seen_without_anchor(self) -> None:
        """Test that the check above sees a pattern left behind."""
        with mock.patch.object(
                animation_module, 'turned_anchors',
                side_effect=lambda anchors, *_: anchors,
        ):
            self.assertGreater(self.landing(3, 'y', MARBLE), 1.0)

    def test_a_living_material_changes_with_time(self) -> None:
        """Test that time alone changes a picture, under any lighting."""
        for material, look in product(LIVING, (STUDIO_LOOK, CLASSIC_LOOK)):
            picture = replace(LAVA, material=material, look=look)
            scene = Animation(VCube(), '', picture).scene

            with self.subTest(material=material.name, look=look.shading):
                self.assertNotEqual(
                    self.picture(scene, picture),
                    self.picture(replace(scene, time=5.0), picture),
                )

    def test_a_rest_is_drawn_frame_by_frame(self) -> None:
        """Test that a pause does not freeze a living material."""
        def frames() -> Iterator[Scene]:
            """
            Play a pause.

            Yields:
                The scenes of it.

            """
            yield from Animation(VCube(), '.', LAVA).play(4)

        with render_frames(
                frames(), LAVA.camera(LAVA.geometry(3).radius), LAVA,
                context=self.context,
        ) as drawn:
            pictures = list(drawn())

        self.assertEqual(len(set(pictures)), len(pictures))

    def test_a_window_lives_when_nothing_turns(self) -> None:
        """Test that a still cube changes in a window, for no upload."""
        viewer = Viewer(VCube(), material='lava', window_size=(48, 48))
        target = self.context.simple_framebuffer((48, 48))
        self.addCleanup(target.release)
        viewer.attach(Stage.attach(
            self.context, viewer.geometry, viewer.window_size, target,
        ))
        self.addCleanup(viewer.detach)

        viewer.frame(0.0)
        first = target.read()

        with mock.patch.object(
                Scene, 'pack_instances', autospec=True,
        ) as packed:
            viewer.frame(4.0)

        packed.assert_not_called()
        self.assertNotEqual(first, target.read())

    def test_the_colors_are_told_apart(self) -> None:
        """Test that six faces are six colors, in every material but one."""
        # A film of oil drowns the colors on purpose: it is worn for its
        # looks, and tells no face from another
        told = [
            material for material in MATERIALS.values()
            if material.name != 'iridescent'
        ]
        cubes = [VCube()]

        for turn in ('x', "x'", 'x2', 'y', "y'"):
            cubes.append(VCube())
            cubes[-1].rotate(turn)

        for material, look in product(told, (STUDIO_LOOK, CLASSIC_LOOK)):
            picture = Presentation(
                image_size=64, rotation='x-30', material=material, look=look,
            )
            geometry = picture.geometry(3)
            scenes = [
                build_scene(cube, picture.colors, geometry) for cube in cubes
            ]

            with render_frames(
                    scenes, picture.camera(geometry.radius), picture,
                    context=self.context,
            ) as drawn:
                means = [front_mean(pixels, picture) for pixels in drawn()]

            with self.subTest(material=material.name, look=look.shading):
                self.assertGreater(
                    min(
                        max(
                            abs(one - other)
                            for one, other in zip(*pair, strict=True)
                        )
                        for pair in combinations(means, 2)
                    ),
                    18,
                )

    def test_every_knob_is_read(self) -> None:
        """Test that no term of a material is without effect."""
        variants = (
            ('frosted', replace(MATERIALS['frosted'], scatter=0.0)),
            ('clay', replace(MATERIALS['clay'], tinted=0.0)),
            ('clay', replace(MATERIALS['clay'], tint=(0.0, 0.0, 1.0))),
            ('lava', replace(MATERIALS['lava'], glow=0.0)),
            ('galaxy', replace(MATERIALS['galaxy'], glow=0.0)),
            ('marble', replace(MATERIALS['marble'], printed=True)),
            ('marble', replace(MATERIALS['marble'], pattern='')),
        )

        for name, variant in variants:
            plain = replace(LAVA, material=MATERIALS[name])
            scene = build_scene(VCube(), plain.colors, plain.geometry(3))

            with self.subTest(variant=variant):
                self.assertGreater(
                    difference(
                        self.picture(scene, plain),
                        self.picture(scene, replace(plain, material=variant)),
                    ),
                    1.0,
                )

    def test_one_renderer_draws_every_material(self) -> None:
        """Test that a program is built once for a family of materials."""
        geometry = MARBLE.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)
        target = self.context.simple_framebuffer((8, 8))
        self.addCleanup(target.release)
        target.use()

        for look, material in product(
                (STUDIO_LOOK, CLASSIC_LOOK), MATERIALS.values(),
        ):
            renderer.draw(
                build_scene(VCube(), '', geometry),
                MARBLE.camera(geometry.radius), look, material=material,
            )

        self.assertEqual(
            set(renderer.brushes),
            {
                'depth', 'piece-studio', 'patterned-studio',
                'piece-classic', 'patterned-classic',
                'glass', 'glass-far', 'hologram',
            },
        )


@unittest.skipUnless(
    probe_gpu(),
    'no OpenGL context available on this machine',
)
class TestImage(unittest.TestCase):
    """Tests for the images, each drawn on a context of its own."""

    def test_an_image_is_always_the_same(self) -> None:
        """Test that two images of a cube are the same bytes."""
        for material in PATTERNED:
            with self.subTest(material=material.name):
                self.assertEqual(
                    VCube().render(material=material, image_size=48),
                    VCube().render(material=material, image_size=48),
                )

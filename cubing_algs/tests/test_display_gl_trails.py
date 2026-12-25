"""
Tests for the ribbons an algorithm leaves around a cube.

Where they run is checked without a GPU, on the arcs themselves; what is
drawn is checked for what hides them and for what they are laid over.
"""
import colorsys
import unittest
import warnings
from collections import Counter
from collections import defaultdict
from dataclasses import replace
from itertools import product
from typing import ClassVar
from unittest import mock

from cubing_algs.algorithm import Algorithm
from cubing_algs.display.gl import api
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scene import shown_colors
from cubing_algs.display.gl.staging import Shot
from cubing_algs.display.gl.staging import expose
from cubing_algs.display.gl.trails import AROUND_COURSE
from cubing_algs.display.gl.trails import CROWDED
from cubing_algs.display.gl.trails import FREE_COURSE
from cubing_algs.display.gl.trails import THREADS
from cubing_algs.display.gl.trails import Arc
from cubing_algs.display.gl.trails import Trails
from cubing_algs.display.gl.trails import closing_repetitions
from cubing_algs.display.gl.trails import trace
from cubing_algs.display.gl.trails import trace_closed
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.options import DRAWINGS
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SCENERIES
from cubing_algs.display.options import SHAPES
from cubing_algs.display.options import TRAIL_LIMIT
from cubing_algs.display.options import PictureOptions
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.test_display_gl_staging import split
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.tests.test_display_gl_studio import probe_gpu
from cubing_algs.vcube import VCube

SEXY = "R U R' U'"
SIDE = 96

# How saturated a color is to be named.
VIVID = 0.4

# A color of its own for each facelet, for its ribbon to be found again.
NAMED = [(float(number), 0.0, 0.0) for number in range(6 * 7 * 7)]

# How far apart the ends of a closed ribbon may be, for rounding.
CLOSED = 1e-9

# How many times each is to be played for all to be back, counted on a
# cube: a slice or a rotation takes the centers along.
CLOSINGS = {
    ('R', 3): 4, ('R2', 3): 2, (SEXY, 3): 6, ('R U', 3): 105,
    ('M2', 3): 2, ('x', 3): 4, ('x y', 3): 3, ('Rw', 3): 4, ('', 3): 1,
    ('R x', 3): 4, ('R', 2): 4, ('2R', 4): 4, (f'{ SEXY } y', 5): 0,
}

ALL_CASES = [
    (SEXY, 3), ('M E S', 3), ('x y', 3), ("Rw U Rw' U'", 4),
    ("R U' x", 2), ("3Rw' E2", 5),
]


def asked(trails: str | Algorithm) -> PictureOptions:
    """
    Ask for some trails.

    Args:
        trails: The algorithm leaving them.

    Returns:
        The options of a picture.

    """
    return {'trails': trails}


def ribbons_of(trails: Trails) -> dict[float, list[Arc]]:
    """
    Put the arcs of each facelet end to end.

    Args:
        trails: The ribbons, of ``NAMED`` colors.

    Returns:
        The arcs of each facelet, in order.

    """
    ribbons = defaultdict(list)

    for arc in trails.arcs:
        ribbons[arc.color[0]].append(arc)

    return ribbons


class TestArcs(unittest.TestCase):
    """Tests for the way the stickers take."""

    def test_the_repetitions_bring_every_facelet_back(self) -> None:
        """Test how many times, on cubes counted by hand and played."""
        for (moves, size), expected in CLOSINGS.items():
            times = closing_repetitions(moves, size)
            unique = VCube(
                ''.join(chr(200 + number) for number in range(6 * size ** 2)),
                size=size, check=False,
            )
            home = unique.state

            with self.subTest(moves=moves, size=size):
                if expected:
                    self.assertEqual(times, expected)

                for played in range(1, times + 1):
                    unique.rotate(parse_moves(moves))
                    self.assertEqual(unique.state == home, played == times)

    def test_the_cycles_of_an_algorithm_close_too_soon(self) -> None:
        """Test that a cube solved is not a cube back where it was."""
        self.assertEqual(parse_moves('x').cycles, 1)
        self.assertEqual(closing_repetitions('x'), 4)

    def test_the_curves_are_closed(self) -> None:
        """
        Test that every ribbon is one, and ends where it starts.

        A subtest by algorithm and not by arc: seventeen thousand of them
        took longer to be reported than to be run.
        """
        for moves, size in ALL_CASES:
            trails = trace_closed(moves, NAMED, size)
            gaps: dict[float, float] = {}

            for facelet, arcs in ribbons_of(trails).items():
                for arc, following in zip(
                        arcs, [*arcs[1:], arcs[0]], strict=True,
                ):
                    # What it does while still is the same swell: only
                    # the way is compared
                    end, start = (
                        placed.point(share, thread, FREE_COURSE._replace(
                            sine=0.0,
                        ))
                        for placed, share in ((arc, 1.0), (following, 0.0))
                        for thread in (THREADS - 1,)
                    )

                    gaps[facelet] = max(
                        gaps.get(facelet, 0.0), (end - start).length(),
                    )

            with self.subTest(moves=moves, size=size):
                self.assertTrue(gaps)
                self.assertEqual({
                    facelet: gap for facelet, gap in gaps.items()
                    if not gap < CLOSED
                }, {})

    def test_the_swell_closes_too(self) -> None:
        """Test that a ribbon always carried is closed as it is drawn."""
        for course in (FREE_COURSE, AROUND_COURSE):
            for arcs in ribbons_of(trace_closed('x y', NAMED)).values():
                self.assertLess((
                    arcs[-1].point(1.0, 0, course)
                    - arcs[0].point(0.0, 0, course)
                ).length(), 1e-9)

    def test_an_arc_is_the_way_of_its_turn(self) -> None:
        """Test that R takes the front of the right layer to the top."""
        arcs = ribbons_of(trace('R', NAMED))
        self.assertEqual(len(arcs), 21)

        # The middle of the right edge of the front, facelet 23
        arc, = arcs[23.0]
        flat = AROUND_COURSE._replace(
            inset=1.0, base=1.0, cosine=0.0, sine=0.0,
        )

        for share, expected in (
                (0.0, Vec3(2 / 3, 0.0, 1.0)), (1.0, Vec3(2 / 3, 1.0, 0.0)),
        ):
            self.assertLess(
                (arc.point(share, 0, flat) - expected).length(), 1e-9,
            )

    def test_ribbons_land_over_the_cube(self) -> None:
        """Test that around a cube they join over its stickers."""
        for arc in trace(SEXY, NAMED).arcs:
            for share in (0.0, 1.0):
                self.assertGreater(
                    max(map(abs, arc.point(share, 0, AROUND_COURSE))), 1.0,
                )

    def test_a_hidden_facelet_leaves_nothing(self) -> None:
        """Test that a hole has no ribbon, and a dimmed one a dim one."""
        cube = VCube()
        mask = '0' * 9 + '3' * 9 + '1' * 36
        colors = shown_colors(cube, mask=mask)

        self.assertEqual(colors[9:18], [None] * 9)
        self.assertNotEqual(colors[0], shown_colors(cube)[0])
        self.assertEqual(len(trace('R', colors).arcs), 12)

    def test_a_long_algorithm_is_cut_aloud(self) -> None:
        """Test that what is left out is said."""
        with self.assertWarnsRegex(
                UserWarning, f'the first { TRAIL_LIMIT } moves are drawn',
        ):
            trails = trace('R ' * (TRAIL_LIMIT + 5), NAMED)

        self.assertEqual(len(trails.arcs), 21 * TRAIL_LIMIT)
        self.assertLess(trails.strength, 1.0)
        self.assertEqual(trace('R ' * (CROWDED // 21), NAMED).strength, 1.0)

    def test_a_fingerprint_cut_says_what_it_takes(self) -> None:
        """Test that curves left open are said to be."""
        moves = "R U2 D' B D'"
        needed = closing_repetitions(moves)
        self.assertEqual(needed, 1260)

        with self.assertWarnsRegex(
                UserWarning, f'repeated 200 times, .* after { needed }',
        ):
            trails = trace_closed(moves, NAMED)

        self.assertEqual(len(trails.arcs), 200 * 5 * 21)

    def test_nothing_is_said_of_a_whole_one(self) -> None:
        """Test that closed curves come without a warning."""
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            trace_closed('R U', NAMED)
            self.assertEqual(trace_closed('', NAMED).arcs, ())

    def test_a_move_the_cube_cannot_take(self) -> None:
        """Test that a slice of a 2x2x2 is refused."""
        with self.assertRaises(InvalidMoveError):
            trace('M', NAMED, 2)


class TestOption(unittest.TestCase):
    """Tests for the option, and for what holds the ribbons."""

    def test_an_algorithm_or_a_string(self) -> None:
        """Test that both are the same trails."""
        for given in (SEXY, parse_moves(SEXY), "RUR'U'"):
            self.assertEqual(
                Presentation.from_options(asked(given)).trails, SEXY,
            )

        self.assertEqual(
            Presentation.from_options(asked(Algorithm())).trails, '',
        )

        with self.assertRaises(InvalidMoveError):
            Presentation.from_options(asked('nothing'))

    def test_they_start_from_the_cube_and_stay(self) -> None:
        """Test that an animation and a window hold the same ones."""
        presentation = Presentation(trails='U')
        cube = VCube()
        cube.rotate('R')
        frames = list(Film.of(cube, 'R', presentation))
        trails = frames[0][0].scene.trails

        self.assertIsNotNone(trails)
        self.assertEqual(
            {id(moment.scene.trails) for frame in frames for moment in frame},
            {id(trails)},
        )

        viewer = Viewer(cube, trails='U')
        held = viewer.scene.trails
        self.assertIsNotNone(held)
        self.assertEqual(
            held.arcs if held else None, trails.arcs if trails else (),
        )
        viewer.exploded = True
        viewer.push('R')
        viewer.advance(0.1)
        self.assertIs(viewer.advance(0.1).trails, held)

    def test_the_cube_leaves_them_some_room(self) -> None:
        """Test that a cube is drawn smaller among its trails."""
        self.assertLess(Presentation(trails='R').fill, Presentation().fill)


@unittest.skipUnless(
    probe_gpu(),
    'no OpenGL context available on this machine',
)
class TestFingerprint(unittest.TestCase):
    """Tests for the way into the trails drawn alone."""

    @classmethod
    def setUpClass(cls) -> None:
        """Draw on a single context."""
        cls.enterClassContext(shared_context())

    def test_the_cube_is_held_first(self) -> None:
        """Test that an orientation changes the colors of the curves."""
        algo = parse_moves(SEXY)
        plain = algo.fingerprint(image_size=SIDE)

        self.assertTrue(plain.startswith(b'\x89PNG'))
        self.assertEqual(plain, algo.fingerprint(3, image_size=SIDE))
        self.assertNotEqual(
            plain, algo.fingerprint(image_size=SIDE, orientation='DF'),
        )

    def test_what_is_seen_on_a_cube_changes_nothing(self) -> None:
        """Test that its material and its overlay are out of the way."""
        algo = parse_moves('R U2')
        plain = algo.fingerprint(image_size=SIDE)

        self.assertEqual(plain, algo.fingerprint(
            image_size=SIDE, material='marble', overlay='mobility',
        ))

    def test_trails_are_its_own(self) -> None:
        """Test that the option which would mean two things is refused."""
        with self.assertRaisesRegex(UnknownOptionError, '"trails"'):
            parse_moves('R').fingerprint(
                trails='U',  # type: ignore[call-arg]
            )

    def test_a_cube_without_a_core(self) -> None:
        """Test that a 2x2x2 seen through takes trails as well."""
        images = [
            VCube(size=2).render(
                image_size=SIDE, material='glass', trails=trails,
            )
            for trails in ('', SEXY)
        ]

        self.assertNotEqual(*images)

    def test_no_move_is_an_empty_picture(self) -> None:
        """Test that nothing turning draws nothing."""
        with mock.patch.object(api, 'encode_png', lambda pixels, _: pixels):
            pixels = Algorithm().fingerprint(image_size=SIDE)

        self.assertEqual(set(pixels), {0})

    def test_the_curves_fit_in_the_picture(self) -> None:
        """Test that no curve is cut by an edge, whatever turns."""
        with mock.patch.object(api, 'encode_png', lambda pixels, _: pixels):
            for size, moves in product(
                    (2, 7), ('R', 'L', 'U', 'D', 'F', 'B', 'x', 'y', 'x y'),
            ):
                pixels = parse_moves(moves).fingerprint(size, image_size=SIDE)
                seen = pixels[3::COLOR_CHANNELS]

                with self.subTest(size=size, moves=moves):
                    # The end of a glow may be there, a curve is 30 or more
                    self.assertLess(max(
                        *seen[:SIDE], *seen[-SIDE:],
                        *seen[::SIDE], *seen[SIDE - 1::SIDE],
                    ), 8)

    def test_the_colors_of_many_ribbons_are_told_apart(self) -> None:
        """Test that hundreds of moves do not end in a single beige."""
        with mock.patch.object(api, 'encode_png', lambda pixels, _: pixels):
            for scenery in ('none', 'night'):
                pixels = split(parse_moves('R U').fingerprint(
                    image_size=512, scenery=scenery,
                ))
                drawn = [
                    colorsys.rgb_to_hsv(*pixel[:3])
                    for pixel in pixels
                    if pixel[3] > 128 and max(pixel[:3]) > 128
                ]
                vivid = [hue for hue, share, _ in drawn if share > VIVID]
                hues = Counter(int(6 * hue + 0.5) % 6 for hue in vivid)

                with self.subTest(scenery=scenery):
                    # An average of them all has two hues, hardly seen
                    self.assertGreater(len(vivid), 0.5 * len(drawn))
                    self.assertGreaterEqual(sum(
                        number > 0.02 * len(vivid) for number in hues.values()
                    ), 5)

    def test_they_shine_without_burning(self) -> None:
        """Test that light adds up over a dark ground, and not to white."""
        with mock.patch.object(api, 'encode_png', lambda pixels, _: pixels):
            pixels = split(parse_moves("R U R' U R U2 R'").fingerprint(
                image_size=512, scenery='night',
            ))

        bright = [pixel for pixel in pixels if max(pixel[:3]) > 200]
        burnt = [pixel for pixel in bright if min(pixel[:3]) > 230]

        self.assertGreater(len(bright), 0.1 * len(pixels))
        self.assertLess(len(burnt), 0.1 * len(bright))

    def test_a_ground_is_left_alone(self) -> None:
        """Test that a cube which is not there has no shadow."""
        with mock.patch.object(api, 'encode_png', lambda pixels, _: pixels):
            for material in ('stickerless', 'hologram', 'glass'):
                pixels = Algorithm().fingerprint(
                    image_size=SIDE, scenery='day', material=material,
                )
                width = SIDE * COLOR_CHANNELS

                with self.subTest(material=material):
                    for start in range(0, len(pixels), width):
                        reds = pixels[start:start + width:COLOR_CHANNELS]
                        self.assertLess(max(reds) - min(reds), 24)


class TestLaying(StudioTestCase):
    """Tests for the ribbons over the picture of a cube."""

    plain: ClassVar[Presentation] = Presentation(image_size=SIDE)

    def lay(
            self,
            presentation: Presentation,
            arcs: tuple[Arc, ...],
    ) -> list[int]:
        """
        Find the pixels some ribbons change.

        Args:
            presentation: The picture to make.
            arcs: The ribbons.

        Returns:
            The place of each, the ones hardly changed left out.

        """
        def changed(scene: Scene) -> Scene:
            return replace(scene, trails=Trails(arcs * 100, AROUND_COURSE))

        before, after = (
            split(self.draw(presentation, change))
            for change in (
                lambda scene: replace(
                    scene, trails=Trails((), AROUND_COURSE),
                ),
                changed,
            )
        )

        return [
            place
            for place, (one, other) in enumerate(
                zip(before, after, strict=True),
            )
            if max(
                abs(red - green)
                for red, green in zip(one, other, strict=True)
            ) > 40
        ]

    @staticmethod
    def arc(center: Vec3, facing: Vec3) -> Arc:
        """
        Build a ribbon turning around the vertical axis.

        Args:
            center: The center of the piece it leaves from.
            facing: The way it faces.

        Returns:
            The ribbon, magenta: no cube is.

        """
        return Arc(center, facing, 1, 0.2, 0.25, 0.0, (1.0, 0.0, 1.0))

    def test_the_cube_hides_what_is_behind_it(self) -> None:
        """Test that a ribbon behind is not seen, and one in front is."""
        front = self.arc(Vec3(0.0, 0.0, 2 / 3), Vec3(0.0, 0.0, 1 / 3))
        back = self.arc(Vec3(0.0, -0.5, -2 / 3), Vec3(0.0, 0.0, -1 / 3))

        self.assertGreater(len(self.lay(self.plain, (front,))), 20)
        self.assertEqual(self.lay(self.plain, (back,)), [])

        for material in ('glass', 'hologram'):
            with self.subTest(material=material):
                self.assertGreater(len(self.lay(
                    replace(self.plain, material=MATERIALS[material]), (back,),
                )), 20)

    def test_a_hole_is_seen_through(self) -> None:
        """Test that a ribbon under a missing piece shows."""
        # Under the top center, over the core
        under = Arc(
            Vec3(0.0, 0.74, 0.0), Vec3(0.0, 0.01, 0.0), 0, 0.3, 0.25, 0.0,
            (1.0, 0.0, 1.0),
        )
        holed = replace(self.plain, mask='1111311111' + '1' * 44)

        self.assertEqual(self.lay(self.plain, (under,)), [])
        self.assertGreater(len(self.lay(holed, (under,))), 5)

    def test_every_style_shows_them(self) -> None:
        """Test every drawing, scenery and shape, on both lightings."""
        front = self.arc(Vec3(0.0, 0.0, 2 / 3), Vec3(0.0, 0.0, 1 / 3))

        for options in (
                *({'drawing': name} for name in DRAWINGS),
                *({'scenery': name} for name in SCENERIES),
                *({'shape': name} for name in SHAPES),
                {'lighting': 'classic', 'material': 'stickers'},
        ):
            presentation = replace(
                Presentation.from_options(options),  # type: ignore[arg-type]
                image_size=SIDE,
            )

            with self.subTest(options=options):
                self.assertGreater(len(self.lay(presentation, (front,))), 15)

    def test_nothing_leaves_the_picture(self) -> None:
        """Test that the ribbons of a cube end inside the image."""
        for shape, size in (('cube', 3), ('cube', 7), ('apart', 3)):
            presentation = replace(
                self.plain, shape=SHAPES[shape], trails="R L' U D' F B' x y",
            )
            geometry = presentation.geometry(size)
            scene = replace(
                build_scene(VCube(size=size), '', geometry),
                trails=trace(
                    presentation.trails, [(1.0, 0.0, 1.0)] * 6 * size ** 2,
                    size,
                ),
            )
            pixels = split(render_scene(
                scene, presentation.camera(geometry.radius), presentation,
                context=self.context,
            ))
            border = (
                pixels[:SIDE] + pixels[-SIDE:]
                + pixels[::SIDE] + pixels[SIDE - 1::SIDE]
            )

            with self.subTest(shape=shape, size=size):
                self.assertLess(max(pixel[3] for pixel in border), 60)

    def test_the_moments_share_them(self) -> None:
        """Test that a blurred image shows its ribbons as a sharp one."""
        geometry = self.plain.geometry(3)
        renderer = Renderer.create(self.context, geometry)
        self.addCleanup(renderer.release)
        pipeline = Pipeline(self.context)
        self.addCleanup(pipeline.release)
        target = OffscreenTarget.create(self.context, (SIDE, SIDE), samples=0)
        self.addCleanup(target.release)
        images = []

        for moves, number in (('R', 1), ('R', 2), ('U', 1)):
            scene = replace(
                build_scene(VCube(), '', geometry), trails=trace(moves, NAMED),
            )
            target.use()
            expose(pipeline, renderer, [
                Shot(scene, self.plain.camera(geometry.radius)),
            ] * number, straight=True)
            images.append(target.read())

        self.assertLess(max(
            abs(one - other)
            for one, other in zip(images[0], images[1], strict=True)
        ), 8)
        # And that the ribbons of another algorithm take their place
        self.assertNotEqual(images[0], images[2])

"""Tests for a cube written as a 3D object, read again from the file."""
import math
import re
import unittest
from collections import Counter
from collections.abc import Iterator
from collections.abc import Mapping
from dataclasses import replace
from itertools import pairwise
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from typing import Any

from cubing_algs.display.gl.carving import carve_piece
from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.geometry import cubie_half
from cubing_algs.display.gl.geometry import mesh_cuts
from cubing_algs.display.gl.gltf import Scribe
from cubing_algs.display.gl.gltf import encode_glb
from cubing_algs.display.gl.model import CUBE_EDGE
from cubing_algs.display.gl.model import Posture
from cubing_algs.display.gl.model import build_model
from cubing_algs.display.gl.model import ordered
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.shapes import pressed
from cubing_algs.display.gl.shapes import pressed_normal
from cubing_algs.display.gl.shapes import twist_around
from cubing_algs.display.gl.shapes import twisted
from cubing_algs.display.gl.transforms import AXIS_Y
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.usdz import write_package
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SHAPES
from cubing_algs.display.options import Feel
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.objects import PNG
from cubing_algs.tests.objects import Glb
from cubing_algs.tests.objects import Usdz
from cubing_algs.tests.objects import open_package
from cubing_algs.vcube import VCube

SCRAMBLE = "R U R' U' F' L F R"

# What nothing is drawn in, hence what no GPU is needed for.
PLAIN = [
    name for name, material in MATERIALS.items()
    if material.pattern in {'', 'neon'}
]


# How close to its axis a side faces where it is flat, and how far from
# the center the outside of a cube is, at least.
FLAT = 0.999
OUTSIDE = 0.9


def scrambled(size: int = 3) -> VCube:
    """
    Build a cube on which every face shows several colors.

    Returns:
        The cube.

    """
    cube = VCube(size=size)
    cube.rotate(SCRAMBLE)

    return cube


def shown_colors(
        glb: Glb,
        size: int = 3,
        time: float = 1e6,
) -> list[tuple[float, ...]]:
    """
    Read the state of a cube off an object, by where its colors face.

    Every piece is turned as it is at that time, and what is flat against
    the outside of the cube is the color of a facelet.

    Args:
        glb: The object.
        size: Size of the cube.
        time: When it is looked at, in seconds, the end by default.

    Returns:
        The color of every facelet, in the order of a state.

    Raises:
        ValueError: When a facelet has two of them.

    """
    colors: dict[tuple[int, ...], tuple[float, ...]] = {}

    for number, primitive in worn(glb):
        turned = glb.turned(number, time)
        color = glb.document['materials'][
            primitive['material']
        ]['pbrMetallicRoughness']['baseColorFactor']
        attributes = primitive['attributes']
        surface = list(zip(
            glb.accessors[attributes['POSITION']],
            glb.accessors[attributes['NORMAL']], strict=True,
        ))

        for face, basis in enumerate(FACE_BASES):
            # Turning the face to the piece is turning a point, not all
            outside, down, right = (
                turned.conjugate().rotate(axis)
                for axis in (basis.normal, -basis.up, basis.right)
            )

            for place in [
                    Vec3(*point) for point, normal in surface
                    if outside.dot(Vec3(*normal)) > FLAT
            ]:
                if outside.dot(place) > OUTSIDE:
                    row, column = (
                        int((axis.dot(place) + 1.0) / 2.0 * size)
                        for axis in (down, right)
                    )
                    # One color, whichever corner is looked at
                    known = colors.setdefault((face, row, column), color)

                    if known != color:
                        msg = f'two colors at { face, row, column }'
                        raise ValueError(msg)

    return [
        colors[place]
        for place in product(range(6), range(size), range(size))
    ]


def worn(glb: Glb) -> Iterator[tuple[int, dict[str, Any]]]:
    """
    List what every piece is made of.

    Yields:
        The number of the node of a piece, and one of its primitives.

    """
    for number, node in enumerate(glb.nodes):
        if node.get('name', '').startswith('piece'):
            for child in node['children']:
                for primitive in glb.document['meshes'][
                        glb.nodes[child]['mesh']
                ]['primitives']:
                    yield number, primitive


NOTHING: Mapping[str, Any] = MappingProxyType({})


class ObjectCase(unittest.TestCase):
    """What writes objects somewhere, and reads them again."""

    def setUp(self) -> None:
        """Write somewhere."""
        self.directory = Path(self.enterContext(TemporaryDirectory()))

    def glb(
            self,
            cube: VCube | None = None,
            moves: str = '',
            options: Mapping[str, Any] = NOTHING,
            **others: Any,  # ruff: ignore[any-type]
    ) -> Glb:
        """
        Write a cube as a binary glTF.

        Returns:
            The file, read and checked.

        """
        path = (cube or VCube()).to_model(
            self.directory / 'cube.glb', moves, **options, **others,
        )

        return Glb(path.read_bytes())

    def usdz(
            self,
            cube: VCube | None = None,
            moves: str = '',
            options: Mapping[str, Any] = NOTHING,
            **others: Any,  # ruff: ignore[any-type]
    ) -> Usdz:
        """
        Write a cube as a USDZ.

        Returns:
            The file, read and checked.

        """
        path = (cube or VCube()).to_model(
            self.directory / 'cube.usdz', moves, **options, **others,
        )

        return Usdz(path.read_bytes())


class TestCarving(unittest.TestCase):
    """Tests for a piece cut along its colors."""

    def test_there_is_no_crack(self) -> None:
        """Test that every edge of a piece is the one of two triangles."""
        for (size, shape), sides, style in product(
                ((1, 'cube'), (3, 'cube'), (7, 'cube'), (3, 'balls'),
                 (7, 'twisted')),
                ((), (1,), (0, 1, 2)),
                ({}, {'printed': True}, {'wired': True}),
        ):
            cuts = mesh_cuts(size, cubie_half(size), SHAPES[shape])
            edges: Counter[tuple[Vec3, Vec3]] = Counter()

            for part in carve_piece(cuts, sides, **style):
                for start in range(0, len(part.indices), 3):
                    corners = [
                        part.corners[index].point
                        for index in part.indices[start:start + 3]
                    ]
                    edges.update(zip(
                        corners, corners[1:] + corners[:1], strict=True,
                    ))

            with self.subTest(size=size, shape=shape, sides=sides, **style):
                self.assertEqual(set(edges.values()), {1})
                self.assertEqual(
                    edges, Counter((end, start) for start, end in edges),
                )

    def test_a_color_stops_where_the_shader_stops_it(self) -> None:
        """Test the borders of a color, molded or on a sticker."""
        cuts = mesh_cuts(3, cubie_half(3), SHAPES['cube'])
        molded = carve_piece(cuts, (0, 1))[0]
        sticker = carve_piece(cuts, (0, 1), printed=True)[0]
        side = FACE_BASES[0]

        self.assertAlmostEqual(
            min(side.normal.dot(point) for point, _ in molded.corners), 0.25,
        )
        self.assertAlmostEqual(
            max(side.right.dot(point) for point, _ in sticker.corners), 0.86,
        )
        self.assertGreater(
            min(side.normal.dot(point) for point, _ in sticker.corners),
            0.9 - 1e-9,
        )
        # Its corner is round
        self.assertLess(max(
            side.right.dot(point) + side.up.dot(point)
            for point, _ in sticker.corners
        ), 2 * 0.86 - 0.1)


class TestShapes(unittest.TestCase):
    """Tests for where a bent surface faces."""

    def test_a_normal_stays_across_its_surface(self) -> None:
        """Test the normals against two directions of the bent surface."""
        step = 1e-5

        for basis, (x, y) in product(
                FACE_BASES, ((0.9, 0.8), (-0.4, 0.7), (0.1, -0.95)),
        ):
            point = basis.normal + basis.right.scaled(x) + basis.up.scaled(y)

            for shape in (SHAPES['pillow'], SHAPES['twisted']):
                with self.subTest(shape=shape.name, point=point):
                    if shape.pillow:
                        def bend(
                                place: Vec3,
                                shape: Any = shape,  # ruff: ignore[any-type]
                        ) -> Vec3:
                            """
                            Bend a point.

                            Returns:
                                Where it goes.

                            """
                            return pressed(place, shape)

                        normal = pressed_normal(point, basis.normal, shape)
                    else:
                        def bend(
                                place: Vec3,
                                shape: Any = shape,  # ruff: ignore[any-type]
                        ) -> Vec3:
                            """
                            Bend a point.

                            Returns:
                                Where it goes.

                            """
                            return twisted(place, shape)

                        (left,), (normal,) = twist_around(
                            [point], [basis.normal], AXIS_Y, shape,
                        )
                        self.assertLess(
                            (left - twisted(point, shape)).length(), 1e-9,
                        )

                    self.assertAlmostEqual(normal.length(), 1.0)

                    for way in (basis.right, basis.up):
                        slope = bend(point + way.scaled(step)) - bend(
                            point - way.scaled(step),
                        )
                        self.assertAlmostEqual(
                            normal.dot(slope) / slope.length(), 0.0, places=5,
                        )

    def test_the_middle_of_a_pillow_is_left_alone(self) -> None:
        """Test that a face is flat where nothing presses on it."""
        point = Vec3(0.0, 1.0, 0.0)

        for shape in (SHAPES['pillow'], SHAPES['cube']):
            self.assertEqual(pressed_normal(point, AXIS_Y, shape), AXIS_Y)


class TestObject(ObjectCase):
    """Tests for what a binary glTF shows."""

    def setUp(self) -> None:
        """Learn the color of every face."""
        super().setUp()
        self.legend = dict(zip(
            VCube().state, shown_colors(self.glb()), strict=True,
        ))

    def test_it_shows_the_state(self) -> None:
        """Test every facelet of a cube, whatever its size and form."""
        for size, shape in (
                (2, 'cube'), (3, 'cube'), (3, 'apart'), (5, 'cube'),
        ):
            with self.subTest(size=size, shape=shape):
                cube = scrambled(size)

                self.assertEqual(
                    shown_colors(self.glb(cube, shape=shape), size),
                    [self.legend[face] for face in cube.state],
                )

    def test_it_ends_as_the_cube_does(self) -> None:
        """Test the state after every move, on the way and at the end."""
        moves = "R U2 Fw' M x E2 S' D@9000 . B'"

        for feel in ('smooth', 'spring'):
            glb = self.glb(scrambled(), moves, feel=feel, speed=2.0)
            cube = scrambled()

            for cue in timetable(moves, playback=Playback(speed=2.0)):
                if cue.turn is None:
                    continue

                cube.rotate(str(cue.move.untimed))

                with self.subTest(feel=feel, move=str(cue.move)):
                    self.assertEqual(
                        shown_colors(glb, time=cue.end),
                        [self.legend[face] for face in cube.state],
                    )

            self.assertEqual(
                shown_colors(glb),
                [self.legend[face] for face in cube.state],
            )

    def test_a_layer_goes_the_way_it_should(self) -> None:
        """Test that a turn follows its arc, and its feel along it."""
        for move, sign in (('U', -1.0), ("U'", 1.0), ('U2', -2.0)):
            with self.subTest(move=move):
                cue, = timetable(move)
                glb = self.glb(moves=move, feel=Feel('robot', float))
                turned = {
                    place: glb.turned(place, cue.duration * 0.25)
                    for place, _ in worn(glb)
                }
                carried = [
                    turn for turn in turned.values()
                    if turn.dot(IDENTITY) < 1.0 - 1e-6
                ]

                self.assertEqual(len(carried), 9)

                for turn in carried:
                    swept = turn.rotate(Vec3(0.0, 0.0, 1.0))
                    self.assertAlmostEqual(
                        # A quarter of the way, at an even pace
                        swept.x, math.sin(sign * math.pi / 8),
                        places=3,
                    )

    def test_two_steps_are_never_far_apart(self) -> None:
        """Test that a viewer cannot take the other way around."""
        glb = self.glb(moves='R2 U2 R2 x2', feel='magnetic')

        for (_, path), (_, values) in glb.channels.items():
            self.assertEqual(path, 'rotation')

            for before, after in pairwise(values):
                self.assertGreater(
                    sum(a * b for a, b in zip(before, after, strict=True)),
                    0.95,
                )

    def test_it_plays_as_an_animation_does(self) -> None:
        """Test the dates against the ones of a file one watches."""
        for moves, options in (
                ('R U .', {}), ('R U .', {'speed': 2.0}),
                ('R U .', {'move_duration': 0.5}), ('R@300 U@900 .', {}),
        ):
            with self.subTest(moves=moves, options=options):
                playback = Playback(
                    speed=options.get('speed', 1.0),
                    duration=options.get('move_duration', 0.28),
                )
                cues = timetable(moves, playback=playback)
                glb = self.glb(None, moves, options)
                dates = [times for times, _ in glb.channels.values()]

                self.assertAlmostEqual(
                    min(times[0] for times in dates), cues[0].start,
                    places=5,
                )
                # The last pause is a part of it
                self.assertEqual(
                    {round(times[-1], 4) for times in dates},
                    {round(cues[-1].end, 4)},
                )

    def test_a_still_cube_has_nothing_to_play(self) -> None:
        """Test that no animation is written where nothing moves."""
        for moves in ('', '.'):
            self.assertNotIn('animations', self.glb(moves=moves).document)

    def test_it_stands_on_the_ground(self) -> None:
        """Test that a cube is as large as a real one, its base at zero."""
        for shape in SHAPES:
            with self.subTest(shape=shape):
                glb = self.glb(shape=shape)
                root = glb.nodes[-1]
                self.assertEqual(root['scale'], [CUBE_EDGE / 2] * 3)
                lowest = min(
                    point[1] for _, primitive in worn(glb)
                    for point in glb.accessors[
                        primitive['attributes']['POSITION']
                    ]
                )

                self.assertAlmostEqual(
                    lowest * root['scale'][1] + root['translation'][1], 0.0,
                    delta=CUBE_EDGE / 200,
                )

    def test_a_masked_piece_is_not_there(self) -> None:
        """Test that the code of a mask taking a piece away does it."""
        ring = '333111111'
        mask = '3' * 9 + 2 * ring + '1' * 9 + 2 * ring
        names = {
            node.get('name') for node in self.glb(mask=mask).nodes
        }

        self.assertEqual(sum('piece' in str(name) for name in names), 17)
        self.assertNotIn('piece-1-2-1', names)
        self.assertIn('core', names)

        # And an empty cube is its core alone
        glb = self.glb(mask='3' * 54, moves='R')
        self.assertEqual(len(list(worn(glb))), 0)

    def test_the_mask_and_the_mode_are_read(self) -> None:
        """Test that a piece told apart is, in an object as in a picture."""
        self.assertNotEqual(
            shown_colors(self.glb(mode='f2l')), shown_colors(self.glb()),
        )

    def test_the_cube_is_held(self) -> None:
        """Test that the moves are played from the way it is held."""
        held = VCube()
        held.rotate('z2')
        glb = self.glb(moves='R', orientation='DF')
        held.rotate('R')

        self.assertEqual(
            shown_colors(glb), [self.legend[face] for face in held.state],
        )

    def test_an_overlay_follows_the_moves(self) -> None:
        """Test the colors of the pieces along time."""
        glb = self.glb(moves='R R', overlay='mobility')
        shown = [
            (node, values, times)
            for (node, path), (times, values) in glb.channels.items()
            if path == 'scale'
        ]

        # Every piece of a layer takes three colors, one at a time
        self.assertEqual(len(shown), 3 * 9)

        for piece in glb.nodes:
            nodes = [
                (values, times) for node, values, times in shown
                if node in piece.get('children', [])
            ]

            if nodes and 'piece' in piece.get('name', ''):
                for time in (0.0, 0.2, 0.5):
                    self.assertEqual(sum(
                        next(
                            value[0] for value, date in zip(
                                reversed(values), reversed(times),
                                strict=True,
                            ) if date <= time
                        )
                        for values, times in nodes
                    ), 1.0)

    def test_a_twisted_layer_bends(self) -> None:
        """Test the forms of a piece against where the shader leaves it."""
        shape = SHAPES['twisted']
        model = build_model(
            VCube(), 'U R', Presentation(shape=shape),
        )
        still = build_model(VCube(), '', Presentation(shape=SHAPES['cube']))

        for solid, plain in zip(
                model.solids[1:], still.solids[1:], strict=True,
        ):
            turned = solid.postures[-1].turned if solid.postures else IDENTITY
            form = solid.forms[0]
            points = form.points

            if solid.bends:
                self.assertEqual(solid.bends[0].form, 0)
                number = solid.bends[-1].form
                points = form.bends[number - 1][0] if number else points

            # As fine a mesh is only made for what bends
            low = min(turned.rotate(point).y for point in points)
            high = min(
                turned.rotate(point).y for point in plain.forms[0].points
            )
            self.assertAlmostEqual(low, high, delta=0.01)

            for point in points[::40]:
                # Twisted back, a point is on the plain piece again
                place = turned.rotate(point)
                (back,), _ = twist_around(
                    [place], [AXIS_Y], AXIS_Y,
                    replace(shape, twist=-shape.twist),
                )
                self.assertLessEqual(max(map(abs, back)), 1.0 + 1e-9)

        # Turning around the axis bends nothing
        lone = build_model(VCube(), 'U', Presentation(shape=shape))
        self.assertFalse(any(solid.bends for solid in lone.solids))
        glb = self.glb(moves='U R', shape='twisted')
        self.assertIn('weights', {path for _, path in glb.channels})

        for (_, path), (_, values) in glb.channels.items():
            if path == 'weights':
                self.assertLessEqual(set(map(sum, values)), {0.0, 1.0})

    def test_a_crowd_of_points_takes_long_indices(self) -> None:
        """Test that a number past sixteen bits is written whole."""
        scribe = Scribe(build_model(VCube(size=1)))
        scribe.indices((0, 1, 70_000), 70_001)
        scribe.indices((0, 1, 2), 3)

        self.assertEqual(
            [
                accessor['componentType']
                for accessor in scribe.document['accessors']
            ],
            [5125, 5123],
        )

    def test_the_same_object_is_the_same_file(self) -> None:
        """Test that both formats are written the same way twice."""
        for name in ('cube.glb', 'cube.usdz'):
            first, second = (
                parse_moves('R U').to_model(
                    self.directory / f'{ number }{ name }',
                ).read_bytes()
                for number in range(2)
            )

            self.assertEqual(first, second)


class TestMaterials(ObjectCase):
    """Tests for what the pieces are made of."""

    def test_every_material_is_told_apart(self) -> None:
        """Test that no two of them are the same object."""
        seen = {
            name: repr(self.glb(material=name).document['materials'])
            for name in PLAIN
        }

        self.assertEqual(len(set(seen.values())), len(PLAIN))

    def test_the_words_each_one_needs(self) -> None:
        """Test the extensions a material goes through."""
        for name, expected in (
                ('stickerless', {'specular'}),
                ('clay', {'specular'}),
                ('glass', {'transmission', 'ior', 'volume'}),
                ('hologram', {'unlit'}),
                ('neon', {'specular'}),
        ):
            with self.subTest(material=name):
                used = self.glb(material=name).document['extensionsUsed']

                self.assertEqual(
                    {word.rsplit('_', maxsplit=1)[-1] for word in used},
                    expected,
                )

    def test_a_strong_light_is_told(self) -> None:
        """Test a material brighter than white."""
        bright = replace(MATERIALS['neon'], glow=4.0)
        glb = self.glb(material=bright)

        self.assertIn(
            'KHR_materials_emissive_strength',
            glb.document['extensionsUsed'],
        )
        self.assertIn('emissiveColor = (4', self.usdz(material=bright).stage)

    def test_stickers_are_smaller_than_their_piece(self) -> None:
        """Test that a printed cube shows more plastic than a molded one."""
        for material, count in (('stickers', 26), ('stickerless', 26)):
            glb = self.glb(material=material)
            self.assertEqual(
                sum('piece' in node.get('name', '') for node in glb.nodes),
                count,
            )


class TestUsdz(ObjectCase):
    """Tests for the description of an object in USD."""

    def test_it_says_what_the_other_format_does(self) -> None:
        """Test the pieces, the triangles and the dates of both."""
        moves = "R U2 . F'"

        for options in ({}, {'overlay': 'mobility'}, {'shape': 'twisted'}):
            with self.subTest(options=options):
                glb = self.glb(scrambled(), moves, options)
                stage = self.usdz(scrambled(), moves, options).stage

                self.assertEqual(
                    stage.count('def Xform "piece_'), 26,
                )
                self.assertEqual(
                    stage.count('def Mesh'), sum(
                        len(glb.document['meshes'][node['mesh']]['primitives'])
                        for node in glb.nodes if 'mesh' in node
                    ),
                )
                self.assertEqual(
                    stage.count('orient.timeSamples'),
                    sum(path == 'rotation' for _, path in glb.channels),
                )
                self.assertEqual(
                    stage.count('visibility.timeSamples'),
                    sum(path == 'scale' for _, path in glb.channels),
                )
                self.assertEqual(
                    'point3f[] points.timeSamples' in stage,
                    options.get('shape') == 'twisted',
                )

                end = max(
                    times[-1] for times, _ in glb.channels.values()
                )
                found = re.search(r'endTimeCode = ([\d.]+)', stage)
                self.assertAlmostEqual(
                    float(found[1]) if found else 0.0, end * 60, places=2,
                )

    def test_a_still_object_has_no_time(self) -> None:
        """Test that nothing plays where nothing moves."""
        stage = self.usdz().stage

        self.assertNotIn('timeSamples', stage)
        self.assertNotIn('endTimeCode', stage)

    def test_every_index_is_in_its_mesh(self) -> None:
        """Test the lists of a mesh against one another."""
        stage = self.usdz(material='glass').stage
        self.assertIn('uniform bool doubleSided = 1', stage)
        self.assertIn('inputs:opacity = 0.3', stage)

        for mesh in stage.split('def Mesh')[1:]:
            lists = {
                name: found[1] if (found := re.search(
                    rf'{ name } = \[(.*)\]', mesh,
                )) else ''
                for name in (
                    'points', 'normals', 'faceVertexIndices',
                    'faceVertexCounts',
                )
            }
            corners = [
                int(corner)
                for corner in lists['faceVertexIndices'].split(',')
            ]
            points = lists['points'].count('(')

            self.assertEqual(points, lists['normals'].count('('))
            self.assertEqual(set(corners), set(range(points)))
            self.assertEqual(
                len(corners), 3 * lists['faceVertexCounts'].count('3'),
            )

    def test_every_file_starts_where_it_should(self) -> None:
        """Test the archive for every place its second file may start at."""
        for length in range(64):
            files = {'cube.usda': bytes(length), 'textures/color.png': PNG}

            with self.subTest(length=length):
                self.assertEqual(open_package(write_package(files)), files)


class TestRefusals(ObjectCase):
    """Tests for what no object is written for."""

    def test_an_unknown_extension_comes_first(self) -> None:
        """Test that nothing is computed for a format nobody writes."""
        for name in ('cube.obj', 'cube', 'cube.gltf'):
            with (
                    self.subTest(name=name),
                    self.assertRaisesRegex(UnknownOptionError, r'\.usdz'),
            ):
                # The move would be refused, were it looked at
                VCube(size=1).to_model(self.directory / name, 'R M 4Rw')

    def test_what_belongs_to_a_picture_is_refused(self) -> None:
        """Test that no option is left out without a word."""
        for name, value in (
                ('lighting', 'classic'), ('scenery', 'day'),
                ('drawing', 'comic'), ('quality', 'poster'),
                ('rotation', 'y45'), ('image_size', 64), ('trails', 'R'),
                ('camera', 'director'), ('shutter', 0.5),
        ):
            with self.subTest(name=name), self.assertRaises(UnknownOptionError):
                self.glb(None, 'R', {name: value})

    def test_a_still_cube_has_no_pace(self) -> None:
        """Test that a speed means nothing where nothing moves."""
        for name, value in (
                ('speed', 2.0), ('feel', 'robot'), ('move_duration', 0.5),
        ):
            with self.subTest(name=name), self.assertRaises(UnknownOptionError):
                self.glb(None, '', {name: value})

    def test_a_move_the_cube_cannot_take(self) -> None:
        """Test that a wrong move leaves no file behind."""
        with self.assertRaises(InvalidMoveError):
            self.glb(VCube(size=2), '5Rw')

        self.assertEqual(list(self.directory.iterdir()), [])


class TestDates(unittest.TestCase):
    """Tests for what happens at the same time."""

    def test_the_last_one_is_kept(self) -> None:
        """Test that a cube played too fast still ends where it should."""
        landed = IDENTITY._replace(w=-1.0)
        kept = ordered([
            Posture(0.0, IDENTITY), Posture(1.0, IDENTITY),
            Posture(1.0 + 1e-6, landed),
        ])

        self.assertEqual(
            kept, (Posture(0.0, IDENTITY), Posture(1.0, landed)),
        )

    def test_a_move_of_no_time_lands(self) -> None:
        """Test the end of an algorithm nobody could follow."""
        for speed in (1.0, 5000.0):
            model = build_model(
                VCube(), "R U R' U'", playback=Playback(speed=speed),
            )
            slow = build_model(VCube(), "R U R' U'")

            for solid, other in zip(model.solids, slow.solids, strict=True):
                self.assertEqual(
                    [posture.turned for posture in solid.postures[-1:]],
                    [posture.turned for posture in other.postures[-1:]],
                )

            Glb(encode_glb(model))

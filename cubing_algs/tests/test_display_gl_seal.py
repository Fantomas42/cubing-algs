"""Tests for the cube standing for a text."""
import unittest
from dataclasses import FrozenInstanceError
from itertools import pairwise
from unittest import mock

from cubing_algs.display.gl.seal import LATEST
from cubing_algs.display.gl.seal import TABLES
from cubing_algs.display.gl.seal import identicon
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.palettes import PALETTES
from cubing_algs.vcube import VCube

# What the first version makes of a few texts. **Never to be changed**: a
# failure here means that every seal ever drawn has changed.
FROZEN_1 = {
    'cubing-algs': (
        "F2 B2 R2 U2 R F2 R D2 F' L' F2 L' B U'",
        ('lava', 'photo', 'night', 'cyberpunk', 'cube', 'y45x-34'),
    ),
    '': (
        "R' B R2 U' F L B D B R' U' B2 R2 D",
        ('clay', 'photo', 'rose', 'fire', 'cube', 'y45x-34'),
    ),
    'Ren\u00e9e': (
        "B' R L F2 U' R' F R U F' D' F R L'",
        ('marble', 'photo', 'rose', 'fire', 'balls', 'y32x-30'),
    ),
    'polaris': (
        "B F2 B2 D R F' B2 U' F2 B2 U L' D L",
        ('lava', 'photo', 'day', 'studio', 'cube', 'y58x-30'),
    ),
}

NAMES = ('material', 'drawing', 'scenery', 'palette', 'shape', 'rotation')

TEXTS = [f'text {number}' for number in range(200)]


class TestIdenticon(unittest.TestCase):
    """Tests for what a text gives."""

    def test_the_first_version_is_frozen(self) -> None:
        """Test that a text gives today what it gave the first day."""
        for text, (moves, options) in FROZEN_1.items():
            with self.subTest(text=text):
                seal = identicon(text, 1)

                self.assertEqual(str(seal.algorithm), moves)
                self.assertEqual(
                    seal.options, dict(zip(NAMES, options, strict=True)),
                )

    def test_the_last_version_is_the_default(self) -> None:
        """Test that a version is only named to be kept."""
        self.assertEqual(identicon('a'), identicon('a', LATEST))

    def test_an_accent_is_the_same_both_ways(self) -> None:
        """Test that a name typed on another system keeps its seal."""
        self.assertEqual(identicon('Rene\u0301e'), identicon('Ren\u00e9e'))

    def test_an_unknown_version_is_refused(self) -> None:
        """Test that a version to come is not taken for the last one."""
        with self.assertRaisesRegex(ValueError, 'known: 1'):
            identicon('a', 99)

    def test_every_value_exists(self) -> None:
        """Test that a table names nothing the library lost."""
        for version, tables in TABLES.items():
            for setting in tables.settings:
                named = {
                    'material': [setting.material],
                    'drawing': [setting.drawing],
                    'scenery': setting.sceneries,
                    'shape': tables.shapes,
                }

                for option, values in named.items():
                    with self.subTest(version=version, option=option):
                        self.assertLessEqual(
                            set(values), set(OPTIONS[option].values),
                        )

                self.assertLessEqual(set(setting.palettes), set(PALETTES))

    def test_the_seals_are_told_apart(self) -> None:
        """Test that two texts never share a cube, and that all is used."""
        seals = [identicon(text) for text in TEXTS]
        tables = TABLES[LATEST]

        self.assertEqual(
            len({str(seal.algorithm) for seal in seals}), len(seals),
        )
        self.assertEqual(
            {seal.options['shape'] for seal in seals}, set(tables.shapes),
        )
        self.assertEqual(
            {
                (seal.options['material'], seal.options['drawing'])
                for seal in seals
            },
            {(kind.material, kind.drawing) for kind in tables.settings},
        )

    def test_no_face_turns_twice_in_a_row(self) -> None:
        """Test that no two moves make one, or none."""
        for text in TEXTS:
            for move, following in pairwise(identicon(text).algorithm):
                self.assertNotEqual(move.base_move, following.base_move)

    def test_a_seal_is_not_modified(self) -> None:
        """Test that what stands for a text is not reassigned."""
        with self.assertRaises(FrozenInstanceError):
            identicon('a').options = {}  # type: ignore[misc]


class TestOutputs(unittest.TestCase):
    """Tests for what a seal hands over, nothing being drawn."""

    def test_an_option_wins_over_the_seal(self) -> None:
        """Test that what is asked for replaces what was picked."""
        seal = identicon('cubing-algs')

        with (
                mock.patch.object(VCube, 'render', return_value=b'') as render,
                mock.patch.object(VCube, 'view') as view,
                mock.patch.object(VCube, 'animate', return_value=[]) as animate,
        ):
            seal.render(material='clay', image_size=64)
            seal.view(material='clay', window_size=(64, 64))
            seal.animate('seal.gif', material='clay', speed=2.0)

        asked = {**seal.options, 'material': 'clay'}

        self.assertEqual(render.call_args.kwargs, {**asked, 'image_size': 64})
        self.assertEqual(
            view.call_args.kwargs, {**asked, 'window_size': (64, 64)},
        )
        self.assertEqual(
            animate.call_args.args, (seal.algorithm, 'seal.gif'),
        )
        self.assertEqual(animate.call_args.kwargs, {**asked, 'speed': 2.0})

    def test_the_cube_is_the_scramble(self) -> None:
        """Test that the algorithm leads to the cube shown."""
        seal = identicon('cubing-algs')
        cube = VCube()
        cube.rotate(seal.algorithm)

        self.assertEqual(seal.cube().state, cube.state)

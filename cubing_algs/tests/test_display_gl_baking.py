"""Tests for what a material draws, baked in the textures of an object."""
import io
import unittest
from importlib.util import find_spec
from typing import cast
from unittest import mock

from cubing_algs.display.gl import baking
from cubing_algs.display.gl.baking import EDGE_PIXELS
from cubing_algs.display.gl.baking import LARGEST
from cubing_algs.display.gl.baking import MARGIN
from cubing_algs.display.gl.baking import Atlas
from cubing_algs.display.gl.baking import flattened
from cubing_algs.display.gl.context import GLContextError
from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.gltf import encode_glb
from cubing_algs.display.gl.model import Model
from cubing_algs.display.gl.model import build_model
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.usdz import encode_usdz
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import OVERLAYS
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.objects import Glb
from cubing_algs.tests.objects import Usdz
from cubing_algs.vcube import VCube

# How close to its axis a side faces where it is flat, and how far from
# the center the outside of a cube is, at least.
FLAT = 0.999
OUTSIDE = 0.9

DRAWN = ('marble', 'iridescent', 'lava', 'galaxy')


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


class TestAtlas(unittest.TestCase):
    """Tests for the sides of a cube laid flat."""

    def test_no_side_is_over_another(self) -> None:
        """Test the places given, their margins included."""
        for size, outer, inner in (
                (1, 6, 0), (3, 54, 96), (3, 150, 0), (3, 0, 7),
                (3, 1, 1), (3, 400, 0), (20, 2400, 4000),
        ):
            atlas = Atlas({
                number: number < outer for number in range(outer + inner)
            }, size)
            # A row of pixels is enough: every tile is a square
            rows: dict[int, list[tuple[int, int]]] = {}

            for tile in atlas.tiles.values():
                side = tile.side + 2 * MARGIN

                for row in range(tile.top - MARGIN, tile.top - MARGIN + side):
                    rows.setdefault(row, []).append(
                        (tile.left - MARGIN, side),
                    )

            with self.subTest(size=size, outer=outer, inner=inner):
                self.assertLessEqual(max(atlas.width, atlas.height), LARGEST)
                self.assertLessEqual(max(rows), atlas.height)

                for taken in rows.values():
                    taken.sort()
                    ends = [left + side for left, side in taken]

                    self.assertLessEqual(ends[-1], atlas.width)
                    self.assertTrue(all(
                        end <= left for end, (left, _) in zip(
                            ends, taken[1:], strict=False,
                        )
                    ))

    def test_a_side_is_as_fine_as_it_is_large(self) -> None:
        """Test that a cube takes as many pixels whatever its size."""
        for size in (3, 5):
            self.assertEqual(
                Atlas({0: True}, size).tiles[0].side, EDGE_PIXELS // size,
            )

    def test_a_point_is_laid_the_way_it_is_seen(self) -> None:
        """Test the corners of the front face, up and right."""
        self.assertEqual(flattened(Vec3(1.0, 1.0, 1.0), 2), (1.0, 0.0))
        self.assertEqual(flattened(Vec3(-1.0, -1.0, 1.0), 2), (0.0, 1.0))
        self.assertEqual(flattened(Vec3(0.0, 0.0, 1.0), 2), (0.5, 0.5))


class TestWithoutGpu(unittest.TestCase):
    """Tests for a machine nothing can be baked on."""

    def test_it_says_what_is_missing(self) -> None:
        """Test that the extra is named, for the materials needing it."""
        with (
                mock.patch.dict('sys.modules', {'moderngl': None}),
                self.assertRaisesRegex((GLContextError, ImportError), 'opengl'),
        ):
            build_model(
                VCube(), '', Presentation(material=MATERIALS['marble']),
            )


@unittest.skipUnless(
    probe_gpu(),
    'no OpenGL context available on this machine',
)
class TestTextures(unittest.TestCase):
    """Tests for the textures drawn."""

    @classmethod
    def setUpClass(cls) -> None:
        """Draw on a single context."""
        cls.enterClassContext(shared_context())

    @staticmethod
    def model(material: str, moves: str = '', overlay: str = 'none') -> Model:
        """
        Make an object something is drawn in.

        Returns:
            The object.

        """
        return build_model(VCube(), moves, Presentation(
            material=MATERIALS[material], overlay=OVERLAYS[overlay],
        ))

    def test_both_formats_hold_the_textures(self) -> None:
        """Test which materials give a light of their own."""
        for name in DRAWN:
            with self.subTest(material=name):
                model = self.model(name)
                glb = Glb(encode_glb(model))
                usdz = Usdz(encode_usdz(model))
                glowing = name in {'lava', 'galaxy'}

                self.assertEqual(
                    [image['name'] for image in glb.document['images']],
                    ['color', 'glow'] if glowing else ['color'],
                )
                self.assertEqual(
                    'textures/glow.png' in usdz.files, glowing,
                )
                self.assertIn('primvars:st', usdz.stage)

    def test_the_same_cube_is_baked_the_same(self) -> None:
        """Test that a texture does not change from a call to another."""
        self.assertEqual(
            self.model('marble').textures, self.model('marble').textures,
        )

    def test_the_colors_of_an_overlay_are_baked(self) -> None:
        """Test that a side is laid once per color it takes."""
        still = self.model('marble', 'R', 'mobility')
        plain = self.model('marble', 'R')

        self.assertTrue(still.textures and plain.textures)
        self.assertTrue(any(len(solid.coats) > 1 for solid in still.solids))
        self.assertNotEqual(still.textures, plain.textures)

    @unittest.skipUnless(find_spec('PIL'), 'Pillow is not installed')
    def test_a_side_has_its_color(self) -> None:
        """Test the texture where the sides of a solved cube read it."""
        # ruff: ignore[import-outside-top-level]
        from PIL import Image

        with mock.patch.object(baking, 'EDGE_PIXELS', EDGE_PIXELS):
            model = self.model('marble')

        textures = model.textures
        picture = Image.open(
            io.BytesIO(textures.color if textures else b''),
        ).convert('RGB')
        self.assertGreater(picture.width, 512)
        darkest = []

        for solid in model.solids[1:]:
            for form, places in zip(
                    solid.forms, solid.coats[0].places, strict=True,
            ):
                darkest += [
                    min(cast('tuple[int, ...]', picture.getpixel((
                        min(int(across * picture.width), picture.width - 1),
                        min(int(down * picture.height), picture.height - 1),
                    ))))
                    for point, normal, (across, down) in zip(
                        form.points, form.normals, places, strict=False,
                    ) if normal.y > FLAT and point.y > OUTSIDE
                ]

        # The top is white, the marble of any other color being darker
        self.assertGreater(len(darkest), 9)
        self.assertGreater(min(darkest), 150)

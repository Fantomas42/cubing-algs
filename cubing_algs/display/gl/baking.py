"""
What a material draws in the pieces, baked in textures.

The veins of a marble or the cracks of a lava are computed by a shader,
from the place of every point in the cube. No file holding a 3D object
can say that: every side of every piece is laid flat on a picture instead,
and the very same shader, ``glsl/pattern.glsl``, draws in it.

The GPU is needed here, and here alone, to write a 3D object.
"""
import math
from collections.abc import Mapping
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from dataclasses import field
from struct import pack
from typing import NamedTuple

from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.pipeline import SCREEN_VERTICES
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import build_program
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.uniforms import material_uniforms
from cubing_algs.display.gl.uniforms import write_uniforms
from cubing_algs.display.options import Material

# How many pixels an edge of the cube takes in a texture, all its pieces
# together, and the most a side of a piece may take.
EDGE_PIXELS = 384
SIDE_PIXELS = 160

# The side of a groove is seen in a groove: how much smaller it is baked.
GROOVE_SHARE = 4

# The room left around a side, and the largest texture there is: any
# telephone takes it.
MARGIN = 3
LARGEST = 2048

# The patterns giving a light of their own.
GLOWING = frozenset({'lava', 'galaxy'})

# What the brightest light a texture holds is worth, white being one.
GLOW_PEAK = 4.0

# A corner of a triangle to bake: its place on the texture, the one its
# pattern is read at, and its color.
BAKED_FORMAT = '2f 3f 3f'
BAKED_ATTRIBUTES = ('in_flat', 'in_place', 'in_paint')
BAKED_PACKING = '<8f'

type Flat = tuple[float, float]


class Tile(NamedTuple):
    """Where a side of a piece is laid, in pixels, from the top left."""

    left: int
    top: int
    side: int


class Textures(NamedTuple):
    """
    The pictures an object wears, as PNG files.

    ``glow`` is empty for a material giving no light. Its white is worth
    ``GLOW_PEAK``.
    """

    color: bytes
    glow: bytes


def flattened(point: Vec3, patch: int) -> Flat:
    """
    Lay a point of a piece flat.

    Args:
        point: The point, the half extent of the piece being one.
        patch: The face of the piece it is on, edges included.

    Returns:
        Its place, from 0 to 1 both ways, from the top left of the face.

    """
    normal, right, up = FACE_BASES[patch]
    depth = normal.dot(point)

    return (
        0.5 + 0.5 * right.dot(point) / depth,
        0.5 - 0.5 * up.dot(point) / depth,
    )


@dataclass(slots=True)
class Atlas:
    """
    The texture all the sides of a cube are laid on.

    ``sides`` tells for every side to lay, by any key, whether it faces the
    outside of the cube, where it is seen at its largest.
    """

    sides: Mapping[object, bool]
    size: int
    corners: list[bytes] = field(init=False, default_factory=list)
    tiles: dict[object, Tile] = field(init=False, default_factory=dict)
    width: int = field(init=False, default=1)
    height: int = field(init=False, default=1)

    def __post_init__(self) -> None:
        """Give every side its place, the large ones first."""
        largest = min(EDGE_PIXELS // self.size, SIDE_PIXELS)

        while not self.lay(largest):
            largest = largest * 7 // 8

    def lay(self, largest: int) -> bool:
        """
        Try and give every side its place.

        Args:
            largest: How many pixels the side of the large ones takes.

        Returns:
            True when they all hold in the largest texture there is.

        """
        smallest = max(largest // GROOVE_SHARE, 1)
        areas = {True: largest + 2 * MARGIN, False: smallest + 2 * MARGIN}
        area = sum(areas[outer] ** 2 for outer in self.sides.values())
        # Whole rows of the large ones, for the texture to be a square
        across = max(math.ceil(math.sqrt(area) / areas[True]), 1)
        self.width = across * areas[True]
        left = top = tallest = 0

        for key in sorted(self.sides, key=lambda key: not self.sides[key]):
            room = areas[self.sides[key]]

            if left + room > self.width:
                left, top, tallest = 0, top + tallest, 0

            self.tiles[key] = Tile(
                left + MARGIN, top + MARGIN, room - 2 * MARGIN,
            )
            left += room
            tallest = max(tallest, room)

        self.height = top + tallest

        return max(self.width, self.height) <= LARGEST

    def place(self, key: object, flat: Flat) -> Flat:
        """
        Find a point of a side on the texture.

        Args:
            key: The side.
            flat: The place of the point in it, as ``flattened()`` says.

        Returns:
            Its place on the texture, from 0 to 1 both ways, from its top
            left.

        """
        tile = self.tiles[key]

        return (
            (tile.left + flat[0] * tile.side) / self.width,
            (tile.top + flat[1] * tile.side) / self.height,
        )

    def add(
            self,
            places: Sequence[Flat],
            points: Sequence[Vec3],
            indices: Sequence[int],
            color: Color,
    ) -> None:
        """
        Add triangles to bake.

        Args:
            places: Where each corner is on the texture.
            points: Where its pattern is read, in the cube at rest.
            indices: The corners of the triangles.
            color: Their color, in light.

        """
        packed = [
            pack(BAKED_PACKING, *place, *point, *color)
            for place, point in zip(places, points, strict=True)
        ]
        self.corners += [packed[index] for index in indices]

    def bake(self, material: Material) -> Textures:
        """
        Draw what the material draws in every side.

        Args:
            material: The material.

        Returns:
            The textures.

        """
        size = (self.width, self.height)
        glowing = [False, True] if material.pattern in GLOWING else [False]
        baked = []

        with ExitStack() as built:
            context = create_standalone_context()
            built.callback(context.release)
            # There, or the context would have said what is missing
            # ruff: ignore[import-outside-top-level]
            import moderngl

            program = build_program(context, 'bake')
            built.callback(program.release)
            spread = build_program(context, 'spread')
            built.callback(spread.release)
            corners = context.buffer(b''.join(self.corners))
            built.callback(corners.release)
            flat = context.vertex_array(
                program, [(corners, BAKED_FORMAT, *BAKED_ATTRIBUTES)],
            )
            built.callback(flat.release)
            screen = context.vertex_array(spread, [])
            built.callback(screen.release)
            drawn = OffscreenTarget.create(context, size, 0)
            built.callback(drawn.release)
            picture = OffscreenTarget.create(context, size, 0)
            built.callback(picture.release)
            texture = context.texture(size, 4)
            built.callback(texture.release)

            context.enable_only(moderngl.NOTHING)
            write_uniforms(program, material_uniforms(material) | {
                'scene_time': 0.0, 'glow_peak': GLOW_PEAK,
            })
            write_uniforms(spread, {'baked': 0, 'spread_reach': MARGIN})

            for glow in glowing:
                drawn.use((0.0, 0.0, 0.0, 0.0))
                write_uniforms(program, {'glowing': glow})
                flat.render(moderngl.TRIANGLES)
                texture.write(drawn.read())
                picture.use()
                texture.use(0)
                screen.render(moderngl.TRIANGLES, vertices=SCREEN_VERTICES)
                baked.append(encode_png(picture.read(), size))

        return Textures(*baked, *[b''] * (2 - len(baked)))

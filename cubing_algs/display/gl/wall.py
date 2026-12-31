"""
A wall of cubes, as a scene like any other.

Every cube of it shows one side: the nine pieces of its front are drawn
as the ones of a 3x3x3 are, by the very same programs, and a dark block
stands for the rest of it. The whole wall is scaled to the room of a
single cube, so that the grounds, the shadows and the camera know no
better.

Pure Python, no GPU here.
"""
import math
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from functools import lru_cache
from itertools import product
from typing import Self
from typing import cast
from typing import override

from cubing_algs.constants import FACE_ORDER
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import CAMERA_NEAR
from cubing_algs.display.gl.constants import LIGHT_GAP
from cubing_algs.display.gl.constants import ROUNDED_GAP
from cubing_algs.display.gl.constants import ROUNDING
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.geometry import Cubie
from cubing_algs.display.gl.geometry import build_rounded_mesh
from cubing_algs.display.gl.geometry import cubie_half
from cubing_algs.display.gl.geometry import mesh_cuts
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import SIDE_NUMBER
from cubing_algs.display.gl.scene import Anchor
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import CubieInstance
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_color
from cubing_algs.display.gl.scene import plastic_color
from cubing_algs.display.gl.transforms import Mat4
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.image import ImageDisplay
from cubing_algs.display.options import LIGHT
from cubing_algs.display.options import PIXEL
from cubing_algs.display.options import POSTER
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Drawing
from cubing_algs.display.options import FingerprintOptions
from cubing_algs.display.options import MosaicOptions
from cubing_algs.display.options import Shape
from cubing_algs.exceptions import MosaicError
from cubing_algs.vcube import VCube

# The cubes of a wall, and the side of theirs it is made of.
CUBE_SIZE = 3
FRONT = 2

# How far from one another two cubes stand, their side being 2.
CUBE_PITCH = 2.04

# Half the side of the block standing for the rest of a cube: it runs into
# the next ones, far enough for their rounded corners to leave no hole
# where four cubes meet. A cube which is a pillow, or made of balls, hides
# less. Then how far it goes behind the front pieces.
BLOCK_SIDE = 1.08
SMALL_BLOCK = 0.78
BLOCK_FRONT = 0.4

# The quarter turns a cube may have made before its pattern was carved: two
# cubes side by side would otherwise wear the very same.
TURNED: tuple[Anchor, ...] = tuple(
    (one * x, other * y, one * other * even * z)
    for (x, y, z), even in (
        ((1, 2, 3), 1), ((2, 3, 1), 1), ((3, 1, 2), 1),
        ((1, 3, 2), -1), ((3, 2, 1), -1), ((2, 1, 3), -1),
    )
    for one, other in product((1, -1), repeat=2)
)

# How far in them the next cube of a row is, and the one below.
TURN_STEPS = (7, 11)

# The radius of the core of a wall: far less than a pixel, deep in it.
NO_CORE = 0.001

# How many walls keep their geometry: one is only ever drawn at a time.
WALLS = 4

# How many cubes are drawn at the most, 4 million triangles.
WALL_LIMIT = 15000

# The longest side of a picture when nothing is said, in pixels.
WALL_IMAGE_SIZE = 1320

# Where a wall is looked at from when nothing is said.
WALL_ROTATION = 'y0'

# How much of the picture a wall takes, when nothing around it needs more.
WALL_FILL = 0.98

# How many stickers there are across the picture of a single cube, which
# the lines and the dots of a drawing are made for, and how many pixels of
# a sprite a sticker of a wall is given.
CUBE_STICKERS = 5
STICKER_PIXELS = 3

# How much the wall may lean before a picture stops widening, as the
# tangent of half of what the camera sees.
WIDEST = 5.0


@dataclass(frozen=True, slots=True)
class WallGeometry(CubeGeometry):
    """
    The pieces of a wall of cubes, and where they stand.

    The place of a piece on its grid is the one it has in its own cube,
    and its center the one it has in the wall, both at the size of a
    single cube: ``scale`` is what the wall is then drawn at.
    """

    @property
    @override
    def cavity(self) -> float:
        """
        Measure the room left for the core of a cube.

        Returns:
            None: a wall has no middle.

        """
        return 0.0

    @property
    @override
    def core(self) -> float:
        """
        Size the ball core.

        Returns:
            Next to nothing: a wall has none, and it is drawn all the same.

        """
        return self.scale * NO_CORE

    @property
    @override
    def reach(self) -> float:
        """
        Measure how far from the middle the outermost cube goes.

        Returns:
            The distance to the corner of the closed wall, in world units.

        """
        return self.extent.length()

    @override
    def radius_at(self, spread: float) -> float:
        """
        Measure the sphere the wall fits in when it stands open.

        Args:
            spread: How far every piece has flown.

        Returns:
            The radius of its bounding sphere, in world units.

        """
        return self.reach * (1.0 + spread)

    @override
    def lowest(self, upward: Vec3, spread: float) -> float:
        """
        Find how low the wall goes.

        Args:
            upward: Which way is up, as the wall sees it.
            spread: How far every piece has flown.

        Returns:
            The height of its lowest point.

        """
        return -(1.0 + spread) * sum(
            abs(side * share)
            for side, share in zip(self.extent, upward, strict=True)
        )

    def corners(self) -> list[Vec3]:
        """
        Find the corners of what the wall takes, however it is bent.

        Returns:
            The eight of them, in world units.

        """
        shape = self.shape
        x, y, z = self.extent.scaled(1.0 + shape.spread)

        if shape.twist:
            lean = math.sin(min(abs(shape.twist) * y, math.pi / 2))
            x, z = x + z * lean, z + x * lean

        return [
            Vec3(right * x, up * y, ahead * z)
            for right, up, ahead in product((-1.0, 1.0), repeat=3)
        ]


@lru_cache(maxsize=WALLS)
def build_wall_geometry(
        columns: int,
        rows: int,
        gap: float,
        shape: Shape,
        *,
        solid: bool = True,
) -> WallGeometry:
    """
    Place the pieces of a wall.

    Args:
        columns: How many cubes there are in a row.
        rows: How many rows of them there are.
        gap: Share of a slot left between two pieces.
        shape: The form of the pieces, of the cubes and of the wall.
        solid: Whether the cubes hide what is behind them. The ones seen
            through have nothing behind their front, and neither do the
            ones whose pieces stand apart.

    Returns:
        The mesh of a piece and where each one stands, nine of them per
        cube, row after row from the top, then the blocks behind them.

    """
    half = cubie_half(CUBE_SIZE, gap)
    wide, high = (
        CUBE_PITCH * (count - 1) / 2 + 1.0 for count in (columns, rows)
    )
    scale = 1.0 / max(wide, high)
    longest = max(columns, rows)

    # As fine as the pieces of a cube of as many are, seen from as far
    steps, rounding, cuts = mesh_cuts(
        CUBE_SIZE * longest, half * scale, shape,
    )
    mesh = build_rounded_mesh(
        half, steps if longest > 1 or rounding > ROUNDING else 2,
        rounding, cuts,
    )
    slot = 2.0 / CUBE_SIZE
    middles = [
        Vec3(
            CUBE_PITCH * column - wide + 1.0,
            high - 1.0 - CUBE_PITCH * row,
            0.0,
        )
        for row in range(rows)
        for column in range(columns)
    ]

    return WallGeometry(
        size=CUBE_SIZE,
        half=half,
        corner=max(vertex.position.length() for vertex in mesh.vertices),
        mesh=mesh,
        cubies=tuple([
            Cubie(x, y, FRONT, middle + Vec3(
                (x - 1) * slot, (y - 1) * slot, slot,
            ))
            for middle in middles
            for y in reversed(range(CUBE_SIZE))
            for x in range(CUBE_SIZE)
        ] + [
            Cubie(1, 1, 1, middle) for middle in middles
            if solid and not shape.spread
        ]),
        rounded=True,
        shape=shape,
        scale=scale,
        extent=Vec3(wide, high, 1.0).scaled(scale),
    )


def block_instance(
        geometry: WallGeometry,
        cubie: Cubie,
        colors: tuple[Color, ...],
) -> CubieInstance:
    """
    Stand a block for what is behind the front of a cube.

    Args:
        geometry: The wall.
        cubie: The piece in the middle of the cube, which it stands for.
        colors: What is painted on its sides, none of which is outside.

    Returns:
        The block.

    """
    scale, half = geometry.scale, geometry.half
    side = (
        SMALL_BLOCK if geometry.shape.pillow or geometry.is_round
        else BLOCK_SIDE
    )
    # Into the next cubes, and never out of the wall
    (left, right), (low, high) = (
        (max(place - side, -edge), min(place + side, edge))
        for place, edge in (
            (cubie.center.x, geometry.extent.x / scale),
            (cubie.center.y, geometry.extent.y / scale),
        )
    )

    return CubieInstance(
        cubie,
        Mat4((
            (right - left) / 2 / half * scale, 0.0, 0.0, 0.0,
            0.0, (high - low) / 2 / half * scale, 0.0, 0.0,
            0.0, 0.0, (BLOCK_FRONT + 1.0) / 2 / half * scale, 0.0,
            (left + right) / 2 * scale, (low + high) / 2 * scale,
            (BLOCK_FRONT - 1.0) / 2 * scale, 1.0,
        )),
        colors,
    )


def build_wall_scene(
        faces: Sequence[Sequence[str]],
        geometry: WallGeometry,
        palette: str,
        *,
        printed: bool = False,
) -> Scene:
    """
    Build the scene of a wall.

    Args:
        faces: The nine letters every cube shows, row after row.
        geometry: The pieces of a wall of that many cubes.
        palette: Name of the color palette.
        printed: Whether the colors are the ones of stickers. A ball is
            otherwise of its color all around.

    Returns:
        The wall, ready to be drawn as a cube is.

    """
    display = ImageDisplay(VCube(), palette)
    plastic = plastic_color(display)
    around = geometry.is_round and not printed
    painted: dict[str, tuple[Color, ...]] = {
        letter: tuple([
            build_color(display.get_sticker_fill(letter, '1'))
            if side == FRONT or around else plastic
            for side in range(SIDE_NUMBER)
        ])
        for letter in FACE_ORDER
    }
    scale = geometry.scale
    away = scale * (1.0 + geometry.shape.spread)
    letters = [letter for row in faces for face in row for letter in face]
    bare = (plastic,) * SIDE_NUMBER
    further, lower = TURN_STEPS
    turned = [
        TURNED[(row * lower + column * further) % len(TURNED)]
        for row, line in enumerate(faces)
        for column, _ in enumerate(line)
    ]

    return Scene(geometry, tuple([
        CubieInstance(
            cubie,
            Mat4((
                scale, 0.0, 0.0, 0.0,
                0.0, scale, 0.0, 0.0,
                0.0, 0.0, scale, 0.0,
                cubie.center.x * away, cubie.center.y * away,
                cubie.center.z * away, 1.0,
            )),
            painted[letter],
            turned[number // CUBE_SIZE ** 2],
        )
        for number, (cubie, letter) in enumerate(
            zip(geometry.cubies, letters, strict=False),
        )
    ] + [
        block_instance(geometry, cubie, bare)
        for cubie in geometry.cubies[len(letters):]
    ]), plastic)


def fitted_drawing(drawing: Drawing, columns: int, rows: int) -> Drawing:
    """
    Draw as finely as the stickers of a wall ask for.

    Args:
        drawing: The style asked for, whose lines, dots and pixels are
            shares of the picture of a single cube.
        columns: How many cubes there are in a row.
        rows: How many rows of them there are.

    Returns:
        The same style, its shares being the ones of a wall.

    """
    stickers = CUBE_SIZE * min(columns, rows)
    share = min(CUBE_STICKERS / stickers, 1.0)
    pitch = drawing.pitch * share

    if drawing.finish == PIXEL:
        pitch = max(pitch, min(1 / (STICKER_PIXELS * stickers), drawing.pitch))

    return replace(drawing, line=drawing.line * share, pitch=pitch)


def check_wall(columns: int, rows: int) -> None:
    """
    Refuse a wall of more cubes than are drawn.

    Args:
        columns: How many cubes there are in a row.
        rows: How many rows of them there are.

    Raises:
        MosaicError: When there are more than ``WALL_LIMIT`` of them.

    """
    if columns * rows > WALL_LIMIT:
        msg = (
            f'A wall is drawn up to { WALL_LIMIT } cubes, '
            f'got { columns } x { rows }'
        )
        raise MosaicError(msg)


@dataclass(frozen=True, slots=True)
class WallPresentation(Presentation):
    """
    How a wall is turned into a picture.

    ``columns`` and ``rows`` are how many cubes it is made of, which the
    proportions of the picture follow.
    """

    columns: int = field(default=1, kw_only=True)
    rows: int = field(default=1, kw_only=True)

    @classmethod
    def of(cls, columns: int, rows: int, options: MosaicOptions) -> Self:
        """
        Describe the picture a set of options asks for.

        Args:
            columns: How many cubes there are in a row.
            rows: How many rows of them there are.
            options: The options, by name.

        Returns:
            The picture.

        Raises:
            MosaicError: When the wall is too large to be drawn, or when
                its light cannot be followed on the shape asked for.

        """
        check_wall(columns, rows)

        presentation = cls.from_options(cast('FingerprintOptions', options))

        if presentation.quality == POSTER and presentation.shape.deformed:
            msg = (
                'The poster quality follows no light on a wall whose cubes '
                f'are bent: shape "{ presentation.shape.name }" is drawn in '
                'realtime'
            )
            raise MosaicError(msg)

        return replace(
            presentation,
            columns=columns, rows=rows,
            image_size=options.get('image_size') or WALL_IMAGE_SIZE,
            rotation=presentation.rotation or WALL_ROTATION,
            drawing=fitted_drawing(presentation.drawing, columns, rows),
        )

    @property
    @override
    def size(self) -> tuple[int, int]:
        """
        Give the size of the image, in the proportions of the wall.

        Returns:
            Width and height, in pixels, the longest being ``image_size``.

        """
        longest = max(self.columns, self.rows)

        return (
            max(round(self.image_size * self.columns / longest), 1),
            max(round(self.image_size * self.rows / longest), 1),
        )

    def wall(self) -> WallGeometry:
        """
        Build the pieces of the wall.

        Returns:
            The mesh of one, and where they all stand.

        """
        return build_wall_geometry(
            self.columns, self.rows,
            LIGHT_GAP if self.material.body == LIGHT else ROUNDED_GAP,
            self.shape,
            solid=self.material.body == SOLID,
        )

    def scene(self, faces: Sequence[Sequence[str]]) -> Scene:
        """
        Build the wall.

        Args:
            faces: The nine letters every cube shows, row after row.

        Returns:
            Its scene.

        """
        return build_wall_scene(
            faces, self.wall(), self.palette, printed=self.material.printed,
        )

    def framed(self, aspect: float) -> OrbitCamera:
        """
        Build the camera framing the wall.

        A sphere around it would leave most of the picture empty: it is
        framed on its corners, wherever it is looked at from.

        Args:
            aspect: Width over height ratio of the picture.

        Returns:
            The camera, looking at the middle of the wall.

        """
        camera = OrbitCamera.from_rotation(
            self.rotation, self.distance, 1.0, aspect,
        )
        view = camera.view()
        half = 0.0

        for corner in self.wall().corners():
            x, y, z = view.transform_point(corner)
            half = max(
                half, max(abs(y), abs(x) / aspect) / max(-z, CAMERA_NEAR),
            )

        camera.fov = 2 * math.atan(
            min(half / min(self.fill, WALL_FILL), WIDEST),
        )

        return camera

"""
The picture a cube makes when its light is truly followed.

``quality='poster'`` draws the very ``Scene`` the renderer does, its pieces
where their matrices put them, by following paths of light from one bounce
to the next: glass bends what is behind it, a color spills on its neighbor
and a shadow is what the light does not reach. A sample of every pixel is
a drawing of its own, and a picture is the sum of hundreds of them.

What is drawn is drawn on the machine of somebody working: a GPU busy for
a second is a desktop frozen for a second, and one busy for longer is reset
by its driver. So a sample is cut in tiles, each waited for before the next
one is asked for, and their side follows the time they take. The same
samples are drawn whatever the tiles, always in the same order: a picture
is the same to the last bit however busy the machine was.

The pieces are handed over in a texture, sorted in boxes within boxes for a
ray to skip the ones it does not go near. moderngl is imported lazily, as
everywhere else in this sub-module.
"""
import math
import struct
import time
from collections.abc import Iterator
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from functools import lru_cache
from itertools import product
from itertools import starmap
from typing import TYPE_CHECKING
from typing import NamedTuple
from typing import Self

from cubing_algs.display.gl import states
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.context import allocating
from cubing_algs.display.gl.shapes import pressed
from cubing_algs.display.gl.shapes import twisted
from cubing_algs.display.gl.transforms import ORIGIN
from cubing_algs.display.gl.transforms import Mat4
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.options import POSTER

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Mapping

    import moderngl

    from cubing_algs.display.gl.pipeline import Pipeline
    from cubing_algs.display.gl.scene import CubieInstance
    from cubing_algs.display.gl.scene import Scene
    from cubing_algs.display.options import Shape

# How many samples a pixel is given: in an image, in a frame of an
# animation, which is seen for a moment, and in a window left alone.
IMAGE_PATHS = 512
FRAME_PATHS = 64
WINDOW_PATHS = 512

# How long a tile should take, in seconds, and how long a window spends on
# its samples in a frame: what is left of it is for everything else.
TILE_TIME = 0.015
WINDOW_BUDGET = 0.008

# How many samples the picture in real time is gone from a window at: the
# first ones are too few to be looked at.
FADED_PATHS = 32

# The side of the first tile, in pixels, nothing being known of the time
# it takes, the smallest one, and how fast it may grow.
FIRST_TILE = 64
SMALLEST_TILE = 8
TILE_GROWTH = 1.5

# How many times the light may bounce, and how many more for a layer of
# the cube beyond the third: it takes two to go through a piece of glass.
BOUNCES = 16
LAYER_BOUNCES = 5

# How a channel is stored where samples are added up, and in the tables.
SUM_TYPE = 'f4'
FLOAT_SIZE = 4

# What is told of a piece: how it is seen from, its place, its anchor and
# its six colors, four values each.
PIECE_TEXELS = 11

# What is told of a box: its two corners, four values each.
BOX_TEXELS = 2

# How many rows of a table are one under the other, the next ones going on
# beside them: a wall of cubes has more than a texture is high.
TABLE_ROWS = 8192

# How much larger than its corners tell the box of a bent piece is, as a
# share of half of it: a side is rounder than what they draw.
BENT_MARGIN = 0.15

# Where a piece is looked at to find its box, once it is bent.
BENT_CORNERS = tuple(
    Vec3(*map(float, corner)) for corner in product((-1, 0, 1), repeat=3)
)

# Where the passes finishing a picture read its three sums.
SUMS = {'traced_cube': 3, 'traced_seen': 4, 'traced_shade': 5}

# Where the program reads its two tables.
TABLES = {'piece_table': 0, 'box_table': 1}


@dataclass(frozen=True, slots=True)
class Tracing:
    """
    How much is spent on following the light of a picture.

    ``paths`` is how many samples a pixel gets and ``first`` the number of
    the first one, which tells the moments of a blurred image apart.
    ``budget`` is how many seconds may be spent on it at once, zero for as
    long as it takes: a window comes back to it at every frame.
    """

    paths: int
    first: int = 0
    budget: float = 0.0


def share_paths(
        quality: str,
        paths: int,
        number: int = 0,
        moments: int = 1,
) -> Tracing | None:
    """
    Tell what is spent on a moment of a picture, the light being followed.

    Args:
        quality: How the picture is computed.
        paths: How many samples a pixel of it is given.
        number: The number of the moment.
        moments: How many there are, sharing the samples.

    Returns:
        What the moment is given of them, nothing in real time.

    """
    if quality != POSTER:
        return None

    share = math.ceil(paths / moments)

    return Tracing(share, number * share)


class Box(NamedTuple):
    """The room something takes, from one corner to the other."""

    low: Vec3
    high: Vec3

    @classmethod
    def around(cls, points: Sequence[Vec3], margin: float = 0.0) -> Self:
        """
        Measure the room points take.

        Args:
            points: The points, one at least.
            margin: How much is left around them.

        Returns:
            The box.

        """
        edge = Vec3(margin, margin, margin)

        return cls(
            Vec3(*map(min, zip(*points, strict=True))) - edge,
            Vec3(*map(max, zip(*points, strict=True))) + edge,
        )

    @property
    def middle(self) -> Vec3:
        """
        Find the middle of the box.

        Returns:
            Its center.

        """
        return self.low.lerp(self.high, 0.5)


def inverse_rows(matrix: Mat4) -> tuple[tuple[float, ...], ...]:
    """
    Read how the world is seen from what a matrix places in it.

    Args:
        matrix: Where it stands, turned, moved or scaled.

    Returns:
        The first three rows of the inverse of the matrix, none when what
        it places is flat, hence nowhere to be met.

    """
    rows = matrix.rows()[:3]
    x, y, z, place = starmap(Vec3, zip(*rows, strict=True))
    volume = x.dot(y.cross(z))

    if not volume:
        return ()

    return tuple(
        (*row, -row.dot(place))
        for row in (
            y.cross(z).scaled(1.0 / volume),
            z.cross(x).scaled(1.0 / volume),
            x.cross(y).scaled(1.0 / volume),
        )
    )


@lru_cache(maxsize=512)
def bent_corners(home: Vec3, half: float, shape: 'Shape') -> tuple[Vec3, ...]:
    """
    Press the corners a bent piece is measured by, once for all frames.

    Args:
        home: Where the piece is, the cube at rest.
        half: Half its side.
        shape: The form of the cube.

    Returns:
        The corners, from the middle of the piece.

    """
    return tuple([
        pressed(home + corner.scaled(half), shape) - home
        for corner in BENT_CORNERS
    ])


def piece_box(scene: 'Scene', instance: 'CubieInstance', model: Mat4) -> Box:
    """
    Measure the room a piece takes.

    Args:
        scene: The cube it is a piece of.
        instance: The piece.
        model: Where it stands, in the world, or in the cube when it is
            bent.

    Returns:
        Its box, never smaller than the piece.

    """
    geometry = scene.geometry
    half, shape = geometry.half, geometry.shape

    if shape.deformed:
        home = instance.cubie.center

        return Box.around(
            [
                twisted(model.transform_point(corner), shape)
                for corner in bent_corners(home, half, shape)
            ],
            half * BENT_MARGIN,
        )

    middle = model.transform_point(ORIGIN)
    reach = Vec3(*(
        half * sum(map(abs, row[:3])) for row in model.rows()[:3]
    ))

    return Box(middle - reach, middle + reach)


def sort_boxes(boxes: Sequence[Box]) -> list[tuple[Box, int, int]]:
    """
    Sort boxes within boxes, for a ray to skip many of them at once.

    Args:
        boxes: The box of every piece.

    Returns:
        The boxes to read, in order: each with where to go on from when it
        is missed, and the number of its piece, below zero for one holding
        others, which come right after it.

    """
    nodes: list[tuple[Box, int, int]] = []

    def sort(numbers: list[int]) -> None:
        """Write the box of some pieces, then the ones it holds."""
        box = Box.around([
            corner for number in numbers for corner in boxes[number]
        ])
        place = len(nodes)

        if len(numbers) == 1:
            nodes.append((box, place + 1, numbers[0]))
            return

        nodes.append((box, 0, -1))
        size = box.high - box.low
        axis = size.index(max(size))
        ordered = sorted(numbers, key=lambda number: boxes[number].middle[axis])
        half = len(ordered) // 2
        sort(ordered[:half])
        sort(ordered[half:])
        nodes[place] = (box, len(nodes), -1)

    if boxes:
        sort(list(range(len(boxes))))

    return nodes


def pack_boxes(boxes: Sequence[Box]) -> bytes:
    """
    Write the boxes of the pieces for the program to read.

    Args:
        boxes: The box of every piece.

    Returns:
        The table, sorted for a ray to go through.

    """
    return b''.join(
        struct.pack('<8f', *box.low, following, *box.high, number)
        for box, following, number in sort_boxes(boxes)
    )


def pack_tables(scene: 'Scene', world: Mat4) -> tuple[bytes, bytes]:
    """
    Write the pieces of a cube, and their boxes, for the program to read.

    Args:
        scene: The cube.
        world: How it is held. A bent cube is met in its own frame, its
            pieces are told as if it was not turned.

    Returns:
        The table of the pieces, a row each, then the one of the boxes.

    """
    bent = scene.geometry.shape.deformed
    pieces = []
    boxes = []

    for instance in scene.instances:
        model = instance.model if bent else world @ instance.model

        if not (rows := inverse_rows(model)):
            continue

        cubie = instance.cubie
        pieces.append(struct.pack(
            f'<{ PIECE_TEXELS * COLOR_CHANNELS }f',
            *(value for row in rows for value in row),
            cubie.x, cubie.y, cubie.z, 0.0,
            *instance.anchor, 0.0,
            *(value for color in instance.colors for value in (*color, 0.0)),
        ))
        boxes.append(piece_box(scene, instance, model))

    return b''.join(pieces), pack_boxes(boxes)


def folded(table: bytes, texels: int) -> tuple[tuple[int, int], int, bytes]:
    """
    Lay a table out in a texture, however long it is.

    Args:
        table: Its rows.
        texels: How many texels each one takes.

    Returns:
        The width and the height of the texture, its channels, and what it
        holds: ``TABLE_ROWS`` rows at the most, the next ones beside them.

    """
    row = texels * COLOR_CHANNELS * FLOAT_SIZE
    rows = max(len(table) // row, 1)
    columns = math.ceil(rows / TABLE_ROWS)
    high = min(rows, TABLE_ROWS)
    table = table.ljust(row * columns * high, bytes(1))

    if columns > 1:
        table = b''.join(
            table[start:start + row]
            for line in range(high)
            for start in range(line * row, len(table), high * row)
        )

    return (texels * columns, high), COLOR_CHANNELS, table


def next_side(side: int, longest: float, target: float) -> int:
    """
    Tell how large the next tiles are, from the time the last ones took.

    Args:
        side: The side of the last ones, in pixels.
        longest: How long the longest of them took, in seconds.
        target: How long one should take.

    Returns:
        The side of the next ones, which only grows step by step.

    """
    share = math.sqrt(target / max(longest, 1e-6))

    return max(SMALLEST_TILE, int(side * min(share, TILE_GROWTH)))


@dataclass(slots=True)
class Tracer:
    """
    The samples of a picture, added up tile after tile.

    One is kept from a picture to the next, for what it builds and for what
    it knows of the time a tile takes. ``program`` is what draws them, and
    ``warmed`` the ones that are compiled. ``key`` is what is being drawn: the
    same thing asked for again goes on from where it was left. ``watched``
    is what a window showed last, nothing being drawn of what is moving, and
    ``leaving`` the one whose picture in real time is at hand.
    """

    pipeline: 'Pipeline'
    program: str = ''
    warmed: set[str] = field(default_factory=set)
    key: object = None
    watched: object = None
    leaving: object = None
    side: int = FIRST_TILE
    longest: float = 0.0
    done: int = 0
    boxes: int = 0
    sums: 'moderngl.Framebuffer | None' = None
    layers: tuple['moderngl.Texture', ...] = ()
    tables: tuple['moderngl.Texture', ...] = ()
    tiles: Iterator[tuple[int, tuple[int, int, int, int]]] = field(
        default_factory=lambda: iter(()),
    )

    def warm(self, program: str) -> None:
        """
        Have a program compiled, which takes a second or two.

        A driver finishes it when it first draws: left to the first tile,
        it would freeze a window that has just been let go of, and be taken
        for the time a tile takes. No table is bound yet: the program is
        told there is no piece in it. The sums are lost, and what was drawn
        with them.

        Args:
            program: The name of the program, to draw with from now on.

        """
        self.program = program

        if program in self.warmed:
            return

        self.warmed.add(program)
        self.key = None
        self.done = 0
        context = self.pipeline.context
        landing = context.fbo
        viewport = context.viewport

        self.open_sums((1, 1)).use()
        self.pipeline.cover(program, {'box_count': 0, 'bounces': 0})
        context.finish()

        landing.use()
        context.viewport = viewport
        self.give_sums_back()

    def open_sums(self, size: tuple[int, int]) -> 'moderngl.Framebuffer':
        """
        Build the framebuffer the samples are added up in.

        Args:
            size: Its width and height, in pixels.

        Returns:
            The framebuffer, the last one being released.

        """
        context = self.pipeline.context

        self.give_sums_back()

        with allocating(size):
            self.layers = tuple(
                context.texture(size, COLOR_CHANNELS, dtype=SUM_TYPE)
                for _ in SUMS
            )
            self.sums = context.framebuffer(self.layers)

        return self.sums

    def begin(
            self,
            key: object,
            size: tuple[int, int],
            tables: tuple[bytes, bytes],
            tracing: Tracing,
    ) -> None:
        """
        Get ready for another picture, none of its samples being drawn.

        Args:
            key: What tells it from any other.
            size: Its width and height, in pixels.
            tables: Its pieces and their boxes, as ``pack_tables()`` writes
                them.
            tracing: How much is spent on it.

        """
        context = self.pipeline.context

        if self.sums is None or self.sums.size != size:
            self.sums = self.open_sums(size)
            self.side = FIRST_TILE

        for table in self.tables:
            table.release()

        self.tables = tuple(
            context.texture(
                *folded(table, texels), dtype=SUM_TYPE,
            )
            for texels, table in zip(
                (PIECE_TEXELS, BOX_TEXELS), tables, strict=True,
            )
        )

        for texture in (*self.tables, *self.layers):
            texture.filter = states.NEAREST, states.NEAREST

        self.sums.use()
        self.sums.clear()

        self.key = key
        self.boxes = len(tables[1]) // (BOX_TEXELS * 16)
        self.done = 0
        self.tiles = self.cut(size, tracing)

    def cut(
            self,
            size: tuple[int, int],
            tracing: Tracing,
    ) -> Iterator[tuple[int, tuple[int, int, int, int]]]:
        """
        Cut every sample of a picture in tiles, their size following.

        Args:
            size: Width and height of the picture, in pixels.
            tracing: How much is spent on it.

        Yields:
            The number of a sample, and where a tile of it is: its corner,
            its width and its height.

        """
        width, height = size
        target = min(TILE_TIME, tracing.budget / 2 or TILE_TIME)

        for path in range(tracing.first, tracing.first + tracing.paths):
            top = 0
            whole = self.side
            self.longest = 0.0

            while top < height:
                side = self.side

                for left in range(0, width, side):
                    yield path, (
                        left, top, min(side, width - left),
                        min(side, height - top),
                    )

                top += side

                # Too long is made shorter at once. Longer waits for the
                # whole of a sample: a tile of the background tells nothing
                # of the ones of the cube
                if self.longest > target:
                    self.side = next_side(side, self.longest, target)
                    self.longest = 0.0

            # What is left of a sample cut anew is too little to tell
            if self.longest and whole == self.side:
                self.side = min(
                    next_side(whole, self.longest, target), max(size),
                )

            self.done += 1

    def add(
            self,
            values: 'Mapping[str, object]',
            budget: float,
    ) -> None:
        """
        Draw the samples still missing, as many as there is time for.

        Args:
            values: What the program is given of the picture.
            budget: How many seconds may be spent, zero for as long as it
                takes.

        """
        if self.sums is None:
            return

        context = self.pipeline.context
        self.sums.use()

        for (name, unit), table in zip(
                TABLES.items(), self.tables, strict=True,
        ):
            values = {**values, name: unit}
            table.use(unit)

        values = {**values, 'box_count': self.boxes}

        # What was asked for before is not to be counted with the first tile,
        # nor what it takes to get the sums ready: nothing lands out there
        context.viewport = (-2, -2, 1, 1)
        self.pipeline.cover(self.program, values, added=True)
        context.finish()
        start = before = time.perf_counter()

        for path, place in self.tiles:
            context.viewport = place
            self.pipeline.cover(
                self.program, {'sample_index': path}, added=True,
            )

            # Whatever the desktop has to draw goes in between
            context.finish()

            now = time.perf_counter()
            self.longest = max(self.longest, now - before)
            before = now

            if budget and now - start >= budget:
                break

    def read(self) -> None:
        """Hand the three sums over to the passes finishing the picture."""
        for texture, unit in zip(self.layers, SUMS.values(), strict=True):
            texture.use(unit)

    def give_sums_back(self) -> None:
        """Release the framebuffer the samples are added up in."""
        if self.sums is not None:
            self.sums.release()

        for texture in self.layers:
            texture.release()

        self.sums = None
        self.layers = ()

    def release(self) -> None:
        """Give every GPU resource of the tracer back."""
        self.give_sums_back()

        for table in self.tables:
            table.release()

        self.tables = ()
        self.key = None
        self.tiles = iter(())

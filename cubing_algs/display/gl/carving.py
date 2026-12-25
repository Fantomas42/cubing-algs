"""
The pieces of a cube, carved along the borders of their colors.

A shader paints a piece by the place of every pixel in it: the color of a
side runs over the edges and a little way down the grooves, a sticker is a
rounded square, and the plastic is what is left. A file holding a 3D
object knows nothing of that, and gives one material to a triangle. The
mesh of a piece is therefore cut here along the very borders the shader
draws, in ``glsl/surface.glsl``, and each part of it is painted whole.

Everything is told in the frame of a piece whose half extent is one. A
piece is cut as the ones showing the same sides are, wherever they stand,
hence once for all of them.

Pure Python, no external dependency.
"""
import math
from collections.abc import Iterable
from collections.abc import Sequence
from functools import lru_cache
from operator import itemgetter
from typing import NamedTuple

from cubing_algs.display.gl.geometry import BODY_FACE
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.geometry import build_rounded_mesh
from cubing_algs.display.gl.transforms import AXIS_X
from cubing_algs.display.gl.transforms import AXIS_Y
from cubing_algs.display.gl.transforms import Vec3

# The borders of ``glsl/surface.glsl``, term for term: how far down a
# groove a color runs, the half extent of a sticker, the radius of its
# corners, how high it stands, and where the one of a ball starts.
COLOR_DEPTH = 0.25
STICKER_EXTENT = 0.86
STICKER_CORNER = 0.20
STICKER_DEPTH = 0.90
BALL_STICKER = 0.80

# How many sides the corner of a sticker is cut into.
CORNER_CUTS = 4

# Where the edges of a piece made of light start: halfway through what
# ``glsl/wire.glsl`` blends.
WIRE = 0.875

# A point this close to a border is on it.
FLUSH = 1e-9

# The decimals two points are told apart by.
DECIMALS = 9


class Corner(NamedTuple):
    """A corner of a facet, and the normal of the surface there."""

    point: Vec3
    normal: Vec3


class Facet(NamedTuple):
    """A flat convex bit of a piece, and the face of the patch it is of."""

    corners: tuple[Corner, ...]
    patch: int


class Border(NamedTuple):
    """
    A plane a piece is cut along.

    What is kept is on the side ``normal`` points to, from ``distance`` on.
    """

    normal: Vec3
    distance: float


class Part(NamedTuple):
    """
    What is painted at once on a piece.

    ``side`` is the face whose color it takes, ``BODY_FACE`` for the
    plastic, and ``edge`` tells that it runs along the edges of a piece
    made of light. ``patches`` is the face each corner lies on, two of them
    never sharing one.
    """

    side: int
    edge: bool
    corners: tuple[Corner, ...]
    patches: tuple[int, ...]
    indices: tuple[int, ...]


class Cutter:
    """
    Cuts the facets of a piece, and leaves no crack between them.

    A facet cut next to one which is not leaves a corner in the middle of
    an edge of the other, where a renderer lets the background through. All
    the cuts are written down, for that corner to be given to both.
    """

    def __init__(self) -> None:
        """Take a piece nothing was cut in."""
        self.points: dict[Vec3, Vec3] = {}
        # The edge each one is a bit of, itself when it never was cut
        self.whole: dict[frozenset[Vec3], frozenset[Vec3]] = {}
        self.cuts: dict[frozenset[Vec3], set[Vec3]] = {}

    def settled(self, point: Vec3) -> Vec3:
        """
        Give the one way a place is written.

        Args:
            point: A place, some rounding away from it.

        Returns:
            The first point met there.

        """
        key = Vec3(*(round(value, DECIMALS) + 0.0 for value in point))

        return self.points.setdefault(key, point)

    def meet(self, first: Corner, second: Corner, share: float) -> Corner:
        """
        Cut an edge.

        Args:
            first: The corner it leaves from.
            second: The one it goes to.
            share: How far along it is cut, from 0 to 1.

        Returns:
            The corner made.

        """
        point = self.settled(first.point.lerp(second.point, share))
        edge = frozenset((first.point, second.point))
        whole = self.whole.get(edge, edge)
        self.cuts.setdefault(whole, set()).add(point)

        for end in edge:
            self.whole.setdefault(frozenset((end, point)), whole)

        return Corner(
            point, first.normal.lerp(second.normal, share).normalized(),
        )

    def cut(
            self,
            facet: Facet,
            border: Border,
    ) -> tuple[Facet | None, Facet | None]:
        """
        Cut a facet along a border.

        Args:
            facet: The facet.
            border: The border.

        Returns:
            What is kept and what is left, either being nothing when the
            border does not go through the facet.

        """
        normal, distance = border
        heights = [
            normal.dot(corner.point) - distance for corner in facet.corners
        ]

        if min(heights) >= -FLUSH:
            return facet, None

        if max(heights) <= FLUSH:
            return None, facet

        kept: list[Corner] = []
        left: list[Corner] = []

        for number, (corner, height) in enumerate(
                zip(facet.corners, heights, strict=True),
        ):
            before, height_before = facet.corners[number - 1], heights[
                number - 1
            ]

            if min(height, height_before) < -FLUSH and max(
                    height, height_before,
            ) > FLUSH:
                made = self.meet(
                    before, corner, height_before / (height_before - height),
                )
                kept.append(made)
                left.append(made)

            if height >= -FLUSH:
                kept.append(corner)
            if height <= FLUSH:
                left.append(corner)

        return (
            Facet(tuple(kept), facet.patch), Facet(tuple(left), facet.patch),
        )

    def carve(
            self,
            facets: Iterable[Facet],
            borders: Sequence[Border],
    ) -> tuple[list[Facet], list[Facet]]:
        """
        Take a convex area out of some facets.

        Args:
            facets: The facets.
            borders: The borders of the area, all of them.

        Returns:
            What is inside, and everything else.

        """
        inside = list(facets)
        outside: list[Facet] = []

        for border in borders:
            halves = [self.cut(facet, border) for facet in inside]
            inside = [kept for kept, _ in halves if kept]
            outside += [left for _, left in halves if left]

        return inside, outside

    def between(self, first: Vec3, second: Vec3) -> list[Vec3]:
        """
        Find the corners the neighbors of an edge have in the middle of it.

        Args:
            first: The end it leaves from.
            second: The one it goes to.

        Returns:
            The points, in the order they are met.

        """
        edge = frozenset((first, second))
        cuts = self.cuts.get(self.whole.get(edge, edge))

        if not cuts:
            return []

        way = second - first
        length = way.dot(way)
        met = [
            (way.dot(point - first), point)
            for point in cuts
        ]

        return [
            point for along, point in sorted(met)
            if FLUSH < along < length - FLUSH and point not in edge
        ]

    def joined(self, facet: Facet) -> tuple[tuple[Corner, ...], bool]:
        """
        Give a facet the corners its neighbors have along its edges.

        Args:
            facet: The facet.

        Returns:
            All its corners, and whether some were added.

        """
        corners: list[Corner] = []

        for number, corner in enumerate(facet.corners):
            before = facet.corners[number - 1]
            corners += [
                Corner(point, before.normal.lerp(
                    corner.normal,
                    (point - before.point).length()
                    / (corner.point - before.point).length(),
                ).normalized())
                for point in self.between(before.point, corner.point)
            ]
            corners.append(corner)

        return tuple(corners), len(corners) > len(facet.corners)

    def part(self, facets: Iterable[Facet], side: int, *, edge: bool) -> Part:
        """
        Put facets together, cut into triangles.

        Args:
            facets: The facets.
            side: The face whose color they take.
            edge: Whether they run along the edges of the piece.

        Returns:
            The part of the piece they make.

        """
        places: dict[tuple[Corner, int], int] = {}
        indices: list[int] = []

        for facet in facets:
            corners, added = self.joined(facet)
            numbers = [
                places.setdefault((corner, facet.patch), len(places))
                for corner in corners
            ]

            if added:
                # Several corners are in line: a fan has to leave from the
                # middle for none of its triangles to be flat
                middle = Corner(
                    sum_of(corner.point for corner in corners).scaled(
                        1.0 / len(corners),
                    ),
                    sum_of(corner.normal for corner in corners).normalized(),
                )
                center = places.setdefault((middle, facet.patch), len(places))
                indices += [
                    index
                    for number, place in enumerate(numbers)
                    for index in (center, numbers[number - 1], place)
                ]
            else:
                indices += [
                    index
                    for number in range(1, len(numbers) - 1)
                    for index in (
                        numbers[0], numbers[number], numbers[number + 1],
                    )
                ]

        return Part(
            side, edge,
            tuple(corner for corner, _ in places),
            tuple(patch for _, patch in places),
            tuple(indices),
        )


def sum_of(vectors: Iterable[Vec3]) -> Vec3:
    """
    Add vectors up.

    Args:
        vectors: The vectors.

    Returns:
        Their sum.

    """
    return Vec3(*map(math.fsum, zip(*vectors, strict=True)))


def sticker_borders(side: int) -> list[Border]:
    """
    Tell where the sticker of a side stops.

    Args:
        side: The face it is on.

    Returns:
        The borders of a square whose corners are rounded.

    """
    normal, right, up = FACE_BASES[side]
    middle = STICKER_EXTENT - STICKER_CORNER
    borders = [Border(normal, STICKER_DEPTH)]

    for step in range(4 * CORNER_CUTS):
        angle = math.pi / 2 * step / CORNER_CUTS
        across, along = math.cos(angle), math.sin(angle)
        borders.append(Border(
            right.scaled(-across) + up.scaled(-along),
            -middle * (abs(across) + abs(along)) - STICKER_CORNER,
        ))

    return borders


def side_borders(
        side: int,
        sides: Sequence[int],
        *,
        printed: bool,
        ball: bool,
) -> list[Border]:
    """
    Tell where the color of a side stops.

    Args:
        side: The face of the side.
        sides: All the ones of the piece having a color, this one included.
        printed: Whether it is a sticker, or the piece itself.
        ball: Whether the piece is closer to a ball than to a box.

    Returns:
        The borders of its color.

    """
    normal = FACE_BASES[side].normal

    if printed:
        return [Border(normal, BALL_STICKER)] if ball else sticker_borders(
            side,
        )

    borders = [
        Border(normal - FACE_BASES[other].normal, 0.0)
        for other in sides if other != side
    ]

    return borders if ball else [Border(normal, COLOR_DEPTH), *borders]


def split_edges(
        cutter: Cutter,
        facets: Sequence[Facet],
) -> tuple[list[Facet], list[Facet]]:
    """
    Tell the edges of a piece made of light from the rest of it.

    Args:
        cutter: What cuts the piece.
        facets: Some of its facets.

    Returns:
        The middle of its sides, and what runs along its edges.

    """
    middle: list[Facet] = []
    edges: list[Facet] = []

    for patch, (_, right, up) in enumerate(FACE_BASES):
        inside, outside = cutter.carve(
            [facet for facet in facets if facet.patch == patch],
            [
                Border(axis, -WIRE) for axis in (right, up, -right, -up)
            ],
        )
        middle += inside
        edges += outside

    return middle, edges


class Way(NamedTuple):
    """
    One of the 24 ways a piece is turned to.

    ``axes`` are the three numbers of a point a turned one is made of,
    each one by its place and its sign. ``faces`` are where its faces go,
    in the order of ``FACE_ORDER``.
    """

    axes: tuple[tuple[int, float], ...]
    faces: tuple[int, ...]

    def turn(self, points: Iterable[Vec3]) -> list[Vec3]:
        """
        Turn points.

        Args:
            points: The points.

        Returns:
            Where they go, to the last bit: nothing but the order and the
            signs of their numbers changes.

        """
        (first, right), (second, up), (third, front) = self.axes

        return [
            Vec3(right * place[first], up * place[second], front * place[third])
            for place in points
        ]


def build_ways() -> tuple[Way, ...]:
    """
    List the ways a piece is turned to.

    Returns:
        The 24 of them, the first one leaving it as it is.

    """
    normals = [basis.normal for basis in FACE_BASES]
    # Right first, then up: the order of a frame
    pairs = sorted(
        (
            (first, second) for first in normals for second in normals
            if not first.dot(second)
        ),
        key=lambda pair: pair != (AXIS_X, AXIS_Y),
    )
    ways = []

    for first, second in pairs:
        goes = (first, second, first.cross(second))
        way = Way(tuple(
            next(
                (axis, value) for axis, value in enumerate(row) if value
            )
            for row in zip(*goes, strict=True)
        ), ())
        ways.append(way._replace(faces=tuple(map(
            normals.index, way.turn(normals),
        ))))

    return tuple(ways)


WAYS = build_ways()


def carve_piece(
        cuts: tuple[int, float, int],
        sides: tuple[int, ...],
        *,
        printed: bool = False,
        wired: bool = False,
) -> tuple[Part, ...]:
    """
    Cut a piece along the borders of its colors.

    The eight corners of a cube are one piece, turned eight ways, and so
    are its edges and its centers: it is cut once.

    Args:
        cuts: How finely its mesh is made, as ``mesh_cuts()`` tells it.
        sides: The faces having a color, in the order of ``FACE_ORDER``.
        printed: Whether it wears stickers.
        wired: Whether its edges are told from the rest, for a piece made
            of light.

    Returns:
        What is to be painted at once, the plastic coming last. Together,
        they are the whole surface of the piece.

    """
    model, way = min(
        (
            (tuple(sorted(way.faces.index(side) for side in sides)), way)
            for way in WAYS
        ),
        key=itemgetter(0),
    )
    faces = (*way.faces, BODY_FACE)

    return tuple(sorted(
        (
            Part(
                faces[part.side], part.edge,
                tuple(map(
                    Corner,
                    way.turn(point for point, _ in part.corners),
                    way.turn(normal for _, normal in part.corners),
                )),
                tuple([faces[patch] for patch in part.patches]),
                part.indices,
            )
            for part in carve_model(cuts, model, printed=printed, wired=wired)
        ),
        key=lambda part: (part.side == BODY_FACE, part.side, part.edge),
    ))


@lru_cache(maxsize=64)
def carve_model(
        cuts: tuple[int, float, int],
        sides: tuple[int, ...],
        *,
        printed: bool = False,
        wired: bool = False,
) -> tuple[Part, ...]:
    """
    Cut a piece, standing one way, along the borders of its colors.

    Args:
        cuts: How finely its mesh is made.
        sides: The faces having a color.
        printed: Whether it wears stickers.
        wired: Whether its edges are told from the rest.

    Returns:
        What is to be painted at once, the plastic coming last. Together,
        they are the whole surface of the piece.

    """
    steps, rounding, flats = cuts
    mesh = build_rounded_mesh(1.0, steps, rounding, flats)
    cutter = Cutter()
    corners = [
        Corner(cutter.settled(vertex.position), vertex.normal)
        for vertex in mesh.vertices
    ]
    rest = [
        Facet(
            tuple(corners[index] for index in mesh.indices[start:start + 3]),
            mesh.vertices[mesh.indices[start]].face,
        )
        for start in range(0, len(mesh.indices), 3)
    ]
    painted: list[tuple[int, list[Facet]]] = []

    for side in sides:
        inside, rest = cutter.carve(rest, side_borders(
            side, sides, printed=printed, ball=rounding > 1 / 2,
        ))
        painted.append((side, inside))

    painted.append((BODY_FACE, rest))
    carved = [
        (side, edge, facets)
        for side, whole in painted
        for edge, facets in enumerate(
            split_edges(cutter, whole) if wired else (whole,),
        )
        if facets
    ]

    return tuple([
        cutter.part(facets, side, edge=bool(edge))
        for side, edge, facets in carved
    ])

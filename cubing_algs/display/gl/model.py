"""
A cube as a 3D object, for others to show.

What is built here is what every format has a word for: pieces made of
triangles, each one with its paints, and turning around the center of the
cube. It is told in the frame the cube is drawn in, ``[-1, 1]`` on each
axis, and written by ``gltf.py`` or by ``usdz.py``.

A move turns whole pieces around an axis going through the center of the
cube, so that a piece never does anything but turn around it: its place
goes with it, and all there is to tell of an algorithm is one rotation
per piece, along time. Two things do not fit in that. The pieces of a
twisted cube bend as their layer turns, unless it turns around the axis
the cube is twisted around: their form is told again every few degrees.
And the colors of an overlay change, where no material does: a piece is
then written once per set of colors, one of them being shown at a time.

Pure Python: moderngl is only asked for by the materials something is
drawn in.
"""
from collections.abc import Iterable
from collections.abc import Iterator
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING
from typing import NamedTuple

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.animation import Cue
from cubing_algs.display.gl.api import picture_scene
from cubing_algs.display.gl.baking import Atlas
from cubing_algs.display.gl.baking import Flat
from cubing_algs.display.gl.baking import Textures
from cubing_algs.display.gl.baking import flattened
from cubing_algs.display.gl.carving import Part
from cubing_algs.display.gl.carving import carve_piece
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.geometry import BODY_FACE
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.geometry import build_core_mesh
from cubing_algs.display.gl.geometry import mesh_cuts
from cubing_algs.display.gl.paint import Paint
from cubing_algs.display.gl.paint import core_paint
from cubing_algs.display.gl.paint import dyed
from cubing_algs.display.gl.paint import is_baked
from cubing_algs.display.gl.paint import plastic_paint
from cubing_algs.display.gl.paint import side_paint
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import CubieInstance
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import cubie_facelets
from cubing_algs.display.gl.shapes import pressed
from cubing_algs.display.gl.shapes import pressed_normal
from cubing_algs.display.gl.shapes import twist_around
from cubing_algs.display.gl.transforms import AXIS_Y
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import ROTATION_AXES
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.gl.turns import Turn
from cubing_algs.display.options import LIGHT
from cubing_algs.display.options import Feel
from cubing_algs.display.options import Material
from cubing_algs.move import Move

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.vcube import VCube

# How many steps a quarter turn is told in. Between two of them a viewer
# goes the shortest way at an even pace: enough of them for the curve a
# layer follows, and never far enough for the shortest way to be another.
QUARTER_STEPS = 12

# How many of these steps go by between two forms of a bent piece.
BEND_STEPS = 2

# The axis a cube is twisted around: turning around it bends nothing.
TWIST_AXIS = 1

# What the numbers of a rotation bringing a cube back on itself may be.
SNAPS = (-1.0, -(0.5 ** 0.5), -0.5, 0.0, 0.5, 0.5 ** 0.5, 1.0)

# How wide a cube is, in meters: a real one.
CUBE_EDGE = 0.057

# How long two dates are to be apart, in seconds, for a file to tell them.
SOONEST = 1e-4


class Form(NamedTuple):
    """
    The triangles of a part of a piece, where it stands in the cube.

    ``bends`` are the other ones they take along time, as many points and
    normals each time.
    """

    points: tuple[Vec3, ...]
    normals: tuple[Vec3, ...]
    indices: tuple[int, ...]
    bends: tuple[tuple[tuple[Vec3, ...], tuple[Vec3, ...]], ...] = ()


class Coat(NamedTuple):
    """
    The paints of the parts of a piece, and when it wears them.

    ``places`` is where every point is on the textures, one series per
    part, empty for a part nothing is drawn in. ``shown`` holds the times
    it is put on and taken off, one after the other, and is empty for the
    only one of a piece.
    """

    paints: tuple[Paint, ...]
    places: tuple[tuple[Flat, ...], ...]
    shown: tuple[float, ...] = ()


class Posture(NamedTuple):
    """How a piece is turned around the center of the cube at some time."""

    time: float
    turned: Quat


class Bend(NamedTuple):
    """When a piece takes one of its forms, zero being the first one."""

    time: float
    form: int


class Solid(NamedTuple):
    """
    A piece of the object, or its core.

    ``postures`` is empty for one which never turns, and ``bends`` for one
    which keeps its form.
    """

    name: str
    forms: tuple[Form, ...]
    coats: tuple[Coat, ...]
    postures: tuple[Posture, ...] = ()
    bends: tuple[Bend, ...] = ()


class Model(NamedTuple):
    """
    An object ready to be written.

    ``scale`` brings it to the size of a real cube, and ``lift`` stands it
    on the ground. ``duration`` is how long it plays, in seconds.
    """

    solids: tuple[Solid, ...]
    scale: float
    lift: float
    thickness: float
    duration: float = 0.0
    textures: Textures | None = None


def snapped(turned: Quat) -> Quat:
    """
    Take away what rounding did to a rotation bringing a cube on itself.

    Args:
        turned: The rotation.

    Returns:
        The exact one, on the same side of the double cover.

    """
    return Quat(*(
        min(SNAPS, key=lambda exact: abs(exact - value)) for value in turned
    ))


def place_of(instance: CubieInstance) -> tuple[int, ...]:
    """
    Tell where a piece at rest is on the grid.

    Args:
        instance: The piece.

    Returns:
        Its three coordinates.

    """
    cubie = instance.cubie

    return (cubie.x, cubie.y, cubie.z)


def laid_sides(
        number: int,
        parts: Sequence[Part],
        colors: Sequence[Color],
) -> Iterator[tuple[Part, dict[int, tuple[object, ...]]]]:
    """
    Name the sides of a piece to lay flat on a texture.

    Args:
        number: The number of the piece.
        parts: Its parts.
        colors: The colors of its sides.

    Yields:
        Each colored part, and the name of every face it lies on. The same
        one when it has the same colors at another time.

    """
    painted = [part for part in parts if part.side != BODY_FACE]

    for part in painted:
        yield part, {
            patch: (number, patch, *(
                colors[other.side] for other in painted
                if patch in other.patches
            ))
            for patch in set(part.patches)
        }


@dataclass(slots=True)
class Tracker:
    """
    A piece being followed along an algorithm.

    ``place`` is where it is on the grid, ``turned`` how it has turned
    since the start, and ``colors`` the ones of its sides, by the time it
    takes them. The sides are named by where they were at the start.
    """

    instance: CubieInstance
    place: tuple[int, ...]
    turned: Quat = IDENTITY
    postures: list[Posture] = field(default_factory=list)
    leans: list[Posture] = field(default_factory=list)
    colors: list[tuple[float, tuple[Color, ...]]] = field(
        default_factory=list,
    )

    @classmethod
    def of(cls, instance: CubieInstance) -> 'Tracker':
        """
        Start following a piece.

        Args:
            instance: The piece, before anything turns.

        Returns:
            What follows it.

        """
        return cls(
            instance, place_of(instance),
            colors=[(0.0, instance.colors)],
        )

    def turn(
            self,
            cue: Cue,
            turn: Turn,
            size: int,
            feel: Feel,
            *,
            bending: bool,
    ) -> None:
        """
        Carry the piece along a move.

        Args:
            cue: When the move is played.
            turn: What it turns.
            size: Size of the cube.
            feel: How the layer goes from a place to the other.
            bending: Whether the move bends the pieces it carries.

        """
        axis = ROTATION_AXES[turn.axis]
        quarters = min(turn.quarters, 4 - turn.quarters)
        steps = QUARTER_STEPS * quarters
        start = self.turned

        for step in range(steps + 1):
            time = cue.start + cue.duration * step / steps
            posture = Posture(time, Quat.from_axis_angle(
                axis, turn.angle * feel.curve(step / steps),
            ) * start)

            if step == steps:
                posture = Posture(time, snapped(posture.turned))

            self.postures.append(posture)

            if bending and step % BEND_STEPS == 0:
                self.leans.append(posture)

        self.turned = self.postures[-1].turned
        first, second = (turn.axis + 1) % 3, (turn.axis + 2) % 3
        place = list(self.place)

        for _ in range(turn.quarters):
            place[first], place[second] = (
                size - 1 - place[second], place[first],
            )

        self.place = tuple(place)

    def repaint(self, time: float, colors: Sequence[Color]) -> None:
        """
        Give the piece the colors found where it now stands.

        Args:
            time: When it takes them.
            colors: The ones of the six sides of that place.

        """
        worn = tuple(
            colors[facing(self.turned.rotate(basis.normal))]
            for basis in FACE_BASES
        )

        if worn != self.colors[-1][1]:
            self.colors.append((time, worn))


def facing(direction: Vec3) -> int:
    """
    Name the face of the cube looking in a direction.

    Args:
        direction: The direction, some rounding away from an axis.

    Returns:
        The index of the face, in the order of ``FACE_ORDER``.

    """
    return max(
        range(len(FACE_BASES)),
        key=lambda face: FACE_BASES[face].normal.dot(direction),
    )


def follow_pieces(
        animation: Animation,
        speed: float,
) -> tuple[list[Tracker], float]:
    """
    Follow every piece of a cube through the moves it is about to play.

    Args:
        animation: What plays them, from its very start.
        speed: How fast it is played.

    Returns:
        The pieces, and how long it all takes, in seconds.

    """
    size = animation.cube.size
    twist = animation.geometry.shape.twist
    followed = [
        Tracker.of(instance) for instance in animation.resting.instances
    ]
    end = 0.0

    for cue in list(animation.cues()):
        played = cue._replace(
            start=cue.start / speed, duration=cue.duration / speed,
        )
        end = played.end

        if cue.turn is None:
            continue

        for tracker in followed:
            if tracker.place[cue.turn.axis] in cue.turn.coordinates:
                tracker.turn(
                    played, cue.turn, size, animation.feel,
                    bending=bool(twist) and cue.turn.axis != TWIST_AXIS,
                )

        if animation.gauge is not None:
            # The colors a move leads to are read once it has landed
            animation.advance(cue.end - animation.clock + SOONEST)
            colors = {
                place_of(instance): instance.colors
                for instance in animation.resting.instances
            }

            for tracker in followed:
                tracker.repaint(
                    played.start + played.duration / 2, colors[tracker.place],
                )

    return followed, end


def ordered[Moment: (Posture, Bend)](
        moments: Iterable[Moment],
) -> tuple[Moment, ...]:
    """
    Leave out what happens at the same time as what is before it.

    A file only takes dates going up, and a move starts when the one
    before it ends. What comes last at a date is what is kept of it.

    Args:
        moments: The moments, in order.

    Returns:
        The ones that can be told apart.

    """
    kept: list[Moment] = []

    for moment in moments:
        if kept and moment.time - kept[-1].time <= SOONEST:
            kept.append(moment._replace(time=kept.pop().time))
        else:
            kept.append(moment)

    return tuple(kept)


@dataclass(slots=True)
class Sculptor:
    """
    Makes the pieces of an object, once told what the cube looks like.

    ``atlas`` is where their sides are laid flat, for a material something
    is drawn in.
    """

    geometry: CubeGeometry
    material: Material
    plastic: Color
    atlas: Atlas | None = None

    def carve(self, tracker: Tracker) -> tuple[Part, ...]:
        """
        Cut a piece along the borders of its colors.

        Args:
            tracker: The piece.

        Returns:
            Its parts.

        """
        geometry = self.geometry

        return carve_piece(
            mesh_cuts(geometry.size, geometry.half, geometry.shape),
            tuple(
                side for side, facelet in enumerate(cubie_facelets(
                    tracker.instance.cubie, geometry.size,
                ))
                if facelet is not None
            ),
            printed=self.material.printed,
            wired=self.material.body == LIGHT,
        )

    def stand(
            self,
            tracker: Tracker,
            part: Part,
            axis: Vec3 = AXIS_Y,
    ) -> tuple[tuple[Vec3, ...], tuple[Vec3, ...]]:
        """
        Place a part of a piece in the cube, bent with it.

        Args:
            tracker: The piece.
            part: The part.
            axis: Where the axis of the twist goes, for the piece: what is
                given back is left to be turned as its layers were.

        Returns:
            Its points and its normals.

        """
        half, shape = self.geometry.half, self.geometry.shape
        center = tracker.instance.cubie.center
        flown = center.scaled(shape.spread)
        across, up, along = center
        points = [
            Vec3(across + x * half, up + y * half, along + z * half)
            for (x, y, z), _ in part.corners
        ]
        normals = [corner.normal for corner in part.corners]

        if shape.pillow:
            normals = [
                pressed_normal(point, normal, shape)
                for point, normal in zip(points, normals, strict=True)
            ]
            points = [pressed(point, shape) for point in points]

        if shape.spread:
            points = [point + flown for point in points]

        if shape.twist:
            points, normals = twist_around(points, normals, axis, shape)

        return tuple(points), tuple(normals)

    def bend(
            self,
            tracker: Tracker,
            parts: Sequence[Part],
    ) -> tuple[tuple[Form, ...], tuple[Bend, ...]]:
        """
        Make the triangles of a piece, in every form it takes.

        Args:
            tracker: The piece.
            parts: Its parts.

        Returns:
            Them all, and when it takes each form.

        """
        # Its form only depends on where the axis of the twist goes through
        # it, which happens many times over in an algorithm
        numbers: dict[Vec3, int] = {}
        bends = []

        for time, turned in (Posture(0.0, IDENTITY), *tracker.leans):
            through = turned.conjugate().rotate(AXIS_Y)
            axis = Vec3(*(round(value, 6) + 0.0 for value in through))
            bends.append(Bend(time, numbers.setdefault(axis, len(numbers))))

        forms = []

        for part in parts:
            (points, normals), *others = (
                self.stand(tracker, part, axis) for axis in numbers
            )
            forms.append(Form(points, normals, part.indices, tuple(others)))

        return tuple(forms), ordered(bends) if len(numbers) > 1 else ()

    def paint(self, part: Part, colors: Sequence[Color]) -> Paint:
        """
        Choose the paint of a part of a piece.

        Args:
            part: The part.
            colors: The colors of the sides of the piece.

        Returns:
            The paint.

        """
        if part.side == BODY_FACE:
            return plastic_paint(self.material, self.plastic, edge=part.edge)

        return side_paint(self.material, colors[part.side], edge=part.edge)

    def lay(self, pieces: Sequence[tuple[Tracker, tuple[Part, ...]]]) -> Atlas:
        """
        Lay every side of the cube flat, for what is drawn in them.

        Args:
            pieces: The pieces and their parts.

        Returns:
            The texture they are laid on.

        """
        # Once each, a piece coming back to colors it had
        laid = {
            (part.side, *sorted(names.values(), key=str)): (
                tracker, part, colors, names,
            )
            for number, (tracker, parts) in enumerate(pieces)
            for _, colors in tracker.colors
            for part, names in laid_sides(number, parts, colors)
        }
        # A side is as large as it is seen: the ones facing the outside
        # carry their own color
        faces: dict[object, bool] = {}

        for _, part, _, names in laid.values():
            for patch, name in names.items():
                faces[name] = faces.get(name, False) or patch == part.side

        atlas = self.atlas = Atlas(faces, self.geometry.size)

        for tracker, part, colors, names in laid.values():
            center = tracker.instance.cubie.center
            atlas.add(
                self.flat(part, names),
                [
                    center + corner.point.scaled(self.geometry.half)
                    for corner in part.corners
                ],
                part.indices, dyed(self.material, colors[part.side]),
            )

        return atlas

    def flat(
            self,
            part: Part,
            names: dict[int, tuple[object, ...]],
    ) -> tuple[Flat, ...]:
        """
        Find the points of a part on the textures.

        Args:
            part: The part.
            names: The name of every face it lies on.

        Returns:
            Their places, none when there is no texture.

        """
        if self.atlas is None:
            return ()

        return tuple(
            self.atlas.place(names[patch], flattened(corner.point, patch))
            for corner, patch in zip(part.corners, part.patches, strict=True)
        )

    def dress(
            self,
            number: int,
            tracker: Tracker,
            parts: Sequence[Part],
    ) -> tuple[Coat, ...]:
        """
        Give a piece the colors it takes along time.

        Args:
            number: The number of the piece.
            tracker: The piece.
            parts: Its parts.

        Returns:
            A coat per set of colors.

        """
        worn: dict[tuple[Color, ...], list[float]] = {}

        for place, (time, colors) in enumerate(tracker.colors):
            times = worn.setdefault(colors, [])
            times.append(time)

            if place + 1 < len(tracker.colors):
                times.append(tracker.colors[place + 1][0])

        coats = []

        for colors, times in worn.items():
            laid = {
                part.side: names
                for part, names in laid_sides(number, parts, colors)
            }
            coats.append(Coat(
                tuple(self.paint(part, colors) for part in parts),
                tuple(
                    self.flat(part, laid[part.side])
                    if part.side in laid else ()
                    for part in parts
                ),
                tuple(times) if len(worn) > 1 else (),
            ))

        return tuple(coats)

    def core(self) -> Solid:
        """
        Make the ball in the middle of the cube.

        Returns:
            The ball, which nothing turns.

        """
        mesh = build_core_mesh(self.geometry.core)

        return Solid('core', (Form(
            tuple(vertex.position for vertex in mesh.vertices),
            tuple(vertex.normal for vertex in mesh.vertices),
            mesh.indices,
        ),), (Coat((core_paint(self.material),), ((),)),))

    def sculpt(self, trackers: Sequence[Tracker], duration: float) -> Model:
        """
        Make the whole object.

        Args:
            trackers: The pieces, followed through all they do.
            duration: How long that takes, in seconds.

        Returns:
            The object.

        """
        geometry = self.geometry
        pieces = [(tracker, self.carve(tracker)) for tracker in trackers]
        textures = None

        if is_baked(self.material) and pieces:
            textures = self.lay(pieces).bake(self.material)

        solids = [self.core()]

        for number, (tracker, parts) in enumerate(pieces):
            forms, bends = self.bend(tracker, parts)
            postures = ordered(tracker.postures)

            if postures and duration - postures[-1].time > SOONEST:
                # The object plays until the last pause is over
                postures += (Posture(duration, postures[-1].turned),)

            x, y, z, _ = tracker.instance.cubie
            solids.append(Solid(
                f'piece-{ x }-{ y }-{ z }', forms,
                self.dress(number, tracker, parts), postures, bends,
            ))

        return Model(
            tuple(solids), CUBE_EDGE / 2,
            -geometry.lowest(AXIS_Y, geometry.shape.spread),
            2 * geometry.half, duration, textures,
        )


def build_model(
        cube: 'VCube',
        moves: Iterable[Move | str] | Move | str = '',
        presentation: Presentation = DEFAULT_PRESENTATION,
        playback: Playback = DEFAULT_PLAYBACK,
) -> Model:
    """
    Make an object of a cube.

    Args:
        cube: The cube, left untouched.
        moves: What the object plays, nothing when empty.
        presentation: What the options ask for, of which everything about
            the cube is read.
        playback: How the moves are played, of which the speed, the
            duration of a move and the feel are read.

    Returns:
        The object, for a format to write.

    """
    scene: Scene
    film = Film.of(cube, moves, presentation, playback)

    if film.moves:
        animation = film.animation()
        scene = animation.resting
        # A move the cube cannot take is refused by the cube itself
        animation.cube.copy().rotate(''.join(
            f'{ move.untimed } ' for move in film.moves if not move.is_pause
        ))
        trackers, duration = follow_pieces(animation, playback.speed)
    else:
        scene = picture_scene(cube, presentation)
        trackers = [Tracker.of(instance) for instance in scene.instances]
        duration = 0.0

    return Sculptor(
        scene.geometry, presentation.material, scene.plastic,
    ).sculpt(trackers, duration)

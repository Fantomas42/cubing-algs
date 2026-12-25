"""
A cube and all it does, written for whoever only knows how to draw.

A ``Recording`` holds the pieces of a cube, their colors at every step of
an algorithm, when each of its moves starts and what it turns, where the
camera goes, and how a picture is made: the passes of the renderer, as a
``Tape`` keeps them. Playing it back takes a GPU and no knowledge of a
cube: nothing told here has to be told again in another language, hence
could come to differ.

Pure Python: nothing is drawn, and moderngl is not needed.
"""
import json
import math
import struct
from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from typing import TYPE_CHECKING
from typing import NamedTuple
from typing import Self
from typing import cast

from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import BOUNDING_RADIUS
from cubing_algs.display.gl.constants import STAGED_SHUTTER_STEPS
from cubing_algs.display.gl.constants import WINDOW_SHUTTER_STEPS
from cubing_algs.display.gl.drawing import finish_values
from cubing_algs.display.gl.drawing import ink_values
from cubing_algs.display.gl.model import SOONEST
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.pipeline import is_staged
from cubing_algs.display.gl.poster import Box
from cubing_algs.display.gl.poster import Tracing
from cubing_algs.display.gl.poster import pack_boxes
from cubing_algs.display.gl.poster import piece_box
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import Turning
from cubing_algs.display.gl.scenery import Ground
from cubing_algs.display.gl.scenery import view_rays
from cubing_algs.display.gl.sound import strikes
from cubing_algs.display.gl.staging import Shot
from cubing_algs.display.gl.staging import expose
from cubing_algs.display.gl.tape import PICTURE
from cubing_algs.display.gl.tape import Json
from cubing_algs.display.gl.tape import Reel
from cubing_algs.display.gl.tape import Tag
from cubing_algs.display.gl.tape import Tape
from cubing_algs.display.gl.tape import plain
from cubing_algs.display.gl.transforms import Mat4
from cubing_algs.display.gl.uniforms import Framing
from cubing_algs.display.gl.uniforms import trail_uniforms
from cubing_algs.display.options import DIRECTOR
from cubing_algs.display.options import POSTER

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

    from cubing_algs.display.gl.animation import Animation
    from cubing_algs.display.gl.animation import Cue
    from cubing_algs.display.gl.film import Film
    from cubing_algs.display.gl.geometry import Cubie
    from cubing_algs.display.gl.scene import Color
    from cubing_algs.display.gl.scene import CubieInstance
    from cubing_algs.display.gl.tape import TapeFramebuffer
    from cubing_algs.display.options import Voice

# How many times a second the way of a director is written, and how many
# points the curve of a turn is.
TRACK_RATE = 30
CURVE_POINTS = 256

# What stands for a piece the mask hides, among the numbers of the colors.
MISSING = 0xFFFF

# How many colors a piece has.
SIDES = 6

# How far a camera of a recording looks from above or from below, and what
# tells the ones of two moments apart, in radians.
RAISED = 0.5
LOWERED = -1.2
ASTRAY = 0.01

# What the values changing with time are recorded as: numbers no cube has.
STRANGE_TIME = 1000.0
STRANGE_AXIS = 100
STRANGE_LAYER = 200

# How far a layer goes between two of the places its boxes are taken at, in
# radians, and what the arc in between may add to them.
SWEEP_STEP = math.radians(5.0)
SWEEP_MARGIN = 0.005

# Two sides of a picture telling how a length follows it: one where it is a
# share of the side, one where it is the least it may be.
HUGE = 10 ** 6
TINY = 1


def astray(shot: Shot, moment: int, pitch: float) -> Shot:
    """
    Take a picture at a moment, and from a place, that exist nowhere else.

    What the passes are given of it is then told from all the rest.

    Args:
        shot: The picture, the cube at rest.
        moment: The number of the moment.
        pitch: How high the camera is.

    Returns:
        The picture of that moment.

    """
    angle = ASTRAY * (moment + 1)
    scene = shot.scene

    return replace(
        shot,
        scene=replace(
            scene,
            instances=tuple([
                replace(
                    instance, model=Mat4.rotation_y(angle) @ instance.model,
                )
                for instance in scene.instances
            ]),
            turning=Turning(
                STRANGE_AXIS + moment, STRANGE_LAYER + moment,
                STRANGE_LAYER + moment, angle,
            ),
            time=STRANGE_TIME + moment,
        ),
        camera=replace(
            shot.camera, yaw=1.0 + angle, pitch=pitch + angle,
            aspect=PICTURE[0] / PICTURE[1],
        ),
    )


def known_lengths(shot: Shot) -> dict[str, dict[Json, Tag]]:
    """
    Tell the lengths in pixels which follow the size of a picture.

    Args:
        shot: The picture.

    Returns:
        By uniform, the share of its smallest side each one is, and the
        least it may be.

    """
    trails = shot.scene.trails

    def measure(size: tuple[int, int]) -> dict[str, object]:
        """
        Read all of them for a picture of some size.

        Returns:
            Their values, by uniform.

        """
        values = finish_values(shot.drawing, size) | ink_values(
            shot.drawing, size,
        )

        if trails is not None:
            values |= trail_uniforms(shot.scene, trails, size)

        return values

    huge, tiny, asked = (
        cast('dict[str, float]', measure(size))
        for size in ((HUGE, HUGE), (TINY, TINY), PICTURE)
    )

    return {
        name: {
            plain(asked[name]): (
                'length', plain(huge[name] / HUGE), plain(tiny[name]),
            ),
        }
        for name in ('draw_pitch', 'ink_reach', 'trail_width')
        if name in asked
    }


def known_values(shots: Sequence[Shot]) -> dict[str, dict[Json, Tag]]:
    """
    Name what a camera, a turn, the time and the size of a picture give.

    Args:
        shots: The moments of the picture, taken ``astray()``.

    Returns:
        By uniform, what each of its values is called.

    """
    known = known_lengths(shots[0])

    def name(uniform: str, value: object, *tag: Json) -> None:
        """Remember what a value is called."""
        known.setdefault(uniform, {})[plain(value)] = tag

    for moment, shot in enumerate(shots):
        framing = Framing.of(shot.camera, shot.orientation)
        ground = Ground.under(shot.scene, shot.light, shot.orientation)
        mirror = ground.reflection()
        height = plain(ground.height)

        name('view_projection', framing.view_projection, 'view', moment)
        name(
            'view_projection',
            (shot.camera.view_projection() @ mirror).pack(),
            'mirrored-view', moment, height,
        )
        name('camera_position', framing.position, 'eye', moment)
        name(
            'camera_position', mirror.transform_point(framing.position),
            'mirrored-eye', moment, height,
        )
        name('view_rays', view_rays(shot.camera), 'rays', moment)

        # A picture taken ``astray()`` always has layers turning
        turning = cast('Turning', shot.scene.turning)
        name('scene_time', shot.scene.time, 'time', moment)
        name('turning_axis', turning.axis, 'axis', moment)
        name(
            'turning_layers', (turning.low, turning.high), 'layers', moment,
        )
        name(
            'turning_spin',
            (math.cos(turning.angle), math.sin(turning.angle)),
            'spin', moment,
        )

    return known


def record_picture(reel: Reel, shots: Sequence[Shot]) -> Json:
    """
    Write down how a picture is made.

    Args:
        reel: What the pictures have in common.
        shots: Its moments, taken ``astray()``.

    Returns:
        The tape.

    """
    first = shots[0]
    tape = Tape(
        reel,
        [b''.join(shot.scene.pack_instances()) for shot in shots],
        known_values(shots),
    )
    context = cast('moderngl.Context', tape)
    target = OffscreenTarget.create(context, PICTURE, Pipeline.landing_samples(
        first.look, first.material, first.scenery, first.drawing,
    ))
    renderer = Renderer.create(context, first.scene.geometry)

    target.use()
    expose(Pipeline(context), renderer, shots)
    target.resolve()

    return tape.written(cast('TapeFramebuffer', target.resolved))


def record_pictures(
        reel: Reel,
        shot: Shot,
        *,
        poster: bool = False,
        blurred: bool = False,
) -> Json:
    """
    Write down every way the picture of a cube is made.

    Args:
        reel: What the pictures have in common.
        shot: The cube at rest.
        poster: Whether its light is to be followed once it is still.
        blurred: Whether what moves is.

    Returns:
        The tapes: ``still``, ``blurred``, made of several moments, the same
        two seen from under the ground, and ``poster``.

    """
    moments = (
        STAGED_SHUTTER_STEPS
        if is_staged(shot.material, shot.scenery, shot.drawing)
        else WINDOW_SHUTTER_STEPS
    )
    counts = {'still': 1} | ({'blurred': moments} if blurred else {})
    sides = {'': RAISED} | (
        {'-below': LOWERED} if shot.scenery.ground else {}
    )
    tapes = {
        f'{ kind }{ side }': record_picture(reel, [
            astray(shot, moment, pitch) for moment in range(count)
        ])
        for kind, count in counts.items()
        for side, pitch in sides.items()
    }
    traced = replace(shot, tracing=Tracing(1))

    if poster and traced.traced:
        tapes |= {
            f'poster{ side }': record_picture(reel, [astray(traced, 0, pitch)])
            for side, pitch in sides.items()
        }

    return tapes


def swept_box(
        scene: Scene,
        instance: 'CubieInstance',
        rotations: Iterable[Mat4],
) -> Box:
    """
    Measure the room a piece takes all along a turn.

    Args:
        scene: The cube it is a piece of.
        instance: The piece, at rest.
        rotations: The places it goes through, close to one another.

    Returns:
        Its box.

    """
    boxes = [
        piece_box(scene, instance, rotation @ instance.model)
        for rotation in rotations
    ]

    return Box.around(
        [corner for box in boxes for corner in box], SWEEP_MARGIN,
    )


def record_boxes(scene: Scene, cue: 'Cue | None', reach: float) -> bytes:
    """
    Write the boxes of the pieces, all along a turn.

    A single table is good for the whole of it: a ray is only sent to some
    pieces it could have skipped.

    Args:
        scene: The cube at rest.
        cue: The move, none for a cube nothing turns in.
        reach: How far past its place a layer may swing, as a share of the
            turn.

    Returns:
        The table, as the poster quality reads it.

    """
    turn = cue.turn if cue else None
    rotations: list[Mat4] = []

    if turn is not None:
        steps = math.ceil(abs(turn.angle) * (1.0 + 2.0 * reach) / SWEEP_STEP)
        rotations = [
            turn.matrix(step / steps * (1.0 + 2.0 * reach) - reach)
            for step in range(steps + 1)
        ]

    return pack_boxes([
        swept_box(scene, instance, rotations)
        if turn is not None and turn.carries(instance.cubie)
        else piece_box(scene, instance, instance.model)
        for instance in scene.instances
    ])


@dataclass(slots=True)
class Colors:
    """The colors met on a cube, each kept once, by its number."""

    numbers: dict['Color', int] = field(default_factory=dict)

    def number(self, color: 'Color') -> int:
        """
        Give a color its number.

        Args:
            color: The color.

        Returns:
            Its number, a new one the first time.

        """
        return self.numbers.setdefault(color, len(self.numbers))

    def painted(
            self,
            cubies: Sequence['Cubie'],
            pieces: Iterable[tuple['Cubie', Sequence['Color']]],
    ) -> bytes:
        """
        Write the colors of a cube.

        Args:
            cubies: All the places a piece may be at.
            pieces: The place and the colors of the ones there are.

        Returns:
            Six numbers a place, ``MISSING`` where there is no piece.

        """
        known = dict(pieces)
        nothing = (MISSING,) * SIDES

        return struct.pack(f'<{ SIDES * len(cubies) }H', *(
            number
            for cubie in cubies
            for number in (
                map(self.number, known[cubie]) if cubie in known else nothing
            )
        ))


def record_state(
        reel: Reel,
        colors: Colors,
        scene: Scene,
        reached: Sequence[Sequence['Color']] = (),
) -> dict[str, Json]:
    """
    Write the colors of a cube between two moves.

    Args:
        reel: What keeps them.
        colors: The numbers of the colors.
        scene: The cube at rest.
        reached: The colors an overlay leads its pieces to, during the move
            that follows.

    Returns:
        Where the reel holds each of them, with how the pieces have turned
        when something is drawn in them.

    """
    cubies = scene.geometry.cubies
    instances = scene.instances
    painted = [instance.colors for instance in instances]
    anchors = {instance.cubie: instance.anchor for instance in instances}

    return {
        'colors': reel.keep(reel.buffers, colors.painted(cubies, zip(
            anchors, painted, strict=True,
        ))),
        'reached': reel.keep(reel.buffers, colors.painted(cubies, zip(
            anchors, reached, strict=True,
        ))) if reached and list(reached) != painted else None,
        'anchors': reel.keep(reel.buffers, struct.pack(
            f'<{ 3 * len(cubies) }b', *(
                axis
                for cubie in cubies
                for axis in anchors.get(cubie, (0, 0, 0))
            ),
        )),
    }


def record_pieces(scenes: Sequence[Scene]) -> bytes:
    """
    Write where the pieces of a cube are at rest.

    Args:
        scenes: The cube between its moves: a mask may hide other pieces of
            it every time.

    Returns:
        How large each one is and where it stands, in the world then on the
        grid, nine numbers a place.

    """
    stands = {
        instance.cubie: (
            *instance.model.values[0:11:5], *instance.model.values[12:15],
        )
        for scene in scenes
        for instance in scene.instances
    }
    cubies = scenes[0].geometry.cubies

    return struct.pack(f'<{ 9 * len(cubies) }f', *(
        value
        for cubie in cubies
        for value in (*stands.get(cubie, (0.0,) * 6), *cubie[:3])
    ))


def record_camera(camera: OrbitCamera) -> Json:
    """
    Write where a camera is, and all it takes to turn it around.

    Args:
        camera: The camera.

    Returns:
        Its angles, its distance and what it sees.

    """
    return {
        name: plain(getattr(camera, name))
        for name in (
            'yaw', 'pitch', 'roll', 'distance', 'fov', 'aspect', 'near', 'far',
        )
    } | {'reach': plain(2 * BOUNDING_RADIUS)}


@dataclass(frozen=True, slots=True)
class View:
    """
    One cube of a recording: its pieces, its moves and its camera.

    ``cues`` are the dates of its moves, in seconds, for whoever puts notes
    or names on them, and ``end`` when all of it is over. ``shot`` is its
    picture at rest.
    """

    written: Json
    cues: tuple['Cue', ...]
    end: float
    shot: Shot


def read_scenes(
        animation: 'Animation',
        cues: Sequence['Cue'],
) -> list[tuple[Scene, Sequence[Sequence['Color']]]]:
    """
    Play an algorithm from one rest to the next.

    Args:
        animation: What plays it, not started yet.
        cues: Its moves, on the clock of the animation.

    Returns:
        The cube before each turn, with the colors an overlay leads it to
        meanwhile, then the cube at the end.

    """
    scenes: list[tuple[Scene, Sequence[Sequence[Color]]]] = []

    for cue in cues:
        if cue.turn is None:
            continue

        animation.advance(cue.start - animation.clock + SOONEST)
        scenes.append((animation.resting, animation.reached))
        animation.advance(cue.end - animation.clock + SOONEST)

    return [*scenes, (animation.resting, ())]


class Course(NamedTuple):
    """
    What happens to a cube: its moves, their pace, and its camera.

    ``cues`` are on the clock of the animation, which ``speed`` has not
    touched. ``track`` holds two angles for every image of a director.
    """

    cues: tuple['Cue', ...] = ()
    playback: Playback = DEFAULT_PLAYBACK
    track: tuple[float, ...] = ()

    @property
    def played(self) -> tuple['Cue', ...]:
        """
        Tell when its moves are played.

        Returns:
            The moves, in the seconds of whoever watches.

        """
        speed = self.playback.speed

        return tuple(
            cue._replace(
                start=cue.start / speed, duration=cue.duration / speed,
            )
            for cue in self.cues
        )

    @property
    def end(self) -> float:
        """
        Tell when all of it is over, the camera back where it was.

        Returns:
            The date, in seconds.

        """
        landed = self.played[-1].end if self.cues else 0.0

        return max(landed, (len(self.track) // 2 - 1) / TRACK_RATE)

    @property
    def points(self) -> tuple[float, ...]:
        """
        Sample how a layer turns.

        Returns:
            How far it is, at regular dates, nothing without any move.

        """
        curve = self.playback.feel.curve

        return tuple(
            curve(point / CURVE_POINTS) for point in range(CURVE_POINTS + 1)
        ) if self.cues else ()

    @property
    def swing(self) -> float:
        """
        Tell how far a layer goes past its places.

        Returns:
            The share of a turn, zero for one which stops at once.

        """
        return max(
            [0.0, *(max(-point, point - 1.0) for point in self.points)],
        )


NOTHING_HAPPENS = Course()


def record_move(cue: 'Cue', state: int, size: int, boxes: Json) -> Json:
    """
    Write a move: when it is, and what it turns.

    Args:
        cue: The move, in seconds.
        state: The number of the cube it starts from.
        size: How many layers there are.
        boxes: Where the boxes of its pieces are, for a poster.

    Returns:
        The move, turning nothing when it is a pause.

    """
    turn = cue.turn
    told: Json = None

    if turn is not None:
        told = {
            'axis': turn.axis, 'angle': plain(turn.angle),
            'layers': tuple(sorted(turn.coordinates)),
            'whole': len(turn.coordinates) == size,
            'boxes': boxes,
        }

    return {
        'name': str(cue.move.untimed), 'start': plain(cue.start),
        'duration': plain(cue.duration), 'state': state, 'turn': told,
    }


def record_view(
        reel: Reel,
        shot: Shot,
        scenes: Sequence[tuple[Scene, Sequence[Sequence['Color']]]],
        course: Course = NOTHING_HAPPENS,
) -> View:
    """
    Write a cube, and what happens to it.

    Args:
        reel: What keeps the pieces and their colors.
        shot: The picture of the cube, nothing being turned yet.
        scenes: The cube before each turn, then at the end.
        course: What happens to it.

    Returns:
        The view.

    """
    colors = Colors()
    played, swing, track = course.played, course.swing, course.track
    geometry = shot.scene.geometry

    def boxes(scene: Scene, cue: 'Cue | None' = None) -> Json:
        """
        Keep the boxes of the pieces, when a poster asks for them.

        Returns:
            Where they are kept, if they are.

        """
        return reel.keep(reel.buffers, record_boxes(
            scene, cue, swing,
        )) if shot.tracing else None

    # The pieces a mask hides are not at the same places from one to the next
    states = tuple(
        record_state(reel, colors, scene, reached) | {'boxes': boxes(scene)}
        for scene, reached in scenes
    )
    turned = 0
    moves: list[Json] = []

    for cue in played:
        moves.append(record_move(
            cue, turned, geometry.size,
            boxes(scenes[turned][0], cue) if cue.turn else None,
        ))
        turned += cue.turn is not None

    return View({
        'camera': record_camera(shot.camera),
        'track': reel.keep(reel.buffers, struct.pack(
            f'<{ len(track) }f', *track,
        )) if track else None,
        'rate': TRACK_RATE,
        'curve': plain(course.points),
        'grid': geometry.size,
        'pieces': reel.keep(reel.buffers, record_pieces(
            [scene for scene, _ in scenes],
        )),
        'colors': tuple(map(plain, colors.numbers)),
        'states': states,
        'moves': tuple(moves),
        'bent': int(geometry.shape.deformed),
        'ground': plain(Ground.under(
            shot.scene, shot.light, shot.orientation,
        ).height) if shot.scenery.ground else None,
        'speed': course.playback.speed,
        'end': plain(course.end),
    }, played, course.end, shot)


def record_scene(
        reel: Reel,
        scene: Scene,
        camera: OrbitCamera,
        presentation: Presentation,
        playback: Playback = DEFAULT_PLAYBACK,
) -> View:
    """
    Write a cube, or a wall of them, nothing turns in.

    Args:
        reel: What keeps it.
        scene: The cube.
        camera: Where it is looked at from.
        presentation: How its picture is made.
        playback: How fast its material lives.

    Returns:
        The view.

    """
    return record_view(
        reel, picture_of(scene, camera, presentation), [(scene, ())],
        Course(playback=playback),
    )


def record_film(reel: Reel, film: 'Film') -> View:
    """
    Write an algorithm playing on a cube.

    Args:
        reel: What keeps it.
        film: The algorithm, the cube, and how it is played.

    Returns:
        The view.

    """
    playback = film.playback
    animation = film.animation()
    cues = tuple(animation.cues())
    scene = animation.resting
    camera = film.presentation.camera(scene.geometry.radius)
    directed = replace(film, playback=replace(
        playback, frame_rate=TRACK_RATE, shutter=0.0,
    ))

    return record_view(
        reel, picture_of(scene, camera, film.presentation),
        read_scenes(animation, cues),
        Course(cues, playback, tuple(
            angle
            for frame in (directed if playback.camera == DIRECTOR else ())
            for angle in (frame[-1].camera.yaw, frame[-1].camera.pitch)
        )),
    )


def picture_of(
        scene: Scene,
        camera: OrbitCamera,
        presentation: Presentation,
) -> Shot:
    """
    Describe the picture of a cube.

    Args:
        scene: The cube.
        camera: Where it is looked at from.
        presentation: How its picture is made.

    Returns:
        The picture, traced when a poster is asked for.

    """
    return Shot(
        scene, camera, presentation.look, presentation.orientation,
        presentation.material, presentation.scenery, presentation.drawing,
        tracing=Tracing(1) if presentation.quality == POSTER else None,
    )


@dataclass(frozen=True, slots=True)
class Recording:
    """
    One or several cubes, and all it takes to show them.

    ``told`` is written as JSON, the ``buffers`` it names by their number
    coming after it, and ``programs`` are the shaders it takes.
    """

    told: dict[str, Json]
    buffers: tuple[bytes, ...]
    programs: tuple[str, ...]

    @classmethod
    def of(
            cls,
            write: Callable[[Reel], Sequence[View]],
            *,
            shutter: float = 0.0,
            voice: 'Voice | None' = None,
            **told: Json,
    ) -> Self:
        """
        Record cubes shown side by side, whose pictures are made alike.

        Args:
            write: What writes each of them on the reel it is given.
            shutter: How long the shutter stays open.
            voice: What their moves sound like, nothing for silent ones.
            told: What else is to be told.

        Returns:
            The recording.

        """
        reel = Reel()
        views = write(reel)
        shot = views[0].shot
        moving = any(view.end for view in views)
        tapes = record_pictures(
            reel, replace(shot, tracing=None),
            poster=shot.tracing is not None,
            blurred=bool(shutter) and moving,
        )
        notes = sorted(
            strike for view in views for strike in strikes(view.cues)
        )

        return cls({
            **told,
            'views': tuple(view.written for view in views),
            'tapes': tapes,
            'values': tuple(reel.values),
            'shutter': shutter,
            'living': int(bool(shot.material.flow)),
            'notes': tuple(
                (plain(start), plain(pitch), int(long))
                for start, pitch, long in notes
            ) if voice else (),
            'voice': {
                'wave': voice.wave, 'pitch': voice.pitch, 'ring': voice.ring,
                'bright': voice.bright, 'dull': voice.dull,
            } if voice else None,
        }, tuple(reel.buffers), tuple(reel.programs))

    def pack(self) -> bytes:
        """
        Write the recording as a single run of bytes.

        Returns:
            How long the JSON is, on four bytes, the JSON itself, then the
            buffers, each starting on a multiple of four bytes.

        """
        places = []
        start = 0

        for buffer in self.buffers:
            places.append((start, len(buffer)))
            start += -(-len(buffer) // 4) * 4

        told = json.dumps(
            {
                **self.told, 'programs': self.programs, 'buffers': places,
            }, separators=(',', ':'),
            allow_nan=False,
        ).encode()
        told = told.ljust(-(-len(told) // 4) * 4)

        return b''.join((
            struct.pack('<I', len(told)), told,
            *(
                buffer.ljust(-(-len(buffer) // 4) * 4, bytes(1))
                for buffer in self.buffers
            ),
        ))

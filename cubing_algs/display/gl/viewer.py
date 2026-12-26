# ruff: file-ignore[import-outside-top-level]
"""
Interactive viewer of the GPU rendering backend.

A cube, a camera, a queue of moves, and the very same renderer an
offscreen render uses: nothing is drawn here that ``render()`` would not
draw, the cube simply keeps moving.

**This module owns no window and no loop.** It names neither glfw nor
any toolkit: a ``Viewer`` is driven by a *host* - the glfw one lives in
``host.py``, a Qt widget or anything else is written the same way - which
opens a context, hands it over as a ``Stage``, and calls ``frame()``,
``press()``, ``drag()`` and ``scroll()`` from its own loop. That is what
lets the very same viewer be embedded in an application that already has
an event loop of its own.

``Viewer.run()`` is the convenience of the library, and the only line
here reaching for the glfw host.
"""
import math
import tempfile
import time
from collections import deque
from contextlib import nullcontext
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Any
from typing import Self
from typing import cast

from cubing_algs.annotations import CubeDisplayMask
from cubing_algs.display.constants import DISTANCE
from cubing_algs.display.gl import poster
from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.camera import fit_aspect
from cubing_algs.display.gl.camera import fit_fov
from cubing_algs.display.gl.constants import AXES_REACH
from cubing_algs.display.gl.constants import DEFAULT_LOOK
from cubing_algs.display.gl.constants import EXPLODE_SPEED
from cubing_algs.display.gl.constants import EXPLODE_SPREAD
from cubing_algs.display.gl.constants import FRAME_RATE
from cubing_algs.display.gl.constants import MOVE_DURATION
from cubing_algs.display.gl.constants import ORBIT_SENSITIVITY
from cubing_algs.display.gl.constants import SCREENSHOT_NAME
from cubing_algs.display.gl.constants import SPREAD_SETTLED
from cubing_algs.display.gl.constants import STAGED_SHUTTER_STEPS
from cubing_algs.display.gl.constants import VIEWER_BACKGROUND
from cubing_algs.display.gl.constants import VIEWER_SIZE
from cubing_algs.display.gl.constants import WINDOW_LIMIT
from cubing_algs.display.gl.constants import WINDOW_SAMPLES
from cubing_algs.display.gl.constants import WINDOW_SHUTTER_STEPS
from cubing_algs.display.gl.constants import ZOOM_STEP
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.constants import output
from cubing_algs.display.gl.context import GLContextError
from cubing_algs.display.gl.context import describe
from cubing_algs.display.gl.director import View
from cubing_algs.display.gl.encode import write_png
from cubing_algs.display.gl.film import Frame
from cubing_algs.display.gl.film import Moment
from cubing_algs.display.gl.film import Operator
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.metrics import Monitor
from cubing_algs.display.gl.metrics import RenderProfile
from cubing_algs.display.gl.overlay import Legend
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.pipeline import is_staged
from cubing_algs.display.gl.poster import Tracing
from cubing_algs.display.gl.poster import share_paths
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import AxesRenderer
from cubing_algs.display.gl.renderer import GpuTimer
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.scene import INSTANCE_SIZE
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import resolve_display
from cubing_algs.display.gl.staging import Shot
from cubing_algs.display.gl.staging import draw_calls
from cubing_algs.display.gl.staging import expose
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import OrientationTracker
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.numeric import is_finite_number
from cubing_algs.display.options import DEFAULT_CAMERA
from cubing_algs.display.options import DEFAULT_DRAWING
from cubing_algs.display.options import DEFAULT_FEEL
from cubing_algs.display.options import DEFAULT_MATERIAL
from cubing_algs.display.options import DEFAULT_OVERLAY
from cubing_algs.display.options import DEFAULT_QUALITY
from cubing_algs.display.options import DEFAULT_SCENERY
from cubing_algs.display.options import DEFAULT_SHAPE
from cubing_algs.display.options import DIRECTOR
from cubing_algs.display.options import POSTER
from cubing_algs.display.options import Drawing
from cubing_algs.display.options import Feel
from cubing_algs.display.options import Material
from cubing_algs.display.options import MotionOptions
from cubing_algs.display.options import Overlay
from cubing_algs.display.options import Scenery
from cubing_algs.display.options import Shape
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import check_options
from cubing_algs.display.options import option_names
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.timing import untime_moves

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

    from cubing_algs.algorithm import Algorithm
    from cubing_algs.vcube import VCube

# Letters turning a face of the cube, and the ones turning a middle
# slice. A host hands over the letter of the key that was pressed, which
# is already the notation of the move: no table maps the two.
FACE_KEYS = frozenset('RUFLDB')
SLICE_KEYS = frozenset('MES')

# Letters turning the whole cube, whose notation is lowercase.
ROTATION_KEYS = {'X': 'x', 'Y': 'y', 'Z': 'z'}

# Options a viewer holds under another name: a window named the duration
# of a move first, and ``camera`` is the one the mouse orbits.
VIEWER_FIELDS = {'move_duration': 'duration', 'camera': 'camera_mode'}

# Options settled before a viewer is built: the cube it is given is
# already turned, and a square image is a square window.
VIEWER_SETTLED = frozenset({'orientation', 'image_size'})


def key_notation(
        letter: str,
        *,
        prime: bool = False,
        double: bool = False,
        wide: bool = False,
) -> str:
    """
    Read the move a key stands for, modifiers included.

    Args:
        letter: The uppercase letter of the key, empty for none.
        prime: Whether the move is turned the other way.
        double: Whether the move is a half turn. Wins over ``prime``.
        wide: Whether a face turn takes the layer behind it along.
            Meaningless on a slice or on a rotation, and ignored there.

    Returns:
        The notation of the move, empty when the key plays none.

    """
    if letter in ROTATION_KEYS:
        base = ROTATION_KEYS[letter]
    elif letter in SLICE_KEYS:
        base = letter
    elif letter in FACE_KEYS:
        base = f'{ letter }w' if wide else letter
    else:
        return ''

    if double:
        return f'{ base }2'

    return f"{ base }'" if prime else base


def resolve_orientation(
        source: Quat | OrientationTracker | None,
) -> Quat:
    """
    Read how the cube is held, whoever is holding it.

    A tracker is read rather than copied, so that whatever feeds it -
    the thread of a bluetooth cube, a replay - only has to hand it over
    once, and every frame then draws the last quaternion it received. A
    quaternion given directly is taken as it comes.

    Args:
        source: The tracker following a sensor, a quaternion of its own,
            or nothing when no one outside is holding the cube.

    Returns:
        The rotation to draw the whole cube with, the identity when
        nothing outside is holding it.

    """
    if source is None:
        return IDENTITY

    if isinstance(source, OrientationTracker):
        return source.orientation

    return source


def settle_spread(spread: float, target: float, delta: float) -> float:
    """
    Move the opening of the cube towards what it is asked for.

    An exponential approach rather than a fixed step: the same second of
    elapsed time carries the same share of the distance, whether it came
    as one frame or as sixty. It never quite lands, so what is within
    ``SPREAD_SETTLED`` of the target is snapped onto it - a cube still
    moving by a thousandth would rebuild its scene forever.

    Args:
        spread: How far the cube stands open now.
        target: How far open it is heading.
        delta: Seconds gone by since the last call.

    Returns:
        The opening the elapsed time leads to.

    """
    moved = target + (spread - target) * math.exp(-EXPLODE_SPEED * delta)

    if abs(moved - target) < SPREAD_SETTLED:
        return target

    return moved


def screenshot_path() -> Path:
    """
    Build the name of the next screenshot.

    Returns:
        A path in the temporary directory, stamped with the current
        time, and numbered from 2 when that name is already taken, so
        that two screenshots never overwrite one another.

    """
    stamped = Path(tempfile.gettempdir()) / time.strftime(SCREENSHOT_NAME)
    path = stamped
    number = 2

    while path.exists():
        path = stamped.with_stem(f'{ stamped.stem }-{ number }')
        number += 1

    return path


def viewer_fields(options: WindowOptions) -> dict[str, Any]:
    """
    Read the options of a window as the fields of a viewer.

    Args:
        options: The options, by name.

    Returns:
        The ones that are given, by the name a viewer has for each. The
        ones settled before a viewer is built are left out.

    """
    check_options(WindowOptions, options)

    return {
        VIEWER_FIELDS.get(name, name): value
        for name, value in options.items()
        if name not in VIEWER_SETTLED and value is not None
    }


@dataclass(slots=True)
class Stage:
    """
    The GPU side of a viewer: a context, and what draws into it.

    Held apart from the viewer so that the cube, the camera and the
    animation all exist before any context does, and outlive it - which
    is what keeps the rest of the viewer testable without a GPU.

    It knows nothing of windows. Whoever opened the context owns it and
    gives it back; the stage only ever releases what it built itself.
    ``target`` is the framebuffer a frame lands in: the screen when left
    out, and the widget one under a toolkit rendering into an FBO of its
    own, ``QOpenGLWidget`` among them. ``corner`` is where the picture
    starts in it, from the bottom left, when it only takes a part of it:
    the rest is then left alone.
    """

    context: 'moderngl.Context'
    renderer: Renderer
    axes: AxesRenderer
    size: tuple[int, int]
    target: 'moderngl.Framebuffer | None' = None
    background: tuple[float, float, float, float] = VIEWER_BACKGROUND
    timer: GpuTimer | None = None
    corner: tuple[int, int] | None = None
    pipeline: Pipeline = field(init=False)

    def __post_init__(self) -> None:
        """Set the passes up, which build nothing before they draw."""
        self.pipeline = Pipeline(self.context, limit=WINDOW_SAMPLES)

    @classmethod
    def attach(
            cls,
            context: 'moderngl.Context',
            geometry: CubeGeometry,
            size: tuple[int, int],
            target: 'moderngl.Framebuffer | None' = None,
    ) -> Self:
        """
        Build everything drawing takes, on a context somebody else owns.

        The context must have been made current beforehand.

        Args:
            context: The context to draw with.
            geometry: The mesh of a cubie and the cubies to place it on.
            size: Width and height of the drawing surface, in pixels.
            target: The framebuffer to draw into. The screen of the
                context when left out.

        Returns:
            A stage ready to be drawn into.

        """
        return cls(
            context=context,
            renderer=Renderer.create(context, geometry),
            axes=AxesRenderer.create(context, geometry.radius * AXES_REACH),
            size=size,
            target=target,
            timer=GpuTimer.create(context),
        )

    @property
    def framebuffer(self) -> 'moderngl.Framebuffer':
        """
        Tell where a frame lands.

        Returns:
            The framebuffer given at attach time, the screen of the
            context when none was.

        """
        if self.target is None:
            return self.context.screen

        return self.target

    def use(self) -> None:
        """
        Make the drawing surface current and clear it.

        The viewport is set on every frame rather than on resize alone:
        moderngl reads the size of the screen framebuffer once, when the
        context is created, and would otherwise draw into the window the
        user opened rather than into the one they are looking at.
        """
        framebuffer = self.framebuffer
        part = None if self.corner is None else (*self.corner, *self.size)

        framebuffer.use()
        self.context.viewport = part or (0, 0, *self.size)
        framebuffer.clear(color=self.background, viewport=part)

    def close(self) -> None:
        """
        Give back what the stage built on the GPU.

        The context is left alone: it belongs to whoever created it, and
        an embedded viewer must not take a toolkit's context down with
        it. The timer is dropped rather than released, moderngl giving a
        query back to the garbage collector alone.
        """
        self.timer = None

        self.pipeline.release()
        self.axes.release()
        self.renderer.release()


@dataclass(slots=True)  # ruff: ignore[too-many-public-methods]
class Viewer:
    """
    A cube turning under the mouse and the keyboard, in any host.

    Built with the options of ``render()``, so that what a window shows
    and what a PNG holds are the same picture: same palette, same mode,
    same mask, same framing. The mode is resolved once, when the viewer
    is built, exactly as an animation does it: it may reorient the cube,
    and reading that orientation again after every move would make the
    cube jump around.

    The viewer owns no window and no loop. A host attaches a ``Stage``
    to it, then calls ``frame()`` once per frame and hands the input
    over through ``press()``, ``drag()``, ``scroll()`` and ``resize()``.
    ``run()`` is the shortcut opening a glfw window of its own.

    ``orientation`` is where something outside takes the cube in hand: a
    quaternion, or an ``OrientationTracker`` fed by a bluetooth sensor,
    the tracker then being read anew on every frame. The camera keeps
    orbiting on top of it, and the light stays where it is.

    ``exploded`` opens the cube up, every piece flying away from the
    center: a host toggles it the way it toggles ``show_axes``, and the
    cube travels there rather than jumping. The camera stays where it
    is, so an open cube grows on the screen and reaches past the border
    of the window - the wheel is what looking inside costs. It is what
    ``shape='apart'`` sets: such a viewer opens on a cube already open,
    framed whole, and closes it the same way. ``scene`` stays the picture
    of the frame, ``assembled`` the cube as the animation built it,
    before it was opened.

    ``lighting``, ``material``, ``shape``, ``scenery``, ``drawing``,
    ``overlay``, ``quality``, ``trails``, ``feel``, ``shutter`` and
    ``speed`` are the options of ``WindowOptions``, by name or by value,
    and ``camera_mode`` is its ``camera``, ``steered`` telling that the
    mouse took it from the director. ``moments`` is what the last frame
    is made of when the shutter saw something move. A ``lighting`` given
    wins over ``look``. What they resolve to is held in ``presentation``
    and ``playback``.

    ``debug`` turns the performance monitoring on: what a frame costs is
    always measured on the processor, two clock readings being nothing
    next to a frame, but the GPU is only timed when it is asked for, a
    timer query being the one measure that costs something.
    """

    cube: 'VCube'
    palette: str = ''
    mode: str = ''
    mask: CubeDisplayMask = ''
    rotation: str = ''
    distance: float = 0.0
    window_size: tuple[int, int] = VIEWER_SIZE
    look: Look = DEFAULT_LOOK
    duration: float = MOVE_DURATION
    debug: bool = False
    show_axes: bool = False
    orientation: Quat | OrientationTracker | None = None
    exploded: bool = False
    lighting: str | Look = ''
    material: str | Material = DEFAULT_MATERIAL
    shape: str | Shape = DEFAULT_SHAPE
    scenery: str | Scenery = DEFAULT_SCENERY
    drawing: str | Drawing = DEFAULT_DRAWING
    overlay: str | Overlay = DEFAULT_OVERLAY
    quality: str = DEFAULT_QUALITY
    trails: 'str | Algorithm' = ''
    feel: str | Feel = DEFAULT_FEEL
    camera_mode: str = DEFAULT_CAMERA
    shutter: float = 0.0
    speed: float = 1.0

    presentation: Presentation = field(init=False)
    playback: Playback = field(init=False)
    monitor: Monitor = field(init=False, default_factory=Monitor)
    geometry: CubeGeometry = field(init=False)
    camera: OrbitCamera = field(init=False)
    scene: Scene = field(init=False)
    assembled: Scene = field(init=False)
    moments: Frame = field(init=False, default=())
    steered: bool = field(init=False, default=False)
    spread: float = field(init=False, default=0.0)
    origin: 'VCube' = field(init=False)
    stage: Stage | None = field(init=False, default=None)
    animation: Animation = field(init=False)
    pending: deque[tuple[str, float]] = field(
        init=False, default_factory=deque[tuple[str, float]],
    )
    awaited: 'tuple[VCube, deque[tuple[str, float]]]' = field(init=False)
    played: 'tuple[VCube, deque[tuple[str, float]]]' = field(init=False)

    def __post_init__(self) -> None:
        """
        Settle what is drawn, and how it is framed, once and for all.

        Raises:
            ValueError: When no window is of the size asked for.

        """
        width, height = self.window_size

        if not all(1 <= side <= WINDOW_LIMIT for side in (width, height)):
            msg = (
                f'A window is 1 to { WINDOW_LIMIT } pixels wide and high, '
                f'got { width }x{ height }'
            )
            raise ValueError(msg)

        self.read_options()

        self.cube, self.mask = resolve_display(
            self.cube.copy(full=True), self.palette,
            mode=self.mode, mask=self.mask,
        )

        if self.presentation.shape.spread:
            self.exploded = True
            self.spread = self.opening

        self.origin = self.cube.copy(full=True)
        self.geometry = self.presentation.geometry(self.cube.size)
        self.reload()

        self.played = self.awaited = (self.cube, self.pending)

        self.camera = OrbitCamera.from_rotation(
            self.rotation, self.distance, self.geometry.radius, width / height,
            self.presentation.fill,
        )

    def read_options(self) -> None:
        """Turn the fields that are options into what is drawn from them."""
        options = cast('MotionOptions', {
            name: getattr(self, VIEWER_FIELDS.get(name, name))
            for name in option_names(MotionOptions)
            if name not in VIEWER_SETTLED
        })
        options['lighting'] = self.lighting or self.look

        self.presentation = Presentation.from_options(options)
        self.playback = Playback.from_options(options)
        self.look = self.presentation.look

    @classmethod
    def from_options(cls, cube: 'VCube', options: WindowOptions) -> Self:
        """
        Build the viewer a set of options asks for.

        Args:
            cube: The cube to show, already turned to the orientation
                the options may name: a viewer turns none.
            options: The options, by name. One left empty keeps its
                default.

        Returns:
            The viewer, ready to be handed to a host.

        """
        said = viewer_fields(options)

        if side := options.get('image_size'):
            said.setdefault('window_size', (side, side))

        return cls(cube, **said)

    def __setattr__(self, name: str, value: object) -> None:
        """
        Give a cube put in the viewer a queue of moves of its own.

        Only the order they come in tells the moves a state already
        holds from the ones to play on it. A new queue is opened for
        those behind it, and the ones in front go with the old one,
        which is never emptied: the loop may be reading it.

        The cube and its queue are handed over as one, in a single
        write, so that a producer of its own thread never has the loop
        play the moves of a state on another.

        Args:
            name: The attribute to write.
            value: What to write in it.

        """
        object.__setattr__(self, name, value)

        # Unset until the viewer is built on the cube it was given
        if name == 'cube' and hasattr(self, 'awaited'):
            # Not read back: the loop may have written its own meanwhile
            queue: deque[tuple[str, float]] = deque()
            self.pending = queue
            self.awaited = (cast('VCube', value), queue)

    def hold(self, cube: 'VCube') -> None:
        """
        Write the cube of the viewer without taking it for a new state.

        Args:
            cube: The cube the viewer is to answer with.

        """
        # The only way around the __setattr__ of the class
        # ruff: ignore[unnecessary-dunder-call]
        object.__setattr__(self, 'cube', cube)

    def take(self) -> None:
        """Start playing on the last cube put in the viewer."""
        self.played = self.awaited
        self.hold(self.played[0])
        self.reload()

    @property
    def opening(self) -> float:
        """
        Tell how far the cube of this viewer opens up.

        Returns:
            The spread of its shape, or the one of ``apart`` for a shape
            which is not open by itself.

        """
        return self.presentation.shape.spread or EXPLODE_SPREAD

    @property
    def legend(self) -> Legend | None:
        """
        Tell what the colors of the overlay now stand for.

        Returns:
            The ramp and its bounds, which follow the moves as they come,
            or nothing without an overlay.

        """
        gauge = self.animation.gauge

        return gauge.legend if gauge is not None else None

    @property
    def framing_fov(self) -> float:
        """
        Tell the field of view holding the whole cube, before any zoom.

        The room its scenery and its halo need around it is part of it.

        Returns:
            The vertical field of view of a square viewport, in radians.

        """
        return fit_aspect(
            fit_fov(self.geometry.radius, self.distance or DISTANCE),
            self.presentation.fill,
        )

    def reload(self) -> None:
        """
        Start a fresh animation on the cube the viewer now holds.

        One animation is built and kept, rather than one per move: it
        is the queue every producer pours into, and the only thing that
        ever turns the cube. The viewer holds the very cube the
        animation plays on, so what a move lands on is what the viewer
        shows, with nothing to hand back and forth.
        """
        self.animation = Animation(
            self.cube, '',
            replace(
                self.presentation,
                palette=self.palette, mode='', mask=self.mask,
                # The viewer opens the cube itself, and closes it
                shape=self.presentation.shape.closed,
            ),
            duration=self.duration,
            feel=self.playback.feel,
        )
        self.animation.resume()

        self.moments = ()
        self.hold(self.animation.cube)
        self.assembled = self.animation.resting
        self.scene = self.assembled.exploded(self.spread)

    def require_stage(self) -> Stage:
        """
        Hand the stage being drawn into over.

        Returns:
            The stage the viewer draws into.

        Raises:
            GLContextError: When no stage is attached.

        """
        if self.stage is None:
            msg = 'The viewer has no window open'
            raise GLContextError(msg)

        return self.stage

    def attach(self, stage: Stage) -> None:
        """
        Draw into the stage a host has just opened.

        Args:
            stage: The context and the renderers to draw with. Its size
                is taken as the one of the drawing surface, so a host
                reporting a framebuffer larger than the window it asked
                for frames the cube on what it truly has.

        """
        self.stage = stage
        self.resize(stage.size)

    def detach(self) -> None:
        """
        Give the stage back, if one is attached.

        What the stage built on the GPU is released; the context is not,
        a host having every right to keep drawing something else with
        it.
        """
        if self.stage is None:
            return

        self.stage.close()
        self.stage = None

    def push(self, notation: str, age: float = 0.0) -> bool:
        """
        Queue a move to be played, when the cube can take it.

        A cube refuses what its size makes meaningless, an ``M`` on a
        2x2x2 among others. Such a move is dropped here rather than in
        the middle of the loop, where it would bring the window down.
        What is played on is a copy of ``origin``: whether a move is
        valid only depends on the size of the cube, never on its state,
        and nothing touches ``origin`` after the viewer is built. A
        producer of its own thread may therefore push, ``deque.append``
        being atomic.

        The move is validated undressed of its timestamps, and queued
        dressed: a producer stamping what it sends - a bluetooth cube, a
        replay - has its cadence read from those very stamps. Those are
        checked first, so that a stamp too long to be read is refused
        here too.

        ``age`` is what a producer knows and the viewer cannot: **the
        move already happened, and it happened that long ago**. A
        bluetooth cube reports a face once it has stopped turning, and
        the report travels; by the time it is pushed, the hand is
        somewhere else entirely. The move is therefore dated back by
        that much, and the animation starts it where it would already
        stand rather than from zero - a turn older than its own beat
        lands on the very frame it arrives on. It is an **age and not a
        date** on purpose: a producer reading another clock than
        ``perf_counter`` - a cube counting its own milliseconds, a
        publisher stamping epoch seconds - can always say how old
        something is, and never where it sits on a clock it has no
        origin for.

        Args:
            notation: The move to play, empty for none.
            age: How long ago the move truly happened, in seconds. Zero
                for a move happening now, which is what a key press is.
                A negative one is read as zero: nothing is played before
                it is pushed. So is one that is not finite, which no
                turn could ever be timed on.

        Returns:
            True when the move was queued.

        """
        if not notation:
            return False

        try:
            moves = parse_moves(notation)
            # The cube never reads a time: one the animation could not
            # read is refused here, before the times are taken off
            if not all(move.is_valid_time for move in moves):
                return False

            self.origin.copy().rotate(moves.transform(untime_moves))
        except InvalidMoveError:
            return False

        if not is_finite_number(age):
            age = 0.0

        self.pending.append((notation, time.perf_counter() - max(age, 0.0)))

        return True

    def press(
            self,
            letter: str,
            *,
            prime: bool = False,
            double: bool = False,
            wide: bool = False,
    ) -> bool:
        """
        Queue the move a key stands for.

        The vocabulary a host speaks: a letter and three modifiers, none
        of which belongs to any toolkit.

        Args:
            letter: The uppercase letter of the key, empty for none.
            prime: Whether the move is turned the other way.
            double: Whether the move is a half turn.
            wide: Whether a face turn takes the layer behind it along.

        Returns:
            True when the key played a move.

        """
        return self.push(
            key_notation(letter, prime=prime, double=double, wide=wide),
        )

    def drag(self, delta_x: float, delta_y: float) -> None:
        """
        Orbit the camera along a movement of the mouse.

        The cube turns the way the mouse goes: dragging to the right
        brings the left face in, dragging down brings the top in. A
        director leaves the camera alone from then on, until it is framed
        again.

        Args:
            delta_x: Pixels the cursor moved to the right.
            delta_y: Pixels the cursor moved down.

        """
        self.steered = True
        self.camera.orbit(
            -delta_x * ORBIT_SENSITIVITY,
            delta_y * ORBIT_SENSITIVITY,
        )

    def scroll(self, notches: float) -> None:
        """
        Move the camera closer to the cube, or further away.

        Args:
            notches: Notches the wheel was turned by, forward being
                positive.

        """
        self.camera.zoom(ZOOM_STEP ** notches)

    def operator(self) -> Operator:
        """
        Tell who runs the camera on this frame.

        Returns:
            The operator filming the animation: a director unless there
            is none, or unless the mouse took the camera from it.

        """
        directed = self.playback.camera == DIRECTOR and not self.steered

        return Operator(
            self.playback,
            View.of(self.rotation) if directed else None,
            resolve_orientation(self.orientation),
            limit=(
                STAGED_SHUTTER_STEPS
                if is_staged(
                    self.presentation.material, self.presentation.scenery,
                    self.presentation.drawing,
                )
                else WINDOW_SHUTTER_STEPS
            ),
            longest=1.0 / FRAME_RATE,
        )

    def advance(self, delta: float) -> Scene:
        """
        Let some time pass, and build the scene it leads to.

        The time it takes is measured, and it is the half of a frame the
        processor spends alone: the state machine, the scene it rebuilds
        and the colors it reads all happen here, with the GPU idle.

        The viewer cadences nothing: it hands the moves that arrived
        over, each with the moment it arrived, and the animation plays
        them at the cadence those moments describe. An arrival is
        stamped on the clock of the caller, so it is handed over as the
        age it has reached on this very frame - the two clocks are never
        assumed to have the same origin.

        A cube put in the viewer is taken here: a fresh animation starts
        on it, the moves that came before are dropped, being in it
        already, and the ones that came after are played on it.

        The opening of the cube travels here too, and the scene is only
        rebuilt when something moved: a cube standing still, open or
        closed, hands the very same scene over frame after frame, which
        is what the instance buffer is cached on.

        A tracker following a sensor is advanced here as well, on the
        very same clock: it is drawn through ``orientation`` rather
        than through the scene, but it is a state catching up with
        time exactly like the rest.

        The shutter and the director are played here: what the frame is
        made of is known once this returns, the scene being the last
        moment of it.

        Args:
            delta: Seconds gone by since the last call.

        Returns:
            The scene to draw right now.

        """
        start = time.perf_counter()

        if isinstance(self.orientation, OrientationTracker):
            self.orientation.advance(delta)

        if self.awaited is not self.played:
            self.take()

        speed = self.playback.speed
        clock = self.animation.clock + max(delta, 0.0) * speed
        queue = self.played[1]

        while queue:
            notation, arrival = queue.popleft()
            self.animation.extend(
                notation, at=clock - (start - arrival) * speed,
            )

        spread = settle_spread(
            self.spread, self.opening if self.exploded else 0.0, delta,
        )
        frame = self.operator().shoot(self.animation, self.camera, delta)
        assembled = frame[-1].scene
        self.moments = ()

        if len(frame) > 1:
            self.moments = tuple([
                moment._replace(scene=moment.scene.exploded(spread))
                for moment in frame
            ])
            self.assembled = assembled
            self.scene = self.moments[-1].scene
        elif assembled is not self.assembled or spread != self.spread:
            self.assembled = assembled
            self.scene = assembled.exploded(spread)

        self.spread = spread

        self.monitor.advance.add(time.perf_counter() - start)

        return self.scene

    def reset_cube(self) -> None:
        """Put the cube back to the state the viewer opened on."""
        self.cube = self.origin.copy(full=True)
        self.take()

    def reset_camera(self) -> None:
        """Frame the cube again, as it was framed when the window opened."""
        self.steered = False
        self.camera = OrbitCamera.from_rotation(
            self.rotation, self.distance,
            self.geometry.radius, self.camera.aspect,
            self.presentation.fill,
        )

    def resize(self, size: tuple[int, int]) -> None:
        """
        Take the drawing surface to a new size.

        The field of view is fitted again rather than kept: a window
        taller than it is wide would cut the cube on both sides. It is
        fitted on the framing distance and not on the current one, so
        that resizing a window never undoes a zoom.

        Args:
            size: Width and height of the framebuffer, in pixels. A null
                one, as a minimized window reports, is ignored.

        """
        width, height = size

        if not width or not height:
            return

        if self.stage is not None:
            self.stage.size = size

        self.camera.aspect = width / height
        self.camera.fov = fit_aspect(self.framing_fov, self.camera.aspect)

    def draw(
            self,
            scene: Scene | None = None,
            look: Look | None = None,
            camera: OrbitCamera | None = None,
    ) -> None:
        """
        Draw a picture into the stage, the one the viewer holds by default.

        The three overrides are the door of an effect: a host layering
        something on the cube describes the frame it wants and draws it,
        instead of writing into the viewer and putting it back
        afterwards. Nothing is kept, the next frame starting from the
        fields again - which is what keeps effects from compounding, and
        above all from leaking into the camera the mouse writes to too.

        Args:
            scene: The cube to draw, where its pieces stand and what
                color they take. The current scene when left out.
            look: How the light falls on it, an ambiance being all a
                ``Look`` should be asked for. The viewer's when left out.
            camera: Where the cube is looked at from. The camera of the
                viewer when left out, and a ``replace()`` of it moves
                nothing the mouse relies on.

        """
        start = time.perf_counter()

        stage = self.require_stage()

        stage.use()

        timer = stage.timer if self.debug else None

        with timer.timing() if timer else nullcontext():
            self.paint(
                stage,
                self.scene if scene is None else scene,
                self.look if look is None else look,
                self.camera if camera is None else camera,
            )

        # A timer answers for the frame before this one, which is what
        # keeps the reading from waiting on the GPU. Nothing is recorded
        # on the very first frame, no result having come back yet.
        if timer and timer.elapsed:
            self.monitor.gpu.add(timer.elapsed)

        self.monitor.draw.add(time.perf_counter() - start)

    def paint(
            self,
            stage: Stage,
            scene: Scene,
            look: Look,
            camera: OrbitCamera,
            image: Pipeline | None = None,
    ) -> None:
        """
        Draw the cube, and the axes when they are shown.

        What a picture of this viewer is made of, wherever it lands: the
        window a frame is drawn into and the offscreen target a
        screenshot is taken through show the very same thing, and that
        is a promise only one piece of code can keep.

        The framebuffer is neither bound nor cleared here, whoever owns
        it having done so already.

        The scene of the frame is drawn with all the moments it is made
        of, when the shutter saw something move. Any other one, the
        effect of a host for instance, is the picture it is.

        Args:
            stage: The renderers to draw with.
            scene: The cube to draw.
            look: How the light falls on it.
            camera: Where it is looked at from.
            image: The passes of a picture drawn to be read back as an
                image. The ones of the window when left out.

        """
        orientation = resolve_orientation(self.orientation)
        moments: Frame = (Moment(scene, camera),)

        if self.moments and self.moments[-1].scene is scene:
            moments = self.moments

            # Seen from wherever the caller says, for all of the frame
            if camera is not self.camera:
                moments = tuple([
                    moment._replace(camera=camera) for moment in moments
                ])

        expose(
            image or stage.pipeline,
            stage.renderer,
            [
                Shot(
                    placed, seen_from, look, orientation,
                    self.presentation.material, self.presentation.scenery,
                    self.presentation.drawing,
                    see_through=not stage.background[3],
                    tracing=self.tracing(
                        number, len(moments), live=image is None,
                    ),
                )
                for number, (placed, seen_from) in enumerate(moments)
            ],
            straight=image is not None,
            axes=stage.axes if self.show_axes else None,
        )

    def tracing(
            self,
            number: int,
            moments: int,
            *,
            live: bool,
    ) -> Tracing | None:
        """
        Tell what is spent on following the light of a picture.

        Args:
            number: The number of the moment of it.
            moments: How many there are.
            live: Whether it is a frame of the window, where only a few
                samples are drawn at once, and none of what is moving.

        Returns:
            What the moment is given, nothing in real time.

        """
        quality = self.presentation.quality

        if not live:
            return share_paths(quality, poster.IMAGE_PATHS, number, moments)

        if quality != POSTER or moments > 1:
            return None

        return Tracing(poster.WINDOW_PATHS, budget=poster.WINDOW_BUDGET)

    def frame(self, delta: float) -> None:
        """
        Play one frame: let time pass, and draw what it leads to.

        Neither swapping the buffers nor reading the events happens
        here: both belong to whoever owns the loop, and a toolkit does
        them on its own.

        Args:
            delta: Seconds gone by since the last frame. Measured by the
                host rather than assumed, so an animation lasts as long
                as it should whatever frame rate the machine holds.

        """
        self.advance(delta)
        self.draw()

    def profile(self) -> RenderProfile:
        """
        Tell what a frame has to draw, and what it draws into.

        The steady half of a performance report: it only moves when the
        cube, the window or the mode does. What belongs to a window -
        the refresh rate of the screen, the vsync - is left to the host
        to fill in.

        Returns:
            The profile of the picture being drawn.

        """
        stage = self.require_stage()
        info = describe(stage.context)
        instances = len(self.scene.instances)

        return RenderProfile(
            instances=instances,
            triangles=instances * self.geometry.mesh.triangle_count,
            instance_bytes=instances * INSTANCE_SIZE,
            size=stage.size,
            samples=(
                self.look.samples
                if Pipeline.landing_samples(
                    self.look, self.presentation.material,
                    self.presentation.scenery, self.presentation.drawing,
                )
                else min(self.look.samples, stage.pipeline.limit)
            ),
            draw_calls=int(self.show_axes) + draw_calls(
                self.look, self.presentation.material,
                self.presentation.scenery, self.presentation.drawing,
                trails=self.scene.trails is not None,
            ),
            context=f'{ info["renderer"] } - { info["version"] }',
        )

    def screenshot(self, path: str | Path = '') -> Path:
        """
        Write what the viewer shows to a PNG file.

        Drawn again into an offscreen framebuffer rather than read back
        from the window: a multisampled framebuffer cannot be read from
        directly, and the background comes out transparent this way, as
        it does in every other image of the backend. What the window
        shows is what the image holds, the axes included when they are
        on.

        Args:
            path: Where to write the image. A stamped name in the
                temporary directory when left out.

        Returns:
            The path the image was written to.

        """
        written = write_png(
            path or screenshot_path(), self.picture(),
            self.require_stage().size,
        )
        output(f'Screenshot: { written }')

        return written

    def picture(self) -> bytes:
        """
        Draw what the viewer shows as an image, and read it back.

        Returns:
            The rows of RGBA pixels, bottom row first, as many of them as
            the stage is high.

        """
        stage = self.require_stage()
        target = OffscreenTarget.create(
            stage.context, stage.size, Pipeline.landing_samples(
                self.look, self.presentation.material,
                self.presentation.scenery, self.presentation.drawing,
            ),
        )

        image = Pipeline(stage.context)

        try:
            target.use()
            self.paint(stage, self.scene, self.look, self.camera, image)

            return target.read()
        finally:
            image.release()
            target.release()

    def run(self) -> None:
        """
        Open a glfw window of its own and draw the cube until it closes.

        The convenience of the library, and the one place here knowing a
        host exists. An application owning its event loop attaches a
        stage and calls ``frame()`` instead.
        """
        from cubing_algs.display.gl.host import GlfwHost

        GlfwHost(self).run()

"""
What a picture of a cube is made of, gathered in one object.

Framing, palette, mode, mask, image size, lighting and the way the cube
is held all describe the same thing: the picture to make. They used to
travel as seven arguments in a row, which is how the way a bluetooth
sensor holds a cube could reach ``Renderer.draw()`` and go no further.

The object is threaded whole through the pipeline, each layer reading
the fields that concern it: the pure layer takes the palette, the mode
and the mask, the camera takes the rotation and the distance, the GPU
layer takes the size, the look and the orientation. One vocabulary from
the CLI down to the draw call, and no function re-deriving what another
has already settled. ``from_options()`` is the one place turning the
options of ``cubing_algs.display.options`` into it.

``Playback`` is the other half, and deliberately not the same object: it
says how an animation runs, not what a frame of it looks like.

Pure Python, no external dependency.
"""
import math
from dataclasses import dataclass
from dataclasses import fields
from typing import Self

from cubing_algs.annotations import CubeDisplayMask
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import ANIMATION_LOOP
from cubing_algs.display.gl.constants import DEFAULT_LOOK
from cubing_algs.display.gl.constants import FRAME_RATE
from cubing_algs.display.gl.constants import HALO_FILL
from cubing_algs.display.gl.constants import HOLD_END
from cubing_algs.display.gl.constants import HOLD_START
from cubing_algs.display.gl.constants import LIGHT_GAP
from cubing_algs.display.gl.constants import LOOP_LIMIT
from cubing_algs.display.gl.constants import MOVE_DURATION
from cubing_algs.display.gl.constants import POSTER_LIMIT
from cubing_algs.display.gl.constants import RENDER_SIZE
from cubing_algs.display.gl.constants import TRAIL_FILL
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.geometry import build_cube_geometry
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.options import DEFAULT_CAMERA
from cubing_algs.display.options import DEFAULT_DRAWING
from cubing_algs.display.options import DEFAULT_FEEL
from cubing_algs.display.options import DEFAULT_MATERIAL
from cubing_algs.display.options import DEFAULT_OVERLAY
from cubing_algs.display.options import DEFAULT_QUALITY
from cubing_algs.display.options import DEFAULT_SCENERY
from cubing_algs.display.options import DEFAULT_SHAPE
from cubing_algs.display.options import LIGHT
from cubing_algs.display.options import POSTER
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import STUDIO_PALETTE
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import Drawing
from cubing_algs.display.options import Feel
from cubing_algs.display.options import FingerprintOptions
from cubing_algs.display.options import Material
from cubing_algs.display.options import ModelOptions
from cubing_algs.display.options import MotionOptions
from cubing_algs.display.options import Overlay
from cubing_algs.display.options import Scenery
from cubing_algs.display.options import Shape
from cubing_algs.display.options import SoundOptions
from cubing_algs.display.options import land_options
from cubing_algs.parsing import parse_moves


@dataclass(frozen=True, slots=True)
class Presentation:
    """
    How a cube is turned into a picture.

    Every field has the default the library renders with, so that
    ``Presentation()`` is the plain picture and a variant is one
    ``dataclasses.replace()`` away. ``trails`` is written as a string,
    whatever the option was.
    """

    palette: str = ''
    mode: str = ''
    mask: CubeDisplayMask = ''
    rotation: str = ''
    distance: float = 0.0
    image_size: int = RENDER_SIZE
    look: Look = DEFAULT_LOOK
    orientation: Quat = IDENTITY
    material: Material = DEFAULT_MATERIAL
    shape: Shape = DEFAULT_SHAPE
    scenery: Scenery = DEFAULT_SCENERY
    drawing: Drawing = DEFAULT_DRAWING
    overlay: Overlay = DEFAULT_OVERLAY
    quality: str = DEFAULT_QUALITY
    trails: str = ''

    def __post_init__(self) -> None:
        """
        Refuse a size no picture is drawn at.

        Raises:
            ValueError: When there would be no pixel, or too many of them
                for the light of a poster to be followed.

        """
        if self.image_size < 1:
            msg = (
                f'An image is 1 pixel wide at least, got { self.image_size }'
            )
            raise ValueError(msg)

        if self.quality == POSTER and self.image_size > POSTER_LIMIT:
            msg = (
                f'A poster is { POSTER_LIMIT } pixels wide at the most, '
                f'got { self.image_size }'
            )
            raise ValueError(msg)

    @classmethod
    def from_options(
            cls,
            options: FingerprintOptions | ModelOptions,
    ) -> Self:
        """
        Describe the picture a set of options asks for.

        The options of an animation or of a window are taken as well:
        the ones about time belong to ``Playback`` and are left to it.
        So is ``orientation``, a pair of faces the cube itself is turned
        to, where the field of that name is the rotation of a sensor.

        Args:
            options: The options, by name.

        Returns:
            The picture, the defaults answering for what is not said.

        """
        landed = land_options(
            options,
            {field.name for field in fields(cls)} - {'orientation'},
        )

        # Zero is how the size of the library is asked for by name
        landed['image_size'] = landed.get('image_size') or RENDER_SIZE

        if 'trails' in landed:
            landed['trails'] = str(
                parse_moves(landed['trails'], trust_input=False),
            )

        return cls(**landed)

    @property
    def size(self) -> tuple[int, int]:
        """
        Give the size of the image, the way moderngl asks for it.

        Returns:
            Width and height, in pixels.

        """
        return (self.image_size, self.image_size)

    @property
    def colors(self) -> str:
        """
        Name the palette the cube is painted with.

        Returns:
            The palette asked for, or the one the lighting goes with,
            empty for the default one.

        """
        if self.palette or not self.look.is_studio:
            return self.palette

        return STUDIO_PALETTE

    def geometry(self, size: int) -> CubeGeometry:
        """
        Build the pieces of a cube of a given size.

        Printed stickers under the classic lighting are a mesh of their
        own, their edges cut, unless something is drawn in them.
        Everything else is drawn on rounded edges, the ones a studio has
        something to be reflected in, and so are the pieces of any other
        form or painted in flat tones, a drawing being the same under
        both lightings. The pieces made of light stand apart, being seen
        through one another.

        Args:
            size: Size of the cube.

        Returns:
            The mesh of a cubie and the instances placing it.

        """
        return build_cube_geometry(
            size,
            rounded=(
                self.look.is_studio
                or not self.material.printed
                or bool(self.material.pattern)
                or self.material.body != SOLID
                or not self.shape.plain
                or self.drawing.flat
            ),
            gap=LIGHT_GAP if self.material.body == LIGHT else 0.0,
            shape=self.shape,
        )

    @property
    def fill(self) -> float:
        """
        Tell how much of the picture the cube takes.

        Returns:
            All it can, unless its scenery, its halo, its trails or the
            ink around it needs some room.

        """
        fill = min(self.scenery.fill, 1.0 - 2.0 * self.drawing.line)

        if self.trails:
            fill = min(fill, TRAIL_FILL)

        if self.material.halo and not self.drawing.blank:
            return min(fill, HALO_FILL)

        return fill

    def camera(self, radius: float) -> OrbitCamera:
        """
        Build the camera framing a cube of a given size.

        The radius is the one of the geometry actually built, not the
        one of the box it is laid out in: the gap and the chamfer make a
        cube smaller than its box, by a share depending on its size.

        A picture is square, so nothing is said of the aspect here: a
        window is not a picture, and the viewer fits its own through
        ``OrbitCamera.from_rotation()``.

        Args:
            radius: Radius of the bounding sphere of the scene.

        Returns:
            A camera looking at the origin, framing the sphere exactly,
            or leaving around it the room its scenery and its halo need.

        """
        return OrbitCamera.from_rotation(
            self.rotation, self.distance, radius, fill=self.fill,
        )


@dataclass(frozen=True, slots=True)
class Playback:
    """
    How an animation runs, once every frame of it is known.

    Kept apart from ``Presentation``: a frame rate and a loop count say
    nothing about what a frame looks like, and a still image has no use
    for either.

    The two holds are the pace of an animation as well: what a looping
    GIF gives the eye to read the state it starts from and the one it
    ends on. They reach the file it is written to, which knows a duration
    per image, and not the series of PNG frames an animation falls back
    to, which carries no timing at all.

    ``speed`` is what the whole of the animation is played at, the holds
    left out, and ``shutter`` the share of the time between two frames
    it is seen during. ``lossless`` and ``dither`` say how a WebP and a
    GIF are written.
    """

    frame_rate: float = FRAME_RATE
    duration: float = MOVE_DURATION
    loop: int = ANIMATION_LOOP
    hold_start: float = HOLD_START
    hold_end: float = HOLD_END
    feel: Feel = DEFAULT_FEEL
    camera: str = DEFAULT_CAMERA
    shutter: float = 0.0
    speed: float = 1.0
    lossless: bool = False
    dither: bool = False

    def __post_init__(self) -> None:
        """
        Refuse a pace nothing can be played at.

        Raises:
            ValueError: When the animation would never go forward, when
                its shutter would open before it closes, or when an end of
                it would be held for less than nothing.

        """
        if not 0.0 < self.speed < math.inf:
            msg = f'A speed is more than 0, got { self.speed }'
            raise ValueError(msg)

        if not 0.0 <= self.shutter <= 1.0:
            msg = f'A shutter goes from 0 to 1, got { self.shutter }'
            raise ValueError(msg)

        for end, hold in (
                ('first', self.hold_start), ('last', self.hold_end),
        ):
            # Neither is what is no number, which an order never holds for
            if not hold >= 0.0:
                msg = (
                    f'The { end } image is held 0 seconds or more, '
                    f'got { hold }'
                )
                raise ValueError(msg)

    @classmethod
    def from_options(
            cls,
            options: MotionOptions | AnimationOptions | ModelOptions
            | SoundOptions,
    ) -> Self:
        """
        Describe the pace a set of options asks for.

        Args:
            options: The options, by name. The ones about the picture
                belong to ``Presentation`` and are left to it.

        Returns:
            The playback, the defaults answering for what is not said.

        Raises:
            ValueError: When the animation is to play a number of times
                no file can say.

        """
        playback = cls(
            **land_options(options, {field.name for field in fields(cls)}),
        )

        if not 0 <= playback.loop <= LOOP_LIMIT:
            msg = (
                f'An animation plays 0 to { LOOP_LIMIT } times, '
                f'got { playback.loop }'
            )
            raise ValueError(msg)

        return playback

    def durations(self, frames: int) -> list[float]:
        """
        Tell how long every frame of an animation is shown.

        Every frame lasts what the frame rate says, save the first and
        the last one, which are held long enough to be read. A hold
        shorter than a frame falls back to the plain pace, so a null one
        simply plays the animation through.

        A single frame is both the first and the last, and takes
        ``hold_end``: an animation of no move at all is a state reached
        rather than a state departed from.

        Args:
            frames: How many frames the animation is made of.

        Returns:
            The time each frame is shown for, in seconds, in order.

        """
        step = 1.0 / self.frame_rate
        schedule = [step] * frames

        if not schedule:
            return schedule

        schedule[0] = max(step, self.hold_start)
        schedule[-1] = max(step, self.hold_end)

        return schedule


# The picture the library draws when it is asked for nothing in
# particular, and the pace it plays an animation at.
DEFAULT_PRESENTATION = Presentation()
DEFAULT_PLAYBACK = Playback()

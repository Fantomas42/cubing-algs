"""
An animation, as a camera sees it: which images, made of which moments.

An ``Animation`` knows what turns and when. Here is what is around it:
how fast its time goes, how long the shutter stays open for an image,
and where the camera is meanwhile. What comes out is a series of frames,
each made of the moments the shutter was open at - a single one when it
is not used, or when nothing moved.

The same ``Operator`` films an animation written to a file, through
``Film``, and the one playing in a window. ``timetable()`` tells when
every move is played, for whoever needs the dates and no image.

Pure Python: nothing here needs a GPU.
"""
import math
from collections.abc import Iterable
from collections.abc import Iterator
from dataclasses import dataclass
from dataclasses import replace
from itertools import groupby
from typing import TYPE_CHECKING
from typing import NamedTuple

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.animation import Cue
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import SHUTTER_STEP
from cubing_algs.display.gl.constants import SHUTTER_STEPS
from cubing_algs.display.gl.director import ANTICIPATION
from cubing_algs.display.gl.director import FOLLOWING
from cubing_algs.display.gl.director import View
from cubing_algs.display.gl.director import aimed
from cubing_algs.display.gl.director import follow
from cubing_algs.display.gl.director import steer
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.options import DIRECTOR
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.algorithm import Algorithm
    from cubing_algs.vcube import VCube


class Moment(NamedTuple):
    """A cube at some moment, and where it is looked at from by then."""

    scene: Scene
    camera: OrbitCamera

    def shows(self, other: 'Moment') -> bool:
        """
        Tell whether nothing moved from one moment to another.

        Args:
            other: The other moment.

        Returns:
            True when the pieces and the camera are where they were. What
            lives in a material may have changed.

        """
        return (
            self.scene.instances is other.scene.instances
            and self.camera == other.camera
        )


# The moments an image is made of, the last one being the moment it is of.
type Frame = tuple[Moment, ...]


@dataclass(frozen=True, slots=True)
class Operator:
    """
    Whoever runs the camera: its clock, its shutter and where it stands.

    ``home`` is where a director brings the camera back to, nobody moving
    it when there is none. An image is made of ``limit`` moments at the
    most, and the shutter stays open for ``longest`` seconds at the most:
    a window which hung for a second does not smear a second of moves
    over one image.
    """

    playback: Playback = DEFAULT_PLAYBACK
    home: View | None = None
    orientation: Quat = IDENTITY
    limit: int = SHUTTER_STEPS
    longest: float = math.inf

    def aim(self, animation: Animation) -> View | None:
        """
        Tell where the camera goes.

        A move is anticipated by the same time however slow it is played,
        the time a camera takes to get there being its own.

        Args:
            animation: What is being filmed.

        Returns:
            The view it goes to, or nothing when nobody moves it.

        """
        if self.home is None:
            return None

        return aimed(
            animation, self.home,
            lead=ANTICIPATION * self.playback.speed,
            orientation=self.orientation,
        )

    def follows(
            self,
            animation: Animation,
            camera: OrbitCamera,
            delta: float,
    ) -> Moment:
        """
        Let some time pass, over the cube and over the camera.

        Args:
            animation: What is being filmed, moved forward.
            camera: What it is filmed with, moved when it is directed.
            delta: Seconds gone by for whoever watches.

        Returns:
            The moment it leads to.

        """
        scene = animation.advance(delta * self.playback.speed)
        aim = self.aim(animation)

        if aim is None:
            return Moment(scene, camera)

        steer(camera, follow(View(camera.yaw, camera.pitch), aim, delta))

        return Moment(scene, replace(camera))

    def steps(
            self,
            animation: Animation,
            camera: OrbitCamera,
            exposure: float,
    ) -> int:
        """
        Tell how many moments make an image, by how fast things move.

        Args:
            animation: What is being filmed, when the shutter opens.
            camera: What it is filmed with.
            exposure: How long the shutter stays open, in seconds.

        Returns:
            Enough of them for each to be close to the next one, one when
            nothing moves.

        """
        speed = animation.swiftness() * self.playback.speed
        aim = self.aim(animation)

        if aim is not None:
            speed += FOLLOWING * math.dist(aim, (camera.yaw, camera.pitch))

        return max(
            min(math.ceil(speed * exposure / SHUTTER_STEP), self.limit), 1,
        )

    def shoot(
            self,
            animation: Animation,
            camera: OrbitCamera,
            delta: float,
    ) -> Frame:
        """
        Let some time pass, and take the image it leads to.

        The shutter closes at the end of that time: what comes next is
        not known yet in a window.

        Args:
            animation: What is being filmed, moved forward.
            camera: What it is filmed with, moved when it is directed.
            delta: Seconds gone by since the last image.

        Returns:
            The moments the image is made of. A single one when nothing
            moved while the shutter was open.

        """
        exposure = self.playback.shutter * min(delta, self.longest)

        if exposure <= 0.0:
            return (self.follows(animation, camera, delta),)

        last = self.follows(animation, camera, delta - exposure)
        steps = self.steps(animation, camera, exposure)
        frame = tuple([
            self.follows(animation, camera, exposure / steps)
            for _ in range(steps)
        ])

        if steps == 1 or all(moment.shows(last) for moment in frame):
            return frame[-1:]

        return frame


@dataclass(frozen=True, slots=True)
class Film:
    """
    Every frame of an animation, played again whenever they are read.

    Nothing of it is kept from a reading to the next: a file takes two of
    them, and an animation of a minute is made of more moments than one
    would hold.
    """

    cube: 'VCube'
    moves: 'Algorithm'
    presentation: Presentation = DEFAULT_PRESENTATION
    playback: Playback = DEFAULT_PLAYBACK
    scale: float = 0.0

    @classmethod
    def of(
            cls,
            cube: 'VCube',
            moves: Iterable[Move | str] | Move | str,
            presentation: Presentation = DEFAULT_PRESENTATION,
            playback: Playback = DEFAULT_PLAYBACK,
    ) -> 'Film':
        """
        Make the film of an algorithm played on a cube.

        Args:
            cube: The cube to play it on, left untouched.
            moves: The algorithm.
            presentation: How each image is made.
            playback: How the animation runs.

        Returns:
            The film, nothing of which is played yet.

        """
        return cls(cube, parse_moves(moves), presentation, playback)

    def animation(self) -> Animation:
        """
        Set the algorithm up, played from its very start.

        Under a director, the first move waits for the camera to have
        left for it, as for any other move.

        Returns:
            The animation, on a cube of its own.

        """
        playback = self.playback
        animation = Animation(
            self.cube, '', self.presentation,
            duration=playback.duration, feel=playback.feel,
        )
        animation.level(self.scale)
        animation.extend(self.moves, at=(
            ANTICIPATION * playback.speed
            if playback.camera == DIRECTOR else None
        ))
        animation.load()

        return animation

    def __iter__(self) -> Iterator[Frame]:
        """
        Play the animation, one frame after the other.

        The first frame is the cube before anything happens and the last
        one the cube at rest, the camera back where it was put. A frame
        in which nothing changed is the very same object as the one
        before, for it to be drawn once.

        Yields:
            The moments of each frame.

        Raises:
            ValueError: When the frame rate is not strictly positive.

        """
        playback = self.playback

        if not playback.frame_rate > 0:
            msg = f'A frame rate must be positive, got { playback.frame_rate }'
            raise ValueError(msg)

        animation = self.animation()
        camera = self.presentation.camera(animation.geometry.radius)
        home = View(camera.yaw, camera.pitch)
        operator = Operator(
            playback, home if playback.camera == DIRECTOR else None,
            self.presentation.orientation,
        )
        step = 1.0 / playback.frame_rate
        frame: Frame = (Moment(animation.scene, replace(camera)),)

        yield frame

        while not animation.finished or (camera.yaw, camera.pitch) != home:
            taken = operator.shoot(animation, camera, step)

            if (
                    len(taken) == len(frame) == 1
                    and taken[0].scene is frame[0].scene
                    and taken[0].camera == frame[0].camera
            ):
                taken = frame

            frame = taken

            yield frame

    def runs(self) -> list[int]:
        """
        Count the images there are, nothing being drawn.

        Playing it all is also what refuses, before anything is drawn, a
        move the cube cannot take.

        Returns:
            How many frames in a row each image is shown for.

        """
        # The previous frame is alive when the next one is made: two of
        # them never share an identity by accident
        return [len(list(run)) for _, run in groupby(self, key=id)]


def timetable(
        moves: Iterable[Move | str] | Move | str,
        size: int = 3,
        playback: Playback = DEFAULT_PLAYBACK,
) -> tuple[Cue, ...]:
    """
    Tell when every move of an algorithm is played, and for how long.

    The very dates of the animation and of the window playing the same
    algorithm at the same pace: timestamps, pauses, half turns and speed
    included. No image is made and no GPU is needed.

    Args:
        moves: The algorithm.
        size: Size of the cube it is played on.
        playback: How it is played, of which the duration of a move, the
            speed and the camera are read: a director leaves for the
            first move before it starts.

    Returns:
        A cue per move and per pause, in seconds, 0 being when the cube
        starts being played on: ``hold_start`` comes before.

    """
    # ruff: ignore[import-outside-top-level]
    from cubing_algs.vcube import VCube

    film = Film.of(VCube(size=size), moves, playback=playback)

    return tuple(
        cue._replace(
            start=cue.start / playback.speed,
            duration=cue.duration / playback.speed,
        )
        for cue in film.animation().cues()
    )

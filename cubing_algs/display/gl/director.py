"""
Where a camera goes to see every move played.

A camera left where it is misses a part of what is played: an ``L``, a
``B`` or a ``D`` turns on the other side of the cube. The one of a
director goes where the next move is best seen, a little before it
starts, and comes back where it was put when nothing turns.

A rule and not a scenario: where the camera is only depends on where it
was, on what is about to be played and on the time gone by. It goes
around the cube without coming closer, so a cube framed whole stays so.

Pure Python, no external dependency.
"""
import math
from typing import NamedTuple

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.camera import parse_rotation
from cubing_algs.display.gl.constants import PITCH_LIMIT
from cubing_algs.display.gl.constants import clamp
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3

# How long before a move starts the camera leaves for it, in seconds.
ANTICIPATION = 0.45

# How fast the camera gets there, per second: the share of the way left
# is divided by e every 0.3 second.
FOLLOWING = 3.4

# How close the camera is to where it goes when it is there, in radians:
# an approach never quite lands.
ARRIVED = math.radians(0.05)


class View(NamedTuple):
    """Where a cube is looked at from, in radians, as a camera counts."""

    yaw: float
    pitch: float

    @classmethod
    def of(cls, rotation: str) -> 'View':
        """
        Read the view a rotation string asks for.

        Args:
            rotation: The string, empty for the default one.

        Returns:
            The view, without the roll, which no director changes.

        """
        yaw, pitch, _ = parse_rotation(rotation)

        return cls(yaw, pitch)

    def held(self, orientation: Quat, home: 'View') -> 'View':
        """
        Follow a view taken on a cube which is held some other way.

        Args:
            orientation: How the whole cube is held.
            home: The view the camera comes back to, the way round to it
                being the shortest.

        Returns:
            The view showing the same side of the cube.

        """
        looked = orientation.rotate(Vec3(
            math.cos(self.pitch) * math.sin(self.yaw),
            math.sin(self.pitch),
            math.cos(self.pitch) * math.cos(self.yaw),
        ))
        yaw = math.atan2(looked.x, looked.z)

        return View(
            home.yaw + math.remainder(yaw - home.yaw, math.tau),
            clamp(
                math.asin(clamp(looked.y, -1.0, 1.0)),
                -PITCH_LIMIT, PITCH_LIMIT,
            ),
        )


# Where each move is seen best, yaw and pitch in degrees. A slice is seen
# on the two sides it crosses; a rotation, which turns everything, from
# where the camera was put.
AIMS: dict[str, View] = {
    face: View(math.radians(yaw), math.radians(pitch))
    for face, (yaw, pitch) in {
        'R': (50, 26), 'U': (40, 48), 'F': (22, 28),
        'L': (-48, 26), 'D': (38, -30), 'B': (140, 30),
        'M': (22, 42), 'E': (42, 14), 'S': (66, 38),
    }.items()
}


def aimed(
        animation: Animation,
        home: View,
        *,
        lead: float = ANTICIPATION,
        orientation: Quat = IDENTITY,
) -> View:
    """
    Tell where the camera of an animation should be going.

    Args:
        animation: The animation, whose next moves are read.
        home: The view the camera was put at.
        lead: How far ahead to look, on the clock of the animation.
        orientation: How the whole cube is held.

    Returns:
        The view of the last move to start by then, or the one it was
        put at when nothing turns until then.

    """
    horizon = animation.clock + lead
    aim = home

    for cue in animation.cues():
        if cue.start > horizon:
            break

        if cue.turn is not None:
            aim = AIMS.get(cue.move.base_move, home)

    if orientation == IDENTITY or aim is home:
        return aim

    return aim.held(orientation, home)


def follow(view: View, aim: View, delta: float) -> View:
    """
    Move a view towards another one.

    An exponential approach: the same second carries the same share of
    the way, in one step or in sixty.

    Args:
        view: Where the camera is.
        aim: Where it goes.
        delta: Seconds gone by.

    Returns:
        Where the camera is by then, exactly there once it is close.

    """
    left = math.exp(-FOLLOWING * delta)

    return View(*(
        end if abs(end - start) < ARRIVED else end + (start - end) * left
        for start, end in zip(view, aim, strict=True)
    ))


def steer(camera: OrbitCamera, view: View) -> None:
    """
    Put a camera at a view, no closer and no further.

    Args:
        camera: The camera, moved in place.
        view: Where it is to look from.

    """
    camera.yaw, camera.pitch = view

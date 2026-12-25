"""
The curves a layer turns along.

Each one says how far a turn has gone, from 0 to 1, once a share of its
time has gone by. All of them leave from 0 and end on 1 exactly, which
is where the move lands: whatever happens in between, nothing jumps. One
may go past its end and come back to it, as a layer held by magnets does.

Pure Python, no external dependency, and nothing of the GPU backend.
"""
import math
from collections.abc import Callable
from functools import lru_cache
from itertools import pairwise

type Curve = Callable[[float], float]

# Coefficients of the smoothstep easing a turn in and out.
EASE_SLOPE = 3.0
EASE_CURVE = 2.0

# When a layer held by magnets is caught by the next ones, when it starts
# ringing against them, how far past them it goes, and how fast that dies
# out.
MAGNET_CAUGHT = 0.72
MAGNET_RINGS = 0.60
MAGNET_SWING = 0.035
MAGNET_FADE = 1.2

# How fast a spring calms down, and how fast it swings, in radians, over
# the time of a turn.
SPRING_DAMPING = 6.5
SPRING_SWING = 13.0

# How much faster than its time a robot turns: it waits for the rest.
ROBOT_HASTE = 2.2

# How many steps the steepest part of a curve is looked for in.
PACE_STEPS = 200


def held(progress: float) -> float:
    """
    Hold a share of time between the two ends of a turn.

    Args:
        progress: The share of its time a turn has taken.

    Returns:
        The same share, from 0 to 1.

    """
    return min(1.0, max(0.0, progress))


def ease(progress: float) -> float:
    """
    Soften both ends of a turn.

    A smoothstep: a layer leaves and reaches its resting place with a
    null speed, which is what a hand does and a linear ramp does not.

    Args:
        progress: How far the turn has gone, from 0 to 1.

    Returns:
        The eased progress, from 0 to 1.

    """
    clamped = held(progress)

    return clamped * clamped * (EASE_SLOPE - EASE_CURVE * clamped)


def magnetic(progress: float) -> float:
    """
    Leave the magnets slowly, snap onto the next ones, and ring once.

    Args:
        progress: The share of its time the turn has taken.

    Returns:
        How far it has gone, a little past 1 while it rings.

    """
    clamped = held(progress)
    share = min(clamped / MAGNET_CAUGHT, 1.0)
    pulled = share * share * share * (share * (6.0 * share - 15.0) + 10.0)

    if clamped < MAGNET_RINGS:
        return pulled

    ringing = held((clamped - MAGNET_RINGS) / (1.0 - MAGNET_RINGS))

    return pulled + (
        MAGNET_SWING
        * math.sin(2.0 * math.pi * ringing)
        * math.pow(1.0 - ringing, MAGNET_FADE)
    )


def spring(progress: float) -> float:
    """
    Start at once, go well past the end, and swing back onto it.

    Args:
        progress: The share of its time the turn has taken.

    Returns:
        How far it has gone, up to a sixth past 1.

    """
    clamped = held(progress)

    return 1.0 - (
        math.exp(-SPRING_DAMPING * clamped)
        * math.cos(SPRING_SWING * clamped)
        * (1.0 - clamped)
    )


def robot(progress: float) -> float:
    """
    Turn at an even pace, stop dead, and wait for the next move.

    Args:
        progress: The share of its time the turn has taken.

    Returns:
        How far it has gone, from 0 to 1.

    """
    return min(1.0, held(progress) * ROBOT_HASTE)


@lru_cache
def steepest(curve: Curve) -> float:
    """
    Tell how fast a turn goes at its fastest, along a curve.

    Args:
        curve: What the turn follows.

    Returns:
        Its highest speed, one being the speed of an even turn.

    """
    reached = [curve(step / PACE_STEPS) for step in range(PACE_STEPS + 1)]

    return PACE_STEPS * max(
        abs(after - before)
        for before, after in pairwise(reached)
    )

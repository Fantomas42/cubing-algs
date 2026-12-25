"""
What the form of a cube does to where its pieces stand.

The vertex shader is what bends a cube, in ``glsl/shape.glsl``. The same
two functions are written here for what has to be known of a cube before
it is drawn: the sphere it fits in, which the camera frames, and its
lowest point, which its ground touches.

Pure Python, no external dependency.
"""
import math
from functools import lru_cache
from itertools import product

from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.options import Shape

# How far below its radius the ball of a pillow starts pressing on the
# cube. The faces, which stand at one, are domed from there on, and no
# piece is flattened altogether, the corners of a big cube being beyond
# the ball. Nil, a pillow would be a cube with its corners sawn off.
PILLOW_SOFTNESS = 0.17

# How many places the outline of a cube is told from along an edge, and
# how many of them are kept: a cube opening up has a new one per frame.
OUTLINE_STEPS = 6
OUTLINES = 64


def pillow_bounds(shape: Shape) -> tuple[float, float]:
    """
    Tell between which distances the corners of a cube are pressed.

    Args:
        shape: The form of the cube.

    Returns:
        The distance to the center it starts at, and the one nothing
        goes beyond, both null for a cube no ball presses on.

    """
    if not shape.pillow:
        return (0.0, 0.0)

    return (shape.pillow - PILLOW_SOFTNESS, shape.pillow)


def pressed_length(length: float, shape: Shape) -> float:
    """
    Tell how far from the center a point is left by a pillow.

    Args:
        length: How far it was.
        shape: The form of the cube.

    Returns:
        Its distance to the center, always further for a further point.

    """
    start, end = pillow_bounds(shape)

    if not end or length <= start:
        return length

    return end - (end - start) * math.exp((start - length) / (end - start))


def pressed(point: Vec3, shape: Shape) -> Vec3:
    """
    Press a point of the cube at rest into its pillow.

    Args:
        point: The point.
        shape: The form of the cube.

    Returns:
        Where it is left.

    """
    length = point.length()
    reached = pressed_length(length, shape)

    return point if reached == length else point.scaled(reached / length)


def twisted(point: Vec3, shape: Shape) -> Vec3:
    """
    Twist a point of the cube, its layers turned, around its axis.

    Args:
        point: The point.
        shape: The form of the cube.

    Returns:
        Where it is left.

    """
    cosine = math.cos(shape.twist * point.y)
    sine = math.sin(shape.twist * point.y)

    return Vec3(
        cosine * point.x - sine * point.z,
        point.y,
        sine * point.x + cosine * point.z,
    )


@lru_cache(maxsize=OUTLINES)
def outline(
        shape: Shape,
        flat: float,
        rounding: float,
        gone: float = 0.0,
) -> tuple[Vec3, ...]:
    """
    Walk the surface of a cube, its layers at rest.

    Args:
        shape: The form of the cube.
        flat: Half the side of the cube, short of its rounded edges.
        rounding: The radius of its edges.
        gone: How far the outer layers have flown, for an open cube.

    Returns:
        Points of it, close enough to one another to tell how far it goes
        in any direction. The pieces of an open cube are told as if the
        room between them were filled.

    """
    points = []

    for place in product(range(OUTLINE_STEPS + 1), repeat=3):
        rest = Vec3(*(2 * index / OUTLINE_STEPS - 1 for index in place))
        outer = Vec3(*(
            float((index == OUTLINE_STEPS) - (index == 0)) for index in place
        ))

        if not outer.length():
            continue

        points.append(twisted(
            pressed(
                rest.scaled(flat) + outer.normalized().scaled(rounding), shape,
            ) + rest.scaled(gone),
            shape,
        ))

    return tuple(points)

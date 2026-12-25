"""
Where the ground of a cube is, and how its shadow falls on it.

A ground is no object of the scene: it is computed from where a ray of
the camera meets it, once the cube is drawn, and laid under it. What is
settled here is its height, and the two other places a cube is drawn
from for its sake: the light, which draws the shadow on the ground, and
the reflection of the camera under it.

The ground stays put when a layer turns, whose corners then hang below
it: a floor going up and down at every move would read as a cube
hopping. It follows the cube when the whole of it is held or opened.

Pure Python, no external dependency.
"""
import math
from dataclasses import dataclass
from dataclasses import replace
from functools import lru_cache
from typing import Self

from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.geometry import CUBE_EXTENT
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_color
from cubing_algs.display.gl.shapes import outline
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Mat4
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.look import Look
from cubing_algs.display.options import Material
from cubing_algs.display.options import Scenery

# The lowest a light is taken to be: one closer to the horizon would cast
# a shadow without end, and one under the ground none at all.
LOWEST_LIGHT = 0.3

# Room left around the shadow for its edge to be blurred in, in world
# units.
SHADOW_MARGIN = 0.5

# How many looks are kept dimmed by what they light. A picture asks for
# one, on every frame.
DIMMED_LOOKS = 16

# Where the light of a screen stops being proportional to its color.
LINEAR_THRESHOLD = 0.04045


def ground_color(scenery: Scenery) -> Color:
    """
    Read the light the ground of a scenery stands for.

    Args:
        scenery: What the cube stands on.

    Returns:
        The three channels of its color, in linear light, black when it
        has none.

    """
    if not scenery.ground:
        return (0.0, 0.0, 0.0)

    red, green, blue = (
        channel / 12.92
        if channel <= LINEAR_THRESHOLD
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in build_color(scenery.ground)
    )

    return (red, green, blue)


@lru_cache(maxsize=DIMMED_LOOKS)
def dimmed_look(look: Look, material: Material, scenery: Scenery) -> Look:
    """
    Tell the light truly falling on a cube.

    Args:
        look: The light asked for.
        material: What the pieces are made of.
        scenery: What the cube stands on.

    Returns:
        The look, dimmed as the two of them ask for. The very same object
        every time, a renderer telling looks apart by identity.

    """
    share = material.lit * scenery.key

    return replace(look, exposure=look.exposure * share)


def view_rays(camera: OrbitCamera) -> tuple[float, ...]:
    """
    Tell which way the camera looks through every point of a picture.

    Args:
        camera: The camera.

    Returns:
        A 3x3 matrix, column after column, giving the direction seen at
        a point whose coordinates run from -1 to 1, followed by one.

    """
    right, upward, back, _ = camera.view().rows()
    high = math.tan(camera.fov / 2)
    wide = high * camera.aspect

    return (
        *(axis * wide for axis in right[:3]),
        *(axis * high for axis in upward[:3]),
        *(-axis for axis in back[:3]),
    )


@dataclass(frozen=True, slots=True)
class Ground:
    """
    The ground of one picture, and the shadow falling on it.

    ``height`` is where it is and ``spread`` how far open the cube over
    it stands, one being closed. ``shadow`` draws the world on the ground
    along the light, from -1 to 1 over ``extent`` units on both sides of
    the center, its depth running over ``reach`` units of the way.
    """

    height: float
    spread: float
    shadow: Mat4
    reach: float
    extent: float

    @classmethod
    def under(
            cls,
            scene: Scene,
            look: Look,
            orientation: Quat = IDENTITY,
    ) -> Self:
        """
        Lay a ground under a cube.

        Args:
            scene: The cube.
            look: The light casting its shadow.
            orientation: How the whole cube is held.

        Returns:
            The ground touching the lowest point of the cube, its layers
            at rest, whatever its form.

        """
        geometry = scene.geometry
        apart = scene.apart if scene.instances else 0.0
        upward = Vec3(*orientation.to_matrix().rows()[1][:3])

        middle = CUBE_EXTENT - CUBE_EXTENT / geometry.size
        flat = middle + geometry.half - geometry.rounding

        if geometry.shape.deformed:
            height = min(
                upward.dot(point) for point in outline(
                    geometry.shape, flat, geometry.rounding, middle * apart,
                )
            )
        else:
            # The lowest point of a rounded box, however it is held
            lean = sum(map(abs, upward))
            height = -(flat + middle * apart) * lean - geometry.rounding

        light = Vec3(*look.light_direction).normalized()
        rise = max(light.y, LOWEST_LIGHT)
        aside = Vec3(light.x / rise, 0.0, light.z / rise)
        radius = geometry.radius_at(apart)
        extent = radius * math.hypot(1.0, aside.length()) + SHADOW_MARGIN
        reach = (radius - height) / rise
        depth = 2.0 / (rise * reach)

        return cls(
            height=height,
            spread=1.0 + apart,
            shadow=Mat4.from_rows((
                (1.0 / extent, -aside.x / extent, 0.0, 0.0),
                (0.0, -aside.z / extent, 1.0 / extent, 0.0),
                (0.0, depth, 0.0, -depth * height - 1.0),
                (0.0, 0.0, 0.0, 1.0),
            )),
            reach=reach,
            extent=extent,
        )

    def reflection(self) -> Mat4:
        """
        Build the matrix taking the world to its reflection.

        Returns:
            The matrix turning what is over the ground upside down.

        """
        return Mat4.from_rows((
            (1.0, 0.0, 0.0, 0.0),
            (0.0, -1.0, 0.0, 2.0 * self.height),
            (0.0, 0.0, 1.0, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ))

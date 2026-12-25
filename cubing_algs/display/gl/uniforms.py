"""
What the programs are given: where a cube is seen from, its light, its
material and the scene itself, under the names the shaders read.

Every value is worked out here and handed over by whoever draws. A
program is given the ones it has a use for, so that adding a term to a
``Look`` or to a ``Material`` takes nothing but a shader reading it.

Nothing here draws, nor imports moderngl.
"""
import math
from dataclasses import dataclass
from dataclasses import fields
from typing import TYPE_CHECKING
from typing import Self
from typing import cast

from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import STUDIO_LOOK
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.shapes import pillow_bounds
from cubing_algs.display.gl.trails import WAVES
from cubing_algs.display.gl.trails import Trails
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.options import PATTERNS
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Material

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Mapping

    import moderngl

# Terms of a look which are no uniform of a shader: what is built from
# them, or nothing at all.
UNLIT = frozenset({'shading', 'light_direction', 'samples'})

# The side of the picture a thread of a ribbon is a pixel wide in, give or
# take how close it is. It is the same share of any other.
TRAIL_SIDE = 480

# The same for a material.
UNPAINTED = frozenset({'name', 'pattern', 'body', 'halo', 'lit', 'shadow'})


def uniform(program: 'moderngl.Program', name: str) -> 'moderngl.Uniform':
    """
    Fetch a uniform of a program by name.

    Args:
        program: The program holding the uniform.
        name: Name of the uniform, as the shader declares it.

    Returns:
        The uniform, ready to be written to.

    """
    return cast('moderngl.Uniform', program[name])


def write_uniforms(
        program: 'moderngl.Program',
        values: 'Mapping[str, object]',
) -> None:
    """
    Hand values over to a program, the ones it has no use for left out.

    Args:
        program: The program to write to.
        values: The values, by the name a shader declares each under.

    """
    for name, value in values.items():
        # Asking whether a program has a name goes through all of them
        if (held := program.get(name, None)) is not None:
            cast('moderngl.Uniform', held).value = value


def is_light(look: Look, material: Material) -> bool:
    """
    Tell whether a cube is drawn as light rather than as colors.

    Args:
        look: How the light falls on the cube.
        material: What its pieces are made of. The ones seen through are
            always light, whose sum is worked out before it is mapped.

    Returns:
        True when what is drawn is still to be mapped to a screen.

    """
    return look.is_studio or look.is_flat or material.body != SOLID


def look_uniforms(look: Look) -> dict[str, object]:
    """
    Read what the shaders are given of a look.

    Every term under its own name, plus whether it is painted in flat
    tones, and the two built from the direction of the light: its unit
    vector, and how far the studio has turned around the cube to follow
    it.

    Args:
        look: How the light falls on the cube.

    Returns:
        The value of every uniform.

    """
    light = Vec3(*look.light_direction).normalized()
    home = STUDIO_LOOK.light_direction
    turn = math.atan2(light.x, light.z) - math.atan2(home[0], home[2])

    return {
        term.name: getattr(look, term.name)
        for term in fields(look)
        if term.name not in UNLIT
    } | {
        'flattened': look.is_flat,
        'light_direction': tuple(light),
        'studio_turn': (math.cos(turn), math.sin(turn)),
    }


def material_uniforms(material: Material) -> dict[str, object]:
    """
    Read what the shaders are given of a material.

    Args:
        material: What the pieces are made of.

    Returns:
        The value of every uniform.

    """
    return {
        f'material_{ term.name }': getattr(material, term.name)
        for term in fields(material)
        if term.name not in UNPAINTED
    } | {'material_pattern': PATTERNS.index(material.pattern)}


def shape_uniforms(geometry: CubeGeometry) -> dict[str, object]:
    """
    Read what the shaders are given of the form of a cube.

    Args:
        geometry: The pieces of the cube.

    Returns:
        The value of every uniform.

    """
    shape = geometry.shape

    return {
        'grid_size': float(geometry.size),
        'shaped': shape.deformed,
        'shape_twist': shape.twist,
        'shape_pillow': pillow_bounds(shape),
        'round_pieces': geometry.is_round,
        'piece_scale': geometry.scale,
        'wall_extent': tuple(geometry.extent),
        'wall_apart': shape.spread,
    }


def trail_uniforms(
        scene: Scene,
        trails: Trails,
        size: tuple[int, int],
) -> dict[str, object]:
    """
    Read what the shaders are given of the ribbons around a cube.

    Args:
        scene: The cube.
        trails: The ribbons.
        size: Width and height of the picture, in pixels.

    Returns:
        The value of every uniform.

    """
    course = trails.course

    return {
        'draw_size': size,
        'trail_apart': scene.apart if scene.instances else 0.0,
        'trail_inset': (course.inset, course.step),
        'trail_swell': (course.base, course.sine, course.cosine),
        'trail_waves': (WAVES, trails.strength),
        'trail_width': min(size) / TRAIL_SIDE,
    }


def scene_uniforms(scene: Scene) -> dict[str, object]:
    """
    Read what the shaders are given of a scene, beside its instances.

    Args:
        scene: The cube to draw.

    Returns:
        The value of every uniform.

    """
    geometry = scene.geometry
    turning = scene.turning
    angle = turning.angle if turning else 0.0

    return shape_uniforms(geometry) | {
        'plastic_color': scene.plastic,
        'scene_time': scene.time,
        'cubie_half': geometry.half,
        'cubie_rounding': geometry.rounding,
        'core_radius': geometry.core,
        'core_apart': scene.apart,
        'turning_axis': turning.axis if turning else -1,
        'turning_layers': (turning.low, turning.high) if turning else (0, 0),
        'turning_spin': (math.cos(angle), math.sin(angle)),
        'pierced': len(scene.instances) != len(geometry.cubies),
    }


@dataclass(frozen=True, slots=True)
class Framing:
    """
    Where the cube is looked at from, packed once for every program.

    The cube, its core and its axes are three programs drawing the same
    picture: they read the very same camera and the very same hold of
    the cube, and building those two matrices in pure Python is the
    heaviest thing a frame of a still cube does - fourteen microseconds,
    where the whole draw call is twenty. Each program used to build them
    for itself.
    """

    view_projection: bytes
    world: bytes
    position: Vec3

    @classmethod
    def of(cls, camera: OrbitCamera, orientation: Quat = IDENTITY) -> Self:
        """
        Read the framing of one frame.

        Args:
            camera: The camera looking at the cube.
            orientation: How the whole cube is held.

        Returns:
            The matrices every program of that frame is given.

        """
        return cls(
            view_projection=camera.view_projection().pack(),
            world=orientation.to_matrix().pack(),
            position=camera.position,
        )

    def write(self, program: 'moderngl.Program') -> None:
        """
        Hand the framing over to a program.

        Args:
            program: The program to write to.

        """
        uniform(program, 'view_projection').write(self.view_projection)
        uniform(program, 'world').write(self.world)

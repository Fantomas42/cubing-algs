"""
What a piece is made of, told in the terms of the files holding 3D objects.

A shader of the library computes a material its own way. A file only knows
the ones every viewer has: a color, how rough and how metallic it is, the
light it gives, and what is seen through it. A ``Paint`` is that, worked
out once from a ``Material`` for every format.

Pure Python, no external dependency.
"""
from dataclasses import dataclass
from dataclasses import replace

from cubing_algs.display.gl.constants import CORE_COLOR
from cubing_algs.display.gl.overlay import to_light
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.options import GLASS
from cubing_algs.display.options import LIGHT
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Material

# The plastic and the ball core, as the shaders have them.
PLASTIC_ROUGHNESS = 0.45
PLASTIC_COAT = 0.60
CORE_ROUGHNESS = 0.15

# How much of its color a material the light wanders in gives back, where
# no viewer lets it wander.
WANDERING = 0.22

# A piece of glass: what it lets through, on its colored sides and on the
# others, the color of the bare one, and how it bends the light.
THROUGH = 0.70
BARE_THROUGH = 0.90
BARE_GLASS: Color = (0.86, 0.93, 0.95)
GLASS_INDEX = 1.42

# A piece made of light: how opaque its sides and its edges are, how
# bright, and the color of the sides buried in the cube.
SIDE_SMOKE = 0.14
EDGE_SMOKE = 0.62
SIDE_SHINE = 0.95
EDGE_SHINE = 1.15
PALE: Color = (0.10, 0.22, 0.34)
CORE_SMOKE = 0.45
CORE_SHINE = 0.9


@dataclass(frozen=True, slots=True)
class Paint:
    """
    A material, as a file tells it.

    Colors are linear light. ``gloss`` is the share of what a plastic
    reflects that this one does, ``glow`` the light it gives by itself,
    which may be more than white. ``opacity`` is how much it hides, and
    ``through`` the share of the light which is bent through it. ``lit``
    tells that light falls on it, and ``baked`` that its color and its
    glow are in the textures of the object.
    """

    color: Color
    roughness: float = 1.0
    metalness: float = 0.0
    gloss: float = 1.0
    glow: Color = (0.0, 0.0, 0.0)
    opacity: float = 1.0
    through: float = 0.0
    lit: bool = True
    baked: bool = False

    @property
    def sheer(self) -> bool:
        """
        Tell whether both faces of what it covers are seen.

        Returns:
            True for what is seen through.

        """
        return self.opacity < 1.0 or self.through > 0.0


def lightened(color: Color, share: float) -> Color:
    """
    Multiply a color.

    Args:
        color: The color.
        share: What by.

    Returns:
        The color, no channel going past one.

    """
    red, green, blue = (min(channel * share, 1.0) for channel in color)

    return (red, green, blue)


def shining(color: Color, share: float) -> Color:
    """
    Make a light of a color.

    Args:
        color: The color.
        share: How strong the light is.

    Returns:
        The light, which may be more than white.

    """
    red, green, blue = (channel * share for channel in color)

    return (red, green, blue)


def linear(color: Color) -> Color:
    """
    Turn a color of a screen into light.

    Args:
        color: The color.

    Returns:
        The light it stands for.

    """
    red, green, blue = map(to_light, color)

    return (red, green, blue)


def is_baked(material: Material) -> bool:
    """
    Tell whether something is drawn in a material.

    Args:
        material: The material.

    Returns:
        True when its colors are in textures. A lit tube has nothing drawn
        in it, and what is seen through no file can draw in.

    """
    return material.body == SOLID and material.pattern not in {'', 'neon'}


def dyed(material: Material, color: Color) -> Color:
    """
    Mix the color of a side with the tint of its material.

    Args:
        material: What the piece is made of.
        color: The color of the side, as a screen shows it.

    Returns:
        The color they make, in light.

    """
    red, green, blue = (
        channel + (tint - channel) * material.tinted
        for channel, tint in zip(linear(color), material.tint, strict=True)
    )

    return (red, green, blue)


def glass_dye(color: Color) -> Color:
    """
    Tell what a colored glass does to the light going through.

    Args:
        color: The color of its side, in light.

    Returns:
        The share of each channel it lets through.

    """
    red, green, blue = (
        min((channel + 0.02) ** 0.6, 1.0) for channel in color
    )

    return (red, green, blue)


def light_paint(color: Color, *, edge: bool) -> Paint:
    """
    Make a side of a piece made of light.

    Args:
        color: Its color, in light.
        edge: Whether it is along an edge.

    Returns:
        A paint no light falls on.

    """
    return Paint(
        lightened(color, EDGE_SHINE if edge else SIDE_SHINE),
        opacity=EDGE_SMOKE if edge else SIDE_SMOKE, lit=False,
    )


def side_paint(material: Material, color: Color, *, edge: bool) -> Paint:
    """
    Paint a colored side of a piece.

    Args:
        material: What the piece is made of.
        color: The color of the side, as a screen shows it.
        edge: Whether it is along an edge, for a piece made of light.

    Returns:
        The paint.

    """
    light = dyed(material, color)

    if material.body == LIGHT:
        return light_paint(light, edge=edge)

    if material.body == GLASS:
        return Paint(
            glass_dye(light), material.roughness, through=THROUGH,
        )

    paint = Paint(
        lightened(light, material.lit), material.roughness,
        material.metalness, material.coat * material.lit,
        glow=lightened(light, WANDERING * material.scatter),
    )

    if material.pattern == 'neon':
        # A lit tube has nothing drawn in it, and hardly any color itself
        return replace(
            paint, color=lightened(paint.color, 0.05),
            glow=shining(light, material.glow),
        )

    if is_baked(material):
        # The textures have the color and the glow
        return replace(
            paint, color=(material.lit,) * 3, glow=(0.0, 0.0, 0.0),
            baked=True,
        )

    return paint


def plastic_paint(material: Material, plastic: Color, *, edge: bool) -> Paint:
    """
    Paint what has no color on a piece.

    Args:
        material: What the piece is made of.
        plastic: The color of the plastic, as a screen shows it.
        edge: Whether it is along an edge, for a piece made of light.

    Returns:
        The paint.

    """
    if material.body == LIGHT:
        return light_paint(PALE, edge=edge)

    if material.body == GLASS:
        return Paint(BARE_GLASS, material.roughness, through=BARE_THROUGH)

    return Paint(
        lightened(linear(plastic), material.lit), PLASTIC_ROUGHNESS,
        gloss=PLASTIC_COAT * material.lit,
    )


def core_paint(material: Material) -> Paint:
    """
    Paint the ball in the middle of the cube.

    Args:
        material: What the pieces around it are made of.

    Returns:
        The paint.

    """
    color = linear(CORE_COLOR)

    if material.body == LIGHT:
        return Paint(
            lightened(color, CORE_SHINE), opacity=CORE_SMOKE, lit=False,
        )

    return Paint(
        lightened(color, material.lit), CORE_ROUGHNESS, gloss=material.lit,
    )

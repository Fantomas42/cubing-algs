"""
How the light falls on a cube drawn in 3D.

A ``Look`` is a value like any other an option names: it lives beside
the options rather than in the GPU backend, which reads it, so that the
names of the lightings are known without loading any of that backend.

Pure Python, no external dependency.
"""
from dataclasses import dataclass
from dataclasses import fields
from dataclasses import replace
from typing import Any

# Samples of the multisampled framebuffer an offscreen render draws to.
# Zero renders without any antialiasing. Eight is where the staircase of
# the silhouette stops showing at the sizes a cube is rendered at.
RENDER_SAMPLES = 8

# Color of the ball core. Not a palette entry: the SVG backend has no
# inside to draw, and one value is enough for a piece nothing else is
# compared to. Blue green, which no palette gives a sticker, so a hole
# reads as the inside of the cube rather than as another piece.
CORE_COLOR: tuple[float, float, float] = (0.18, 0.62, 0.62)

# The two ways the light is computed, and what a ``Look`` calls them.
CLASSIC = 'classic'
STUDIO = 'studio'

# What a drawing makes of either: flat tones, no light being computed.
FLAT = 'flat'


def lerp(start: float, end: float, share: float) -> float:
    """
    Read a value part of the way from one to another.

    The share is taken as it comes, unbounded: what mixes two looks or
    two colors already knows how far along it stands, and clamping here
    would hide a caller reading its own progress wrong.

    Weighed rather than stepped - ``(1 - t) * a + t * b`` and not
    ``a + (b - a) * t`` - because the two agree everywhere except at
    the ends, and the ends are what is read: the stepped form multiplies
    a difference by one and adds it back, which lands a hair off the
    value it was travelling to, so a term at all of the way would be a
    ball painted very nearly the color it is described by.

    Args:
        start: The value at none of the way.
        end: The value at all of it.
        share: How far along, from zero to one.

    Returns:
        The value that far along, exactly either end at either end.

    """
    return (1.0 - share) * start + share * end


def blended(start: object, end: object, share: float) -> object:
    """
    Read one term of a look part of the way towards another.

    A number and a color are mixed the same way, channel by channel:
    both are places, and going from one to the other is walking the
    straight line between them. What is neither - the sample count of a
    framebuffer, an integer and not a quantity of light - is not a term
    to be mixed at all, and the one being left is kept.

    Args:
        start: The term at none of the way.
        end: The term at all of it.
        share: How far along, from zero to one.

    Returns:
        The term that far along.

    """
    if isinstance(start, float) and isinstance(end, float):
        return lerp(start, end, share)

    if isinstance(start, tuple) and isinstance(end, tuple):
        return tuple(
            lerp(first, second, share)
            for first, second in zip(start, end, strict=True)
        )

    return start


@dataclass(frozen=True, slots=True)
class Look:
    """
    Every knob shaping how the light falls on the cube.

    No color is decided here: the stickers keep the ones their palette
    gives them, exactly as in the SVG backend. What follows only says
    how they are lit, which is the whole difference between a solid and
    a flat drawing.

    A ``Look`` is immutable, so passing one around costs nothing and the
    default one can safely be a default argument.

    ``shading`` names how the rest is read. ``classic`` is one lamp over
    an ambient share. ``studio`` is a dome, three softboxes that whatever
    is glossy reflects, and a main light, computed as real light and
    brought to the screen by a tone mapping; ``gamma``,
    ``groove_falloff``, ``specular_power`` and ``sticker_grain`` mean
    nothing there. The two are lit so differently that a look is a
    variant of ``CLASSIC_LOOK`` or of ``STUDIO_LOOK``, not a mix of both.
    """

    # How the light is computed: ``classic`` or ``studio``.
    shading: str = CLASSIC

    # Direction the light shines from, in world coordinates, normalized
    # by the renderer. Above, slightly to the right and to the front,
    # which lights the three faces the default framing shows. A studio
    # turns around the cube along with its main light.
    light_direction: tuple[float, float, float] = (0.35, 0.85, 0.45)

    # Share of the lighting a face gets whatever its orientation. Kept
    # high on purpose: a sticker must keep the color of its palette, the
    # diffuse part being only there to tell the visible faces apart. In
    # a studio, the strength of the dome, one being the plain one.
    ambient: float = 0.74

    # Exponent the palette color is raised to before being lit, and its
    # inverse afterwards: 2.2 shades in linear space, as the physics
    # wants it, 1.0 shades the sRGB color as it comes.
    gamma: float = 2.2

    # How much darker a fragment gets as it sinks into a groove, and how
    # tightly that darkening hugs the edges of a cubie. This is the
    # ambient occlusion of the backend: no buffer, no sampling, just the
    # place of a fragment inside its own piece.
    #
    # The falloff is what keeps the shadow of a groove inside it: a
    # gentle one spreads over the whole sticker, which reads as a color
    # drifting away from its palette rather than as a relief.
    groove_occlusion: float = 0.75
    groove_falloff: float = 6.0

    # Light catching the silhouette of the cube, tinted by the color it
    # grazes. Detaches the piece from the background without any of the
    # glare a specular highlight would bring.
    rim_strength: float = 0.25
    rim_power: float = 3.0

    # The one highlight of the look, kept narrow and weak: enough to
    # tell that a sticker is glossy, never enough to wash its color.
    # Reaches the stickers alone, the plastic being matte. In a studio,
    # the strength of the reflections, one being the plain one.
    specular_strength: float = 0.06
    specular_power: float = 32.0

    # Color of the ball core. Here rather than in a palette, which
    # paints stickers alone, and here rather than as the constant it
    # defaults to: a consumer drawing the inside of a cube may have
    # something to say about it - a core that goes dull when nothing is
    # driving the cube any more - and ``draw()`` takes a look of its
    # own for exactly that.
    core_color: tuple[float, float, float] = CORE_COLOR

    # The highlight of the ball core, which is not the one of a sticker.
    # A sticker is a flat printed patch seen next to twenty-five others,
    # so its gloss must stay a hint; the core is a molded ball seen alone
    # at the bottom of a hole, and a broad bright spot on it is what
    # tells a sphere from a disc. Hence knobs of its own, stronger and
    # wider, rather than the ones of the pieces. In a studio the same
    # two say how much of it the ball reflects and how sharply, the
    # values below being a polished one.
    core_specular_strength: float = 0.45
    core_specular_power: float = 18.0

    # Light catching the silhouette of the core, as the rim of the cube
    # does for a piece: it separates the ball from the wall of the shaft
    # it is seen through, which is the only place its outline shows.
    core_rim_strength: float = 0.25
    core_rim_power: float = 3.0

    # How much of the core is metal rather than plastic, from none of it
    # to all of it. A metal reflects light in its own color and a
    # dielectric in the color of the lamp, which is the one number a
    # metalness workflow is built on: it tints the highlight, fades the
    # diffuse term out - a metal has no sub-surface term to speak of, its
    # color coming entirely from what it reflects - and, past zero, turns
    # on a cheap Fresnel-weighted reflection of a fake environment built
    # off the ball's own color. Zero reproduces the plastic ball exactly,
    # term for term, which is why it is the default: nothing here changes
    # the look of a core nobody has asked to be metal.
    core_metalness: float = 0.0

    # Amplitude of the noise breaking the flatness of a sticker, as a
    # fraction of its color. Sticks to the piece rather than to the
    # screen, so it does not crawl when the cube turns.
    sticker_grain: float = 0.03

    # The term only a studio has: the strength of its main light.
    key_strength: float = 0.62

    # What the whole of the light is multiplied by, reflections included:
    # how a studio, or the lamp, is dimmed.
    exposure: float = 1.0

    # Samples of the multisampled framebuffer a render draws to, clamped
    # to what the context supports. Zero renders without antialiasing.
    samples: int = RENDER_SAMPLES

    @property
    def is_studio(self) -> bool:
        """
        Tell whether the cube is lit by the studio.

        Returns:
            True for the studio, False for the classic lamp.

        """
        return self.shading == STUDIO

    @property
    def is_flat(self) -> bool:
        """
        Tell whether the cube is painted in flat tones, for a drawing.

        Returns:
            True for the look a drawing turns the one asked for into.

        """
        return self.shading == FLAT

    def blended(self, other: 'Look', share: float) -> 'Look':
        """
        Read the look part of the way towards another one.

        Every term at once, rather than one call per knob: a consumer
        painting a cube for a moment of its own - a core that goes dull
        when nothing is driving the cube any more, an ambiance leaving
        as another arrives - has two looks and one progress, and naming
        the fields it mixes is naming them again the day one is added.

        Only the terms that are quantities of light travel: a sample
        count is an integer and stays the one of the look being left, as
        does the shading.

        Args:
            other: The look at all of the way.
            share: How far along, from the look itself at none of it to
                the other one at all of it.

        Returns:
            The look that far along, itself when it has not moved.

        """
        if not share:
            return self

        terms: dict[str, Any] = {
            field.name: blended(
                getattr(self, field.name), getattr(other, field.name), share,
            )
            for field in fields(self)
        }

        return replace(self, **terms)


# One lamp, and the colors of the palette nearly as they are written.
CLASSIC_LOOK = Look()

# A photographer's studio: what is glossy reflects softboxes, and the
# grooves darken for being in the shade rather than by rule. The core is
# polished, its highlight being those very softboxes.
STUDIO_LOOK = Look(
    shading=STUDIO,
    light_direction=(0.36, 0.80, 0.48),
    ambient=1.0,
    groove_occlusion=1.0,
    specular_strength=1.0,
)

# The look every rendering uses unless told otherwise.
DEFAULT_LOOK = STUDIO_LOOK

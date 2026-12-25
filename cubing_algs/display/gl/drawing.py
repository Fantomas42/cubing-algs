"""
How a picture is finished in a graphic style: what is asked of the passes.

A drawing is made in three steps, which ``staging.draw()`` goes through:
the picture, its light replaced by flat tones where the style wants it;
the ink, on every edge between two pieces or two sides of a piece; and
the finish, one program per style, which lays its dots, its grid or its
pixels over the two others.

Everything is a share of the picture: the same drawing comes out of a
thumbnail and of a poster, down to the size where a dot would be smaller
than a pixel.

Pure Python: nothing here needs a GPU.
"""
from dataclasses import replace
from functools import lru_cache

from cubing_algs.display.look import FLAT
from cubing_algs.display.look import Look
from cubing_algs.display.options import PIXEL
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Drawing
from cubing_algs.display.options import Material

# What a cube left blank is made of: gray all over, darker than the ground
# of a clear scenery and clearer than the one of a dark one.
BLANK = Material('stickerless', tint=(0.12, 0.12, 0.12), tinted=1.0)

# How many looks are kept once made flat, a host changing its own.
FLAT_LOOKS = 32

# How wide the disc the edges are looked for in is, for a line reaching
# one pixel away from them: ``ink.frag`` inks what has a quarter of its
# disc on the other side, 0.39 radius away from it.
INK_DISC = 1.0 / 0.39

# The thinnest line, and the closest dots, in pixels: under that a screen
# is a gray, and beats with the pixels rather than showing.
THINNEST = 0.5
CLOSEST = 2.5

# The largest side of a picture whose edges are looked for at twice its
# size, which makes them smooth: past it, its lines are wide enough.
FINE_SIDE = 1600


def blank_material(material: Material, drawing: Drawing) -> Material:
    """
    Tell what the pieces are made of, once in a drawing.

    Args:
        material: What they are made of.
        drawing: The style they are drawn in.

    Returns:
        The same, or a gray one where the style leaves the colors out,
        still casting the shadow of the one it takes the place of.

    """
    if not drawing.blank:
        return material

    return replace(BLANK, shadow=material.shadow)


@lru_cache(maxsize=FLAT_LOOKS)
def flat_look(look: Look) -> Look:
    """
    Tell the light falling on a cube painted in flat tones.

    Args:
        look: The light asked for.

    Returns:
        The same, no light being computed from it. The very same object
        every time, a renderer telling looks apart by identity.

    """
    return replace(look, shading=FLAT)


def trace_scale(size: tuple[int, int]) -> int:
    """
    Tell how much larger than a picture its edges are looked for in.

    Args:
        size: Width and height of the picture, in pixels.

    Returns:
        How many pixels there are for one of the picture, on a side.

    """
    return 1 if max(size) > FINE_SIDE else 2


def ink_values(drawing: Drawing, size: tuple[int, int]) -> dict[str, object]:
    """
    Tell what the pass finding the edges is given.

    Args:
        drawing: The style of the picture.
        size: Width and height of the picture, in pixels.

    Returns:
        The value of every uniform.

    """
    return {
        'ink_size': size,
        'ink_reach': INK_DISC * max(drawing.line * min(size), THINNEST),
    }


def finish_values(
        drawing: Drawing,
        size: tuple[int, int],
) -> dict[str, object]:
    """
    Tell what the pass finishing a picture is given.

    Args:
        drawing: The style of the picture.
        size: Width and height of the picture, in pixels.

    Returns:
        The value of every uniform.

    """
    return {
        'draw_size': size,
        'draw_pitch': max(
            drawing.pitch * min(size),
            # A pixel of a sprite may well be one of the picture
            1.0 if drawing.finish == PIXEL else CLOSEST,
        ),
    }


def finish_draw_calls(material: Material, drawing: Drawing) -> int:
    """
    Count the draw calls a drawing takes, on top of its picture.

    Args:
        material: What the pieces are made of.
        drawing: The style they are drawn in.

    Returns:
        How many there are: the finish, then the pieces, their core and
        the ink of the edges, and what is behind a cube seen through.

    """
    calls = int(bool(drawing.finish))

    if drawing.line:
        calls += 3 + int(material.body != SOLID)

    return calls

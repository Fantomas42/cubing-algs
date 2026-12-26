"""
GLSL sources of the GPU rendering backend.

A program is written as chunks, the files of ``glsl/``, put end to end:
one holds the lamp of the classic lighting, another the studio, another
what a piece is made of. A chunk names no version and no precision, so
that the very same text is compiled for a desktop, in GLSL 3.30, and for
a browser, in GLSL ES 3.00: only the header differs.

Three programs draw the pieces under the classic lighting, and two under
the studio. ``cube`` is the original one, which reads the color of a
vertex off its mesh, and stays exactly what it was; ``piece-classic``
and ``piece-studio`` read it off the place of a fragment in its piece,
hence draw any mesh. ``patterned-classic`` and ``patterned-studio`` are
the same two for the materials something is drawn in: what that takes is
not paid by the plain ones. ``depth`` draws the pieces unpainted
beforehand, so that the studio, which is dear, only lights what is seen.
The ball core has one program per lighting, the axes have one of their
own, and ``tone`` turns the light of a picture into the colors of a
screen.

What is seen through is drawn by programs of its own, the same under both
lightings: ``glass``, over what ``glass-far`` drew of the other side, and
``hologram``. The ones after it draw a cube for its ground: ``shadow``
and ``mirror``. ``develop``, ``blur`` and ``compose`` then take the place
of ``tone`` to put a halo around the cube, a ground under it and a
backdrop behind. ``expose`` adds up the moments a blurred image is made of.

A drawing is painted in flat tones, by ``piece-flat`` and the like. Its
edges are found by ``ink`` in what ``trace`` tells of the pieces, and one
program per style, ``comic``, ``blueprint``, ``riso`` and ``pixel``, then
finishes the picture.

``poster-plain`` and ``poster-patterned`` follow the light from one bounce
to the next through the same cube, a sample of every pixel at a time, and
``poster-light`` goes straight through one made of light: ``poster-develop`` and
``poster-compose`` then do for it what ``develop`` and ``compose`` do, and
``refine`` has it take the place of the picture a window was showing.

The passes a picture lands with are told where, by ``landing``: it may
only take a part of a window.

``trail`` draws the ribbons an algorithm leaves, on their own, and
``lay-trails`` lays them over the finished picture.

``bake`` draws what a material draws in the pieces flat, for the textures
of a 3D object, and ``spread`` has it run over what surrounds each piece.

The look is entirely driven by uniforms, so that two variants can be
compared within a single run: every one of them comes from a ``Look``,
a ``Material`` or a ``Scene``.

Pure Python, no external dependency.
"""
from functools import cache
from importlib.resources import files
from typing import NamedTuple

from cubing_algs.display.gl.constants import GL_VERSION_REQUIRED

# What opens a shader, by version of the language. The desktop one is
# taken from the version the context is created with, so that both can
# never drift apart; the one of the browsers asks for every precision it
# leaves undecided.
GLSL_DESKTOP = str(GL_VERSION_REQUIRED)
GLSL_WEB = '300 es'
HEADERS = {
    GLSL_DESKTOP: f'#version { GLSL_DESKTOP }\n',
    GLSL_WEB: (
        f'#version { GLSL_WEB }\n'
        'precision highp float;\n'
        'precision highp int;\n'
        'precision highp sampler2D;\n'
        'precision highp sampler3D;\n'
    ),
}


class Shaders(NamedTuple):
    """The chunks of the two shaders of a program, in order."""

    vertex: tuple[str, ...]
    fragment: tuple[str, ...]


# What every program painting a piece starts with.
PIECE = ('cube', 'shape', 'stand', 'piece.vert')
PAINT = ('cube', 'tones', 'carried', 'footprint', 'made', 'surface')

# The same for the ones following the light, before and after the chunk
# saying what is drawn in a material.
FOLLOWED = ('cube', 'tones', 'told', 'made', 'surface', 'noise')
MET = (
    'shape', 'studio', 'chance', 'bodies', 'backdrop', 'ground', 'follow',
)

PROGRAMS: dict[str, Shaders] = {
    'cube': Shaders(('cube.vert',), ('lamp', 'cube.frag')),
    'piece-classic': Shaders(
        PIECE, (*PAINT, 'plain', 'lamp', 'piece_classic.frag'),
    ),
    'piece-studio': Shaders(
        PIECE,
        (*PAINT, 'plain', 'shape', 'grid', 'studio', 'piece_studio.frag'),
    ),
    'patterned-classic': Shaders(
        PIECE, (*PAINT, 'noise', 'pattern', 'lamp', 'piece_classic.frag'),
    ),
    'patterned-studio': Shaders(
        PIECE,
        (
            *PAINT, 'noise', 'pattern', 'shape', 'grid', 'studio',
            'piece_studio.frag',
        ),
    ),
    'piece-flat': Shaders(PIECE, (*PAINT, 'plain', 'tint', 'piece_flat.frag')),
    'patterned-flat': Shaders(
        PIECE, (*PAINT, 'noise', 'pattern', 'tint', 'piece_flat.frag'),
    ),
    'glass': Shaders(
        PIECE, (*PAINT, 'plain', 'studio', 'tint', 'glass.frag'),
    ),
    'glass-far': Shaders(
        PIECE, (*PAINT, 'plain', 'studio', 'tint', 'wire', 'glass_far.frag'),
    ),
    'hologram': Shaders(
        PIECE,
        (
            *PAINT, 'plain', 'wire', 'shine', 'side', 'mirror', 'hologram',
            'hologram.frag',
        ),
    ),
    'mirror-piece': Shaders(
        PIECE,
        (*PAINT, 'plain', 'studio', 'tint', 'mirror', 'mirror.frag'),
    ),
    'mirror-patterned': Shaders(
        PIECE,
        (
            *PAINT, 'noise', 'pattern', 'studio', 'tint', 'mirror',
            'mirror.frag',
        ),
    ),
    'depth': Shaders(
        ('cube', 'shape', 'stand', 'depth.vert'), ('depth.frag',),
    ),
    'shadow': Shaders(
        ('cube', 'shape', 'stand', 'depth.vert'), ('shadow.frag',),
    ),
    'core-classic': Shaders(('core.vert',), ('core.frag',)),
    'core-studio': Shaders(
        ('core.vert',),
        ('cube', 'shape', 'grid', 'tones', 'studio', 'core_studio.frag'),
    ),
    'core-flat': Shaders(
        ('core.vert',), ('tones', 'footprint', 'tint', 'core_flat.frag'),
    ),
    'core-hologram': Shaders(
        ('core.vert',),
        (
            'cube', 'tones', 'shine', 'mirror', 'hologram',
            'core_hologram.frag',
        ),
    ),
    'core-mirror': Shaders(
        ('core.vert',),
        ('tones', 'studio', 'footprint', 'tint', 'mirror', 'core_mirror.frag'),
    ),
    'core-shadow': Shaders(('core.vert',), ('shadow.frag',)),
    'trace': Shaders(
        ('cube', 'shape', 'stand', 'trace.vert'), ('cube', 'trace.frag'),
    ),
    'core-trace': Shaders(('core.vert',), ('core_trace.frag',)),
    'axes': Shaders(('axes.vert',), ('tones', 'axes.frag')),
    'tone': Shaders(('screen.vert',), ('tones', 'landing', 'tone.frag')),
    'copy': Shaders(('screen.vert',), ('landing', 'copy.frag')),
    'expose': Shaders(('screen.vert',), ('tones', 'expose.frag')),
    'develop': Shaders(('screen.vert',), ('tones', 'develop.frag')),
    'blur': Shaders(('screen.vert',), ('blur.frag',)),
    'compose': Shaders(
        ('screen.vert',),
        (
            'cube', 'shape', 'grid', 'tones', 'footprint', 'tint', 'noise',
            'backdrop', 'ground', 'cast', 'landing', 'compose.frag',
        ),
    ),
    'poster-plain': Shaders(
        ('screen.vert',), (*FOLLOWED, 'plain', *MET, 'poster.frag'),
    ),
    'poster-patterned': Shaders(
        ('screen.vert',), (*FOLLOWED, 'pattern', *MET, 'poster.frag'),
    ),
    'poster-light': Shaders(
        ('screen.vert',),
        (
            *FOLLOWED, 'plain', *MET, 'wire', 'shine', 'side',
            'poster_light.frag',
        ),
    ),
    'poster-develop': Shaders(
        ('screen.vert',), ('tones', 'poster_develop.frag'),
    ),
    'poster-compose': Shaders(
        ('screen.vert',),
        (
            'tones', 'noise', 'backdrop', 'ground', 'landing',
            'poster_ground', 'compose.frag',
        ),
    ),
    'refine': Shaders(('screen.vert',), ('landing', 'refine.frag')),
    'ink': Shaders(('screen.vert',), ('ink.frag',)),
    'comic': Shaders(('screen.vert',), ('landing', 'drawing', 'comic.frag')),
    'blueprint': Shaders(
        ('screen.vert',), ('landing', 'drawing', 'blueprint.frag'),
    ),
    'riso': Shaders(('screen.vert',), ('landing', 'drawing', 'riso.frag')),
    'pixel': Shaders(('screen.vert',), ('landing', 'drawing', 'pixel.frag')),
    'bake': Shaders(
        ('bake.vert',),
        ('tones', 'footprint', 'made', 'noise', 'pattern', 'bake.frag'),
    ),
    'spread': Shaders(('screen.vert',), ('spread.frag',)),
    'trail': Shaders(('shape', 'trail.vert'), ('trail.frag',)),
    'lay-trails': Shaders(('screen.vert',), ('landing', 'lay_trails.frag')),
}


@cache
def read_chunk(name: str) -> str:
    """
    Read a chunk of GLSL shipped with the library.

    Args:
        name: The name of its file, without its extension.

    Returns:
        The source of the chunk.

    """
    return (
        files(__package__) / 'glsl' / f'{ name }.glsl'
    ).read_text(encoding='utf-8')


def assemble(chunks: tuple[str, ...], version: str = GLSL_DESKTOP) -> str:
    """
    Put the chunks of a shader end to end.

    Args:
        chunks: The names of the chunks, what they need coming first.
        version: The version of the language to write it for, a key of
            ``HEADERS``.

    Returns:
        The source of the shader, ready to be compiled.

    """
    return '\n'.join((HEADERS[version], *map(read_chunk, chunks)))


def program_sources(
        name: str,
        version: str = GLSL_DESKTOP,
) -> tuple[str, str]:
    """
    Write the shaders of a program.

    Args:
        name: The name of the program, a key of ``PROGRAMS``.
        version: The version of the language to write them for.

    Returns:
        The source of the vertex shader, then of the fragment one.

    """
    shaders = PROGRAMS[name]

    return (
        assemble(shaders.vertex, version),
        assemble(shaders.fragment, version),
    )

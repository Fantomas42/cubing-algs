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
of ``tone`` to put a halo around the cube and a ground under it.
``expose`` adds up the moments a blurred image is made of.

A drawing is painted in flat tones, by ``piece-flat`` and the like. Its
edges are found by ``ink`` in what ``trace`` tells of the pieces, and one
program per style, ``comic``, ``blueprint``, ``riso`` and ``pixel``, then
finishes the picture.

``trail`` draws the ribbons an algorithm leaves, on their own, and
``lay-trails`` lays them over the finished picture.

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


PROGRAMS: dict[str, Shaders] = {
    'cube': Shaders(('cube.vert',), ('lamp', 'cube.frag')),
    'piece-classic': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        ('cube', 'tones', 'surface', 'plain', 'lamp', 'piece_classic.frag'),
    ),
    'piece-studio': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        (
            'cube', 'tones', 'surface', 'plain', 'shape', 'grid',
            'studio', 'piece_studio.frag',
        ),
    ),
    'patterned-classic': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        ('cube', 'tones', 'surface', 'pattern', 'lamp', 'piece_classic.frag'),
    ),
    'patterned-studio': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        (
            'cube', 'tones', 'surface', 'pattern', 'shape', 'grid',
            'studio', 'piece_studio.frag',
        ),
    ),
    'piece-flat': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        ('cube', 'tones', 'surface', 'plain', 'tint', 'piece_flat.frag'),
    ),
    'patterned-flat': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        ('cube', 'tones', 'surface', 'pattern', 'tint', 'piece_flat.frag'),
    ),
    'glass': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        (
            'cube', 'tones', 'surface', 'plain', 'studio', 'tint',
            'glass.frag',
        ),
    ),
    'glass-far': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        (
            'cube', 'tones', 'surface', 'plain', 'studio', 'tint', 'wire',
            'glass_far.frag',
        ),
    ),
    'hologram': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        (
            'cube', 'tones', 'surface', 'plain', 'mirror', 'hologram',
            'wire', 'hologram.frag',
        ),
    ),
    'mirror-piece': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        (
            'cube', 'tones', 'surface', 'plain', 'studio', 'tint', 'mirror',
            'mirror.frag',
        ),
    ),
    'mirror-patterned': Shaders(
        ('cube', 'shape', 'stand', 'piece.vert'),
        (
            'cube', 'tones', 'surface', 'pattern', 'studio', 'tint',
            'mirror', 'mirror.frag',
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
    'core-flat': Shaders(('core.vert',), ('tones', 'tint', 'core_flat.frag')),
    'core-hologram': Shaders(
        ('core.vert',),
        ('cube', 'tones', 'mirror', 'hologram', 'core_hologram.frag'),
    ),
    'core-mirror': Shaders(
        ('core.vert',),
        ('tones', 'studio', 'tint', 'mirror', 'core_mirror.frag'),
    ),
    'core-shadow': Shaders(('core.vert',), ('shadow.frag',)),
    'trace': Shaders(
        ('cube', 'shape', 'stand', 'trace.vert'), ('cube', 'trace.frag'),
    ),
    'core-trace': Shaders(('core.vert',), ('core_trace.frag',)),
    'axes': Shaders(('axes.vert',), ('tones', 'axes.frag')),
    'tone': Shaders(('screen.vert',), ('tones', 'tone.frag')),
    'copy': Shaders(('screen.vert',), ('copy.frag',)),
    'expose': Shaders(('screen.vert',), ('tones', 'expose.frag')),
    'develop': Shaders(('screen.vert',), ('tones', 'develop.frag')),
    'blur': Shaders(('screen.vert',), ('blur.frag',)),
    'compose': Shaders(
        ('screen.vert',),
        ('cube', 'shape', 'grid', 'tones', 'tint', 'ground', 'compose.frag'),
    ),
    'ink': Shaders(('screen.vert',), ('ink.frag',)),
    'comic': Shaders(('screen.vert',), ('drawing', 'comic.frag')),
    'blueprint': Shaders(('screen.vert',), ('drawing', 'blueprint.frag')),
    'riso': Shaders(('screen.vert',), ('drawing', 'riso.frag')),
    'pixel': Shaders(('screen.vert',), ('drawing', 'pixel.frag')),
    'trail': Shaders(('shape', 'trail.vert'), ('trail.frag',)),
    'lay-trails': Shaders(('screen.vert',), ('lay_trails.frag',)),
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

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
        ('piece.vert',),
        ('cube', 'tones', 'surface', 'plain', 'lamp', 'piece_classic.frag'),
    ),
    'piece-studio': Shaders(
        ('piece.vert',),
        (
            'cube', 'tones', 'surface', 'plain', 'grid', 'studio',
            'piece_studio.frag',
        ),
    ),
    'patterned-classic': Shaders(
        ('piece.vert',),
        ('cube', 'tones', 'surface', 'pattern', 'lamp', 'piece_classic.frag'),
    ),
    'patterned-studio': Shaders(
        ('piece.vert',),
        (
            'cube', 'tones', 'surface', 'pattern', 'grid', 'studio',
            'piece_studio.frag',
        ),
    ),
    'depth': Shaders(('depth.vert',), ('depth.frag',)),
    'core-classic': Shaders(('core.vert',), ('core.frag',)),
    'core-studio': Shaders(
        ('core.vert',), ('cube', 'grid', 'tones', 'studio', 'core_studio.frag'),
    ),
    'axes': Shaders(('axes.vert',), ('tones', 'axes.frag')),
    'tone': Shaders(('screen.vert',), ('tones', 'tone.frag')),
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

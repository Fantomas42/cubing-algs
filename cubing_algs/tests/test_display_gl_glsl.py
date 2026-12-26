"""Tests for the GLSL sources the programs are assembled from."""
import re
import unittest
from importlib.resources import files

from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.context import GLContextError
from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.glsl import GLSL_DESKTOP
from cubing_algs.display.gl.glsl import GLSL_WEB
from cubing_algs.display.gl.glsl import HEADERS
from cubing_algs.display.gl.glsl import PROGRAMS
from cubing_algs.display.gl.glsl import assemble
from cubing_algs.display.gl.glsl import program_sources
from cubing_algs.display.gl.glsl import read_chunk
from cubing_algs.display.gl.poster import SUMS
from cubing_algs.display.gl.poster import TABLES
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.staging import FADE_UNITS
from cubing_algs.display.gl.staging import INK_UNITS
from cubing_algs.display.gl.staging import TRACES
from cubing_algs.display.gl.staging import TRAIL_UNITS
from cubing_algs.display.gl.staging import UNITS
from cubing_algs.display.gl.trails import FREE_COURSE
from cubing_algs.display.gl.trails import Trails
from cubing_algs.display.gl.uniforms import look_uniforms
from cubing_algs.display.gl.uniforms import material_uniforms
from cubing_algs.display.gl.uniforms import scene_uniforms
from cubing_algs.display.gl.uniforms import trail_uniforms
from cubing_algs.display.options import DEFAULT_MATERIAL
from cubing_algs.vcube import VCube

# What is written to a program on its own, outside of the three mappings:
# the framing, the samplers, what a pass is told of the others, the ground
# and the backdrop. A program refuses a name it does not have, not one left out.
WRITTEN_ALONE = {
    'behind', 'blur_along', 'blur_size', 'blur_width', 'camera_position',
    'draw_pitch', 'draw_size', 'ink_reach', 'ink_size',
    'floor_height', 'floor_spread', 'ground_color', 'ground_shadow',
    'ground_shine', 'ground_spill', 'grounded', 'surrounded', 'backdrop',
    'backdrop_ink', 'backdrop_mark', 'halo', 'lit', 'mapped',
    'mirroring', 'see_through', 'shadow_extent', 'shadow_projection',
    'opaque', 'shadow_reach', 'share', 'shining', 'straight', 'trail_share',
    'veil', 'bounces', 'box_count', 'faded_paths', 'glassy', 'lamplit',
    'landing', 'picture_size', 'sample_index',
    'view_projection', 'view_rays', 'world',
    'baked', 'glow_peak', 'glowing', 'spread_reach',
} | {
    name
    for units in (
        UNITS, INK_UNITS, TRACES, TRAIL_UNITS, FADE_UNITS, SUMS, TABLES,
    )
    for name in units
}

UNIFORM = re.compile(r'^uniform \w+ (\w+);', re.MULTILINE)


def probe_web() -> bool:
    """
    Tell whether this machine compiles the GLSL of the browsers.

    Returns:
        True when a context can be created, and takes GLSL ES 3.00.

    """
    try:
        context = create_standalone_context()
    except GLContextError:  # pragma: no cover
        return False

    supported = 'GL_ARB_ES3_compatibility' in context.extensions
    context.release()

    return supported


class TestAssembly(unittest.TestCase):
    """Tests for the chunks put end to end."""

    def test_every_chunk_is_shipped_and_used(self) -> None:
        """Test that the directory holds what the programs name."""
        shipped = {
            path.name.removesuffix('.glsl')
            for path in (
                files('cubing_algs.display.gl') / 'glsl'
            ).iterdir()
        }

        self.assertEqual(
            shipped,
            {
                name
                for shaders in PROGRAMS.values()
                for chunks in shaders
                for name in chunks
            },
        )

    def test_only_the_header_tells_the_versions_apart(self) -> None:
        """Test that a browser is given the very text of a desktop."""
        for name in PROGRAMS:
            for desktop, web in zip(
                    program_sources(name),
                    program_sources(name, GLSL_WEB),
                    strict=True,
            ):
                with self.subTest(program=name):
                    self.assertEqual(
                        desktop.removeprefix(HEADERS[GLSL_DESKTOP]),
                        web.removeprefix(HEADERS[GLSL_WEB]),
                    )

    def test_the_version_comes_first(self) -> None:
        """Test that nothing precedes the version, as GLSL demands."""
        for version in HEADERS:
            with self.subTest(version=version):
                self.assertTrue(
                    assemble(('cube.vert',), version).startswith(
                        f'#version { version }\n',
                    ),
                )

    def test_a_chunk_names_no_version(self) -> None:
        """Test that a chunk leaves the header to the assembly."""
        for shaders in PROGRAMS.values():
            for name in (*shaders.vertex, *shaders.fragment):
                with self.subTest(chunk=name):
                    self.assertNotIn('#version', read_chunk(name))
                    self.assertNotIn('precision ', read_chunk(name))

    def test_every_uniform_is_written(self) -> None:
        """Test that no uniform is declared that nothing feeds."""
        written = (
            WRITTEN_ALONE
            | look_uniforms(Look()).keys()
            | material_uniforms(DEFAULT_MATERIAL).keys()
            | scene_uniforms(build_scene(VCube())).keys()
            | trail_uniforms(
                build_scene(VCube()), Trails((), FREE_COURSE), (1, 1),
            ).keys()
        )

        for name in PROGRAMS:
            for source in program_sources(name):
                with self.subTest(program=name):
                    self.assertLessEqual(
                        set(UNIFORM.findall(source)), written,
                    )


@unittest.skipUnless(
    probe_web(),
    'no OpenGL context compiling GLSL ES available on this machine',
)
class TestCompilation(unittest.TestCase):
    """Tests for the sources being taken by a compiler."""

    def test_every_program_compiles_in_both_versions(self) -> None:
        """Test that a browser takes what a desktop does."""
        context = create_standalone_context()
        self.addCleanup(context.release)

        for name in PROGRAMS:
            for version in HEADERS:
                with self.subTest(program=name, version=version):
                    vertex, fragment = program_sources(name, version)
                    context.program(
                        vertex_shader=vertex, fragment_shader=fragment,
                    ).release()

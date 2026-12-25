"""
The GPU shared by the tests, for them to draw and not to wait.

A context takes 40 ms to be created and a program 5 ms to be compiled,
where drawing a small image takes one: a test making a hundred of them
spent most of its time getting ready for the next one. What the library
builds and gives back for every image is here built once per class of
tests. Nothing else is changed, and what is about creating a context or
compiling a program is tested without any of this.
"""
from collections.abc import Generator
from contextlib import ExitStack
from contextlib import contextmanager
from typing import TYPE_CHECKING
from unittest import mock

from cubing_algs.display.gl import baking
from cubing_algs.display.gl import pipeline
from cubing_algs.display.gl import poster
from cubing_algs.display.gl.context import create_standalone_context

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

BACKEND = 'cubing_algs.display.gl'

# Where a context is asked for, by name.
DOORS = (
    f'{ BACKEND }.renderer.create_standalone_context',
    f'{ BACKEND }.baking.create_standalone_context',
    'cubing_algs.tests.rendering_matrix.create_standalone_context',
)


@contextmanager
def shared_programs(context: 'moderngl.Context') -> Generator[None]:
    """
    Compile each program once for all that is drawn on a context.

    They are given back with the context, by whoever owns it.

    Args:
        context: The context. The other ones are left alone.

    Yields:
        Nothing: whoever entered draws as usual.

    """
    build = pipeline.build_program
    built: dict[str, moderngl.Program] = {}

    with ExitStack() as patches:
        def build_once(
                asked: 'moderngl.Context',
                name: str,
        ) -> 'moderngl.Program':
            """
            Give a program, compiled on its first use.

            Returns:
                The program, which is not to be given back.

            """
            if asked is not context:
                return build(asked, name)

            if name not in built:
                built[name] = build(context, name)
                patches.enter_context(
                    mock.patch.object(built[name], 'release'),
                )

            return built[name]

        for module in ('pipeline', 'renderer', 'baking'):
            patches.enter_context(
                mock.patch(f'{ BACKEND }.{ module }.build_program', build_once),
            )

        yield


@contextmanager
def shared_context() -> Generator[None]:
    """
    Draw every image on a single context, its programs compiled once.

    A poster is given next to no sample, and a texture few pixels.

    Yields:
        Nothing: whoever entered draws as usual.

    """
    context = create_standalone_context()

    with ExitStack() as patches:
        patches.callback(context.release)
        patches.enter_context(shared_programs(context))
        patches.enter_context(mock.patch.object(context, 'release'))
        patches.enter_context(mock.patch.multiple(
            poster, IMAGE_PATHS=2, FRAME_PATHS=1,
        ))

        # As small as a texture may be, and still hold every side
        patches.enter_context(mock.patch.object(baking, 'EDGE_PIXELS', 48))

        for door in DOORS:
            patches.enter_context(mock.patch(door, return_value=context))

        yield

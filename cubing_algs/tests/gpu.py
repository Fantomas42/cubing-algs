"""
The GPU shared by the tests, for them to draw and not to wait.

A context takes 40 ms to be created and a program 5 ms to be compiled,
where drawing a small image takes one: a test making a hundred of them
spent most of its time getting ready for the next one. What the library
builds and gives back for every image is here built once per class of
tests. Nothing else is changed, and what is about creating a context or
compiling a program is tested without any of this.

A test about what is given back has a ``Ledger`` instead, which tells what
is left on a context and what built it.
"""
import sys
from collections import Counter
from collections.abc import Callable
from collections.abc import Generator
from contextlib import ExitStack
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Any
from unittest import mock

from cubing_algs.display import gl
from cubing_algs.display.gl import baking
from cubing_algs.display.gl import pipeline
from cubing_algs.display.gl import poster
from cubing_algs.display.gl.context import create_standalone_context

if TYPE_CHECKING:  # pragma: no cover
    from types import FrameType

    import moderngl

BACKEND = 'cubing_algs.display.gl'

# Where a context is asked for, by name.
DOORS = (
    f'{ BACKEND }.renderer.create_standalone_context',
    f'{ BACKEND }.baking.create_standalone_context',
    'cubing_algs.tests.rendering_matrix.create_standalone_context',
)

# What a context builds, by the name of its method. A simple framebuffer
# is made by three of them.
BUILDERS = (
    'buffer', 'texture', 'texture3d', 'renderbuffer', 'depth_renderbuffer',
    'framebuffer', 'program', 'vertex_array',
)

# Whose calls tell what a resource is for, and how many of them are told.
SOURCES = Path(gl.__file__).parent
CALLERS = 5


def callers() -> str:
    """
    Tell which functions of the backend are being run.

    Returns:
        The last ones called and their lines, the innermost first.

    """
    places: list[str] = []
    frame: FrameType | None = sys._getframe(1)  # ruff: ignore[private-member-access]

    while frame is not None and len(places) < CALLERS:
        path = Path(frame.f_code.co_filename)

        if path.parent == SOURCES:
            places.append(
                f'{ frame.f_code.co_name } ({ path.name }:{ frame.f_lineno })',
            )

        frame = frame.f_back

    return ' < '.join(places)


class Ledger:
    """What is built on a context from now on, and by whom."""

    def __init__(self) -> None:
        """Start from nothing built."""
        self.built: list[tuple[str, str, Any]] = []

    def recorded[**P, T](
            self,
            kind: str,
            build: Callable[P, T],
    ) -> Callable[P, T]:
        """
        Wrap a method of a context so that what it builds is written down.

        Args:
            kind: The name of the method.
            build: The method.

        Returns:
            The method, writing down what it gives.

        """
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            resource = build(*args, **kwargs)
            self.built.append((kind, callers(), resource))

            return resource

        return wrapper

    @contextmanager
    def watching(self, context: 'moderngl.Context') -> Generator[None]:
        """
        Write down what is built on a context.

        Args:
            context: The context.

        Yields:
            Nothing: whoever entered draws as usual.

        """
        with ExitStack() as patches:
            for kind in BUILDERS:
                patches.enter_context(mock.patch.object(
                    context, kind,
                    self.recorded(kind, getattr(context, kind)),
                ))

            yield

    def left(self) -> Counter[tuple[str, str]]:
        """
        Count what was built and never given back.

        Returns:
            How many resources there are, by kind and by what built them.

        """
        import moderngl  # ruff: ignore[import-outside-top-level]

        return Counter(
            (kind, origin) for kind, origin, resource in self.built
            if not isinstance(resource.mglo, moderngl.InvalidObject)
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

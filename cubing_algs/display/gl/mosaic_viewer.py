"""
The window of a mosaic: a wall of cubes the mouse goes around.

What a host is given is a ``Viewer`` as any other one, whose scene is a
wall rather than a cube. Nothing turns in it: the time only goes by for
the materials that live.
"""
import time
from dataclasses import replace
from typing import TYPE_CHECKING
from typing import override

from cubing_algs.display.gl.constants import HELP_MOUSE
from cubing_algs.display.gl.constants import HELP_WINDOW
from cubing_algs.display.gl.constants import WINDOW_TITLE
from cubing_algs.display.gl.constants import help_block
from cubing_algs.display.gl.constants import viewer_entries
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.options import MosaicWindowOptions
from cubing_algs.display.options import check_options
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.gl.mosaic import Mosaic

# The longest side of a window, when nothing is said, in pixels.
MOSAIC_WINDOW = 1100

# The shortcuts of a viewer a wall has no use for: it has no axes, and is
# as open as its shape says.
UNUSED_KEYS = frozenset({'Tab', 'F2'})


class MosaicViewer(Viewer):
    """
    A wall of cubes, orbited in any host.

    It takes no move, and neither opens nor shows any axis. ``wall`` is
    its scene, whose pieces never change.
    """

    def __init__(
            self,
            mosaic: 'Mosaic',
            options: MosaicWindowOptions,
    ) -> None:
        """
        Set the wall up.

        Args:
            mosaic: What is shown.
            options: The options of the window, by name.

        """
        check_options(MosaicWindowOptions, options)

        presentation = replace(
            mosaic.presentation(options),
            image_size=options.get('image_size') or MOSAIC_WINDOW,
        )

        super().__init__(
            VCube(),
            window_size=options.get('window_size') or presentation.size,
            debug=options.get('debug') or False,
            speed=options.get('speed') or 1.0,
            look=presentation.look,
        )

        self.framed = presentation
        self.presentation = presentation
        self.geometry = presentation.wall()
        self.wall = presentation.scene(mosaic.faces)
        self.scene = self.assembled = self.wall
        self.clock = 0.0
        self.reset_camera()

    @override
    def push(self, notation: str, age: float = 0.0) -> bool:
        """
        Refuse a move.

        Returns:
            False, whatever the move.

        """
        return False

    @override
    def reset_cube(self) -> None:
        """Do nothing, no cube of a wall ever being turned."""

    @override
    def reset_camera(self) -> None:
        """Frame the wall again, as when the window opened."""
        width, height = (
            self.window_size if self.stage is None else self.stage.size
        )
        self.steered = False
        self.camera = self.framed.framed(width / height)

    @override
    def resize(self, size: tuple[int, int]) -> None:
        """
        Take the drawing surface to a new size, the whole wall in it.

        Args:
            size: Width and height of the framebuffer, in pixels. A null
                one is ignored.

        """
        if not all(size):
            return

        if self.stage is not None:
            self.stage.size = size

        framed = self.framed.framed(size[0] / size[1])
        self.camera.aspect, self.camera.fov = framed.aspect, framed.fov

    @override
    def advance(self, delta: float) -> Scene:
        """
        Let some time pass over the materials that live.

        Args:
            delta: Seconds gone by since the last call.

        Returns:
            The wall to draw, the very same as long as nothing lives.

        """
        start = time.perf_counter()

        self.show_axes = self.exploded = False

        if self.presentation.material.flow:
            self.clock += max(delta, 0.0) * self.playback.speed
            self.scene = replace(self.wall, time=self.clock)

        self.monitor.advance.add(time.perf_counter() - start)

        return self.scene

    @override
    def run(self) -> None:
        """Open a glfw window of its own, until it is closed."""
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.host import GlfwHost

        GlfwHost(
            self, title=f'{ WINDOW_TITLE } mosaic', shortcuts=help_block(
                f'{ WINDOW_TITLE } mosaic', [
                    entry for entry in viewer_entries(HELP_MOUSE, HELP_WINDOW)
                    if entry.keys not in UNUSED_KEYS
                ],
            ),
        ).run()

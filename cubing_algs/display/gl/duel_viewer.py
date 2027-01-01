"""
The window of a duel: two viewers in one, side by side.

What a host is given is a ``Viewer`` as any other one, which draws nothing
itself. It holds two of them, each playing its algorithm in a part of the
surface, and hands them all that the host tells: the time, the mouse, the
size. A band under them is written as it is under the images.
"""
import time
from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING
from typing import override

from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import HELP_MOUSE
from cubing_algs.display.gl.constants import HELP_WINDOW
from cubing_algs.display.gl.constants import WINDOW_TITLE
from cubing_algs.display.gl.constants import HelpEntry
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.constants import help_block
from cubing_algs.display.gl.constants import viewer_entries
from cubing_algs.display.gl.director import ANTICIPATION
from cubing_algs.display.gl.duel import Board
from cubing_algs.display.gl.duel import Caption
from cubing_algs.display.gl.duel import band_of
from cubing_algs.display.gl.duel import legends_of
from cubing_algs.display.gl.duel import write_captions
from cubing_algs.display.gl.metrics import RenderProfile
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import CHANNEL_MAXIMUM
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.sheet import BAND_SIDE
from cubing_algs.display.gl.sheet import Paper
from cubing_algs.display.gl.sheet import Sheet
from cubing_algs.display.gl.sheet import caption_size
from cubing_algs.display.gl.viewer import Stage
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.gl.viewer import viewer_fields
from cubing_algs.display.options import DIRECTOR
from cubing_algs.display.options import WindowOptions

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

    from cubing_algs.display.gl.duel import Duel

# The side of each picture of a window, when nothing is said, in pixels.
DUEL_SIZE = 560

# How long both cubes stand still before they start, in seconds.
DUEL_HOLD = 0.8

# How often the clocks of a window move, in seconds: writing them takes
# longer than drawing a cube, and nobody reads hundredths as they run.
CLOCK_STEP = 0.05


class DuelViewer(Viewer):
    """
    Two cubes turning at once, orbited together, in any host.

    ``sides`` are the viewers of the two cubes. What a host sets on this
    one - how the cube is held, whether it is open, whether its axes show
    - goes for both. No move is taken: both sides are to end the same way.
    """

    def __init__(self, duel: 'Duel', options: WindowOptions) -> None:
        """
        Set the two viewers up.

        Args:
            duel: The duel to play.
            options: The options of the window, by name.

        """
        fields = viewer_fields(options)
        presentation = Presentation.from_options(options)
        self.contenders = duel.contenders(options.get('move_duration'))
        self.scale = duel.scale(presentation.overlay)
        cube = duel.cube.held(options)
        side = options.get('image_size') or DUEL_SIZE
        self.band: moderngl.Texture | None = None
        self.captions: Pipeline | None = None
        self.told: object = None
        self.sides: tuple[Viewer, ...] = ()

        fields.setdefault('window_size', Board.square(
            side, self.contenders, legend=bool(presentation.overlay.measure),
        ).size)

        super().__init__(cube, **fields)

        fields['window_size'] = (side, side)
        fields['debug'] = False
        self.sides = tuple([
            Viewer(cube, **{**fields, 'duration': contender.duration})
            for contender in self.contenders
        ])
        self.start()

    def start(self) -> None:
        """Play both algorithms, from the cube they are waiting on."""
        speed = self.playback.speed
        directed = self.playback.camera == DIRECTOR
        self.late = speed * max(DUEL_HOLD, ANTICIPATION if directed else 0.0)

        for viewer, contender in zip(
                self.sides, self.contenders, strict=True,
        ):
            viewer.animation.level(self.scale)
            viewer.animation.extend(contender.moves, at=self.late)
            viewer.animation.load()

    def board(self, size: tuple[int, int]) -> Board:
        """
        Lay the two pictures out in a surface.

        Args:
            size: Its width and height, in pixels.

        Returns:
            Where everything goes. The captions are left out of a surface
            they would take more than half of.

        """
        width, height = size
        widths = (width // 2, width - width // 2)
        font_size = caption_size(min(widths[0], height), BAND_SIDE)
        band = band_of(
            self.contenders, widths[0], font_size,
            legend=bool(self.presentation.overlay.measure),
        )

        if 2 * band > height:
            band = 0

        return Board(widths, height - band, band, font_size)

    def attach(self, stage: Stage) -> None:
        """
        Draw into the stage a host has just opened.

        Each side is given a stage of its own, in a part of that one.

        Args:
            stage: The context, and the surface to draw in.

        """
        for viewer in self.sides:
            part = Stage.attach(
                stage.context, viewer.geometry, stage.size, stage.target,
            )
            part.pipeline.limit = stage.pipeline.limit
            viewer.attach(part)

        self.captions = Pipeline(stage.context)

        super().attach(stage)

    def detach(self) -> None:
        """Give back the three stages, if they are attached."""
        for viewer in self.sides:
            viewer.detach()

        if self.captions is not None:
            self.captions.release()
            self.captions = None

        if self.band is not None:
            self.band.release()
            self.band = None

        super().detach()

    def resize(self, size: tuple[int, int]) -> None:
        """
        Take the surface to a new size, and each side to its part of it.

        Args:
            size: Width and height of the framebuffer, in pixels. One too
                small to hold two pictures is ignored.

        """
        if size[0] < len(self.sides) or not size[1]:
            return

        super().resize(size)

        board = self.board(size)

        for viewer, left, width in zip(
                self.sides, board.lefts, board.widths, strict=True,
        ):
            viewer.resize((width, board.height))
            viewer.require_stage().corner = (left, board.band)

    @override
    def push(self, notation: str, age: float = 0.0) -> bool:
        """
        Refuse a move.

        Returns:
            False, whatever the move.

        """
        return False

    def drag(self, delta_x: float, delta_y: float) -> None:
        """
        Orbit both cubes along a movement of the mouse.

        Args:
            delta_x: Pixels the cursor moved to the right.
            delta_y: Pixels the cursor moved down.

        """
        for viewer in self.sides:
            viewer.drag(delta_x, delta_y)

        # A director may have led each one somewhere else until then
        first, second = (viewer.camera for viewer in self.sides)
        second.yaw, second.pitch = first.yaw, first.pitch

    def scroll(self, notches: float) -> None:
        """
        Move closer to both cubes, or further away.

        Args:
            notches: Notches the wheel was turned by, forward being
                positive.

        """
        for viewer in self.sides:
            viewer.scroll(notches)

    def reset_camera(self) -> None:
        """Frame both cubes again, as they were when the window opened."""
        for viewer in self.sides:
            viewer.reset_camera()

    def reset_cube(self) -> None:
        """Play the duel again from its start."""
        for viewer in self.sides:
            viewer.reset_cube()

        self.start()

    def advance(self, delta: float) -> Scene:
        """
        Let some time pass over both cubes.

        Args:
            delta: Seconds gone by since the last call.

        Returns:
            The scene of the first cube.

        """
        start = time.perf_counter()

        for viewer in self.sides:
            viewer.exploded = self.exploded
            viewer.show_axes = self.show_axes
            viewer.orientation = self.orientation
            # Once each, for a tracker not to be moved twice as fast
            viewer.advance(delta)

        self.scene = self.sides[0].scene
        self.monitor.advance.add(time.perf_counter() - start)

        return self.scene

    @property
    def clocks(self) -> tuple[float, ...]:
        """
        Tell how long each side has been played for.

        Returns:
            The times, in seconds, moving by ``CLOCK_STEP``.

        """
        return tuple([
            min(
                (viewer.animation.clock - self.late) // CLOCK_STEP * CLOCK_STEP,
                contender.time,
            )
            for viewer, contender in zip(
                self.sides, self.contenders, strict=True,
            )
        ])

    def write(self, sheet: Sheet, top: int, papers: Sequence[Paper]) -> None:
        """
        Write the captions of the moment.

        Args:
            sheet: The sheet to write on, as wide as the surface.
            top: Where the band starts from its top.
            papers: What each half of the band is made of.

        """
        write_captions(
            sheet, self.board(self.require_stage().size), top,
            map(
                Caption, self.contenders, self.clocks,
                legends_of([viewer.animation for viewer in self.sides]),
                papers,
            ),
        )

    def paint(
            self,
            stage: Stage,
            scene: Scene,
            look: Look,
            camera: OrbitCamera,
            image: Pipeline | None = None,
    ) -> None:
        """
        Draw both cubes, and their captions.

        Args:
            stage: The surface to draw in, already cleared.
            scene: Unused, each side having its own.
            look: How the light falls on both.
            camera: Unused, each side having its own.
            image: Unused, an image being put together by ``picture()``.

        """
        del scene, camera, image

        for viewer in self.sides:
            part = viewer.require_stage()
            part.target = stage.target
            part.background = stage.background
            viewer.draw(look=look)

        self.lay_band(stage)

    def lay_band(self, stage: Stage) -> None:
        """
        Lay the captions on the bottom of the surface.

        Args:
            stage: The surface.

        """
        board = self.board(stage.size)

        if not board.band or self.captions is None:
            return

        band = self.write_band(stage, (stage.size[0], board.band))
        band.use()
        stage.framebuffer.use()
        stage.context.viewport = (0, 0, *band.size)
        self.captions.cover('copy', {}, over=True)
        stage.context.viewport = (0, 0, *stage.size)

    def write_band(
            self,
            stage: Stage,
            size: tuple[int, int],
    ) -> 'moderngl.Texture':
        """
        Write the captions where the GPU reads them, when they changed.

        Args:
            stage: The surface they are laid on.
            size: Their width and height, in pixels.

        Returns:
            What holds them.

        """
        told = (size, stage.background, self.clocks)

        if self.band is not None:
            if told == self.told:
                return self.band

            if self.band.size != size:
                self.band.release()
                self.band = None

        if self.band is None:
            self.band = stage.context.texture(size, len(stage.background))

        paper = Paper(bytes(
            round(channel * CHANNEL_MAXIMUM) for channel in stage.background
        )).plain
        sheet = Sheet(*size)
        self.write(sheet, 0, (paper, paper))
        self.band.write(sheet.pixels)
        self.told = told

        return self.band

    def picture(self) -> bytes:
        """
        Draw what the window shows as an image, and read it back.

        Returns:
            The rows of RGBA pixels, bottom row first.

        """
        stage = self.require_stage()
        board = self.board(stage.size)
        sheet = Sheet(*stage.size)
        papers = []

        for viewer, left, width in zip(
                self.sides, board.lefts, board.widths, strict=True,
        ):
            pixels = viewer.picture()
            sheet.lay(pixels, (width, board.height), left)
            papers.append(Paper.around(pixels, (width, board.height)))

        if board.band:
            self.write(sheet, board.height, papers)

        return bytes(sheet.pixels)

    def profile(self) -> RenderProfile:
        """
        Tell what a frame has to draw, both cubes counted.

        Returns:
            The profile of the window.

        """
        first, second = (viewer.profile() for viewer in self.sides)

        return replace(
            first,
            instances=first.instances + second.instances,
            triangles=first.triangles + second.triangles,
            instance_bytes=first.instance_bytes + second.instance_bytes,
            size=self.require_stage().size,
            draw_calls=first.draw_calls + second.draw_calls + 1,
        )

    def run(self) -> None:
        """Open a glfw window of its own, and play until it closes."""
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.host import GlfwHost

        GlfwHost(self, title=f'{ WINDOW_TITLE } duel', shortcuts=help_block(
            f'{ WINDOW_TITLE } duel', (
                HelpEntry('Backspace', 'Play the duel again'),
                *viewer_entries(HELP_MOUSE, HELP_WINDOW),
            ),
        )).run()

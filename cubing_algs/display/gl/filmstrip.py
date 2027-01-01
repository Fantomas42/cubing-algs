"""
An algorithm drawn as a strip, one move after the other.

Every drawing is the cube halfway through a move, named in its corner: a
still picture which tells the whole of an algorithm, for a page to be
printed and for wherever an animation does not go. The moves are the ones
an ``Animation`` plays, stopped in the middle of each.
"""
import math
from collections.abc import Iterable
from collections.abc import Iterator
from typing import TYPE_CHECKING
from typing import NamedTuple
from typing import Self

from cubing_algs.display.gl import poster
from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.constants import QUARTER_TURN
from cubing_algs.display.gl.film import Moment
from cubing_algs.display.gl.font import load_font
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import render_film
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.sheet import CLEAR_PAPER
from cubing_algs.display.gl.sheet import LEGEND_LINES
from cubing_algs.display.gl.sheet import Band
from cubing_algs.display.gl.sheet import Paper
from cubing_algs.display.gl.sheet import Sheet
from cubing_algs.display.gl.sheet import band_height
from cubing_algs.display.gl.sheet import caption_size
from cubing_algs.display.gl.sheet import write_band
from cubing_algs.display.options import Feel
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.pause import unpause_moves
from cubing_algs.transform.timing import untime_moves

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.vcube import VCube

# The side of a drawing and how many a row holds, when nothing is said.
STRIP_SIZE = 256
STRIP_COLUMNS = 4

# A layer turning evenly, for the share of its time to be the one of its way.
STEADY = Feel('steady', float)

# How far from the corner of its drawing a move is named, a pixel for as
# many of the size of its letters.
CAPTION_MARGIN = 4

# The gap between two drawings, as a share of the side of one.
STRIP_GAP = 1 / 64


class Grid(NamedTuple):
    """How drawings are laid out, one row after the other."""

    columns: int
    rows: int
    side: int
    gap: int

    @classmethod
    def of(cls, count: int, columns: int, side: int) -> Self:
        """
        Lay some drawings out.

        Args:
            count: How many there are.
            columns: How many of them a row holds at the most.
            side: The side of each one, in pixels.

        Returns:
            The grid, no wider than its drawings take.

        """
        columns = min(columns, count)

        return cls(
            columns, math.ceil(count / columns), side,
            max(round(side * STRIP_GAP), 1),
        )

    @property
    def width(self) -> int:
        """
        Give the width of the grid.

        Returns:
            Its width, in pixels.

        """
        return self.columns * (self.side + self.gap) - self.gap

    @property
    def height(self) -> int:
        """
        Give the height of the grid.

        Returns:
            Its height, in pixels.

        """
        return self.rows * (self.side + self.gap) - self.gap

    def corner(self, number: int) -> tuple[int, int]:
        """
        Tell where a drawing goes.

        Args:
            number: Its number, the first one being 0.

        Returns:
            How far it is from the left and from the top, in pixels.

        """
        row, column = divmod(number, self.columns)
        step = self.side + self.gap

        return column * step, row * step


def halfway(animation: Animation) -> Iterator[tuple[str, Scene]]:
    """
    Stop an animation in the middle of each of its moves.

    A half turn is stopped sooner, as far as a quarter one is: in its very
    middle, its layer is as straight as if it did not turn.

    Args:
        animation: The animation, at its very start. It is played.

    Yields:
        The name of a move, and the cube halfway through it. The cube
        alone, and no name, when there is no move.

    """
    if animation.finished:
        yield '', animation.scene

    for cue in list(animation.cues()):
        if cue.turn is not None:
            share = QUARTER_TURN / 2 / abs(cue.turn.angle)

            yield str(cue.move), animation.advance(
                cue.start + cue.duration * share - animation.clock,
            )


def draw_strip(
        cube: 'VCube',
        moves: Iterable[Move | str] | Move | str,
        presentation: Presentation = DEFAULT_PRESENTATION,
        columns: int = STRIP_COLUMNS,
) -> Sheet:
    """
    Draw every move of an algorithm on a sheet.

    Args:
        cube: The cube the algorithm is played on, left untouched.
        moves: The algorithm, its pauses and its timestamps left out.
        presentation: How each drawing is made.
        columns: How many of them a row holds at the most.

    Returns:
        The sheet, the legend of an overlay under the drawings.

    Raises:
        ValueError: When a row is to hold none.

    """
    if columns < 1:
        msg = f'A strip has one column at least, got { columns }'
        raise ValueError(msg)

    played = parse_moves(moves).transform(unpause_moves, untime_moves)
    # What refuses a move the cube cannot take, the last one included,
    # which is never brought to its end
    cube.copy().rotate(played)

    animation = Animation(cube, played, presentation, feel=STEADY)
    camera = presentation.camera(animation.geometry.radius)
    names, scenes = zip(*halfway(animation), strict=True)
    grid = Grid.of(len(names), columns, presentation.image_size)
    font_size = caption_size(grid.side)
    margin = font_size // CAPTION_MARGIN
    # What refuses to go on without Pillow, before anything is drawn
    load_font(font_size)
    legend = animation.ahead.legend if animation.ahead else None
    band = band_height(LEGEND_LINES, font_size) if legend else 0
    paper = CLEAR_PAPER

    with render_film(
            [(Moment(scene, camera),) for scene in scenes],
            animation.geometry, presentation, paths=poster.IMAGE_PATHS,
    ) as frames:
        # Once the GPU took the size of a drawing: a sheet holds many
        sheet = Sheet(grid.width, grid.height + band)

        for number, (name, pixels) in enumerate(
                zip(names, frames(), strict=True),
        ):
            left, top = grid.corner(number)
            paper = Paper.around(pixels, presentation.size)

            sheet.lay(pixels, presentation.size, left, top)
            sheet.write(
                name, left + margin, top + margin, font_size, paper,
            )

    if legend:
        write_band(
            sheet, Band(0, grid.height, grid.width, band, font_size),
            (), legend, paper.plain,
        )

    return sheet

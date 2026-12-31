"""
A picture drawn with cubes, one sticker standing for one pixel.

A ``Mosaic`` is the faces its cubes show, and no more: a photo is reduced
to the six colors of a cube, the error made on every sticker being handed
to its neighbours, as a printer does. Every face there may be is reached
from a solved cube in a few moves: ``algorithm()`` finds them, and
``assembly()`` goes through the whole of the wall, one different face at
a time.

Pure Python. Pillow reads the file of a photo, and is asked for by
``Mosaic.from_image()`` alone.
"""
import math
from collections.abc import Iterator
from collections.abc import Sequence
from dataclasses import replace
from functools import cached_property
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING
from typing import NamedTuple
from typing import Self
from typing import Unpack

from cubing_algs.constants import FACE_ORDER
from cubing_algs.display.files import check_destination
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.overlay import to_light
from cubing_algs.display.gl.scene import CHANNEL_MAXIMUM
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import build_color
from cubing_algs.display.gl.wall import WallPresentation
from cubing_algs.display.gl.wall import check_wall
from cubing_algs.display.image import ImageDisplay
from cubing_algs.display.options import MOSAIC_WIDTH
from cubing_algs.display.options import STUDIO_PALETTE
from cubing_algs.display.options import MosaicOptions
from cubing_algs.display.options import MosaicPageOptions
from cubing_algs.display.options import MosaicWindowOptions
from cubing_algs.display.options import check_options
from cubing_algs.exceptions import MosaicError
from cubing_algs.parsing import parse_moves
from cubing_algs.solver import WILDCARD
from cubing_algs.solver import PartialSolution
from cubing_algs.solver import facelets_to_facelets_partial
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.annotations import CubeOrientation
    from cubing_algs.display.gl.web import Progress
    from cubing_algs.display.gl.web import WebPage

# How many stickers a side of a cube shows, along an edge and in all.
EDGE = 3
STICKERS = EDGE * EDGE

# Where the front of a cube is in its state string.
FRONT_FACE = slice(18, 27)

# How much each channel of a color weighs in how far two of them look, the
# distance being the one of the cube roots of their light.
EYE = (0.35, 0.5, 0.15)

# How much of the error made on a sticker is handed over, and the most of
# it on a channel: a color no cube has would otherwise go a long way.
HANDED = 0.9
MOST = 0.5

# Who takes it: how many stickers further, how many rows below, and which
# share, as Floyd and Steinberg wrote them.
NEIGHBOURS = (
    (1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16),
)

# How a solved cube is held to have each color in front.
HOLDS: 'dict[str, CubeOrientation]' = {
    'U': 'BU', 'R': 'UR', 'F': 'UF', 'D': 'FD', 'L': 'UL', 'B': 'UB',
}

PHOTO_NEEDS_PILLOW = (
    'Reading a photo requires Pillow.\n'
    'Install it with: pip install Pillow, or give the pixels to '
    'Mosaic.from_pixels()'
)

# The formats a photo is read in, whatever its file is named. Pillow knows
# others, some being programs: a PostScript is run by Ghostscript.
PHOTO_FORMATS = ('JPEG', 'PNG', 'WEBP', 'GIF', 'BMP', 'TIFF')

# What a transparent photo is laid on.
PAPER = (255, 255, 255, 255)

type Pixel = tuple[int, int, int]


class Step(NamedTuple):
    """
    One of the different faces of a wall, and how to make it.

    ``places`` are the row and the column of every cube showing it, and
    ``solution`` the moves making it from a solved cube held in ``UF``.
    ``done`` tells how many cubes of the wall are known once it is, out
    of ``total``.
    """

    face: str
    places: tuple[tuple[int, int], ...]
    solution: PartialSolution
    done: int
    total: int


def sticker_lights(palette: str) -> dict[str, Color]:
    """
    Tell the light the six colors of a cube send back.

    Args:
        palette: Name of the color palette.

    Returns:
        The three channels of each, from 0 to 1, by the letter of its
        face.

    """
    display = ImageDisplay(VCube(), palette)
    lights: dict[str, Color] = {}

    for letter in FACE_ORDER:
        red, green, blue = map(
            to_light, build_color(display.get_sticker_fill(letter, '1')),
        )
        lights[letter] = (red, green, blue)

    return lights


def reduce_pixels(
        pixels: Sequence[Sequence[Pixel]],
        palette: str = STUDIO_PALETTE,
) -> list[str]:
    """
    Paint a picture with the six colors of a cube.

    The closest color to the eye is taken for every pixel, and what it
    lacks is handed to the ones not painted yet, so that a whole area has
    the color of the picture. It is worked out in light, which adds up,
    where the colors of a screen do not.

    Args:
        pixels: The rows of the picture, from its top, every channel from
            0 to 255.
        palette: Name of the color palette.

    Returns:
        The rows, a letter naming the face of the color for each pixel.

    """
    levels = [to_light(value / CHANNEL_MAXIMUM) for value in range(256)]
    inks = [
        (letter, light, [math.cbrt(channel) for channel in light])
        for letter, light in sticker_lights(palette).items()
    ]
    width = len(pixels[0])
    owed = [[0.0, 0.0, 0.0] for _ in range(width)]
    painted = []

    for row in pixels:
        below = [[0.0, 0.0, 0.0] for _ in range(width)]
        letters = []

        for column, pixel in enumerate(row):
            wanted = [
                levels[value] + error
                for value, error in zip(pixel, owed[column], strict=True)
            ]
            seen = [math.cbrt(max(channel, 0.0)) for channel in wanted]
            letter, light, _ = min(inks, key=lambda ink: sum(
                weight * (one - other) ** 2
                for weight, one, other in zip(EYE, seen, ink[2], strict=True)
            ))
            letters.append(letter)
            missing = [
                max(-MOST, min(MOST, one - other)) * HANDED
                for one, other in zip(wanted, light, strict=True)
            ]

            for further, lower, share in NEIGHBOURS:
                place = column + further

                if 0 <= place < width:
                    taken = (below if lower else owed)[place]

                    for channel, error in enumerate(missing):
                        taken[channel] += error * share

        painted.append(''.join(letters))
        owed = below

    return painted


def read_photo(
        path: str | Path,
        width: int,
) -> list[list[Pixel]]:
    """
    Read a photo, at the size of a wall.

    Args:
        path: The file, of one of the ``PHOTO_FORMATS``. Any other is an
            ``OSError``, as a file that is missing.
        width: How many cubes a row of the wall holds.

    Returns:
        Its rows, a pixel for every sticker. There are as many rows of
        cubes as keep its proportions, the little that is over being cut.

    Raises:
        ImportError: When Pillow is missing.
        MosaicError: When the photo has more pixels than Pillow opens, or
            makes a wall of more cubes than are drawn.

    """
    try:
        # ruff: ignore[import-outside-top-level]
        from PIL import Image

        # ruff: ignore[import-outside-top-level]
        from PIL import ImageOps
    except ImportError as error:
        raise ImportError(PHOTO_NEEDS_PILLOW) from error

    try:
        with Image.open(path, formats=PHOTO_FORMATS) as photo:
            # A phone tells how it was held rather than turning its pictures
            upright = ImageOps.exif_transpose(photo).convert('RGBA')
    except Image.DecompressionBombError as error:
        msg = f'The photo has too many pixels, make it smaller: { error }'
        raise MosaicError(msg) from error

    height = max(round(width * upright.height / upright.width), 1)
    check_wall(width, height)

    stickers = (width * EDGE, height * EDGE)
    paper = Image.new('RGBA', stickers, PAPER)
    paper.alpha_composite(ImageOps.fit(upright, stickers))
    data = paper.convert('RGB').tobytes()
    row = stickers[0] * EDGE

    return [
        [
            (data[place], data[place + 1], data[place + 2])
            for place in range(start, start + row, EDGE)
        ]
        for start in range(0, len(data), row)
    ]


@lru_cache(maxsize=4096)
def solve_face(face: str) -> tuple[str, bool]:
    """
    Find the moves showing a face on the front of a solved cube.

    Args:
        face: The nine letters of the face, row after row from its top.

    Returns:
        The moves, from a cube held in ``UF``, and whether they are not
        known to be the fewest. They start by turning the whole cube when
        the center asks for it.

    """
    held = VCube().oriented_copy(HOLDS[face[4]])
    turns = VCube().compute_orientation_moves(HOLDS[face[4]])
    # The solver only knows cubes held in UF: the colors are named after
    # the side of this one they are on
    sides = {
        held.state[STICKERS * number]: side
        for number, side in enumerate(FACE_ORDER)
    }
    unknown = WILDCARD * FRONT_FACE.start
    solution = facelets_to_facelets_partial(
        VCube().state,
        unknown + ''.join(sides[letter] for letter in face)
        + WILDCARD * (len(FACE_ORDER) * STICKERS - FRONT_FACE.stop),
    )

    return str(turns + solution.algorithm), solution.is_fallback


class Mosaic:
    """
    A wall of cubes drawing a picture.

    ``faces`` holds, row after row from the top, the nine letters each
    cube shows, read as a face of a ``VCube`` is. ``palette`` names the
    colors they stand for, which it is painted with unless told
    otherwise.

    ``render()`` and ``view()`` take the options of a picture that mean
    something on a wall, described in
    ``cubing_algs.display.options.MosaicOptions``.
    """

    def __init__(
            self,
            faces: Sequence[Sequence[str]],
            palette: str = STUDIO_PALETTE,
    ) -> None:
        """
        Put cubes in a wall.

        Args:
            faces: The rows of the wall, from its top, a string of nine
                letters among ``URFDLB`` for every cube.
            palette: Name of the color palette.

        Raises:
            MosaicError: When the rows are empty or of several lengths, or
                when a face is not one.

        """
        self.faces = tuple(tuple(row) for row in faces)
        self.palette = palette

        if not self.faces or not self.faces[0] or len(
                set(map(len, self.faces)),
        ) > 1:
            msg = 'The rows of a mosaic hold as many cubes each, one at least'
            raise MosaicError(msg)

        for face in {face for row in self.faces for face in row}:
            if len(face) != STICKERS or set(face) - set(FACE_ORDER):
                msg = (
                    f'A face is { STICKERS } letters among { FACE_ORDER }, '
                    f'got "{ face }"'
                )
                raise MosaicError(msg)

    @classmethod
    def from_pixels(
            cls,
            pixels: Sequence[Sequence[Pixel]],
            palette: str = STUDIO_PALETTE,
    ) -> Self:
        """
        Draw pixels with cubes, one sticker for each.

        Args:
            pixels: The rows of the picture, from its top, each pixel
                being its red, its green and its blue, from 0 to 255.
            palette: Name of the color palette it is reduced to.

        Returns:
            The mosaic, a third as wide and as high.

        Raises:
            MosaicError: When they do not make whole cubes.

        """
        widths = set(map(len, pixels))

        if (
                len(widths) != 1 or 0 in widths
                or any(side % EDGE for side in (len(pixels), *widths))
        ):
            msg = (
                'The rows of pixels of a mosaic are as long as one another, '
                f'and a multiple of { EDGE } both ways'
            )
            raise MosaicError(msg)

        letters = reduce_pixels(pixels, palette)

        return cls(
            [
                [
                    ''.join(
                        line[left:left + EDGE]
                        for line in letters[top:top + EDGE]
                    )
                    for left in range(0, len(letters[0]), EDGE)
                ]
                for top in range(0, len(letters), EDGE)
            ],
            palette,
        )

    @classmethod
    def from_image(
            cls,
            path: str | Path,
            width: int = MOSAIC_WIDTH,
            palette: str = STUDIO_PALETTE,
    ) -> Self:
        """
        Draw a photo with cubes.

        Requires Pillow, which reads the file.

        Args:
            path: The photo, a JPEG, PNG, WebP, GIF, BMP or TIFF. Any other
                format is an ``OSError``, as a file that is missing.
            width: How many cubes a row holds. There are as many rows as
                its proportions ask for.
            palette: Name of the color palette it is reduced to.

        Returns:
            The mosaic.

        Raises:
            MosaicError: When there is no cube in a row, when the photo
                has more pixels than Pillow opens, or when its proportions
                ask for more cubes than are drawn, 15000.

        """
        if width < 1:
            msg = f'A mosaic is one cube wide at least, got { width }'
            raise MosaicError(msg)

        return cls.from_pixels(read_photo(path, width), palette)

    @property
    def size(self) -> tuple[int, int]:
        """
        Tell how large the wall is.

        Returns:
            How many cubes a row holds, and how many rows there are.

        """
        return len(self.faces[0]), len(self.faces)

    @cached_property
    def groups(self) -> dict[str, tuple[tuple[int, int], ...]]:
        """
        Gather the cubes showing the very same face.

        Returns:
            The row and the column of each of them by face, the most
            common one first, then in the order they are read.

        """
        places: dict[str, list[tuple[int, int]]] = {}

        for row, faces in enumerate(self.faces):
            for column, face in enumerate(faces):
                places.setdefault(face, []).append((row, column))

        return {
            face: tuple(places[face])
            for face in sorted(places, key=lambda face: -len(places[face]))
        }

    def algorithm(self, row: int, column: int) -> PartialSolution:
        """
        Find the moves making a cube of the wall.

        They are searched when they are asked for, which takes some fifty
        milliseconds, and once for all the cubes showing the same face.

        Args:
            row: The row of the cube, 0 being the top one.
            column: Its place in the row, 0 being on the left.

        Returns:
            The moves to play on a solved cube held in ``UF``, which ends
            with the face in front, its top up. ``is_fallback`` tells that
            the search of the fewest was given up: they are right, and may
            be many.

        Raises:
            IndexError: When there is no such cube.

        """
        columns, rows = self.size

        if not (0 <= row < rows and 0 <= column < columns):
            msg = (
                f'No cube at row { row } and column { column } of a mosaic '
                f'of { rows } rows of { columns }'
            )
            raise IndexError(msg)

        moves, is_fallback = solve_face(self.faces[row][column])

        return PartialSolution(parse_moves(moves), is_fallback)

    def assembly(self) -> Iterator[Step]:
        """
        Go through everything there is to make, one face at a time.

        Every step is worked out as it is read, the search taking about a
        minute for 1 452 cubes which are all different.

        Yields:
            Each different face, its places, its moves, and how much of
            the wall is known by then.

        """
        columns, rows = self.size
        done = 0

        for face, places in self.groups.items():
            done += len(places)

            yield Step(
                face, places, self.algorithm(*places[0]), done,
                columns * rows,
            )

    def presentation(self, options: MosaicOptions) -> WallPresentation:
        """
        Describe the picture of the wall a set of options asks for.

        Args:
            options: The options, by name.

        Returns:
            The picture, in the colors of the mosaic when no palette is
            said.

        """
        return WallPresentation.of(*self.size, {
            **options, 'palette': options.get('palette') or self.palette,
        })

    def render(self, **options: Unpack[MosaicOptions]) -> bytes:
        """
        Draw the wall.

        Requires the ``opengl`` extra.

        Args:
            options: The options of the picture, described in
                ``cubing_algs.display.options.MosaicOptions``.

        Returns:
            The bytes of a PNG image, in the proportions of the wall.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.renderer import render_scene

        check_options(MosaicOptions, options)

        presentation = self.presentation(options)
        width, height = presentation.size

        return encode_png(
            render_scene(
                presentation.scene(self.faces),
                presentation.framed(width / height), presentation,
            ),
            presentation.size,
        )

    def to_html(
            self,
            path: str | Path | None = None,
            *,
            progress: 'Progress | None' = None,
            **options: Unpack[MosaicPageOptions],
    ) -> 'WebPage':
        """
        Put the wall in a web page, with the plan to make it.

        The plan lists every different face, its moves and its places, and
        prints. The cubes ticked as made are remembered by the browser. Its
        moves are all searched first, as ``assembly()`` tells.

        Args:
            path: Where the page is written, nowhere when left out.
            progress: What is told how many cubes are known, and of how
                many, after each face. When left out, it is written on the
                error output if that is a terminal.
            options: The options of the page, described in
                ``cubing_algs.display.options.MosaicPageOptions``.

        Returns:
            The page, which a notebook shows when it is the value of a cell.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl.web import mosaic_page
        from cubing_algs.display.gl.web import say_progress
        # ruff: enable[import-outside-top-level]

        check_options(MosaicPageOptions, options)
        check_destination(path)

        return mosaic_page(
            self, options, progress or say_progress,
        ).written(path)

    def show_3d(self, **options: Unpack[MosaicOptions]) -> None:
        """
        Show the wall in the terminal.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``render()``, described in
                ``cubing_algs.display.options.MosaicOptions``. The wall
                takes all the room of the terminal, ``image_size``
                bringing its longest side down: a cube is told from the
                next one when it is some ten columns wide.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl.renderer import render_scene
        from cubing_algs.display.gl.terminal import Screen
        from cubing_algs.display.gl.terminal import Shown
        # ruff: enable[import-outside-top-level]

        check_options(MosaicOptions, options)

        screen = Screen.of()
        presentation = self.presentation(options)
        columns, rows = self.size
        longest = max(columns, rows)
        presentation = replace(presentation, image_size=screen.fit(
            columns / longest, rows / longest, options.get('image_size', 0),
            usual=presentation.image_size,
        ))
        width, height = presentation.size

        screen.put(Shown(
            render_scene(
                presentation.scene(self.faces),
                presentation.framed(width / height), presentation,
            ),
            presentation.size,
        ))

    def view(self, **options: Unpack[MosaicWindowOptions]) -> None:
        """
        Open a window on the wall, to go around it with the mouse.

        Requires the ``opengl`` extra.

        Args:
            options: The options of the window, described in
                ``cubing_algs.display.options.MosaicWindowOptions``.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl.mosaic_viewer import MosaicViewer

        MosaicViewer(self, options).run()

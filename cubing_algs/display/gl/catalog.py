"""
The catalog: a page showing every look, with the code that makes it.

What the showroom walks through in a window, laid out on a page: one
picture for every value of every option naming its values, and the
combinations picked by eye. The pictures are in the page, which asks
nothing of the network. The guide of the library is illustrated by the
very same ones.

It is read from the registries: a value added to one has its picture.
"""
import base64
import html
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from typing import cast

from cubing_algs.display.exhibit import SELECTION
from cubing_algs.display.exhibit import Exhibit
from cubing_algs.display.exhibit import axes
from cubing_algs.display.exhibit import exhibits_of
from cubing_algs.display.files import check_destination
from cubing_algs.display.files import write_file
from cubing_algs.display.gl.api import draw_cube
from cubing_algs.display.gl.constants import WEBP_MISSING
from cubing_algs.display.gl.encode import drawn_image
from cubing_algs.display.gl.encode import has_webp
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.web import fill_template
from cubing_algs.display.gl.web import read_web
from cubing_algs.display.options import OPTIONS
from cubing_algs.exceptions import CubingAlgsError
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.options import AnimationOptions
    from cubing_algs.display.options import PictureOptions

# The side of the pictures of a page, in pixels: the values, the
# combinations, and what moves, which weighs as many times more as it has
# images.
VALUE_SIDE = 320
CHOICE_SIDE = 480
MOTION_SIDE = 256

# How much of a still picture survives its compression, out of 100, and how
# many images a second of what moves takes.
PICTURE_QUALITY = 86
MOTION_RATE = 20.0


class CatalogError(CubingAlgsError):
    """Raised when the pictures of a catalog cannot be written."""


def draw_exhibit(exhibit: Exhibit, side: int) -> bytes:
    """
    Make the picture of an exhibit.

    Args:
        exhibit: What is shown.
        side: Width and height of the picture, in pixels.

    Returns:
        The bytes of a WebP, animated when the exhibit moves.

    Raises:
        CatalogError: When Pillow is missing, or without WebP.

    """
    if not has_webp():
        raise CatalogError(WEBP_MISSING)

    options = {**exhibit.options, 'image_size': side}
    cube = VCube(size=exhibit.size)

    if exhibit.moving:
        with TemporaryDirectory() as directory:
            path, = cube.animate(
                exhibit.moves, Path(directory) / 'moves.webp',
                **cast('AnimationOptions', {
                    **options, 'frame_rate': MOTION_RATE,
                }),
            )

            return path.read_bytes()

    cube.rotate(exhibit.moves)

    picture = Presentation.from_options(cast('PictureOptions', options))
    file = io.BytesIO()
    drawn_image(draw_cube(cube, picture), picture.size).save(
        file, format='WEBP', quality=PICTURE_QUALITY, method=6,
    )

    return file.getvalue()


def write_card(exhibit: Exhibit, side: int, *, default: bool = False) -> str:
    """
    Lay an exhibit out: its picture, its name and its code.

    Args:
        exhibit: What is shown.
        side: Width and height of the picture, in pixels.
        default: Whether it is what is drawn when nothing is said.

    Returns:
        The HTML of the card.

    """
    if exhibit.moving:
        side = min(side, MOTION_SIDE)

    name = html.escape(exhibit.label)
    data = base64.b64encode(draw_exhibit(exhibit, side)).decode()

    return fill_template(read_web('card.html'), {
        'name': name,
        'mark': '<small>default</small>' if default else '',
        'side': str(side),
        'data': data,
        'python': html.escape(exhibit.python),
        'command': html.escape(exhibit.command),
    })


def build_catalog() -> str:
    """
    Write the page showing every look.

    Returns:
        Its source, which needs no other file.

    """
    links = []
    sections = []

    for name, values in axes().items():
        title = html.escape(name)
        cards = ''.join(
            write_card(exhibit, VALUE_SIDE, default=value == values[0])
            for exhibit, value in zip(exhibits_of(name), values, strict=True)
        )
        links.append(f'<a href="#{ title }">{ title }</a>')
        sections.append(
            f'<section id="{ title }"><h2>{ title }</h2>'
            f'<p>{ html.escape(OPTIONS[name].summary) }.</p>'
            f'<div class="cards">{ cards }</div></section>',
        )

    return fill_template(read_web('catalog.html'), {
        'links': ''.join(links),
        'choices': ''.join(
            write_card(exhibit, CHOICE_SIDE) for exhibit in SELECTION
        ),
        'sections': ''.join(sections),
    })


def write_catalog(path: str | Path) -> Path:
    """
    Write the page showing every look as a file.

    Requires the ``opengl`` extra, and Pillow for the pictures, but no
    window nor screen. It takes about half a minute.

    Args:
        path: Where it is written.

    Returns:
        The path written to.

    """
    check_destination(path)

    return write_file(path, build_catalog().encode())

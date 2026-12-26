"""
Draw the pictures of the guide and of the README, with the library itself.

Run it again after a change of the rendering, or after adding a value to a
registry, from the root of the repository:

    python docs/build_gallery.py

It requires the ``opengl`` extra and Pillow, and takes about a minute. The
pictures go to ``docs/images``, named after the option and the value they
show; the tests tell which one is missing.
"""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from typing import cast

from PIL import Image

from cubing_algs.algorithm import Algorithm
from cubing_algs.display.exhibit import SELECTION
from cubing_algs.display.exhibit import SEXY
from cubing_algs.display.exhibit import T_PERM
from cubing_algs.display.exhibit import Exhibit
from cubing_algs.display.exhibit import axes
from cubing_algs.display.exhibit import exhibits_of
from cubing_algs.display.gl import Duel
from cubing_algs.display.gl import Mosaic
from cubing_algs.display.gl import identicon
from cubing_algs.display.gl.catalog import MOTION_SIDE
from cubing_algs.display.gl.catalog import draw_exhibit
from cubing_algs.vcube import VCube

if TYPE_CHECKING:
    from cubing_algs.display.options import PictureOptions

IMAGES = Path(__file__).parent / 'images'

VALUE_SIDE = 280
CHOICE_SIDE = 400
QUALITY = 84

# What stands behind a picture without any scenery: what shines is lost on
# the white page of a guide.
BACKDROP = '#262b31'

# The first combinations, in as many columns, open the README.
HERO_COLUMNS = 4
HERO_TILES = 8
HERO_SIDE = 320


def slug(title: str) -> str:
    """
    Turn the title of a combination into the name of its file.

    Args:
        title: What it is called.

    Returns:
        The name, without its extension.

    """
    return f'choice-{ title.lower().replace(",", "").replace(" ", "-") }'


def save(name: str, image: bytes | Image.Image) -> Image.Image:
    """
    Write a still picture, on the backdrop where it is transparent.

    Args:
        name: The name of the file, without its extension.
        image: The picture, or the bytes of a PNG.

    Returns:
        The picture as it was written.

    """
    if isinstance(image, bytes):
        image = Image.open(io.BytesIO(image))

    drawn = image.convert('RGBA')
    picture = Image.new('RGBA', drawn.size, BACKDROP)
    picture.alpha_composite(drawn)
    flat = picture.convert('RGB')
    flat.save(IMAGES / f'{ name }.webp', quality=QUALITY, method=6)

    return flat


def shoot(name: str, exhibit: Exhibit, side: int) -> None:
    """
    Write the picture of an exhibit, playing if it moves.

    Args:
        name: The name of the file, without its extension.
        exhibit: What is shown.
        side: Width and height of a still picture, in pixels.

    """
    if exhibit.moving:
        (IMAGES / f'{ name }.webp').write_bytes(
            draw_exhibit(exhibit, MOTION_SIDE),
        )
        return

    save(name, draw(exhibit, side))


def draw(exhibit: Exhibit, side: int) -> bytes:
    """
    Draw an exhibit standing still.

    Args:
        exhibit: What is shown.
        side: Width and height of the picture, in pixels.

    Returns:
        The bytes of a PNG.

    """
    cube = VCube(size=exhibit.size)
    cube.rotate(exhibit.moves)

    return cube.render(**cast(
        'PictureOptions', {**exhibit.options, 'image_size': side},
    ))


def build_hero() -> None:
    """Write the picture opening the README."""
    rows = HERO_TILES // HERO_COLUMNS
    sheet = Image.new('RGB', (HERO_COLUMNS * HERO_SIDE, rows * HERO_SIDE))

    for place, exhibit in enumerate(SELECTION[:HERO_TILES]):
        row, column = divmod(place, HERO_COLUMNS)
        tile = Image.open(io.BytesIO(draw(exhibit, HERO_SIDE)))
        sheet.paste(tile.convert('RGB'), (column * HERO_SIDE, row * HERO_SIDE))

    save('hero', sheet)


def build_outputs() -> None:
    """Write what is neither a cube standing still nor one moving."""
    sexy = Algorithm.parse_moves(SEXY)

    save('strip', sexy.strip(
        image_size=220, overlay='mobility', scenery='day',
    ))
    save('fingerprint', sexy.fingerprint(image_size=400, scenery='night'))

    case = VCube()
    case.rotate("F R U' R' U R U R2 F' R U R U' R'")
    save('duel', Duel(
        case, T_PERM, "U F2 U' F2 D R2 B2 U B2 D' R2",
        labels=('T perm', 'Fewest moves'),
    ).render(image_size=300, scenery='day'))

    seals = [
        Image.open(io.BytesIO(identicon(text).render(image_size=200)))
        for text in ('cubing-algs', 'Rubik', "R U R' U'", 'hello')
    ]
    row = Image.new('RGBA', (200 * len(seals), 200))

    for place, seal in enumerate(seals):
        row.paste(seal.convert('RGBA'), (200 * place, 0))

    save('identicon', row)

    with TemporaryDirectory() as directory:
        photo = Path(directory) / 'photo.png'
        photo.write_bytes(draw(SELECTION[0], 480))
        save('mosaic', Mosaic.from_image(photo, 40).render(image_size=800))


def main() -> None:
    """Write every picture, and say what they weigh."""
    IMAGES.mkdir(exist_ok=True)

    for name, values in axes().items():
        for value, exhibit in zip(values, exhibits_of(name), strict=True):
            shoot(f'{ name }-{ value }', exhibit, VALUE_SIDE)

    for exhibit in SELECTION:
        shoot(slug(exhibit.title), exhibit, CHOICE_SIDE)

    build_hero()
    build_outputs()

    weight = sum(path.stat().st_size for path in IMAGES.glob('*.webp'))
    print(f'{ IMAGES }: { weight / 2**20:.1f} MiB')  # ruff: ignore[print]


if __name__ == '__main__':
    main()

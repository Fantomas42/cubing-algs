"""
The letters of the captions, and the room they take.

A picture is captioned next to its cube and never in the scene, by whoever
puts pictures together. The font is the one Pillow comes with: none is held
here, and none is looked for on the machine, where it would be another one
from a system to the next.

Requires Pillow, imported once something is written.
"""
import math
import re
import unicodedata
from functools import lru_cache
from typing import TYPE_CHECKING
from typing import cast

if TYPE_CHECKING:  # pragma: no cover
    from PIL import Image
    from PIL.ImageFont import FreeTypeFont

CAPTIONS_NEED_PILLOW = (
    'Writing a caption requires Pillow 10.1 or later, built with FreeType.\n'
    "Install it with: pip install 'Pillow>=10.1'"
)

# How high a line is, the room under it included, where its letters stand
# and how high a capital is, as shares of the size of the font.
LINE_SHARE = 1.2
BASELINE_SHARE = 0.9
CAPITAL_SHARE = 0.7

# What is written with another letter: the marks a move is primed with, by
# whoever writes them as a typographer does, and what the font has not.
ALIKE = {
    '\u2019': "'", '\u2032': "'", '\u2018': "'", '\u2013': '-',
    '\u2014': '-', '\u00a0': ' ', '\u202f': ' ', '\u00c6': 'AE',
    '\u2044': '/', '\u00e6': 'ae', '\u0152': 'OE', '\u0153': 'oe',
    '\u00df': 'ss', '\u00d7': 'x',
}

# Where a line may be cut, a no-break space holding a number to its unit.
BREAK = re.compile(r'[^\S\u00a0]+')


def drawable(text: str) -> str:
    """
    Write a text with the letters the font has.

    Args:
        text: The text.

    Returns:
        The same one, an accented letter having lost its accent, and a tab
        or an end of line being a space. A character that is still unknown
        is kept, and drawn as the font does, as a box most of the time.

    """
    apart = unicodedata.normalize(
        'NFKD', ''.join(ALIKE.get(letter, letter) for letter in text),
    )

    return ''.join(
        ' ' if letter.isspace() else letter
        for letter in apart
        if not unicodedata.combining(letter)
    )


def line_height(size: int) -> int:
    """
    Tell how high a line is.

    Args:
        size: The size of the font, in pixels.

    Returns:
        Its height, in pixels, the room under it included.

    """
    return round(size * LINE_SHARE)


@lru_cache(maxsize=32)
def load_font(size: int) -> 'FreeTypeFont':
    """
    Take the font of Pillow.

    Args:
        size: Its size, in pixels.

    Returns:
        The font.

    Raises:
        ImportError: When Pillow is missing, is older than its font, or
            cannot read it.

    """
    try:
        # ruff: ignore[import-outside-top-level]
        from PIL import ImageFont

        return cast('FreeTypeFont', ImageFont.load_default(size))
    except (ImportError, TypeError) as error:
        # A Pillow from before its font takes no size
        raise ImportError(CAPTIONS_NEED_PILLOW) from error


def text_width(text: str, size: int) -> int:
    """
    Measure a text, on a single line.

    Args:
        text: The text.
        size: The size of the font, in pixels.

    Returns:
        Its width, in pixels.

    """
    return math.ceil(load_font(size).getlength(drawable(text)))


def draw_text(
        text: str,
        size: int,
        ink: bytes,
        outline: bytes,
        reach: int = 0,
) -> 'Image.Image':
    """
    Write a text on a single line.

    Args:
        text: The text.
        size: The size of the font, in pixels.
        ink: What it is written with, four channels.
        outline: What its letters are outlined in, four channels.
        reach: How many pixels the outline goes past them, on every side.

    Returns:
        What is written on a clear picture, a line high and as wide as the
        text, larger by the outline on every side.

    """
    font = load_font(size)

    # ruff: ignore[import-outside-top-level]
    from PIL import Image

    # ruff: ignore[import-outside-top-level]
    from PIL import ImageDraw

    # Clear, but of the color at the edge: a half tone is no mix with black
    edge = outline if reach else ink
    image = Image.new(
        'RGBA',
        (text_width(text, size) + 2 * reach, line_height(size) + 2 * reach),
        (*edge[:3], 0),
    )
    ImageDraw.Draw(image).text(
        (reach, reach + round(size * BASELINE_SHARE)),
        drawable(text),
        font=font,
        anchor='ls',
        fill=tuple(ink),
        stroke_width=reach,
        stroke_fill=tuple(outline),
    )

    return image


def cut_text(text: str, width: int, size: int) -> str:
    """
    Shorten a text for it to hold in a width.

    Args:
        text: The text.
        width: The room there is, in pixels.
        size: The size of the font, in pixels.

    Returns:
        The text, or as much of its start as there is room for, an
        ellipsis telling that the rest is gone.

    """
    if text_width(text, size) <= width:
        return text

    kept = drawable(text)

    while kept and text_width(f'{ kept }\u2026', size) > width:
        kept = kept[:-1].rstrip()

    return f'{ kept }\u2026'


def wrap_text(
        text: str,
        width: int,
        size: int,
        most: int | None = None,
) -> list[str]:
    """
    Cut a text in lines holding in a width.

    Args:
        text: The text.
        width: The room there is, in pixels.
        size: The size of the font, in pixels.
        most: How many lines there may be, any number when left out.

    Returns:
        The lines, cut between two words, a word too long being shortened,
        and so is the last line when more does not hold.

    """
    lines: list[str] = []
    words = [word for word in BREAK.split(text) if word]

    for number, word in enumerate(words):
        if lines and text_width(f'{ lines[-1] } { word }', size) <= width:
            lines[-1] += f' { word }'
        elif most is not None and len(lines) == most:
            lines[-1] = cut_text(
                ' '.join([lines[-1], *words[number:]]), width, size,
            )
            break
        else:
            lines.append(cut_text(word, width, size))

    return lines

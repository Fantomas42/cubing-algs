"""
The letters of the captions, drawn dot by dot.

A picture is captioned next to its cube and never in the scene, by whoever
puts pictures together: what that takes is the few letters of a move, of a
name and of a duration, readable from the smallest thumbnail up. They are
the five by seven ones of a dot matrix display, held here, so that nothing
is to be installed nor looked for on the machine.

A dot is a whole number of pixels, and has no half tone: a caption is as
sharp in a GIF, which knows no half transparency. Letters several pixels a
dot have their slopes smoothed, a step at a time.

Pure Python, no external dependency.
"""
import re
import unicodedata
from collections.abc import Iterator
from functools import lru_cache
from functools import reduce
from operator import or_
from typing import NamedTuple

# How high a letter is, in dots: seven of them, and one under the line.
LETTER_HEIGHT = 8

# How many dots are left between two letters, and how wide a space is.
LETTER_GAP = 1
SPACE_WIDTH = 3

# How many times a letter is smoothed at the most: once more, and what is
# made up shows where two strokes cross.
SMOOTHED = 2

# What stands for a character nobody drew: an empty box.
UNKNOWN = '7f4141417f'

# The columns of each letter, from left to right, a byte each whose lowest
# bit is its top dot. The digits are all as wide: a clock would otherwise
# shake as it runs.
LETTERS = {
    '!': '5f', '"': '070007', '#': '147f147f14', '$': '242a7f2a12',
    '%': '2313086462', '&': '3649562050', "'": '080703', '(': '1c2241',
    ')': '41221c', '*': '2a1c7f1c2a', '+': '08083e0808', ',': '8060',
    '-': '08080808', '.': '6060', '/': '2010080402', '0': '3e5149453e',
    '1': '00427f4000', '2': '7249494946', '3': '2141494d33',
    '4': '1814127f10', '5': '2745454539', '6': '3c4a494931',
    '7': '4121110907', '8': '3649494936', '9': '464949291e',
    ':': '3636', ';': '8066', '<': '08142241', '=': '1414141414',
    '>': '41221408', '?': '0201590906', '@': '3e415d594e',
    'A': '7c1211127c', 'B': '7f49494936', 'C': '3e41414122',
    'D': '7f4141413e', 'E': '7f49494941', 'F': '7f09090901',
    'G': '3e41415173', 'H': '7f0808087f', 'I': '417f41',
    'J': '2040413f01', 'K': '7f08142241', 'L': '7f40404040',
    'M': '7f021c027f', 'N': '7f0408107f', 'O': '3e4141413e',
    'P': '7f09090906', 'Q': '3e4151215e', 'R': '7f09192946',
    'S': '2649494932', 'T': '01017f0101', 'U': '3f4040403f',
    'V': '1f2040201f', 'W': '3f4038403f', 'X': '6314081463',
    'Y': '0304780403', 'Z': '6151494543', '[': '7f4141',
    '\\': '0204081020', ']': '41417f', '^': '0402010204',
    '_': '4040404040', '`': '0102', 'a': '2054545478',
    'b': '7f48444438', 'c': '3844444428', 'd': '384444487f',
    'e': '3854545418', 'f': '087e0902', 'g': '18a4a4a47c',
    'h': '7f08040478', 'i': '447d40', 'j': '4080847d',
    'k': '7f102844', 'l': '417f40', 'm': '7c04780478',
    'n': '7c08040478', 'o': '3844444438', 'p': 'fc24242418',
    'q': '18242424fc', 'r': '7c08040408', 's': '4854545424',
    't': '043f4424', 'u': '3c4040207c', 'v': '1c2040201c',
    'w': '3c4030403c', 'x': '4428102844', 'y': '1ca0a0907c',
    'z': '4464544c44', '{': '083641', '|': '7f', '}': '413608',
    '~': '0804081008', '\u2026': '4000400040', '\u00b7': '1818',
    '\u00d7': '2214081422', '\u00b0': '06090906',
}

# What is written with a letter drawn for something else: the marks a move
# is primed with, by whoever writes them as a typographer does.
ALIKE = {
    '\u2019': "'", '\u2032': "'", '\u2018': "'", '\u2013': '-',
    '\u2014': '-', '\u00a0': ' ', '\u202f': ' ', '\u00c6': 'AE',
    '\u2044': '/', '\u00e6': 'ae', '\u0152': 'OE', '\u0153': 'oe',
    '\u00df': 'ss',
}

# Where a line may be cut, a no-break space holding a number to its unit.
BREAK = re.compile(r'[^\S\u00a0]+')

# A run of dots of a line, once written out as ones and zeros.
INK = re.compile(r'1+')


class Line(NamedTuple):
    """
    Something written, as the rows of its dots, the top one first.

    A row is a number of ``width`` bits, the highest being its left end.
    """

    width: int
    rows: tuple[int, ...]

    def runs(self) -> Iterator[tuple[int, int, int]]:
        """
        List the dots there are, the ones side by side together.

        Yields:
            The row of a run, where it starts and where it ends.

        """
        for number, row in enumerate(self.rows):
            for run in INK.finditer(f'{ row:0{ self.width }b}'):
                yield number, *run.span()

    def widened(self, reach: int) -> 'Line':
        """
        Give what is written an outline.

        Args:
            reach: How many dots it goes past it, on every side.

        Returns:
            Both of them, wider and higher by twice that.

        """
        rows = [row << reach for row in self.rows]

        for _ in range(reach):
            rows = [row << 1 | row | row >> 1 for row in rows]

        empty = [0] * (2 * reach)
        rows = [*empty, *rows, *empty]

        return Line(self.width + 2 * reach, tuple(
            reduce(or_, rows[top:top + 2 * reach + 1])
            for top in range(len(rows) - 2 * reach)
        ))


def drawable(text: str) -> str:
    """
    Write a text with the letters there are.

    Args:
        text: The text.

    Returns:
        The same one, an accented letter having lost its accent, and a tab
        or an end of line being a space. A character that is still unknown
        is kept, and drawn as an empty box.

    """
    apart = unicodedata.normalize(
        'NFKD', ''.join(ALIKE.get(letter, letter) for letter in text),
    )

    return ''.join(
        ' ' if letter.isspace() else letter
        for letter in apart
        if not unicodedata.combining(letter)
    )


def doubled(line: Line) -> Line:
    """
    Make a letter twice as large, its slopes smoothed.

    A corner is filled where the two dots it lies between are there and
    the ones across are not: half of what is known as ``Scale2x``. The
    other half cuts the corners of the letters, and reads a ``D`` as an
    ``O``.

    Args:
        line: The letter.

    Returns:
        The same one, two dots for one both ways.

    """
    width, rows = line
    larger = []

    for above, row, below in zip(
            (0, *rows), rows, (*rows[1:], 0), strict=False,
    ):
        left, right = row >> 1, (row << 1) & ((1 << width) - 1)

        for near, far in ((above, below), (below, above)):
            corners = [
                row | (near & side & ~far & ~across)
                for side, across in ((left, right), (right, left))
            ]
            larger.append(int(''.join(
                one + other for one, other in zip(
                    *(f'{ corner:0{ width }b}' for corner in corners),
                    strict=True,
                )
            ), 2))

    return Line(2 * width, tuple(larger))


@lru_cache(maxsize=1024)
def draw_letter(letter: str, scale: int) -> Line:
    """
    Draw a letter.

    Args:
        letter: The letter, a single character.
        scale: How many pixels a dot is wide.

    Returns:
        The letter alone, as high as any other one.

    """
    if letter == ' ':
        return Line(SPACE_WIDTH * scale, (0,) * (LETTER_HEIGHT * scale))

    columns = bytes.fromhex(LETTERS.get(letter, UNKNOWN))
    line = Line(len(columns), tuple(
        int(''.join(str(column >> row & 1) for column in columns), 2)
        for row in range(LETTER_HEIGHT)
    ))

    for _ in range(SMOOTHED):
        if not scale % 2:
            line = doubled(line)
            scale //= 2

    return Line(line.width * scale, tuple(
        int(''.join(
            bit * scale for bit in f'{ row:0{ line.width }b}'
        ), 2)
        for row in line.rows
        for _ in range(scale)
    ))


def text_width(text: str, scale: int) -> int:
    """
    Measure a text, on a single line.

    Args:
        text: The text.
        scale: How many pixels a dot is wide.

    Returns:
        Its width, in pixels.

    """
    letters = drawable(text)

    return sum(
        draw_letter(letter, scale).width for letter in letters
    ) + max(len(letters) - 1, 0) * LETTER_GAP * scale


def draw_text(text: str, scale: int) -> Line:
    """
    Write a text on a single line.

    Args:
        text: The text.
        scale: How many pixels a dot is wide.

    Returns:
        What is written, ``LETTER_HEIGHT`` dots high.

    """
    rows = [0] * (LETTER_HEIGHT * scale)
    gap = 0
    whole = 0

    for letter in drawable(text):
        width, drawn = draw_letter(letter, scale)
        rows = [
            row << (gap + width) | added
            for row, added in zip(rows, drawn, strict=True)
        ]
        whole += gap + width
        gap = LETTER_GAP * scale

    return Line(whole, tuple(rows))


def cut_text(text: str, width: int, scale: int) -> str:
    """
    Shorten a text for it to hold in a width.

    Args:
        text: The text.
        width: The room there is, in pixels.
        scale: How many pixels a dot is wide.

    Returns:
        The text, or as much of its start as there is room for, an
        ellipsis telling that the rest is gone.

    """
    if text_width(text, scale) <= width:
        return text

    kept = drawable(text)

    while kept and text_width(f'{ kept }\u2026', scale) > width:
        kept = kept[:-1].rstrip()

    return f'{ kept }\u2026'


def wrap_text(
        text: str,
        width: int,
        scale: int,
        most: int | None = None,
) -> list[str]:
    """
    Cut a text in lines holding in a width.

    Args:
        text: The text.
        width: The room there is, in pixels.
        scale: How many pixels a dot is wide.
        most: How many lines there may be, any number when left out.

    Returns:
        The lines, cut between two words, a word too long being shortened,
        and so is the last line when more does not hold.

    """
    lines: list[str] = []
    words = [word for word in BREAK.split(text) if word]

    for number, word in enumerate(words):
        if lines and text_width(f'{ lines[-1] } { word }', scale) <= width:
            lines[-1] += f' { word }'
        elif most is not None and len(lines) == most:
            lines[-1] = cut_text(
                ' '.join([lines[-1], *words[number:]]), width, scale,
            )
            break
        else:
            lines.append(cut_text(word, width, scale))

    return lines

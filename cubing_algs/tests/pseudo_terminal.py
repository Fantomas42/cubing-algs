"""
A terminal nobody sees, for what is written to one to be tested.

``PseudoTerminal`` is a true one for whoever writes to it, of any size and
of any kind, and never the one the tests run in. ``Page`` reads what was
written as a terminal does, and tells what is left on the screen.
"""
import os
import re
import struct
import unittest
from collections.abc import Generator
from contextlib import ExitStack
from contextlib import contextmanager
from dataclasses import dataclass
from dataclasses import field
from threading import Thread
from typing import NamedTuple
from unittest import mock

SEQUENCE = re.compile(
    r'\x1b\[(\??[\d;]*)([A-Za-z])|\x1b_G([^;\x1b]*);?([^\x1b]*)\x1b\\|([\s\S])',
)


class Letter(NamedTuple):
    """A character of the screen, its color and the one behind it."""

    text: str = ' '
    ink: str = ''
    paper: str = ''


@dataclass
class Page:
    """What a terminal shows once it has read something."""

    lines: dict[int, dict[int, Letter]] = field(default_factory=dict)
    row: int = 0
    column: int = 0
    ink: str = ''
    paper: str = ''
    hidden: bool = False
    images: dict[int, str] = field(default_factory=dict)

    @classmethod
    def read(cls, written: str) -> 'Page':
        """
        Read what was written to a terminal.

        Returns:
            What it leads to.

        """
        page = cls()

        for told, letter, image, data, text in SEQUENCE.findall(written):
            if letter:
                page.obey(told, letter)
            elif image:
                page.draw(image, data)
            else:
                page.write(text)

        return page

    def obey(self, told: str, letter: str) -> None:
        """
        Follow an order.

        Raises:
            ValueError: When it is not one the library gives.

        """
        if letter == 'A':
            self.row -= int(told)

            if self.row < 0:
                msg = 'above the first line'
                raise ValueError(msg)
        elif letter == 'B':
            self.row += int(told)
        elif letter == 'K':
            line = self.lines.setdefault(self.row, {})
            self.lines[self.row] = {
                place: kept for place, kept in line.items()
                if place < self.column
            }
        elif told + letter in {'?25l', '?25h'}:
            self.hidden = letter == 'l'
        elif letter == 'm':
            self.color(told.split(';'))
        else:
            msg = f'unknown order { told }{ letter }'
            raise ValueError(msg)

    def color(self, told: list[str]) -> None:
        """Change the colors."""
        while told:
            if told[0] == '0':
                self.ink = self.paper = ''
                told = told[1:]
            elif told[0] == '38':
                self.ink, told = ';'.join(told[2:5]), told[5:]
            else:
                self.paper, told = ';'.join(told[2:5]), told[5:]

    def draw(self, image: str, data: str) -> None:
        """Show an image, or take one away."""
        told = dict(part.split('=') for part in image.split(','))

        if told.get('a') == 'd':
            del self.images[int(told['i'])]
        elif 'i' in told:
            self.images[int(told['i'])] = data
        else:
            self.images[max(self.images)] += data

    def write(self, text: str) -> None:
        """Write a character."""
        if text == '\n':
            self.row += 1
        elif text == '\r':
            self.column = 0
        else:
            self.lines.setdefault(self.row, {})[self.column] = Letter(
                text, self.ink, self.paper,
            )
            self.column += 1

    @property
    def text(self) -> list[str]:
        """
        Read the lines, colors left out.

        Returns:
            The lines, from the first one to the one of the cursor.

        """
        return [
            ''.join(
                line[place].text if place in line else ' '
                for place in range(max(line, default=-1) + 1)
            )
            for line in (self.lines.get(row, {}) for row in range(self.row))
        ]


@dataclass
class PseudoTerminal:
    """What was written to a terminal, all of it once it is closed."""

    written: str = ''


def open_terminal(
        columns: int = 40,
        rows: int = 24,
        cell: tuple[int, int] = (0, 0),
) -> tuple[int, int]:
    """
    Open a terminal, or skip the test on a machine without any.

    Args:
        columns: How many characters a line holds.
        rows: How many lines there are.
        cell: The size of a character in pixels, zero when it does not
            tell.

    Returns:
        The end that reads and the one that is written to.

    Raises:
        SkipTest: On Windows, which has none.

    """
    # ruff: disable[import-outside-top-level]
    try:
        import fcntl
        import pty
        import termios
    except ImportError as error:
        msg = 'no pseudo-terminal on this machine'
        raise unittest.SkipTest(msg) from error
    # ruff: enable[import-outside-top-level]

    reader, writer = pty.openpty()
    fcntl.ioctl(writer, termios.TIOCSWINSZ, struct.pack(
        'HHHH', rows, columns, columns * cell[0], rows * cell[1],
    ))

    return reader, writer


def read_piece(reader: int) -> bytes:
    """
    Read what was just written to a terminal.

    Returns:
        A piece of it, empty once nobody holds the other end any more:
        Linux tells it with an error, macOS with an empty piece.

    """
    try:
        return os.read(reader, 65536)
    except OSError:
        return b''


@contextmanager
def pseudo_terminal(
        columns: int = 40,
        rows: int = 24,
        cell: tuple[int, int] = (0, 0),
        **environment: str,
) -> Generator[PseudoTerminal]:
    """
    Have the standard output be a terminal.

    Args:
        columns: How many characters a line holds.
        rows: How many lines there are.
        cell: The size of a character in pixels, zero when it does not
            tell.
        environment: What it says of itself in the environment.

    Yields:
        What reads it, to be looked at once the terminal is closed.

    """
    reader, writer = open_terminal(columns, rows, cell)
    terminal = PseudoTerminal()
    pieces: list[bytes] = []

    def listen() -> None:
        """Read until nobody writes any more."""
        while piece := read_piece(reader):
            pieces.append(piece)

    thread = Thread(target=listen)
    thread.start()

    with ExitStack() as closing:
        closing.callback(os.close, reader)
        closing.callback(thread.join)
        stream = closing.enter_context(os.fdopen(writer, 'w'))
        closing.enter_context(mock.patch('sys.stdout', stream))
        closing.enter_context(mock.patch.dict(os.environ, {
            'TERM': 'xterm-256color', 'TERM_PROGRAM': '', **environment,
        }))

        yield terminal

    # A terminal writes a line ending its own way
    terminal.written = b''.join(pieces).decode().replace('\r\n', '\n\r')

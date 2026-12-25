"""
A cube in a web page, played by the browser itself.

A ``WebPage`` is a single file: the recordings of its cubes, the shaders
drawing them, and the script playing them. It asks nothing of the network,
which its own rules forbid it anyway, and opens from a mail as well as from
a server. It is made without any GPU, hence without the ``opengl`` extra:
only whoever opens the page draws.
"""
import base64
import html
import json
import re
import struct
import sys
import zlib
from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Self

from cubing_algs.constants import FACE_ORDER
from cubing_algs.display.gl.constants import CAMERA_MAX_DISTANCE
from cubing_algs.display.gl.constants import CAMERA_MIN_DISTANCE
from cubing_algs.display.gl.director import ANTICIPATION
from cubing_algs.display.gl.duel import Contender
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.glsl import GLSL_WEB
from cubing_algs.display.gl.glsl import HEADERS
from cubing_algs.display.gl.glsl import PROGRAMS
from cubing_algs.display.gl.glsl import read_chunk
from cubing_algs.display.gl.overlay import Legend
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.recording import Recording
from cubing_algs.display.gl.recording import View
from cubing_algs.display.gl.recording import record_film
from cubing_algs.display.gl.recording import record_scene
from cubing_algs.display.gl.sheet import number_text
from cubing_algs.display.gl.tape import Json
from cubing_algs.display.gl.tape import Reel
from cubing_algs.display.image import ImageDisplay
from cubing_algs.display.options import DEFAULT_VOICE
from cubing_algs.display.options import DIRECTOR
from cubing_algs.display.options import POSTER
from cubing_algs.display.options import MosaicPageOptions
from cubing_algs.display.options import PageOptions
from cubing_algs.display.options import Voice
from cubing_algs.display.options import land_options

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.algorithm import Algorithm
    from cubing_algs.display.gl.duel import Duel
    from cubing_algs.display.gl.mosaic import Mosaic
    from cubing_algs.vcube import VCube

# How large a cube is in a page when nothing is said, in CSS pixels.
PAGE_SIZE = 480

# How high a page is in a notebook, its controls included.
FRAME_HEIGHT = 720

# What a page is called when nothing plays in it.
NAMELESS = 'Cube'

HOLE = re.compile(r'\{\{(\w+)\}\}')

# How the cubes of a wall are to be made.
ASSEMBLY = (
    'Hold each cube solved, with its {top} side up and its {front} side '
    'in front, then play its moves: the side in front is the one to show, '
    'its top up. Rows count from the top, columns from the left. What you '
    'tick is kept in this browser only.'
)

# What is told of the solutions of a wall: how many cubes are known, of all.
type Progress = Callable[[int, int], None]


def read_web(name: str) -> str:
    """
    Read a file of the page shipped with the library.

    Args:
        name: Its name, with its extension.

    Returns:
        What it holds.

    """
    return (files(__package__) / 'web' / name).read_text(encoding='utf-8')


def fill_template(template: str, values: Mapping[str, str]) -> str:
    """
    Fill the holes of a page, in one go.

    What goes in one is never read for holes: a title may hold anything.

    Args:
        template: The page, its holes named in double braces.
        values: What goes in each of them, already escaped.

    Returns:
        The page.

    """
    return HOLE.sub(lambda hole: values[hole[1]], template)


def web_shaders(programs: Sequence[str]) -> Json:
    """
    Gather the shaders of some programs, each chunk once.

    Args:
        programs: The names of the programs.

    Returns:
        The chunks, and which ones each program is made of, in the order
        ``assemble()`` puts them.

    """
    return {
        'header': HEADERS[GLSL_WEB],
        'chunks': {
            chunk: read_chunk(chunk)
            for name in programs
            for chunks in PROGRAMS[name]
            for chunk in chunks
        },
        'programs': {name: tuple(PROGRAMS[name]) for name in programs},
    }


@dataclass(frozen=True, slots=True)
class WebPlayer:
    """
    One cube of a page, or two of them in a duel.

    ``told`` is what the page is given beside the recording: its title, its
    size and how it runs.
    """

    recording: Recording
    told: dict[str, Json]


@dataclass(frozen=True, slots=True)
class WebPage:
    """
    A page playing one or several cubes.

    ``html`` is the whole of it. A notebook shows it in a frame of its own
    when it is the value of a cell.
    """

    title: str
    players: tuple[WebPlayer, ...]
    plan: Json = None

    @classmethod
    def gather(cls, title: str, pages: Iterable['WebPage']) -> Self:
        """
        Put the cubes of several pages in one, each under its title.

        They are drawn one after the other by the same context, a browser
        giving a page few of them.

        Args:
            title: What the page is called.
            pages: The pages, a plan of theirs being left out.

        Returns:
            The page.

        """
        return cls(
            title, tuple(player for page in pages for player in page.players),
        )

    @property
    def html(self) -> str:
        """
        Write the page.

        Returns:
            Its source, which needs no other file.

        """
        recordings = [player.recording.pack() for player in self.players]
        told = json.dumps({
            'shaders': web_shaders(tuple(dict.fromkeys(
                name
                for player in self.players
                for name in player.recording.programs
            ))),
            'players': [
                {**player.told, 'heading': len(self.players) > 1}
                for player in self.players
            ],
            'lengths': [len(recording) for recording in recordings],
            'plan': self.plan,
        }, separators=(',', ':'), allow_nan=False).encode()

        press = zlib.compressobj(9, wbits=-zlib.MAX_WBITS)
        packed = b''.join((
            press.compress(struct.pack('<I', len(told)) + told),
            *map(press.compress, recordings),
            press.flush(),
        ))

        return fill_template(read_web('page.html'), {
            'title': html.escape(self.title),
            'data': base64.b64encode(packed).decode(),
            'player': read_web('player.js'),
        })

    def write(self, path: str | Path) -> Path:
        """
        Write the page as a file.

        Args:
            path: Where it is written.

        Returns:
            The path written to.

        """
        target = Path(path)
        target.write_text(self.html, encoding='utf-8')

        return target

    def written(self, path: str | Path | None) -> Self:
        """
        Write the page, if anywhere.

        Args:
            path: Where it is written, nowhere when there is none.

        Returns:
            The page itself.

        """
        if path is not None:
            self.write(path)

        return self

    def _repr_html_(self) -> str:  # ruff: ignore[bad-dunder-method-name]
        """
        Show the page in a notebook, apart from the rest of it.

        Returns:
            A frame holding the page.

        """
        return (
            f'<iframe srcdoc="{ html.escape(self.html) }" '
            f'title="{ html.escape(self.title) }" width="100%" '
            f'height="{ FRAME_HEIGHT }" style="border: 0" loading="lazy" '
            'sandbox="allow-scripts"></iframe>'
        )


def running(
        title: str,
        presentation: Presentation,
        playback: Playback,
        options: PageOptions | MosaicPageOptions,
) -> dict[str, Json]:
    """
    Tell a page how its cube runs.

    Args:
        title: What it is called.
        presentation: How its picture is made.
        playback: How it is played.
        options: The options, by name, of which the ones having another
            default in a page are read.

    Returns:
        What the script is told.

    Raises:
        ValueError: When the images are to come at no rate.

    """
    if not playback.frame_rate > 0:
        msg = f'A frame rate must be positive, got { playback.frame_rate }'
        raise ValueError(msg)

    width, height = presentation.size

    if not options.get('image_size'):
        scale = PAGE_SIZE / max(width, height)
        width, height = round(width * scale), round(height * scale)

    return {
        'title': title, 'width': width, 'height': height,
        'loop': playback.loop,
        'hold_start': max(playback.hold_start, 0.0),
        'hold_end': max(playback.hold_end, 0.0),
        # As often as the screen when nothing is said
        'frame_rate': (
            playback.frame_rate if 'frame_rate' in options else 0
        ),
        # A poster is to be looked at: it starts still, and refines
        'autoplay': presentation.quality != POSTER,
        'nearest': CAMERA_MIN_DISTANCE, 'furthest': CAMERA_MAX_DISTANCE,
        'legend': None,
    }


def voice_of(options: PageOptions) -> Voice:
    """
    Tell what the moves of a page sound like, once they are asked to.

    Args:
        options: The options of the page.

    Returns:
        The instrument.

    """
    voice: Voice = land_options(options, {'voice'}).get('voice', DEFAULT_VOICE)

    return voice


def written_legend(legend: Legend | None) -> Json:
    """
    Write what the colors of an overlay stand for.

    Args:
        legend: The legend, if there is an overlay.

    Returns:
        Its texts and its colors.

    """
    if legend is None:
        return None

    unit = f' ({ legend.unit })' if legend.unit else ''

    return {
        'title': f'{ legend.title }{ unit }',
        'low': number_text(legend.low), 'high': number_text(legend.high),
        'ramp': legend.ramp if len(legend.ramp) > 1 else legend.ramp * 2,
    }


def cube_page(
        cube: 'VCube',
        moves: 'Algorithm',
        options: PageOptions,
) -> WebPage:
    """
    Put a cube in a page, still or playing an algorithm.

    Args:
        cube: The cube, already held as it is to be.
        moves: What it plays, nothing when empty.
        options: The options of the page.

    Returns:
        The page.

    """
    presentation = Presentation.from_options(options)
    playback = Playback.from_options(options)
    film = Film.of(cube, moves, presentation, playback)
    title = options.get('title') or str(moves) or NAMELESS
    ahead = film.animation().ahead

    return WebPage(title, (WebPlayer(
        Recording.of(
            lambda reel: [record_film(reel, film)],
            shutter=playback.shutter,
            voice=voice_of(options),
        ),
        {
            **running(title, presentation, playback, options),
            'legend': written_legend(ahead.legend if ahead else None),
            'sides': ({'label': title},),
        },
    ),))


def written_side(side: Contender, late: float) -> Json:
    """
    Write what goes under a side of a duel.

    Args:
        side: The algorithm.
        late: How long the clock waits before it starts.

    Returns:
        Its name, its length and its time.

    """
    count = len(side.moves)

    return {
        'label': side.label, 'time': side.time, 'late': late,
        'count': f'{ count } move{ "" if count == 1 else "s" }',
        'kind': ' estimated' if side.estimated else '',
    }


def duel_page(duel: 'Duel', options: PageOptions) -> WebPage:
    """
    Put two algorithms playing side by side in a page.

    Args:
        duel: The two algorithms.
        options: The options of the page.

    Returns:
        The page.

    """
    presentation = Presentation.from_options(options)
    playback = Playback.from_options(options)
    artist, film = duel.film(options, presentation)
    title = options.get('title') or ' / '.join(duel.labels)
    late = (
        ANTICIPATION * playback.speed if playback.camera == DIRECTOR else 0.0
    )

    return WebPage(title, (WebPlayer(
        Recording.of(
            lambda reel: [record_film(reel, side) for side in film.films],
            shutter=playback.shutter,
            voice=voice_of(options),
        ),
        {
            **running(title, presentation, playback, options),
            'legend': written_legend(artist.legends[0]),
            'sides': tuple(written_side(side, late) for side in film.sides),
        },
    ),))


def say_progress(done: int, total: int) -> None:
    """
    Say how far the solutions of a wall are, on the error output.

    Nothing is said where nobody watches: in a file, in a pipe.

    Args:
        done: How many cubes are known.
        total: How many there are.

    """
    if sys.stderr.isatty():
        sys.stderr.write(
            f'\rSolving: { done } / { total } cubes'
            f'{ "" if done < total else chr(10) }',
        )
        sys.stderr.flush()


def written_plan(
        mosaic: 'Mosaic',
        palette: str,
        progress: Progress,
) -> Json:
    """
    Write how a wall is made, cube after cube.

    Args:
        mosaic: The wall.
        palette: The colors it is painted with.
        progress: What is told of the solutions as they are found.

    Returns:
        Every different face with its moves and its places, and what the
        colors are.

    """
    # ruff: ignore[import-outside-top-level]
    from cubing_algs.vcube import VCube

    columns, rows = mosaic.size
    display = ImageDisplay(VCube(), palette)
    steps = []

    for step in mosaic.assembly():
        steps.append((
            step.face, str(step.solution.algorithm),
            step.solution.is_fallback, step.places,
        ))
        progress(step.done, step.total)

    seen = ''.join(face for row in mosaic.faces for face in row)

    return {
        'columns': columns, 'rows': rows, 'steps': tuple(steps),
        'colors': {
            letter: written_color(display.get_sticker_fill(letter, '1'))
            for letter in FACE_ORDER
        },
        'intro': ASSEMBLY.format(top='U', front='F'),
        # Another wall is another count, even in a file of the same name
        'key': f'cubing-algs-mosaic-{ columns }-{ zlib.crc32(seen.encode()) }',
    }


def written_color(color: str) -> tuple[str, str]:
    """
    Tell what is read over a color.

    Args:
        color: The color, as ``#rrggbb``.

    Returns:
        The color, then black or white.

    """
    red, green, blue = bytes.fromhex(color.removeprefix('#'))
    light = 0.299 * red + 0.587 * green + 0.114 * blue

    return color, '#000000' if light > 110 else '#ffffff'


def mosaic_page(
        mosaic: 'Mosaic',
        options: MosaicPageOptions,
        progress: Progress = say_progress,
) -> WebPage:
    """
    Put a wall of cubes in a page, with the plan to make it.

    Args:
        mosaic: The wall.
        options: The options of the page.
        progress: What is told of the solutions as they are found.

    Returns:
        The page.

    """
    presentation = mosaic.presentation(options)
    playback = Playback(speed=options.get('speed') or 1.0)
    columns, rows = mosaic.size
    title = options.get('title') or f'Mosaic of { columns } x { rows } cubes'
    width, height = presentation.size

    def write(reel: Reel) -> list[View]:
        """
        Write the wall.

        Returns:
            What the page shows of it, alone.

        """
        return [record_scene(
            reel, presentation.scene(mosaic.faces),
            presentation.framed(width / height), presentation, playback,
        )]

    return WebPage(
        title,
        (WebPlayer(Recording.of(write), {
            **running(title, presentation, playback, options),
            'sides': ({'label': title},),
        }),),
        written_plan(mosaic, presentation.colors, progress),
    )

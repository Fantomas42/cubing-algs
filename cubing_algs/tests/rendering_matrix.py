"""
Every output of the 3D rendering, and the options to try them with.

A library where an option works in one output and not in another is what
the tests built on this module forbid. An output is registered once, in
``OUTPUTS``. The options naming their values in a registry are the axes
of the matrix, read from ``OPTIONS``: a value added to a registry is
tried in every output with nothing to write here. The numbers worth
trying along with them are in ``NUMBERS``.

Trying every combination is out of reach, so that ``pairwise()`` picks a
few of them in which any two values of two axes meet at least once:
that is where most of the defects of a combination are.
"""
import io
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence
from contextlib import redirect_stdout
from dataclasses import dataclass
from itertools import combinations
from itertools import product
from pathlib import Path
from typing import Any
from typing import cast

from cubing_algs.cli import main
from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.duel_viewer import DuelViewer
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.mosaic_viewer import MosaicViewer
from cubing_algs.display.gl.seal import identicon
from cubing_algs.display.gl.viewer import Stage
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import FingerprintOptions
from cubing_algs.display.options import MosaicOptions
from cubing_algs.display.options import MosaicWindowOptions
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import StripOptions
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import option_names
from cubing_algs.parsing import parse_moves
from cubing_algs.vcube import VCube

# Side of the images of the matrix, in pixels.
SMALL = 64

SCRAMBLE = "R U R' U' F' L F R"

# What is animated: a face, then a slice, in few images.
MOVES = 'R M'
PACE = 12.5

# The same end another way, for a duel, and the text of a seal.
SAME_MOVES = 'M R'
SEALED = 'cubing-algs'

type Options = dict[str, Any]

# Two values of two options, each with its name.
type Pairing = frozenset[tuple[str, Any]]

# The faces of a wall, and the side of the photo of another, in pixels.
WALL = (('UURRFFDDL', 'BLBLULRFD'),)
PHOTO = 6

# Values to try of the options no registry names, the default first.
NUMBERS: dict[str, list[Any]] = {
    'shutter': [0.0, 0.5], 'speed': [1.0, 2.0], 'trails': ['', 'R U'],
    'columns': [4, 1],
}


@dataclass(frozen=True, slots=True)
class Output:
    """
    One way out of the 3D rendering.

    ``kind`` is the ``TypedDict`` of the options it takes, and ``draw``
    makes it at ``SMALL`` pixels with the options given, writing in the
    directory given if it needs one, and gives back the bytes made.
    ``chosen`` tells that it picks options by itself, where the others
    draw the defaults of the library. ``relayed`` tells that it hands its
    options to another output, which is where they meet in pairs: every
    value is tried once there, and no more. ``refused`` are the values it
    takes one at a time, and says so when it is given both.
    """

    name: str
    kind: type
    draw: Callable[[Options, Path], bytes]
    chosen: bool = False
    relayed: bool = False
    refused: frozenset[Pairing] = frozenset()

    def combinations(self) -> list[Options]:
        """
        Pick the options to try it with.

        Returns:
            The combinations, one value per axis each.

        """
        axes = axes_of(self.kind)

        if not self.relayed:
            return pairwise(axes, self.refused)

        picked = [
            {
                name: values[number % len(values)]
                for name, values in axes.items()
            }
            for number in range(max(map(len, axes.values())))
        ]

        for options in picked:
            for pairing in self.refused:
                if pairing <= options.items():
                    name = min(name for name, _ in pairing)
                    options[name] = axes[name][0]

        return picked


def scrambled() -> VCube:
    """
    Build the cube every output draws.

    Returns:
        A cube on which every face shows several colors.

    """
    cube = VCube()
    cube.rotate(SCRAMBLE)

    return cube


def written(directory: Path) -> bytes:
    """
    Read what an animation wrote, a file or a series of PNG frames.

    Args:
        directory: Where it was written, and nothing else.

    Returns:
        The bytes of every file, in order.

    """
    return b''.join(path.read_bytes() for path in sorted(directory.iterdir()))


def draw_render(options: Options, _directory: Path) -> bytes:
    """
    Draw a still image.

    Returns:
        The bytes of the PNG.

    """
    return scrambled().render(**{'image_size': SMALL, **options})


def draw_fingerprint(options: Options, _directory: Path) -> bytes:
    """
    Draw the trails of an algorithm alone.

    Returns:
        The bytes of the PNG.

    """
    return parse_moves(MOVES).fingerprint(**{'image_size': SMALL, **options})


def draw_animate(options: Options, directory: Path) -> bytes:
    """
    Write an animation, as a WebP where the command line makes a GIF.

    Returns:
        The bytes of the files written.

    """
    scrambled().animate(
        MOVES, directory / 'moves.webp',
        **{'image_size': SMALL, 'frame_rate': PACE, **options},
    )

    return written(directory)


def draw_strip(options: Options, _directory: Path) -> bytes:
    """
    Draw every move of an algorithm.

    Returns:
        The bytes of the PNG.

    """
    return scrambled().strip(MOVES, **{'image_size': SMALL, **options})


def opposed() -> Duel:
    """
    Oppose two algorithms leaving the cube the same way.

    Returns:
        The duel.

    """
    return Duel(scrambled(), MOVES, SAME_MOVES)


def draw_duel(options: Options, _directory: Path) -> bytes:
    """
    Draw two cubes side by side.

    Returns:
        The bytes of the PNG.

    """
    return opposed().render(**{'image_size': SMALL, **options})


def draw_duel_animate(options: Options, directory: Path) -> bytes:
    """
    Write two algorithms playing at once.

    Returns:
        The bytes of the files written.

    """
    opposed().animate(
        directory / 'duel.webp',
        **{
            'image_size': SMALL, 'frame_rate': PACE, 'move_duration': 0.16,
            **options,
        },
    )

    return written(directory)


def draw_duel_window(options: Options, directory: Path) -> bytes:
    """
    Draw the frame the window of a duel shows while both sides turn.

    Returns:
        The bytes of a screenshot.

    """
    viewer = DuelViewer(
        opposed(), cast('WindowOptions', {'image_size': SMALL, **options}),
    )

    return shown(viewer, viewer.late, directory)


def draw_identicon(options: Options, _directory: Path) -> bytes:
    """
    Draw the seal of a text.

    Returns:
        The bytes of the PNG.

    """
    return identicon(SEALED).render(**{'image_size': SMALL, **options})


def draw_mosaic(options: Options, _directory: Path) -> bytes:
    """
    Draw a wall of cubes.

    Returns:
        The bytes of the PNG.

    """
    return Mosaic(WALL).render(**{'image_size': SMALL, **options})


def draw_mosaic_window(options: Options, directory: Path) -> bytes:
    """
    Draw the frame the window of a wall shows after a while.

    Returns:
        The bytes of a screenshot.

    """
    viewer = MosaicViewer(
        Mosaic(WALL),
        cast('MosaicWindowOptions', {'image_size': SMALL, **options}),
    )

    return shown(viewer, 0.0, directory)


def draw_command_mosaic(options: Options, directory: Path) -> bytes:
    """
    Draw a photo with cubes from the command line.

    Returns:
        The bytes of the PNG.

    """
    photo = directory / 'photo.png'
    photo.write_bytes(encode_png(
        bytes(
            channel
            for number in range(PHOTO ** 2)
            for channel in (40 * number % 256, 9 * number % 256, 90, 255)
        ),
        (PHOTO, PHOTO),
    ))
    run_command(
        'mosaic', str(photo), '--width', '2',
        '--render', str(directory / 'mosaic.png'), *arguments(options),
    )
    photo.unlink()

    return written(directory)


def shown(viewer: Viewer, start: float, directory: Path) -> bytes:
    """
    Draw what a viewer shows in the middle of its first move.

    No window is opened: a viewer is drawn by whoever hosts it, and the
    host is here a context without a screen.

    Args:
        viewer: The viewer.
        start: When its first move starts, in seconds.
        directory: Where the screenshot is written.

    Returns:
        The bytes of the screenshot.

    """
    context = create_standalone_context()

    try:
        viewer.attach(
            Stage.attach(context, viewer.geometry, viewer.window_size),
        )
        viewer.advance(start)
        viewer.advance(viewer.duration / 2)

        with redirect_stdout(io.StringIO()):
            path = viewer.screenshot(directory / 'window.png')

        viewer.detach()
    finally:
        context.release()

    return path.read_bytes()


def draw_window(options: Options, directory: Path) -> bytes:
    """
    Draw the frame a window shows in the middle of a move.

    Returns:
        The bytes of a screenshot.

    """
    viewer = Viewer.from_options(
        scrambled(),
        cast('WindowOptions', {'image_size': SMALL, **options}),
    )
    # A move starts on the frame it arrives on: half of it is the next
    viewer.push('R')

    return shown(viewer, 0.0, directory)


def arguments(options: Options) -> list[str]:
    """
    Write options the way a command line takes them.

    Args:
        options: The options, their values given by name.

    Returns:
        The arguments.

    """
    return [
        part
        for name, value in {'image_size': SMALL, **options}.items()
        for part in (f'--{ name.replace("_", "-") }', str(value))
    ]


def run_command(*args: str) -> None:
    """
    Run a command line, and hold it to its success.

    Args:
        args: The arguments.

    Raises:
        RuntimeError: When the command fails.

    """
    with redirect_stdout(io.StringIO()):
        code = main(args)

    if code:
        msg = f'The command failed: { " ".join(args) }'
        raise RuntimeError(msg)


def draw_command_render(options: Options, directory: Path) -> bytes:
    """
    Draw a still image from the command line.

    Returns:
        The bytes of the PNG.

    """
    run_command(
        'apply', SCRAMBLE, '--render', str(directory / 'cube.png'),
        *arguments(options),
    )

    return written(directory)


def draw_command_fingerprint(options: Options, directory: Path) -> bytes:
    """
    Draw the trails of an algorithm from the command line.

    Returns:
        The bytes of the PNG.

    """
    run_command(
        'fingerprint', MOVES, '--out', str(directory / 'moves.png'),
        *arguments(options),
    )

    return written(directory)


def draw_command_animate(options: Options, directory: Path) -> bytes:
    """
    Write an animation from the command line.

    Returns:
        The bytes of the files written.

    """
    run_command(
        'animate', MOVES, '--setup', SCRAMBLE,
        '--out', str(directory / 'moves.gif'), '--frame-rate', str(PACE),
        *arguments(options),
    )

    return written(directory)


def draw_command_strip(options: Options, directory: Path) -> bytes:
    """
    Draw every move of an algorithm from the command line.

    Returns:
        The bytes of the PNG.

    """
    run_command(
        'strip', MOVES, '--setup', SCRAMBLE,
        '--out', str(directory / 'moves.png'), *arguments(options),
    )

    return written(directory)


def draw_command_duel(options: Options, directory: Path) -> bytes:
    """
    Draw two cubes side by side from the command line.

    Returns:
        The bytes of the PNG.

    """
    run_command(
        'duel', MOVES, SAME_MOVES, '--setup', SCRAMBLE,
        '--render', str(directory / 'duel.png'), *arguments(options),
    )

    return written(directory)


def draw_command_identicon(options: Options, directory: Path) -> bytes:
    """
    Draw the seal of a text from the command line.

    Returns:
        The bytes of the PNG.

    """
    run_command(
        'identicon', SEALED, '--render', str(directory / 'seal.png'),
        *arguments(options),
    )

    return written(directory)


# The light is not followed on a wall whose cubes are bent.
BENT_POSTERS: frozenset[Pairing] = frozenset(
    frozenset({('quality', 'poster'), ('shape', shape)})
    for shape in ('pillow', 'twisted')
)

# Every output there is. A new one is added here, and nowhere else, to
# be tried with everything.
OUTPUTS: tuple[Output, ...] = (
    Output('render', PictureOptions, draw_render),
    Output('fingerprint', FingerprintOptions, draw_fingerprint),
    Output('animate', AnimationOptions, draw_animate),
    Output('window', WindowOptions, draw_window),
    Output('command render', PictureOptions, draw_command_render),
    Output(
        'command fingerprint', FingerprintOptions, draw_command_fingerprint,
    ),
    Output(
        'command animate', AnimationOptions, draw_command_animate,
    ),
    Output('strip', StripOptions, draw_strip),
    Output('duel', PictureOptions, draw_duel),
    Output(
        'duel animate', AnimationOptions, draw_duel_animate, relayed=True,
    ),
    Output('duel window', WindowOptions, draw_duel_window),
    Output(
        'identicon', PictureOptions, draw_identicon,
        chosen=True, relayed=True,
    ),
    Output('mosaic', MosaicOptions, draw_mosaic, refused=BENT_POSTERS),
    Output(
        'mosaic window', MosaicWindowOptions, draw_mosaic_window,
        refused=BENT_POSTERS,
    ),
    Output(
        'command mosaic', MosaicOptions, draw_command_mosaic,
        relayed=True, refused=BENT_POSTERS,
    ),
    Output('command strip', StripOptions, draw_command_strip, relayed=True),
    Output('command duel', PictureOptions, draw_command_duel, relayed=True),
    Output(
        'command identicon', PictureOptions, draw_command_identicon,
        chosen=True, relayed=True,
    ),
)


def axes_of(kind: type) -> dict[str, list[Any]]:
    """
    List the axes an output varies along.

    Args:
        kind: The ``TypedDict`` of its options.

    Returns:
        The names of the values of every option having a registry, and
        the values of ``NUMBERS``.

    """
    return {
        name: list(OPTIONS[name].values) or NUMBERS[name]
        for name in option_names(kind)
        if OPTIONS[name].values or name in NUMBERS
    }


def pairwise(
        axes: Mapping[str, Sequence[Any]],
        refused: frozenset[Pairing] = frozenset(),
) -> list[Options]:
    """
    Pick combinations in which every two values meet at least once.

    Greedy: a combination starts from a pair not met yet, and each other
    axis then takes the value meeting the most new pairs. Nothing is
    drawn at random, so the same axes always give the same combinations.

    Args:
        axes: The values of every axis, by name.
        refused: The pairs which are not to meet.

    Returns:
        The combinations, one value per axis each.

    """
    if len(axes) < 2:
        return [
            dict(zip(axes, values, strict=True))
            for values in product(*axes.values())
        ]

    # Ordered, where a set would change the combinations at every run
    missing = dict.fromkeys(
        frozenset({(first, one), (second, other)})
        for first, second in combinations(axes, 2)
        for one, other in product(axes[first], axes[second])
        if frozenset({(first, one), (second, other)}) not in refused
    )
    picked: list[Options] = []

    while missing:
        chosen = dict(next(iter(missing)))

        for name, values in axes.items():
            if name in chosen:
                continue

            allowed = [
                value for value in values
                if not any(
                    frozenset({(name, value), pair}) in refused
                    for pair in chosen.items()
                )
            ]
            met = [
                sum(
                    frozenset({(name, value), pair}) in missing
                    for pair in chosen.items()
                )
                for value in allowed
            ]
            chosen[name] = allowed[met.index(max(met))]

        for pair in combinations(chosen.items(), 2):
            missing.pop(frozenset(pair), None)

        picked.append({name: chosen[name] for name in axes})

    return picked

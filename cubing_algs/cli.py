"""
Command line interface for cubing_algs.

Exposes the most common library operations as subcommands of
``python -m cubing_algs``:

- ``parse``: validate and normalize an algorithm
- ``metrics``: compute algorithm metrics (HTM, QTM, STM, ...)
- ``apply``: apply an algorithm on a virtual cube and display it
- ``animate``: write an algorithm playing on a cube as a WebP or a GIF
- ``wav``: write an algorithm as a tune
- ``fingerprint``: draw the way the stickers take through an algorithm
- ``strip``: draw every move of an algorithm, one after the other
- ``duel``: play two algorithms side by side
- ``identicon``: draw the cube standing for a text
- ``mosaic``: draw a photo with a wall of cubes
- ``showroom``: walk through every 3D look, in a window or on a page
- ``transform``: apply named transforms to an algorithm
- ``compress``: rewrite an algorithm in commutator/conjugate notation
- ``highlight``: tell what the moves of an algorithm are there for, in color
- ``cases``: list case collections or the cases of a collection
- ``case``: show the details of a single case
- ``families``: sort the algorithms of a case by what they do to the pieces
- ``info``: export the complete analysis of an algorithm as JSON

``apply``, ``case``, ``duel``, ``identicon`` and ``mosaic`` draw on the GPU
rendering backend, which the ``opengl`` extra ships: ``--view`` opens an
interactive window, ``--render`` writes a PNG and ``--terminal`` shows the
cube where the text goes, playing in ``animate`` and in ``duel``. They say so
plainly when the extra is missing. ``--model`` writes a 3D object, still in
``apply`` and in ``identicon``, playing in ``animate`` and in ``case``, and
only needs the extra for the materials something is drawn in.
"""
import argparse
import json
import logging
import re
import sys
import textwrap
import warnings
from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Sequence
from itertools import zip_longest
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Any
from typing import TypedDict

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import CubeDisplayMask
from cubing_algs.annotations import CubeOrientation
from cubing_algs.cases import CaseFamilies
from cubing_algs.cases import Family
from cubing_algs.cases import find_shared_families
from cubing_algs.cases import get_case
from cubing_algs.cases import get_collection
from cubing_algs.cases import list_collections
from cubing_algs.cases import sort_case
from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.constants import ORIENTATION_FACE_MOVES
from cubing_algs.display.exhibit import COMMAND
from cubing_algs.display.exhibit import SEXY
from cubing_algs.display.files import check_destination
from cubing_algs.display.files import write_file
from cubing_algs.display.highlight import highlight_notation
from cubing_algs.display.highlight import role_legend
from cubing_algs.display.highlight import trigger_legend
from cubing_algs.display.lenses import Lens
from cubing_algs.display.mode import MODE_CONFIGS
from cubing_algs.display.options import MOSAIC_WIDTH
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import FingerprintOptions
from cubing_algs.display.options import ModelOptions
from cubing_algs.display.options import MosaicOptions
from cubing_algs.display.options import MosaicPageOptions
from cubing_algs.display.options import MosaicWindowOptions
from cubing_algs.display.options import PageOptions
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import PlayOptions
from cubing_algs.display.options import SoundOptions
from cubing_algs.display.options import StillModelOptions
from cubing_algs.display.options import StripOptions
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import option_names
from cubing_algs.display.palettes import PALETTES
from cubing_algs.display.slot_map import draw_slot_map
from cubing_algs.exceptions import CubingAlgsError
from cubing_algs.exceptions import InvalidOrientationError
from cubing_algs.exceptions import MosaicError
from cubing_algs.parsing import parse_moves
from cubing_algs.structure import compress
from cubing_algs.transform.auf import remove_auf_moves
from cubing_algs.transform.invert import invert_moves
from cubing_algs.transform.size import compress_moves
from cubing_algs.transform.size import expand_moves
from cubing_algs.transform.symmetry import symmetry_m_moves
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.gl.duel import Duel
    from cubing_algs.display.gl.seal import Identicon

TRANSFORMS: dict[str, Callable[[Algorithm], Algorithm]] = {
    'compress': compress_moves,
    'expand': expand_moves,
    'invert': invert_moves,
    'mirror': symmetry_m_moves,
    'remove-auf': remove_auf_moves,
}

# The arguments naming a file to write, in every subcommand.
FILE_ARGUMENTS = ('render', 'animate', 'model', 'html', 'out', 'sheet')

# Where every look is shown, for who has no GPU nor window to see them.
GUIDE = (
    'https://github.com/Fantomas42/cubing-algs/blob/develop/docs/rendering.md'
)

# What is written under the help of each subcommand drawing something, to be
# copied as it is: the tests run every one of them.
EXAMPLES: dict[str, tuple[str, ...]] = {
    'apply': (
        'apply "R U R\' U\'" --render cube.png',
        (
            'apply "R U R\' U\'" --render lava.png --material lava '
            '--shape pillow --scenery night'
        ),
        (
            'apply "R U R\' U\'" --render oll.png --mode oll --size 5 '
            '--image-size 256'
        ),
        (
            'apply "" --render poster.png --material glass --scenery day '
            '--quality poster --image-size 128'
        ),
        'apply "R U R\' U\'" --render heat.png --overlay mobility',
        'apply "R U R\' U\'" --view --drawing comic --feel spring',
        'apply "R U R\' U\'" --terminal --scenery rose',
        'apply "R U R\' U\'" --model cube.glb --material metal',
    ),
    'animate': (
        'animate "R U R\' U\'" --out sexy.webp',
        'animate "R U R\' U\'" --out sexy.gif --scenery day --speed 0.5',
        (
            'animate "R U R\' U\'" --out film.webp --camera director '
            '--feel magnetic --shutter 0.5 --image-size 256'
        ),
        'animate "R U R\' U\'" --terminal --speed 2',
        'animate "R U R\' U\'" --model sexy.glb',
        (
            'animate "R U R\' U\'" --html sexy.html --drawing blueprint '
            '--voice glass'
        ),
    ),
    'wav': ('wav "R U R\' U\'" --out sexy.wav --voice glass',),
    'fingerprint': (
        'fingerprint "R U R\' U\'" --out fingerprint.png --scenery night',
    ),
    'strip': (
        'strip "R U R\' U\'" --out strip.png --columns 2',
        (
            'strip "R U R\' U\'" --out heat.png --overlay mobility '
            '--drawing comic --scenery rose'
        ),
    ),
    'duel': (
        'duel "R L" "L R" --labels Left Right --animate duel.webp',
        'duel "R L" "L R" --view --material glass',
    ),
    'identicon': (
        'identicon cubing-algs --render seal.png',
        'identicon cubing-algs --animate seal.webp --image-size 128',
    ),
    'mosaic': (
        'mosaic photo.png --width 12 --render wall.png',
        'mosaic photo.png --width 12 --html plan.html',
    ),
    'showroom': (
        'showroom',
        'showroom "Rw U 3Rw\'" --size 5',
        'showroom --sheet showroom.html',
    ),
    'case': (
        'case OLL 27 --render oll27.png --palette pastel',
        'case OLL 27 --animate oll27.webp',
    ),
}

# What colors a cube in the terminal, and takes no room there.
ANSI_CODES = re.compile(r'\x1b\[[\d;]*m')

# The steps whose cases are all on the last layer, seen from above.
LAST_LAYER_STEPS = frozenset({'OLL', 'PLL'})

# Nested analysis blocks of Algorithm.to_dict(); the overview scalars
# surrounding them are always emitted as the algorithm identity header.
INFO_SECTIONS: tuple[str, ...] = (
    'metrics',
    'ergonomics',
    'structure',
    'memory',
    'impacts',
)


class TerminalOptions(TypedDict, total=False):
    """The rendering options the terminal reads as well."""

    mode: str
    mask: CubeDisplayMask
    orientation: CubeOrientation
    palette: str


def output(text: str) -> None:
    """Write a line to standard output."""
    sys.stdout.write(text + '\n')


def colored(algorithm: Algorithm | str, *, aufs: bool = True) -> str:
    """
    Write an algorithm with its syntax colored, if a terminal reads it.

    Args:
        algorithm: The algorithm, or its commutator notation.
        aufs: Whether the U moves of both ends of an algorithm are
            adjustments.

    Returns:
        The text to write, without any color in a file or a pipe.

    """
    if not sys.stdout.isatty():
        return str(algorithm)
    if isinstance(algorithm, str):
        return highlight_notation(algorithm)

    return algorithm.highlight(aufs=aufs)


def output_legend(algorithms: Iterable[Algorithm]) -> None:
    """
    Name the triggers colored in the algorithms, if a terminal reads it.

    Args:
        algorithms: The algorithms that were written.

    """
    legend = trigger_legend(algorithms) if sys.stdout.isatty() else []

    if legend:
        output('\nTriggers:')
        for line in legend:
            output(f'  { line }')


def given_options(
        args: argparse.Namespace,
        kind: type,
) -> dict[str, Any]:
    """
    Read the 3D rendering options the command line gives to an output.

    Only what was typed is handed over, so that the defaults stay the
    ones of the library. The orientation is left out: the cube is turned
    by ``hold_cube()`` before anything is played on it.

    Args:
        args: The parsed command line.
        kind: The ``TypedDict`` of the output.

    Returns:
        The options, by name.

    """
    return {
        name: getattr(args, name)
        for name in option_names(kind)
        if name in args and name != 'orientation'
    }


def warn_unread_options(args: argparse.Namespace, *kinds: type) -> None:
    """
    Say which options no output of the command reads.

    One command draws in several ways, and an option of one of them
    means nothing to the others: said on the error output rather than
    refused, a script being free to pass more than it needs.

    Args:
        args: The parsed command line.
        kinds: The ``TypedDict`` of every output the command makes.

    """
    read = {name for kind in kinds for name in option_names(kind)}

    unread = [
        f'--{ name.replace("_", "-") }'
        for name in OPTIONS
        if name in args and name not in read
    ]

    if unread:
        sys.stderr.write(
            f'Warning: without effect here: { ", ".join(unread) }\n',
        )


def hold_cube(cube: VCube, orientation: CubeOrientation) -> None:
    """
    Turn a cube the way it is held, before anything is played on it.

    An orientation says how the cube is held while the algorithm is
    played, not how the result is looked at: its rotations therefore
    come first, so that ``R`` turns the face on the right of whoever
    holds it. The backends are then handed an already turned cube, and
    no orientation of their own.

    Args:
        cube: The cube to turn, in place.
        orientation: The top and front faces, e.g. ``DF``.

    Raises:
        InvalidOrientationError: If the orientation is not one of the 24.

    """
    if not orientation:
        return

    try:
        moves = ORIENTATION_FACE_MOVES[orientation]
    except KeyError as error:
        msg = f'Invalid orientation "{ orientation }"'
        raise InvalidOrientationError(msg) from error

    if moves:
        cube.rotate(parse_moves(moves))


def setup_cube(args: argparse.Namespace) -> VCube:
    """
    Build the cube a subcommand plays its algorithm on.

    The cube is turned the way ``--orientation`` says it is held before
    ``--setup`` is played on it, so that the setup is made from there.

    Args:
        args: The parsed command line, holding the size, the orientation
            and the setup moves.

    Returns:
        The cube, held and set up, ready for the algorithm.

    """
    cube = VCube(size=args.size)

    hold_cube(cube, getattr(args, 'orientation', ''))

    if args.setup:
        cube.rotate(parse_moves(args.setup, trust_input=False))

    return cube


def view_cube(
        cube: VCube,
        args: argparse.Namespace,
) -> None:
    """
    Open an interactive window on a cube.

    Args:
        cube: The cube to show, already turned the way it is held.
        args: The parsed command line, holding the display options.

    """
    cube.view(**given_options(args, WindowOptions))


def render_cube(
        cube: VCube,
        args: argparse.Namespace,
) -> None:
    """
    Write a PNG of a cube where the command line asks for it.

    Args:
        cube: The cube to draw, already turned the way it is held.
        args: The parsed command line, holding the target and the
            display options.

    """
    path = write_file(
        args.render, cube.render(**given_options(args, PictureOptions)),
    )

    output(f'Rendered: { path }')


def animate_cube(
        cube: VCube,
        moves: Algorithm,
        args: argparse.Namespace,
) -> None:
    """
    Write an algorithm playing on a cube where the command line says.

    Args:
        cube: The cube to play the algorithm on, already turned the way
            it is held.
        moves: The algorithm to play.
        args: The parsed command line, holding the target and the
            display options.

    """
    say_animated(cube.animate(
        moves, args.animate, **given_options(args, AnimationOptions),
    ))


def say_animated(written: Sequence[Path]) -> None:
    """
    Say where an animation landed.

    Args:
        written: The paths written to.

    """
    if len(written) == 1:
        output(f'Animated: { written[0] }')
        return

    # Without Pillow around, a whole series of frames comes out rather
    # than a file: naming every one of them would bury the point.
    output(
        f'Animated: { len(written) } frames, '
        f'{ written[0] } to { written[-1] }',
    )


def show_cube(cube: VCube, args: argparse.Namespace) -> None:
    """
    Show a cube in 3D in the terminal.

    Args:
        cube: The cube to show, already turned the way it is held.
        args: The parsed command line, holding the display options.

    """
    cube.show_3d(**given_options(args, PictureOptions))


def write_model(
        cube: VCube,
        moves: Algorithm,
        args: argparse.Namespace,
        kind: type = ModelOptions,
) -> None:
    """
    Write a cube as a 3D object where the command line says.

    Args:
        cube: The cube, already turned the way it is held.
        moves: The algorithm it plays, if any.
        args: The parsed command line, holding the target and the
            display options.
        kind: The ``TypedDict`` of the object.

    """
    path = cube.to_model(args.model, moves, **given_options(args, kind))

    output(f'Model: { path }')


def write_page(
        cube: VCube,
        moves: Algorithm,
        args: argparse.Namespace,
) -> None:
    """
    Put a cube in a web page where the command line says.

    Args:
        cube: The cube, already turned the way it is held.
        moves: The algorithm it plays, if any.
        args: The parsed command line, holding the target and the
            display options.

    """
    cube.to_html(args.html, moves, **given_options(args, PageOptions))

    output(f'Page: { args.html }')


def requested_kinds(
        args: argparse.Namespace,
        **own: type,
) -> list[type]:
    """
    Tell what a command drawing a cube reads its options for.

    Args:
        args: The parsed command line, holding the outputs asked for.
        own: The ``TypedDict`` of the outputs the command does not make as
            the others do.

    Returns:
        The ``TypedDict`` of every 3D rendering asked for.

    """
    kinds: dict[str, type] = {
        'render': PictureOptions,
        'animate': AnimationOptions,
        'view': WindowOptions,
        'terminal': PictureOptions,
        'model': StillModelOptions,
        'html': PageOptions,
        **own,
    }

    return [
        kind for name, kind in kinds.items() if getattr(args, name, None)
    ]


def run_parse(args: argparse.Namespace) -> int:
    """
    Validate and normalize an algorithm string.

    Returns:
        Process exit code.

    """
    algo = parse_moves(args.moves, trust_input=False)
    output(colored(algo))
    return 0


def run_metrics(args: argparse.Namespace) -> int:
    """
    Compute and display the metrics of an algorithm.

    Returns:
        Process exit code.

    """
    algo = parse_moves(args.moves, trust_input=False)
    metrics = algo.metrics

    output(f'htm:         { metrics.htm }')
    output(f'qtm:         { metrics.qtm }')
    output(f'stm:         { metrics.stm }')
    output(f'etm:         { metrics.etm }')
    output(f'qstm:        { metrics.qstm }')
    output(f'rtm:         { metrics.rtm }')
    output(f'rotations:   { metrics.rotations }')
    output(f'outer_moves: { metrics.outer_moves }')
    output(f'inner_moves: { metrics.inner_moves }')
    output(f'pauses:      { metrics.pauses }')
    output(f'generators:  { " ".join(metrics.generators) }')
    return 0


def run_apply(args: argparse.Namespace) -> int:
    """
    Apply an algorithm on a solved cube and display the result.

    The cube goes to the terminal, unless ``--render``, ``--view``,
    ``--terminal``, ``--model`` or ``--html`` asks for it in 3D instead. It
    is first turned the way ``--orientation`` says it is held, so that both
    the setup and the algorithm are played from there.

    Returns:
        Process exit code.

    """
    cube = setup_cube(args)

    cube.rotate(parse_moves(args.moves, trust_input=False))

    kinds = requested_kinds(args)
    warn_unread_options(args, *(kinds or [TerminalOptions]))

    if args.render:
        render_cube(cube, args)
    if args.model:
        write_model(cube, Algorithm(), args, StillModelOptions)
    if args.html:
        write_page(cube, Algorithm(), args)
    if args.terminal:
        show_cube(cube, args)
    if args.view:
        view_cube(cube, args)
    if not kinds:
        sys.stdout.write(
            cube.display(**given_options(args, TerminalOptions)),
        )

    if args.state:
        output(f'Facelets: { cube.state }')
        output(f'Solved:   { "yes" if cube.is_solved else "no" }')

    return 0


def run_animate(args: argparse.Namespace) -> int:
    """
    Write an algorithm playing on a cube as an animation.

    A WebP or a GIF is written, as the extension says, when Pillow is
    around, a numbered PNG frame per image otherwise. ``--model`` writes
    a 3D object playing it, ``--html`` a web page, and ``--terminal`` plays
    it here. The cube is first turned the way ``--orientation`` says it is
    held, so that both the setup and the algorithm are played from there.

    Returns:
        Process exit code.

    """
    kinds = requested_kinds(args, terminal=PlayOptions, model=ModelOptions)

    if not kinds:
        sys.stderr.write(
            'Error: one of --out, --model, --html and --terminal is '
            'required\n',
        )
        return 2

    cube = setup_cube(args)
    moves = parse_moves(args.moves, trust_input=False)

    warn_unread_options(args, *kinds)

    if args.animate:
        animate_cube(cube, moves, args)
    if args.model:
        write_model(cube, moves, args)
    if args.html:
        write_page(cube, moves, args)
    if args.terminal:
        cube.play_3d(moves, **given_options(args, PlayOptions))

    return 0


def run_wav(args: argparse.Namespace) -> int:
    """
    Write an algorithm as a tune.

    Returns:
        Process exit code.

    """
    path = parse_moves(args.moves, trust_input=False).to_wav(
        args.out, **given_options(args, SoundOptions),
    )

    output(f'Sound: { path }')

    return 0


def run_fingerprint(args: argparse.Namespace) -> int:
    """
    Draw the trails of an algorithm repeated until they close, as a PNG.

    What was cut for being too long is said on the error output.

    Returns:
        Process exit code.

    """
    algo = parse_moves(args.moves, trust_input=False)

    options = given_options(args, FingerprintOptions)

    if orientation := getattr(args, 'orientation', ''):
        options['orientation'] = orientation

    with warnings.catch_warnings(record=True) as cuts:
        warnings.simplefilter('always', UserWarning)
        image = algo.fingerprint(args.size, **options)

    path = write_file(args.out, image)

    for cut in cuts:
        sys.stderr.write(f'Warning: { cut.message }\n')

    output(f'Fingerprint: { path }')

    return 0


def run_strip(args: argparse.Namespace) -> int:
    """
    Draw every move of an algorithm, one after the other, as a PNG.

    Returns:
        Process exit code.

    """
    image = setup_cube(args).strip(
        parse_moves(args.moves, trust_input=False),
        **given_options(args, StripOptions),
    )

    path = write_file(args.out, image)

    output(f'Strip: { path }')

    return 0


def draw_outputs(
        drawn: 'Duel | Identicon',
        args: argparse.Namespace,
        **own: str,
) -> None:
    """
    Make the pictures the command line asks for.

    Args:
        drawn: What is drawn.
        args: The parsed command line, holding the outputs asked for and
            their options.
        own: Options to add to the ones read from it.

    """
    if args.render:
        path = write_file(args.render, drawn.render(
            **{**given_options(args, PictureOptions), **own},
        ))
        output(f'Rendered: { path }')

    if args.animate:
        say_animated(drawn.animate(
            args.animate, **{**given_options(args, AnimationOptions), **own},
        ))

    if args.html:
        drawn.to_html(
            args.html, **{**given_options(args, PageOptions), **own},
        )
        output(f'Page: { args.html }')

    if args.view:
        drawn.view(**{**given_options(args, WindowOptions), **own})


def run_duel(args: argparse.Namespace) -> int:
    """
    Play two algorithms side by side, or tell how they compare.

    Returns:
        Process exit code.

    """
    # ruff: ignore[import-outside-top-level]
    from cubing_algs.display.gl.duel import Duel

    duel = Duel(
        setup_cube(args),
        parse_moves(args.first, trust_input=False),
        parse_moves(args.second, trust_input=False),
        labels=args.labels and tuple(args.labels),
        check=not args.any_end,
    )

    for side in duel.contenders():
        label = side.label if args.labels else colored(side.label)
        output(
            f'{ label }: { len(side.moves) } moves, '
            f'{ side.time:.2f} s estimated',
        )

    warn_unread_options(args, *requested_kinds(args, terminal=PlayOptions))
    draw_outputs(duel, args)

    if args.terminal:
        duel.play_3d(**given_options(args, PlayOptions))

    return 0


def run_identicon(args: argparse.Namespace) -> int:
    """
    Draw the cube standing for a text, or tell what it is made of.

    Returns:
        Process exit code.

    """
    # ruff: ignore[import-outside-top-level]
    from cubing_algs.display.gl.seal import identicon

    seal = identicon(args.text)
    orientation = getattr(args, 'orientation', '')

    output(f'Algorithm: { colored(seal.algorithm, aufs=False) }')

    for name, value in seal.options.items():
        output(f'{ name.capitalize() }: { value }')

    held = {'orientation': orientation} if orientation else {}

    warn_unread_options(args, *requested_kinds(args))
    draw_outputs(seal, args, **held)

    if args.model:
        path = seal.to_model(
            args.model, **{**given_options(args, StillModelOptions), **held},
        )
        output(f'Model: { path }')

    if args.terminal:
        seal.show_3d(**{**given_options(args, PictureOptions), **held})

    return 0


def run_mosaic(args: argparse.Namespace) -> int:
    """
    Draw a photo with a wall of cubes, or tell how to make one of them.

    Returns:
        Process exit code.

    Raises:
        MosaicError: When the photo cannot be read, or when the wall has
            no cube at the place asked for.

    """
    # ruff: ignore[import-outside-top-level]
    from cubing_algs.display.gl.mosaic import Mosaic

    palette = getattr(args, 'palette', '')

    try:
        mosaic = Mosaic.from_image(
            args.photo, args.width, **({'palette': palette} if palette else {}),
        )
        made = args.algorithm and mosaic.algorithm(*args.algorithm)
    except (ImportError, IndexError, OSError) as error:
        raise MosaicError(str(error)) from error

    columns, rows = mosaic.size

    output(
        f'Mosaic: { columns } x { rows } cubes, '
        f'{ len(mosaic.groups) } different faces',
    )

    if made:
        output(f'Algorithm: { colored(made.algorithm, aufs=False) }')

    kinds = {
        'render': MosaicOptions, 'terminal': MosaicOptions,
        'view': MosaicWindowOptions, 'html': MosaicPageOptions,
    }
    warn_unread_options(
        args, *(kind for name, kind in kinds.items() if getattr(args, name)),
    )

    if args.render:
        path = write_file(
            args.render, mosaic.render(**given_options(args, MosaicOptions)),
        )
        output(f'Rendered: { path }')

    if args.html:
        mosaic.to_html(args.html, **given_options(args, MosaicPageOptions))
        output(f'Page: { args.html }')

    if args.terminal:
        mosaic.show_3d(**given_options(args, MosaicOptions))

    if args.view:
        mosaic.view(**given_options(args, MosaicWindowOptions))

    return 0


def run_showroom(args: argparse.Namespace) -> int:
    """
    Walk through every look in a window, or write them on a page.

    Returns:
        Process exit code.

    Raises:
        GLContextError: When nothing can be drawn here, or shown.

    """
    # ruff: disable[import-outside-top-level]
    from cubing_algs.display.gl.catalog import write_catalog
    from cubing_algs.display.gl.context import GLContextError
    from cubing_algs.display.gl.showroom import ShowroomHost
    # ruff: enable[import-outside-top-level]

    try:
        if args.sheet:
            path = write_catalog(args.sheet)
            output(f'Sheet: { path }, { path.stat().st_size / 2**20:.1f} MiB')
        else:
            ShowroomHost.of(args.moves, args.size).run()
    except GLContextError as error:
        page = '' if args.sheet else (
            '\nThe same looks fit on a page, which needs no window:\n'
            f'  { COMMAND } showroom --sheet showroom.html'
        )
        msg = f'{ error }{ page }\nThey are all in the guide: { GUIDE }'
        raise GLContextError(msg) from error

    return 0


def run_transform(args: argparse.Namespace) -> int:
    """
    Apply a chain of named transforms to an algorithm.

    Returns:
        Process exit code.

    """
    unknown = [name for name in args.names if name not in TRANSFORMS]
    if unknown:
        available = ', '.join(sorted(TRANSFORMS))
        sys.stderr.write(
            f'Error: unknown transform(s): { ", ".join(unknown) }. '
            f'Available: { available }\n',
        )
        return 1

    algo = parse_moves(args.moves, trust_input=False)
    result = algo.transform(
        *[TRANSFORMS[name] for name in args.names],
    )
    output(colored(result))
    return 0


def run_compress(args: argparse.Namespace) -> int:
    """
    Rewrite an algorithm using commutator and conjugate notation.

    Detects conjugate [A: B] and commutator [A, B] patterns and prints the
    compressed bracket notation illustrating the algorithm's structure.

    Returns:
        Process exit code.

    """
    algo = parse_moves(args.moves, trust_input=False)
    output(colored(compress(algo)))
    return 0


def run_highlight(args: argparse.Namespace) -> int:
    """
    Tell what the moves of an algorithm are there for.

    The algorithm and its commutator notation are colored in a terminal;
    the map shows the slots opened, and the legend names what was found,
    with or without colors.

    Returns:
        Process exit code.

    """
    algo = parse_moves(args.moves, trust_input=False)
    in_terminal = sys.stdout.isatty()
    written = algo.highlight(args.by) if in_terminal else str(algo)
    output(f'Algorithm: { written }')
    output(f'Structure: { colored(compress(algo)) }')

    slots = draw_slot_map(algo)
    if slots:
        output('\nOpen slots:')
        for line in slots:
            output(f'  { line }')

    legend = role_legend(algo, args.by, color=in_terminal)
    if legend:
        output('\nLegend:')
        for line in legend:
            output(f'  { line }')

    return 0


def run_cases(args: argparse.Namespace) -> int:
    """
    List collections, or the cases of one collection.

    Returns:
        Process exit code.

    """
    if not args.collection:
        for name in list_collections():
            collection = get_collection(name)
            output(f'{ name } ({ collection.size } cases)')
        return 0

    collection = get_collection(args.collection)
    for case in collection.cases.values():
        output(f'{ case.pretty_name }: { colored(case.main_algorithm) }')

    output_legend(case.main_algorithm for case in collection.cases.values())
    return 0


def run_case(args: argparse.Namespace) -> int:
    """
    Show the details of a single case.

    A case is drawn on a cube of its own size set up to it, which is the
    main algorithm played backwards, under the display mode of the step
    it belongs to, or unmasked when the step has no mode (PBL).
    ``--animate``, ``--model`` and ``--html`` then play the main algorithm
    from there, which is the case being solved. The cube is first turned the way
    ``--orientation`` says it is held, so that the case is set up, and
    solved back, from there.

    Returns:
        Process exit code.

    """
    case = get_case(args.collection, args.name)

    output(f'Name:        { case.pretty_name }')
    output(f'Probability: { case.probability_label }')
    output(f'Optimal:     htm={ case.optimal_htm } '
           f'stm={ case.optimal_stm } '
           f'cycles={ case.optimal_cycles }')
    output(f'Main:        { colored(case.main_algorithm) }')
    output('Algorithms:')
    for algo in case.algorithms:
        output(f'  { colored(algo) }')

    output_legend([case.main_algorithm, *case.algorithms])

    kinds = requested_kinds(args, model=ModelOptions)
    warn_unread_options(args, *kinds)

    if kinds:
        cube = VCube(size=case.cube_size)

        hold_cube(cube, getattr(args, 'orientation', ''))

        cube.rotate(case.main_algorithm.transform(invert_moves))

        # A case is drawn under the mode of the step it belongs to,
        # unless the command line asks for another one.
        if 'mode' not in args:
            args.mode = case.step.lower()

        if args.render:
            render_cube(cube, args)
        if args.animate:
            animate_cube(cube, case.main_algorithm, args)
        if args.model:
            write_model(cube, case.main_algorithm, args)
        if args.html:
            write_page(cube, case.main_algorithm, args)
        if args.terminal:
            show_cube(cube, args)
        if args.view:
            view_cube(cube, args)

    return 0


def side_by_side(left: Sequence[str], right: Sequence[str]) -> list[str]:
    """
    Write two blocks of lines next to each other.

    Args:
        left: The lines on the left, colored or not.
        right: The lines on the right.

    Returns:
        The lines of both.

    """
    widths = [len(ANSI_CODES.sub('', line)) for line in left]
    width = max(widths, default=0)

    return [
        f'{ line }{ " " * (width - len(ANSI_CODES.sub("", line))) }'
        f'   { text }'.rstrip()
        for line, text in zip_longest(left, right, fillvalue='')
    ]


def describe_family(family: Family, main: str) -> list[str]:
    """
    List the algorithms of a family, the most ergonomic first.

    Args:
        family: The family to describe.
        main: The main algorithm of the case, marked with a star.

    Returns:
        One line per algorithm: its score, the moves to play before it
        in parentheses, if any, and its own moves.

    """
    return [
        ''.join([
            f'{ member.score:.2f} ',
            '* ' if str(member.algorithm) == main else '  ',
            f'({ member.angle }) ' if member.angle else '',
            colored(member.algorithm),
        ])
        for member in family.members
    ]


def show_families(
        sorted_case: CaseFamilies,
        orientation: CubeOrientation,
        palette: str,
) -> None:
    """
    Show the families of a case, each next to the cube it solves.

    Args:
        sorted_case: The case and its families.
        orientation: How the cube is held, e.g. ``DF``.
        palette: The colors of the cube.

    """
    case, families, strays = sorted_case
    main = str(case.main_algorithm)
    layout = 'top' if case.step in LAST_LAYER_STEPS else 'cube'

    output(
        f'{ case.pretty_name }: algorithms={ len(case.algorithms) } '
        f'families={ len(families) }',
    )

    for number, family in enumerate(families, start=1):
        cube = VCube()
        hold_cube(cube, orientation)
        cube.rotate(family.setup)

        output('')
        for line in side_by_side(
                cube.display(layout=layout, palette=palette).splitlines(),
                [f'Family { number }', *describe_family(family, main)],
        ):
            output(line)

    if strays:
        output('')
        output('Not solving the case:')
        for algorithm in strays:
            output(f'  { colored(algorithm) }')


def run_families(args: argparse.Namespace) -> int:
    """
    Sort the algorithms of a case, or of a whole collection, into families.

    Returns:
        Process exit code.

    """
    if args.name:
        show_families(
            sort_case(get_case(args.collection, args.name)),
            args.orientation, args.palette,
        )
        output_legend(get_case(args.collection, args.name).algorithms)
        return 0

    sorted_cases = [
        sort_case(case)
        for case in get_collection(args.collection).cases.values()
        if case.algorithms
    ]

    for sorted_case in sorted_cases:
        show_families(sorted_case, args.orientation, args.palette)
        output('')

    families = [
        family
        for sorted_case in sorted_cases
        for family in sorted_case.families
    ]
    strays = sum(len(sorted_case.strays) for sorted_case in sorted_cases)
    members = sum(len(family.members) for family in families)

    output(f'Cases:       { len(sorted_cases) }')
    output(f'Algorithms:  { members + strays }')
    output(f'Families:    { len(families) }')
    output(f'Alone:       { sum(len(f.members) == 1 for f in families) }')
    output(f'Not solving: { strays }')

    for cases in find_shared_families(sorted_cases):
        output(f'Same family: { ", ".join(case.name for case in cases) }')

    output_legend(
        algorithm
        for sorted_case in sorted_cases
        for algorithm in sorted_case.case.algorithms
    )

    return 0


def run_info(args: argparse.Namespace) -> int:
    """
    Export the complete analysis of an algorithm as JSON.

    The output is the full ``Algorithm.to_dict()`` payload. When one or
    more sections are requested, only those analysis blocks are kept while
    the overview scalars are always emitted as the identity header.

    Returns:
        Process exit code.

    """
    algo = parse_moves(args.moves, trust_input=False)
    data = algo.to_dict(args.size)

    if args.section:
        requested = [
            name.strip()
            for name in args.section.split(',')
            if name.strip()
        ]
        unknown = [name for name in requested if name not in INFO_SECTIONS]
        if unknown:
            available = ', '.join(INFO_SECTIONS)
            sys.stderr.write(
                f'Error: unknown section(s): { ", ".join(unknown) }. '
                f'Available: { available }\n',
            )
            return 1
        data = {
            key: value
            for key, value in data.items()
            if key not in INFO_SECTIONS or key in requested
        }

    output(json.dumps(data, indent=2))
    return 0


def examples(name: str) -> str:
    """
    Write what goes under the help of a subcommand drawing something.

    Args:
        name: The name of the subcommand.

    Returns:
        Commands to copy, and the names no option lists by itself.

    """
    lines = ['examples:']
    lines.extend(f'  { COMMAND } { line }' for line in EXAMPLES[name])

    if name not in {'wav', 'showroom'}:
        for title, names in (
                ('display modes', MODE_CONFIGS), ('palettes', PALETTES),
        ):
            lines += ['', f'{ title }:', textwrap.fill(
                ', '.join(names), initial_indent='  ', subsequent_indent='  ',
                break_on_hyphens=False,
            )]

    if name != 'showroom':
        lines += [
            '', 'every look, a key away or on a page:',
            f'  { COMMAND } showroom',
            f'  { COMMAND } showroom --sheet showroom.html',
        ]

    return '\n'.join([*lines, '', f'guide: { GUIDE }'])


def add_drawing_parser(
        subparsers: 'argparse._SubParsersAction[argparse.ArgumentParser]',
        name: str,
        summary: str,
        *kinds: type,
) -> argparse.ArgumentParser:
    """
    Add a subcommand drawing something, its options and its examples.

    Args:
        subparsers: Where the subcommands are.
        name: The name of the subcommand.
        summary: What it does.
        kinds: The ``TypedDict`` of every output of the subcommand.

    Returns:
        The parser of the subcommand.

    """
    return subparsers.add_parser(
        name,
        help=summary,
        description=f'{ summary }.',
        epilog=examples(name),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[options_parser(*kinds)] if kinds else [],
    )


def options_parser(*kinds: type) -> argparse.ArgumentParser:
    """
    Build the arguments of the 3D rendering options, once for them all.

    Written from ``OPTIONS`` and from the registries the options name
    their values in: an option or a value added there is an argument of
    every subcommand drawing a cube. An argument left out is absent from
    the parsed command line, rather than given a default of its own.

    Args:
        kinds: The ``TypedDict`` of every output of the subcommand.

    Returns:
        A parser meant to be a parent of the one of the subcommand.

    """
    parser = argparse.ArgumentParser(
        add_help=False, argument_default=argparse.SUPPRESS,
    )
    group = parser.add_argument_group('rendering options')

    for name in dict.fromkeys(
            name for kind in kinds for name in option_names(kind)
    ):
        option = OPTIONS[name]
        flag = f'--{ name.replace("_", "-") }'

        if option.read is bool:
            group.add_argument(flag, action='store_true', help=option.help)
        else:
            group.add_argument(
                flag,
                type=option.read,
                choices=list(option.values) or None,
                metavar=option.metavar,
                help=option.help,
            )

    return parser


def add_size_argument(parser: argparse.ArgumentParser) -> None:
    """
    Add the number of cubies an edge counts to a subcommand.

    Args:
        parser: The subcommand parser to add it to.

    """
    parser.add_argument(
        '-s', '--size',
        type=int,
        default=DEFAULT_CUBE_SIZE,
        help=f'Cube size (default: { DEFAULT_CUBE_SIZE })',
    )


def add_cube_arguments(parser: argparse.ArgumentParser) -> None:
    """
    Add the options describing the cube an algorithm is played on.

    They say which cube is built, and what is played on it first. How it
    is held and looked at belongs to ``options_parser()``.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument(
        '--setup',
        default='',
        help='Moves applied before the algorithm',
    )
    add_size_argument(parser)


def add_gl_arguments(
        parser: argparse.ArgumentParser,
        *,
        animate: bool = False,
        model: bool = True,
) -> None:
    """
    Add the 3D outputs to a subcommand.

    The backend they reach lives in the ``opengl`` extra, which nothing
    else in the CLI needs: without it, these options are the only ones
    to fail, and they say what to install.

    Args:
        parser: The subcommand parser to add them to.
        animate: Whether the subcommand can also write an animation.
        model: Whether it can write a 3D object.

    """
    add_terminal_argument(parser)
    parser.add_argument(
        '--view',
        action='store_true',
        help='Open an interactive 3D window on the cube',
    )
    parser.add_argument(
        '--render',
        default='',
        metavar='PATH',
        help='Write a 3D rendering of the cube as a PNG file',
    )

    if animate:
        parser.add_argument(
            '--animate',
            default='',
            metavar='PATH',
            help='Write the algorithm playing on the cube, .webp or .gif',
        )

    if model:
        add_model_argument(parser)

    add_page_argument(parser)


def add_terminal_argument(parser: argparse.ArgumentParser) -> None:
    """
    Add the 3D picture shown in the terminal to a subcommand.

    Args:
        parser: The subcommand parser to add it to.

    """
    parser.add_argument(
        '--terminal',
        action='store_true',
        help='Show the 3D rendering right here, in the terminal',
    )


def add_model_argument(parser: argparse.ArgumentParser) -> None:
    """
    Add the 3D object to a subcommand.

    Args:
        parser: The subcommand parser to add it to.

    """
    parser.add_argument(
        '--model',
        default='',
        metavar='PATH',
        help='Write the cube as a 3D object: .glb or .usdz',
    )


def add_page_argument(parser: argparse.ArgumentParser) -> None:
    """
    Add the web page to a subcommand.

    Args:
        parser: The subcommand parser to add it to.

    """
    parser.add_argument(
        '--html',
        default='',
        metavar='PATH',
        help='Write a web page drawing the cube, without any other file',
    )


def add_animate_arguments(parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the animate subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument('moves', help='Algorithm to play')
    # Where an animation lands is spelled --out here and --animate on a
    # case: one destination, so that animate_cube reads it in one place.
    parser.add_argument(
        '--out',
        dest='animate',
        default='',
        metavar='PATH',
        help='Where the animation is written: .webp, .gif or .png',
    )
    add_cube_arguments(parser)
    add_terminal_argument(parser)
    add_model_argument(parser)
    add_page_argument(parser)
    parser.set_defaults(handler=run_animate)


def add_wav_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the wav subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument('moves', help='Algorithm to play')
    parser.add_argument(
        '--out',
        required=True,
        metavar='PATH',
        help='Where the sound is written, a .wav file',
    )
    parser.set_defaults(handler=run_wav)


def add_apply_arguments(parser: argparse.ArgumentParser) -> None:
    """
    Add the options of the apply subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument('moves', help='Algorithm to apply')
    add_cube_arguments(parser)
    parser.add_argument(
        '--state',
        action='store_true',
        help='Also print the facelets string and solved status',
    )
    add_gl_arguments(parser)


def add_strip_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the strip subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument('moves', help='Algorithm to draw')
    parser.add_argument(
        '--out',
        required=True,
        metavar='PATH',
        help='Where the PNG is written',
    )
    add_cube_arguments(parser)
    parser.set_defaults(handler=run_strip)


def add_duel_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the duel subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument('first', help='Algorithm shown on the left')
    parser.add_argument('second', help='Algorithm shown on the right')
    parser.add_argument(
        '--labels',
        nargs=2,
        metavar=('FIRST', 'SECOND'),
        help='What each algorithm is called, its moves by default',
    )
    parser.add_argument(
        '--any-end',
        action='store_true',
        help='Accept two algorithms leaving the cube in different states',
    )
    add_cube_arguments(parser)
    add_gl_arguments(parser, animate=True, model=False)
    parser.set_defaults(handler=run_duel)


def add_mosaic_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the mosaic subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument(
        'photo',
        help='Photo to draw: JPEG, PNG, WebP, GIF, BMP or TIFF (needs Pillow)',
    )
    parser.add_argument(
        '--width',
        type=int,
        default=MOSAIC_WIDTH,
        metavar='CUBES',
        help=f'How many cubes a row holds (default: { MOSAIC_WIDTH })',
    )
    parser.add_argument(
        '--algorithm',
        type=int,
        nargs=2,
        metavar=('ROW', 'COLUMN'),
        help='Tell the moves making a cube, 0 0 being the top left one',
    )
    add_gl_arguments(parser, model=False)
    parser.set_defaults(handler=run_mosaic)


def add_showroom_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the showroom subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument(
        'moves',
        nargs='?',
        default=SEXY,
        help=f'Algorithm played in the window (default: { SEXY })',
    )
    add_size_argument(parser)
    parser.add_argument(
        '--sheet',
        default='',
        metavar='PATH',
        help='Write a page showing every look and its code, without a window',
    )
    parser.set_defaults(handler=run_showroom)


def add_highlight_parser(highlight_parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the ``highlight`` subcommand.

    Args:
        highlight_parser: The parser to fill.

    """
    highlight_parser.add_argument('moves', help='Algorithm to highlight')
    highlight_parser.add_argument(
        '--by',
        choices=[lens.value for lens in Lens],
        default=Lens.ROLE.value,
        help=(
            'What the colors and the legend tell: what the moves are there '
            'for, how many slots they leave open, the hand playing them, or '
            'their part in the commutators (default: %(default)s)'
        ),
    )
    highlight_parser.set_defaults(handler=run_highlight)


def add_families_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add the arguments of the families subcommand to its parser.

    Args:
        parser: The subcommand parser to add them to.

    """
    parser.add_argument(
        'collection', help='Collection name: F2L, AF2L, OLL or PLL',
    )
    parser.add_argument(
        'name',
        nargs='?',
        default='',
        help='Case name or code, e.g. 27 (default: the whole collection)',
    )
    parser.add_argument(
        '--orientation',
        default='',
        help='Top and front faces of the cube as it is held, e.g. DF',
    )
    parser.add_argument(
        '--palette',
        default='',
        choices=list(PALETTES),
        metavar='NAME',
        help='Colors of the cube',
    )
    parser.set_defaults(handler=run_families)


def build_parser() -> argparse.ArgumentParser:
    """
    Build the command line argument parser.

    Returns:
        The configured argument parser.

    """
    parser = argparse.ArgumentParser(
        prog='python -m cubing_algs',
        description="Inspect and manipulate Rubik's cube algorithms.",
        epilog='\n'.join([
            'to see what the library draws in 3D:',
            f'  { COMMAND } showroom',
            f'  { COMMAND } showroom --sheet showroom.html',
            '', f'guide of the 3D rendering: { GUIDE }',
        ]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(required=True)

    parse_parser = subparsers.add_parser(
        'parse',
        help='Validate and normalize an algorithm',
    )
    parse_parser.add_argument('moves', help='Algorithm, e.g. "R U R\' U\'"')
    parse_parser.set_defaults(handler=run_parse)

    metrics_parser = subparsers.add_parser(
        'metrics',
        help='Compute algorithm metrics (HTM, QTM, STM, ...)',
    )
    metrics_parser.add_argument('moves', help='Algorithm to analyze')
    metrics_parser.set_defaults(handler=run_metrics)

    apply_parser = add_drawing_parser(
        subparsers, 'apply',
        'Apply an algorithm on a solved cube and display it',
        WindowOptions, PageOptions,
    )
    add_apply_arguments(apply_parser)
    apply_parser.set_defaults(handler=run_apply)

    add_animate_arguments(add_drawing_parser(
        subparsers, 'animate',
        'Write an algorithm playing on a cube as a WebP or a GIF',
        AnimationOptions, PageOptions,
    ))

    add_wav_parser(add_drawing_parser(
        subparsers, 'wav',
        'Write an algorithm as a tune',
        SoundOptions,
    ))

    fingerprint_parser = add_drawing_parser(
        subparsers, 'fingerprint',
        'Draw the way the stickers take until they are all back',
        FingerprintOptions,
    )
    fingerprint_parser.add_argument('moves', help='Algorithm to draw')
    fingerprint_parser.add_argument(
        '--out',
        required=True,
        metavar='PATH',
        help='Where the PNG is written',
    )
    add_size_argument(fingerprint_parser)
    fingerprint_parser.set_defaults(handler=run_fingerprint)

    add_strip_parser(add_drawing_parser(
        subparsers, 'strip',
        'Draw every move of an algorithm, one after the other',
        StripOptions,
    ))

    add_duel_parser(add_drawing_parser(
        subparsers, 'duel',
        'Play two algorithms side by side',
        AnimationOptions, WindowOptions, PageOptions,
    ))

    identicon_parser = add_drawing_parser(
        subparsers, 'identicon',
        'Draw the cube standing for a text',
        AnimationOptions, WindowOptions, PageOptions,
    )
    identicon_parser.add_argument('text', help='Any text')
    add_gl_arguments(identicon_parser, animate=True)
    identicon_parser.set_defaults(handler=run_identicon)

    add_mosaic_parser(add_drawing_parser(
        subparsers, 'mosaic',
        'Draw a photo with a wall of cubes',
        MosaicWindowOptions, MosaicPageOptions,
    ))

    add_showroom_parser(add_drawing_parser(
        subparsers, 'showroom',
        'Walk through every 3D look, in a window or on a page',
    ))

    transform_parser = subparsers.add_parser(
        'transform',
        help='Apply named transforms to an algorithm',
    )
    transform_parser.add_argument('moves', help='Algorithm to transform')
    transform_parser.add_argument(
        'names',
        nargs='+',
        metavar='transform',
        help=f'Transforms to chain: { ", ".join(sorted(TRANSFORMS)) }',
    )
    transform_parser.set_defaults(handler=run_transform)

    compress_parser = subparsers.add_parser(
        'compress',
        help='Rewrite an algorithm in commutator/conjugate notation',
    )
    compress_parser.add_argument('moves', help='Algorithm to compress')
    compress_parser.set_defaults(handler=run_compress)

    add_highlight_parser(subparsers.add_parser(
        'highlight',
        help='Tell what the moves of an algorithm are there for, in color',
    ))

    cases_parser = subparsers.add_parser(
        'cases',
        help='List collections, or the cases of one collection',
    )
    cases_parser.add_argument(
        'collection',
        nargs='?',
        default='',
        help='Collection name, e.g. OLL or CFOP/OLL',
    )
    cases_parser.set_defaults(handler=run_cases)

    case_parser = add_drawing_parser(
        subparsers, 'case',
        'Show the details of a single case',
        AnimationOptions, WindowOptions, PageOptions,
    )
    case_parser.add_argument('collection', help='Collection name, e.g. OLL')
    case_parser.add_argument('name', help='Case name or code, e.g. 27')
    add_gl_arguments(case_parser, animate=True)
    case_parser.set_defaults(handler=run_case)

    add_families_parser(subparsers.add_parser(
        'families',
        help='Sort the algorithms of a case by what they do to the pieces',
    ))

    info_parser = subparsers.add_parser(
        'info',
        help='Export the complete analysis of an algorithm as JSON',
    )
    info_parser.add_argument('moves', help='Algorithm to analyze')
    add_size_argument(info_parser)
    info_parser.add_argument(
        '--section',
        default='',
        help=(
            'Comma-separated analysis sections to keep '
            f'({ ", ".join(INFO_SECTIONS) }); '
            'overview fields are always present'
        ),
    )
    info_parser.set_defaults(handler=run_info)

    return parser


def check_outputs(args: argparse.Namespace) -> None:
    """
    Refuse the files that cannot be written, before drawing any.

    Args:
        args: The parsed command line.

    """
    for name in FILE_ARGUMENTS:
        check_destination(getattr(args, name, None) or None)


def main(argv: Sequence[str] | None = None) -> int:
    """
    Run the command line interface.

    Returns:
        Process exit code.

    """
    parser = build_parser()
    args = parser.parse_args(argv)

    # The CLI reports errors itself; silence the library's log duplicate
    logging.getLogger('cubing_algs').setLevel(logging.CRITICAL)

    try:
        check_outputs(args)

        return int(args.handler(args))
    except (CubingAlgsError, ImportError, ValueError) as error:
        sys.stderr.write(f'Error: { error }\n')
        return 1
    except OSError as error:
        named = f'{ error.filename }: { error.strerror }'
        sys.stderr.write(f'Error: { named if error.filename else error }\n')
        return 1
    except KeyboardInterrupt:
        # What a shell calls being stopped from the keyboard
        return 130

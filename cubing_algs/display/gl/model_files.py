"""The files a cube is written to as a 3D object."""
from collections.abc import Callable
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from cubing_algs.display.files import check_destination
from cubing_algs.display.files import write_file
from cubing_algs.display.gl.gltf import encode_glb
from cubing_algs.display.gl.model import Model
from cubing_algs.display.gl.model import build_model
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.usdz import encode_usdz
from cubing_algs.display.options import unknown_name
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.move import Move

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.vcube import VCube

# What writes an object, by the extension of the file.
MODEL_FORMATS: dict[str, Callable[[Model], bytes]] = {
    '.glb': encode_glb,
    '.usdz': encode_usdz,
}


def write_model(
        cube: 'VCube',
        path: str | Path,
        moves: Iterable[Move | str] | Move | str = '',
        presentation: Presentation = DEFAULT_PRESENTATION,
        playback: Playback = DEFAULT_PLAYBACK,
) -> Path:
    """
    Write a cube as a 3D object.

    Args:
        cube: The cube, left untouched.
        path: Where the object is written, its extension being one of
            ``MODEL_FORMATS``.
        moves: What the object plays, nothing when empty.
        presentation: What the options ask for, of which everything about
            the cube is read.
        playback: How the moves are played.

    Returns:
        The path written to.

    Raises:
        UnknownOptionError: When the extension names no format, before
            anything is computed.

    """
    target = Path(path)
    encode = MODEL_FORMATS.get(target.suffix.lower())

    if encode is None:
        msg = unknown_name('model extension', target.suffix, MODEL_FORMATS)
        raise UnknownOptionError(msg)

    check_destination(target)

    return write_file(target, encode(
        build_model(cube, moves, presentation, playback),
    ))

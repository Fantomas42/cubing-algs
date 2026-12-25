"""
Public API of the GPU rendering backend.

Everything the rest of the library, the CLI and the outside world need,
in one place: build a scene, frame it, draw it, encode the result. The
modules underneath stay free of any glue.
"""
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from cubing_algs.display.gl.encode import GIF
from cubing_algs.display.gl.encode import WEBP
from cubing_algs.display.gl.encode import animation_format
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.encode import write_frames
from cubing_algs.display.gl.encode import write_gif
from cubing_algs.display.gl.encode import write_webp
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import render_film
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.move import Move

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.vcube import VCube


def render(
        cube: 'VCube',
        presentation: Presentation = DEFAULT_PRESENTATION,
) -> bytes:
    """
    Render a cube on the GPU, without any window.

    The framing is the one of the SVG backend: same rotation string,
    same distance, same palette, same modes and masks, so that both
    renderings of a cube can be compared side by side. It is fitted to
    the sphere the cube actually fills, which the gap and the chamfer
    make slightly smaller than the box it is laid out in: every size
    comes out at the same apparent size, whatever the cube.

    Args:
        cube: The cube to draw.
        presentation: How the picture is made: framing, palette, mode,
            mask, image size, look, and the way the cube is held. The
            library default picture when left out.

    Returns:
        The bytes of a PNG image, its background left transparent.

    """
    scene = build_scene(
        cube,
        presentation.colors,
        presentation.geometry(cube.size),
        mode=presentation.mode,
        mask=presentation.mask,
    )

    pixels = render_scene(
        scene,
        presentation.camera(scene.geometry.radius),
        presentation,
    )

    return encode_png(pixels, presentation.size)


def animate(
        cube: 'VCube',
        moves: Iterable[Move | str] | Move | str,
        path: str | Path,
        presentation: Presentation = DEFAULT_PRESENTATION,
        playback: Playback = DEFAULT_PLAYBACK,
) -> list[Path]:
    """
    Play an algorithm on a cube and write it as an animation.

    The framing, the palette and the modes are the ones of ``render()``:
    an animation is the same picture, several times, the layers of the
    move under way turned part of the way round. The cube given is left
    untouched, and the state it ends on is the one applying the whole
    algorithm to it would give.

    What is written is the one its extension names: ``.webp``, which
    keeps every color and what is half transparent, ``.gif``, or ``.png``,
    a numbered file per frame, which any encoder can assemble. Any other
    one is refused before anything is drawn, and a path without any is a
    GIF. Pillow writes the first two
    and is not required: without it, or for a WebP when it was built
    without that format, the numbered PNG files are written instead. A
    series of frames carries no timing, so the pace of the playback, the
    holds on the first and the last frame included, does not reach it:
    what a PNG frame lasts is for the encoder assembling them to say.

    A GIF holds at most 100 frames per second, and a frame for 655.35
    seconds at most, a WebP 1000 and more than four hours: a higher rate
    raises ``ValueError`` before anything is drawn, a longer hold is
    brought down to that.

    The frames are encoded as they are drawn, a couple of them being held
    at once. A WebP keeps nothing else but the compressed file. A GIF
    draws the animation twice, once to pick the colors it is painted with
    and once to write it, and Pillow holds the reduced frames until the
    file is written, about a byte per pixel wherever something turns:
    0.3 MiB a frame at 512 pixels, 1.2 MiB at 1024, hence some 8 and 30
    MiB per second of turning at 25 frames per second. A cube at rest is
    drawn once a pass however long it rests, and costs about 25 KiB a
    frame whatever the size of the image, 0.6 MiB per second. The PNG
    files take nothing that grows with the length of the animation.

    Args:
        cube: The cube to play the algorithm on.
        moves: The algorithm to play.
        path: Where the animation is written, its extension saying as
            what.
        presentation: How each frame is made: framing, palette, mode,
            mask, image size, look, and the way the cube is held.
        playback: How the animation runs: frame rate, how long a move
            lasts, how long the states it starts from and ends on are
            held, how many times it plays, how a layer turns, and what
            the camera does meanwhile.

    Returns:
        The paths written to: the animation alone, or one per frame.

    """
    kind = animation_format(path, playback)
    film = Film.of(cube, moves, presentation, playback)
    runs = film.runs()
    size = presentation.size

    with render_film(
            film, presentation.geometry(cube.size), presentation,
    ) as frames:
        if kind == GIF:
            return [write_gif(path, frames, size, playback=playback)]

        if kind == WEBP:
            return [write_webp(path, frames, size, runs, playback=playback)]

        return write_frames(path, frames(), size)

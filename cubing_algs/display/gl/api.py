"""
Public API of the GPU rendering backend.

Everything the rest of the library, the CLI and the outside world need,
in one place: build a scene, frame it, draw it, encode the result. The
modules underneath stay free of any glue.
"""
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import FINGERPRINT_FILL
from cubing_algs.display.gl.encode import animation_kind
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.encode import write_animation
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.filmstrip import STRIP_COLUMNS
from cubing_algs.display.gl.filmstrip import draw_strip
from cubing_algs.display.gl.overlay import Gauge
from cubing_algs.display.gl.overlay import read_history
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import render_film
from cubing_algs.display.gl.renderer import render_scene
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scene import paint_scene
from cubing_algs.display.gl.scene import resolve_display
from cubing_algs.display.gl.scene import shown_colors
from cubing_algs.display.gl.trails import trace
from cubing_algs.display.gl.trails import trace_closed
from cubing_algs.move import Move

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.vcube import VCube


def picture_scene(
        cube: 'VCube',
        presentation: Presentation = DEFAULT_PRESENTATION,
) -> Scene:
    """
    Build the scene of a cube nothing turns in.

    Args:
        cube: The cube.
        presentation: What the options ask for, of which everything about
            the cube is read, its overlay and its trails included.

    Returns:
        The scene.

    """
    # The colors of an overlay and the start of the trails are read on the
    # cube as its mode holds it
    cube, mask = resolve_display(
        cube, presentation.palette,
        mode=presentation.mode, mask=presentation.mask,
    )
    overlay = presentation.overlay

    scene = build_scene(
        cube,
        presentation.colors,
        presentation.geometry(cube.size),
        mask=mask,
    )

    if overlay.measure:
        gauge = Gauge(overlay, cube.size, read_history(cube))
        scene = paint_scene(scene, cube, mask, gauge.paint())

    if presentation.trails:
        scene = replace(scene, trails=trace(
            presentation.trails,
            shown_colors(cube, presentation.colors, mask), cube.size,
        ))

    return scene


def draw_cube(
        cube: 'VCube',
        presentation: Presentation = DEFAULT_PRESENTATION,
) -> bytes:
    """
    Draw a cube on the GPU, for whoever encodes the picture or shows it.

    Args:
        cube: The cube to draw.
        presentation: How the picture is made, as for ``render()``.

    Returns:
        The rows of RGBA pixels, bottom row first.

    """
    scene = picture_scene(cube, presentation)

    return render_scene(
        scene,
        presentation.camera(scene.geometry.radius),
        presentation,
    )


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
    return encode_png(draw_cube(cube, presentation), presentation.size)


def fingerprint(
        cube: 'VCube',
        moves: Iterable[Move | str] | Move | str,
        presentation: Presentation = DEFAULT_PRESENTATION,
) -> bytes:
    """
    Draw the trails of an algorithm alone, closed on themselves.

    The algorithm is repeated until every facelet is back at its place,
    ``closing_repetitions()`` telling how many times that is, and the way
    each one took is drawn without the cube. When that takes more than
    ``TRAIL_LIMIT`` moves, a ``UserWarning`` says how many times it was
    repeated and how many were needed.

    Args:
        cube: The cube the trails start from, whose colors they take.
        moves: The algorithm.
        presentation: How the picture is made, as for ``render()``. What
            is only seen on a cube changes nothing.

    Returns:
        The bytes of a PNG image, its background left transparent.

    """
    cube, mask = resolve_display(
        cube, presentation.palette,
        mode=presentation.mode, mask=presentation.mask,
    )
    trails = trace_closed(
        moves, shown_colors(cube, presentation.colors, mask), cube.size,
    )
    geometry = presentation.geometry(cube.size)
    scene = replace(
        build_scene(cube, presentation.colors, geometry),
        instances=(), trails=trails, hidden=True,
    )
    fill = min(presentation.fill, FINGERPRINT_FILL)
    camera = OrbitCamera.from_rotation(
        presentation.rotation, presentation.distance, geometry.radius,
        fill=fill,
    )

    return encode_png(
        render_scene(scene, camera, presentation), presentation.size,
    )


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
    drawn once a pass however long it rests. Picking the colors takes some
    50 KiB a frame whatever the size of the image, and no more past 2048
    frames, 80 seconds, of which a sample is then read. The PNG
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
    kind = animation_kind(path, playback)
    film = Film.of(cube, moves, presentation, playback)
    runs = film.runs()

    with render_film(
            film, presentation.geometry(cube.size), presentation,
    ) as frames:
        return write_animation(
            kind, path, frames, presentation.size, runs,
            playback=playback,
        )


def strip(
        cube: 'VCube',
        moves: Iterable[Move | str] | Move | str,
        presentation: Presentation = DEFAULT_PRESENTATION,
        columns: int = STRIP_COLUMNS,
) -> bytes:
    """
    Draw an algorithm as a strip: every move, caught halfway.

    Args:
        cube: The cube the algorithm is played on, left untouched.
        moves: The algorithm. Its pauses and its timestamps show nothing
            on a still picture, and are left out.
        presentation: How each drawing is made, as for ``render()``: the
            image size is the one of a drawing.
        columns: How many drawings a row holds at the most.

    Returns:
        The bytes of a PNG image, its background left transparent.

    """
    sheet = draw_strip(cube, moves, presentation, columns)

    return encode_png(sheet.pixels, sheet.size)

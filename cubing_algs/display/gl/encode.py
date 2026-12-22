# ruff: file-ignore[import-outside-top-level]
"""
Image encoding for the GPU rendering backend.

PNG is encoded in pure Python, so that the offscreen mode carries no
dependency beyond moderngl itself.

GIF is another matter: it takes a color quantization and an LZW coder,
neither of which is worth writing again. Pillow does it, and is asked
for only when an animation is being written, never at import time. An
animation with no Pillow around comes out as a series of PNG frames.
"""
import io
import struct
import zlib
from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Iterator
from collections.abc import Sequence
from importlib.util import find_spec
from itertools import groupby
from pathlib import Path
from typing import TYPE_CHECKING

from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import PILLOW_MISSING
from cubing_algs.display.gl.constants import convert_runs
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import Playback

if TYPE_CHECKING:  # pragma: no cover
    from PIL import Image

# PNG color type of a truecolor image carrying an alpha channel, which
# is the only kind this backend writes: a render keeps its background
# transparent, and there is no second sort of picture to encode.
PNG_COLOR_TYPE = 6

PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'

PNG_BIT_DEPTH = 8

# A GIF holds 256 colors at most: the last index is kept for the
# transparent one, the quantization gets the other 255.
GIF_TRANSPARENT_INDEX = 255
GIF_PALETTE_COLORS = 255

# Side a frame is sampled down to when the palette shared by the whole
# animation is picked: small enough for the sampling to cost nothing,
# large enough for every color of a frame to survive it.
GIF_SAMPLE_SIZE = 64

# Alpha below which a pixel is called transparent. A GIF knows no
# half transparency, so the antialiased fringe of the cube has to fall
# on one side or the other, and the middle is where it hurts least.
GIF_ALPHA_THRESHOLD = 127

# Disposal method 2, restore to background: without it every frame is
# painted over the last one and the cube leaves a trail behind it.
GIF_DISPOSAL_BACKGROUND = 2

# A GIF counts the delay of a frame in hundredths of a second, on two
# bytes: one is the shortest a frame can last, hence the highest frame
# rate, and 655.35 seconds the longest.
GIF_FRAME_RATE_LIMIT = 100
GIF_DELAY_LIMIT = 0xFFFF

# Pillow is told a delay in milliseconds, whatever the format holds.
GIF_DELAY_MILLISECONDS = 10


def png_chunk(kind: bytes, data: bytes) -> bytes:
    """
    Build a PNG chunk: length, type, payload and CRC.

    Args:
        kind: Four letters chunk type, such as ``b'IHDR'``.
        data: Payload of the chunk, possibly empty.

    Returns:
        The bytes of the complete chunk.

    """
    return (
        struct.pack('>I', len(data))
        + kind
        + data
        + struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def encode_png(pixels: bytes, size: tuple[int, int]) -> bytes:
    """
    Encode raw pixels into a PNG image.

    The rows are reversed on the way: what is encoded comes from an
    OpenGL framebuffer, whose origin is the bottom left corner, and a
    file is read from the top down.

    Args:
        pixels: Rows of RGBA pixels.
        size: Width and height of the image, in pixels.

    Returns:
        The bytes of the PNG file.

    Raises:
        ValueError: If the pixel buffer does not match the announced
            size.

    """
    width, height = size
    stride = width * COLOR_CHANNELS
    expected = stride * height

    if len(pixels) != expected:
        msg = (
            f'Expected { expected } bytes of pixels for '
            f'{ width }x{ height }x{ COLOR_CHANNELS }, got { len(pixels) }'
        )
        raise ValueError(msg)

    # Every scanline is prefixed by its filter type, 0 meaning none.
    raw = b''.join(
        b'\x00' + pixels[row * stride:(row + 1) * stride]
        for row in range(height - 1, -1, -1)
    )

    header = struct.pack(
        '>IIBBBBB',
        width, height,
        PNG_BIT_DEPTH, PNG_COLOR_TYPE,
        0, 0, 0,
    )

    return (
        PNG_SIGNATURE
        + png_chunk(b'IHDR', header)
        + png_chunk(b'IDAT', zlib.compress(raw, 9))
        + png_chunk(b'IEND', b'')
    )


def write_png(path: str | Path, pixels: bytes, size: tuple[int, int]) -> Path:
    """
    Encode raw pixels and write them to a PNG file.

    Args:
        path: Destination of the file.
        pixels: Rows of RGBA pixels.
        size: Width and height of the image, in pixels.

    Returns:
        The path the image was written to.

    """
    destination = Path(path)
    destination.write_bytes(encode_png(pixels, size))

    return destination


def has_pillow() -> bool:
    """
    Tell whether Pillow is importable.

    Returns:
        True when an animation can be written as a GIF.

    """
    return find_spec('PIL') is not None


def gif_image(pixels: bytes, size: tuple[int, int]) -> 'Image.Image':
    """
    Read raw pixels into an image Pillow can work on.

    The rows are reversed on the way, as they are for a PNG: a read of
    an OpenGL framebuffer starts at the bottom left corner.

    Args:
        pixels: Rows of RGBA pixels.
        size: Width and height of the image, in pixels.

    Returns:
        The frame, still with its alpha channel.

    """
    from PIL import Image

    return Image.frombytes('RGBA', size, pixels).transpose(
        Image.Transpose.FLIP_TOP_BOTTOM,
    )


def gif_sample(image: 'Image.Image') -> 'Image.Image':
    """
    Sample a frame down to what the choice of a palette needs of it.

    To the nearest neighbour, so that no color is invented by the
    resizing: what a palette needs is the colors of an image, not its
    shape.

    Args:
        image: The frame, with its alpha channel.

    Returns:
        The sample, whose size is the same whatever the one of the frame.

    """
    from PIL import Image

    return image.convert('RGB').resize(
        (GIF_SAMPLE_SIZE, GIF_SAMPLE_SIZE), Image.Resampling.NEAREST,
    )


def gif_palette(samples: Sequence['Image.Image']) -> 'Image.Image':
    """
    Pick the one palette the whole animation is drawn with.

    Quantizing each frame on its own gives every one of them its own
    color table, and colors that drift from frame to frame: the file
    then weighs about twice what it needs to. The palette is read from
    every frame, not from the first one alone, since a rotation brings
    faces into view that were nowhere to be seen at the start.

    Args:
        samples: The frames of the animation, each one sampled down.

    Returns:
        A paletted image, to be handed to ``quantize()`` as a reference.

    """
    from PIL import Image

    mosaic = Image.new(
        'RGB', (GIF_SAMPLE_SIZE, GIF_SAMPLE_SIZE * len(samples)),
    )

    for index, sample in enumerate(samples):
        mosaic.paste(sample, (0, index * GIF_SAMPLE_SIZE))

    return mosaic.quantize(colors=GIF_PALETTE_COLORS)


def gif_frame(
        image: 'Image.Image',
        palette: 'Image.Image',
) -> 'Image.Image':
    """
    Turn one frame into the paletted image a GIF holds.

    The last index of the palette is kept for the transparent color: a
    GIF has no alpha channel, only a color it does not paint, so the
    antialiased fringe of the cube has to fall on one side or the other.

    Args:
        image: The frame, with its alpha channel.
        palette: The palette the whole animation is drawn with.

    Returns:
        The frame, as a paletted Pillow image.

    """
    from PIL import Image

    frame = image.convert('RGB').quantize(
        palette=palette,
        dither=Image.Dither.NONE,
    )

    frame.paste(
        GIF_TRANSPARENT_INDEX,
        None,
        image.getchannel('A').point(
            lambda alpha: 255 * (alpha <= GIF_ALPHA_THRESHOLD),
        ),
    )

    return frame


def check_gif_frame_rate(playback: Playback) -> None:
    """
    Refuse a frame rate no GIF can hold.

    Args:
        playback: How the animation runs.

    Raises:
        ValueError: When a frame would last less than a hundredth of a
            second, the shortest delay of the format.

    """
    if playback.frame_rate > GIF_FRAME_RATE_LIMIT:
        msg = (
            f'A GIF holds at most { GIF_FRAME_RATE_LIMIT } frames per second, '
            f'got { playback.frame_rate }'
        )
        raise ValueError(msg)


def gif_delays(durations: Iterable[float]) -> Iterator[int]:
    """
    Round the time each frame is shown for to what a GIF counts in.

    What is rounded is the instant a frame ends at, not how long it
    lasts: the error of a frame is made up for by the next one, where
    rounding each on its own would add them all up.

    Args:
        durations: The time each frame is shown for, in seconds.

    Yields:
        The delay of each frame, in hundredths of a second, never null.

    """
    instant = 0.0
    elapsed = 0

    for seconds in durations:
        instant += min(seconds * GIF_FRAME_RATE_LIMIT, GIF_DELAY_LIMIT)
        delay = max(1, round(instant) - elapsed)
        elapsed += delay

        yield delay


def gif_timed(
        images: Iterable['Image.Image'],
        delays: Iterable[int],
) -> Iterator['Image.Image']:
    """
    Merge the images that do not differ, and write on each its delay.

    Pillow merges them as well and sums their delays, but past the
    longest one the format holds it fails: merged here, they are held
    for that long at most.

    Args:
        images: The paletted frames, in order.
        delays: The delay of each, in hundredths of a second.

    Yields:
        The images that differ from the one before, their delay in the
        ``info`` Pillow reads it from.

    """
    for _, run in groupby(
            zip(images, delays, strict=True),
            key=lambda timed: timed[0].tobytes(),
    ):
        alike = list(run)
        image = alike[0][0]
        delay = sum(delay for _, delay in alike)
        image.info['duration'] = (
            min(delay, GIF_DELAY_LIMIT) * GIF_DELAY_MILLISECONDS
        )

        yield image


def encode_gif(
        frames: Callable[[], Iterable[bytes]],
        size: tuple[int, int],
        *,
        playback: Playback = DEFAULT_PLAYBACK,
) -> bytes:
    """
    Encode a series of raw frames into an animated GIF.

    A GIF holds a duration per image, so holding the state the animation
    starts from and the one it ends on costs no frame at all: the two of
    them are simply shown longer than the rest.

    The format counts in hundredths of a second: the frames last one more
    or one less so that the whole keeps its pace, and one held longer
    than 655.35 seconds is brought down to that.

    The frames are read twice, once to pick the palette they share and
    once to be converted to it, so that none of them has to be kept with
    its alpha channel. Pillow still holds every converted one until the
    file is written, about a byte per pixel.

    A frame coming several times in a row, as the same object, is
    converted once a pass.

    Args:
        frames: What gives the frames, each one rows of RGBA pixels. It
            is called once per reading, and gives the same ones back.
        size: Width and height of the images, in pixels.
        playback: How the animation runs: frame rate, how long the first
            and the last frame are held, and how many times it plays.

    Returns:
        The bytes of the GIF file.

    Raises:
        ImportError: When Pillow is not installed.
        ValueError: When there is no frame to encode, or more than 100
            of them per second.

    """
    if not has_pillow():
        raise ImportError(PILLOW_MISSING)

    check_gif_frame_rate(playback)

    samples = list(convert_runs(
        lambda frame: gif_sample(gif_image(frame, size)), frames(),
    ))

    if not samples:
        msg = 'An animation needs at least one frame'
        raise ValueError(msg)

    palette = gif_palette(samples)
    images = gif_timed(
        convert_runs(
            lambda frame: gif_frame(gif_image(frame, size), palette),
            frames(),
        ),
        gif_delays(playback.durations(len(samples))),
    )

    buffer = io.BytesIO()

    next(images).save(
        buffer,
        format='GIF',
        save_all=True,
        append_images=images,
        loop=playback.loop,
        disposal=GIF_DISPOSAL_BACKGROUND,
        transparency=GIF_TRANSPARENT_INDEX,
    )

    return buffer.getvalue()


def write_gif(
        path: str | Path,
        frames: Callable[[], Iterable[bytes]],
        size: tuple[int, int],
        *,
        playback: Playback = DEFAULT_PLAYBACK,
) -> Path:
    """
    Encode a series of raw frames and write them as an animated GIF.

    The frames come from a framebuffer, so their rows are reversed on
    the way: a file writer has no reason to want them upside down.

    Args:
        path: Destination of the file.
        frames: What gives the frames, each one rows of RGBA pixels. It
            is called once per reading, and gives the same ones back.
        size: Width and height of the images, in pixels.
        playback: How the animation runs: frame rate, how long the first
            and the last frame are held, and how many times it plays.

    Returns:
        The path the animation was written to.

    """
    destination = Path(path)
    destination.write_bytes(
        encode_gif(frames, size, playback=playback),
    )

    return destination


def write_frames(
        path: str | Path,
        frames: Iterable[bytes],
        size: tuple[int, int],
) -> list[Path]:
    """
    Write every frame of an animation as its own PNG file.

    What an animation falls back to when Pillow is missing: the frames
    are numbered next to the file the GIF would have been, and whatever
    encoder the caller has at hand can assemble them. Each one is written
    before the next one is read.

    Args:
        path: Destination the GIF would have been written to. Its stem
            names the frames and its folder holds them.
        frames: The frames, each one rows of RGBA pixels.
        size: Width and height of the images, in pixels.

    Returns:
        The paths the frames were written to, in order.

    """
    destination = Path(path)

    return [
        write_png(
            destination.with_name(f'{ destination.stem }_{index:04d}.png'),
            pixels,
            size,
        )
        for index, pixels in enumerate(frames)
    ]

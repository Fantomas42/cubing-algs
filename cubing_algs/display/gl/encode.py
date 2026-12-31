# ruff: file-ignore[import-outside-top-level]
"""
Image encoding for the GPU rendering backend.

PNG is encoded in pure Python, so that the offscreen mode carries no
dependency beyond moderngl itself.

An animated file is another matter: a GIF takes a color quantization and
an LZW coder, a WebP a whole video codec, none of which is worth writing
again. Pillow does it, and is asked for only when an animation is being
written, never at import time. An animation with no Pillow around, or
with one built without WebP, comes out as a series of PNG frames.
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
from itertools import islice
from pathlib import Path
from typing import TYPE_CHECKING

from cubing_algs.display.files import check_destination
from cubing_algs.display.files import write_file
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import PILLOW_MISSING
from cubing_algs.display.gl.constants import WEBP_MISSING
from cubing_algs.display.gl.constants import convert_runs
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.options import unknown_name
from cubing_algs.exceptions import UnknownOptionError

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

# How many samples that palette is read from at the most, over a minute
# at the default frame rate: timestamps make an animation as long as they
# want, and each sample takes some 50 KiB while the palette is picked.
GIF_SAMPLE_LIMIT = 2048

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

# How far a fine grid moves the color of a pixel at the most, either way,
# for the few colors of a GIF to be mixed: about half of what separates
# two colors of a palette of 255. The grid stays where it is, where an
# error carried from a pixel to the next would make a still part of the
# picture crawl, and every frame weigh its whole size.
GIF_DITHER = 6
GIF_DITHER_GRID = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)

# A WebP counts the delay of a frame in milliseconds, on three bytes.
WEBP_FRAME_RATE_LIMIT = 1000
WEBP_DELAY_LIMIT = 0xFFFFFF

# How close a compressed WebP stays to what was drawn, out of 100, and
# how hard the encoder tries, out of 6.
WEBP_QUALITY = 90
WEBP_METHOD = 4

# What an animation is written as, by the extension of its file.
GIF = 'gif'
WEBP = 'webp'
PNG = 'png'
ANIMATION_FORMATS = {'.webp': WEBP, '.gif': GIF, '.png': PNG}
DEFAULT_EXTENSION = '.gif'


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


def encode_png(pixels: bytes | bytearray, size: tuple[int, int]) -> bytes:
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
    return write_file(path, encode_png(pixels, size))


def has_pillow() -> bool:
    """
    Tell whether Pillow is importable.

    Returns:
        True when an animation can be written as a GIF.

    """
    return find_spec('PIL') is not None


def has_webp() -> bool:
    """
    Tell whether Pillow is there, and was built with WebP.

    Returns:
        True when an animation can be written as a WebP.

    """
    if not has_pillow():
        return False

    from PIL import features

    return bool(features.check('webp'))


def animation_format(path: str | Path, playback: Playback) -> str:
    """
    Read what an animation is written as, or refuse to write it.

    Args:
        path: Where the animation is to be written, a GIF when it
            has no extension.
        playback: How it runs.

    Returns:
        One of the formats of ``ANIMATION_FORMATS``: PNG, a file per
        frame, in place of the one asked for when Pillow cannot write it.

    Raises:
        UnknownOptionError: When the extension names no format.
        ValueError: When the format cannot hold what the playback asks
            for.

    """
    extension = Path(path).suffix.lower() or DEFAULT_EXTENSION

    if extension not in ANIMATION_FORMATS:
        msg = unknown_name(
            'animation extension', extension, ANIMATION_FORMATS,
        )
        raise UnknownOptionError(msg)

    kind = ANIMATION_FORMATS[extension]

    if playback.lossless and kind == GIF:
        msg = 'A GIF holds 256 colors and cannot be lossless, a WebP can'
        raise ValueError(msg)

    if playback.dither and kind != GIF:
        msg = 'Only a GIF is dithered: any other format holds every color'
        raise ValueError(msg)

    if kind == GIF and has_pillow():
        check_frame_rate(playback, GIF_FRAME_RATE_LIMIT, 'GIF')
        return kind

    if kind == WEBP and has_webp():
        check_frame_rate(playback, WEBP_FRAME_RATE_LIMIT, 'WebP')
        return kind

    return PNG


def drawn_image(pixels: bytes, size: tuple[int, int]) -> 'Image.Image':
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


def sampled[Sample](samples: Iterable[Sample]) -> tuple[list[Sample], int]:
    """
    Keep a bounded part of a series of samples, and count them all.

    All of them are kept as long as they fit, a long rest weighing in the
    palette what it does in the animation. Past ``GIF_SAMPLE_LIMIT``, one
    is kept for each image shown, however long it is, and then one image
    out of two, out of four, and so on, all along the animation.

    Args:
        samples: The samples, in order, an image shown for several frames
            giving the same object several times in a row.

    Returns:
        The samples kept, and how many were given.

    """
    every: list[Sample] = []
    apart: list[Sample] = []
    count = shown = 0
    step = 1
    before: Sample | None = None

    for count, sample in enumerate(samples, 1):
        if count <= GIF_SAMPLE_LIMIT:
            every.append(sample)

        if sample is before:
            continue

        before = sample

        if shown % step == 0:
            apart.append(sample)

        shown += 1

        if len(apart) > GIF_SAMPLE_LIMIT:
            apart = apart[::2]
            step *= 2

    return (every if count <= GIF_SAMPLE_LIMIT else apart), count


def gif_palette(samples: Sequence['Image.Image']) -> 'Image.Image':
    """
    Pick the one palette the whole animation is drawn with.

    Quantizing each frame on its own gives every one of them its own
    color table, and colors that drift from frame to frame: the file
    then weighs about twice what it needs to. The palette is read from
    the whole of it, not from the first frame alone, since a rotation
    brings faces into view that were nowhere to be seen at the start.

    Args:
        samples: The frames of the animation, each one sampled down, or
            what ``sampled()`` keeps of them.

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


def gif_grid(size: tuple[int, int]) -> 'Image.Image':
    """
    Build the grid the colors of a dithered GIF are mixed with.

    Args:
        size: Width and height of the frames, in pixels.

    Returns:
        How far each pixel is moved, from 0 to twice ``GIF_DITHER``.

    """
    from PIL import Image

    side = len(GIF_DITHER_GRID)
    steps = side * side - 1
    tile = Image.new('RGB', (side, side))

    for y, row in enumerate(GIF_DITHER_GRID):
        for x, rank in enumerate(row):
            moved = round(2 * GIF_DITHER * rank / steps)
            tile.putpixel((x, y), (moved, moved, moved))

    width, height = size
    grid = Image.new('RGB', size)

    for top in range(0, height, side):
        for left in range(0, width, side):
            grid.paste(tile, (left, top))

    return grid


def gif_frame(
        image: 'Image.Image',
        palette: 'Image.Image',
        grid: 'Image.Image | None' = None,
) -> 'Image.Image':
    """
    Turn one frame into the paletted image a GIF holds.

    The last index of the palette is kept for the transparent color: a
    GIF has no alpha channel, only a color it does not paint, so the
    antialiased fringe of the cube has to fall on one side or the other.

    Args:
        image: The frame, with its alpha channel.
        palette: The palette the whole animation is drawn with.
        grid: What its colors are mixed with, for a dithered animation.

    Returns:
        The frame, as a paletted Pillow image.

    """
    from PIL import Image
    from PIL import ImageChops

    colors = image.convert('RGB')

    if grid is not None:
        colors = ImageChops.add(colors, grid, offset=-GIF_DITHER)

    frame = colors.quantize(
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


def check_frame_rate(playback: Playback, limit: int, name: str) -> None:
    """
    Refuse a frame rate a format cannot hold.

    Args:
        playback: How the animation runs.
        limit: The most frames per second of the format.
        name: What the format is called.

    Raises:
        ValueError: When a frame would last less than the shortest delay
            of the format.

    """
    if playback.frame_rate > limit:
        msg = (
            f'A { name } holds at most { limit } frames per second, '
            f'got { playback.frame_rate }'
        )
        raise ValueError(msg)


def frame_delays(
        durations: Iterable[float],
        rate: int = GIF_FRAME_RATE_LIMIT,
        longest: int = GIF_DELAY_LIMIT,
) -> Iterator[int]:
    """
    Round the time each frame is shown for to what a format counts in.

    What is rounded is the instant a frame ends at, not how long it
    lasts: the error of a frame is made up for by the next one, where
    rounding each on its own would add them all up.

    Args:
        durations: The time each frame is shown for, in seconds.
        rate: What the format counts in, as a share of a second: the
            hundredths of a GIF when left out.
        longest: The longest delay it holds.

    Yields:
        The delay of each frame, as many of those, never null.

    """
    instant = 0.0
    elapsed = 0

    for seconds in durations:
        instant += min(seconds * rate, longest)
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

    check_frame_rate(playback, GIF_FRAME_RATE_LIMIT, 'GIF')

    samples, count = sampled(convert_runs(
        lambda frame: gif_sample(drawn_image(frame, size)), frames(),
    ))

    if not samples:
        msg = 'An animation needs at least one frame'
        raise ValueError(msg)

    palette = gif_palette(samples)
    grid = gif_grid(size) if playback.dither else None
    images = gif_timed(
        convert_runs(
            lambda frame: gif_frame(drawn_image(frame, size), palette, grid),
            frames(),
        ),
        frame_delays(playback.durations(count)),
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
    return write_file(path, encode_gif(frames, size, playback=playback))


def encode_webp(
        frames: Callable[[], Iterable[bytes]],
        size: tuple[int, int],
        runs: Sequence[int],
        *,
        playback: Playback = DEFAULT_PLAYBACK,
) -> bytes:
    """
    Encode a series of raw frames into an animated WebP.

    Every color of a frame is kept, and what is half transparent in it.
    As in a GIF, holding the two ends of the animation costs no image.

    The frames are read once and given to the encoder one by one: what is
    kept is the compressed file, and a couple of them. Hence ``runs``:
    Pillow wants to know how many images there are, and how long each is
    shown for, before it is given the first.

    Args:
        frames: What gives the frames, each one rows of RGBA pixels.
        size: Width and height of the images, in pixels.
        runs: How many frames in a row show each image, which is then
            written once.
        playback: How the animation runs: frame rate, how long the first
            and the last frame are held, how many times it plays, and
            whether every pixel is kept.

    Returns:
        The bytes of the WebP file.

    Raises:
        ImportError: When Pillow is not installed, or without WebP.
        ValueError: When there is no frame to encode, or more than 1000
            of them per second.

    """
    if not has_webp():
        raise ImportError(WEBP_MISSING)

    check_frame_rate(playback, WEBP_FRAME_RATE_LIMIT, 'WebP')

    if not runs:
        msg = 'An animation needs at least one frame'
        raise ValueError(msg)

    from cubing_algs.display.gl.reel import Reel

    delays = frame_delays(
        playback.durations(sum(runs)), WEBP_FRAME_RATE_LIMIT, WEBP_DELAY_LIMIT,
    )
    shown = iter(frames())

    # An image shown for several frames comes that many times
    images = (
        drawn_image([next(shown) for _ in range(run)][-1], size)
        for run in runs
    )

    buffer = io.BytesIO()

    Reel(images, size, len(runs)).save(
        buffer,
        format='WEBP',
        save_all=True,
        duration=[
            min(sum(islice(delays, run)), WEBP_DELAY_LIMIT) for run in runs
        ],
        loop=playback.loop,
        lossless=playback.lossless,
        quality=WEBP_QUALITY,
        method=WEBP_METHOD,
    )

    return buffer.getvalue()


def write_webp(
        path: str | Path,
        frames: Callable[[], Iterable[bytes]],
        size: tuple[int, int],
        runs: Sequence[int],
        *,
        playback: Playback = DEFAULT_PLAYBACK,
) -> Path:
    """
    Encode a series of raw frames and write them as an animated WebP.

    Args:
        path: Destination of the file.
        frames: What gives the frames, each one rows of RGBA pixels,
            bottom row first.
        size: Width and height of the images, in pixels.
        runs: How many frames in a row show each image.
        playback: How the animation runs.

    Returns:
        The path the animation was written to.

    """
    return write_file(
        path, encode_webp(frames, size, runs, playback=playback),
    )


def write_frames(
        path: str | Path,
        frames: Iterable[bytes],
        size: tuple[int, int],
) -> list[Path]:
    """
    Write every frame of an animation as its own PNG file.

    What an animation falls back to when Pillow is missing: the frames
    are numbered next to the file the animation would have been, and whatever
    encoder the caller has at hand can assemble them. Each one is written
    before the next one is read. A series that is not finished is taken
    away: nothing would tell it from a shorter animation.

    Args:
        path: Destination of the animation. Its stem
            names the frames and its folder holds them.
        frames: The frames, each one rows of RGBA pixels.
        size: Width and height of the images, in pixels.

    Returns:
        The paths the frames were written to, in order.

    """
    written: list[Path] = []

    try:
        for index, pixels in enumerate(frames):
            written.append(write_png(frame_path(path, index), pixels, size))
    except BaseException:
        for frame in written:
            frame.unlink(missing_ok=True)

        raise

    return written


def frame_path(path: str | Path, index: int) -> Path:
    """
    Name the file of a frame, next to the one of the animation.

    Args:
        path: Destination of the animation.
        index: The number of the frame.

    Returns:
        The path of the frame.

    """
    destination = Path(path)

    return destination.with_name(f'{ destination.stem }_{index:04d}.png')


def animation_kind(path: str | Path, playback: Playback) -> str:
    """
    Settle what an animation is written as, before any of it is drawn.

    Args:
        path: Where the animation is to be written.
        playback: How it runs.

    Returns:
        What ``animation_format()`` says, the place being one that can be
        written to.

    """
    kind = animation_format(path, playback)
    check_destination(frame_path(path, 0) if kind == PNG else path)

    return kind


def write_animation(  # ruff: ignore[too-many-parameters]
        kind: str,
        path: str | Path,
        frames: Callable[[], Iterable[bytes]],
        size: tuple[int, int],
        runs: Sequence[int],
        *,
        playback: Playback = DEFAULT_PLAYBACK,
) -> list[Path]:
    """
    Write an animation as the format it was asked for.

    Args:
        kind: What it is written as, as ``animation_format()`` tells it.
        path: Destination of the file, or of the numbered ones.
        frames: What draws the whole series, called once per reading.
        size: Width and height of the frames, in pixels.
        runs: How many frames in a row each image is shown for.
        playback: How the animation runs.

    Returns:
        The paths written to: the animation alone, or one per frame.

    """
    if kind == GIF:
        return [write_gif(path, frames, size, playback=playback)]

    if kind == WEBP:
        return [write_webp(path, frames, size, runs, playback=playback)]

    return write_frames(path, frames(), size)

# ruff: file-ignore[print]
"""
Film an algorithm solving a cube, with a camera of one's own.

The camera dives towards the cube, stands still while the moves are played,
and swings once it is solved. The light is followed from bounce to bounce,
which takes a few seconds an image: try `--size 200 --paths 16` first.

It shows how to go further than the options of `animate()`: `Animation`
says where the pieces are, a `Moment` where they are looked at from, and
`film_studio()` draws them. It requires the `opengl` extra and Pillow.
"""
import argparse
import math
from collections.abc import Iterator
from dataclasses import dataclass
from dataclasses import replace
from pathlib import Path

from PIL import Image

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.film import Frame
from cubing_algs.display.gl.film import Moment
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import film_studio
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import Vec3
from cubing_algs.display.options import SCENERIES
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.invert import invert_moves
from cubing_algs.vcube import VCube

# When the first move starts, when the camera is there, and how long it
# swings for after the last move, in seconds.
INTRO = 1.9
LANDING = 2.1
FINALE = 1.6

# The cube and the camera are turned together by this many degrees: the
# light comes from the side, and the colored shadow stays in the picture.
LIGHT = 90

# An image is made of this many moments, over half of the time it lasts.
MOMENTS = 6
SHUTTER = 0.5


@dataclass(frozen=True)
class Script:
    """What is played, on what, and how long a quarter turn lasts."""

    moves: str
    cube: int
    turn: float
    material: str
    shape: str
    palette: str


SCRIPTS = {
    't-perm': Script(
        "R U R' U' R' F R2 U' R' U' R U R' F'",
        3, 0.16, 'glass', 'cube', 'neon',
    ),
    # Squares one inside the other, made by slices alone
    'slices-5x5': Script(
        "3R 3U 3R' 3U' 2-4Uw 2-4Rw 2-4Uw' 2-4Rw'",
        5, 0.24, 'glass', 'cube', 'neon',
    ),
    # A checkerboard, by every other slice
    'slices-7x7': Script(
        '2R2 4R2 6R2 2U2 4U2 6U2 2F2 4F2 6F2',
        7, 0.22, 'metal', 'balls', 'studio',
    ),
}


def describe(script: Script, size: int) -> Presentation:
    """
    Describe the picture.

    Returns:
        A cube on a pearl ground, the light being followed.

    """
    return replace(
        Presentation.from_options({
            'material': script.material,
            'shape': script.shape,
            'palette': script.palette,
            'scenery': replace(
                SCENERIES['day'], ground='#e4e9ee', shine=0.35,
            ),
            'quality': 'poster',
            'image_size': size,
            'distance': 8.0,
        }),
        orientation=Quat.from_axis_angle(
            Vec3(0.0, 1.0, 0.0), math.radians(LIGHT),
        ),
    )


def aim(base: OrbitCamera, moment: float, solved: float) -> OrbitCamera:
    """
    Tell where the camera is.

    Args:
        base: The camera framing the cube.
        moment: The time since the film started, in seconds.
        solved: When the last move ends.

    Returns:
        The camera at that time.

    """
    away = max(1 - moment / LANDING, 0.0) ** 2.2
    share = min(max((moment - solved) / FINALE, 0.0), 1.0)
    swing = share * share * (3 - 2 * share)

    return replace(
        base,
        yaw=math.radians(LIGHT + 28 - 160 * away + 4 * moment + 75 * swing),
        pitch=math.radians(32 + 10 * away - 14 * swing),
        distance=base.distance * (0.9 + 1.7 * away - 0.06 * swing),
    )


def shoot(script: Script, look: Presentation, rate: int) -> Iterator[Frame]:
    """
    Play the film, from the case to the solved cube.

    Yields:
        The moments each image is made of.

    """
    moves = parse_moves(script.moves)
    cube = VCube(size=script.cube)
    cube.rotate(moves.transform(invert_moves))

    animation = Animation(cube, '', look, duration=script.turn)
    animation.extend(moves, at=INTRO)
    animation.load()

    base = look.camera(animation.geometry.radius)
    solved = max(cue.end for cue in animation.cues())
    clock = 0.0

    for number in range(round((solved + FINALE) * rate)):
        frame = []

        for step in range(MOMENTS):
            moment = (number + SHUTTER * step / MOMENTS) / rate
            scene = animation.advance(moment - clock)
            clock = moment
            frame.append(Moment(scene, aim(base, moment, solved)))

        yield tuple(frame)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    'script',
    nargs='?',
    choices=SCRIPTS,
    default='slices-5x5',
    help='What to film (default: slices-5x5)',
)
parser.add_argument(
    '-o', '--out',
    type=Path,
    default=Path('film.webp'),
    help='The WebP to write (default: film.webp)',
)
parser.add_argument(
    '-s', '--size',
    type=int,
    default=480,
    help='Width and height of the images, in pixels (default: 480)',
)
parser.add_argument(
    '-p', '--paths',
    type=int,
    default=128,
    help='Samples a pixel is given: more is slower, less is grainy '
    '(default: 128)',
)
parser.add_argument(
    '-r', '--rate',
    type=int,
    default=30,
    help='Images per second (default: 30)',
)
args = parser.parse_args()

look = describe(SCRIPTS[args.script], args.size)
frames = list(shoot(SCRIPTS[args.script], look, args.rate))
images = []

with film_studio(
        frames[0][0].scene.geometry, look, paths=args.paths,
) as draw:
    for number, frame in enumerate(frames, 1):
        # What is read from the GPU has its bottom row first
        images.append(
            Image.frombytes('RGBA', look.size, draw(frame))
            .transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            .convert('RGB'),
        )
        print(f'\r{ number }/{ len(frames) }', end='', flush=True)

# Every image is written whole (kmax): the camera moves, so nothing of an
# image is worth keeping for the next one
images[0].save(
    args.out,
    save_all=True,
    append_images=images[1:],
    duration=round(1000 / args.rate),
    loop=0,
    quality=80,
    kmin=0,
    kmax=1,
)
print(f'\n{ args.out }')

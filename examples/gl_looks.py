# ruff: file-ignore[print]
"""
Draw an algorithm in a few looks picked at random, and tell how.

Each picture goes to a file of its own, and the command line that makes it
again is printed: keep the one you like. It requires the `opengl` extra.
"""
import argparse
from pathlib import Path
from random import choice

from cubing_algs.display.exhibit import Exhibit
from cubing_algs.display.exhibit import axes
from cubing_algs.display.exhibit import chosen
from cubing_algs.display.exhibit import is_motion
from cubing_algs.vcube import VCube

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    'algorithm',
    nargs='?',
    default="R U R' U'",
    help='Algorithm to apply before rendering (default: "R U R\' U\'")',
)
parser.add_argument(
    '-c', '--count',
    type=int,
    default=4,
    help='How many looks to draw (default: 4)',
)
parser.add_argument(
    '-o', '--directory',
    type=Path,
    default=Path(),
    help='Where the pictures go (default: here)',
)
args = parser.parse_args()

cube = VCube()
cube.rotate(args.algorithm)

for number in range(1, args.count + 1):
    # An image shows nothing of what is about motion
    look = {
        # ruff: ignore[suspicious-non-cryptographic-random-usage]
        name: choice(values) for name, values in axes().items()
        if not is_motion(name) and name != 'quality'
    }
    path = args.directory / f'look-{ number }.png'
    path.write_bytes(cube.render(**look))

    print(f'{ path }: { Exhibit(args.algorithm, chosen(look)).command }')

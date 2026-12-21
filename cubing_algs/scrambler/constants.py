"""Constants for scramble generation."""
import os
from random import Random
from typing import Final

CROSS_DIFFICULTIES = {
    'easy': 3,
    'normal': 5,
    'hard': 7,
}

MOVES_AUF: Final[list[str]] = [
    '',
    'U',
    'U2',
    "U'",
]

EXCLUDE_ODD_FACES_RH: Final[set[str]] = {'D', 'L', 'B'}
EXCLUDE_ODD_FACES_LH: Final[set[str]] = {'D', 'R', 'B'}

# ruff: ignore[suspicious-non-cryptographic-random-usage]
DEFAULT_RNG: Final[Random] = Random()

# A forked child would otherwise draw the same scrambles as its parent:
# Python reseeds the generator of the module random after a fork,
# not the instances created elsewhere. Windows has no fork.
if hasattr(os, 'register_at_fork'):  # pragma: no branch
    os.register_at_fork(after_in_child=DEFAULT_RNG.seed)

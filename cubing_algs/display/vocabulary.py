"""
The triggers the syntax highlighting names, and where they are.

It reads the catalogue of ``cubing_algs.triggers``, and goes further than
the ergonomics do: triggers played on other faces, the wide slots and the
M-U chains. None of it is an ergonomic judgment: ``find_trigger_patterns()``
keeps its own search, which the scores are calibrated on.
"""
from collections.abc import Iterator
from functools import cache
from typing import Final
from typing import NamedTuple

from cubing_algs.algorithm import Algorithm
from cubing_algs.ergonomics import normalize_algorithm_string
from cubing_algs.ergonomics import normalize_moves_string
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.offset import offset_moves
from cubing_algs.triggers import TRIGGER_PATTERNS

SLOT_WIDE: Final[str] = 'Slot Wide'
M_U_CHAIN: Final[str] = 'M-U Chain'

# What the catalogue of the ergonomics does not know.
WIDE_SLOT_FORMS: Final[tuple[str, ...]] = tuple(
    f'{ opening } { turn } { closing }'
    for opening, closing in (
        ('Rw', "Rw'"), ("Rw'", 'Rw'), ('Lw', "Lw'"), ("Lw'", 'Lw'),
    )
    for turn in ('U', "U'", 'U2')
)

# The moves a legend shows for each trigger, in its order.
TRIGGER_MOVES: Final[dict[str, str]] = {
    **{pattern.name: pattern.moves for pattern in TRIGGER_PATTERNS},
    SLOT_WIDE: "Rw U Rw'",
    M_U_CHAIN: "M' U M'",
}

# Turned around the cube, a sledgehammer is a hedgeslammer: they only have
# the forms of the catalogue, which are all those of the side faces.
FIXED_TRIGGERS: Final[frozenset[str]] = frozenset(
    {'Sledgehammer', 'Hedgeslammer'},
)

# A slot is on the side of the cube: its triggers only turn around it.
TURNS: Final[tuple[str, ...]] = ('', 'y', 'y2', "y'")
TILTS: Final[tuple[str, ...]] = ('', 'x', 'x2', "x'", 'z', "z'")

CHAIN_MINIMUM: Final[int] = 3

# A trigger is worth the square of its length: a Sune beats the two slots it
# is made of. Turned on other faces it is worth less, so that it takes the
# moves left over, and never breaks a Sexy Move apart.
TURNED_WORTH: Final[float] = 0.45


class Trigger(NamedTuple):
    """A trigger found in an algorithm, from ``start`` to ``end`` excluded."""

    name: str
    # Places among the moves, the pauses left out
    start: int
    end: int
    worth: float
    # Whether it is the main form of the catalogue
    is_canonical: bool


class Reading(NamedTuple):
    """The best way to cut the end of an algorithm into triggers."""

    worth: float = 0.0
    # Negative, the fewer the better
    pieces: int = 0
    canonical: int = 0
    triggers: tuple[Trigger, ...] = ()

    @property
    def merit(self) -> tuple[float, int, int]:
        """What tells the best of two readings."""
        return self.worth, self.pieces, self.canonical


def turn_cube(moves: str, turn: str) -> str:
    """
    Write moves as they are once the whole cube is turned.

    Args:
        moves: The moves.
        turn: The rotation, empty for none.

    Returns:
        The same moves, on the other faces.

    """
    if not turn:
        return moves

    return str(offset_moves(
        parse_moves(moves),
        turn.removesuffix('2'),
        2 if turn.endswith('2') else 1,
    ))


@cache
def trigger_forms() -> dict[tuple[str, ...], tuple[str, float, bool]]:
    """
    List every way to write a trigger.

    The forms of the catalogue come first, and keep their name. Turned
    around the cube, one that would begin with U or D is left out: that
    move reads as an adjustment before a slot.

    Returns:
        The name of each sequence of moves, its worth, and whether it is
        the canonical form of its trigger.

    """
    catalogue = [
        (pattern.name, moves)
        for pattern in TRIGGER_PATTERNS
        for moves in (
            pattern.moves,
            *(variation.moves for variation in pattern.variations),
        )
    ]
    catalogue.extend((SLOT_WIDE, moves) for moves in WIDE_SLOT_FORMS)

    forms: dict[tuple[str, ...], tuple[str, float, bool]] = {}
    for name, moves in catalogue:
        form = tuple(normalize_moves_string(moves).split())
        forms.setdefault(
            form, (name, len(form) ** 2, moves == TRIGGER_MOVES[name]),
        )

    for name, moves in catalogue:
        if name in FIXED_TRIGGERS:
            continue
        is_slot = name.startswith('Slot ')
        share = 1.0 if is_slot else TURNED_WORTH
        for tilt in ('',) if is_slot else TILTS:
            for turn in TURNS:
                turned = turn_cube(
                    turn_cube(normalize_moves_string(moves), tilt), turn,
                )
                if turned[0] not in 'UD':
                    form = tuple(turned.split())
                    forms.setdefault(
                        form, (name, share * len(form) ** 2, False),
                    )

    return forms


@cache
def longest_form() -> int:
    """
    Measure the longest trigger.

    Returns:
        Its number of moves.

    """
    return max(map(len, trigger_forms()))


def chains_from(moves: list[str], start: int) -> Iterator[int]:
    """
    Follow the M and U moves taking turns, as the last steps of Roux do.

    Args:
        moves: The moves of the algorithm.
        start: The place of the first one.

    Yields:
        The end, excluded, of each chain closed by an M move.

    """
    for place in range(start, len(moves)):
        rank = place - start
        if moves[place][0] != 'MU'[rank % 2]:
            return
        if rank % 2 == 0 and rank + 1 >= CHAIN_MINIMUM:
            yield place + 1


def triggers_from(moves: list[str], start: int) -> Iterator[Trigger]:
    """
    List the triggers beginning at a place.

    Args:
        moves: The moves of the algorithm.
        start: The place of the first move.

    Yields:
        Each of them, whatever comes before or after.

    """
    forms = trigger_forms()

    for end in range(start + 1, min(len(moves), start + longest_form()) + 1):
        found = forms.get(tuple(moves[start:end]))
        if found:
            name, worth, is_canonical = found
            yield Trigger(name, start, end, worth, is_canonical)

    for end in chains_from(moves, start):
        yield Trigger(
            M_U_CHAIN, start, end, (end - start) ** 2, is_canonical=False,
        )


def find_triggers(algorithm: Algorithm) -> list[Trigger]:
    """
    Cut an algorithm into triggers.

    Of all the ways to do it, the one of the highest worth wins, then the
    one with the fewest triggers, then with the most canonical forms.

    Args:
        algorithm: The algorithm.

    Returns:
        The triggers in their order, whose places leave the pauses out.

    """
    moves = normalize_algorithm_string(algorithm).split()
    readings = [Reading()] * (len(moves) + 1)

    for start in reversed(range(len(moves))):
        best = readings[start + 1]
        for trigger in triggers_from(moves, start):
            after = readings[trigger.end]
            reading = Reading(
                after.worth + trigger.worth,
                after.pieces - 1,
                after.canonical + trigger.is_canonical,
                (trigger, *after.triggers),
            )
            if reading.merit > best.merit:
                best = reading
        readings[start] = best

    return list(readings[0].triggers)

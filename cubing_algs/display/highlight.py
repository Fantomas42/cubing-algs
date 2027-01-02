"""
Syntax highlighting of an algorithm, written in a terminal.

It goes in two steps: ``find_highlights()`` tells what each move is there
for, without any color, and ``highlight_algorithm()`` writes it in ANSI. A
``Lens`` chooses what is told: the role of the moves, unless asked otherwise.
"""
import os
import re
from collections.abc import Iterable
from itertools import groupby
from itertools import pairwise
from typing import Final
from typing import NamedTuple

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import RegexPattern
from cubing_algs.constants import AUF_CHAR
from cubing_algs.display.lenses import Lens
from cubing_algs.display.lenses import Mark
from cubing_algs.display.lenses import Role
from cubing_algs.display.lenses import mark_effect
from cubing_algs.display.lenses import mark_hands
from cubing_algs.display.lenses import mark_structure
from cubing_algs.display.slot_map import CUT_MARK
from cubing_algs.display.vcube import color_support
from cubing_algs.display.vocabulary import TRIGGER_MOVES
from cubing_algs.display.vocabulary import find_triggers
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.offset import offset_moves
from cubing_algs.transform.trim import is_trim_target

RESET: Final[str] = '\x1b[0m'
UNDERLINE: Final[str] = '\x1b[4m'

# The slot triggers are everywhere: not in bold, they leave the others stand
# out.
SLOT_INK: Final[str] = '\x1b[38;5;79m'

# One ink per trigger, those built on one another in close shades: the sexy
# moves are red, the sledgehammers blue, both together purple, and the sunes
# yellow.
TRIGGER_INKS: Final[dict[str, str]] = {
    'Sexy Move': '\x1b[1;38;5;167m',
    'Double Sexy': '\x1b[1;38;5;174m',
    'Triple Sexy': '\x1b[1;38;5;131m',
    'Wide Sexy': '\x1b[1;38;5;181m',
    'Sexy + Sledge': '\x1b[1;38;5;135m',
    'Sledgehammer': '\x1b[1;38;5;39m',
    'Hedgeslammer': '\x1b[1;38;5;117m',
    'Sune': '\x1b[1;38;5;185m',
    'Sune Trigger': '\x1b[1;38;5;143m',
    'Anti-Sune': '\x1b[1;38;5;214m',
    'Sane Trigger': '\x1b[1;38;5;222m',
    'T-Perm Trigger': '\x1b[1;38;5;107m',
    'Niklas': '\x1b[1;38;5;213m',
    'Slot Extract': SLOT_INK,
    'Slot Insert': SLOT_INK,
    'Slot Extended': SLOT_INK,
    'Slot Wide': SLOT_INK,
    'M-U Chain': '\x1b[1;38;5;51m',
}

ROTATION_ROLES: Final[dict[str, Role]] = {
    'x': Role.ROTATION_X,
    'y': Role.ROTATION_Y,
    'z': Role.ROTATION_Z,
}

# The triggers have their own inks, and the other moves none.
ROLE_INKS: Final[dict[Role, str]] = {
    Role.PLAIN: '',
    Role.MERGE: '\x1b[48;5;124;38;5;231m',
    Role.PRE_AUF: '\x1b[4;38;5;104m',
    Role.POST_AUF: '\x1b[4;38;5;68m',
    Role.ROTATION_X: '\x1b[38;2;192;112;255m',
    Role.ROTATION_Y: '\x1b[38;2;255;96;160m',
    Role.ROTATION_Z: '\x1b[38;2;160;255;96m',
    Role.SLICE: '\x1b[38;5;45m',
    Role.WIDE: '\x1b[38;5;201m',
    Role.PAUSE: '\x1b[38;5;208m',
    # The more is open, the warmer.
    Role.OPEN_1: '\x1b[38;5;114m',
    Role.OPEN_2: '\x1b[38;5;184m',
    Role.OPEN_3: '\x1b[38;5;214m',
    Role.OPEN_4: '\x1b[38;5;203m',
    Role.OPEN_5: '\x1b[38;5;197m',
    # A hand keeps its color when it moves, and is underlined.
    Role.RIGHT: '\x1b[38;5;215m',
    Role.RIGHT_REGRIP: '\x1b[4;38;5;215m',
    Role.LEFT: '\x1b[38;5;75m',
    Role.LEFT_REGRIP: '\x1b[4;38;5;75m',
    Role.EITHER: '\x1b[2m',
    Role.EITHER_REGRIP: '\x1b[2;4m',
    # What is undone has the color of what it undoes, in italics.
    Role.SETUP: '\x1b[38;5;111m',
    Role.SETUP_UNDONE: '\x1b[3;38;5;111m',
    Role.ACTION: '\x1b[1m',
    Role.PART_A: '\x1b[38;5;222m',
    Role.PART_A_UNDONE: '\x1b[3;38;5;222m',
    Role.PART_B: '\x1b[38;5;176m',
    Role.PART_B_UNDONE: '\x1b[3;38;5;176m',
}

# The closest inks of a terminal limited to 256 colors.
INDEXED_INKS: Final[dict[Role, str]] = {
    Role.ROTATION_X: '\x1b[38;5;135m',
    Role.ROTATION_Y: '\x1b[38;5;205m',
    Role.ROTATION_Z: '\x1b[38;5;155m',
}

TIME_INK: Final[str] = '\x1b[38;5;240m'

# The brackets, from the outermost to the innermost: a separator has the ink
# of the brackets it is in.
BRACKET_INKS: Final[tuple[str, ...]] = (
    '\x1b[1;38;5;226m',
    '\x1b[1;38;5;208m',
    '\x1b[1;38;5;196m',
    '\x1b[1;38;5;199m',
)

# A bracket, a separator, or the moves found between them.
NOTATION_TOKEN: Final[RegexPattern] = re.compile(
    r'[\[\],:]|[^\[\],:\s]+(?: +[^\[\],:\s]+)*',
)


class Highlight(NamedTuple):
    """Moves in a row sharing a role, from ``start`` to ``end`` excluded."""

    role: Role
    start: int
    end: int
    # Name of the trigger, empty for the other roles
    trigger: str = ''
    # Whether the first two layers are whole again just before
    is_cut: bool = False

    @property
    def label(self) -> str:
        """The name of the trigger, or of the role."""
        return self.trigger or self.role.value

    @property
    def ink(self) -> str:
        """The ANSI code of the color, empty for the plain moves."""
        if self.trigger:
            return TRIGGER_INKS[self.trigger]
        if not true_color_support() and self.role in INDEXED_INKS:
            return INDEXED_INKS[self.role]

        return ROLE_INKS[self.role]


def true_color_support() -> bool:
    """
    Tell if the terminal announces more than 256 colors.

    Returns:
        True when any color can be written.

    """
    return os.getenv('COLORTERM', '') in {'truecolor', '24bit'}


def is_mergeable(first: Move, second: Move) -> bool:
    """
    Tell if two moves in a row turn the same layers, and could be one.

    Recorded moves are left alone: a cube tells a half turn as two
    quarter turns.

    Args:
        first: The first move.
        second: The one following it.

    Returns:
        True when one move, or none, does the same.

    """
    return (
        not first.is_pause
        and not first.is_timed
        and not second.is_timed
        and first.layer == second.layer
        and first.raw_base_move == second.raw_base_move
    )


def follow_face(face: str, rotation: Move, *, back: bool) -> str:
    """
    Name a face as it is seen once the cube is turned.

    Args:
        face: The face, as it was seen before.
        rotation: The rotation done.
        back: Whether the face was seen after it instead.

    Returns:
        Where the same layer is.

    """
    # The offset tables are those of the opposite rotation
    prime = '' if rotation.is_counter_clockwise ^ back else "'"

    return offset_moves(
        Algorithm([Move(face)]),
        rotation.base_move + prime,
        2 if rotation.is_double else 1,
    )[0].base_move


def find_aufs(
        algorithm: Algorithm,
        taken: Iterable[int],
        *,
        back: bool = False,
) -> list[int]:
    """
    Find the moves adjusting the U face at one end of an algorithm.

    The layer is followed through the rotations, which change its name.

    Args:
        algorithm: The algorithm.
        taken: The places of the moves having another role.
        back: Whether to look from the last move.

    Returns:
        The places of the moves, none of those taken.

    """
    face = AUF_CHAR
    found = []
    places = range(len(algorithm))

    for place in reversed(places) if back else places:
        move = algorithm[place]

        if place in taken:
            break
        if move.is_rotation_move:
            face = follow_face(face, move, back=back)
        elif is_trim_target(move, face):
            found.append(place)
        elif not move.is_pause:
            break

    return found


def find_move_role(move: Move) -> Role:
    """
    Tell the role a move has on its own.

    Args:
        move: The move.

    Returns:
        Its role, whatever the moves around it.

    """
    if move.is_pause:
        return Role.PAUSE
    if move.is_rotation_move:
        return ROTATION_ROLES[move.base_move]
    if move.is_inner_move:
        return Role.SLICE
    if move.is_wide_move:
        return Role.WIDE

    return Role.PLAIN


def mark_roles(
        algorithm: Algorithm,
        *,
        pre_auf: bool = True,
        post_auf: bool = True,
) -> list[Mark]:
    """
    Tell what each move of an algorithm is there for.

    When several roles fit a move, the first one wins among: a move that
    merges with the next, a trigger, an AUF, the kind of the move.

    Args:
        algorithm: The algorithm.
        pre_auf: Whether the first U moves are an adjustment.
        post_auf: Whether the last ones are.

    Returns:
        One mark per move.

    """
    marks: dict[int, Mark] = {}
    places = [
        place for place, move in enumerate(algorithm) if not move.is_pause
    ]

    for rank, found in enumerate(find_triggers(algorithm)):
        for place in range(places[found.start], places[found.end - 1] + 1):
            marks[place] = Mark(Role.TRIGGER, found.name, rank)

    for place, (first, second) in enumerate(pairwise(algorithm)):
        if is_mergeable(first, second):
            marks[place] = marks[place + 1] = Mark(Role.MERGE)

    for wanted, role, back in (
            (pre_auf, Role.PRE_AUF, False),
            (post_auf, Role.POST_AUF, True),
    ):
        if wanted:
            for place in find_aufs(algorithm, marks, back=back):
                marks[place] = Mark(role)

    return [
        marks.get(place, Mark(find_move_role(move)))
        for place, move in enumerate(algorithm)
    ]


def find_highlights(
        algorithm: Algorithm,
        by: Lens | str = Lens.ROLE,
        *,
        pre_auf: bool = True,
        post_auf: bool = True,
) -> list[Highlight]:
    """
    Group the moves of an algorithm by what a lens tells of them.

    Args:
        algorithm: The algorithm.
        by: What to tell: ``role``, what the moves are there for;
            ``effect``, how many places they leave open in the first two
            layers; ``hands``, the hand playing them; ``structure``, their
            part in the commutators and the conjugates.
        pre_auf: Whether the first U moves are an adjustment, for the
            roles.
        post_auf: Whether the last ones are.

    Returns:
        The moves grouped, in their order, all of them covered.

    """
    lens = Lens(by)
    if lens is Lens.EFFECT:
        marks = mark_effect(algorithm)
    elif lens is Lens.HANDS:
        marks = mark_hands(algorithm)
    elif lens is Lens.STRUCTURE:
        marks = mark_structure(algorithm)
    else:
        marks = mark_roles(algorithm, pre_auf=pre_auf, post_auf=post_auf)

    highlights: list[Highlight] = []
    previous = Mark()
    for mark, group in groupby(
            range(len(algorithm)), key=marks.__getitem__,
    ):
        members = list(group)
        highlights.append(Highlight(
            mark.role,
            members[0],
            members[-1] + 1,
            mark.trigger,
            is_cut=lens is Lens.EFFECT and mark.rank > previous.rank,
        ))
        previous = mark

    return highlights


def write_moves(moves: Iterable[Move], ink: str) -> str:
    """
    Write moves in one color, their times in gray.

    Args:
        moves: The moves.
        ink: The ANSI code of the color, empty for none.

    Returns:
        The moves with ANSI colors.

    """
    moves = list(moves)
    reset = RESET if ink else ''

    if not any(move.is_timed for move in moves):
        return f'{ ink }{ " ".join(map(str, moves)) }{ reset }'

    return ' '.join(
        f'{ ink }{ str(move).removesuffix(move.time) }{ reset }'
        + (f'{ TIME_INK }{ move.time }{ RESET }' if move.is_timed else '')
        for move in moves
    )


def highlight_algorithm(
        algorithm: Algorithm,
        by: Lens | str = Lens.ROLE,
        *,
        pre_auf: bool = True,
        post_auf: bool = True,
) -> str:
    """
    Write an algorithm with a color for what a lens tells of each move.

    The moves are written as they are. Of two triggers of the same color
    following each other, the second is underlined. By effect, a bar is
    added where the first two layers are whole again before the end.

    Args:
        algorithm: The algorithm to write.
        by: What to tell, as for ``find_highlights()``.
        pre_auf: Whether the first U moves are an adjustment.
        post_auf: Whether the last ones are.

    Returns:
        The algorithm with ANSI colors, or without any when the terminal
        has none.

    """
    if not color_support():
        return ' '.join(map(str, algorithm))

    parts: list[str] = []
    previous = ''

    for highlight in find_highlights(
            algorithm, by, pre_auf=pre_auf, post_auf=post_auf,
    ):
        ink = highlight.ink

        if highlight.is_cut:
            parts.append(f'{ TIME_INK }{ CUT_MARK }{ RESET }')

        if highlight.trigger and ink == previous:
            ink += UNDERLINE

        parts.append(
            write_moves(algorithm[highlight.start:highlight.end], ink),
        )
        previous = ink

    return ' '.join(parts)


def highlight_notation(notation: str) -> str:
    """
    Color a commutator and conjugate notation.

    The brackets and their separators are colored by depth. An AUF is only
    looked for out of the brackets, and no trigger goes over one of them.

    Args:
        notation: The notation, e.g. ``[F: [R, U]]``.

    Returns:
        The notation with ANSI colors, or as it is when the terminal has
        none.

    """
    if not color_support():
        return notation

    parts: list[str] = []
    written = 0
    depth = 0

    for token in NOTATION_TOKEN.finditer(notation):
        text = token[0]
        parts.append(notation[written:token.start()])

        if text in '[],:':
            depth += text == '['
            ink = BRACKET_INKS[(depth - 1) % len(BRACKET_INKS)]
            parts.append(f'{ ink }{ text }{ RESET }')
            depth -= text == ']'
        else:
            parts.append(highlight_algorithm(
                parse_moves(text),
                pre_auf=not notation[:token.start()].strip(),
                post_auf=not notation[token.end():].strip(),
            ))

        written = token.end()

    return ''.join([*parts, notation[written:]])


def trigger_legend(algorithms: Iterable[Algorithm]) -> list[str]:
    """
    Name the triggers of several algorithms, with their moves, in color.

    Args:
        algorithms: The algorithms.

    Returns:
        One line per trigger, none without any trigger or any color.

    """
    if not color_support():
        return []

    found = {
        trigger.name
        for algorithm in algorithms
        for trigger in find_triggers(algorithm)
    }

    width = max(map(len, found), default=0)

    return [
        f'{ name:<{ width }}  { TRIGGER_INKS[name] }{ moves }{ RESET }'
        for name, moves in TRIGGER_MOVES.items()
        if name in found
    ]


def role_legend(
        algorithm: Algorithm,
        by: Lens | str = Lens.ROLE,
        *,
        color: bool = True,
) -> list[str]:
    """
    Name every role found in an algorithm, with the first moves having it.

    Args:
        algorithm: The algorithm.
        by: What to tell, as for ``find_highlights()``.
        color: Whether to color the moves, if the terminal can.

    Returns:
        One line per role or trigger, in the order of the algorithm.

    """
    found: dict[str, Highlight] = {}
    for highlight in find_highlights(algorithm, by):
        if highlight.role:
            found.setdefault(highlight.label, highlight)

    width = max(map(len, found), default=0)
    colored = color and color_support()

    return [
        f'{ label:<{ width }}  ' + (
            write_moves(moves, highlight.ink) if colored
            else ' '.join(map(str, moves))
        )
        for label, highlight in found.items()
        for moves in [algorithm[highlight.start:highlight.end]]
    ]

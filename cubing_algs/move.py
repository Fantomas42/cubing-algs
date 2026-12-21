"""
Move representation for Rubik's cube algorithms.

This module defines the Move class, which represents a single move in a
Rubik's cube algorithm, along with properties to identify move types and
transformations between different notations.
"""
from collections import UserString
from functools import cached_property
from threading import Lock
from typing import ClassVar
from typing import Self
from typing import cast

from cubing_algs.constants import ALL_BASIC_MOVES
from cubing_algs.constants import DOUBLE_CHAR
from cubing_algs.constants import INNER_MOVES
from cubing_algs.constants import INVERT_CHAR
from cubing_algs.constants import LAYER_RANGE
from cubing_algs.constants import LAYER_SPLIT
from cubing_algs.constants import MAX_CUBE_SIZE
from cubing_algs.constants import OUTER_MOVES
from cubing_algs.constants import PAUSE_CHAR
from cubing_algs.constants import ROTATIONS
from cubing_algs.constants import WIDE_CHAR

SIGN_MOVE_EXCLUDED = frozenset({WIDE_CHAR, *ROTATIONS})
CLOCKWISE_EXCLUDED = frozenset({DOUBLE_CHAR, INVERT_CHAR})

MOVE_CACHE_SIZE = 4096

# Enough for nanoseconds since 1970, and short enough for every reader
# of a time: int() refuses more than sys.get_int_max_str_digits() digits,
# and a float overflows past 308.
MAX_TIME_DIGITS = 19


def layer_number(digits: str) -> int:
    """
    Read a layer number, any number too long to be a layer as one more.

    The digits are measured before being converted: int() refuses
    strings longer than sys.get_int_max_str_digits(), and a layer
    has at most as many digits as MAX_CUBE_SIZE.

    Returns:
        The layer number, or MAX_CUBE_SIZE + 1 when it has too many
        digits.

    """
    digits = digits.lstrip('0') or '0'
    if len(digits) > len(str(MAX_CUBE_SIZE)):
        return MAX_CUBE_SIZE + 1
    return int(digits)


class Move(UserString):  # ruff: ignore[too-many-public-methods]
    """
    Represents a single move in a Rubik's cube algorithm.

    Extends UserString to provide string-like behavior while adding properties
    for move validation and transformation.

    A move consists of an optional layer impacted (such as 2, 3-4),
    a base move (letter) and optional modifiers (such as ', 2, w).

    Move objects must be treated as immutable.
    All properties are cached via cached_property;
    mutating self.data after construction will silently return stale values.

    Examples of valid moves: U, R', F2, Rw, M, x, 3-4Rw, 2F
    """

    _cache: ClassVar[dict[str, 'Move']] = {}
    _cache_lock: ClassVar[Lock] = Lock()

    def __new__(cls, seq: str | UserString = '') -> Self:
        """
        Return a cached instance for the given move string.

        Timed moves are unique by nature and never cached; the others
        are kept up to MOVE_CACHE_SIZE, the oldest evicted first,
        so that a stream of distinct strings cannot grow the memory.
        A miss is settled under a lock: reading the oldest key and
        deleting it are two steps another thread could interleave.
        """
        key = seq if type(seq) is str else (
            seq.data if isinstance(seq, UserString) else str(seq)
        )
        instance = cls._cache.get(key)
        if instance is None:
            if '@' in key:
                return super().__new__(cls)
            with cls._cache_lock:
                instance = cls._cache.get(key)
                if instance is None:
                    instance = super().__new__(cls)
                    if len(cls._cache) >= MOVE_CACHE_SIZE:
                        del cls._cache[next(iter(cls._cache))]
                    cls._cache[key] = instance
        return cast('Self', instance)

    def __init__(self, seq: str | UserString = '') -> None:
        """Initialize the move, skipping if already cached."""
        if hasattr(self, 'data'):
            return
        super().__init__(seq)

    def __repr__(self) -> str:
        """
        Return a string representation that can be used
        to recreate the move.

        Returns:
            A Python expression that can recreate this Move object.

        """
        return f'Move({self.data!r})'

    # Parsing

    @cached_property
    def layer_move_modifier_time(self) -> tuple[str, str, str, str]:
        """
        Parse the move string into its component parts.

        Assumes non-empty data.
        """
        layer = ''
        move = ''
        modifier = ''
        time = ''

        layer_match = LAYER_SPLIT.match(self.data)
        if layer_match:
            layer = layer_match.groups()[1]

        kept = self.data[len(layer):]
        if '@' in self.data:
            # A second time stays in the modifier, which is then invalid
            kept, time = kept.rsplit('@', 1)
            time = f'@{ time }'

        if WIDE_CHAR in kept:
            move, modifier = kept.split(WIDE_CHAR, 1)
            move += WIDE_CHAR
        else:
            move = kept[:1]
            modifier = kept[1:]

        self.__dict__['layer'] = layer
        self.__dict__['raw_base_move'] = move
        self.__dict__['modifier'] = modifier
        self.__dict__['time'] = time
        return layer, move, modifier, time

    @cached_property
    def layer(self) -> str:
        """
        Extract the layer prefix of the move as a string.

        Returns:
            The raw layer string.

        Examples:
            '' for 'R'
            '2' for '2Rw'
            '3-4' for '3-4Rw'

        """
        return self.layer_move_modifier_time[0]

    @cached_property
    def layers(self) -> range:
        """
        Range of 0-indexed layer numbers affected by this move.

        A range rather than a list: a trusted move may carry any layer
        number, and its layers are never listed.

        Returns:
            The ascending range of layers affected.

        Examples:
            'R' → range(0, 1)
            'Rw' → range(0, 2)
            '3Rw' → range(0, 3)
            '3-4Rw' → range(2, 4)
            '2R' → range(1, 2)

        """
        if not self.layer:
            # No layer prefix: wide moves include layers 0 and 1,
            # others only 0
            if self.is_wide_move:
                return range(2)
            return range(1)
        if '-' not in self.layer:
            # Single layer prefix: wide moves include layers 0..n,
            # others only layer n-1
            layer = int(self.layer)
            if self.is_wide_move:
                return range(layer)
            return range(layer - 1, layer)

        # Range layer prefix: e.g. '3-4' → layers 2 and 3
        start, end = self.layer.split('-', 1)

        return range(int(start) - 1, int(end))

    @cached_property
    def base_move(self) -> str:
        """
        Extract the base letter of the move without modifiers.

        For standard notation, returns the first character.
        For SiGN notation, returns the uppercase of the move.
        """
        if self.is_sign_move:
            return self.raw_base_move[:1].upper()
        return self.raw_base_move[:1]

    @cached_property
    def raw_base_move(self) -> str:
        """
        Extract the base letter of the move without modifiers
        keeping original notation.

        For standard notation, returns the first two characters.
        For SiGN notation, returns the first character.
        """
        return self.layer_move_modifier_time[1]

    @cached_property
    def modifier(self) -> str:
        """
        Extract the modifier part of the move.

        This includes rotation direction (' for counterclockwise) or
        repetition (2 for double moves).
        """
        return self.layer_move_modifier_time[2]

    @cached_property
    def time(self) -> str:
        """Extract the time part of the move."""
        return self.layer_move_modifier_time[3]

    @cached_property
    def timed(self) -> int:
        """Integer version of the timed move."""
        if self.time:
            return int(self.time[1:])
        return 0

    # Validation

    @cached_property
    def is_valid_layer(self) -> bool:
        """
        Check if the layer specification is valid.

        Validates that the layer notation is correctly formatted and meaningful:
        a layer number N or, for wide moves only, a range N-M,
        with 1 <= N <= M <= MAX_CUBE_SIZE, as the native kernel requires.
        """
        if not self.layer:
            return True

        match = LAYER_RANGE.fullmatch(self.layer)
        if match is None:
            return False

        first = layer_number(match.group(1))
        if not 1 <= first <= MAX_CUBE_SIZE:
            return False

        if match.group(2) is None:
            return True

        last = layer_number(match.group(2))
        return self.is_wide_move and first <= last <= MAX_CUBE_SIZE

    @cached_property
    def is_valid_move(self) -> bool:
        """
        Check if the base move is valid.

        Validates that the move letter is one of the recognized basic moves.
        """
        if self.is_pause:
            return True

        if WIDE_CHAR in self.data and self.raw_base_move.islower():
            return False

        return self.base_move in ALL_BASIC_MOVES

    @cached_property
    def is_valid_modifier(self) -> bool:
        """
        Check if the modifier is valid.

        Valid modifiers include the invert character (')
        and the double character (2).
        """
        if not self.modifier:
            return True

        if len(self.modifier) > 1:
            return False

        return self.is_double or self.is_counter_clockwise

    @cached_property
    def is_valid_time(self) -> bool:
        """
        Check if the time specification is valid.

        A time is an ``@`` followed by 1 to MAX_TIME_DIGITS decimal
        digits, measured without being converted.
        """
        if not self.time:
            return True

        digits = self.time[1:]

        return (
            0 < len(digits) <= MAX_TIME_DIGITS
            and digits.isascii()
            and digits.isdigit()
        )

    @cached_property
    def is_valid(self) -> bool:
        """
        Check if the entire move is valid.

        A move is valid if its layer, base move, modifier and time
        are valid.
        """
        return (
            self.is_valid_layer
            and self.is_valid_move
            and self.is_valid_modifier
            and self.is_valid_time
        )

    # Move

    @cached_property
    def is_pause(self) -> bool:
        """
        Determine if this is a Pause.

        Pause is a dot (.).
        """
        return self.base_move == PAUSE_CHAR

    @cached_property
    def is_rotation_move(self) -> bool:
        """
        Check if this is a cube rotation move.

        Rotation moves include x, y, and z, which rotate the entire cube.
        """
        return self.base_move in ROTATIONS

    @cached_property
    def is_rotational_move(self) -> bool:
        """
        Check if this move include a rotation move.

        Rotation moves include x, y, and z, which rotate the entire cube
        and M S E moves which can be seen as rotate the cube and move 2 layers,
        and wide modes like r f u, which rotate the cube and move 1 layer.
        """
        return self.is_rotation_move or self.is_inner_move or self.is_wide_move

    @cached_property
    def is_face_move(self) -> bool:
        """
        Check if this is a face move.

        Face moves are moves that turn a face or slice of the cube,
        as opposed to rotating the entire cube.
        """
        return not self.is_pause and not self.is_rotation_move

    @cached_property
    def is_inner_move(self) -> bool:
        """
        Check if this is an inner slice move.

        Inner slice moves include M, E, and S, which turn the middle slices and
        layered moves which do not include outer layer.
        """
        return self.base_move in INNER_MOVES or (
            0 not in self.layers
        )

    @cached_property
    def is_outer_move(self) -> bool:
        """
        Check if this is an outer face move.

        Outer face moves include U, D, L, R, F, and B,
        which turn the outer faces.
        """
        return self.base_move in OUTER_MOVES and not self.is_inner_move

    @cached_property
    def is_wide_move(self) -> bool:
        """
        Check if this is a wide move.

        Wide moves turn two layers at once, such as r, l, u, d, f, and b.
        """
        return self.is_sign_move or WIDE_CHAR in self.raw_base_move

    @cached_property
    def is_layered(self) -> bool:
        """
        Check if this is a layered move.

        Layered moves are moves with layer information, such as 3-4Rw, 3Fw2, u.
        """
        return bool(self.layer) or self.is_wide_move

    @cached_property
    def is_timed(self) -> bool:
        """
        Check if this is a timed move.

        Timed moves are moves with time information, separated by an @.
        """
        return bool(self.time)

    # Notation

    @cached_property
    def is_standard_move(self) -> bool:
        """Determine if this move uses Standard notation."""
        return not self.is_sign_move

    @cached_property
    def is_sign_move(self) -> bool:
        """
        Determine if this move uses SiGN notation.

        In SiGN notation, wide moves are written with a lower letter
        removing the 'w' (e.g., r instead of Rw).
        """
        if not self.data.islower():
            return False

        return SIGN_MOVE_EXCLUDED.isdisjoint(self.data)

    # Modifiers

    @cached_property
    def is_double(self) -> bool:
        """
        Check if this is a double move (180° turn).

        Double moves have a '2' modifier, like U2 or R2.
        """
        return self.modifier == DOUBLE_CHAR

    @cached_property
    def is_clockwise(self) -> bool:
        """
        Check if this is a clockwise (quarter-turn) move.

        Returns True only for non-pause, non-double moves
        without the invert character.
        """
        return (
            not self.is_pause
            and self.modifier not in CLOCKWISE_EXCLUDED
        )

    @cached_property
    def is_counter_clockwise(self) -> bool:
        """
        Check if this is a counter-clockwise move.

        Moves with the invert character (') are counter-clockwise.
        """
        return (
            not self.is_pause
            and self.modifier == INVERT_CHAR
        )

    @cached_property
    def quarter_turns(self) -> int:
        """
        Number of quarter turns this move represents.

        Returns:
            1 for clockwise, -1 for counter-clockwise,
            2 for double, 0 for pause.

        """
        if self.is_pause:
            return 0
        if self.is_double:
            return 2
        if self.is_counter_clockwise:
            return -1
        return 1

    # Transformations

    def build(
        self,
        *,
        layer: str | None = None,
        move: str | None = None,
        modifier: str | None = None,
        time: str | None = None,
    ) -> 'Move':
        """
        Construct a new Move from this move's components, with overrides.

        Any omitted argument defaults to the corresponding component of self.

        Returns:
            A new Move with the specified components replaced.

        """
        return Move(
            (layer if layer is not None else self.layer)
            + (move if move is not None else self.raw_base_move)
            + (modifier if modifier is not None else self.modifier)
            + (time if time is not None else self.time),
        )

    @cached_property
    def inverted(self) -> 'Move':
        """
        The inverted version of this move.

        For a clockwise move, returns the counter-clockwise version.
        For a counter-clockwise move, returns the clockwise version.
        Double moves remain unchanged when inverted.
        """
        if self.is_double or self.is_pause:
            return self
        if self.is_counter_clockwise:
            return self.build(modifier='')
        return self.build(modifier=INVERT_CHAR)

    @cached_property
    def doubled(self) -> 'Move':
        """
        The doubled version of this move.

        For a single move, returns the double version (180° turn).
        For a double move, returns the single version.
        """
        if self.is_pause:
            return self
        if self.is_double:
            return self.build(modifier='')
        return self.build(modifier=DOUBLE_CHAR)

    @cached_property
    def unlayered(self) -> 'Move':
        """
        Convert this move without layer information.

        This converts moves like 3Rw to Rw.
        """
        if self.is_layered:
            return self.build(layer='')
        return self

    @cached_property
    def untimed(self) -> 'Move':
        """
        Convert this move without time information.

        This converts moves like 3Rw@200 to 3Rw.
        """
        if self.is_timed:
            return self.build(time='')
        return self

    @cached_property
    def to_sign(self) -> 'Move':
        """
        Convert this move to SiGN notation.

        In SiGN notation, wide moves use lowercase letters.

        This converts moves like Rw to r.

        This only affects wide moves.
        """
        if self.is_wide_move and not self.is_sign_move:
            return self.build(move=self.base_move.lower())
        return self

    @cached_property
    def to_standard(self) -> 'Move':
        """
        Convert this move from SiGN notation to standard notation.

        This converts moves like r to Rw.

        This only affects wide moves.
        """
        if self.is_sign_move:
            return self.build(move=self.base_move.upper() + WIDE_CHAR)
        return self

"""
An algorithm, as it sounds: one face, one note.

Every move is struck when an animation of the same pace starts turning
it, so that the sound can be laid under the picture. A move going
backwards is an octave lower, and a half turn is struck twice. The notes
belong to one minor pentatonic scale, for any two of them to go together,
and an algorithm made of a few turns becomes a tune one recognizes.

Pure Python: the sound is computed, filtered and written as a WAV file
with the standard library alone, and is the same at every call.
"""
import io
import math
import sys
import wave
from array import array
from collections.abc import Iterable
from collections.abc import Iterator
from collections.abc import Sequence
from operator import add
from pathlib import Path
from typing import NamedTuple

from cubing_algs.display.files import check_destination
from cubing_algs.display.files import write_file
from cubing_algs.display.gl.animation import Cue
from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.presentation import DEFAULT_PLAYBACK
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.options import DEFAULT_VOICE
from cubing_algs.display.options import SAWTOOTH
from cubing_algs.display.options import TRIANGLE
from cubing_algs.display.options import Voice
from cubing_algs.display.options import unknown_name
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.move import Move

SOUND_EXTENSION = '.wav'

# Samples per second, and the highest value one of them is written as.
SAMPLE_RATE = 44_100
SAMPLE_PEAK = 32_767

# The longest sound there is, in seconds: it is computed whole in memory,
# some 500 MiB of it at that length.
SOUND_LIMIT = 600

# The lowest note, a D, in hertz, and the semitones above it of the
# others: a minor pentatonic scale, twice over.
ROOT = 293.66
SCALE = (0, 3, 5, 7, 10, 12, 15, 17, 19, 22)

# Which of them each move plays: the hands go up from L to B, the slices
# are above the faces, and the rotations above everything.
NOTES = {
    'R': 0, 'L': 1, 'U': 2, 'D': 3, 'F': 4, 'B': 5, 'M': 6, 'E': 7, 'S': 8,
    'x': 9, 'y': 9, 'z': 9,
}

# A half turn is struck again a fifth higher, that long after, or halfway
# through the turn when it does not last as much. It rings longer.
SECOND_STRIKE = 0.11
FIFTH = 1.5
LONGER = 1.4

# How long a note takes to be at its loudest, and how far below that it
# starts and ends.
ATTACK = 0.008
SILENCE = 0.0001

# How sharp the filter dulling a note is, as the one of a browser.
RESONANCE = 10 ** (1 / 20)

# How many samples the filter stays the same for.
FILTER_STEP = 32

# How loud the loudest moment of a sound is, one being all there can be.
LOUDNESS = 0.7


class Strike(NamedTuple):
    """
    A note, and when it is struck.

    ``start`` is in seconds, ``pitch`` in hertz, and ``long`` tells that
    it rings longer than the others.
    """

    start: float
    pitch: float
    long: bool = False


def strikes(cues: Iterable[Cue]) -> Iterator[Strike]:
    """
    Read an algorithm as the notes it is made of.

    Args:
        cues: When each of its moves is played, as ``timetable()`` tells
            it.

    Yields:
        The notes, in order, a pause being none.

    """
    for cue in cues:
        if cue.turn is None:
            continue

        move = cue.move
        pitch = ROOT * 2 ** (SCALE[NOTES[move.base_move]] / 12)

        yield Strike(
            cue.start,
            pitch / 2 if move.is_counter_clockwise else pitch,
            move.is_double,
        )

        if move.is_double:
            yield Strike(
                cue.start + min(SECOND_STRIKE, cue.duration / 2),
                pitch * FIFTH, long=True,
            )


def raw_wave(form: str, pitch: float, count: int) -> list[float]:
    """
    Draw a periodic sound.

    Args:
        form: One of ``WAVES``.
        pitch: How many times a second it repeats.
        count: How many samples to draw.

    Returns:
        The samples, from -1 to 1.

    """
    step = pitch / SAMPLE_RATE

    if form == TRIANGLE:
        return [
            1.0 - 4.0 * abs((index * step + 0.25) % 1.0 - 0.5)
            for index in range(count)
        ]

    if form == SAWTOOTH:
        return [
            2.0 * ((index * step + 0.5) % 1.0) - 1.0
            for index in range(count)
        ]

    return [
        math.sin(2.0 * math.pi * step * index) for index in range(count)
    ]


def dulled(samples: list[float], voice: Voice) -> list[float]:
    """
    Take the brightness off a sound, more and more as it goes on.

    The low pass filter of a browser, term for term.

    Args:
        samples: The sound.
        voice: What says how bright it starts and ends.

    Returns:
        The filtered sound.

    """
    heard: list[float] = []
    ring = voice.ring * SAMPLE_RATE
    before = earlier = given = taken = 0.0

    for start in range(0, len(samples), FILTER_STEP):
        cut = voice.bright * (
            voice.dull / voice.bright
        ) ** min(start / ring, 1.0)
        # Nothing is heard above half the rate
        angle = 2.0 * math.pi * min(cut / SAMPLE_RATE, 0.49)
        width = math.sin(angle) / (2.0 * RESONANCE)
        near = (1.0 - math.cos(angle)) / (1.0 + width)
        back = 2.0 * math.cos(angle) / (1.0 + width)
        further = (width - 1.0) / (1.0 + width)

        for sample in samples[start:start + FILTER_STEP]:
            value = (
                near * (sample / 2.0 + before + earlier / 2.0)
                + back * given + further * taken
            )
            earlier, before = before, sample
            taken, given = given, value
            heard.append(value)

    return heard


def ring_note(voice: Voice, pitch: float, *, long: bool) -> list[float]:
    """
    Play a single note.

    Args:
        voice: The instrument.
        pitch: The note, in hertz, before the instrument moves it.
        long: Whether it rings longer.

    Returns:
        Its samples, starting and ending on silence.

    """
    ring = voice.ring * (LONGER if long else 1.0)
    count = round(ring * SAMPLE_RATE)
    rise = min(round(ATTACK * SAMPLE_RATE), count - 1)
    up = SILENCE ** (-1.0 / rise)
    down = SILENCE ** (1.0 / (count - rise))
    loudness = [
        SILENCE * up ** index if index < rise else down ** (index - rise)
        for index in range(count)
    ]

    return [
        sample * (loud - SILENCE)
        for sample, loud in zip(
            dulled(raw_wave(voice.wave, pitch * voice.pitch, count), voice),
            loudness, strict=True,
        )
    ]


def check_sound(
        cues: Sequence[Cue],
        struck: Iterable[Strike],
        voice: Voice,
) -> None:
    """
    Refuse a sound too long to be held in memory.

    Args:
        cues: When each move is played.
        struck: The notes they make.
        voice: The instrument, which says how long a note rings.

    Raises:
        ValueError: When it lasts more than ``SOUND_LIMIT``.

    """
    seconds = max(
        [cue.end for cue in cues[-1:]]
        + [
            strike.start + voice.ring * (LONGER if strike.long else 1.0)
            for strike in struck
        ],
        default=0.0,
    )

    if seconds > SOUND_LIMIT:
        msg = (
            f'A sound lasts { SOUND_LIMIT } seconds at the most, '
            f'got { seconds:.0f}'
        )
        raise ValueError(msg)


def play_sound(
        moves: Iterable[Move | str] | Move | str,
        voice: Voice = DEFAULT_VOICE,
        playback: Playback = DEFAULT_PLAYBACK,
) -> array[int]:
    """
    Compute how an algorithm sounds.

    A sound of more than ``SOUND_LIMIT`` seconds raises ``ValueError``
    before any of it is computed.

    Args:
        moves: The algorithm.
        voice: The instrument it is played on.
        playback: How it is played, of which the speed and the duration
            of a move are read.

    Returns:
        The samples, on sixteen bits, ``SAMPLE_RATE`` of them a second.
        The sound lasts until the last note has died and the last pause is
        over, and its loudest moment is always as loud.

    """
    cues = timetable(moves, playback=playback)
    struck = list(strikes(cues))
    check_sound(cues, struck, voice)

    # A note comes back many times, and is only played once
    rung: dict[tuple[float, bool], list[float]] = {}
    notes = []

    for start, pitch, long in struck:
        if (pitch, long) not in rung:
            rung[pitch, long] = ring_note(voice, pitch, long=long)

        notes.append((round(start * SAMPLE_RATE), rung[pitch, long]))

    length = max(
        [round(cues[-1].end * SAMPLE_RATE) if cues else 0]
        + [start + len(note) for start, note in notes],
    )
    mixed = [0.0] * length

    for start, note in notes:
        end = start + len(note)
        mixed[start:end] = map(add, mixed[start:end], note)

    highest = max(map(abs, mixed), default=0.0)
    scale = LOUDNESS * SAMPLE_PEAK / highest if highest else 0.0

    return array('h', [round(sample * scale) for sample in mixed])


def write_sound(
        moves: Iterable[Move | str] | Move | str,
        path: str | Path,
        voice: Voice = DEFAULT_VOICE,
        playback: Playback = DEFAULT_PLAYBACK,
) -> Path:
    """
    Write how an algorithm sounds as a WAV file.

    A sound of more than ``SOUND_LIMIT`` seconds raises ``ValueError``,
    and nothing is written.

    Args:
        moves: The algorithm.
        path: Where the file is written, ``.wav`` being its extension.
        voice: The instrument it is played on.
        playback: How it is played, of which the speed and the duration
            of a move are read.

    Returns:
        The path written to.

    Raises:
        UnknownOptionError: When the extension names another format.

    """
    target = Path(path)

    if target.suffix.lower() != SOUND_EXTENSION:
        msg = unknown_name(
            'sound extension', target.suffix, [SOUND_EXTENSION],
        )
        raise UnknownOptionError(msg)

    check_destination(target)

    samples = play_sound(moves, voice, playback)

    if sys.byteorder == 'big':  # pragma: no cover
        samples.byteswap()

    # Given a path it cannot open, it raises a second time when collected
    written = io.BytesIO()

    with wave.open(written, 'wb') as file:
        file.setnchannels(1)
        file.setsampwidth(samples.itemsize)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(samples.tobytes())

    return write_file(target, written.getvalue())

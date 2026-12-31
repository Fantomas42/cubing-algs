"""Tests for the way an algorithm sounds, measured on the sound itself."""
import math
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import unittest
import wave
from array import array
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.sound import LOUDNESS
from cubing_algs.display.gl.sound import ROOT
from cubing_algs.display.gl.sound import SAMPLE_PEAK
from cubing_algs.display.gl.sound import SAMPLE_RATE
from cubing_algs.display.gl.sound import SOUND_LIMIT
from cubing_algs.display.gl.sound import play_sound
from cubing_algs.display.gl.sound import strikes
from cubing_algs.display.options import VOICES
from cubing_algs.display.options import Voice
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves

BOX = VOICES['music-box']

# Notes too short to run into one another, for each to be heard alone.
SHORT = replace(BOX, ring=0.1)


def power(samples: array[int], pitch: float) -> float:
    """
    Measure how much of a pitch there is in a sound.

    Returns:
        Its share, whatever the length.

    """
    step = 2 * math.pi * pitch / SAMPLE_RATE

    return math.hypot(
        sum(math.cos(step * at) * one for at, one in enumerate(samples)),
        sum(math.sin(step * at) * one for at, one in enumerate(samples)),
    ) / len(samples)


def onsets(samples: array[int]) -> list[float]:
    """
    Find when something is struck, silence coming before.

    Returns:
        The times, in seconds.

    """
    heard = []
    quiet = SAMPLE_RATE // 100
    last = -quiet

    for place, sample in enumerate(samples):
        if abs(sample) > SAMPLE_PEAK // 200:
            if place - last >= quiet:
                heard.append(place / SAMPLE_RATE)

            last = place

    return heard


class TestSound(unittest.TestCase):
    """Tests for what is heard."""

    def test_a_note_is_struck_when_its_move_starts(self) -> None:
        """Test the sound against the timetable of the animation."""
        for moves, playback in (
                ("R U R' U'", Playback()),
                ("R U . R'", Playback()),
                ("R U R' U'", Playback(speed=0.5)),
                ("R U R' U'", Playback(duration=0.4)),
                ("R@0 U@300 R'@1200", Playback()),
                ('R@500 U@900', Playback(speed=2.0)),
        ):
            with self.subTest(moves=moves, playback=playback):
                expected = [
                    cue.start for cue in timetable(moves, playback=playback)
                    if cue.turn is not None
                ]
                heard = onsets(play_sound(moves, SHORT, playback))

                self.assertEqual(len(heard), len(expected))

                for told, start in zip(heard, expected, strict=True):
                    self.assertAlmostEqual(told, start, delta=0.006)

    def test_a_face_is_a_note(self) -> None:
        """Test the pitches found in the sound of a single move."""
        for move, semitones in (
                ('R', 0), ('L', 3), ('U', 5), ('D', 7), ('F', 10), ('B', 12),
                ('M', 15), ('E', 17), ('S', 19), ('x', 22), ('Rw', 0),
                ("R'", -12), ("U'", -7),
        ):
            pitch = ROOT * 2 ** (semitones / 12)

            for name, voice in (
                    VOICES if move in {'R', "R'"} else {'music-box': BOX}
            ).items():
                with self.subTest(move=move, voice=name):
                    # Long enough for two low notes to be told apart
                    samples = play_sound(
                        move, replace(voice, ring=1.5),
                    )[:22050]
                    heard = pitch * voice.pitch
                    # A semitone away on both sides
                    beside = max(
                        power(samples, heard * 2 ** (step / 12))
                        for step in (-1, 1)
                    )

                    self.assertGreater(power(samples, heard), 2 * beside)

    def test_a_half_turn_is_struck_twice(self) -> None:
        """Test the second strike, a fifth above."""
        first, second = strikes(timetable('R2'))

        self.assertAlmostEqual(second.start - first.start, 0.11)
        self.assertAlmostEqual(second.pitch / first.pitch, 1.5)
        self.assertTrue(second.long)

        # A turn too short to wait for it
        first, second = strikes(timetable(
            'R2', playback=Playback(duration=0.07),
        ))
        self.assertAlmostEqual(second.start - first.start, 0.049)

    def test_nothing_is_ever_clipped(self) -> None:
        """Test that a crowd of notes is as loud as a single one."""
        peak = round(LOUDNESS * SAMPLE_PEAK)

        for name, voice in VOICES.items():
            for moves in ('R', 'R2 U2 R2 B2'):
                with self.subTest(voice=name, moves=moves):
                    samples = play_sound(moves, voice, Playback(speed=4.0))

                    self.assertEqual(max(map(abs, samples)), peak)
                    # No click at either end
                    self.assertLess(abs(samples[0]), 20)
                    self.assertLess(abs(samples[-1]), 20)

    def test_a_pause_lasts(self) -> None:
        """Test that the last pause is a part of the sound."""
        cues = timetable('R . .')

        self.assertAlmostEqual(
            len(play_sound('R . .', SHORT)) / SAMPLE_RATE, cues[-1].end,
            places=4,
        )

    def test_a_bass_grows_duller(self) -> None:
        """Test that the filter closes as a note dies."""
        voice = replace(VOICES['bass'], ring=1.0)
        samples = play_sound('R', voice)
        shares = []

        for start in (2000, 26000):
            heard = samples[start:start + 8820]
            shares.append(
                power(heard, ROOT * voice.pitch * 12)
                / power(heard, ROOT * voice.pitch),
            )

        self.assertLess(shares[1], shares[0] / 2)

    def test_a_sound_too_long_is_refused(self) -> None:
        """Test that nothing is computed of what would fill the memory."""
        asked: tuple[tuple[str, Voice, Playback], ...] = (
            ('R@0 U@3600000', BOX, Playback()),
            ('R U', BOX, Playback(speed=1e-4)),
            ('R U', BOX, Playback(speed=1e-320)),
            ('R', replace(BOX, ring=3600.0), Playback()),
            # Only a half turn rings that long
            ('R2', replace(BOX, ring=SOUND_LIMIT / 1.2), Playback()),
        )

        for moves, voice, playback in asked:
            with (
                    self.subTest(moves=moves, voice=voice, playback=playback),
                    mock.patch(
                        'cubing_algs.display.gl.sound.ring_note',
                        side_effect=AssertionError('computed'),
                    ),
                    self.assertRaisesRegex(ValueError, '600 seconds'),
            ):
                play_sound(moves, voice, playback)

    def test_the_longest_sound_is_played(self) -> None:
        """Test that the limit is the end of the last note, included."""
        with mock.patch('cubing_algs.display.gl.sound.SOUND_LIMIT', 1.5):
            self.assertEqual(
                len(play_sound('R@0 U@1000', replace(SHORT, ring=0.5))),
                1.5 * SAMPLE_RATE,
            )

            with self.assertRaises(ValueError):
                play_sound('R@0 U@1001', replace(SHORT, ring=0.5))

    def test_no_move_is_no_sound(self) -> None:
        """Test that nothing to play is nothing to hear."""
        self.assertEqual(len(play_sound('')), 0)


class TestFile(unittest.TestCase):
    """Tests for the file written."""

    def setUp(self) -> None:
        """Write somewhere."""
        self.directory = Path(self.enterContext(TemporaryDirectory()))

    def test_a_file_is_written(self) -> None:
        """Test what a player reads, the same at every call."""
        algo = parse_moves("R U R' U'")
        path = algo.to_wav(self.directory / 'sexy.wav')
        again = algo.to_wav(str(self.directory / 'again.WAV'))

        self.assertEqual(path.read_bytes(), again.read_bytes())

        with wave.open(str(path), 'rb') as file:
            self.assertEqual(
                (
                    file.getnchannels(), file.getsampwidth(),
                    file.getframerate(),
                ),
                (1, 2, 44_100),
            )
            samples = array('h', file.readframes(file.getnframes()))

        self.assertEqual(samples, play_sound(algo))

    def test_every_option_is_heard(self) -> None:
        """Test that none of them is left out on the way."""
        algo = parse_moves('R U')
        plain = algo.to_wav(self.directory / 'plain.wav').read_bytes()

        for options in (
                {'voice': 'bass'}, {'voice': 'glass'}, {'speed': 2.0},
                {'move_duration': 0.5}, {'voice': SHORT},
        ):
            with self.subTest(options=options):
                path = algo.to_wav(self.directory / 'other.wav', **options)

                self.assertNotEqual(path.read_bytes(), plain)

    def test_what_is_not_known_is_refused(self) -> None:
        """Test that nothing is written before everything is right."""
        algo = parse_moves('R')

        asked: tuple[tuple[str, dict[str, Any]], ...] = (
            ('r.mp3', {}), ('r', {}), ('r.wav', {'voice': 'tuba'}),
            ('r.wav', {'material': 'metal'}),
        )

        for name, options in asked:
            with (
                    self.subTest(name=name, options=options),
                    self.assertRaises(UnknownOptionError),
            ):
                algo.to_wav(self.directory / name, **options)

        with self.assertRaises((InvalidMoveError, ValueError)):
            algo.to_wav(self.directory / 'r.wav', speed=0.0)

        self.assertEqual(list(self.directory.iterdir()), [])

    def test_the_gpu_is_not_needed(self) -> None:
        """Test that neither moderngl nor Pillow is loaded."""
        script = (
            'import sys\n'
            'from cubing_algs.parsing import parse_moves\n'
            'from cubing_algs.vcube import VCube\n'
            f'parse_moves("R").to_wav({ str(self.directory / "r.wav") !r})\n'
            f'VCube().to_model({ str(self.directory / "r.glb") !r}, "R")\n'
            f'VCube().to_model({ str(self.directory / "r.usdz") !r})\n'
            'print([name for name in ("moderngl", "glfw", "PIL")'
            ' if name in sys.modules])\n'
        )
        # ruff: ignore[subprocess-without-shell-equals-true]
        done = subprocess.run(
            [sys.executable, '-c', script],
            capture_output=True, text=True, check=True,
        )

        self.assertEqual(done.stdout, '[]\n')

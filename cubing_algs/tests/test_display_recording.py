"""Tests for the cubes written for a browser to play."""
import json
import struct
import unittest
from typing import Any

from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.poster import piece_box
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.recording import MISSING
from cubing_algs.display.gl.recording import Recording
from cubing_algs.display.gl.recording import record_boxes
from cubing_algs.display.gl.recording import record_film
from cubing_algs.display.gl.recording import record_scene
from cubing_algs.display.gl.sound import strikes
from cubing_algs.display.options import VOICES
from cubing_algs.display.options import PageOptions
from cubing_algs.vcube import VCube

MOVES = "R U2 . M' x"


def film_of(moves: str, options: PageOptions) -> Film:
    """
    Play an algorithm on a solved cube.

    Args:
        moves: The algorithm.
        options: How it is.

    Returns:
        The film.

    """
    return Film.of(
        VCube(), moves, Presentation.from_options(options),
        Playback.from_options(options),
    )


def told_by(recording: Recording) -> dict[str, Any]:
    """
    Read what a recording tells.

    Args:
        recording: The recording.

    Returns:
        What it tells, by name.

    """
    return {**recording.told}


def recorded(film: Film) -> tuple[Recording, dict[str, Any]]:
    """
    Record a film.

    Args:
        film: The film.

    Returns:
        The recording, and its only view.

    """
    recording = Recording.of(
        lambda reel: [record_film(reel, film)], voice=VOICES['glass'],
        shutter=film.playback.shutter,
    )
    return recording, told_by(recording)['views'][0]


class TestRecording(unittest.TestCase):
    """Tests for what is told of a cube and of its moves."""

    def test_the_moves_are_the_ones_of_the_timetable(self) -> None:
        """Test the dates, the names and what turns."""
        options: PageOptions = {'speed': 2.0, 'move_duration': 0.5}
        _, view = recorded(film_of(MOVES, options))
        cues = timetable(MOVES, playback=Playback.from_options(options))

        for move, cue in zip(view['moves'], cues, strict=True):
            self.assertEqual(move['name'], str(cue.move))
            self.assertAlmostEqual(move['start'], cue.start, places=6)
            self.assertAlmostEqual(move['duration'], cue.duration, places=6)

        self.assertAlmostEqual(view['end'], cues[-1].end, places=6)
        self.assertEqual(
            [move['turn'] and move['turn']['whole'] for move in view['moves']],
            [False, False, None, False, True],
        )
        # A pause starts from the cube the next move starts from
        self.assertEqual(
            [move['state'] for move in view['moves']], [0, 1, 2, 2, 3],
        )
        self.assertEqual(len(view['states']), 5)

    def test_the_colors_are_the_ones_of_the_cube(self) -> None:
        """Test the pieces at the end of the algorithm."""
        film = film_of(MOVES, {})
        recording, view = recorded(film)
        cube = VCube()
        cube.rotate("R U2 M' x")
        scene = Film.of(cube, '').animation().scene
        numbers = struct.unpack(
            '<156H', recording.buffers[view['states'][-1]['colors']],
        )

        for place, instance in enumerate(scene.instances):
            painted = [
                view['colors'][number]
                for number in numbers[place * 6:place * 6 + 6]
            ]

            for color, expected in zip(painted, instance.colors, strict=True):
                for one, other in zip(color, expected, strict=True):
                    self.assertAlmostEqual(one, other, places=6)

    def test_a_hidden_piece_is_missing(self) -> None:
        """Test that a mask takes the pieces it hides away."""
        recording, view = recorded(film_of('R', {'mask': '3' * 54}))

        for state in view['states']:
            self.assertEqual(
                set(struct.unpack('<156H', recording.buffers[state['colors']])),
                {MISSING},
            )

    def test_an_overlay_leads_to_other_colors(self) -> None:
        """Test that the colors reached are told while something turns."""
        _, view = recorded(film_of('R U', {'overlay': 'mobility'}))

        self.assertEqual(
            [state['reached'] is None for state in view['states']],
            [False, False, True],
        )

    def test_the_director(self) -> None:
        """Test that the camera goes where the one of a film does."""
        options: PageOptions = {'camera': 'director', 'frame_rate': 30.0}
        film = film_of('R F', options)
        recording, view = recorded(film)
        track = recording.buffers[view['track']]
        cameras = [frame[-1].camera for frame in film]

        self.assertEqual(track, struct.pack(
            f'<{ 2 * len(cameras) }f', *(
                angle for camera in cameras
                for angle in (camera.yaw, camera.pitch)
            ),
        ))
        self.assertAlmostEqual(
            view['end'], (len(cameras) - 1) / 30, places=6,
        )

    def test_the_notes(self) -> None:
        """Test that they are the ones of a WAV, once there are moves."""
        recording, _ = recorded(film_of(MOVES, {}))

        self.assertEqual(
            [note[2] for note in told_by(recording)['notes']],
            [int(strike.long) for strike in strikes(timetable(MOVES))],
        )
        self.assertEqual(
            told_by(recording)['voice']['wave'], VOICES['glass'].wave,
        )

    def test_the_tapes(self) -> None:
        """Test that only the pictures there may be are written."""
        cases: tuple[tuple[str, PageOptions, set[str]], ...] = (
            ('R', {}, {'still'}),
            ('R', {'shutter': 0.5}, {'still', 'blurred'}),
            ('', {'shutter': 0.5}, {'still'}),
            ('R', {'quality': 'poster'}, {'still', 'poster'}),
            (
                'R', {'quality': 'poster', 'scenery': 'day'},
                {'still', 'still-below', 'poster', 'poster-below'},
            ),
            # Flat tones have no light to follow
            ('R', {'quality': 'poster', 'drawing': 'comic'}, {'still'}),
        )

        for moves, options, expected in cases:
            with self.subTest(moves=moves, options=options):
                recording, _ = recorded(film_of(moves, options))
                self.assertEqual(set(told_by(recording)['tapes']), expected)

    def test_pack(self) -> None:
        """Test that everything is found again in a run of bytes."""
        recording, _ = recorded(film_of('R', {}))
        data = recording.pack()
        long, = struct.unpack_from('<I', data)
        told = json.loads(data[4:4 + long])

        self.assertEqual(long % 4, 0)
        self.assertEqual(told['programs'], list(recording.programs))

        for (start, size), buffer in zip(
                told['buffers'], recording.buffers, strict=True,
        ):
            self.assertEqual(start % 4, 0)
            place = 4 + long + start
            self.assertEqual(data[place:place + size], buffer)

    def test_a_wall(self) -> None:
        """Test that a wall is a cube nothing turns in."""
        mosaic = Mosaic([['UURRFFDDL', 'BLBLULRFD']])
        presentation = mosaic.presentation({})
        recording = Recording.of(lambda reel: [record_scene(
            reel, presentation.scene(mosaic.faces), presentation.framed(2.0),
            presentation, Playback(speed=2.0),
        )])
        view: dict[str, Any] = told_by(recording)['views'][0]

        self.assertEqual(
            (view['moves'], view['end'], view['curve'], view['speed']),
            ((), 0.0, (), 2.0),
        )
        self.assertIsNone(told_by(recording)['voice'])


class TestBoxes(unittest.TestCase):
    """Tests for the boxes good for the whole of a turn."""

    def test_they_hold_the_pieces_all_along(self) -> None:
        """Test that no piece ever leaves its box."""
        for shape in ('cube', 'twisted'):
            film = film_of('R2', {'shape': shape})
            animation = film.animation()
            cue, = animation.cues()
            scene = animation.resting
            table = record_boxes(scene, cue, 0.1)
            rows = [
                struct.unpack_from('<8f', table, start)
                for start in range(0, len(table), 32)
            ]
            boxes = {row[7]: row for row in rows if row[7] >= 0}
            turn = cue.turn
            assert turn is not None  # ruff: ignore[assert]

            for step in range(-7, 108, 3):
                matrix = turn.matrix(step / 100)

                for number, instance in enumerate(scene.instances):
                    if not turn.carries(instance.cubie):
                        continue

                    low, high = piece_box(
                        scene, instance, matrix @ instance.model,
                    )
                    row = boxes[number]

                    with self.subTest(shape=shape, step=step, piece=number):
                        for axis in range(3):
                            self.assertLessEqual(row[axis], low[axis] + 1e-6)
                            self.assertGreaterEqual(
                                row[4 + axis], high[axis] - 1e-6,
                            )

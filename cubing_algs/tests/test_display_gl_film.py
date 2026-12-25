"""Tests for which images an animation is made of, and which moments."""
import math
import unittest
from dataclasses import replace
from itertools import pairwise

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import HALF_TURN_FACTOR
from cubing_algs.display.gl.constants import MOVE_DURATION
from cubing_algs.display.gl.constants import PAUSE_DURATION
from cubing_algs.display.gl.constants import SHUTTER_STEPS
from cubing_algs.display.gl.director import AIMS
from cubing_algs.display.gl.director import ANTICIPATION
from cubing_algs.display.gl.director import View
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.film import Frame
from cubing_algs.display.gl.film import Operator
from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.renderer import render_film
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.options import FEELS
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import SCENERIES
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.vcube import VCube

BLURRED = Playback(shutter=0.5)
DIRECTED = Playback(camera='director')

# Where the curve of a screen stops being a line, and how little a pixel
# may be covered for its color to be read back from a byte.
TOE = 0.04045
FAINT = 0.2


class TestFilm(unittest.TestCase):
    """Tests for the frames of an animation."""

    def test_a_plain_film_is_the_animation(self) -> None:
        """Test that every frame is the scene the animation plays."""
        moves = "R U2 . F'@0"
        film = list(Film.of(VCube(), moves))
        scenes = list(Animation(VCube(), moves).play())

        self.assertEqual([len(frame) for frame in film], [1] * len(scenes))
        self.assertEqual(
            [frame[0].scene.instances for frame in film],
            [scene.instances for scene in scenes],
        )
        self.assertEqual(len({
            (frame[0].camera.yaw, frame[0].camera.pitch) for frame in film
        }), 1)

    def test_it_is_read_again_from_the_start(self) -> None:
        """Test that a second reading gives the same frames."""
        film = Film.of(VCube(), 'R', playback=BLURRED)

        self.assertEqual(
            [[moment.scene.instances for moment in frame] for frame in film],
            [[moment.scene.instances for moment in frame] for frame in film],
        )

    def test_a_rest_is_one_image(self) -> None:
        """Test that nothing moving is the very same frame, blurred or not."""
        for playback in (Playback(), BLURRED):
            film = Film.of(VCube(), 'R@0 U@2000', playback=playback)

            with self.subTest(shutter=playback.shutter):
                runs = film.runs()

                self.assertGreater(max(runs), 30)
                self.assertEqual(sum(runs), len(list(film)))

    def test_a_living_material_is_not_blurred_at_rest(self) -> None:
        """Test that a cube standing still is sharp, whatever lives in it."""
        lava = Presentation(material=MATERIALS['lava'])
        film = list(Film.of(VCube(), '. .', lava, BLURRED))

        self.assertGreater(len(film), 10)
        self.assertEqual({len(frame) for frame in film}, {1})

    def test_no_time_is_lost_to_the_shutter(self) -> None:
        """Test that an image is of the same moment, open or not."""
        for name, feel in FEELS.items():
            sharp = Film.of(VCube(), 'R U', playback=Playback(feel=feel))
            blurred = replace(
                sharp, playback=Playback(feel=feel, shutter=0.5),
            )

            for one, other in zip(sharp, blurred, strict=True):
                for first, second in zip(
                        one[-1].scene.instances, other[-1].scene.instances,
                        strict=True,
                ):
                    for low, high in zip(
                            first.model.values, second.model.values,
                            strict=True,
                    ):
                        self.assertAlmostEqual(low, high, msg=name)

    def test_a_faster_layer_takes_more_moments(self) -> None:
        """Test how many there are, and that they are bounded."""
        counts = {
            speed: max(map(len, Film.of(
                VCube(), 'R U R',
                playback=Playback(shutter=0.5, speed=speed),
            )))
            for speed in (0.25, 1.0, 100.0)
        }

        self.assertLess(counts[0.25], counts[1.0])
        self.assertLessEqual(counts[100.0], SHUTTER_STEPS)
        self.assertGreater(counts[1.0], 5)

    def test_a_speed_is_a_share_of_the_frames(self) -> None:
        """Test that twice as slow is twice as many frames."""
        plain, slow = (
            len(list(Film.of(
                VCube(), "R@0 U@600 F'@1500 .",
                playback=Playback(speed=speed),
            )))
            for speed in (1.0, 0.5)
        )

        self.assertAlmostEqual(slow, 2 * plain, delta=2)

    def test_a_rate_nothing_plays_at_is_refused(self) -> None:
        """Test that a film with no step is not read without end."""
        for rate in (0.0, -1.0, math.nan):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                list(Film.of(VCube(), 'R', playback=Playback(frame_rate=rate)))

    def test_a_move_the_cube_refuses_is_told_by_the_runs(self) -> None:
        """Test that counting the images is enough to know."""
        with self.assertRaises(InvalidMoveError):
            Film.of(VCube(size=2), '3Rw M').runs()


class TestDirectedFilm(unittest.TestCase):
    """Tests for a film whose camera is moved."""

    def test_it_opens_and_ends_on_the_view_asked_for(self) -> None:
        """Test that a loop closes, and that a move is seen from its side."""
        film = list(Film.of(VCube(), 'B B2 B', playback=DIRECTED))
        home = View.of('')
        views = [
            (frame[-1].camera.yaw, frame[-1].camera.pitch) for frame in film
        ]

        self.assertEqual(views[0], home)
        self.assertEqual(views[-1], home)
        self.assertLess(
            min(math.dist(view, AIMS['B']) for view in views), 0.6,
        )
        self.assertLess(len(film), 200)

    def test_the_camera_never_jumps(self) -> None:
        """Test that two frames in a row are seen from close by."""
        film = Film.of(VCube(), "R B D' L", playback=DIRECTED)

        for before, after in pairwise(film):
            self.assertLess(
                math.dist(
                    (before[-1].camera.yaw, before[-1].camera.pitch),
                    (after[-1].camera.yaw, after[-1].camera.pitch),
                ),
                0.45,
            )

    def test_a_moving_camera_blurs_a_still_cube(self) -> None:
        """Test that the moments are seen from different places."""
        film = Film.of(
            VCube(), 'B', playback=replace(DIRECTED, shutter=1.0),
        )
        first = list(film)[2]

        self.assertGreater(len(first), 1)
        self.assertEqual(
            len({moment.camera.yaw for moment in first}), len(first),
        )
        self.assertIs(first[0].scene, first[-1].scene)

    def test_a_shutter_is_bounded_in_time(self) -> None:
        """Test that a window which hung does not blur all it missed."""
        animation = Animation(VCube(), 'R U R U')
        camera = Presentation().camera(1.0)
        frame = Operator(Playback(shutter=1.0), longest=0.01).shoot(
            animation, camera, MOVE_DURATION * 1.5,
        )

        self.assertAlmostEqual(animation.elapsed, MOVE_DURATION / 2)
        self.assertLess(
            max(
                abs(one - other)
                for first, last in zip(
                    frame[0].scene.instances, frame[-1].scene.instances,
                    strict=True,
                )
                for one, other in zip(
                    first.model.values, last.model.values, strict=True,
                )
            ),
            0.2,
        )


class TestTimetable(unittest.TestCase):
    """Tests for the dates of an algorithm, read without any image."""

    def test_the_moves_follow_one_another(self) -> None:
        """Test the start and the end of every kind of move."""
        cues = timetable('R U2 . M')

        self.assertEqual(
            [str(cue.move) for cue in cues], ['R', 'U2', '.', 'M'],
        )
        self.assertIsNone(cues[2].turn)

        for cue, start, duration in zip(
                cues,
                (
                    0.0, MOVE_DURATION,
                    MOVE_DURATION * (1 + HALF_TURN_FACTOR),
                    MOVE_DURATION * (1 + HALF_TURN_FACTOR) + PAUSE_DURATION,
                ),
                (
                    MOVE_DURATION, MOVE_DURATION * HALF_TURN_FACTOR,
                    PAUSE_DURATION, MOVE_DURATION,
                ),
                strict=True,
        ):
            self.assertAlmostEqual(cue.start, start)
            self.assertAlmostEqual(cue.duration, duration)

    def test_the_dates_are_the_ones_played(self) -> None:
        """Test every date against an animation played finely."""
        for moves in ("R U2 . M'", "R@0 U@50 F2@90 R'@900 . L"):
            for playback in (
                    Playback(), Playback(speed=0.5),
                    Playback(speed=2.0, duration=0.4),
                    DIRECTED, replace(DIRECTED, speed=0.5),
            ):
                fine = replace(playback, frame_rate=1000.0)
                film = Film.of(VCube(), moves, playback=fine)
                operator = Operator(fine)
                animation = film.animation()
                camera = Presentation().camera(1.0)
                seen: list[float] = []
                turn = None
                now = 0.0

                while not animation.finished:
                    operator.shoot(animation, camera, 0.001)
                    now += 0.001

                    if animation.elapsed > 0 and animation.turn is not turn:
                        turn = animation.turn
                        seen.append(
                            now - animation.elapsed / playback.speed,
                        )

                cues = [
                    cue for cue in timetable(moves, playback=playback)
                    if cue.turn is not None
                ]

                with self.subTest(moves=moves, playback=playback):
                    self.assertEqual(len(seen), len(cues))

                    for cue, start in zip(cues, seen, strict=True):
                        self.assertAlmostEqual(cue.start, start, places=6)

    def test_a_director_leaves_before_the_first_move(self) -> None:
        """Test that the first move waits for the camera, in real time."""
        for speed in (0.5, 1.0, 2.0):
            with self.subTest(speed=speed):
                self.assertAlmostEqual(
                    timetable('R', playback=replace(DIRECTED, speed=speed))[
                        0
                    ].start,
                    ANTICIPATION,
                )

    def test_the_size_of_the_cube_is_read(self) -> None:
        """Test that a move of a big cube is dated on one."""
        self.assertEqual(len(timetable('3Rw U', size=5)), 2)

    def test_nothing_is_played_on_nothing(self) -> None:
        """Test that no move makes no cue."""
        self.assertEqual(timetable(''), ())


def linear(channel: int) -> float:
    """
    Read the light a channel of a screen stands for.

    Returns:
        The light, from 0 to 1.

    """
    value = channel / 255

    return (
        value / 12.92 if value <= TOE else ((value + 0.055) / 1.055) ** 2.4
    )


def moments_of(presentation: Presentation) -> Frame:
    """
    Catch a layer in the middle of its turn.

    Returns:
        Three moments of it, far apart.

    """
    animation = Animation(VCube(), 'U', presentation, duration=1.0)
    camera = presentation.camera(animation.geometry.radius)
    animation.advance(0.4)

    return Operator(
        Playback(shutter=1.0, duration=1.0), limit=3,
    ).shoot(animation, camera, 0.2)


class TestExposure(StudioTestCase):
    """Tests for the picture several moments make."""

    def pictures(
            self, film: list[Frame], presentation: Presentation,
    ) -> list[bytes]:
        """
        Draw some frames.

        Returns:
            Their pixels.

        """
        with render_film(
                film, presentation.geometry(3), presentation,
                context=self.context,
        ) as frames:
            return list(frames())

    def test_light_is_what_is_averaged(self) -> None:
        """Test each pixel against its moments, whatever is around them."""
        plain = Presentation(image_size=48)

        for picture in (
                plain,
                replace(plain, scenery=SCENERIES['day']),
                replace(plain, material=MATERIALS['neon']),
                replace(
                    plain, material=MATERIALS['neon'],
                    scenery=SCENERIES['night'],
                ),
                replace(plain, material=MATERIALS['glass']),
        ):
            moments = moments_of(picture)
            blurred, *apart = self.pictures(
                [moments, *((moment,) for moment in moments)], picture,
            )

            self.assertEqual(len(apart), 3)

            with self.subTest(
                    material=picture.material.name,
                    scenery=picture.scenery.name,
            ):
                self.check_average(blurred, apart)

    def check_average(self, blurred: bytes, apart: list[bytes]) -> None:
        """
        Hold a picture to the average of others.

        Args:
            blurred: The picture.
            apart: What it is made of.

        """
        for start in range(0, len(blurred), COLOR_CHANNELS):
            alphas = [image[start + 3] / 255 for image in apart]
            alpha = sum(alphas) / len(apart)

            self.assertAlmostEqual(
                blurred[start + 3] / 255, alpha, delta=2 / 255,
            )

            # Too little of a color to be read back from a byte
            if alpha < FAINT:
                continue

            for channel in range(3):
                light = sum(
                    linear(image[start + channel]) * covered
                    for image, covered in zip(apart, alphas, strict=True)
                ) / len(apart) / alpha

                self.assertAlmostEqual(
                    linear(blurred[start + channel]), light, delta=0.02,
                )

    def test_the_same_moment_twice_changes_nothing(self) -> None:
        """Test that a frame of a cube at rest is the frame of one moment."""
        plain = Presentation(image_size=48)

        for name, picture in {
                'studio': plain,
                'classic': replace(
                    plain, look=CLASSIC_LOOK, material=MATERIALS['stickers'],
                ),
                'day': replace(plain, scenery=SCENERIES['day']),
                'hologram': replace(plain, material=MATERIALS['hologram']),
        }.items():
            moment = moments_of(picture)[-1]
            once, twice = self.pictures([(moment,), (moment,) * 4], picture)

            with self.subTest(name=name):
                self.assertLessEqual(
                    max(
                        # What is hardly there has a color nobody sees
                        abs(one - other) * once[place | 3] // 255
                        for place, (one, other) in enumerate(
                            zip(once, twice, strict=True),
                        )
                    ),
                    3,
                )

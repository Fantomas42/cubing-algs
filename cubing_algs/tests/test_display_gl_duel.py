"""Tests for two algorithms played side by side."""
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING
from typing import cast
from unittest import mock

from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import VIEWER_BACKGROUND
from cubing_algs.display.gl.constants import VIEWER_TRANSPARENT
from cubing_algs.display.gl.duel import Board
from cubing_algs.display.gl.duel import Contender
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.duel import DuelFilm
from cubing_algs.display.gl.duel import legends_of
from cubing_algs.display.gl.duel_viewer import DUEL_HOLD
from cubing_algs.display.gl.duel_viewer import DUEL_SIZE
from cubing_algs.display.gl.duel_viewer import DuelViewer
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.font import line_height
from cubing_algs.display.gl.overlay import legend
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.viewer import Stage
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.exceptions import DuelError
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.rendering_matrix import Options
from cubing_algs.tests.test_display_gl_api import requires_gpu
from cubing_algs.tests.test_display_gl_filmstrip import png_size
from cubing_algs.tests.test_display_gl_studio import StudioTestCase
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.gl.overlay import Legend
    from cubing_algs.display.options import WindowOptions

CASE = "F R U' R' U R U R2 F' R U R U' R'"
HUMAN = "R U R' U' R' F R2 U' R' U' R U R' F'"
MACHINE = "U F2 U' F2 D R2 B2 U B2 D' R2"

SMALL = 48

# Few images, of moves as long on both sides.
PACE = Playback(duration=0.2, frame_rate=10.0)


def t_perm(labels: tuple[str, str] | None = None) -> Duel:
    """
    Oppose a hand and a machine on the same case.

    Args:
        labels: What each one is called.

    Returns:
        The duel.

    """
    cube = VCube()
    cube.rotate(CASE)

    return Duel(cube, HUMAN, MACHINE, labels=labels)


def film(playback: Playback = PACE) -> DuelFilm:
    """
    Film a duel whose first side ends long before the other.

    Args:
        playback: How it is played.

    Returns:
        The film.

    """
    duel = Duel(VCube(), 'R L', "R L U U'")
    sides = duel.contenders(playback.duration)
    first, second = (
        Film.of(duel.cube, side.moves, playback=playback) for side in sides
    )

    return DuelFilm((first, second), sides)


class TestDuel(unittest.TestCase):
    """Tests for what may be opposed, and for how long it takes."""

    def test_two_ends_are_refused(self) -> None:
        """Test that what solves another case is no rival."""
        with self.assertRaisesRegex(DuelError, "R / R'"):
            Duel(VCube(), 'R', "R'")

        self.assertTrue(issubclass(DuelError, ValueError))

    def test_two_ends_may_be_asked_for(self) -> None:
        """Test that the check is left out on demand."""
        duel = Duel(VCube(), 'R', "R'", check=False)

        self.assertEqual(str(duel.second), "R'")

    def test_the_cube_may_end_held_otherwise(self) -> None:
        """Test that a rotation left over is no difference."""
        self.assertEqual(str(Duel(VCube(), 'R L', "R2 M' x'").first), 'R L')

    def test_a_move_the_cube_cannot_take(self) -> None:
        """Test that it is refused at once, and not while drawing."""
        with self.assertRaises(InvalidMoveError):
            Duel(VCube(size=2), 'R', 'M', check=False)

    def test_the_cube_is_left_alone(self) -> None:
        """Test that both play on copies."""
        cube = VCube()
        duel = Duel(cube, 'R L', 'L R')
        cube.rotate('U')

        self.assertTrue(duel.cube.is_solved)

    def test_the_times_are_the_ones_of_a_hand(self) -> None:
        """Test that the moves add up to what ergonomics estimates."""
        for side, moves in zip(
                t_perm().contenders(), (HUMAN, MACHINE), strict=True,
        ):
            with self.subTest(moves=moves):
                estimate = (
                    parse_moves(moves).ergonomics.estimated_execution_time
                )
                last = timetable(
                    side.moves, 3, Playback(duration=side.duration),
                )[-1]

                self.assertTrue(side.estimated)
                self.assertEqual(side.time, estimate)
                self.assertAlmostEqual(last.end, estimate)

    def test_a_pace_is_the_same_on_both_sides(self) -> None:
        """Test that a duration asked for is no longer an estimate."""
        first, second = Duel(VCube(), 'R L', 'L R').contenders(0.5)

        self.assertEqual((first.duration, second.duration), (0.5, 0.5))
        self.assertEqual((first.time, first.estimated), (1.0, False))

    def test_the_pauses_are_left_out(self) -> None:
        """Test that only the moves are timed."""
        duel = Duel(VCube(), 'R@0 . L@9000', 'L R')

        self.assertEqual(str(duel.first), 'R L')

    def test_no_move_takes_no_time(self) -> None:
        """Test that an empty algorithm is a contender like any other."""
        first, _ = Duel(VCube(), '', "R R'").contenders()

        self.assertEqual((first.time, first.duration), (0.0, 1.0))
        self.assertIn('0\u00a0moves', first.caption(3.0))


class TestCaptions(unittest.TestCase):
    """Tests for what is written under a cube."""

    def test_the_clock_stops_at_the_end(self) -> None:
        """Test that a time is between nothing and the whole of it."""
        side = Contender(parse_moves('R'), 'One', 0.5, 0.5, estimated=True)

        for clock, told in ((-1.0, '0.00'), (0.25, '0.25'), (9.0, '0.50')):
            with self.subTest(clock=clock):
                self.assertEqual(
                    side.caption(clock),
                    f'1\u00a0move \u00b7 { told } / 0.50\u00a0s estimated',
                )

    def test_only_an_estimate_is_called_one(self) -> None:
        """Test that a pace asked for is told as it is."""
        side = Contender(parse_moves('R'), 'One', 0.5, 0.5, estimated=False)

        self.assertNotIn('estimated', side.caption(0.0))

    def test_an_algorithm_is_called_by_its_moves(self) -> None:
        """Test that a label left out is the algorithm, on two lines."""
        first, _ = t_perm().contenders()
        named, _ = t_perm(('Hand', 'Machine')).contenders()

        self.assertEqual(first.label, HUMAN)
        self.assertEqual(named.lines(0.0, 512, 30)[0], 'Hand')
        self.assertTrue(first.lines(0.0, 64, 12)[1].endswith('\u2026'))

    def test_the_band_does_not_move(self) -> None:
        """Test that no moment takes more lines than the last one."""
        for side in t_perm().contenders():
            for width in (64, 128, 256):
                most = len(side.lines(side.time, width, 12))

                for step in range(20):
                    self.assertLessEqual(
                        len(side.lines(side.time * step / 19, width, 12)),
                        most,
                    )


class TestDuelFilm(unittest.TestCase):
    """Tests for two animations read as one."""

    def test_the_first_done_waits(self) -> None:
        """Test that the film lasts as long as the longer side."""
        played = film()
        images = list(played)
        done = [image.frames[0] for image in images][-3:]

        self.assertEqual(len(images), len(list(played.films[1])))
        self.assertIs(done[0], done[2])
        self.assertEqual(images[0].clocks, (0.0, 0.0))
        self.assertAlmostEqual(images[-1].clocks[0], 0.4)
        self.assertAlmostEqual(images[-1].clocks[1], 0.8)

    def test_a_director_leaves_before_the_clock(self) -> None:
        """Test that the time a camera takes is not the one of a hand."""
        played = film(replace(PACE, camera='director'))

        self.assertEqual(sum(played.runs()), len(list(played)))
        self.assertEqual(
            [image.clocks for image in played][:4], [(0.0, 0.0)] * 4,
        )

    def test_a_speed_leaves_the_clock_to_the_hand(self) -> None:
        """Test that twice as fast is the same time told, in fewer images."""
        images = list(film(replace(PACE, speed=2.0)))

        self.assertLess(len(images), len(list(film())))
        self.assertAlmostEqual(images[-1].clocks[1], 0.8)


@requires_gpu
class TestOutputs(unittest.TestCase):
    """Tests for the image and the animation of a duel."""

    @classmethod
    def setUpClass(cls) -> None:
        """Draw every duel on a single context."""
        cls.enterClassContext(shared_context())

    def test_the_image_is_two_pictures_and_a_band(self) -> None:
        """Test that an image is twice as wide, and higher by its captions."""
        plain = png_size(t_perm().render(image_size=SMALL))
        told = png_size(t_perm().render(image_size=SMALL, overlay='cycles'))

        self.assertEqual(plain[0], 2 * SMALL)
        self.assertGreater(plain[1], SMALL)
        self.assertEqual(told, (plain[0], plain[1] + 2 * line_height(12)))

    def test_a_color_is_the_same_value_on_both_sides(self) -> None:
        """Test that both sides are painted on one scale, everywhere."""
        duel = t_perm()
        overlay = 'ergonomics'
        bounds = [
            legend(moves, overlay).high for moves in (HUMAN, MACHINE)
        ]
        self.assertLess(min(bounds), max(bounds) / 2)

        with mock.patch(
                'cubing_algs.display.gl.duel.Artist.of',
                side_effect=RuntimeError,
        ) as artist:
            with self.assertRaises(RuntimeError):
                duel.render(image_size=SMALL, overlay=overlay)

            with self.assertRaises(RuntimeError):
                duel.animate('duel.gif', image_size=SMALL, overlay=overlay)

        viewer = DuelViewer(duel, {'overlay': overlay})
        told = [call.args[2] for call in artist.call_args_list]
        told.append(legends_of([side.animation for side in viewer.sides]))
        viewer.advance(1.0)
        told.append(legends_of([side.animation for side in viewer.sides]))
        viewer.reset_cube()
        told.append(legends_of([side.animation for side in viewer.sides]))

        self.assertEqual(len(told), 5)

        for first, second in told:
            self.assertEqual(first, second)
            self.assertEqual(cast('Legend', first).high, max(bounds))

    def test_the_scale_is_the_one_painted(self) -> None:
        """Test that the lighter side never reaches the end of the ramp."""
        with mock.patch(
                'cubing_algs.display.gl.duel.Artist.sheet',
                autospec=True, side_effect=RuntimeError,
        ) as drawn:
            for moves in (('R', 'R R R R R'), ('R R R R R', 'R')):
                with self.assertRaises(RuntimeError):
                    Duel(VCube(), *moves).render(
                        image_size=SMALL, overlay='mobility',
                    )

        painted = [
            {
                color
                for instance in frame[0].scene.instances
                for color in instance.colors
            }
            for call in drawn.call_args_list
            for frame in call.args[1].frames
        ]

        # Both are at their first move: one turn is one color
        self.assertEqual(len(painted), 4)

        for colors in painted[1:]:
            self.assertEqual(colors, painted[0])

    def test_the_side_done_is_solved(self) -> None:
        """Test that the image is the moment the faster one ends."""
        duel = t_perm()

        with mock.patch(
                'cubing_algs.display.gl.duel.Artist.sheet',
                autospec=True, side_effect=RuntimeError,
        ) as drawn, self.assertRaises(RuntimeError):
            duel.render(image_size=SMALL)

        meeting = drawn.call_args.args[1]
        first, second = duel.contenders()

        self.assertLess(first.time, second.time)
        self.assertEqual(meeting.clocks, (first.time, first.time))
        self.assertEqual(
            [
                instance.colors
                for instance in meeting.frames[0][0].scene.instances
            ],
            [
                instance.colors
                for instance in Viewer(VCube()).scene.instances
            ],
        )

    def test_an_animation_is_written(self) -> None:
        """Test that both sides are in every frame, whatever the format."""
        duel = Duel(VCube(), 'R L', 'L R')

        with tempfile.TemporaryDirectory() as directory:
            for name in ('duel.gif', 'duel.webp', 'duel.png'):
                with self.subTest(name=name):
                    paths = duel.animate(
                        Path(directory) / name, image_size=SMALL,
                        frame_rate=10.0, scenery='day',
                    )

                    self.assertTrue(all(path.exists() for path in paths))

            self.assertEqual(
                png_size(paths[0].read_bytes()),
                Board.square(SMALL, duel.contenders(), legend=False).size,
            )

    def test_an_option_of_another_output_is_refused(self) -> None:
        """Test that each output checks what it is given."""
        with self.assertRaises(UnknownOptionError):
            t_perm().render(speed=2.0)  # type: ignore[call-arg]

        with self.assertRaises(UnknownOptionError):
            t_perm().animate('x.gif', debug=True)  # type: ignore[call-arg]

        with self.assertRaises(UnknownOptionError):
            t_perm().view(loop=1)  # type: ignore[call-arg]


def finished(viewer: DuelViewer) -> bool:
    """
    Tell whether both algorithms are done.

    Args:
        viewer: The duel.

    Returns:
        True when both cubes have reached their final state.

    """
    return all(side.animation.finished for side in viewer.sides)


class TestDuelViewer(unittest.TestCase):
    """Tests for the window of a duel, no window being open."""

    def test_the_window_holds_two_pictures(self) -> None:
        """Test that the size of a picture is the one asked for."""
        for options, side in (({}, DUEL_SIZE), ({'image_size': 200}, 200)):
            viewer = DuelViewer(t_perm(), cast('WindowOptions', options))

            with self.subTest(side=side):
                self.assertEqual(viewer.window_size[0], 2 * side)
                self.assertGreater(viewer.window_size[1], side)

        self.assertEqual(
            DuelViewer(t_perm(), {'window_size': (300, 200)}).window_size,
            (300, 200),
        )

    def test_both_play_to_the_same_end(self) -> None:
        """Test that the duel starts by itself, and ends solved."""
        viewer = DuelViewer(t_perm(), {})
        viewer.advance(DUEL_HOLD / 2)

        self.assertEqual(
            [side.animation.scene for side in viewer.sides],
            [side.animation.resting for side in viewer.sides],
        )
        self.assertFalse(finished(viewer))

        viewer.advance(DUEL_HOLD / 2 + viewer.contenders[0].time + 0.01)
        self.assertEqual(
            [side.animation.finished for side in viewer.sides], [True, False],
        )

        viewer.advance(5.0)
        self.assertTrue(finished(viewer))
        self.assertTrue(all(side.cube.is_solved for side in viewer.sides))

    def test_it_is_played_again(self) -> None:
        """Test that a key brings both cubes back to the start."""
        viewer = DuelViewer(t_perm(), {'camera': 'director', 'speed': 2.0})
        viewer.advance(9.0)
        viewer.reset_cube()

        self.assertFalse(finished(viewer))
        self.assertEqual(
            {side.cube.state for side in viewer.sides},
            {t_perm().cube.state},
        )

        viewer.advance(9.0)
        self.assertTrue(finished(viewer))

    def test_no_move_is_taken(self) -> None:
        """Test that a key turning a face does nothing."""
        viewer = DuelViewer(t_perm(), {})

        self.assertFalse(viewer.press('R'))
        self.assertFalse(viewer.pending)

    def test_the_orbit_is_shared(self) -> None:
        """Test that both are seen from the same place, always."""
        viewer = DuelViewer(t_perm(), {'camera': 'director'})
        viewer.advance(2.0)
        viewer.drag(40.0, -12.0)
        viewer.advance(0.5)
        viewer.scroll(2.0)

        first, second = (side.camera for side in viewer.sides)

        self.assertEqual(
            (first.yaw, first.pitch, first.distance),
            (second.yaw, second.pitch, second.distance),
        )

        viewer.reset_camera()

        for side in viewer.sides:
            self.assertFalse(side.steered)
            self.assertNotEqual(side.camera.distance, first.distance)

    def test_what_a_host_sets_goes_for_both(self) -> None:
        """Test that opening the cube opens the two of them."""
        viewer = DuelViewer(t_perm(), {})
        viewer.exploded = True
        viewer.show_axes = True
        viewer.advance(0.1)

        for side in viewer.sides:
            self.assertTrue(side.show_axes)
            self.assertGreater(side.spread, 0.0)

    def test_the_keys_are_told(self) -> None:
        """Test that the window says how to play the duel again."""
        with mock.patch(
                'cubing_algs.display.gl.host.GlfwHost.run', autospec=True,
        ) as run:
            t_perm().view(image_size=100)

        host = run.call_args.args[0]

        self.assertIsInstance(host.viewer, DuelViewer)
        self.assertTrue(host.moves)
        self.assertIn('Play the duel again', host.help)
        self.assertNotIn('Turn a face', host.help)


def part_of(viewer: DuelViewer, area: tuple[int, int, int, int]) -> bytes:
    """
    Read a part of what a duel drew.

    Args:
        viewer: The duel.
        area: Which part, as moderngl writes one.

    Returns:
        Its pixels.

    """
    return viewer.require_stage().framebuffer.read(
        area, components=COLOR_CHANNELS,
    )


class TestDuelStage(StudioTestCase):
    """Tests for the two cubes drawn in one surface."""

    def opened(
            self,
            size: tuple[int, int],
            options: Options | None = None,
    ) -> DuelViewer:
        """
        Open a duel on a surface without a screen.

        Args:
            size: Width and height of the surface, in pixels.
            options: The options of the window.

        Returns:
            The viewer, its first frame drawn.

        """
        viewer = DuelViewer(t_perm(), cast('WindowOptions', options or {}))
        target = self.context.simple_framebuffer(size, COLOR_CHANNELS)
        self.addCleanup(target.release)
        viewer.attach(
            Stage.attach(self.context, viewer.geometry, size, target),
        )
        self.addCleanup(viewer.detach)
        viewer.frame(0.0)

        return viewer

    def test_each_side_is_the_cube_alone(self) -> None:
        """Test that a cube is drawn in its part as in its own window."""
        for options in (
                {'scenery': 'day'}, {'drawing': 'comic'}, {'material': 'neon'},
                {'lighting': 'classic', 'show_axes': True},
        ):
            viewer = self.opened((201, 170), options)
            board = viewer.board((201, 170))
            areas = [
                (left, board.band, width, board.height)
                for left, width in zip(board.lefts, board.widths, strict=True)
            ]

            for area in areas:
                alone = Viewer.from_options(
                    t_perm().cube, cast('WindowOptions', options),
                )
                target = self.context.simple_framebuffer(
                    area[2:], COLOR_CHANNELS,
                )
                self.addCleanup(target.release)
                alone.attach(Stage.attach(
                    self.context, alone.geometry, area[2:], target,
                ))
                self.addCleanup(alone.detach)
                alone.frame(0.0)

                with self.subTest(options=options, area=area):
                    expected = target.read(components=COLOR_CHANNELS)
                    drawn = part_of(viewer, area)

                    self.assertGreater(len(set(expected)), 20)
                    # An edge may be rounded the other way
                    self.assertLess(
                        sum(
                            abs(one - other) > 3 for one, other in zip(
                                drawn, expected, strict=True,
                            )
                        ),
                        len(expected) // 100,
                    )

    def test_a_resize_moves_both(self) -> None:
        """Test that each side follows, and that nothing is too small."""
        viewer = self.opened((200, 160))

        for size in ((320, 240), (90, 300), (41, 20), (2, 1)):
            with self.subTest(size=size):
                viewer.resize(size)
                viewer.frame(0.01)
                board = viewer.board(size)

                self.assertEqual(board.size, size)
                self.assertEqual(
                    [side.require_stage().size for side in viewer.sides],
                    [(width, board.height) for width in board.widths],
                )
                self.assertEqual(
                    [side.require_stage().corner for side in viewer.sides],
                    [(left, board.band) for left in board.lefts],
                )

    def test_a_minimized_window_is_ignored(self) -> None:
        """Test that no size keeps the one before."""
        viewer = self.opened((200, 160))

        for size in ((0, 0), (1, 50), (50, 0)):
            viewer.resize(size)

            self.assertEqual(viewer.require_stage().size, (200, 160))

    def test_the_captions_are_on_their_band(self) -> None:
        """Test that the clock is written, and moves."""
        viewer = self.opened((300, 220))
        band = (0, 0, 300, viewer.board((300, 220)).band)
        before = part_of(viewer, band)
        ground = bytes(round(channel * 255) for channel in VIEWER_BACKGROUND)

        self.assertEqual(before[:COLOR_CHANNELS], ground)
        self.assertGreater(len(set(before)), len(set(ground)))

        viewer.frame(0.0)
        self.assertEqual(part_of(viewer, band), before)

        viewer.frame(1.5)
        self.assertNotEqual(part_of(viewer, band), before)

    def test_a_clear_window_stays_clear(self) -> None:
        """Test that a desktop is seen between the letters."""
        viewer = self.opened((300, 220))
        viewer.require_stage().background = VIEWER_TRANSPARENT
        viewer.frame(0.0)

        self.assertEqual(part_of(viewer, (0, 0, 1, 1)), bytes(4))

    def test_a_screenshot_is_the_whole_duel(self) -> None:
        """Test that both cubes are written, on the size of the window."""
        viewer = self.opened((301, 240), {'overlay': 'mobility'})

        with (
                tempfile.TemporaryDirectory() as directory,
                redirect_stdout(StringIO()),
        ):
            path = viewer.screenshot(Path(directory) / 'duel.png')

            self.assertEqual(png_size(path.read_bytes()), (301, 240))

        viewer.resize((40, 10))
        self.assertEqual(len(viewer.picture()), 40 * 10 * COLOR_CHANNELS)

    def test_the_profile_counts_both(self) -> None:
        """Test that a report is about all that is drawn."""
        viewer = self.opened((200, 160))
        profile = viewer.profile()

        self.assertEqual(
            profile.triangles,
            sum(side.profile().triangles for side in viewer.sides),
        )
        self.assertEqual(profile.size, (200, 160))

    def test_everything_is_given_back(self) -> None:
        """Test that closing twice is no error, and leaves no stage."""
        viewer = self.opened((200, 160))
        viewer.detach()
        viewer.detach()

        self.assertIsNone(viewer.stage)
        self.assertIsNone(viewer.band)
        self.assertTrue(all(side.stage is None for side in viewer.sides))

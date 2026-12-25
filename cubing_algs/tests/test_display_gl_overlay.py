"""
Tests for the analysis painted on the stickers.

The values expected are worked out by hand, on a cube one can hold: a
face per line, U R F D L B, each read from its top left corner. Nothing
here needs a GPU.
"""
import unittest
from dataclasses import replace
from itertools import pairwise

from cubing_algs.display.gl.animation import Animation
from cubing_algs.display.gl.film import Film
from cubing_algs.display.gl.geometry import FACE_BASES
from cubing_algs.display.gl.overlay import Gauge
from cubing_algs.display.gl.overlay import Legend
from cubing_algs.display.gl.overlay import legend
from cubing_algs.display.gl.overlay import ramp_color
from cubing_algs.display.gl.overlay import read_history
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import build_color
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scene import paint_scene
from cubing_algs.display.gl.transforms import ORIGIN
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.options import HEAT
from cubing_algs.display.options import OVERLAYS
from cubing_algs.display.options import Overlay
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.vcube import VCube

SEXY = "R U R' U'"
NOTHING = '000000000'

# The right layer, a digit standing for what it was carried by.
RIGHT_LAYER = (
    '001001001 111111111 001001001 001001001 000000000 100100100'
)
MIDDLE_LAYER = (
    '010010010 000000000 010010010 010010010 000000000 010010010'
)

# What a move takes from the hand, one minus its weight in ergonomics.
EFFORTS = {'R': 0.05, 'R2': 0.12, 'M2': 0.55}

READINGS = {
    ('mobility', 'R'): RIGHT_LAYER,
    ('mobility', 'R2'): RIGHT_LAYER,
    ('mobility', 'M2'): MIDDLE_LAYER,
    # UFR went right, down and up again: R, then U, then R'
    ('mobility', SEXY):
        '333223223 333222322 223002003 003002002 322000000 333200200',
    # A quarter turn: two steps along its face, three around an edge
    ('impact', 'R'):
        '003003003 222202222 003003003 003003003 000000000 300300300',
    # A half turn: across the face, or to the face behind
    ('impact', 'R2'):
        '006004006 424202424 006004006 006004006 000000000 600400600',
    ('impact', 'M2'): MIDDLE_LAYER.replace('1', '6'),
}

# Every facelet of a piece is in the cycle of the piece: how many cycles
# there are, and how many facelets are in one.
CYCLES = {
    'R': (2, 4 * 3 + 4 * 2),
    'R2': (4, 4 * 3 + 4 * 2),
    'M2': (4, 4 * 2 + 4),
    'x': (0, 0),
    # Two pairs of corners, and three edges
    SEXY: (3, 4 * 3 + 3 * 2),
}


def read(name: str, moves: str, size: int = 3) -> list[float]:
    """
    Measure an algorithm.

    Args:
        name: The overlay.
        moves: The algorithm.
        size: Size of the cube.

    Returns:
        The value of each place of the cube it leads to.

    """
    return Gauge(OVERLAYS[name], size, moves).reading()


def digits(written: str) -> list[float]:
    """
    Read values written one digit each.

    Args:
        written: The faces, apart from one another.

    Returns:
        The values.

    """
    return [float(digit) for digit in written.replace(' ', '')]


def seen(scene: Scene) -> dict[tuple[int, ...], Color]:
    """
    Tell the color seen at each place and in each direction.

    Args:
        scene: The cube.

    Returns:
        The colors, by where the side of a piece is and faces.

    """
    return {
        tuple(round(10 * value) for value in (
            *instance.model.transform_point(ORIGIN),
            *instance.model.transform_direction(basis.normal),
        )): color
        for instance in scene.instances
        for basis, color in zip(FACE_BASES, instance.colors, strict=True)
    }


class TestValues(unittest.TestCase):
    """Tests for the value of each facelet."""

    def test_the_values_are_the_ones_worked_out_by_hand(self) -> None:
        """Test how often, and how far, every facelet was carried."""
        for (name, moves), expected in READINGS.items():
            with self.subTest(overlay=name, moves=moves):
                self.assertEqual(read(name, moves), digits(expected))

    def test_the_effort_is_the_one_of_the_moves(self) -> None:
        """Test that each move is weighed as the ergonomics do."""
        for moves, effort in EFFORTS.items():
            layer = MIDDLE_LAYER if moves == 'M2' else RIGHT_LAYER

            for value, carried in zip(
                    read('ergonomics', moves), digits(layer), strict=True,
            ):
                self.assertAlmostEqual(value, carried * effort)

        # The corner now at UFR was carried by R, U and U'
        self.assertAlmostEqual(
            read('ergonomics', SEXY)[8], 0.05 + 0.02 + 0.0,
        )

    def test_a_cycle_holds_whole_pieces(self) -> None:
        """Test how many cycles there are, and what is in them."""
        for moves, (number, facelets) in CYCLES.items():
            values = read('cycles', moves)

            with self.subTest(moves=moves):
                self.assertEqual(set(values) - {0.0}, set(range(1, number + 1)))
                self.assertEqual(sum(map(bool, values)), facelets)

        # The two corners the sexy move trades: UFR with DFR
        values = read('cycles', SEXY)
        self.assertEqual(
            {values[place] for place in (8, 9, 20)},
            {values[place] for place in (29, 15, 26)},
        )

    def test_a_piece_turned_on_the_spot_is_a_cycle(self) -> None:
        """Test that two corners twisted in place are told apart."""
        values = read('cycles', f"{ SEXY * 2 } D { "U R U' R'" * 2 } D'")

        self.assertGreater(max(values), 1.0)

    def test_a_rotation_counts_for_nothing(self) -> None:
        """Test that a cube reads the same however it is turned."""
        for name in OVERLAYS:
            if name == 'none':
                continue

            with self.subTest(overlay=name):
                self.assertEqual(set(read(name, 'x')), {0.0})

                # B is turned by another gesture than R
                if name == 'ergonomics':
                    continue

                self.assertEqual(
                    sorted(read(name, f'y { SEXY } x2')),
                    sorted(read(name, "B U B' U'")),
                )

    def test_the_facelets_go_with_the_cube(self) -> None:
        """Test that a rotation after the moves takes the values along."""
        # x brings the front on top, and R stays where it is
        self.assertEqual(read('mobility', 'R x'), digits(RIGHT_LAYER))
        self.assertEqual(
            read('mobility', 'R y')[18:27], digits('111111111'),
        )

    def test_other_sizes(self) -> None:
        """Test the values of a 2x2x2 and of a 4x4x4."""
        small = '0101 1111 0101 0101 0000 1010'
        self.assertEqual(read('mobility', 'R', 2), digits(small))
        # Nothing measures how far on another size: it moved, or not
        self.assertEqual(read('impact', 'R', 2), digits(small))
        self.assertEqual(max(read('cycles', 'R', 2)), 1.0)

        inner = '0010' * 4
        still = '0' * 16
        layer = f'{ inner } { still } { inner } { inner } { still } '
        self.assertEqual(
            read('mobility', '2R', 4), digits(layer + '0100' * 4),
        )
        self.assertEqual(
            read('impact', '2R', 4), digits(layer + '0100' * 4),
        )
        # A cycle of wings, and two of centers
        self.assertEqual(max(read('cycles', '2R', 4)), 3.0)

    def test_it_agrees_with_the_impacts(self) -> None:
        """Test that the distances are the ones of the analysis."""
        for moves in (SEXY, "M E S' x R", "Rw U2 z' F", "y R U R' F'"):
            impacts = parse_moves(moves).impacts()
            distances = impacts.facelets_manhattan_distance
            self.assertIsNotNone(distances)

            gauge = Gauge(OVERLAYS['impact'], 3, moves)

            with self.subTest(moves=moves):
                self.assertEqual(
                    {
                        place: value
                        for place, value in enumerate(gauge.values()) if value
                    },
                    distances.distances if distances else {},
                )

    def test_pauses_and_times_are_nothing(self) -> None:
        """Test that a move is one, however it is played."""
        self.assertEqual(
            read('mobility', "R@0 .@100 U@200 R'@300 U'@400"),
            read('mobility', SEXY),
        )
        gauge = Gauge(OVERLAYS['mobility'])
        gauge.play(parse_moves('.')[0])
        self.assertEqual(set(gauge.values()), {0.0})


class TestRamp(unittest.TestCase):
    """Tests for the colors standing for the values."""

    def test_a_stop_is_its_color(self) -> None:
        """Test that the ends and the stops are the ones written."""
        for number, color in enumerate(HEAT):
            self.assertEqual(
                ramp_color(HEAT, number / (len(HEAT) - 1)),
                build_color(color),
            )

        self.assertEqual(ramp_color(HEAT, 2.0), build_color(HEAT[-1]))

    def test_colors_are_mixed_as_light(self) -> None:
        """Test that half way from black to white is no middle gray."""
        middle = ramp_color(('#000000', '#ffffff'), 0.5)

        self.assertEqual(round(255 * middle[0]), 188)
        self.assertLess(ramp_color(('#000000', '#ffffff'), 1e-4)[0], 0.01)

    def test_a_wrong_overlay_is_refused(self) -> None:
        """Test that a mistake is told before anything is drawn."""
        with self.assertRaisesRegex(UnknownOptionError, '"impact"'):
            Overlay('wrong', 'impct')

        for ramp in (('#000000',), ('#000000', 'white')):
            with self.assertRaisesRegex(ValueError, 'A ramp is two colors'):
                Overlay('wrong', 'impact', ramp)

    def test_the_legend_says_the_scale(self) -> None:
        """Test the ramp and its bounds, as data."""
        self.assertEqual(
            legend(SEXY, 'mobility'), Legend('Mobility', 'moves', 0, 3, HEAT),
        )
        self.assertEqual(legend('x', 'mobility').high, 0.0)
        self.assertEqual(legend('R', 'impact').unit, 'facelets')
        self.assertEqual(legend('R', 'impact', 2).unit, '')
        self.assertEqual(
            legend('R', Overlay('impact', 'impact')).title, 'impact',
        )

        with self.assertRaisesRegex(ValueError, 'mobility, impact'):
            legend('R', 'none')

    def test_the_legend_names_the_colors(self) -> None:
        """Test the color of a value, for whoever writes a legend."""
        scale = legend(SEXY, 'mobility')

        self.assertEqual(
            [scale.color(value) for value in (0, 1.5, 3)],
            [HEAT[0], HEAT[3], HEAT[-1]],
        )
        self.assertEqual(legend('', 'mobility').color(0), HEAT[0])


class TestPainting(unittest.TestCase):
    """Tests for the colors landing on the pieces."""

    presentation = Presentation(overlay=OVERLAYS['mobility'])

    def test_the_mask_has_the_last_word(self) -> None:
        """Test that only a facelet plainly shown is painted."""
        cube = VCube()
        mask = '01234' + '1' * 49
        painted = [(1.0, 0.0, 1.0)] * 54
        plain = seen(build_scene(cube, mask=mask))
        colored = seen(
            paint_scene(build_scene(cube, mask=mask), cube, mask, painted),
        )

        kept = [place for place in plain if plain[place] == colored[place]]
        top = [
            place for place in kept
            if place[3:] == (0, 10, 0) and place[1] == 7
        ]

        # The codes 0, 2 and 4 of the top: the whole piece of 3 but its
        # other side is still there, that side being shown
        self.assertEqual(len(top), 4)
        self.assertEqual(
            sum(color == painted[0] for color in colored.values()), 50,
        )

    def test_nothing_changes_at_once(self) -> None:
        """Test that a move lands in the colors it was turning in."""
        for name in ('mobility', 'impact', 'cycles', 'ergonomics'):
            animation = Animation(
                VCube(), f'{ SEXY } M x Rw2',
                replace(
                    self.presentation, overlay=OVERLAYS[name],
                    mask='10' * 27,
                ),
            )

            while animation.turn is not None:
                rest = animation.step - animation.elapsed
                before = seen(animation.advance(rest - 1e-6))
                after = seen(animation.advance(2e-6))

                with self.subTest(overlay=name, move=str(animation.move)):
                    self.assertEqual(before.keys(), after.keys())
                    self.assertLess(max(
                        abs(one - other)
                        for place in before
                        for one, other in zip(
                            before[place], after[place], strict=True,
                        )
                    ), 1e-3)

    def test_the_colors_change_as_a_layer_turns(self) -> None:
        """Test that the pieces carried heat up, and no other one."""
        animation = Animation(VCube(), 'R U', self.presentation)
        start = animation.scene
        half = animation.advance(animation.step / 2)

        for one, other in zip(start.instances, half.instances, strict=True):
            self.assertEqual(one.colors is other.colors, one.cubie.x != 2)

    def test_a_film_ends_on_the_image(self) -> None:
        """Test that an animation leads to what an image shows."""
        for name in ('mobility', 'impact', 'cycles', 'ergonomics'):
            presentation = replace(self.presentation, overlay=OVERLAYS[name])
            *_, last = Film.of(VCube(), SEXY, presentation)
            cube = VCube()
            cube.rotate(SEXY)
            gauge = Gauge(OVERLAYS[name], 3, read_history(cube))
            still = paint_scene(
                build_scene(cube, presentation.colors, last[0].scene.geometry),
                cube, '', gauge.paint(),
            )

            with self.subTest(overlay=name):
                self.assertEqual(seen(last[0].scene), seen(still))

    def test_an_animation_tells_of_its_own_moves(self) -> None:
        """Test that what set the cube up is left out."""
        cube = VCube()
        cube.rotate(SEXY)

        self.assertEqual(
            seen(Animation(cube, 'R', self.presentation).scene),
            seen(Animation(VCube(), 'R', self.presentation).scene),
        )

    def test_a_window_goes_on_from_the_history(self) -> None:
        """Test that the scale of a window follows its moves."""
        cube = VCube()
        cube.rotate('R')
        viewer = Viewer(cube, overlay='mobility')
        bounds = []

        for move in ('', 'R', "R'"):
            viewer.push(move)
            viewer.advance(0.0)
            before = seen(viewer.scene)
            viewer.advance(1e-6)
            after = seen(viewer.scene)
            self.assertLess(max(
                abs(before[place][0] - after[place][0]) for place in before
            ), 1e-3)
            viewer.advance(1.0)
            scale = viewer.legend
            self.assertIsNotNone(scale)
            bounds.append(scale.high if scale else 0.0)

        self.assertEqual(bounds, [1.0, 2.0, 3.0])
        self.assertTrue(all(low < high for low, high in pairwise(bounds)))

        viewer.reset_cube()
        self.assertEqual(viewer.legend, legend('R', 'mobility'))
        self.assertIsNone(Viewer(cube).legend)

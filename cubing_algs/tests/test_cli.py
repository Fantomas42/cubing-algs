"""Tests for the command line interface."""
import io
import json
import logging
import tempfile
import unittest
import warnings
from contextlib import redirect_stderr
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from cubing_algs.algorithm import Algorithm
from cubing_algs.cases import Case
from cubing_algs.cases import get_case
from cubing_algs.cli import ANSI_CODES
from cubing_algs.cli import colored
from cubing_algs.cli import main
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.encode import encode_png
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.seal import Identicon
from cubing_algs.display.highlight import TRIGGER_INKS
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.invert import invert_moves
from cubing_algs.vcube import VCube

# Main algorithm of the OLL 27 case, which is not the first of the
# alternatives the case also lists.
MAIN_OLL_27 = "L' U2 L U L' U L"


class CliTestCase(unittest.TestCase):
    """Base class running the CLI and capturing its output."""

    @staticmethod
    def run_cli(*argv: str) -> tuple[int, str, str]:
        """
        Run the CLI capturing its outputs.

        Returns:
            Exit code, stdout and stderr contents.

        """
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()


class ParseCommandTestCase(CliTestCase):
    """Tests for the parse subcommand."""

    def test_parse_normalizes_algorithm(self) -> None:
        """Parse outputs the normalized algorithm."""
        code, out, _err = self.run_cli('parse', "R U R' U'")
        self.assertEqual(code, 0)
        self.assertEqual(out, "R U R' U'\n")

    def test_parse_invalid_moves_fails(self) -> None:
        """Parse fails with an error message on invalid input."""
        code, _out, err = self.run_cli('parse', 'R T')
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)

    def test_parse_invalid_moves_reports_single_diagnostic(self) -> None:
        """Parse silences the library log duplicating the CLI error."""
        code, _out, err = self.run_cli('parse', 'R T')
        self.assertEqual(code, 1)
        self.assertEqual(err.count('invalid move'), 1)
        self.assertFalse(
            logging.getLogger('cubing_algs.parsing').isEnabledFor(
                logging.ERROR,
            ),
        )


class MetricsCommandTestCase(CliTestCase):
    """Tests for the metrics subcommand."""

    def test_metrics_reports_scores(self) -> None:
        """Metrics outputs the metric scores of the algorithm."""
        code, out, _err = self.run_cli('metrics', "R U R' U'")
        self.assertEqual(code, 0)
        self.assertIn('htm:         4', out)
        self.assertIn('qtm:         4', out)
        self.assertIn('generators:  R U', out)


class ApplyCommandTestCase(CliTestCase):
    """Tests for the apply subcommand."""

    def test_apply_displays_cube(self) -> None:
        """Apply displays a non-empty cube rendering."""
        code, out, _err = self.run_cli('apply', "R U R' U'")
        self.assertEqual(code, 0)
        self.assertTrue(out)

    def test_apply_state_reports_facelets(self) -> None:
        """Apply with --state prints facelets and solved status."""
        code, out, _err = self.run_cli(
            'apply', "R U R' U'", '--state',
        )
        self.assertEqual(code, 0)
        self.assertIn(
            'Facelets: '
            'UULUUFUUFRRUBRRURRFFDFFUFFFDDRDDDDDDBLLLLLLLLBRRBBBBBB',
            out,
        )
        self.assertIn('Solved:   no', out)

    def test_apply_size_builds_a_bigger_cube(self) -> None:
        """Apply with --size runs the algorithm on an NxN cube."""
        code, out, _err = self.run_cli(
            'apply', "Rw U Rw' U'", '--size', '5', '--state',
        )
        expected = VCube(size=5)
        expected.rotate("Rw U Rw' U'")

        self.assertEqual(code, 0)
        self.assertIn(f'Facelets: { expected.state }', out)
        self.assertIn('Solved:   no', out)

    def test_apply_setup_then_inverse_is_solved(self) -> None:
        """Apply reports a solved cube when moves cancel the setup."""
        code, out, _err = self.run_cli(
            'apply', "U R U' R'", '--setup', "R U R' U'", '--state',
        )
        self.assertEqual(code, 0)
        self.assertIn('Solved:   yes', out)

    def test_apply_render_writes_a_png(self) -> None:
        """Apply with --render writes the image instead of the net."""
        with mock.patch.object(
                VCube, 'render', autospec=True, return_value=b'PNG',
        ) as rendered, TemporaryDirectory() as directory:
            path = Path(directory) / 'cube.png'
            code, out, _err = self.run_cli(
                'apply', "R U R' U'",
                '--mode', 'oll', '--render', str(path),
                '--image-size', '128', '--rotation', 'y90', '--distance', '20',
            )

        self.assertEqual(code, 0)
        self.assertIn(f'Rendered: { path }', out)
        self.assertEqual(
            rendered.call_args.kwargs,
            {
                'mode': 'oll',
                'image_size': 128,
                'rotation': 'y90',
                'distance': 20.0,
            },
        )

    def test_apply_render_replaces_the_terminal_net(self) -> None:
        """The cube goes to the file, not to the terminal, and once."""
        with mock.patch.object(
                VCube, 'render', autospec=True, return_value=b'PNG',
        ), TemporaryDirectory() as directory:
            path = Path(directory) / 'cube.png'
            _code, out, _err = self.run_cli(
                'apply', "R U R' U'", '--render', str(path), '--state',
            )

        self.assertEqual(out.count('\n'), 3)
        self.assertIn('Facelets: ', out)

    def test_apply_view_opens_a_window(self) -> None:
        """Apply with --view hands the cube over to the viewer."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            code, out, _err = self.run_cli(
                'apply', "R U R' U'", '--view', '--image-size', '320',
            )

        self.assertEqual(code, 0)
        self.assertEqual(out, '')
        self.assertEqual(viewed.call_args.kwargs['image_size'], 320)

    def test_apply_view_opens_at_the_default_size(self) -> None:
        """No size asked for leaves the one of the viewer alone."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            self.run_cli('apply', "R U R' U'", '--view')

        self.assertEqual(viewed.call_args.kwargs, {})

    def test_apply_orientation_is_held_before_the_algorithm(self) -> None:
        """The orientation is how the cube is held, so it comes first."""
        code, out, _err = self.run_cli(
            'apply', "R U R' U'", '--orientation', 'DF', '--state',
        )

        expected = VCube()
        expected.rotate('z2')
        expected.rotate("R U R' U'")

        self.assertEqual(code, 0)
        self.assertIn(f'Facelets: { expected.state }', out)

    def test_apply_orientation_uf_turns_nothing(self) -> None:
        """UF is how the cube is already held, so nothing is turned."""
        code, out, _err = self.run_cli(
            'apply', "R U R' U'", '--orientation', 'UF', '--state',
        )

        expected = VCube()
        expected.rotate("R U R' U'")

        self.assertEqual(code, 0)
        self.assertIn(f'Facelets: { expected.state }', out)

    def test_apply_orientation_holds_the_setup_too(self) -> None:
        """The setup is played in the orientation as well."""
        code, out, _err = self.run_cli(
            'apply', "U R U' R'", '--setup', "R U R' U'",
            '--orientation', 'RF', '--state',
        )

        expected = VCube()
        expected.rotate("z'")
        expected.rotate("R U R' U'")
        expected.rotate("U R U' R'")

        self.assertEqual(code, 0)
        self.assertIn(f'Facelets: { expected.state }', out)
        self.assertIn('Solved:   yes', out)

    def test_apply_orientation_reaches_the_render_as_a_turned_cube(
            self,
    ) -> None:
        """The backend is handed the turned cube, not the orientation."""
        with mock.patch.object(
                VCube, 'render', autospec=True, return_value=b'PNG',
        ) as rendered, TemporaryDirectory() as directory:
            code, _out, _err = self.run_cli(
                'apply', "R U R' U'", '--orientation', 'DF',
                '--render', str(Path(directory) / 'cube.png'),
            )

        expected = VCube()
        expected.rotate('z2')
        expected.rotate("R U R' U'")

        self.assertEqual(code, 0)
        self.assertEqual(rendered.call_args.args[0].state, expected.state)
        self.assertNotIn('orientation', rendered.call_args.kwargs)

    def test_apply_orientation_reaches_the_viewer_as_a_turned_cube(
            self,
    ) -> None:
        """The viewer opens on the turned cube, not on the orientation."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            code, _out, _err = self.run_cli(
                'apply', "R U R' U'", '--orientation', 'DF', '--view',
            )

        expected = VCube()
        expected.rotate('z2')
        expected.rotate("R U R' U'")

        self.assertEqual(code, 0)
        self.assertEqual(viewed.call_args.args[0].state, expected.state)
        self.assertNotIn('orientation', viewed.call_args.kwargs)

    def test_apply_invalid_orientation_fails(self) -> None:
        """Apply fails with an error message on an unknown orientation."""
        code, _out, err = self.run_cli(
            'apply', "R U R' U'", '--orientation', 'UU',
        )
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)

    def test_apply_render_and_view_are_both_honoured(self) -> None:
        """A file is written and a window opened, as case does too."""
        with (
                mock.patch.object(
                    VCube, 'render', autospec=True, return_value=b'PNG',
                ) as rendered,
                mock.patch.object(VCube, 'view', autospec=True) as viewed,
                TemporaryDirectory() as directory,
        ):
            path = Path(directory) / 'cube.png'
            code, out, _err = self.run_cli(
                'apply', "R U R' U'", '--view', '--render', str(path),
            )

        self.assertEqual(code, 0)
        self.assertIn(f'Rendered: { path }', out)
        self.assertEqual(rendered.call_count, 1)
        self.assertEqual(viewed.call_count, 1)
        self.assertEqual(
            viewed.call_args.args[0].state,
            rendered.call_args.args[0].state,
        )


class OverlayCommandTestCase(CliTestCase):
    """Tests for an analysis painted from the command line."""

    def test_no_mask_hides_an_overlay(self) -> None:
        """What is painted is not dimmed by a mask nobody asked for."""
        for command in (('apply', "R U R' U'"), ('case', 'OLL', '27')):
            with TemporaryDirectory() as named, mock.patch.object(
                    VCube, 'render', autospec=True, return_value=b'PNG',
            ) as drawn:
                self.run_cli(
                    *command, '--overlay', 'mobility',
                    '--render', str(Path(named) / 'x.png'),
                )

            with self.subTest(command=command[0]):
                self.assertEqual(
                    drawn.call_args.kwargs.get('overlay'), 'mobility',
                )
                self.assertFalse(drawn.call_args.kwargs.get('mask'))


class FingerprintCommandTestCase(CliTestCase):
    """Tests for the fingerprint subcommand."""

    def test_the_image_is_written(self) -> None:
        """The options are handed over, and the path is said."""
        with tempfile.TemporaryDirectory() as named, mock.patch.object(
                Algorithm, 'fingerprint', autospec=True, return_value=b'PNG',
        ) as drawn:
            path = Path(named) / 'sexy.png'
            code, out, err = self.run_cli(
                'fingerprint', "R U R' U'", '--out', str(path),
                '--size', '4', '--orientation', 'DF', '--palette', 'pastel',
            )
            self.assertEqual(path.read_bytes(), b'PNG')

        self.assertEqual((code, err), (0, ''))
        self.assertEqual(out, f'Fingerprint: { path }\n')
        self.assertEqual(drawn.call_args.args[1], 4)
        self.assertEqual(
            drawn.call_args.kwargs,
            {'orientation': 'DF', 'palette': 'pastel'},
        )

    def test_a_cut_is_said(self) -> None:
        """Curves left open are told of, on the error output."""
        def cut(*_args: object, **_options: object) -> bytes:
            warnings.warn('Fingerprint cut', stacklevel=1)
            return b'PNG'

        with tempfile.TemporaryDirectory() as named, mock.patch.object(
                Algorithm, 'fingerprint', cut,
        ):
            code, _out, err = self.run_cli(
                'fingerprint', 'R U', '--out', str(Path(named) / 'x.png'),
            )

        self.assertEqual((code, err), (0, 'Warning: Fingerprint cut\n'))


class StripCommandTestCase(CliTestCase):
    """Tests for the strip subcommand."""

    def test_a_missing_pillow_is_told(self) -> None:
        """A caption without Pillow is an error, and no traceback."""
        with TemporaryDirectory() as named, mock.patch.object(
                VCube, 'strip', side_effect=ImportError('requires Pillow'),
        ):
            code, _out, err = self.run_cli(
                'strip', 'R', '--out', str(Path(named) / 'r.png'),
            )

        self.assertEqual((code, err), (1, 'Error: requires Pillow\n'))

    def test_the_strip_is_written(self) -> None:
        """The setup is played first, and the options are handed over."""
        with TemporaryDirectory() as named, mock.patch.object(
                VCube, 'strip', autospec=True, return_value=b'PNG',
        ) as drawn:
            path = Path(named) / 'sexy.png'
            code, out, err = self.run_cli(
                'strip', "R U R' U'", '--out', str(path), '--setup', 'F',
                '--columns', '2', '--palette', 'pastel',
            )
            self.assertEqual(path.read_bytes(), b'PNG')

        self.assertEqual((code, err), (0, ''))
        self.assertEqual(out, f'Strip: { path }\n')

        cube = VCube()
        cube.rotate('F')

        self.assertEqual(drawn.call_args.args[0].state, cube.state)
        self.assertEqual(str(drawn.call_args.args[1]), "R U R' U'")
        self.assertEqual(
            drawn.call_args.kwargs, {'columns': 2, 'palette': 'pastel'},
        )


class DuelCommandTestCase(CliTestCase):
    """Tests for the duel subcommand."""

    def test_the_times_are_told(self) -> None:
        """No output but the comparison needs no GPU."""
        code, out, err = self.run_cli(
            'duel', 'R L', 'L R', '--labels', 'One', 'Other',
        )

        self.assertEqual((code, err), (0, ''))
        self.assertRegex(out, r'^One: 2 moves, \d\.\d\d s estimated\nOther: ')

    def test_two_ends_are_refused(self) -> None:
        """Different ends fail, unless they are asked for."""
        code, _out, err = self.run_cli('duel', 'R', 'L')

        self.assertEqual(code, 1)
        self.assertIn('same state', err)

        code, _out, _err = self.run_cli('duel', 'R', 'L', '--any-end')

        self.assertEqual(code, 0)

    def test_every_output_is_made(self) -> None:
        """The image, the animation and the window are handed their own."""
        with (
                TemporaryDirectory() as named,
                mock.patch.multiple(
                    Duel, render=mock.DEFAULT, animate=mock.DEFAULT,
                    view=mock.DEFAULT,
                ) as made,
        ):
            made['render'].return_value = b'PNG'
            made['animate'].return_value = [Path('duel.gif')]
            path = Path(named) / 'duel.png'
            code, out, err = self.run_cli(
                'duel', 'R L', 'L R', '--render', str(path),
                '--animate', 'duel.gif', '--view', '--speed', '2',
            )
            self.assertEqual(path.read_bytes(), b'PNG')

        self.assertEqual((code, err), (0, ''))
        self.assertIn(f'Rendered: { path }\nAnimated: duel.gif\n', out)
        self.assertEqual(made['render'].call_args.kwargs, {})
        self.assertEqual(made['animate'].call_args.kwargs, {'speed': 2.0})
        self.assertEqual(made['view'].call_args.kwargs, {'speed': 2.0})

    def test_an_option_nothing_reads_is_told(self) -> None:
        """A speed changes nothing to an image."""
        with (
                TemporaryDirectory() as named,
                mock.patch.object(Duel, 'render', return_value=b''),
        ):
            _code, _out, err = self.run_cli(
                'duel', 'R L', 'L R', '--render', str(Path(named) / 'x.png'),
                '--speed', '2',
            )

        self.assertIn('--speed', err)


class IdenticonCommandTestCase(CliTestCase):
    """Tests for the identicon subcommand."""

    def test_what_it_is_made_of_is_told(self) -> None:
        """No output but its algorithm and its options."""
        code, out, err = self.run_cli('identicon', 'cubing-algs')

        self.assertEqual((code, err), (0, ''))
        self.assertIn('Algorithm: F2 B2 R2', out)
        self.assertIn('Material: lava\n', out)

    def test_an_option_wins(self) -> None:
        """What is typed is handed over, the orientation included."""
        with (
                TemporaryDirectory() as named,
                mock.patch.object(
                    Identicon, 'render', return_value=b'PNG',
                ) as drawn,
        ):
            path = Path(named) / 'seal.png'
            code, _out, err = self.run_cli(
                'identicon', 'cubing-algs', '--render', str(path),
                '--material', 'clay', '--orientation', 'DF',
            )

        self.assertEqual((code, err), (0, ''))
        self.assertEqual(
            drawn.call_args.kwargs, {'material': 'clay', 'orientation': 'DF'},
        )


class MosaicCommandTestCase(CliTestCase):
    """Tests for the mosaic subcommand."""

    def setUp(self) -> None:
        """Write a white photo."""
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.photo = self.folder / 'photo.png'
        self.photo.write_bytes(encode_png(bytes([255]) * 4 * 48, (8, 6)))

    def test_what_it_is_made_of_is_told(self) -> None:
        """No output but the wall, and the moves of a cube."""
        code, out, err = self.run_cli(
            'mosaic', str(self.photo), '--width', '4',
            '--algorithm', '2', '3',
        )

        self.assertEqual((code, err), (0, ''))
        self.assertEqual(
            out, "Mosaic: 4 x 3 cubes, 1 different faces\nAlgorithm: x'\n",
        )

    def test_every_output_is_made(self) -> None:
        """The image and the window are handed their own options."""
        with mock.patch.multiple(
                Mosaic, render=mock.DEFAULT, view=mock.DEFAULT,
        ) as made:
            made['render'].return_value = b'PNG'
            path = self.folder / 'mosaic.png'
            code, out, err = self.run_cli(
                'mosaic', str(self.photo), '--width', '2',
                '--palette', 'default', '--render', str(path), '--view',
                '--speed', '2',
            )
            self.assertEqual(path.read_bytes(), b'PNG')

        self.assertEqual((code, err), (0, ''))
        self.assertIn(f'Rendered: { path }\n', out)
        self.assertEqual(
            made['render'].call_args.kwargs, {'palette': 'default'},
        )
        self.assertEqual(
            made['view'].call_args.kwargs,
            {'palette': 'default', 'speed': 2.0},
        )

    def test_an_option_nothing_reads_is_told(self) -> None:
        """A speed changes nothing when no window is open."""
        _code, _out, err = self.run_cli(
            'mosaic', str(self.photo), '--speed', '2', '--width', '2',
        )

        self.assertIn('--speed', err)

    def test_what_cannot_be_drawn_is_told(self) -> None:
        """No photo, no such cube, no Pillow: an error, and no trace."""
        self.assertEqual(
            self.run_cli('mosaic', str(self.folder / 'none.png'))[0], 1,
        )

        code, _out, err = self.run_cli(
            'mosaic', str(self.photo), '--width', '2',
            '--algorithm', '9', '0',
        )
        self.assertEqual(code, 1)
        self.assertIn('No cube at row 9', err)

        with mock.patch.dict('sys.modules', {'PIL': None}):
            code, _out, err = self.run_cli('mosaic', str(self.photo))

        self.assertEqual(code, 1)
        self.assertIn('Pillow', err)

        with mock.patch('PIL.Image.MAX_IMAGE_PIXELS', 10):
            code, _out, err = self.run_cli('mosaic', str(self.photo))

        self.assertEqual(code, 1)
        self.assertIn('Error: The photo has too many pixels', err)

        self.photo.write_bytes(b'P6 1 1 255 ' + bytes(3))
        code, _out, err = self.run_cli('mosaic', str(self.photo))

        self.assertEqual(code, 1)
        self.assertIn('Error: cannot identify image file', err)


class AnimateCommandTestCase(CliTestCase):
    """Tests for the animate subcommand."""

    def test_animate_writes_an_animation(self) -> None:
        """Animate plays the algorithm and says where it landed."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('sexy.gif')],
        ) as animated:
            code, out, _err = self.run_cli(
                'animate', "R U R' U'", '--out', 'sexy.gif',
            )

        self.assertEqual(code, 0)
        self.assertIn('Animated: sexy.gif', out)
        self.assertEqual(str(animated.call_args.args[1]), "R U R' U'")
        self.assertEqual(animated.call_args.args[2], 'sexy.gif')

    def test_animate_sums_up_a_series_of_frames(self) -> None:
        """Without Pillow, the frames are counted rather than listed."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[
                    Path('sexy-000.png'),
                    Path('sexy-001.png'),
                    Path('sexy-002.png'),
                ],
        ):
            _code, out, _err = self.run_cli(
                'animate', "R U R' U'", '--out', 'sexy.gif',
            )

        self.assertEqual(
            out,
            'Animated: 3 frames, sexy-000.png to sexy-002.png\n',
        )

    def test_animate_display_options_reach_the_backend(self) -> None:
        """Every display option given lands on the animation."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('sexy.gif')],
        ) as animated:
            code, _out, _err = self.run_cli(
                'animate', "R U R' U'", '--out', 'sexy.gif',
                '--mode', 'pll', '--orientation', 'DF',
                '--mask', '1' * 54, '--palette', 'neon',
                '--image-size', '128', '--rotation', 'y90', '--distance', '20',
            )

        self.assertEqual(code, 0)
        self.assertEqual(
            animated.call_args.kwargs,
            {
                'mode': 'pll',
                'mask': '1' * 54,
                'palette': 'neon',
                'image_size': 128,
                'rotation': 'y90',
                'distance': 20.0,
            },
        )

    def test_animate_setup_reaches_the_cube(self) -> None:
        """The setup is played before the algorithm is animated."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('sexy.gif')],
        ) as animated:
            self.run_cli(
                'animate', "R U R' U'", '--out', 'sexy.gif',
                '--setup', "F R U'",
            )

        cube = VCube()
        cube.rotate("F R U'")

        self.assertEqual(animated.call_args.args[0].state, cube.state)

    def test_animate_orientation_turns_the_cube_before_the_setup(self) -> None:
        """The cube is turned first, then the setup is played on it."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('sexy.gif')],
        ) as animated:
            self.run_cli(
                'animate', "R U R' U'", '--out', 'sexy.gif',
                '--setup', "F R U'", '--orientation', 'DF',
            )

        expected = VCube()
        expected.rotate('z2')
        expected.rotate("F R U'")

        self.assertEqual(animated.call_args.args[0].state, expected.state)

    def test_animate_invalid_orientation_fails(self) -> None:
        """Animate fails with an error message on an unknown orientation."""
        code, _out, err = self.run_cli(
            'animate', "R U R' U'", '--out', 'nope.gif',
            '--orientation', 'UU',
        )
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)

    def test_animate_size_builds_the_right_cube(self) -> None:
        """A cube of the size asked for is the one being animated."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('nxn.gif')],
        ) as animated:
            code, _out, _err = self.run_cli(
                'animate', "Rw U 3Rw' M2 x", '--out', 'nxn.gif', '--size', '5',
            )

        self.assertEqual(code, 0)
        self.assertEqual(animated.call_args.args[0].size, 5)

    def test_animate_invalid_moves_fails(self) -> None:
        """Animate fails with an error message on invalid input."""
        code, _out, err = self.run_cli(
            'animate', 'R T', '--out', 'nope.gif',
        )
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)

    def test_animate_invalid_size_fails(self) -> None:
        """Animate fails on a cube size no cube can have."""
        code, _out, err = self.run_cli(
            'animate', "R U R' U'", '--out', 'nope.gif', '--size', '0',
        )
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)


class TransformCommandTestCase(CliTestCase):
    """Tests for the transform subcommand."""

    def test_transform_invert(self) -> None:
        """Transform inverts the algorithm."""
        code, out, _err = self.run_cli('transform', "R U R' U'", 'invert')
        self.assertEqual(code, 0)
        self.assertEqual(out, "U R U' R'\n")

    def test_transform_chain(self) -> None:
        """Transform chains multiple transforms in order."""
        code, out, _err = self.run_cli(
            'transform', "R U U R'", 'compress', 'invert',
        )
        self.assertEqual(code, 0)
        self.assertEqual(out, "R U2 R'\n")

    def test_transform_unknown_name_fails(self) -> None:
        """Transform fails on an unknown transform name."""
        code, _out, err = self.run_cli('transform', 'R U', 'unknown')
        self.assertEqual(code, 1)
        self.assertIn('unknown transform(s): unknown', err)
        self.assertIn('invert', err)


class CompressCommandTestCase(CliTestCase):
    """Tests for the compress subcommand."""

    def test_compress_commutator(self) -> None:
        """Compress rewrites a commutator in bracket notation."""
        code, out, _err = self.run_cli('compress', "R U R' U'")
        self.assertEqual(code, 0)
        self.assertEqual(out, '[R, U]\n')

    def test_compress_conjugate(self) -> None:
        """Compress rewrites a conjugate wrapping a commutator."""
        code, out, _err = self.run_cli('compress', "F R U R' U' F'")
        self.assertEqual(code, 0)
        self.assertEqual(out, '[F: [R, U]]\n')

    def test_compress_invalid_moves_fails(self) -> None:
        """Compress fails with an error message on invalid input."""
        code, _out, err = self.run_cli('compress', 'R T')
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)


class CasesCommandTestCase(CliTestCase):
    """Tests for the cases subcommand."""

    def test_cases_lists_collections(self) -> None:
        """Cases without argument lists the collections."""
        code, out, _err = self.run_cli('cases')
        self.assertEqual(code, 0)
        self.assertIn('CFOP/OLL', out)
        self.assertIn('CFOP/PLL', out)

    def test_cases_lists_collection_cases(self) -> None:
        """Cases with a collection lists its cases and algorithms."""
        code, out, _err = self.run_cli('cases', 'OLL')
        self.assertEqual(code, 0)
        self.assertIn('OLL 27', out)

    def test_cases_invalid_collection_fails(self) -> None:
        """Cases fails on an invalid collection name."""
        code, _out, err = self.run_cli('cases', 'NOPE')
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)


class ColorTerminal(io.StringIO):
    """An output someone reads on a screen."""

    @staticmethod
    def isatty() -> bool:
        """
        Tell what reads the output.

        Returns:
            True, a terminal does.

        """
        return True


class ColoredAlgorithmsTestCase(CliTestCase):
    """Tests for the algorithms every subcommand writes."""

    COMMANDS = (
        ('parse', "R U R' U'"),
        ('transform', "R U R' U'", 'invert'),
        ('compress', "R' U2 R' F' R U R U' R' F R U R' U R"),
        ('cases', 'OLL'),
        ('case', 'OLL', '45'),
        ('families', 'OLL', '45'),
        ('families', 'F2L'),
        ('duel', "R U R' U'", "R U R' U'"),
        ('highlight', "U R U R' U' [F, M]"),
    )

    def run_in_terminal(self, *argv: str) -> str:
        """
        Run the CLI as if a terminal with colors read it.

        Returns:
            What it wrote.

        """
        with (
                mock.patch.dict('os.environ', {'COLORTERM': 'truecolor'}),
                mock.patch.object(io, 'StringIO', ColorTerminal),
        ):
            code, out, _err = self.run_cli(*argv)
        self.assertEqual(code, 0)
        return out

    def test_triggers_are_colored_in_a_terminal(self) -> None:
        """Every subcommand colors them, and changes nothing else."""
        inks = set(TRIGGER_INKS.values())
        for argv in self.COMMANDS:
            with self.subTest(argv=argv):
                out = self.run_in_terminal(*argv)
                _code, piped, _err = self.run_cli(*argv)
                self.assertTrue(any(ink in out for ink in inks))
                self.assertFalse(any(ink in piped for ink in inks))

                text = ANSI_CODES.sub('', out).partition('\nTriggers:\n')[0]
                self.assertEqual(text, ANSI_CODES.sub('', piped))

    def test_legend(self) -> None:
        """The subcommands writing several algorithms name the triggers."""
        for argv in self.COMMANDS[3:7]:
            with self.subTest(argv=argv):
                out = ANSI_CODES.sub('', self.run_in_terminal(*argv))
                legend = out.partition('\nTriggers:\n')[2]
                self.assertRegex(legend, r"(?m)^  Sexy Move +R U R' U'$")

    def test_no_legend_without_a_trigger(self) -> None:
        """Nothing is named when no trigger was written."""
        case = Case('CFOP', 'PLL', {
            'name': 'X', 'code': 'X', 'main': 'R2 U2 D2',
            'algorithms': ['R2 U2 D2'],
        })
        with mock.patch('cubing_algs.cli.get_case', return_value=case):
            self.assertNotIn(
                'Triggers', self.run_in_terminal('case', 'PLL', 'X'),
            )

    def test_a_drawing_has_no_auf(self) -> None:
        """The algorithm of an identicon is not to be aligned."""
        algorithm = parse_moves('U R U')
        with (
                mock.patch.dict('os.environ', {'COLORTERM': 'truecolor'}),
                mock.patch('sys.stdout', ColorTerminal()),
        ):
            self.assertEqual(colored(algorithm, aufs=False), 'U R U')
            self.assertNotEqual(colored(algorithm), 'U R U')


class HighlightCommandTestCase(CliTestCase):
    """Tests for the highlight subcommand."""

    def test_highlight(self) -> None:
        """In a pipe, the legend still names the roles."""
        code, out, _err = self.run_cli('highlight', "U F R U R' U' F' y")
        self.assertEqual(code, 0)
        self.assertEqual(
            out,
            "Algorithm: U F R U R' U' F' y\n"
            "Structure: [U: F [R: U]] F' y\n"
            '\n'
            'Open slots:\n'
            "         U F R U R' U' F' y\n"
            '  FR       ■ ■ ■ ■  ■\n'
            '  FL       ■ ■ ■ ■  ■\n'
            '  BR         ■ ■\n'
            '  cross    ■ ■ ■ ■  ■\n'
            '\n'
            'Legend:\n'
            '  Pre-AUF     U\n'
            "  Sexy Move   R U R' U'\n"
            '  Rotation y  y\n',
        )

    def test_nothing_to_name(self) -> None:
        """Without any role, there is no legend."""
        _code, out, _err = self.run_cli('highlight', "M' D")
        self.assertIn('Legend:', out)
        _code, out, _err = self.run_cli('highlight', 'U2', '--by=effect')
        self.assertEqual(out, 'Algorithm: U2\nStructure: U2\n')

    def test_lenses(self) -> None:
        """The legend is the one of the lens."""
        for lens, line in (
                ('role', "  Slot Extract  R U R'"),
                ('effect', "  3 places open  R U R'"),
                ('hands', "  Right hand  R U R'"),
                ('structure', "  Setup undone  R'"),
        ):
            with self.subTest(lens=lens):
                _code, out, _err = self.run_cli(
                    'highlight', "R U R'", f'--by={ lens }',
                )
                self.assertEqual(out.splitlines()[-1], line)

    def test_lens_of_a_bigger_cube(self) -> None:
        """The slots are those of a 3x3x3, the other lenses work."""
        code, _out, err = self.run_cli('highlight', '3Rw U', '--by=effect')
        self.assertEqual(code, 1)
        self.assertIn('3x3x3', err)
        code, _out, _err = self.run_cli('highlight', '3Rw U', '--by=hands')
        self.assertEqual(code, 0)

    def test_invalid_moves(self) -> None:
        """What is no move is refused."""
        code, _out, err = self.run_cli('highlight', 'R T')
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)


class FamiliesCommandTestCase(CliTestCase):
    """Tests for the families subcommand."""

    def test_families_of_a_case(self) -> None:
        """Each family is next to its cube, its algorithms sorted."""
        code, out, _err = self.run_cli('families', 'OLL', '45')
        lines = ANSI_CODES.sub('', out).splitlines()

        self.assertEqual(code, 0)
        self.assertIn('algorithms=6 families=3', lines[0])
        self.assertEqual(
            [line.split()[-1] for line in lines if 'Family' in line],
            ['1', '2', '3'],
        )
        columns = {line.index('0.') for line in lines if '0.' in line}
        self.assertEqual(len(columns), 1)
        self.assertEqual(sum(' * ' in line for line in lines), 1)

    def test_families_tells_the_angle(self) -> None:
        """The moves to play first are written before the algorithm."""
        _code, out, _err = self.run_cli('families', 'OLL', '27')
        self.assertIn("(U') R U R' U R U2 R'", out)

    def test_families_held_another_way(self) -> None:
        """The cube is held the way it is asked for."""
        _code, out, _err = self.run_cli(
            'families', 'PLL', 'H', '--orientation', 'DF',
        )
        self.assertIn('D  D  D', ANSI_CODES.sub('', out))

        code, _out, err = self.run_cli(
            'families', 'PLL', 'H', '--orientation', 'XX',
        )
        self.assertEqual(code, 1)
        self.assertIn('Invalid orientation', err)

    def test_families_of_a_collection(self) -> None:
        """Without a case, the collection is counted."""
        code, out, _err = self.run_cli('families', 'AF2L')
        self.assertEqual(code, 0)
        self.assertIn('Cases:       54\n', out)
        self.assertIn('Not solving: 0\n', out)
        self.assertIn('Same family: AF2L 02, AF2L 05a\n', out)

    def test_families_names_the_strays(self) -> None:
        """An algorithm of another case is told apart."""
        case = Case('CFOP', 'OLL', {
            'name': 'OLL X', 'code': 'X', 'main': "R U2 R' U' R U' R'",
            'algorithms': ["R U2 R' U' R U' R'", "F R U R' U' F'"],
        })
        with mock.patch('cubing_algs.cli.get_case', return_value=case):
            _code, out, _err = self.run_cli('families', 'OLL', 'X')
        self.assertIn("Not solving the case:\n  F R U R' U' F'\n", out)

    def test_families_of_another_step_fails(self) -> None:
        """A step leaving more pieces free is refused."""
        for name in ('CMLL', 'Ortega/OLL'):
            with self.subTest(name=name):
                code, _out, err = self.run_cli('families', name)
                self.assertEqual(code, 1)
                self.assertIn('cannot be sorted', err)


class CaseCommandTestCase(CliTestCase):
    """Tests for the case subcommand."""

    def test_case_shows_details(self) -> None:
        """Case shows the details of a single case."""
        code, out, _err = self.run_cli('case', 'OLL', '27')
        self.assertEqual(code, 0)
        self.assertIn('OLL 27', out)
        self.assertIn('Probability:', out)
        self.assertIn('Algorithms:', out)
        self.assertIn("R U R' U R U2 R'", out)

    def test_case_shows_the_main_algorithm(self) -> None:
        """Case shows the main algorithm, the one the drawn case expects."""
        case = get_case('OLL', '27')

        code, out, _err = self.run_cli('case', 'OLL', '27')

        self.assertEqual(code, 0)
        self.assertIn(f'Main:        { case.main_algorithm }', out)

    def test_case_invalid_name_fails(self) -> None:
        """Case fails on an invalid case name."""
        code, _out, err = self.run_cli('case', 'OLL', 'NOPE')
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)

    def test_case_render_draws_the_case_itself(self) -> None:
        """The cube drawn is the one the main algorithm solves."""
        with mock.patch.object(
                VCube, 'render', autospec=True, return_value=b'PNG',
        ) as rendered, TemporaryDirectory() as directory:
            path = Path(directory) / 'oll27.png'
            code, out, _err = self.run_cli(
                'case', 'OLL', '27', '--render', str(path),
                '--image-size', '128',
            )

        self.assertEqual(code, 0)
        self.assertIn(f'Rendered: { path }', out)
        self.assertFalse(rendered.call_args.args[0].is_solved)
        self.assertEqual(rendered.call_args.kwargs['mode'], 'oll')
        self.assertEqual(rendered.call_args.kwargs['image_size'], 128)

    def test_case_render_sets_the_cube_up_to_the_case(self) -> None:
        """The main algorithm played from there solves the cube."""
        with mock.patch.object(
                VCube, 'render', autospec=True, return_value=b'PNG',
        ) as rendered, TemporaryDirectory() as directory:
            self.run_cli(
                'case', 'OLL', '27',
                '--render', str(Path(directory) / 'oll27.png'),
            )

        cube = rendered.call_args.args[0]
        self.assertFalse(cube.is_solved)

        cube.rotate(MAIN_OLL_27)
        self.assertTrue(cube.is_solved)

    def test_case_is_drawn_on_a_cube_of_its_size(self) -> None:
        """An Ortega case is a 2x2x2, a CFOP or Roux one a 3x3x3."""
        for collection, name, size in (
                ('ORTEGA/OLL', '03', 2),
                ('ORTEGA/PBL', '01', 2),
                ('CFOP/OLL', '27', 3),
                ('ROUX/CMLL', 'CMLL H Columns', 3),
        ):
            with (
                    self.subTest(collection=collection, name=name),
                    mock.patch.object(VCube, 'view', autospec=True) as viewed,
            ):
                code, _out, err = self.run_cli(
                    'case', collection, name, '--view',
                )

                self.assertEqual(code, 0, err)

                cube = viewed.call_args.args[0]
                self.assertEqual(cube.size, size)
                self.assertFalse(cube.is_solved)

                cube.rotate(get_case(collection, name).main_algorithm)
                self.assertTrue(cube.is_solved)

    def test_case_pbl_is_drawn_without_a_mask(self) -> None:
        """A step with no mode of its own hides nothing, and never fails."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            code, _out, _err = self.run_cli(
                'case', 'ORTEGA/PBL', '01', '--view',
            )

        self.assertEqual(code, 0)

        cube = viewed.call_args.args[0]
        mode = viewed.call_args.kwargs['mode']

        self.assertNotIn('mask', viewed.call_args.kwargs)
        self.assertEqual(
            build_scene(cube, mode=mode),
            build_scene(cube),
        )

    def test_case_animate_plays_the_solution(self) -> None:
        """Animating a case plays its main algorithm from the case."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('oll27.gif')],
        ) as animated:
            code, out, _err = self.run_cli(
                'case', 'OLL', '27', '--animate', 'oll27.gif',
            )

        self.assertEqual(code, 0)
        self.assertIn('Animated: oll27.gif', out)
        self.assertEqual(str(animated.call_args.args[1]), MAIN_OLL_27)
        self.assertEqual(animated.call_args.args[2], 'oll27.gif')
        self.assertEqual(animated.call_args.kwargs['mode'], 'oll')

    def test_case_view_opens_a_window(self) -> None:
        """Viewing a case hands the case cube over to the viewer."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            code, _out, _err = self.run_cli('case', 'PLL', 'Ua', '--view')

        self.assertEqual(code, 0)
        self.assertEqual(viewed.call_args.kwargs['mode'], 'pll')

    def test_case_palette_reaches_the_backend(self) -> None:
        """A case is drawn with the palette asked for on its own step."""
        with mock.patch.object(
                VCube, 'render', autospec=True, return_value=b'PNG',
        ) as rendered, TemporaryDirectory() as directory:
            code, _out, _err = self.run_cli(
                'case', 'OLL', '27', '--palette', 'pastel',
                '--render', str(Path(directory) / 'oll27.png'),
            )

        self.assertEqual(code, 0)
        self.assertEqual(rendered.call_args.kwargs['palette'], 'pastel')
        self.assertEqual(rendered.call_args.kwargs['mode'], 'oll')

    def test_case_palette_defaults_to_none(self) -> None:
        """Without the option, no palette of its own is forced."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            self.run_cli('case', 'OLL', '27', '--view')

        self.assertNotIn('palette', viewed.call_args.kwargs)

    def test_case_orientation_sets_the_case_up_from_there(self) -> None:
        """The cube is turned first, then set up to the case on it."""
        with mock.patch.object(
                VCube, 'render', autospec=True, return_value=b'PNG',
        ) as rendered, TemporaryDirectory() as directory:
            code, _out, _err = self.run_cli(
                'case', 'OLL', '27', '--orientation', 'DF',
                '--render', str(Path(directory) / 'oll27.png'),
            )

        expected = VCube()
        expected.rotate('z2')
        expected.rotate(parse_moves(MAIN_OLL_27).transform(invert_moves))

        self.assertEqual(code, 0)
        self.assertEqual(rendered.call_args.args[0].state, expected.state)
        self.assertNotIn('orientation', rendered.call_args.kwargs)

    def test_case_orientation_still_solves_the_case(self) -> None:
        """The main algorithm played from there solves the turned cube."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('oll27.gif')],
        ) as animated:
            self.run_cli(
                'case', 'OLL', '27', '--orientation', 'RF',
                '--animate', 'oll27.gif',
            )

        cube = animated.call_args.args[0]
        self.assertFalse(cube.is_solved)

        cube.rotate(MAIN_OLL_27)
        self.assertTrue(cube.is_solved)

    def test_case_invalid_orientation_fails(self) -> None:
        """Case fails with an error message on an unknown orientation."""
        with TemporaryDirectory() as directory:
            code, _out, err = self.run_cli(
                'case', 'OLL', '27', '--orientation', 'UU',
                '--render', str(Path(directory) / 'oll27.png'),
            )

        self.assertEqual(code, 1)
        self.assertIn('Error:', err)

    def test_case_mode_asked_for_wins_over_its_step(self) -> None:
        """A mode and a mask of its own replace the ones of the step."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            self.run_cli(
                'case', 'OLL', '27', '--view',
                '--mode', 'f2l', '--mask', '1' * 54,
            )

        self.assertEqual(
            viewed.call_args.kwargs, {'mode': 'f2l', 'mask': '1' * 54},
        )

    def test_case_without_gpu_options_draws_nothing(self) -> None:
        """The details alone never reach the GPU backend."""
        with (
                mock.patch.object(VCube, 'render', autospec=True) as rendered,
                mock.patch.object(VCube, 'view', autospec=True) as viewed,
                mock.patch.object(VCube, 'animate', autospec=True) as animated,
        ):
            self.run_cli('case', 'OLL', '27')

        rendered.assert_not_called()
        viewed.assert_not_called()
        animated.assert_not_called()


class RenderingOptionsTestCase(CliTestCase):
    """Tests for the 3D rendering options every drawing command shares."""

    def test_window_options_reach_the_viewer(self) -> None:
        """What belongs to the window and to the moves is handed over."""
        with mock.patch.object(VCube, 'view', autospec=True) as viewed:
            _code, _out, err = self.run_cli(
                'apply', 'R', '--view', '--window-size', '800x600',
                '--show-axes', '--move-duration', '0.5',
            )

        self.assertEqual(err, '')
        self.assertEqual(
            viewed.call_args.kwargs,
            {
                'window_size': (800, 600),
                'show_axes': True,
                'move_duration': 0.5,
            },
        )

    def test_playback_options_reach_the_animation(self) -> None:
        """The pace of an animation is handed over."""
        with mock.patch.object(
                VCube, 'animate', autospec=True,
                return_value=[Path('r.gif')],
        ) as animated:
            self.run_cli(
                'animate', 'R', '--out', 'r.gif', '--frame-rate', '50',
                '--loop', '2', '--hold-start', '0', '--hold-end', '3',
            )

        self.assertEqual(
            animated.call_args.kwargs,
            {
                'frame_rate': 50.0,
                'loop': 2,
                'hold_start': 0.0,
                'hold_end': 3.0,
            },
        )

    def test_a_value_out_of_range_is_an_error_message(self) -> None:
        """A pace no file can hold prints an error, not a traceback."""
        code, _out, err = self.run_cli(
            'animate', 'R', '--out', 'nope.gif', '--loop', '-1',
        )

        self.assertEqual(code, 1)
        self.assertIn('Error:', err)
        self.assertFalse(Path('nope.gif').exists())

    def test_an_option_nothing_reads_is_said(self) -> None:
        """An option of another output is warned about, and changes nothing."""
        code, out, err = self.run_cli(
            'apply', 'R', '--mode', 'oll', '--distance', '3',
            '--show-axes',
        )
        _code, plain, _err = self.run_cli('apply', 'R', '--mode', 'oll')

        self.assertEqual(code, 0)
        self.assertEqual(out, plain)
        self.assertEqual(
            err, 'Warning: without effect here: --distance, --show-axes\n',
        )

    def test_a_case_says_what_it_does_not_read(self) -> None:
        """A case drawn nowhere reads no rendering option at all."""
        _code, _out, err = self.run_cli(
            'case', 'OLL', '27', '--palette', 'neon',
        )

        self.assertEqual(err, 'Warning: without effect here: --palette\n')


class InfoCommandTestCase(CliTestCase):
    """Tests for the info subcommand."""

    def test_info_outputs_full_analysis(self) -> None:
        """Info outputs the complete to_dict payload as JSON."""
        code, out, _err = self.run_cli('info', "R U R' U'")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data['moves'], "R U R' U'")
        for section in (
                'metrics', 'ergonomics', 'structure', 'memory', 'impacts',
        ):
            self.assertIn(section, data)

    def test_info_section_keeps_overview_and_requested(self) -> None:
        """Info with a section drops other analysis blocks."""
        code, out, _err = self.run_cli(
            'info', "R U R' U'", '--section', 'metrics',
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn('moves', data)
        self.assertIn('metrics', data)
        self.assertNotIn('ergonomics', data)
        self.assertNotIn('impacts', data)

    def test_info_multiple_sections(self) -> None:
        """Info accepts a comma-separated list of sections."""
        code, out, _err = self.run_cli(
            'info', "R U R' U'", '--section', 'metrics,memory',
        )
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn('metrics', data)
        self.assertIn('memory', data)
        self.assertNotIn('structure', data)

    def test_info_size_reaches_impacts(self) -> None:
        """Info forwards the cube size to the impacts computation."""
        code, out, _err = self.run_cli('info', 'Rw U', '--size', '4')
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn('impacts', data)

    def test_info_unknown_section_fails(self) -> None:
        """Info fails on an unknown section name."""
        code, _out, err = self.run_cli('info', "R U R' U'", '--section', 'foo')
        self.assertEqual(code, 1)
        self.assertIn('unknown section(s): foo', err)

    def test_info_invalid_moves_fails(self) -> None:
        """Info fails with an error message on invalid input."""
        code, _out, err = self.run_cli('info', 'R T')
        self.assertEqual(code, 1)
        self.assertIn('Error:', err)


# What a 3D object holds when it plays something, in either format.
PLAYING = (b'"animations"', b'autoPlay')


class TerminalAndModelTestCase(CliTestCase):
    """Tests for the outputs which are no picture file."""

    def setUp(self) -> None:
        """Put mocks in place of what draws."""
        self.show = self.enterContext(
            mock.patch('cubing_algs.display.gl.show'),
        )
        self.play = self.enterContext(
            mock.patch('cubing_algs.display.gl.play'),
        )
        self.directory = Path(self.enterContext(TemporaryDirectory()))

    def test_apply_shows_the_cube(self) -> None:
        """Test that the 3D cube takes the place of the flat one."""
        code, out, err = self.run_cli(
            'apply', 'R', '--terminal', '--material', 'metal',
        )
        expected = VCube()
        expected.rotate('R')

        self.assertEqual((code, out, err), (0, '', ''))
        shown, presentation, size = self.show.call_args.args
        self.assertEqual(shown.state, expected.state)
        self.assertEqual(presentation.material.name, 'metal')
        self.assertEqual(size, 0)

    def test_animate_plays_the_algorithm(self) -> None:
        """Test that what is played starts where --setup says."""
        code, out, err = self.run_cli(
            'animate', 'R U', '--terminal', '--setup', 'F', '--loop', '3',
            '--image-size', '40', '--lossless',
        )

        self.assertEqual((code, out), (0, ''))
        self.assertIn('--lossless', err)
        cube, moves, _, playback = self.play.call_args.args
        self.assertEqual(cube.history, ['F'])
        self.assertEqual(str(moves), 'R U')
        self.assertEqual(playback.loop, 3)
        self.assertEqual(self.play.call_args.kwargs, {'size': 40})

    def test_animate_needs_an_output(self) -> None:
        """Test that nothing to write is said, rather than done."""
        code, _out, err = self.run_cli('animate', 'R')

        self.assertEqual(code, 2)
        self.assertIn('--terminal', err)

    def test_being_stopped_is_no_error(self) -> None:
        """Test that Ctrl-C leaves without a trace of the library."""
        self.play.side_effect = KeyboardInterrupt

        code, out, err = self.run_cli('animate', 'R', '--terminal')

        self.assertEqual((code, out, err), (130, '', ''))

    def test_every_command_writes_its_object(self) -> None:
        """Test which ones play, and what they say."""
        for command, plays in (
                (('apply', 'R'), False), (('animate', 'R'), True),
                (('case', 'OLL', '27'), True),
                (('identicon', 'text'), False),
                (('identicon', 'text', '--orientation', 'DF'), False),
        ):
            for name in ('cube.glb', 'cube.usdz'):
                with self.subTest(command=command, name=name):
                    path = self.directory / name
                    code, out, err = self.run_cli(
                        *command, '--model', str(path),
                        '--material', 'metal',
                    )

                    self.assertEqual((code, err), (0, ''))
                    self.assertIn(f'Model: { path }', out)
                    data = path.read_bytes()
                    self.assertEqual(
                        any(word in data for word in PLAYING), plays,
                    )

    def test_a_still_object_warns_of_a_pace(self) -> None:
        """Test that an option nothing reads is told."""
        path = self.directory / 'cube.glb'
        code, _out, err = self.run_cli(
            'apply', 'R', '--model', str(path), '--speed', '2',
            '--scenery', 'day',
        )

        self.assertEqual(code, 0)
        self.assertIn('--speed', err)
        self.assertIn('--scenery', err)

    def test_an_unknown_extension_is_an_error_message(self) -> None:
        """Test that the formats there are get listed."""
        code, _out, err = self.run_cli(
            'animate', 'R', '--model', str(self.directory / 'cube.obj'),
        )

        self.assertEqual(code, 1)
        self.assertIn('.usdz', err)

    def test_case_and_identicon_are_shown(self) -> None:
        """Test the commands drawing a cube of their own."""
        for command in (
                ('case', 'OLL', '27'), ('identicon', 'text'),
                ('identicon', 'text', '--orientation', 'DF'),
        ):
            with self.subTest(command=command):
                self.show.reset_mock()
                code, _out, err = self.run_cli(*command, '--terminal')

                self.assertEqual((code, err), (0, ''))
                self.show.assert_called_once()

    def test_a_duel_plays(self) -> None:
        """Test that two algorithms play at once."""
        with mock.patch(
                'cubing_algs.display.gl.duel_terminal.play_duel',
        ) as played:
            code, _out, err = self.run_cli(
                'duel', 'R L', 'L R', '--terminal', '--speed', '2',
            )

        self.assertEqual((code, err), (0, ''))
        self.assertEqual(played.call_args.args[1], {'speed': 2.0})

    def test_a_mosaic_is_shown(self) -> None:
        """Test that a wall goes to the terminal as well."""
        photo = self.directory / 'photo.png'
        photo.write_bytes(encode_png(bytes((200, 30, 30, 255)) * 9, (3, 3)))

        with mock.patch.object(Mosaic, 'show_3d') as shown:
            code, _out, err = self.run_cli(
                'mosaic', str(photo), '--width', '1', '--terminal',
                '--material', 'metal',
            )

        self.assertEqual((code, err), (0, ''))
        shown.assert_called_once_with(material='metal')

    def test_a_tune_too_long_is_an_error_line(self) -> None:
        """Test that a sound past the limit is refused plainly."""
        path = self.directory / 'long.wav'

        with mock.patch('cubing_algs.display.gl.sound.SOUND_LIMIT', 1):
            code, out, err = self.run_cli(
                'wav', 'R@0 U@3000', '--out', str(path),
            )

        self.assertEqual((code, out), (1, ''))
        self.assertTrue(err.startswith('Error: A sound lasts'), err)
        self.assertFalse(path.exists())

    def test_wav_writes_a_tune(self) -> None:
        """Test the sound and its options."""
        path = self.directory / 'sexy.wav'
        code, out, _err = self.run_cli(
            'wav', "R U R' U'", '--out', str(path), '--voice', 'glass',
            '--speed', '2',
        )

        self.assertEqual((code, out), (0, f'Sound: { path }\n'))
        self.assertEqual(path.read_bytes(), parse_moves(
            "R U R' U'",
        ).to_wav(
            self.directory / 'other.wav', voice='glass', speed=2.0,
        ).read_bytes())

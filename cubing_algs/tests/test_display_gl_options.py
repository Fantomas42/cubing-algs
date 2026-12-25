"""
Tests for every option working in every output.

The first half draws the matrix of ``rendering_matrix``, and needs an
OpenGL context. The second one declares an option no version of the
library has, and follows it to the backend through each public door: it
runs everywhere, the backend being mocked away.
"""
import unittest
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast
from unittest import mock

from cubing_algs.cli import main
from cubing_algs.display.gl.constants import CLASSIC_LOOK
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.context import GLContextError
from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.seal import identicon
from cubing_algs.display.gl.viewer import VIEWER_FIELDS
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.gl.web import WebPage
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import Material
from cubing_algs.display.options import ModelOptions
from cubing_algs.display.options import MotionOptions
from cubing_algs.display.options import Option
from cubing_algs.display.options import PageOptions
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import PlayOptions
from cubing_algs.display.options import SoundOptions
from cubing_algs.display.options import StillModelOptions
from cubing_algs.display.options import StripOptions
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import option_names
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.rendering_matrix import OUTPUTS
from cubing_algs.tests.rendering_matrix import Options
from cubing_algs.tests.rendering_matrix import axes_of
from cubing_algs.tests.rendering_matrix import pairwise
from cubing_algs.vcube import VCube

SEXY = "R U R' U'"

# How many tests share the combinations of an output.
PARTS = 8

# The sizes the plan of the library is heading for, and then some.
WIDE = {
    'material': [f'material-{ index }' for index in range(12)],
    'shape': ['a', 'b', 'c', 'd', 'e'],
    'scenery': ['a', 'b', 'c', 'd', 'e', 'f'],
    'drawing': ['a', 'b', 'c', 'd', 'e'],
    'quality': ['a', 'b'],
    'camera': ['a'],
}


def probe_gpu() -> bool:
    """
    Tell whether this machine can create an OpenGL context.

    Returns:
        True when the GPU tests can run.

    """
    try:
        context = create_standalone_context()
    except GLContextError:  # pragma: no cover
        return False

    context.release()

    return True


requires_gpu = unittest.skipUnless(
    probe_gpu(),
    'no OpenGL context available on this machine',
)


class TestPairwise(unittest.TestCase):
    """Tests for the combinations the matrix is made of."""

    def test_every_pair_is_met(self) -> None:
        """Test that any two values of two axes appear together."""
        picked = pairwise(WIDE)

        for first, second in combinations(WIDE, 2):
            self.assertEqual(
                {(chosen[first], chosen[second]) for chosen in picked},
                set(product(WIDE[first], WIDE[second])),
            )

    def test_few_combinations_are_needed(self) -> None:
        """Test that the matrix stays near the least there can be."""
        picked = pairwise(WIDE)

        # Two axes of 12 and 6 values take 72 on their own, out of 3600
        self.assertLess(len(picked), 90)
        self.assertEqual(picked, pairwise(WIDE))

    def test_less_than_two_axes(self) -> None:
        """Test that with no pair to meet every value is still tried."""
        self.assertEqual(pairwise({}), [{}])
        self.assertEqual(
            pairwise({'shape': ['a', 'b']}), [{'shape': 'a'}, {'shape': 'b'}],
        )

    def test_a_relayed_output_meets_every_value(self) -> None:
        """Test that no value is left out where the pairs are."""
        for output in OUTPUTS:
            picked = output.combinations()

            for name, values in axes_of(output.kind).items():
                with self.subTest(output=output.name, option=name):
                    self.assertEqual(
                        {chosen[name] for chosen in picked}, set(values),
                    )

    def test_a_registered_value_is_an_axis_value(self) -> None:
        """Test that a value added to a registry joins the matrix."""
        with mock.patch.dict(MATERIALS, {'gold': Material('gold')}):
            for output in OUTPUTS:
                with self.subTest(output=output.name):
                    # A sound is made of nothing
                    self.assertEqual(
                        'gold' in axes_of(output.kind).get('material', []),
                        output.kind is not SoundOptions,
                    )


@requires_gpu
class TestMatrix(unittest.TestCase):
    """Tests drawing every output with every pair of options."""

    @classmethod
    def setUpClass(cls) -> None:
        """Draw a whole share of the combinations on a single context."""
        cls.enterClassContext(shared_context())

    def check_every_pair(self, number: int, part: int) -> None:
        """
        Draw a share of the combinations of an output.

        One test each, for the workers of a parallel run to share them:
        together they were a third of the time the whole suite takes.

        Args:
            number: The place of the output in ``OUTPUTS``.
            part: Which share of its combinations, out of ``PARTS``.

        """
        output = OUTPUTS[number]

        for options in output.combinations()[part::PARTS]:
            with (
                    self.subTest(output=output.name, options=options),
                    TemporaryDirectory() as directory,
            ):
                self.assertTrue(output.draw(dict(options), Path(directory)))


@requires_gpu
class TestDefaults(unittest.TestCase):
    """Tests of the outputs left to create what they draw with."""

    def test_the_default_values_change_nothing(self) -> None:
        """Test that the defaults named are the defaults left out."""
        for output in OUTPUTS:
            if output.chosen:
                continue

            defaults = {
                name: values[0]
                for name, values in axes_of(output.kind).items()
            }

            with (
                    self.subTest(output=output.name),
                    TemporaryDirectory() as plain,
                    TemporaryDirectory() as named,
            ):
                self.assertEqual(
                    output.draw({}, Path(plain)),
                    output.draw(defaults, Path(named)),
                )


def every_pair(number: int, part: int) -> Callable[[TestMatrix], None]:
    """
    Write the test of a share of the combinations of an output.

    Args:
        number: The place of the output in ``OUTPUTS``.
        part: Which share of its combinations.

    Returns:
        The test, a method of ``TestMatrix``.

    """
    def test(case: TestMatrix) -> None:
        """Test that no combination of two values breaks an output."""
        case.check_every_pair(number, part)

    return test


# Written from the outputs, so that a new one is tried by being listed
for index, listed in enumerate(OUTPUTS):
    for share in range(PARTS):
        setattr(
            TestMatrix,
            f'test_{ listed.name.replace(" ", "_") }_takes_pairs_{ share }',
            every_pair(index, share),
        )


@dataclass(frozen=True, slots=True)
class SparklingPresentation(Presentation):
    """A picture with the field of an option that does not exist."""

    sparkle: str = 'none'


@dataclass(slots=True)
class SparklingViewer(Viewer):
    """A viewer with the field of an option that does not exist."""

    sparkle: str = 'none'


SPARKLES = {'none': 'none', 'gold': 'gold'}

TARGET = 'cubing_algs.display.gl'


def open_doors(options: Options) -> dict[str, Callable[[], object]]:
    """
    List every public way into the 3D rendering.

    Args:
        options: The options to go through them with, by name.

    Returns:
        A call for each, by name.

    """
    cube = VCube()
    algo = parse_moves(SEXY)
    seal = identicon(SEXY)
    flags = [
        part
        for name, value in options.items()
        for part in (f'--{ name }', str(value))
    ]

    return {
        'VCube.render': lambda: cube.render(**options),
        'VCube.view': lambda: cube.view(**options),
        'VCube.animate': lambda: cube.animate(SEXY, 'x.gif', **options),
        'VCube.strip': lambda: cube.strip(SEXY, **options),
        'Identicon.render': lambda: seal.render(**options),
        'Identicon.view': lambda: seal.view(**options),
        'Identicon.animate': lambda: seal.animate('x.gif', **options),
        'VCube.show_3d': lambda: cube.show_3d(**options),
        'VCube.play_3d': lambda: cube.play_3d(SEXY, **options),
        'VCube.to_model': lambda: cube.to_model('x.glb', **options),
        'Identicon.show_3d': lambda: seal.show_3d(**options),
        'Identicon.play_3d': lambda: seal.play_3d(**options),
        'Identicon.to_model': lambda: seal.to_model('x.glb', **options),
        'Algorithm.show_3d': lambda: algo.show_3d(**options),
        'Algorithm.play_3d': lambda: algo.play_3d(**options),
        'Algorithm.to_model': lambda: algo.to_model('x.glb', **options),
        'VCube.to_html': lambda: cube.to_html(**options),
        'Identicon.to_html': lambda: seal.to_html(**options),
        'Algorithm.to_html': lambda: algo.to_html(**options),
        'apply --html': lambda: main(
            ['apply', SEXY, '--html', 'x.html', *flags],
        ),
        'animate --html': lambda: main(
            ['animate', SEXY, '--html', 'x.html', *flags],
        ),
        'case --html': lambda: main(
            ['case', 'OLL', '27', '--html', 'x.html', *flags],
        ),
        'identicon --html': lambda: main(
            ['identicon', SEXY, '--html', 'x.html', *flags],
        ),
        'Algorithm.strip': lambda: algo.strip(**options),
        'Algorithm.render': lambda: algo.render(**options),
        'Algorithm.view': lambda: algo.view(**options),
        'Algorithm.animate': lambda: algo.animate('x.gif', **options),
        'apply --view': lambda: main(['apply', SEXY, '--view', *flags]),
        'animate --out': lambda: main(
            ['animate', SEXY, '--out', 'x.gif', *flags],
        ),
        'apply --terminal': lambda: main(
            ['apply', SEXY, '--terminal', *flags],
        ),
        'apply --model': lambda: main(
            ['apply', SEXY, '--model', 'x.glb', *flags],
        ),
        'animate --terminal': lambda: main(
            ['animate', SEXY, '--terminal', *flags],
        ),
        'animate --model': lambda: main(
            ['animate', SEXY, '--model', 'x.glb', *flags],
        ),
        'case --terminal': lambda: main(
            ['case', 'OLL', '27', '--terminal', *flags],
        ),
        'case --model': lambda: main(
            ['case', 'OLL', '27', '--model', 'x.glb', *flags],
        ),
        'identicon --model': lambda: main(
            ['identicon', SEXY, '--model', 'x.glb', *flags],
        ),
        'case --view': lambda: main(['case', 'OLL', '27', '--view', *flags]),
        'case --animate': lambda: main(
            ['case', 'OLL', '27', '--animate', 'x.gif', *flags],
        ),
    }


class TestNewOption(unittest.TestCase):
    """
    Tests for an option being declared once and working everywhere.

    What a new option takes is what ``declare()`` does and no more: a
    key in a ``TypedDict``, an entry in ``OPTIONS``, a field to land in.
    No output and no subcommand is touched.
    """

    def setUp(self) -> None:
        """Put mocks in place of what draws."""
        self.render = self.enterContext(
            mock.patch(f'{ TARGET }.render', return_value=b'PNG'),
        )
        # A strip is given its picture where an image is
        self.enterContext(mock.patch(f'{ TARGET }.strip', self.render))
        self.animate = self.enterContext(
            mock.patch(f'{ TARGET }.animate', return_value=[Path('x.gif')]),
        )
        self.run_viewer = self.enterContext(
            mock.patch.object(Viewer, 'run', autospec=True),
        )
        self.others = [
            self.enterContext(mock.patch(f'{ TARGET }.{ name }'))
            for name in ('show', 'play', 'write_model')
        ]
        # A page is written here: what it is told of its picture is enough
        self.others.append(self.enterContext(
            mock.patch(f'{ TARGET }.web.running', return_value={}),
        ))
        self.enterContext(mock.patch.object(WebPage, 'written'))
        self.enterContext(mock.patch('sys.stdout'))
        self.stderr = self.enterContext(mock.patch('sys.stderr'))

    def declare(self) -> None:
        """Declare the ``sparkle`` option, for the time of a test."""
        self.enterContext(mock.patch.dict(OPTIONS, {
            'sparkle': Option('How much it shines', SPARKLES),
        }))

        # The key is inherited by the dictionaries extending the one it
        # is written in, which happened when the module was loaded
        for kind in (
                PictureOptions, StripOptions, MotionOptions, PlayOptions,
                AnimationOptions, WindowOptions, StillModelOptions,
                ModelOptions, PageOptions,
        ):
            self.enterContext(
                mock.patch.dict(kind.__annotations__, {'sparkle': str}),
            )

        self.enterContext(
            mock.patch(f'{ TARGET }.Presentation', SparklingPresentation),
        )
        self.enterContext(
            mock.patch(
                f'{ TARGET }.viewer.Presentation', SparklingPresentation,
            ),
        )
        self.enterContext(
            mock.patch(f'{ TARGET }.web.Presentation', SparklingPresentation),
        )
        self.enterContext(mock.patch(f'{ TARGET }.Viewer', SparklingViewer))

    def arrived(self) -> SparklingPresentation:
        """
        Find the picture the backend was asked for.

        Returns:
            The presentation handed to whichever mock was called.

        """
        picture: SparklingPresentation

        if self.render.called:
            # A strip is given its algorithm before its picture
            given = self.render.call_args.args
            picture = given[1] if len(given) == 2 else given[2]
        elif self.animate.called:
            picture = self.animate.call_args.args[3]
        elif self.run_viewer.called:
            picture = self.run_viewer.call_args.args[0].presentation
        else:
            picture, = (
                cast('SparklingPresentation', given)
                for other in self.others if other.called
                for given in other.call_args.args
                if isinstance(given, Presentation)
            )

        return picture

    def forget(self) -> None:
        """Forget what the backend was asked for."""
        for backend in (
                self.render, self.animate, self.run_viewer, *self.others,
        ):
            backend.reset_mock()

    def test_it_reaches_the_backend_through_every_door(self) -> None:
        """Test that an option just declared is known everywhere."""
        self.declare()

        for name, call in open_doors({'sparkle': 'gold'}).items():
            with self.subTest(door=name):
                self.forget()
                call()

                self.assertEqual(self.arrived().sparkle, 'gold')

    def test_it_reaches_the_file_of_the_command_line(self) -> None:
        """Test that the doors writing an image take it as well."""
        self.declare()

        with TemporaryDirectory() as directory:
            for command in (('apply', SEXY), ('case', 'OLL', '27')):
                with self.subTest(command=command):
                    path = Path(directory) / f'{ command[0] }.png'

                    main([
                        *command, '--render', str(path), '--sparkle', 'gold',
                    ])

                    self.assertEqual(self.arrived().sparkle, 'gold')
                    self.assertEqual(path.read_bytes(), b'PNG')

    def test_it_is_unknown_until_it_is_declared(self) -> None:
        """Test that no door lets an undeclared option through."""
        for name, call in open_doors({'sparkle': 'gold'}).items():
            with (
                    self.subTest(door=name),
                    self.assertRaises((UnknownOptionError, SystemExit)),
            ):
                call()

    def test_an_unknown_value_is_refused_by_every_door(self) -> None:
        """Test that a value naming nothing never draws the default."""
        for name, call in open_doors({'material': 'gold'}).items():
            with (
                    self.subTest(door=name),
                    self.assertRaises((UnknownOptionError, SystemExit)),
            ):
                call()

    def test_a_new_value_is_taken_by_every_door(self) -> None:
        """Test that a value added to a registry is known everywhere."""
        gold = Material('gold')

        with mock.patch.dict(MATERIALS, {'gold': gold}):
            for name, call in open_doors({'material': 'gold'}).items():
                with self.subTest(door=name):
                    self.forget()
                    call()

                    self.assertIs(self.arrived().material, gold)


class TestViewerOptions(unittest.TestCase):
    """Tests for a viewer built with the options directly."""

    def test_a_viewer_holds_every_option(self) -> None:
        """Test that no option of a window is left without a field."""
        for name in option_names(WindowOptions):
            with self.subTest(name=name):
                self.assertTrue(
                    name == 'image_size'
                    or name in Viewer.__dataclass_fields__
                    or VIEWER_FIELDS.get(name) in Viewer.__dataclass_fields__,
                )

    def test_the_options_are_resolved(self) -> None:
        """Test that names given to a viewer become what they name."""
        viewer = Viewer(
            VCube(), 'neon', 'oll', rotation='y90', duration=0.5,
            lighting='classic', material='stickers',
        )

        self.assertEqual(
            viewer.presentation,
            Presentation(
                palette='neon',
                mode='oll',
                rotation='y90',
                look=viewer.presentation.look,
                material=MATERIALS['stickers'],
            ),
        )
        self.assertIs(viewer.look, CLASSIC_LOOK)
        self.assertEqual(viewer.playback, Playback(duration=0.5))
        self.assertEqual(viewer.animation.presentation.palette, 'neon')

    def test_a_lighting_wins_over_the_look(self) -> None:
        """Test that the look is what a lighting left out falls back on."""
        look = Look(ambient=0.1)

        self.assertIs(Viewer(VCube(), look=look).look, look)
        self.assertIs(Viewer(VCube(), lighting=look).look, look)
        self.assertIs(
            Viewer(VCube(), look=look, lighting='classic').look, CLASSIC_LOOK,
        )

    def test_an_unknown_value_is_refused(self) -> None:
        """Test that a typo does not open a window on the default."""
        with self.assertRaises(UnknownOptionError):
            Viewer(VCube(), material='sticker')

    def test_an_option_left_empty_keeps_its_default(self) -> None:
        """Test that an empty name is the default one."""
        viewer = Viewer.from_options(
            VCube(), {'material': '', 'camera': 'fixed', 'debug': True},
        )

        self.assertEqual(viewer.presentation, Presentation())
        self.assertEqual(viewer.playback, Playback())
        self.assertTrue(viewer.debug)

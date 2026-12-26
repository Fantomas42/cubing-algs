"""Tests for what there is to see in 3D, and for the code making it."""
import shlex
import unittest
from unittest import mock

from cubing_algs.cli import build_parser
from cubing_algs.cli import given_options
from cubing_algs.display.exhibit import COMMAND
from cubing_algs.display.exhibit import LINE
from cubing_algs.display.exhibit import SEXY
from cubing_algs.display.exhibit import Exhibit
from cubing_algs.display.exhibit import axes
from cubing_algs.display.exhibit import chosen
from cubing_algs.display.exhibit import exhibits_of
from cubing_algs.display.exhibit import is_motion
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import Material


class TestAxes(unittest.TestCase):
    """Tests for the options one chooses among names."""

    def test_the_axes_are_the_registries(self) -> None:
        """Test that every value of every option is there, in order."""
        self.assertEqual(
            list(axes()),
            [
                'material', 'shape', 'lighting', 'scenery', 'drawing',
                'overlay', 'quality', 'feel', 'camera',
            ],
        )

        for name, values in axes().items():
            with self.subTest(option=name):
                self.assertEqual(values, tuple(OPTIONS[name].values))

    def test_a_registered_value_is_shown(self) -> None:
        """Test that a value added to a registry has its exhibit."""
        with mock.patch.dict(MATERIALS, {'gold': Material('gold')}):
            self.assertIn('gold', axes()['material'])
            self.assertEqual(exhibits_of('material')[-1].title, 'gold')
            self.assertEqual(
                exhibits_of('material')[-1].options, {'material': 'gold'},
            )

    def test_what_is_about_motion(self) -> None:
        """Test that a still picture is told from what moves."""
        self.assertEqual(
            [name for name in axes() if is_motion(name)], ['feel', 'camera'],
        )

    def test_a_value_is_shown_where_it_is_seen(self) -> None:
        """Test that a poster is one of glass, on a ground."""
        plain, poster = exhibits_of('quality')

        self.assertEqual(plain.options, {
            'material': 'glass', 'scenery': 'day', 'quality': 'realtime',
        })
        self.assertEqual(poster.title, 'poster')

    def test_the_defaults_are_not_worth_saying(self) -> None:
        """Test that only what changes the picture is kept."""
        self.assertEqual(
            chosen({'material': 'lava', 'shape': 'cube', 'feel': 'smooth'}),
            {'material': 'lava'},
        )


class TestCode(unittest.TestCase):
    """Tests for the code of an exhibit, run in the tests of the showroom."""

    def test_an_image(self) -> None:
        """Test the code of a still picture."""
        exhibit = Exhibit(options={'material': 'lava'})

        self.assertFalse(exhibit.moving)
        self.assertEqual(exhibit.python.splitlines(), [
            'from pathlib import Path',
            '',
            'from cubing_algs import VCube',
            '',
            'cube = VCube()',
            'cube.rotate("R U R\' U\'")',
            "image = cube.render(material='lava')",
            "Path('cube.png').write_bytes(image)",
        ])
        self.assertEqual(
            exhibit.command,
            f'{ COMMAND } apply "R U R\' U\'" --render cube.png '
            '--material lava',
        )

    def test_an_animation(self) -> None:
        """Test that an option about motion has the moves played."""
        exhibit = Exhibit(options={'feel': 'spring'})

        self.assertTrue(exhibit.moving)
        self.assertEqual(exhibit.python.splitlines(), [
            'from cubing_algs import VCube',
            '',
            'VCube().animate("R U R\' U\'", \'cube.webp\', feel=\'spring\')',
        ])
        self.assertEqual(
            exhibit.command,
            f'{ COMMAND } animate "R U R\' U\'" --out cube.webp '
            '--feel spring',
        )
        self.assertTrue(Exhibit(played=True).moving)

    def test_a_cube_nothing_was_played_on(self) -> None:
        """Test the code of a solved cube, of another size."""
        exhibit = Exhibit('', size=5)

        self.assertIn('cube = VCube(size=5)\nimage =', exhibit.python)
        self.assertIn('apply "" --size 5 --render', exhibit.command)

    def test_a_long_call_is_folded(self) -> None:
        """Test that no line of code is too long to be read."""
        exhibit = Exhibit(options={
            name: values[-1] for name, values in axes().items()
        })

        self.assertLessEqual(
            max(map(len, exhibit.python.splitlines())), LINE,
        )
        compile(exhibit.python, 'exhibit', 'exec')

    def test_the_command_says_the_same(self) -> None:
        """Test that a command line is read as the options it is made of."""
        options = {name: values[-1] for name, values in axes().items()}
        exhibit = Exhibit(options=options)

        args = build_parser().parse_args(shlex.split(exhibit.command)[3:])

        self.assertEqual(args.moves, SEXY)
        self.assertEqual(given_options(args, AnimationOptions), options)

    def test_the_label(self) -> None:
        """Test how an exhibit is called."""
        self.assertEqual(Exhibit(title='Embers').label, 'Embers')
        self.assertEqual(Exhibit().label, 'the default look')
        self.assertEqual(
            Exhibit(options={'shape': 'balls', 'feel': 'robot'}).label,
            'shape balls, feel robot',
        )

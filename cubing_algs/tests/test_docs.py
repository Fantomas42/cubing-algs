"""
Tests that the documents of the 3D rendering say all there is, and no more.

A value added to a registry must be in the README, in the guide with its
picture, and in the help of the command line. No GPU is needed here: what
the documents tell to type is run by ``test_display_gl_docs.py``.
"""
import io
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from cubing_algs.cli import EXAMPLES
from cubing_algs.cli import GUIDE as GUIDE_LINK
from cubing_algs.cli import main
from cubing_algs.display.exhibit import COMMAND
from cubing_algs.display.exhibit import SELECTION
from cubing_algs.display.exhibit import axes
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.palettes import PALETTES

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / 'README.md'
GUIDE = ROOT / 'docs' / 'rendering.md'

# Where the pictures of the README are fetched from: PyPI shows it too, and
# has none of the files of the repository.
SERVED = 'https://raw.githubusercontent.com/Fantomas42/cubing-algs/develop/'


def option_row(name: str) -> str:
    """
    Write the line of a table describing an option.

    Returns:
        The line, its default value first.

    """
    option = OPTIONS[name]
    said = option.default or ('off' if option.read is bool else 'none')

    if option.values:
        first, *others = (f'`{ value }`' for value in option.values)
        said = ', '.join([f'**{ first }**', *others])

    return f'| `{ name }` | { said } | { option.summary } |'


def help_of(*command: str) -> str:
    """
    Read the help of the command line.

    Returns:
        What it prints.

    Raises:
        AssertionError: When the command goes on without printing it.

    """
    with redirect_stdout(io.StringIO()) as printed:
        try:
            main([*command, '--help'])
        except SystemExit:
            return printed.getvalue()

    raise AssertionError  # pragma: no cover


@unittest.skipUnless(GUIDE.is_file(), 'the guide is not installed')
class TestDocuments(unittest.TestCase):
    """Tests for the README and the guide against the registries."""

    def setUp(self) -> None:
        """Read both."""
        self.readme = README.read_text(encoding='utf-8')
        self.guide = GUIDE.read_text(encoding='utf-8')

    def test_every_option_is_in_the_guide(self) -> None:
        """Test the names, the values and the defaults of its tables."""
        for name in OPTIONS:
            with self.subTest(option=name):
                self.assertIn(option_row(name), self.guide.splitlines())

    def test_the_readme_tells_the_same(self) -> None:
        """Test that no line of its table is out of date."""
        rows = re.findall(r'^\| `\w+` \|.*$', self.readme, re.MULTILINE)
        known = [option_row(name) for name in OPTIONS]

        self.assertLessEqual(
            {row for row in rows if row.count('|') == 4}
            & {row for row in rows if row[3:row.index('`', 3)] in OPTIONS},
            set(known),
        )

        for name in axes():
            with self.subTest(option=name):
                self.assertIn(option_row(name), rows)

    def test_every_value_has_its_picture(self) -> None:
        """Test that the guide shows them all, and describes them."""
        for name, values in axes().items():
            for value in values:
                with self.subTest(option=name, value=value):
                    path = f'images/{ name }-{ value }.webp'

                    self.assertIn(
                        f'![{ name } { value }]({ path })', self.guide,
                    )
                    self.assertIn(f'**`{ value }`**', self.guide)

    def test_every_combination_has_its_code(self) -> None:
        """Test that the guide holds the code the showroom gives."""
        for exhibit in SELECTION:
            with self.subTest(title=exhibit.title):
                self.assertIn(f'![{ exhibit.title }](images/', self.guide)
                self.assertIn(exhibit.python, self.guide)
                self.assertIn(exhibit.command, self.guide)

    def test_no_picture_is_missing(self) -> None:
        """Test that what is shown is there, and nothing else."""
        shown = set(re.findall(r'\(images/([^)]+)\)', self.guide))
        served = re.findall(
            rf'{ re.escape(SERVED) }(docs/images/[^")]+)', self.readme,
        )
        there = {path.name for path in (GUIDE.parent / 'images').iterdir()}

        self.assertEqual(shown, there)
        self.assertTrue(served)

        for path in served:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file())

    def test_the_guide_links_to_its_own_titles(self) -> None:
        """Test that every link of its summary goes somewhere."""
        titles = {
            title.lower().replace(' ', '-') for title in re.findall(
                r'^#+ (.+)$', self.guide, re.MULTILINE,
            )
        }

        self.assertLessEqual(
            set(re.findall(r'\]\(#([^)]+)\)', self.guide)), titles,
        )

    def test_the_way_to_the_showroom(self) -> None:
        """Test that both open on it, before anything else is said."""
        for text in (self.readme, self.guide):
            self.assertIn(
                f'{ COMMAND } showroom', '\n'.join(text.splitlines()[:40]),
            )

        self.assertIn(GUIDE_LINK, self.readme)


class TestHelp(unittest.TestCase):
    """Tests for the help of the command line, enough to do without a guide."""

    def test_every_value_is_listed(self) -> None:
        """Test the options, their values and what can be named."""
        help_text = ' '.join(help_of('apply').split())

        for name, values in axes().items():
            with self.subTest(option=name):
                self.assertIn(f'--{ name } ', help_text)
                self.assertIn(
                    ', '.join([f'{ values[0] } (default)', *values[1:]]),
                    help_text,
                )

        self.assertIn(', '.join(PALETTES), help_text)
        self.assertIn('ll, oll, ocll, pll', help_text)

    def test_every_drawing_command_has_its_examples(self) -> None:
        """Test that they are there to be copied, with the showroom."""
        for name, lines in EXAMPLES.items():
            help_text = help_of(name)

            for line in lines:
                with self.subTest(command=line):
                    self.assertIn(f'  { COMMAND } { line }\n', help_text)

            with self.subTest(command=name):
                self.assertIn(f'{ COMMAND } showroom', help_text)
                self.assertIn(GUIDE_LINK, help_text)

        self.assertIn(f'{ COMMAND } showroom --sheet', help_of())

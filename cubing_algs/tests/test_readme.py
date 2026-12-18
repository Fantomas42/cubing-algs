"""
Tests that the Python examples of the README run.

The README is the first code a reader copies: an attribute renamed or an
argument removed must fail here. The blocks of a section go on from one
another, as they read; the files they write go to a temporary directory.
"""
import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cubing_algs.display.palettes import LOADED_PALETTES
from cubing_algs.display.palettes import PALETTES

README = Path(__file__).resolve().parents[2] / 'README.md'

# A title of section, or a block of Python
SECTION_OR_BLOCK = re.compile(
    r'^## (?P<title>[^\n]+)$|^```python\n(?P<code>.*?)^```$',
    re.MULTILINE | re.DOTALL,
)

# Sections that open windows and need the opengl extra: compiled only
WINDOW_SECTIONS = {'GPU Rendering'}


def python_sections(readme: str) -> dict[str, list[str]]:
    """
    Collect the Python blocks of a README, by section.

    Returns:
        The blocks of each section, led by as many empty lines as there
        are lines before them, for errors to name the line of the README.

    """
    sections: dict[str, list[str]] = {}
    title = ''
    for match in SECTION_OR_BLOCK.finditer(readme):
        if match['title'] is not None:
            title = match['title']
        else:
            lines = readme.count('\n', 0, match.start('code'))
            sections.setdefault(title, []).append(
                '\n' * lines + match['code'],
            )
    return sections


class PythonSectionsTestCase(unittest.TestCase):
    """The blocks are found where they are."""

    def test_sections(self) -> None:
        """Test that the blocks keep their section and their line."""
        readme = (
            '# Title\n\n## One\n\n```python\na = 1\n```\n\n'
            '```bash\nls\n```\n\n### Part\n\n```python\n## b\nb = a\n```\n'
            '## Two\n```python\nc = 3\n```\n'
        )

        self.assertEqual(
            python_sections(readme),
            {
                'One': ['\n' * 5 + 'a = 1\n', '\n' * 15 + '## b\nb = a\n'],
                'Two': ['\n' * 20 + 'c = 3\n'],
            },
        )


@unittest.skipUnless(README.is_file(), 'README.md absent: installed package')
class ReadmeTestCase(unittest.TestCase):
    """The examples of the README."""

    def test_examples_run(self) -> None:
        """Test that every example runs after those of its section."""
        sections = python_sections(README.read_text(encoding='utf-8'))
        self.assertGreater(len(sections), 10)
        self.assertLessEqual(WINDOW_SECTIONS, sections.keys())

        for title, blocks in sections.items():
            with self.subTest(section=title):
                codes = [
                    compile(block, str(README), 'exec') for block in blocks
                ]
                if title in WINDOW_SECTIONS:
                    continue
                namespace: dict[str, object] = {}
                with (
                        patch.dict(PALETTES),
                        patch.dict(LOADED_PALETTES),
                        tempfile.TemporaryDirectory() as directory,
                        contextlib.chdir(directory),
                        contextlib.redirect_stdout(io.StringIO()),
                ):
                    for code in codes:
                        exec(code, namespace)  # ruff: ignore[exec]

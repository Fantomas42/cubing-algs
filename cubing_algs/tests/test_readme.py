"""
Tests that the Python examples of the README run, and print what they say.

The README is the first code a reader copies: an attribute renamed or an
argument removed must fail here. The blocks of a section go on from one
another, as they read; the files they write go to a temporary directory.

In the README, a comment after a `print` is its exact output, on the same
line or on the lines right below, and is compared with the real one:

    print(move.inverted)  # R'

    print(cube.state)
    # UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB

An output that changes from one run to the next (a random scramble) opens
with `e.g. `, and is not compared. Words about a `print` go above it:

    # A scramble for a 4x4x4 cube
    print(scramble(4))  # e.g. Rw U R D' Fw2 R' Uw F2 ...

A `print` without a comment promises nothing, and is only run.
"""
import ast
import contextlib
import inspect
import io
import re
import tempfile
import unittest
from collections import defaultdict
from itertools import takewhile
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

# Sections that open windows and need the opengl extra: compiled only here,
# and run by test_display_gl_docs.py
WINDOW_SECTIONS = {'3D Rendering'}

# What opens the comment of an output that changes from one run to the next
EXAMPLE_MARK = 'e.g. '

CONVENTION = (
    'in the README, a comment after a print is its exact output; '
    f'"# {EXAMPLE_MARK}..." shows one that varies, words go above the print'
)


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


def comment_text(line: str) -> str:
    """
    Read the text of a comment, its indentation kept.

    Returns:
        The line without its `#` and the space that follows it.

    """
    return line.strip().removeprefix('#').removeprefix(' ')


def announced_outputs(code: str) -> dict[int, str]:
    """
    Collect the outputs a block of Python announces for its prints.

    Returns:
        The text of the comment that follows each commented print, on its
        line or else on the lines right below, by line of the print.

    """
    lines = code.splitlines()
    announced = {}

    for node in ast.walk(ast.parse(code)):
        if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == 'print'
        ):
            end = node.end_lineno or node.lineno
            # The columns of ast count the bytes
            after = lines[end - 1].encode()[node.end_col_offset:].decode()
            comments = [after] if '#' in after else list(
                takewhile(
                    lambda line: line.lstrip().startswith('#'),
                    lines[end:],
                ),
            )
            if comments:
                announced[node.lineno] = '\n'.join(map(comment_text, comments))

    return announced


def wrong_outputs(
        code: str,
        namespace: dict[str, object],
) -> dict[int, tuple[str, str]]:
    """
    Run a block of Python and compare its prints with their comments.

    Returns:
        The output announced and the real one, by line of the print, where
        they differ.

    """
    printed: defaultdict[int, str] = defaultdict(str)

    def record(*values: object, sep: str = ' ', end: str = '\n') -> None:
        """Print into the output of the line that calls."""
        line = inspect.stack(0)[1].lineno
        printed[line] += sep.join(map(str, values)) + end

    namespace['print'] = record
    exec(compile(code, str(README), 'exec'), namespace)  # ruff: ignore[exec]

    return {
        line: (output, printed[line].removesuffix('\n'))
        for line, output in announced_outputs(code).items()
        if not output.startswith(EXAMPLE_MARK)
        and output != printed[line].removesuffix('\n')
    }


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


class WrongOutputsTestCase(unittest.TestCase):
    """The outputs a block announces are compared with the real ones."""

    def check(
            self,
            code: str,
            expected: dict[int, tuple[str, str]],
    ) -> None:
        """Check the wrong outputs of a block."""
        self.assertEqual(wrong_outputs(code, {}), expected)

    def test_right_output(self) -> None:
        """Test that a right output passes, on the line or below."""
        self.check("print('R', 2)  # R 2\n", {})
        self.check('print(1)\n# 1\n', {})

    def test_wrong_output(self) -> None:
        """Test that a wrong output is found, with the line of its print."""
        self.check('\n\nprint(15)  # 16\n', {3: ('16', '15')})
        self.check('\nprint(15)\n# 16\n', {2: ('16', '15')})

    def test_output_of_several_lines(self) -> None:
        """Test that the lines of an output are all compared."""
        code = "for face in 'RU':\n    print(face)\n"

        self.check(f'{code}# R\n# U\n', {})
        self.check(f'{code}# R\n# F\n', {2: ('R\nF', 'R\nU')})
        self.check(f'{code}# R\n', {2: ('R', 'R\nU')})
        self.check("print('{\\n  1\\n}')\n# {\n#   1\n# }\n", {})

    def test_print_on_several_lines(self) -> None:
        """Test a call on several lines, its comment after the last one."""
        self.check('print(\n    1,\n)  # 1\n', {})
        self.check('print(\n    1,\n)  # 2\n', {1: ('2', '1')})

    def test_output_that_varies(self) -> None:
        """Test that an output given as an example is not compared."""
        self.check('print(1)  # e.g. 2\n', {})
        self.check('print(1)\n# e.g. 2\n', {})

    def test_mark_forgotten(self) -> None:
        """Test that words after a print are taken for its output."""
        self.check('print(1)  # A count\n', {1: ('A count', '1')})
        self.check('print(1)  # e.g., 1\n', {1: ('e.g., 1', '1')})
        self.check('print(1)\n# A count\na = 1\n', {1: ('A count', '1')})

    def test_words_elsewhere(self) -> None:
        """Test that the comments that follow no print are free."""
        self.check('# A count\nprint(1)  # 1\n# Two\nprint(2)  # 2\n', {})
        self.check('print(1)\n\n# A part\na = 1  # One\n', {})

    def test_print_never_reached(self) -> None:
        """Test that the output of a print that is not run is wrong."""
        self.check('if 0:\n    print(1)  # 1\n', {2: ('1', '')})

    def test_wide_characters(self) -> None:
        """Test that the comment is found after characters of many bytes."""
        self.check("print('→#')  # →#\n", {})

    def test_namespace_is_shared(self) -> None:
        """Test that a block goes on from the one before."""
        namespace: dict[str, object] = {}

        self.assertEqual(wrong_outputs('a = 1\n', namespace), {})
        self.assertEqual(wrong_outputs('print(a)  # 1\n', namespace), {})


@unittest.skipUnless(README.is_file(), 'README.md absent: installed package')
class ReadmeTestCase(unittest.TestCase):
    """The examples of the README."""

    def test_examples_run(self) -> None:
        """Test that every example runs and prints what its comments say."""
        sections = python_sections(README.read_text(encoding='utf-8'))
        self.assertGreater(len(sections), 10)
        self.assertLessEqual(WINDOW_SECTIONS, sections.keys())

        for title, blocks in sections.items():
            with self.subTest(section=title):
                if title in WINDOW_SECTIONS:
                    for block in blocks:
                        compile(block, str(README), 'exec')
                    continue
                wrong: dict[int, tuple[str, str]] = {}
                namespace: dict[str, object] = {}
                with (
                        patch.dict(PALETTES),
                        patch.dict(LOADED_PALETTES),
                        tempfile.TemporaryDirectory() as directory,
                        contextlib.chdir(directory),
                        contextlib.redirect_stdout(io.StringIO()),
                ):
                    for block in blocks:
                        wrong |= wrong_outputs(block, namespace)

            for line, (announced, printed) in wrong.items():
                with self.subTest(section=title, line=line):
                    self.assertEqual(
                        announced,
                        printed,
                        f'README.md, line {line}: {CONVENTION}',
                    )

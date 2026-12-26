"""
Tests that all the documents tell to type about the 3D rendering runs.

The Python of the README and of the guide, the commands of both, and the
ones the help of the command line gives as examples. Windows are never
opened, and posters are drawn with a few samples.
"""
import io
import re
import shlex
import unittest
from collections.abc import Iterator
from contextlib import ExitStack
from contextlib import chdir
from contextlib import redirect_stderr
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from cubing_algs.cli import EXAMPLES
from cubing_algs.cli import main
from cubing_algs.display.exhibit import COMMAND
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.test_display_gl_studio import probe_gpu
from cubing_algs.tests.test_docs import GUIDE
from cubing_algs.tests.test_docs import README
from cubing_algs.tests.test_readme import WINDOW_SECTIONS
from cubing_algs.tests.test_readme import python_sections
from cubing_algs.tests.test_readme import wrong_outputs
from cubing_algs.vcube import VCube


def commands_of(text: str) -> Iterator[str]:
    """
    Collect the command lines of a document.

    Args:
        text: The document.

    Yields:
        What follows the name of the program, once each.

    """
    yield from dict.fromkeys(re.findall(
        rf'^{ re.escape(COMMAND) } ([^\n#]+?) *(?:#.*)?$', text, re.MULTILINE,
    ))


@unittest.skipUnless(probe_gpu(), 'no OpenGL context')
@unittest.skipUnless(GUIDE.is_file(), 'the guide is not installed')
class TestWhatIsToldToType(unittest.TestCase):
    """Tests running the documents, in a directory of their own."""

    def setUp(self) -> None:
        """Draw on a shared context, and open no window."""
        patches = self.enterContext(ExitStack())
        patches.enter_context(chdir(
            patches.enter_context(TemporaryDirectory()),
        ))
        patches.enter_context(redirect_stdout(io.StringIO()))
        patches.enter_context(shared_context())
        self.opened = patches.enter_context(
            mock.patch('cubing_algs.display.gl.host.GlfwHost.run'),
        )
        patches.enter_context(mock.patch(
            'cubing_algs.display.gl.catalog.draw_exhibit',
            return_value=b'webp',
        ))
        Path('photo.png').write_bytes(VCube().render(image_size=64))

    def run_blocks(self, name: str, blocks: list[str]) -> None:
        """
        Run some Python, block after block, and check what it prints.

        Args:
            name: The document it comes from.
            blocks: The blocks, as ``python_sections()`` gives them.

        """
        namespace: dict[str, object] = {}

        for block in blocks:
            with self.subTest(document=name, block=block.strip()):
                self.assertEqual(wrong_outputs(block, namespace), {})

    def run_commands(self, commands: Iterator[str]) -> None:
        """
        Run some command lines, none of which may complain.

        Args:
            commands: What follows the name of the program.

        """
        for command in commands:
            with (
                    self.subTest(command=command),
                    redirect_stderr(io.StringIO()) as errors,
            ):
                self.assertEqual(main(shlex.split(command)), 0)
                self.assertEqual(errors.getvalue(), '')

    def test_the_python_of_the_readme(self) -> None:
        """Test the section the README has about it."""
        sections = python_sections(README.read_text(encoding='utf-8'))

        for title in WINDOW_SECTIONS:
            self.run_blocks('README', sections[title])

        self.opened.assert_called_once()

    def test_the_python_of_the_guide(self) -> None:
        """Test the guide from one end to the other, combinations aside."""
        sections = python_sections(GUIDE.read_text(encoding='utf-8'))
        sections.pop('Combinations')

        self.run_blocks('guide', [
            block for blocks in sections.values() for block in blocks
        ])

    def test_the_combinations_of_the_guide(self) -> None:
        """Test that the Python and the command of each draw the same."""
        text = GUIDE.read_text(encoding='utf-8')
        blocks = python_sections(text)['Combinations']
        commands = list(commands_of(
            text.partition('\n## Combinations\n')[2].partition('\n## ')[0],
        ))

        for block, command in zip(blocks, commands, strict=True):
            path = Path('cube.webp' if '--out' in command else 'cube.png')

            with self.subTest(command=command):
                exec(block, {})  # ruff: ignore[exec]
                drawn = path.read_bytes()
                path.unlink()

                self.assertEqual(main(shlex.split(command)), 0)
                self.assertEqual(path.read_bytes(), drawn)

    def test_the_commands_of_the_documents(self) -> None:
        """Test the ones of the README, and that the guide has them all."""
        section = README.read_text(encoding='utf-8').partition(
            '\n## 3D Rendering\n',
        )[2].partition('\n## ')[0]
        known = [line for lines in EXAMPLES.values() for line in lines]
        guide = GUIDE.read_text(encoding='utf-8')

        self.assertLessEqual(set(known), set(commands_of(guide)))
        self.assertLessEqual(set(commands_of(section)), set(known))

    def test_the_examples_of_the_help(self) -> None:
        """Test every command the help gives, warnings included."""
        self.run_commands(
            line for lines in EXAMPLES.values() for line in lines
        )

        self.assertEqual(
            {path.suffix for path in Path().iterdir()},
            {'.gif', '.glb', '.html', '.png', '.wav', '.webp'},
        )

"""
Tests that the compiled extensions are up to date with their C sources.

The binaries are ignored by git and only rebuilt by `pip install -e .`:
after a change of a source, or of branch, the suite would run on the old
ones without a word. The sources are those pyproject.toml declares, and
the rule is the one setuptools rebuilds by: a source or a header newer
than the binary.
"""
import os
import tempfile
import tomllib
import unittest
from importlib import import_module
from inspect import getfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = ROOT / 'pyproject.toml'

HEADER = 'cubing_algs/extensions/search_control.h'

# What each binary is built from, as pyproject.toml must declare it
EXTENSIONS = {
    'cubing_algs.extensions.partial': [
        'cubing_algs/extensions/partial.c', HEADER,
    ],
    'cubing_algs.extensions.rotate': [
        'cubing_algs/extensions/rotate.c',
    ],
    'cubing_algs.extensions.twophase': [
        'cubing_algs/extensions/twophase.c', HEADER,
    ],
}


def stale_sources(root: Path, sources: list[str], binary: Path) -> list[str]:
    """
    List the sources modified since a binary was built.

    Args:
        root: The directory the sources are relative to.
        sources: The C sources and the headers of the extension.
        binary: The compiled extension.

    Returns:
        The sources newer than the binary.

    """
    built = binary.stat().st_mtime_ns

    return [
        source
        for source in sources
        if (root / source).stat().st_mtime_ns > built
    ]


class TestExtensionsBuild(unittest.TestCase):
    """Tests of the binaries against the sources of pyproject.toml."""

    def setUp(self) -> None:
        """Read the extensions, absent from an installed package."""
        if not PYPROJECT.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        config = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))
        self.extensions: dict[str, list[str]] = {
            extension['name']: [
                *extension['sources'], *extension.get('depends', []),
            ]
            for extension in config['tool']['setuptools']['ext-modules']
        }

    def test_extensions_are_declared(self) -> None:
        """Test that every extension declares its sources and headers."""
        self.assertEqual(self.extensions, EXTENSIONS)

    def test_binaries_are_up_to_date(self) -> None:
        """Test that no source is newer than the binary imported."""
        for name, sources in self.extensions.items():
            with self.subTest(extension=name):
                binary = Path(getfile(import_module(name)))
                stale = stale_sources(ROOT, sources, binary)

                self.assertEqual(
                    stale, [],
                    f'{ ", ".join(stale) } modified since { name } was '
                    'compiled: run `pip install -e .`',
                )


class TestStaleSources(unittest.TestCase):
    """Tests of the detection, on temporary files."""

    def setUp(self) -> None:
        """Write the sources, all older than the binary."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.binary = self.root / 'binary'
        self.write(self.binary, 2000)
        for sources in EXTENSIONS.values():
            for source in sources:
                self.write(self.root / source, 1000)

    @staticmethod
    def write(path: Path, modified: int) -> None:
        """Write an empty file modified at a given time."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        os.utime(path, (modified, modified))

    def test_older_sources(self) -> None:
        """Test that a binary newer than its sources is up to date."""
        for name, sources in EXTENSIONS.items():
            with self.subTest(extension=name):
                self.assertEqual(
                    stale_sources(self.root, sources, self.binary), [],
                )

    def test_newer_source(self) -> None:
        """Test that each source newer than the binary is named."""
        for name, sources in EXTENSIONS.items():
            for source in sources:
                with self.subTest(extension=name, source=source):
                    self.write(self.root / source, 3000)

                    self.assertEqual(
                        stale_sources(self.root, sources, self.binary),
                        [source],
                    )
                    self.write(self.root / source, 1000)

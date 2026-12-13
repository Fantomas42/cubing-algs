"""
Tests that the distribution declares every data file of the package.

Setuptools ships only the Python modules and what package-data names:
a data file left out is missing from the wheel and the source archive,
and the tests that read it fail there.

Also tests the floors the extras put on dependencies with known
vulnerabilities.
"""
import re
import tomllib
import unittest
from pathlib import Path

PACKAGE = Path(__file__).parent.parent
PYPROJECT = PACKAGE.parent / 'pyproject.toml'

# Code and build products, shipped by setuptools on its own
CODE_SUFFIXES = {'.py', '.c', '.so'}
# Marker of PEP 561, shipped by setuptools on its own
TYPED_MARKER = 'py.typed'
# First jupyterlab free of the advisories of SEC-009 (GHSA-6966-vjj6-99xv)
JUPYTERLAB_FLOOR = (4, 5, 11)


def data_files() -> list[Path]:
    """
    List the data files of the package, relative to it.

    Returns:
        Every file that is neither code, a build product,
        the typing marker nor a cache.

    """
    return sorted(
        path.relative_to(PACKAGE)
        for path in PACKAGE.rglob('*')
        if path.is_file()
        and path.suffix not in CODE_SUFFIXES
        and path.name != TYPED_MARKER
        and '__pycache__' not in path.parts
    )


class TestPackageData(unittest.TestCase):
    """Tests of the package-data declared in pyproject.toml."""

    def setUp(self) -> None:
        """Resolve the package-data patterns as setuptools does."""
        if not PYPROJECT.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        config = tomllib.loads(PYPROJECT.read_text())
        patterns = config['tool']['setuptools']['package-data']['cubing_algs']
        self.declared = {
            path.relative_to(PACKAGE)
            for pattern in patterns
            for path in PACKAGE.glob(pattern)
        }

    def test_every_data_file_is_declared(self) -> None:
        """Test that every data file matches a package-data pattern."""
        for path in data_files():
            with self.subTest(path=str(path)):
                self.assertIn(
                    path, self.declared,
                    f'{ path } is not in package-data',
                )

    def test_known_data_files_are_found(self) -> None:
        """Test that the walk sees the files the tests read."""
        files = {str(path) for path in data_files()}

        self.assertIn('extensions/rotate.pyi', files)
        self.assertIn('tests/fixtures/rotate_permutations.json', files)
        self.assertIn('tests/fixtures/structure_golden.json', files)


class TestExtrasFloors(unittest.TestCase):
    """Tests of the version floors of the optional dependencies."""

    def setUp(self) -> None:
        """Read the optional dependencies of pyproject.toml."""
        if not PYPROJECT.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        config = tomllib.loads(PYPROJECT.read_text())
        self.extras = config['project']['optional-dependencies']

    def test_notebooks_floors_jupyterlab(self) -> None:
        """Test that the notebooks extra excludes vulnerable jupyterlab."""
        floors = [
            match.group(1)
            for requirement in self.extras['notebooks']
            if (match := re.fullmatch(
                r'jupyterlab\s*>=\s*(\d+(?:\.\d+)*)', requirement,
            ))
        ]

        self.assertEqual(
            len(floors), 1,
            'jupyterlab has no floor in the notebooks extra',
        )
        floor = tuple(int(part) for part in floors[0].split('.'))
        self.assertGreaterEqual(floor, JUPYTERLAB_FLOOR)

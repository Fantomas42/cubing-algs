"""
Tests that the distribution declares every data file of the package.

Setuptools ships only the Python modules and what package-data names:
a data file left out is missing from the wheel and the source archive,
and the tests that read it fail there.

Also tests the floors the extras put on dependencies with known
vulnerabilities, and the copyright notice of the README, which is the
long description of the package on PyPI.
"""
import re
import tempfile
import tomllib
import unittest
from pathlib import Path

PACKAGE = Path(__file__).parent.parent
PYPROJECT = PACKAGE.parent / 'pyproject.toml'
README = PACKAGE.parent / 'README.md'

# Code and build products, shipped by setuptools on its own
CODE_SUFFIXES = {'.py', '.c', '.so'}
# Marker of PEP 561, shipped by setuptools on its own
TYPED_MARKER = 'py.typed'
# First jupyterlab free of the advisories of SEC-009 (GHSA-6966-vjj6-99xv)
JUPYTERLAB_FLOOR = (4, 5, 11)
# Year of the first commit, start of the copyright
COPYRIGHT_START = 2025


def is_cache(path: Path) -> bool:
    """
    Tell whether a file lies in the cache of a tool.

    Args:
        path: A file, relative to the package.

    Returns:
        True under __pycache__ or a hidden directory, where tools
        such as mypy, ruff or pytest keep their caches.

    """
    return any(
        part == '__pycache__' or part.startswith('.')
        for part in path.parent.parts
    )


def data_files(root: Path = PACKAGE) -> list[Path]:
    """
    List the data files of a package, relative to it.

    Args:
        root: The directory of the package.

    Returns:
        Every file that is neither code, a build product,
        the typing marker nor a cache.

    """
    return sorted(
        path.relative_to(root)
        for path in root.rglob('*')
        if path.is_file()
        and path.suffix not in CODE_SUFFIXES
        and path.name != TYPED_MARKER
        and not is_cache(path.relative_to(root))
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

    def test_tool_caches_are_skipped(self) -> None:
        """Test that the caches of the tools are not data files."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                    'cases/OLL/OLL.json',
                    '__pycache__/move.cpython-312.pyc',
                    '.mypy_cache/3.12/move.meta.json',
                    '.ruff_cache/0.16.0/12345',
                    'tests/.pytest_cache/v/cache/nodeids',
            ):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('')

            self.assertEqual(
                data_files(root),
                [Path('cases/OLL/OLL.json')],
            )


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


class TestLicenseNotice(unittest.TestCase):
    """Tests of the copyright notice the README carries to PyPI."""

    def setUp(self) -> None:
        """Read the README and the metadata of pyproject.toml."""
        if not PYPROJECT.is_file() or not README.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        self.project = tomllib.loads(PYPROJECT.read_text())['project']
        self.readme = README.read_text()

    def test_readme_has_license_section(self) -> None:
        """Test that the README has a License section."""
        self.assertIn('\n## License\n', self.readme)

    def test_readme_names_the_holder(self) -> None:
        """Test that the README names the holder of the copyright."""
        holder = self.project['authors'][0]['name']

        self.assertIn(
            f'Copyright © { COPYRIGHT_START } { holder } and contributors',
            self.readme,
        )

    def test_readme_states_the_license(self) -> None:
        """Test that the README states the license of the metadata."""
        self.assertIn(self.project['license'], self.readme)

"""
Tests that the distribution declares every data file of the package.

Setuptools ships only the Python modules and what package-data names:
a data file left out is missing from the wheel and the source archive,
and the tests that read it fail there.

Also tests the floors of the extras and of the build requirements:
above the known vulnerabilities, and no higher than the code needs.
Tests the copyright notice of the README, which is the
long description of the package on PyPI, and builds the wheel with
the setuptools at hand: no package left out of the wheel, the data
files inside.
"""
import importlib.util
import json
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

PACKAGE = Path(__file__).parent.parent
PYPROJECT = PACKAGE.parent / 'pyproject.toml'
README = PACKAGE.parent / 'README.md'

# Extensions built on POSIX and on Windows, never copied to a build
BUILD_SUFFIXES = {'.so', '.pyd'}
# Code and build products, shipped by setuptools on its own
CODE_SUFFIXES = {'.py', '.c', *BUILD_SUFFIXES}
# Marker of PEP 561, shipped by setuptools on its own
TYPED_MARKER = 'py.typed'
# First jupyterlab free of the advisories of SEC-009 (GHSA-6966-vjj6-99xv)
JUPYTERLAB_FLOOR = (4, 5, 11)
# Floors of the opengl extra, raised only for a need of the code (OPS-013)
OPENGL_FLOORS = {'moderngl': '5.12', 'glfw': '2.10'}
# First setuptools to read the license of pyproject.toml, an SPDX string
SETUPTOOLS_FLOOR = '77'
# Year of the first commit, start of the copyright
COPYRIGHT_START = 2025
# Files of the project a wheel is built from, beside the package
PROJECT_FILES = ('pyproject.toml', 'README.md', 'LICENSE')
# Warning of setuptools on a directory left out of `packages`
IGNORED_PACKAGE = re.compile(
    r"Package '([\w.]+)' is absent from the `packages` configuration",
)
SETUPTOOLS_CAP = re.compile(r'setuptools\s*>=\s*([\d.]+)\s*,\s*<\s*\d+')

# Builds a wheel in argv[1], writes its name and the warnings of
# setuptools as JSON in argv[2]. Read argv first: build_meta rewrites it.
BUILD_SCRIPT = """
import json
import sys
import warnings

from setuptools import build_meta
from setuptools.warnings import SetuptoolsWarning

output, report = sys.argv[1:3]
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    wheel = build_meta.build_wheel(output)
with open(report, 'w', encoding='utf-8') as handle:
    json.dump({
        'wheel': wheel,
        'warnings': [
            str(warning.message)
            for warning in caught
            if issubclass(warning.category, SetuptoolsWarning)
        ],
    }, handle)
"""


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
        config = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))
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
        files = {path.as_posix() for path in data_files()}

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

    def test_build_products_are_skipped(self) -> None:
        """Test that the extensions built on any platform are not data."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                    'extensions/rotate.pyi',
                    'extensions/rotate.c',
                    'extensions/rotate.cpython-312-x86_64-linux-gnu.so',
                    'extensions/rotate.cp312-win_amd64.pyd',
            ):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('')

            self.assertEqual(
                data_files(root),
                [Path('extensions/rotate.pyi')],
            )


class TestExtrasFloors(unittest.TestCase):
    """Tests of the version floors of the optional dependencies."""

    def setUp(self) -> None:
        """Read the optional dependencies of pyproject.toml."""
        if not PYPROJECT.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        config = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))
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

    def test_opengl_floors_stay_low(self) -> None:
        """Test that the opengl extra asks no more than the code needs."""
        self.assertEqual(
            self.extras['opengl'],
            [f'{ name }>={ floor }' for name, floor in OPENGL_FLOORS.items()],
        )


class TestLicenseNotice(unittest.TestCase):
    """Tests of the copyright notice the README carries to PyPI."""

    def setUp(self) -> None:
        """Read the README and the metadata of pyproject.toml."""
        if not PYPROJECT.is_file() or not README.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        config = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))
        self.project = config['project']
        self.readme = README.read_text(encoding='utf-8')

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


class TestBuildSystem(unittest.TestCase):
    """Tests of the build requirements declared in pyproject.toml."""

    def setUp(self) -> None:
        """Read the build requirements of pyproject.toml."""
        if not PYPROJECT.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        config = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))
        self.requires = config['build-system']['requires']

    def test_setuptools_is_capped(self) -> None:
        """Test that setuptools has a ceiling as well as a floor."""
        self.assertTrue(
            any(SETUPTOOLS_CAP.fullmatch(item) for item in self.requires),
            f'setuptools has no ceiling in { self.requires }',
        )

    def test_setuptools_floor_stays_low(self) -> None:
        """Test that the build asks no more than pyproject.toml needs."""
        floors = [
            match.group(1)
            for item in self.requires
            if (match := SETUPTOOLS_CAP.fullmatch(item))
        ]

        self.assertEqual(floors, [SETUPTOOLS_FLOOR])


@unittest.skipUnless(
    PYPROJECT.is_file(), 'pyproject.toml absent: installed package',
)
@unittest.skipUnless(
    importlib.util.find_spec('setuptools'),
    'setuptools absent from the environment',
)
class TestWheelBuild(unittest.TestCase):
    """Tests of a wheel built with the setuptools at hand, offline."""

    warnings: list[str]
    names: set[str]

    @classmethod
    def setUpClass(cls) -> None:
        """Build the wheel once from a copy of the sources."""
        directory = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, directory)
        root = Path(directory)
        source = root / 'source'
        source.mkdir()
        for name in PROJECT_FILES:
            shutil.copy(PACKAGE.parent / name, source)
        shutil.copytree(
            PACKAGE, source / PACKAGE.name,
            ignore=shutil.ignore_patterns(
                '__pycache__', '.*', '*.so', '*.pyd',
            ),
        )
        report = root / 'report.json'
        subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            [sys.executable, '-I', '-c', BUILD_SCRIPT, root, report],
            cwd=source, check=True, capture_output=True,
            stdin=subprocess.DEVNULL, timeout=600,
        )
        built = json.loads(report.read_text(encoding='utf-8'))
        cls.warnings = built['warnings']
        with zipfile.ZipFile(root / built['wheel']) as wheel:
            cls.names = set(wheel.namelist())

    def test_no_package_is_ignored(self) -> None:
        """
        Test that setuptools leaves no data directory out.

        A package setuptools warns of as absent from `packages` must
        still have every file of its directory in the wheel. On Windows
        it warns of `cubing_algs.extensions`, which it ships: it matches
        the paths of SOURCES.txt, written with slashes, against package
        directories joined with backslashes.
        """
        ignored = sorted({
            match.group(1)
            for message in self.warnings
            if (match := IGNORED_PACKAGE.search(message))
        })
        for name in ignored:
            directory = PACKAGE.joinpath(*name.split('.')[1:])
            files = {
                f'{ PACKAGE.name }/{ path.relative_to(PACKAGE).as_posix() }'
                for path in directory.rglob('*')
                if path.is_file()
                and path.suffix not in BUILD_SUFFIXES
                and not is_cache(path.relative_to(PACKAGE))
            }
            with self.subTest(package=name):
                self.assertTrue(files, f'{ name } has no file')
                self.assertEqual(sorted(files - self.names), [])

    def test_wheel_ships_the_collections(self) -> None:
        """Test that the wheel holds every collection of cases."""
        collections = {
            f'{ PACKAGE.name }/{ path.relative_to(PACKAGE).as_posix() }'
            for path in PACKAGE.glob('cases/*/*.json')
        }

        self.assertEqual(len(collections), 8)
        self.assertLessEqual(collections, self.names)

    def test_wheel_ships_the_stub(self) -> None:
        """Test that the wheel holds the stub of the C extension."""
        self.assertIn('cubing_algs/extensions/rotate.pyi', self.names)

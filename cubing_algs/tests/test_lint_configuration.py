"""
Tests that the lint configuration silences nothing behind the code's back.

A rule is suppressed where the code needs it, by name, in the file or
on the line it concerns: a table of per-file ignores in pyproject.toml
silences every new occurrence along with the old ones. The names are
read by ruff from 0.16 on only; an older ruff ignores them silently.
"""
import re
import tomllib
import unittest
from pathlib import Path

PYPROJECT = Path(__file__).parent.parent.parent / 'pyproject.toml'

# First ruff to read the suppressions written by rule name
NAMED_SUPPRESSIONS_RUFF = (0, 16)

RUFF_VERSION = re.compile(r'ruff\s*(?:==|>=)\s*(\d+)\.(\d+)(?:\.\d+)?')


class TestLintConfiguration(unittest.TestCase):
    """Tests of the ruff configuration declared in pyproject.toml."""

    def setUp(self) -> None:
        """Read pyproject.toml, absent from an installed package."""
        if not PYPROJECT.is_file():
            self.skipTest('pyproject.toml absent: installed package')
        self.config = tomllib.loads(PYPROJECT.read_text())

    def test_no_per_file_ignores(self) -> None:
        """Test that no rule is silenced for a whole pattern of files."""
        lint = self.config['tool']['ruff']['lint']

        self.assertNotIn('per-file-ignores', lint)

    def test_ruff_reads_named_suppressions(self) -> None:
        """Test that the dev extra asks for a ruff reading rule names."""
        dev = self.config['project']['optional-dependencies']['dev']
        versions = [
            (int(match[1]), int(match[2]))
            for requirement in dev
            if (match := RUFF_VERSION.fullmatch(requirement))
        ]

        self.assertEqual(len(versions), 1, f'no ruff version in { dev }')
        self.assertGreaterEqual(versions[0], NAMED_SUPPRESSIONS_RUFF)

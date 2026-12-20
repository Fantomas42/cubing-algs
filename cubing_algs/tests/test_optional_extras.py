"""Tests for the suite itself, on a machine without the optional extras."""
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from importlib.util import find_spec
from multiprocessing import get_context
from pathlib import Path

import cubing_algs.tests

OPENGL_MODULES = ('glcontext', 'glfw', 'moderngl')

TESTS = Path(cubing_algs.tests.__path__[0])


def run_without_opengl(names: list[str]) -> tuple[int, list[str]]:
    """
    Run test modules as if the opengl extra was not installed.

    A module held as ``None`` is not found and cannot be imported, which
    is what the import machinery answers for one that is not there. Both
    are read when a test module loads, hence the fresh interpreter this
    function is meant to be called in.

    Args:
        names: The dotted names of the test modules.

    Returns:
        The number of tests run, and the identifiers of the broken ones.

    Raises:
        RuntimeError: When an extra is still reachable.

    """
    for module in OPENGL_MODULES:
        sys.modules[module] = None  # type: ignore[assignment]

        if find_spec(module) is not None:
            msg = f'{ module } is still reachable'
            raise RuntimeError(msg)

    result = unittest.TestResult()
    result.buffer = True
    unittest.defaultTestLoader.loadTestsFromNames(names).run(result)

    return result.testsRun, [
        test.id()
        for test, _ in (*result.failures, *result.errors)
    ]


class TestWithoutOpenGL(unittest.TestCase):
    """What needs the opengl extra has to skip when it is missing."""

    maxDiff = None

    def test_gl_tests_pass_or_skip(self) -> None:
        """Test that no test of the GL backend breaks without the extra."""
        names = [
            f'cubing_algs.tests.{ path.stem }'
            for path in sorted(TESTS.glob('test_display_gl_*.py'))
        ]

        with ProcessPoolExecutor(1, get_context('spawn')) as pool:
            count, broken = pool.submit(run_without_opengl, names).result()

        self.assertGreater(count, 0)
        self.assertEqual(broken, [])

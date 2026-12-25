"""Tests for the naming conventions of the library sources."""
import ast
import unittest
from pathlib import Path

import cubing_algs

PACKAGE = Path(cubing_algs.__file__).parent

# What Jupyter looks for on an object it shows, and nobody here chose
IMPOSED = {'_repr_html_'}


def is_private(name: str) -> bool:
    """
    Tell whether a name carries a single underscore prefix.

    Returns:
        True for a name like ``_name``, False for ``name`` or ``__name__``.

    """
    return name.startswith('_') and not name.startswith('__')


def module_level_names(tree: ast.Module) -> list[tuple[int, str]]:
    """
    List the names assigned at the top level of a module.

    Returns:
        Pairs of line number and assigned name.

    """
    names: list[tuple[int, str]] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names.extend(
                (node.lineno, target.id)
                for target in node.targets
                if isinstance(target, ast.Name)
            )
        elif isinstance(node, ast.AnnAssign) and isinstance(
                node.target, ast.Name,
        ):
            names.append((node.lineno, node.target.id))
    return names


def function_names(tree: ast.Module) -> list[tuple[int, str]]:
    """
    List every function and method defined in a module, nested ones too.

    Returns:
        Pairs of line number and function name.

    """
    return [
        (node.lineno, node.name)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def private_names() -> list[str]:
    """
    Collect the underscore-prefixed functions and constants of the library.

    Returns:
        Locations formatted as ``path:line:name``.

    """
    found: list[str] = []
    for path in sorted(PACKAGE.rglob('*.py')):
        relative = path.relative_to(PACKAGE)
        if relative.parts[0] in {'tests', 'poc'}:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        found.extend(
            f'{ relative }:{ line }:{ name }'
            for line, name in function_names(tree) + module_level_names(tree)
            if is_private(name) and name not in IMPOSED
        )
    return found


class TestNoUnderscorePrefix(unittest.TestCase):
    """Functions, methods and constants carry no underscore prefix."""

    def test_no_private_names(self) -> None:
        """No function or module constant is named with a leading `_`."""
        self.assertEqual(private_names(), [])

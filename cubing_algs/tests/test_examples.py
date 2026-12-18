"""The PLL cases named in the examples are the cases they show."""
import io
import re
import tokenize
import unittest
from ast import literal_eval
from collections.abc import Iterator
from pathlib import Path
from typing import Literal
from typing import NamedTuple

from cubing_algs.cases import get_collection
from cubing_algs.transform.invert import invert_moves
from cubing_algs.vcube import VCube

EXAMPLES = Path(__file__).resolve().parents[2] / 'examples'

PLL_LABEL = re.compile(r'\b(\w+)-Perm\b')

AUFS = ('', 'U', "U'", 'U2')

ROTATIONS = (
    ('', ''),
    ('x', "x'"),
    ("x'", 'x'),
    ('x2', 'x2'),
    ('z', "z'"),
    ("z'", 'z'),
)


class Element(NamedTuple):
    """A comment, a string or a call to ``get_case`` of an example."""

    line: int
    kind: Literal['comment', 'string', 'get_case']
    # The arguments of a get_case, joined by a space: ``PLL T``
    text: str


def read_elements(source: str) -> Iterator[Element]:
    """
    Read the comments, the strings and the get_case calls of a source.

    Yields:
        The elements in their order, a call on the line it ends.

    """
    arguments: list[str] | None = None
    previous = ''
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        line = token.start[0]
        if token.type == tokenize.STRING:
            value = str(literal_eval(token.string))
            if arguments is None:
                yield Element(line, 'string', value)
            else:
                arguments.append(value)
        elif token.type == tokenize.COMMENT:
            yield Element(line, 'comment', token.string)
        elif previous == 'get_case' and token.string == '(':
            arguments = []
        elif arguments is not None and token.string == ')':
            yield Element(line, 'get_case', ' '.join(arguments))
            arguments = None
        previous = token.string


def labelled_algorithms(source: str) -> list[tuple[int, str, Element]]:
    """
    Pair each PLL label of an example with the algorithm it names.

    A label is a comment or a string holding ``<case>-Perm``. A comment
    after a string names that string, a comment alone on its line names
    the next string, a string label names the string that follows it.
    A call to ``get_case`` is named as a string is, and comes before the
    strings of its line.

    Returns:
        The line of each label, the case it names and the algorithm,
        copied in a string or read by ``get_case``.

    """
    pairs: list[tuple[int, str, Element]] = []
    pending: tuple[int, str] | None = None
    last = Element(0, 'string', '')
    for element in read_elements(source):
        line, kind, text = element
        match = PLL_LABEL.search(text)
        if kind == 'comment':
            if match and last.line == line:
                pairs.append((line, match.group(1), last))
            elif match:
                pending = (line, match.group(1))
            continue
        if pending:
            pairs.append((*pending, element))
            pending = None
        if kind == 'string' and match:
            pending = (line, match.group(1))
        if kind == 'get_case' or last[:2] != (line, 'get_case'):
            last = element
    return pairs


def solves(moves: str) -> bool:
    """
    Tell whether the moves leave a solved cube.

    Returns:
        True when the cube is solved after the moves.

    """
    cube = VCube()
    cube.rotate(' '.join(moves.split()))
    return cube.is_solved


def identify(algorithm: str) -> str | None:
    """
    Name the PLL case an algorithm solves, held in any orientation.

    Returns:
        The name of the case, or None when the algorithm is no PLL.

    """
    for case in get_collection('PLL').cases.values():
        undo = str(invert_moves(case.main_algorithm))
        for rotation, back in ROTATIONS:
            for before in AUFS:
                for after in AUFS:
                    moves = (
                        f'{before} {rotation} {algorithm} '
                        f'{back} {after} {undo}'
                    )
                    if solves(moves):
                        return case.code
    return None


class LabelledAlgorithmsTestCase(unittest.TestCase):
    """The PLL labels of a source are paired with what they name."""

    def test_pairs_each_shape_of_label(self) -> None:
        """A string, a trailing comment, a comment line, get_case."""
        source = (
            'from cubing_algs.cases import get_case\n'
            "algos = {'T-Perm': 'R U', 'Jb-Perm': get_case('PLL', 'Jb')}\n"
            "show('F R')  # Y-Perm\n"
            "show(get_case('PLL', 'H'), 'a title')  # H-Perm\n"
            '# Ua-Perm\n'
            "show('M2 U')\n"
            "show('PLL Z-Perm', 'R2 U')\n"
            '# Ub-Perm - three edges\n'
            "show(str(get_case('PLL', 'Ub').main_algorithm))\n"
            "show('PLL V-Perm', f\"z2 {get_case('PLL', 'V')} z2\")\n"
        )
        self.assertEqual(
            [
                (line, label, kind, text)
                for line, label, (_, kind, text) in labelled_algorithms(source)
            ],
            [
                (2, 'T', 'string', 'R U'),
                (2, 'Jb', 'get_case', 'PLL Jb'),
                (3, 'Y', 'string', 'F R'),
                (4, 'H', 'get_case', 'PLL H'),
                (5, 'Ua', 'string', 'M2 U'),
                (7, 'Z', 'string', 'R2 U'),
                (8, 'Ub', 'get_case', 'PLL Ub'),
                (10, 'V', 'get_case', 'PLL V'),
            ],
        )


class ExamplesPllLabelsTestCase(unittest.TestCase):
    """Each PLL named in an example is the case it shows."""

    def test_labels_name_the_case_shown(self) -> None:
        """A label is the case its moves solve, or get_case reads."""
        labels = [
            (path.name, *pair)
            for path in sorted(EXAMPLES.glob('*.py'))
            for pair in labelled_algorithms(path.read_text(encoding='utf-8'))
        ]
        self.assertTrue(labels, f'no PLL label found in {EXAMPLES}')
        for file, line, label, (_, kind, text) in labels:
            with self.subTest(file=file, line=line, label=label):
                if kind == 'get_case':
                    self.assertEqual(text, f'PLL {label}')
                else:
                    self.assertEqual(identify(text), label, text)

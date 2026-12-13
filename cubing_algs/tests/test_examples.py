"""The PLL cases named in the examples are the cases they show."""
import io
import re
import tokenize
import unittest
from ast import literal_eval
from pathlib import Path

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


def labelled_algorithms(source: str) -> list[tuple[int, str, str]]:
    """
    Pair each PLL label of an example with the algorithm it names.

    A label is a comment or a string holding ``<case>-Perm``. A comment
    after a string names that string, a comment alone on its line names
    the next string, a string label names the string that follows it.
    A label followed by ``get_case`` names a case read from the library:
    there is no copied algorithm to check, and the arguments of the call
    are no algorithms.

    Returns:
        The line of each label, the case it names and the algorithm.

    """
    pairs: list[tuple[int, str, str]] = []
    pending: tuple[int, str] | None = None
    last_string = (0, '')
    library_line = 0
    in_get_case = False
    previous = ''
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token in tokens:
        line = token.start[0]
        if previous == 'get_case' and token.string == '(':
            pending = None
            library_line = line
            in_get_case = True
        elif in_get_case:
            in_get_case = token.string != ')'
        elif token.type == tokenize.COMMENT:
            match = PLL_LABEL.search(token.string)
            if match is None or line == library_line:
                pass
            elif last_string[0] == line:
                pairs.append((line, match.group(1), last_string[1]))
            else:
                pending = (line, match.group(1))
        elif token.type == tokenize.STRING:
            value = str(literal_eval(token.string))
            last_string = (line, value)
            if pending is not None:
                pairs.append((*pending, value))
                pending = None
            match = PLL_LABEL.search(value)
            if match is not None:
                pending = (line, match.group(1))
        previous = token.string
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
            "show(get_case('PLL', 'H'))  # H-Perm\n"
            '# Ua-Perm\n'
            "show('M2 U')\n"
            "show('PLL Z-Perm', 'R2 U')\n"
        )
        self.assertEqual(
            labelled_algorithms(source),
            [
                (2, 'T', 'R U'),
                (3, 'Y', 'F R'),
                (5, 'Ua', 'M2 U'),
                (7, 'Z', 'R2 U'),
            ],
        )


class ExamplesPllLabelsTestCase(unittest.TestCase):
    """Each PLL named in an example is the case its algorithm solves."""

    def test_labels_name_the_case_solved(self) -> None:
        """Each labelled algorithm solves the case of its label."""
        self.assertTrue(EXAMPLES.is_dir(), EXAMPLES)
        for path in sorted(EXAMPLES.glob('*.py')):
            source = path.read_text(encoding='utf-8')
            for line, label, algorithm in labelled_algorithms(source):
                with self.subTest(file=path.name, line=line, label=label):
                    self.assertEqual(identify(algorithm), label, algorithm)

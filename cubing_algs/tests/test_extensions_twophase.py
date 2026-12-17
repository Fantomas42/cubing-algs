"""
Tests for the native two-phase solver.

The reference fixture was recorded from kociemba 1.2.1, the solver it
replaces, used as a black box: random cubes, short scrambles, single face
turns, the superflip, and pairs of random cubes for the pattern mode. The
classic search, the cube alone, gives the same first solutions; the
search with the rotations and the inverse gives other ones, shorter on
average.
"""
import json
import math
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import textwrap
import unittest
from pathlib import Path

from cubing_algs.extensions.rotate import rotate_moves
from cubing_algs.extensions.twophase import solve

FIXTURES = Path(__file__).parent / 'fixtures' / 'twophase_reference.json'
REFERENCE = json.loads(FIXTURES.read_text())['cases']

SOLVED = 'UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB'
SUPERFLIP = rotate_moves(
    SOLVED, "U R2 F B R B2 R U2 L B2 R U' D' R2 F R' L B2 U2 F2",
)
SCRAMBLED = rotate_moves(
    SOLVED, "D2 R' D' F2 B D R2 D2 R' F2 D' F2 U' B2 L2 U2 D R2 U",
)

MAX_LENGTH = 24

# The facelets of the four middle layer edge positions on F and B
SLICE_FACELETS = (21, 23, 48, 50)

PHASE2_MOVES = {
    'U', 'U2', "U'", 'D', 'D2', "D'", 'R2', 'F2', 'L2', 'B2',
}


def replace(facelets: str, changes: dict[int, str]) -> str:
    """
    Change some facelets of a cube.

    Returns:
        The facelets with the given positions replaced.

    """
    letters = list(facelets)
    for index, letter in changes.items():
        letters[index] = letter
    return ''.join(letters)


def swap(facelets: str, first: int, second: int) -> str:
    """
    Exchange two facelets of a cube.

    Returns:
        The facelets with the two positions exchanged.

    """
    return replace(
        facelets, {first: facelets[second], second: facelets[first]},
    )


def joined(phases: tuple[str, str]) -> str:
    """
    Join the two phases of a solution.

    Returns:
        The moves of both phases, separated by spaces.

    """
    return ' '.join(phase for phase in phases if phase)


def first_solution(
        source: str,
        destination: str,
        max_length: int = MAX_LENGTH,
        orientations: int = 1,
) -> tuple[str, str]:
    """
    Solve with no time budget and no target length.

    Returns:
        The two parts of the first solution of at most max_length moves.

    """
    return solve(
        source, destination, max_length, 0.0, max_length, orientations,
    )


def shortest_solution(
        source: str,
        destination: str,
        orientations: int = 1,
) -> tuple[str, str]:
    """
    Solve until no shorter solution can exist.

    Returns:
        The two parts of the shortest solution.

    """
    return solve(source, destination, MAX_LENGTH, math.inf, 0, orientations)


def length(phases: tuple[str, str]) -> int:
    """
    Count the moves of a solution.

    Returns:
        The number of moves of both parts.

    """
    return len(joined(phases).split())


def in_g1(facelets: str) -> bool:
    """
    Tell whether a cube is in G1 = <U, D, R2, F2, L2, B2>.

    Every U or D facelet is on the U or D face, which orients the corners
    and puts the U and D edges in their layers; the middle layer edges
    show their F or B facelet on F or B, which orients them.

    Returns:
        True when the cube is in G1.

    """
    up_down = facelets[0:9] + facelets[27:36]
    return (
        set(up_down) <= {'U', 'D'}
        and all(facelets[i] in {'F', 'B'} for i in SLICE_FACELETS)
    )


class TestReference(unittest.TestCase):
    """Same solutions as kociemba 1.2.1."""

    def test_reference_solutions(self) -> None:
        """Every recorded case gets the recorded solution."""
        for case in REFERENCE:
            expected = case['solution']
            if case['kind'] == 'solved':
                # 1.2.1 returned 13 moves here (muodov/kociemba#56)
                expected = ''
            with self.subTest(case['kind'], source=case['source']):
                phases = first_solution(
                    case['source'], case['destination'],
                )
                self.assertEqual(joined(phases), expected)

    def test_reference_covers_every_kind(self) -> None:
        """The fixture holds every kind of case."""
        kinds = {case['kind'] for case in REFERENCE}

        self.assertEqual(
            kinds, {'face', 'superflip', 'solved', 'random', 'short',
                    'pattern'},
        )


class TestSolutions(unittest.TestCase):
    """Solutions lead from the source to the destination."""

    def test_solutions_reach_the_destination(self) -> None:
        """Applied to the source, the solution gives the destination."""
        for case in REFERENCE[::10]:
            with self.subTest(case['kind'], source=case['source']):
                phases = first_solution(
                    case['source'], case['destination'],
                )
                self.assertEqual(
                    rotate_moves(case['source'], joined(phases)),
                    case['destination'],
                )

    def test_solved_to_solved(self) -> None:
        """A solved cube needs no move."""
        self.assertEqual(first_solution(SOLVED, SOLVED), ('', ''))

    def test_same_scrambled_cube(self) -> None:
        """A cube needs no move to reach itself."""
        self.assertEqual(
            first_solution(SCRAMBLED, SCRAMBLED), ('', ''),
        )

    def test_solved_cube_with_no_move_allowed(self) -> None:
        """A solved cube is solved with a max_length of 0."""
        self.assertEqual(first_solution(SOLVED, SOLVED, 0), ('', ''))

    def test_phase1_reaches_g1(self) -> None:
        """Phase 1 brings the cube into G1, phase 2 stays in it."""
        for case in REFERENCE[::10]:
            if case['source'] == case['destination']:
                continue
            with self.subTest(case['kind'], source=case['source']):
                phase1, phase2 = first_solution(
                    case['source'], SOLVED,
                )
                self.assertTrue(phase1)
                self.assertTrue(in_g1(rotate_moves(case['source'], phase1)))
                self.assertLessEqual(set(phase2.split()), PHASE2_MOVES)

    def test_phases_join_without_merge(self) -> None:
        """
        No move of phase 2 can merge with the last moves of phase 1.

        Phase 2 never starts on the face of the last move of phase 1, nor
        on its opposite face after a D, L or B move: U D is allowed,
        D U is not, as within each phase.
        """
        opposite = dict(zip('DLB', 'URF', strict=True))
        for case in REFERENCE[::10]:
            phase1, phase2 = first_solution(
                case['source'], case['destination'],
            )
            if not phase1 or not phase2:
                continue
            with self.subTest(case['kind'], source=case['source']):
                last = phase1.split()[-1][0]
                first = phase2.split()[0][0]
                self.assertNotIn(first, {last, opposite.get(last)})

    def test_deterministic(self) -> None:
        """Without a time budget, the same cube gets the same solution."""
        first = first_solution(SCRAMBLED, SOLVED)

        self.assertEqual(first_solution(SCRAMBLED, SOLVED), first)


class TestLimits(unittest.TestCase):
    """max_length and time_budget."""

    def test_max_length_is_respected(self) -> None:
        """No solution is longer than max_length."""
        for max_length in (20, 21, 22):
            with self.subTest(max_length=max_length):
                phases = first_solution(SCRAMBLED, SOLVED, max_length)
                self.assertLessEqual(len(joined(phases).split()), max_length)
                self.assertEqual(
                    rotate_moves(SCRAMBLED, joined(phases)), SOLVED,
                )

    def test_max_length_too_low(self) -> None:
        """A cube farther than max_length has no solution."""
        source = rotate_moves(SOLVED, "R U F' L")

        with self.assertRaises(ValueError) as context:
            first_solution(source, SOLVED, 3)

        self.assertEqual(context.exception.args, ('not-found', None))

    def test_no_move_allowed(self) -> None:
        """A scrambled cube has no solution of 0 moves."""
        with self.assertRaises(ValueError) as context:
            first_solution(SCRAMBLED, SOLVED, 0)

        self.assertEqual(context.exception.args, ('not-found', None))

    def test_time_budget_shortens(self) -> None:
        """A time budget gives a solution no longer than the first one."""
        first = first_solution(SCRAMBLED, SOLVED)
        improved = solve(SCRAMBLED, SOLVED, MAX_LENGTH, 0.2, 0, 1)

        self.assertLessEqual(
            len(joined(improved).split()), len(joined(first).split()),
        )
        self.assertEqual(rotate_moves(SCRAMBLED, joined(improved)), SOLVED)

    def test_time_budget_runs_out(self) -> None:
        """
        The search stops when the budget runs out.

        The superflip is 20 moves away: no solution of 19 moves exists,
        and the search would last for hours without a budget.
        """
        with self.assertRaises(ValueError) as context:
            solve(SUPERFLIP, SOLVED, 19, 0.05, 0, 1)

        self.assertEqual(context.exception.args, ('timeout', None))

    def test_invalid_arguments(self) -> None:
        """Out of range limits are refused."""
        for arguments in (
                (-1, 0.0, 0, 1), (31, 0.0, 0, 1), (MAX_LENGTH, -1.0, 0, 1),
                (MAX_LENGTH, math.nan, 0, 1), (MAX_LENGTH, 0.0, -1, 1),
                (MAX_LENGTH, 0.0, 31, 1), (MAX_LENGTH, 0.0, 0, 0),
                (MAX_LENGTH, 0.0, 0, 3),
        ):
            with (
                    self.subTest(arguments=arguments),
                    self.assertRaises(ValueError),
            ):
                solve(SCRAMBLED, SOLVED, *arguments)

    def test_wrong_types(self) -> None:
        """Facelets must be strings."""
        for source in (None, b'U' * 54, 54):
            with (
                    self.subTest(source=source),
                    self.assertRaises(TypeError),
            ):
                solve(source, SOLVED, MAX_LENGTH, 0.0, MAX_LENGTH, 1)  # type: ignore[arg-type]


class TestOrientations(unittest.TestCase):
    """The cube searched with its rotations and its inverse."""

    def test_solutions_reach_the_destination(self) -> None:
        """Applied to the source, every solution gives the destination."""
        for case in REFERENCE[::5]:
            with self.subTest(case['kind'], source=case['source']):
                phases = first_solution(
                    case['source'], case['destination'], orientations=6,
                )
                self.assertEqual(
                    rotate_moves(case['source'], joined(phases)),
                    case['destination'],
                )

    def test_shorter_on_average(self) -> None:
        """The solutions are shorter on average than the classic ones."""
        cases = [case for case in REFERENCE if case['kind'] == 'random']
        classic = sum(len(case['solution'].split()) for case in cases)
        oriented = sum(
            length(first_solution(
                case['source'], case['destination'], orientations=6,
            ))
            for case in cases
        )

        self.assertLess(oriented, classic)

    def test_max_length_is_respected(self) -> None:
        """No solution is longer than max_length."""
        for max_length in (19, 20, 21):
            with self.subTest(max_length=max_length):
                phases = first_solution(
                    SCRAMBLED, SOLVED, max_length, orientations=6,
                )
                self.assertLessEqual(length(phases), max_length)
                self.assertEqual(
                    rotate_moves(SCRAMBLED, joined(phases)), SOLVED,
                )

    def test_symmetric_cube(self) -> None:
        """The superflip looks the same in every orientation."""
        phases = first_solution(SUPERFLIP, SOLVED, orientations=6)

        self.assertEqual(rotate_moves(SUPERFLIP, joined(phases)), SOLVED)

    def test_phase2_limit_raised_on_a_long_search(self) -> None:
        """
        A cube far in phase 2 gets a longer phase 2 after a while.

        Every phase 1 of the superflip leaves more than 10 moves of
        phase 2: the limit of 10 makes the search try thousands of them,
        the raised limit ends it at once. The classic search keeps the
        limit of the Java package.
        """
        classic = first_solution(SUPERFLIP, SOLVED)
        oriented = first_solution(SUPERFLIP, SOLVED, orientations=6)

        self.assertLessEqual(length(('', classic[1])), 10)
        self.assertGreater(length(('', oriented[1])), 10)
        self.assertLessEqual(length(oriented), MAX_LENGTH)
        self.assertEqual(rotate_moves(SUPERFLIP, joined(oriented)), SOLVED)

    def test_solved_cube(self) -> None:
        """A solved cube needs no move."""
        self.assertEqual(
            first_solution(SOLVED, SOLVED, orientations=6), ('', ''),
        )

    def test_near_solved_cubes(self) -> None:
        """
        A cube a few moves away gets a solution as short.

        The first solution reaches G1 in the fewest moves, then accepts
        up to 10 moves of phase 2: B' U' D B got B U D, then 10 moves of
        phase 2 (muodov/kociemba#44). The search goes on for a budget of
        nodes after it, which finds the short one.
        """
        for moves, expected in (
                ("B' U' D B", 4), ("R B' F' R", 4), ("B' R' L F", 4),
                ("U' F' B' D", 4), ('U2 D2 L2', 3),
        ):
            source = rotate_moves(SOLVED, moves)
            with self.subTest(moves):
                phases = first_solution(source, SOLVED, orientations=6)
                self.assertEqual(length(phases), expected)
                self.assertEqual(rotate_moves(source, joined(phases)), SOLVED)

    def test_deterministic(self) -> None:
        """Without a time budget, the same cube gets the same solution."""
        first = first_solution(SCRAMBLED, SOLVED, orientations=6)

        self.assertEqual(
            first_solution(SCRAMBLED, SOLVED, orientations=6), first,
        )


class TestShortest(unittest.TestCase):
    """The search going on until no shorter solution can exist."""

    def test_both_searches_agree(self) -> None:
        """
        The classic and the oriented searches end on the same length.

        Both prove that no shorter solution exists, by different paths:
        a disagreement would show a solution missed by one of them.
        """
        for case in REFERENCE:
            if case['kind'] != 'short' or length(
                    (case['solution'], ''),
            ) > 10:
                continue
            with self.subTest(source=case['source']):
                classic = shortest_solution(case['source'], SOLVED)
                oriented = shortest_solution(
                    case['source'], SOLVED, orientations=6,
                )
                self.assertEqual(length(classic), length(oriented))
                self.assertLessEqual(
                    length(classic), length((case['solution'], '')),
                )
                self.assertEqual(
                    rotate_moves(case['source'], joined(oriented)), SOLVED,
                )

    def test_known_lengths(self) -> None:
        """Scrambles whose shortest solutions are known."""
        for moves, expected in (
                ('R', 1), ("U2 F'", 2), ("R U R' U'", 4),
                ("R U F' L D2", 5),
        ):
            source = rotate_moves(SOLVED, moves)
            for orientations in (1, 6):
                with self.subTest(moves, orientations=orientations):
                    self.assertEqual(
                        length(shortest_solution(
                            source, SOLVED, orientations,
                        )),
                        expected,
                    )

    def test_target_length_ends_the_search(self) -> None:
        """
        The search stops on a solution short enough.

        The classic search first finds 21 moves; reaching 18 would take
        minutes.
        """
        first = length(first_solution(SCRAMBLED, SOLVED))
        for target in (first, first - 1, first - 2):
            with self.subTest(target=target):
                phases = solve(SCRAMBLED, SOLVED, MAX_LENGTH, 0.0, target, 1)
                self.assertLessEqual(length(phases), target)
                self.assertEqual(
                    rotate_moves(SCRAMBLED, joined(phases)), SOLVED,
                )

    def test_target_above_max_length(self) -> None:
        """A target above max_length keeps the first solution."""
        self.assertEqual(
            solve(SCRAMBLED, SOLVED, 22, 0.0, MAX_LENGTH, 1),
            first_solution(SCRAMBLED, SOLVED, 22),
        )

    def test_time_budget_with_a_target(self) -> None:
        """The budget stops a search for a target out of reach."""
        phases = solve(SCRAMBLED, SOLVED, MAX_LENGTH, 0.05, 0, 6)

        self.assertEqual(rotate_moves(SCRAMBLED, joined(phases)), SOLVED)

    @unittest.skipIf(sys.platform == 'win32', 'SIGINT is a POSIX signal')
    def test_interrupted(self) -> None:
        """
        Ctrl-C stops a search that would last for hours.

        No solution of 19 moves exists for the superflip.
        """
        script = textwrap.dedent(f"""
            import math
            from cubing_algs.extensions.twophase import solve

            solve({ SOLVED !r}, { SOLVED !r}, 24, 0.0, 24, 1)
            try:
                print('searching', flush=True)
                solve({ SUPERFLIP !r}, { SOLVED !r}, 19, math.inf, 0, 6)
            except KeyboardInterrupt:
                print('interrupted', flush=True)
        """)
        with subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true]
                [sys.executable, '-c', script],
                stdout=subprocess.PIPE,
                text=True,
        ) as process:
            if process.stdout is None:
                self.fail('no output of the search')
            self.assertEqual(process.stdout.readline(), 'searching\n')
            process.send_signal(signal.SIGINT)
            output, _ = process.communicate(timeout=60)

        self.assertEqual(output, 'interrupted\n')
        self.assertEqual(process.returncode, 0)


class TestInvalidCubes(unittest.TestCase):
    """Each cube is checked, and the error names the cause and the side."""

    def test_invalid_cubes(self) -> None:
        """Every cause is detected on the source and the destination."""
        invalid = {
            'length': (
                SOLVED[:-1], f'{ SOLVED }U', '', f'É{ SOLVED[2:] }',
                'U' * 1000,
            ),
            'colors': (
                'U' * 54, replace(SOLVED, {0: 'R'}),
                replace(SOLVED, {0: 'X'}), replace(SOLVED, {0: '\0'}),
                replace(SOLVED, {0: 'É'}), replace(SOLVED, {0: '\udc80'}),
                SOLVED.lower(),
            ),
            'orientation': (rotate_moves(SOLVED, 'y'),),
            'edges': (swap(SOLVED, 10, 41),),
            'flip': (swap(SOLVED, 5, 10),),
            'corners': (swap(SOLVED, 20, 11),),
            'twist': (replace(SOLVED, {8: 'F', 9: 'U', 20: 'R'}),),
            'parity': (swap(swap(SOLVED, 5, 7), 10, 19),),
        }
        for cause, cubes in invalid.items():
            for cube in cubes:
                for side, source, destination in (
                        ('source', cube, SOLVED),
                        ('destination', SOLVED, cube),
                ):
                    with (
                            self.subTest(cause, side=side, cube=cube),
                            self.assertRaises(ValueError) as context,
                    ):
                        first_solution(source, destination)
                    self.assertEqual(
                        context.exception.args, (cause, side),
                    )

    def test_source_checked_first(self) -> None:
        """With both cubes invalid, the source is reported."""
        with self.assertRaises(ValueError) as context:
            first_solution('U' * 54, swap(SOLVED, 5, 10))

        self.assertEqual(context.exception.args, ('colors', 'source'))


class TestConcurrency(unittest.TestCase):
    """Concurrent solves, from the first call on."""

    def test_threads_from_a_fresh_interpreter(self) -> None:
        """
        Eight threads solve while the tables are being built.

        A fresh interpreter is needed for the first call to build the
        tables: in this process, another test already built them.
        """
        script = textwrap.dedent("""
            import json, sys
            from concurrent.futures import ThreadPoolExecutor
            from cubing_algs.extensions.twophase import solve

            cases = json.loads(sys.stdin.read())

            def run(case):
                return solve(case[0], case[1], 24, 0.0, 24, 1)

            with ThreadPoolExecutor(8) as pool:
                concurrent = list(pool.map(run, cases))
            sequential = [run(case) for case in cases]
            print(json.dumps([concurrent == sequential, sequential]))
        """)
        cases = [
            [case['source'], case['destination']] for case in REFERENCE[:64]
        ]

        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            [sys.executable, '-c', script],
            input=json.dumps(cases),
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        same, sequential = json.loads(result.stdout)

        self.assertTrue(same)
        self.assertEqual(
            [joined(tuple(phases)) for phases in sequential],
            [
                '' if case['kind'] == 'solved' else case['solution']
                for case in REFERENCE[:64]
            ],
        )

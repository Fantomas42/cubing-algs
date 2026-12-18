"""
Tests for the native search over a part of the pieces of a cube.

The lengths of its solutions are checked in test_solver_partial; here are
the limits, the signals, the threads and the arguments it refuses.
"""
import math
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import textwrap
import unittest
from concurrent.futures import ThreadPoolExecutor

from cubing_algs.extensions.partial import solve
from cubing_algs.solver import build_position_moves

EDGE_MOVES, CORNER_MOVES = build_position_moves()

# U, the first move, then R and its other turns
U, R, R2, R3 = 0, 3, 4, 5

# Every edge and every corner in place, each with one goal: solved
EDGES = tuple((2 * i, 1 << 2 * i) for i in range(12))
CORNERS = tuple((3 * i, 1 << 3 * i) for i in range(8))


def turn(
        moves: tuple[int, ...],
        table: bytes,
        pieces: tuple[tuple[int, int], ...],
) -> tuple[tuple[int, int], ...]:
    """
    Apply moves to pieces.

    Returns:
        The pieces moved, their goals unchanged.

    """
    turned = []
    for position, goals in pieces:
        reached = position
        for move in moves:
            reached = table[24 * move + reached]
        turned.append((reached, goals))
    return tuple(turned)


# Far from solved: U F2 D' L B' R2 U' F L2 D B2 R'
SCRAMBLE = (0, 7, 11, 12, 17, 4, 2, 6, 13, 9, 16, 5)
FAR_EDGES = turn(SCRAMBLE, EDGE_MOVES, EDGES)
FAR_CORNERS = turn(SCRAMBLE, CORNER_MOVES, CORNERS)


class SolveTestCase(unittest.TestCase):
    """Solutions of the native search."""

    def test_position_moves(self) -> None:
        """Test that each move is a permutation of the positions."""
        for table in (EDGE_MOVES, CORNER_MOVES):
            self.assertEqual(len(table), 18 * 24)
            for move in range(18):
                with self.subTest(move=move):
                    self.assertEqual(
                        sorted(table[24 * move:24 * (move + 1)]),
                        list(range(24)),
                    )

    def test_any_number_of_pieces(self) -> None:
        """Test one move on every number of edges and corners."""
        edges = turn((R,), EDGE_MOVES, EDGES[::-1])
        corners = turn((R,), CORNER_MOVES, CORNERS[::-1])
        for edge_count in range(13):
            for corner_count in range(0, 9, 1 + edge_count // 4):
                some_edges = edges[:edge_count]
                some_corners = corners[:corner_count]
                moved = any(
                    not goals >> position & 1
                    for position, goals in some_edges + some_corners
                )
                with self.subTest(edges=edge_count, corners=corner_count):
                    solution = solve(
                        EDGE_MOVES, CORNER_MOVES, some_edges, some_corners,
                        30, 0.0, 0,
                    )
                    self.assertEqual(len(solution), int(moved))
                    for table, pieces in (
                            (EDGE_MOVES, some_edges),
                            (CORNER_MOVES, some_corners),
                    ):
                        for position, goals in turn(
                                solution, table, pieces,
                        ):
                            self.assertTrue(goals >> position & 1)

    def test_whole_cube(self) -> None:
        """Test that a whole cube gets its only solution of a length."""
        scramble = (U, R, 7)

        self.assertEqual(
            solve(
                EDGE_MOVES, CORNER_MOVES,
                turn(scramble, EDGE_MOVES, EDGES),
                turn(scramble, CORNER_MOVES, CORNERS),
                30, math.inf, 0,
            ),
            (7, R3, 2),
        )

    def test_max_length(self) -> None:
        """Test that no longer solution is returned."""
        edges = turn((U, R), EDGE_MOVES, EDGES)

        with self.assertRaises(ValueError) as context:
            solve(EDGE_MOVES, CORNER_MOVES, edges, (), 1, 0.0, 0)

        self.assertEqual(context.exception.args, ('not-found',))

    def test_piece_without_goal(self) -> None:
        """Test that a piece allowed nowhere has no solution."""
        with self.assertRaises(ValueError) as context:
            solve(EDGE_MOVES, CORNER_MOVES, ((0, 0),), (), 30, 0.0, 0)

        self.assertEqual(context.exception.args, ('not-found',))

    def test_budgets(self) -> None:
        """Test that each budget ends the search."""
        for time_budget, node_limit in ((0.02, 0), (0.0, 100_000)):
            with (
                    self.subTest(time=time_budget, nodes=node_limit),
                    self.assertRaises(ValueError) as context,
            ):
                solve(
                    EDGE_MOVES, CORNER_MOVES, FAR_EDGES, FAR_CORNERS,
                    30, time_budget, node_limit,
                )
            self.assertEqual(context.exception.args, ('timeout',))

    def test_threads(self) -> None:
        """Test that concurrent searches do not mix."""
        cases = [
            turn(SCRAMBLE[:length], EDGE_MOVES, EDGES[:6])
            for length in range(8)
        ] * 2

        def run(edges: tuple[tuple[int, int], ...]) -> tuple[int, ...]:
            """
            Solve one case.

            Returns:
                Its solution.

            """
            return solve(EDGE_MOVES, CORNER_MOVES, edges, (), 30, 0.0, 0)

        with ThreadPoolExecutor(4) as pool:
            concurrent = list(pool.map(run, cases))

        self.assertEqual(concurrent, [run(case) for case in cases])

    @unittest.skipIf(sys.platform == 'win32', 'SIGINT is a POSIX signal')
    def test_interrupted(self) -> None:
        """Test that Ctrl-C stops a search without limit."""
        script = textwrap.dedent(f"""
            import math
            from cubing_algs.extensions.partial import solve
            from cubing_algs.solver import build_position_moves

            try:
                print('searching', flush=True)
                solve(
                    *build_position_moves(), { FAR_EDGES }, { FAR_CORNERS },
                    30, math.inf, 0,
                )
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


class ArgumentsTestCase(unittest.TestCase):
    """Arguments the native search refuses instead of reading past them."""

    def test_invalid_values(self) -> None:
        """Test that values out of range raise ValueError."""
        tables = (EDGE_MOVES, CORNER_MOVES)
        for name, arguments in {
                'short moves': (EDGE_MOVES[:-1], CORNER_MOVES, (), (),
                                30, 0.0, 0),
                'no corner moves': (EDGE_MOVES, b'', (), (), 30, 0.0, 0),
                'position of a move': (bytes([24]) * 432, CORNER_MOVES,
                                       (), (), 30, 0.0, 0),
                'position of a piece': (*tables, ((24, 1),), (),
                                        30, 0.0, 0),
                'negative position': (*tables, (), ((-1, 1),),
                                      30, 0.0, 0),
                'goal': (*tables, ((0, 1 << 24),), (), 30, 0.0, 0),
                'edges': (*tables, (*EDGES, EDGES[0]), (), 30, 0.0, 0),
                'corners': (*tables, (), (*CORNERS, CORNERS[0]),
                            30, 0.0, 0),
                'negative length': (*tables, (), (), -1, 0.0, 0),
                'length': (*tables, (), (), 31, 0.0, 0),
                'negative time': (*tables, (), (), 30, -1.0, 0),
                'nan time': (*tables, (), (), 30, math.nan, 0),
        }.items():
            with self.subTest(name), self.assertRaises(ValueError):
                solve(*arguments)

    def test_invalid_types(self) -> None:
        """Test that pieces of another type raise TypeError."""
        for pieces in (((1,),), (1,), (('a', 1),), [(0, 1)]):
            with self.subTest(pieces=pieces), self.assertRaises(TypeError):
                solve(
                    EDGE_MOVES, CORNER_MOVES,
                    pieces,  # type: ignore[arg-type]
                    (), 30, 0.0, 0,
                )

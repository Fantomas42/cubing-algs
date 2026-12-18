"""
Benchmarks of the two-phase solver, and of the partial one.

The first solve of a process builds the tables in memory: it is measured
in a fresh interpreter, next to the same interpreter that only imports
the package, the difference being the time of the tables. The other
solves run once the tables are built. The cubes are written out in full
so that saved runs stay comparable. Run them with:

    pytest benchmarks --no-cov --benchmark-autosave
    pytest benchmarks --no-cov --benchmark-compare
"""
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from cubing_algs.masks import CROSS_BOTTOM_MASK
from cubing_algs.masks import F2L_FR_MASK
from cubing_algs.masks import F2L_MASK
from cubing_algs.masks import union_masks
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.solver import facelets_to_facelets_algorithm
from cubing_algs.solver import facelets_to_facelets_partial
from cubing_algs.solver import facelets_to_facelets_phases

# Facelets of "D2 R' D' F2 B D R2 D2 R' F2 D' F2 U' B2 L2 U2 D R2 U"
SCRAMBLED = 'RRDBUULDFRLBURFDRUUFDLFBDDLLLBFDFUDFURFRLBBLFRDBUBURBL'

# Facelets of "U R2 F B R B2 R U2 L B2 R U' D' R2 F R' L B2 U2 F2"
SUPERFLIP = 'UBULURUFURURFRBRDRFUFLFRFDFDFDLDRDBDLULBLFLDLBUBRBLBDB'

# Facelets of "F U2 L2 B2 D' R' U B D L2 B D L2 D2 L' D L' U R D"
PATTERN = 'DRBFUUDDRBLLRRRDDFLBDUFDRBRULFRDLFUUBDFFLBRBBUFLUBLLFU'

# Twelve random cubes, from scrambles of the package scrambler: one cube
# can be far easier or harder than the average
RANDOM = (
    'UDRLULDRDFFDDRBUULLFRLFRBBLURFDDRUFBRBFBLURFLBLFUBDDUB',
    'ULFFURLUBUDLBRUFUBDBLDFRDFRRDULDLRBUFUBFLBFFBDDLRBRRLD',
    'RLBFUFURUBRDDRLFRBRBRLFBFRDDURBDDFLLBDFULDUULLFDBBFUUL',
    'RRLLUUURLUBDDRRFUUBBFLFBRDRBFUFDFDUBDBRDLULLDFFFDBLLRB',
    'BRDDUFDRDLULRRLFDBRBFDFFFUURLLLDFUBUUBBFLRFBDBULDBLRUR',
    'DBBFUBFRFDDLLRULRBUFLRFFDUFBBULDDBFUFDRRLBRDLULRLBURUD',
    'UDRFUFRBURUDLRUFFDUUFDFUULLLBDDDLDFLFDBBLBRLBBRLRBRBRF',
    'FLUBUDUDRFFRDRLBFLLRUBFLLLRDFDRDRFBDLDBFLUDUBBBUUBUFRR',
    'LUFFUURUDFLLBRLRBLFBRLFDBFDRDBBDRBRFDUURLDLLUDRBFBFUDU',
    'RLFFUDDDBUBUBRLDRRFRLBFLDFBLRRFDULDBFLRBLRBUFLDUUBUUFD',
    'URDUUDLLURFLRRUDFLBBFDFDRURBRFLDRLFDBFUBLLFUDBBRBBDFLU',
    'LFBUUFDDLDLRRRFFLUFLBBFUUFRFUURDBLDRFLRRLUUDLDRDDBBBBB',
)

CUBES = {
    'scrambled': (SCRAMBLED, SOLVED_FACELETS_3x3x3),
    'superflip': (SUPERFLIP, SOLVED_FACELETS_3x3x3),
    'pattern': (SCRAMBLED, PATTERN),
}

# Known in part: the F2L goes past its budget, up to the two phases
PARTIAL_MASKS = {
    'cross': CROSS_BOTTOM_MASK,
    'x_cross': union_masks(CROSS_BOTTOM_MASK, F2L_FR_MASK),
    'f2l': F2L_MASK,
}

FIRST_SOLVE = (
    'from cubing_algs.solver import facelets_to_facelets_algorithm; '
    f'facelets_to_facelets_algorithm({ SCRAMBLED !r}, '
    f'{ SOLVED_FACELETS_3x3x3 !r})'
)

IMPORT_ONLY = 'import cubing_algs.solver'


def run_interpreter(code: str) -> None:
    """Run code in a fresh interpreter."""
    subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
        [sys.executable, '-c', code], check=True,
    )


def test_first_solve(benchmark: BenchmarkFixture) -> None:
    """A fresh interpreter importing the package and solving once."""
    benchmark.pedantic(run_interpreter, args=(FIRST_SOLVE,), rounds=5)


def test_import_only(benchmark: BenchmarkFixture) -> None:
    """A fresh interpreter importing the package, the baseline."""
    benchmark.pedantic(run_interpreter, args=(IMPORT_ONLY,), rounds=5)


@pytest.mark.parametrize('cube', ['scrambled', 'superflip', 'pattern'])
def test_solve(benchmark: BenchmarkFixture, cube: str) -> None:
    """The first solution of a cube, once the tables are built."""
    source, destination = CUBES[cube]
    facelets_to_facelets_algorithm(source, destination)

    benchmark(facelets_to_facelets_algorithm, source, destination)


def solve_all(cubes: tuple[str, ...]) -> None:
    """Solve cubes one after the other."""
    for cube in cubes:
        facelets_to_facelets_algorithm(cube, SOLVED_FACELETS_3x3x3)


def test_solve_random(benchmark: BenchmarkFixture) -> None:
    """The first solutions of twelve random cubes."""
    solve_all(RANDOM[:1])

    benchmark(solve_all, RANDOM)


def test_solve_phases(benchmark: BenchmarkFixture) -> None:
    """The first solution of the classic search, the cube alone."""
    facelets_to_facelets_phases(SCRAMBLED, SOLVED_FACELETS_3x3x3)

    benchmark(facelets_to_facelets_phases, SCRAMBLED, SOLVED_FACELETS_3x3x3)


def test_solve_time_budget(benchmark: BenchmarkFixture) -> None:
    """Shortening the solution of a cube for 50 ms."""
    facelets_to_facelets_algorithm(SCRAMBLED, SOLVED_FACELETS_3x3x3)

    benchmark.pedantic(
        facelets_to_facelets_algorithm,
        args=(SCRAMBLED, SOLVED_FACELETS_3x3x3),
        kwargs={'time_budget': 0.05},
        rounds=10,
    )


@pytest.mark.parametrize('mask', ['cross', 'x_cross', 'f2l'])
def test_solve_partial(benchmark: BenchmarkFixture, mask: str) -> None:
    """A scrambled cube to a solved one known in part."""
    goal = ''.join(
        facelet if bit == '1' else '?'
        for facelet, bit in zip(
            SOLVED_FACELETS_3x3x3, PARTIAL_MASKS[mask], strict=True,
        )
    )
    facelets_to_facelets_partial(SCRAMBLED, goal)

    benchmark(facelets_to_facelets_partial, SCRAMBLED, goal)

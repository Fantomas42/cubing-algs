# ruff: file-ignore[print]
"""Demonstrate algorithm visualization with different display options."""
from cubing_algs.cases import get_case
from cubing_algs.parsing import parse_moves


def show_algorithm(name: str, algorithm: str, **kw: object) -> None:
    """
    Display algorithm visualization with optional parameters.

    Args:
        name: Name of the algorithm.
        algorithm: Move sequence string.
        **kw: Additional keyword arguments passed to show method.

    """
    algo = parse_moves(algorithm)

    print(f'{ name }: { algo.highlight() }')

    algo.show(**kw)  # type: ignore[arg-type]


show_algorithm(
    'Sexy Move',
    "R U R' U'",
)
show_algorithm(
    'Sexy Move y',
    "y R U R' U' y'",
)
show_algorithm(
    'Sexy Move z2',
    "z2 R U R' U' z2",
)
show_algorithm(
    'PLL T-Perm',
    f"z2 {get_case('PLL', 'T').main_algorithm} z2",
    mode='pll',
)
show_algorithm(
    'OLL 21 H',
    "z2 F R U R' U' R U R' U' R U R' U' F' z2",
    mode='oll',
)
show_algorithm(
    '4x4x4 Cube',
    "R U 2R' 2U'",
    size=4,
)
show_algorithm(
    '5x5x5 cube',
    'M2 S2 E2',
    size=5,
)

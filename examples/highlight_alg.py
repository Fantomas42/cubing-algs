# ruff: file-ignore[print]
"""Display an algorithm with its syntax highlighted."""
import argparse

from cubing_algs.display.highlight import TRIGGER_INKS
from cubing_algs.display.highlight import find_triggers
from cubing_algs.display.highlight import highlight_notation
from cubing_algs.parsing import parse_moves
from cubing_algs.structure import Structure
from cubing_algs.structure import compute_structure
from cubing_algs.triggers import TriggerMatch

RESET = '\x1b[0m'
BOLD = '\x1b[1m'
DIM = '\x1b[2m'

FG_GREY = '\x1b[38;5;244m'
FG_WHITE = '\x1b[38;5;255m'

STRUCTURE_COLORS = {
    'commutator': '\x1b[38;5;203m',  # salmon red
    'conjugate': '\x1b[38;5;75m',    # steel blue
}


def render_legend(matches: list[TriggerMatch]) -> None:
    """Print a legend of detected triggers with their categories."""
    seen: dict[tuple[str, str], TriggerMatch] = {}
    for match in matches:
        kind = match.variation.kind.value if match.variation else ''
        seen.setdefault((match.pattern.name, kind), match)

    if not seen:
        return

    print(f'\n{FG_GREY}Triggers:{RESET}')
    for (name, kind), match in seen.items():
        label = f'{TRIGGER_INKS[name]}{name}{RESET}'
        category = f'{FG_GREY}[{match.pattern.category}]{RESET}'
        moves_display = f'{DIM}{match.matched_moves}{RESET}'
        variation = f' {FG_GREY}({kind}){RESET}' if kind else ''
        print(f'  {label} {category}  {moves_display}{variation}')


def render_structure_line(structures: list[Structure]) -> str:
    """
    Return a one-line summary of the detected top-level structures.

    Returns:
        Human-readable classification string.

    """
    if not structures:
        return f'{FG_GREY}none{RESET}'
    parts: list[str] = []
    for structure in structures:
        classification = structure.classification or structure.type
        color = STRUCTURE_COLORS.get(structure.type, FG_WHITE)
        parts.append(f'{color}{BOLD}{classification}{RESET}')
    return f'{FG_GREY},{RESET} '.join(parts)


def show_highlighted(algorithm_str: str) -> None:
    """Parse and display an algorithm with trigger patterns highlighted."""
    algo = parse_moves(algorithm_str)
    matches = find_triggers(algo)
    covered = sum(match.length for match in matches)
    move_count = sum(not move.is_pause for move in algo)

    structure_data = compute_structure(algo)
    rendered_structure = highlight_notation(structure_data.compressed)
    structure_summary = render_structure_line(structure_data.structures)

    print(f'{FG_GREY}Algorithm:{RESET} {FG_WHITE}{BOLD}{algorithm_str}{RESET}')
    print(f'{FG_GREY}Moves:    {RESET} {move_count}')
    print(f'{FG_GREY}Triggers: {RESET} {len(matches)}')
    print(f'{FG_GREY}Coverage: {RESET} {covered}/{move_count} moves')
    print(f'{FG_GREY}Structure:{RESET} {structure_summary}')
    print()
    print(f'  {algo.highlight()}')
    print(f'  {rendered_structure}')

    render_legend(matches)
    print()


def main() -> None:
    """Parse arguments and display algorithms with trigger highlighting."""
    parser = argparse.ArgumentParser(
        description=(
            'Display algorithms with highlighted '
            'trigger patterns and structure.'
        ),
        epilog=(
            'Examples:\n'
            "  python highlight_alg.py \"R U R' U'\"\n"
            "  python highlight_alg.py \"R U R' U' R' F R F'\""
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        'algorithms',
        nargs='*',
        metavar='ALG',
        help='Algorithm(s) to display. Uses built-in examples if none given.',
    )
    args = parser.parse_args()

    algorithms = args.algorithms or [
        # Simple
        "R U R'",
        "R U R' U'",
        "R U2 R'",
        "F R U R' U' F'",
        # Medium
        "R' U' R U' R' U2 R",
        "R U R' U R U2 R'",
        "R U R' U' R' F R F'",
        # Long — PLL and OLL
        "R U R' U' R' F R2 U' R' U' R U R' F'",
        "R U R' F' R U R' U' R' F R2 U' R'",
        "R2 U R U R' U' R' U' R' U R'",
        "F R U' R' U' R U R' F' R U R' U' R' F R F'",
        "R' U2 R U2 R' F R U R' U' R' F' R2",
        "F R U R' U' R U R' U' R U R' U' F'",
        'M2 U M2 U2 M2 U M2',
        # Notations highlighted as they are written
        "r U r' U' r' F r F'",  # SiGN
        "R U R' . U' R' F R F'",  # pause
        "R@0 U@150 R'@300 U'@450 R'@600 F@750 R@900 F'@1050",  # timed
    ]

    for alg in algorithms:
        show_highlighted(alg)


if __name__ == '__main__':
    main()

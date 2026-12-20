# ruff: file-ignore[print]
"""Demonstrate all available visual effects for cube display."""
from cubing_algs.display.effects import EFFECTS
from cubing_algs.vcube import VCube


def show_cube_effect(effect_name: str) -> None:
    """
    Display cube visualization with a specific visual effect.

    Args:
        effect_name: Name of the effect to apply.

    """
    print(effect_name.upper())
    print('=' * len(effect_name))

    print('\nInitial:')

    cube = VCube()
    cube.show(
        effect=effect_name,
    )

    print('\nMoved:')

    cube.rotate("F R U D L B R2 F' D2 B'")
    cube.show(
        effect=effect_name,
    )

    print()


for effect in EFFECTS:
    show_cube_effect(effect)

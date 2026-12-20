# ruff: file-ignore[print]
"""Demonstrate emoji facelet display mode for cube visualization."""
from cubing_algs.annotations import CubeFacelets
from cubing_algs.annotations import CubeMask
from cubing_algs.display.masks import F2L_DISPLAY_MASK
from cubing_algs.display.masks import OLL_DISPLAY_MASK
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.vcube import VCube


def facelets_masked(state: CubeFacelets, mask: CubeMask) -> CubeMask:
    """
    Mask facelets.

    Returns:
      A state masked.

    """
    masked = []
    for i, m in enumerate(mask):
        if m == '1':
            masked.append(state[i])
        else:
            masked.append('-')

    return ''.join(masked)


c = VCube()

c.rotate("R U R' U' L F L' F' z2 F U F' R' F R U' R' F' R z2")

c_hidden = VCube(
    facelets_masked(SOLVED_FACELETS_3x3x3, F2L_DISPLAY_MASK),
    check=False,
)

c_hidden.rotate("R U R' U' L F L' F' z2 F U F' R' F R U' R' F' R z2")

print('Before:')
c.show()
print()
c.show(layout='linear')
print()
c.show(layout='linear', mask=OLL_DISPLAY_MASK)
print()
c_hidden.show(layout='linear')


print('After:')
c.show(facelet='emoji')
print()
c.show(layout='linear', facelet='emoji')
print()
c.show(layout='linear', mask=OLL_DISPLAY_MASK, facelet='emoji')
print()
c_hidden.show(layout='linear', facelet='emoji')

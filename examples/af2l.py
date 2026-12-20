# ruff: file-ignore[print]
"""Demonstrate AF2L (Advanced F2L) visualization with special cases."""
from cubing_algs.vcube import VCube

c = VCube()

c.rotate("z2 B' U' B F U F' U2")

print('Before:')
c.show()

print('After:')
c.show(mode='af2l')


print('Special case #1')

c = VCube()
c.rotate("z2 L2 B L B' L B U B'")
c.show(mode='af2l')


print('Special case #2')

c = VCube()
c.rotate("z2 R' U2 R U' R' F R F'")
c.show(mode='af2l')

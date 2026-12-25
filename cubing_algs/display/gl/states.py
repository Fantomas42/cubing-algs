"""
The words OpenGL is driven with, as numbers.

They are the ones moderngl hands over, written here for the renderer to
name them where moderngl is not installed: a page drawing a cube in a
browser is recorded without any GPU.

Pure Python, no external dependency.
"""

# What is turned on while something is drawn.
NOTHING = 0
BLEND = 1
DEPTH_TEST = 2
CULL_FACE = 4

# What two colors are multiplied by before they are added.
ONE = 1
SRC_ALPHA = 0x0302
ONE_MINUS_SRC_ALPHA = 0x0303

# What vertices are put together as.
LINES = 1
TRIANGLES = 4
TRIANGLE_STRIP = 5

# How a texture is read between its texels.
NEAREST = 0x2600
LINEAR = 0x2601
LINEAR_MIPMAP_LINEAR = 0x2703

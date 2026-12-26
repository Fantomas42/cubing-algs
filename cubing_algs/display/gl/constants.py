"""
Constants of the GPU rendering backend.

The few readings written against them live here too, next to what they
read: the list of shortcuts a window is described by among them. This
module is the floor every other one of the backend already imports, so a
helper standing on a constant alone is defined once here rather than
twice above it.
"""
import math
import sys
from typing import TYPE_CHECKING
from typing import NamedTuple

from cubing_algs.display import look
from cubing_algs.display.options import DEFAULT_SHAPE
from cubing_algs.display.options import SHAPES

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable
    from collections.abc import Iterable
    from collections.abc import Iterator

# How the light falls lives beside the options, which name it without
# loading the backend. Read from here as well, where it was first written
# and where the backend and its consumers import it from.
CLASSIC_LOOK = look.CLASSIC_LOOK
CORE_COLOR = look.CORE_COLOR
DEFAULT_LOOK = look.DEFAULT_LOOK
RENDER_SAMPLES = look.RENDER_SAMPLES
STUDIO_LOOK = look.STUDIO_LOOK
Look = look.Look
blended = look.blended
lerp = look.lerp

# Minimum OpenGL version required by the shaders, as a version code
# (3.3 core). Chosen because it is the lowest version supporting
# instanced rendering everywhere we care about.
GL_VERSION_REQUIRED = 330

# Backends tried in order when creating a standalone (headless) context.
# ``None`` lets moderngl pick its own default for the platform.
STANDALONE_BACKENDS: tuple[str | None, ...] = (None, 'egl')

# OpenGL libraries tried in order when attaching to a window context.
# ``None`` lets moderngl load its own default, ``libGL.so`` , which only
# ships with the development package of Mesa. The versioned name is
# always there, so it is worth a second try before giving up.
WINDOW_LIBRARIES: tuple[str | None, ...] = (None, 'libGL.so.1')

# glcontext, the loader behind moderngl, can only attach to a context
# through GLX or WGL: it has no way to detect a Wayland one. On a
# Wayland session (WAYLAND_DISPLAY set, or XDG_SESSION_TYPE=wayland, the
# one pyGLFW reads), glfw is therefore asked for its X11 variant, which
# goes through XWayland. Set PYGLFW_LIBRARY_VARIANT yourself to override.
GLFW_VARIANT_ENVIRONMENT = 'PYGLFW_LIBRARY_VARIANT'
GLFW_VARIANT_FALLBACK = 'x11'

# pyGLFW reads that variant once, when it is first imported. A caller
# importing glfw before the backend had a say locks the Wayland one in,
# and every window then holds a context nobody can attach to. Saying so
# plainly is the whole cure: nothing can be done about it afterwards.
GLFW_WAYLAND_LOCKED = (
    'glfw is running on Wayland, which moderngl cannot attach to.\n'
    'pyGLFW chooses its variant when it is first imported, and something '
    'imported it before cubing_algs could ask for the X11 one.\n'
    f'Set { GLFW_VARIANT_ENVIRONMENT }={ GLFW_VARIANT_FALLBACK } in the '
    'environment, or import cubing_algs.display.gl before glfw.'
)

# What a window manager is told when a window asks not to take the
# keyboard as it is mapped. The glfw hint stops glfw from *asking* for
# the focus, and that is all it can do: on X11 the show is an
# ``XMapWindow`` and the window manager focuses a freshly mapped window
# by itself. EWMH says a _NET_WM_USER_TIME of zero means the window is
# not to be activated on map, and that is the other half of the hint -
# without it, a window shown again lands in front of the keyboard
# whatever the hint says.
X11_LIBRARY = 'libX11.so.6'
X11_USER_TIME_ATOM = b'_NET_WM_USER_TIME'

# The three constants of Xlib the property is written with: the type it
# is declared as, the width of one of its values in bits, and the mode
# that replaces whatever was there. They are spelled out rather than
# read from a binding, ctypes being the whole of what is used here.
X11_CARDINAL = 6
X11_FORMAT_32 = 32
X11_PROPERTY_REPLACE = 0

# Angle of a single quarter turn, in radians.
QUARTER_TURN = math.pi / 2

# Axis every base move turns around, and the sign of a clockwise
# quarter turn around it. The axes are the ones of the grid of
# geometry.py: 0 runs from L to R, 1 from D to U, 2 from B to F.
#
# A move is called clockwise as seen from its own face, so a face
# sitting at the positive end of its axis turns the negative way of the
# right hand rule, and the one facing it turns the other way. The
# slices follow the face they are named after: M follows L, E follows
# D, S follows F, and the three rotations follow R, U and F.
MOVE_TURNS: dict[str, tuple[int, int]] = {
    'R': (0, -1), 'L': (0, 1), 'M': (0, 1), 'x': (0, -1),
    'U': (1, -1), 'D': (1, 1), 'E': (1, 1), 'y': (1, -1),
    'F': (2, -1), 'B': (2, 1), 'S': (2, -1), 'z': (2, -1),
}

# Default square size, in pixels, of an offscreen render.
RENDER_SIZE = 512

# The longest side of a poster, in pixels: the light of one takes some 50
# bytes a pixel, 3 GiB at that size, on a GPU sharing the memory of the
# machine or drawing its desktop.
POSTER_LIMIT = 8192

# How long a single quarter turn of an animation lasts, in seconds. Fast
# enough to read as a turn rather than as a slideshow, slow enough to
# follow.
MOVE_DURATION = 0.28

# Floor of the duration of a turn, in seconds: what a move keeps when
# the dates it carries would have it shorter still. Below it a turn is
# no longer read as one, and a burst of moves stamped at the very same
# moment would flash by.
MINIMUM_MOVE_DURATION = 0.06

# How long a pause holds the cube still, in seconds. A pause says a
# hesitation, so it is given the time one takes rather than none at all.
# It is a beat, not a rule: what follows a pause starts at the later of
# that beat and its own date, so a rest a stream already carries in its
# timestamps is never shortened by it.
PAUSE_DURATION = 1.0

# A timestamp of the notation, and of any producer stamping what it
# sends, is written in milliseconds where a clock of the backend counts
# in seconds.
MILLISECONDS = 1000.0

# What a move arriving from a producer is aged by before anything is
# measured, in seconds. It is the one part of a delay no arithmetic can
# recover - the minimum cost of a link hides inside the offset of two
# clocks that share no origin - so it is stated rather than computed,
# and a consumer knowing its own link is what argues with it.
MOVE_LEAD = 0.05

# How many arrivals the offset of two clocks is read on. The smallest
# delay observed over them is the best reading there is, and the window
# is what lets it be forgotten: a lucky packet would otherwise hold the
# offset down for the whole session and report every later move as late.
# Sixty four moves is several seconds of solving, far under the drift of
# a quartz over that span.
CLOCK_SPAN = 64

# What a half turn multiplies that duration by. Given the same beat as a
# quarter turn it covers twice the angle, hence goes twice as fast, which
# reads as a jolt in the middle of an algorithm. Doubling the beat is the
# other extreme: a hand does not take twice as long to flick a face round
# twice. This sits between the two, nearer the hand.
HALF_TURN_FACTOR = 1.4

# Frames rendered per second of animation. Twenty five is where a GIF
# stops flickering without doubling the weight of the file.
FRAME_RATE = 25.0

# How far something turns between two of the moments a blurred image is
# made of, in radians: four pixels along the outline of a cube drawn at
# 512 pixels, which is where they stop being told apart.
SHUTTER_STEP = math.radians(1.0)

# The most moments an image is made of, in a file and in a window, where
# there is another image to draw before the next refresh: each of them is
# drawn as a whole image is, and one with a ground, a halo or ink costs two
# or three times a plain one.
SHUTTER_STEPS = 24
WINDOW_SHUTTER_STEPS = 4
STAGED_SHUTTER_STEPS = 2

# How many times an animation plays: zero loops forever, as a GIF of an
# algorithm is meant to.
ANIMATION_LOOP = 0

# The highest number of times a file can say, which a GIF holds on two
# bytes.
LOOP_LIMIT = 65535

# How long the state an animation starts from and the one it ends on are
# held, in seconds. An animation shows each of them for a single frame,
# forty milliseconds at twenty five images per second: the two states
# carrying the information, the case to recognize and what the algorithm
# leads to, then go by without ever being seen.
HOLD_START = 1.0
HOLD_END = 1.0

# Channels of a pixel the backend reads and writes: RGBA, the alpha
# channel being what keeps the background of a render transparent. The
# framebuffer it is read from and the PNG it is written to count them
# the same way.
COLOR_CHANNELS = 4

# Color the framebuffer is cleared with, the alpha channel included:
# fully transparent, as the SVG backend leaves its background empty.
BACKGROUND_COLOR: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

# Radius of the bounding sphere of the cube, whose body spans
# [-1, 1] on each axis whatever its size, as in display/image.py.
BOUNDING_RADIUS = math.sqrt(3)

# Shape of a cubie, as fractions of its own half extent, so that a cube
# keeps the same proportions whatever its size.

# Space left between two neighbouring cubies, which is what draws the
# black grooves running across the cube.
CUBIE_GAP = 0.04

# Width of the chamfer cutting the edges and the corners of a cubie.
CUBIE_BEVEL = 0.12

# Inset of a sticker from the border of the beveled face it sits on.
STICKER_MARGIN = 0.08

# The same pieces, their edges rounded rather than cut: a tighter gap,
# and the radius of the rounding. A radius wide enough to catch the light
# on its own is what makes a piece read as molded.
ROUNDED_GAP = 0.015
ROUNDING = DEFAULT_SHAPE.rounding

# The gap of the pieces made of light: seen through one another, they are
# only told apart when they stand apart.
LIGHT_GAP = 0.14

# How much of a picture a cube takes when a halo spills around it: past
# this share, the border of the image cuts light one can see.
HALO_FILL = 0.84

# The same when trails run around it.
TRAIL_FILL = 0.76

# The same for trails alone, measured on the cube which is not drawn.
FINGERPRINT_FILL = 0.76

# How many times the arc between a face and the edge it rounds into is
# cut. Its normals are interpolated, so this only decides how smooth the
# silhouette is: at two, a chord misses its circle by a third of a pixel
# on an image of a thousand. A third step costs a 7x7 a quarter more GPU
# time, each of its thin triangles being shaded wherever it shows.
ROUNDING_STEPS = 2

# From this size on, a single one: the arcs of a 6x6 are half the size of
# the ones of a 3x3, and a chord misses them by half a pixel on that same
# image. Triangles narrower than that cost a turning 7x7 a third of its
# GPU time.
FINE_SIZE = 6

# How far the chords of a ball miss its circle at the most, in world
# units: a third of a pixel on an image of a thousand, whatever the size.
# Balls make a silhouette of their own, where an edge hides its chords.
BALL_FLAW = 0.001

# How many cuts go across the side of a whole cube when it is bent, each
# of its pieces taking its share: a flat side is no longer one.
BENT_CUTS = 16

# How far a sticker floats above the plastic: enough to win the depth
# test at any distance, too little to show on the silhouette.
STICKER_LIFT = 0.01

# How far the ball core swells past the cavity the outer layer leaves
# around it, as a fraction of the half extent of a cubie. Sinking it into
# the pieces is what makes it show at all: a hole dug by the mask is a
# square shaft as deep as a piece is thick, and seen from the default
# framing its own wall hides whatever sits at the bottom. Three quarters
# of the way up the shaft, which is what this fraction buys, is where the
# core starts reading as the inside of the cube.
CORE_BULGE = 1.3

# Parallels and meridians of the ball core. Its normals are interpolated,
# so this only decides how round its silhouette is, and it is only ever
# seen through a hole or a groove.
CORE_RINGS = 16
CORE_SEGMENTS = 32


def output(text: str = '') -> None:
    """
    Write a line to standard output.

    The one channel this backend answers on besides the picture itself:
    the shortcuts of a window, a performance report, the path of a
    screenshot, the diagnostic of the doctor. Written here rather than
    beside each of them, three copies of one line being three places to
    look the day it is a logger.

    Args:
        text: What to write, an empty line by default.

    """
    sys.stdout.write(text + '\n')


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    """
    Hold a value between two bounds.

    Written here rather than inlined where it is needed: an easing, an
    age and an effect all have to bound what they read, and three
    copies of the same two calls are three places to look the day one
    of them is written the other way round.

    Args:
        value: The value to bound.
        low: The smallest it may be.
        high: The largest it may be.

    Returns:
        The value, brought back between the two bounds.

    """
    return min(high, max(low, value))


def convert_runs[Source, Result](
        convert: 'Callable[[Source], Result]',
        items: 'Iterable[Source]',
) -> 'Iterator[Result]':
    """
    Convert a series of items, a run of the same one only once.

    Each item is converted when its result is asked for, and nothing is
    kept past the run it belongs to: how long the series is costs no
    memory.

    A cube at rest hands the very same scene over, frame after frame:
    the entries of such a run share one result, so that a rest costs
    the time and the memory of a single frame however long it lasts.

    Items are told apart by identity and not by value, which costs
    nothing and cannot be wrong on what is never modified.

    Args:
        convert: What turns an item into its result.
        items: The items to convert, in order.

    Yields:
        One result per item, in order.

    """
    run: tuple[Source, Result] | None = None

    for item in items:
        if run is None or item is not run[0]:
            run = (item, convert(item))

        yield run[1]


# Clipping planes of the camera, wide enough for any usual framing of a
# cube without wasting depth precision. A camera standing further away
# moves them along, see ``OrbitCamera.clipping_planes()``.
CAMERA_NEAR = 0.1
CAMERA_FAR = 100.0

# How far the camera can be tilted before its up direction becomes
# parallel to its line of sight, which no view matrix survives.
PITCH_LIMIT = math.radians(89.9)

# Bounds of the orbit distance, from just outside the cube to a view
# where it is a speck.
CAMERA_MIN_DISTANCE = 2.5
CAMERA_MAX_DISTANCE = 40.0

# Default title of the interactive window.
WINDOW_TITLE = 'cubing-algs'

# Default width and height of the interactive window, in pixels.
VIEWER_SIZE = (720, 720)

# The longest side of a window, in pixels: past it a display server takes
# the size for another one.
WINDOW_LIMIT = 16384

# The most samples of a pixel a window lit by the studio is drawn with.
# Its light is stored on sixteen bits a channel, and resolving eight
# samples of it takes half of a frame on an integrated GPU; the staircase
# four leave does not show on what moves. An image takes all the samples
# its look asks for.
WINDOW_SAMPLES = 4

# Color the window is cleared with. Opaque, unlike an offscreen render:
# a window has no alpha channel to hand back. A cold slate, and the one
# color here that is a taste rather than a measurement: a mid grey is
# the neutral a look is *judged* against, which is not the same as the
# ground it is best seen on, and a window is left open for the length of
# a session where an image is looked at once.
#
# It costs the silhouette of the plastic, which does melt into anything
# this dark, and that is measured rather than assumed: the rim light is
# ``pow(1 - dot(normal, view), rim_power)``, so it reaches the chamfers
# of the outline alone - a few pixels wide - and raising it to compensate
# changes nothing an eye can find. What draws a cube against a dark
# ground is the outer stickers, and they gain from it: a palette reads
# more saturated here than it ever did on the grey.
#
# Never darker than the ball core, which is the one thing a window may be
# left showing on its own: ``Look.core_color`` is a field precisely so a
# consumer can dim it while nothing drives the cube, and a ground taken
# down with it would swallow the only thing left in the window.
VIEWER_BACKGROUND: tuple[float, float, float, float] = (0.12, 0.13, 0.15, 1.0)

# The background of a window whose compositor is asked to let the desktop
# through, against the opaque ground above. A cube laid on the desktop is
# what is left when nothing at all is drawn behind it.
VIEWER_TRANSPARENT: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

# What is said when a compositor hands back an ordinary window: the hint
# is a request, and a background cleared to nothing on an opaque window
# shows whatever the driver happened to leave there. So the ground of the
# viewer is kept, and the refusal is worth a line - the flag was passed
# and the window does not look like it.
TRANSPARENCY_REFUSED = (
    'The compositor refused a transparent window: '
    'the cube is drawn on the ground of the viewer'
)

# How long a window nobody is shown waits between two turns of its
# loop, in seconds. A window that draws nothing has nothing left to
# pace it: the swap is what a shown window waits on, and a hidden one
# swaps no buffer at all - so a loop left as it is would spin as fast
# as the machine reads its events. What the wait buys is the cadence
# the cube is kept up to date at while nobody looks at it, which is
# what a window hidden and shown again is hidden for: short enough
# that no move is heard of late, long enough that the wait costs
# nothing measurable.
IDLE_INTERVAL = 0.05

# How long the performance of the rendering is averaged over before
# being shown, in seconds: short enough to follow a slowdown, long enough
# not to flicker. It is shown in the title of the window rather than in
# the scene, drawing text taking a font, an atlas and a second program,
# which is exactly what this backend exists to do without.
MONITOR_INTERVAL = 1.0

# How many frames the sliding window of the monitor keeps, which is what
# a minimum, an average and a percentile are read on. Two seconds and a
# half of a hundred hertz screen: long enough for a percentile to mean
# something, short enough to forget a slowdown once it is over.
MONITOR_WINDOW = 240

# What a frame has to exceed the budget by to be counted as dropped.
# Half again is past any jitter of the swap and short of a second frame.
DROP_FACTOR = 1.5

# How long a frame is given when no screen says how fast it refreshes,
# in seconds. Sixty hertz, the one rate every machine holds.
DEFAULT_BUDGET = 1 / 60

# Colors of the three axes of the grid, in the conventional order: X
# red, Y green, Z blue. Nothing labels them, drawing text taking a font,
# an atlas and a program of its own, so the color is the name.
AXES_COLORS: tuple[tuple[float, float, float], ...] = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
)

# How far an axis reaches from the center of the cube, as a fraction of
# the sphere the cube fits in. Leaving the surface of a cube is not
# enough to be seen: in perspective an axis keeps running over the
# silhouette long after it has come out of it, and a red line over the
# red stickers of a face reads as nothing at all. A fifth past the
# bounding sphere is where the three of them clear the cube at the
# default framing, at the price of a tip the border of the window may cut
# on the flattest views, which costs a few pixels of a line and no
# information at all.
AXES_REACH = 1.2

# How far the camera turns for one pixel of mouse drag, in radians.
ORBIT_SENSITIVITY = 0.008

# What one notch of the wheel multiplies the distance to the cube by.
ZOOM_STEP = 0.9

# How far a cubie flies when the cube is opened, as a share of the
# distance from its center to the one of the cube: a cube opened in a
# window is the one of ``shape='apart'``. The camera does not
# follow: a cube pushed this far apart leaves the window at the default
# framing - measured, 0.10 is already all it holds - and the wheel is
# what a look inside costs.
EXPLODE_SPREAD = SHAPES['apart'].spread

# How fast the cube reaches the state it is asked for, per second. An
# exponential approach, so the same second of elapsed time carries the
# same share of the distance whatever the frame rate.
EXPLODE_SPEED = 6.0

# Below this the cube has arrived, and the spread is snapped onto what
# it aims at: an approach never quite lands, and a cube still moving by
# a thousandth would rebuild its scene on every frame forever.
SPREAD_SETTLED = 0.001

# How fast the displayed orientation catches up with the last one a
# gyroscope reported, per second. A sensor speaks tens of times a
# second at best, well under the frame rate of a vsynced window, and
# reading it straight into the render turns every arrival into a
# visible snap. The same exponential approach as EXPLODE_SPEED fixes
# it: the same second of elapsed time closes the same share of the
# arc, whatever the frame rate, and it is tuned faster than the
# opening of the cube because a hand turning it is not a slow effect -
# the point is to erase the stepping the sensor's own rate leaves,
# not to add a trail of its own.
ORIENTATION_SETTLE_SPEED = 25.0

# Below this the tracker has arrived, and the orientation is snapped
# onto what it aims at - measured as one minus the absolute dot
# product of the two quaternions, which reads as an angle regardless
# of which side of the double cover either one is written on.
ORIENTATION_SETTLED = 1e-5

# Name of a screenshot, stamped with the second it was taken in.
# ``screenshot_path()`` numbers the ones sharing that second.
SCREENSHOT_NAME = 'cubing-algs-%Y%m%d-%H%M%S.png'

# What a shortcut belongs to: the gestures of the mouse, the keys
# turning a cube, and what a window answers about itself. The groups
# exist so that a consumer showing a cube it is not the one turning can
# name the half it keeps, rather than reprinting the list to correct a
# line of it - and so that the day a key is added, it is added once.
HELP_MOUSE = 'mouse'
HELP_MOVE = 'move'
HELP_WINDOW = 'window'

# The keys a window is closed by, named rather than typed into the
# list: a host driven from outside answers them otherwise - a window
# opened by another process is put away rather than ended - and the
# line saying so is found by the keys it names instead of by the words
# it happened to be written with.
HELP_CLOSE = 'Esc, Q'

# Where the description of a shortcut starts, counted from the key.
HELP_COLUMN = 17

# How far the whole list is indented under its heading.
HELP_INDENT = '  '


class HelpEntry(NamedTuple):
    """One line of the list a window prints when it opens."""

    keys: str
    action: str
    group: str = HELP_WINDOW


# Every shortcut the viewer answers, in the order they are shown. One
# tuple and not one per group: the order is part of what is read, and
# splitting it would be deciding it twice.
VIEWER_SHORTCUTS: tuple[HelpEntry, ...] = (
    HelpEntry('Drag', 'Orbit the cube', HELP_MOUSE),
    HelpEntry('Ctrl Drag', 'Carry the window across the screen', HELP_MOUSE),
    HelpEntry('Wheel', 'Zoom in and out', HELP_MOUSE),
    HelpEntry('R U F L D B', 'Turn a face', HELP_MOVE),
    HelpEntry('M E S', 'Turn a slice', HELP_MOVE),
    HelpEntry('X Y Z', 'Turn the whole cube', HELP_MOVE),
    HelpEntry('Shift', "Primes a face turn as in R'", HELP_MOVE),
    HelpEntry('Ctrl', 'Doubles a face turn as in R2', HELP_MOVE),
    HelpEntry('Alt', 'Widen a face turn, as in Rw', HELP_MOVE),
    HelpEntry('Space', 'Frame the cube again'),
    HelpEntry('Backspace', 'Put the cube back as it was', HELP_MOVE),
    HelpEntry('Tab', 'Open the cube up, and put it back together'),
    HelpEntry('F2', 'Show the X/Y/Z axes, red green blue'),
    HelpEntry('F3', 'Monitor the rendering performance'),
    HelpEntry('F4', 'Print a performance report'),
    HelpEntry('F5', 'Turn the vsync on and off'),
    HelpEntry('F12', 'Write a screenshot'),
    HelpEntry(HELP_CLOSE, 'Close the window'),
)


def viewer_entries(*groups: str) -> tuple[HelpEntry, ...]:
    """
    Pick the shortcuts of one or more groups, in the order they are shown.

    Args:
        groups: The groups to keep, none of them for all of them.

    Returns:
        The entries of those groups, in the order they are declared.

    """
    if not groups:
        return VIEWER_SHORTCUTS

    kept = frozenset(groups)

    return tuple(
        entry for entry in VIEWER_SHORTCUTS if entry.group in kept
    )


def help_block(heading: str, entries: 'Iterable[HelpEntry]') -> str:
    """
    Write a list of shortcuts out, under the name of what answers them.

    Args:
        heading: What the window calls itself.
        entries: The shortcuts it answers, in the order to show them.

    Returns:
        The block a window prints when it opens.

    """
    return '\n'.join([
        heading,
        *(
            f'{ HELP_INDENT }{ entry.keys.ljust(HELP_COLUMN) }{ entry.action }'
            for entry in entries
        ),
    ])


def viewer_help(
        heading: str = f'{ WINDOW_TITLE } viewer',
        *,
        moves: bool = True,
) -> str:
    """
    Write the list of a window answering the viewer, or half of it.

    A host showing a cube it is not the one turning - a window fed by a
    stream, a replay - answers none of the keys that turn a face, and
    offering them would be describing a window that is not the one open.

    Args:
        heading: What the window calls itself.
        moves: Whether the keys turning the cube are answered at all.

    Returns:
        The block that window prints when it opens.

    """
    return help_block(
        heading,
        VIEWER_SHORTCUTS
        if moves
        else viewer_entries(HELP_MOUSE, HELP_WINDOW),
    )


# The shortcuts of the viewer, shown when its window opens.
VIEWER_HELP = viewer_help()

# Name of the extra shipping moderngl and glfw together, and the error
# messages shown when either is missing: one extra, so the same cure.
OPENGL_EXTRA = 'opengl'

OPENGL_EXTRA_INSTALL = (
    f"Install it with: pip install 'cubing-algs[{ OPENGL_EXTRA }]'"
)

MODERNGL_MISSING = (
    f'The GPU rendering backend requires moderngl.\n{ OPENGL_EXTRA_INSTALL }'
)

GLFW_MISSING = (
    f'The interactive viewer requires glfw.\n{ OPENGL_EXTRA_INSTALL }'
)

# Pillow belongs to no extra: it only encodes the file of an animation,
# and its absence costs a series of PNG frames rather than a failure.
PILLOW_MISSING = (
    'Encoding a GIF requires Pillow.\nInstall it with: pip install Pillow'
)

WEBP_MISSING = (
    'Encoding a WebP requires Pillow, built with WebP.\n'
    'Install it with: pip install Pillow'
)

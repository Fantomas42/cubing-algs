"""
The options of the 3D renderings, defined once for every output.

An image, an animation, a window and the command line all take their
options from here. An option is declared in two places of this module:
a key of the ``TypedDict`` it belongs to, which is what a type checker
reads, and an entry of ``OPTIONS``, which is what the command line and
the error messages are written from. It then lands in the field of the
same name of ``Presentation``, ``Playback`` and ``Viewer``.

The values an option names - a material, a shape - live in a registry
each, ``MATERIALS`` or ``SHAPES``. A value added to one is accepted by
every output, and listed by the command line, with nothing else to
write. An option takes the name of a value or the value itself, so that
a variant is one ``dataclasses.replace()`` away.

Pure Python, no external dependency, and nothing of the GPU backend.
"""
import inspect
import math
import re
from collections.abc import Callable
from collections.abc import Collection
from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from difflib import get_close_matches
from typing import TYPE_CHECKING
from typing import Any
from typing import TypedDict

from cubing_algs.annotations import CubeDisplayMask
from cubing_algs.annotations import CubeOrientation
from cubing_algs.display.feel import Curve
from cubing_algs.display.feel import ease
from cubing_algs.display.feel import magnetic
from cubing_algs.display.feel import robot
from cubing_algs.display.feel import spring
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.display.look import STUDIO_LOOK
from cubing_algs.display.look import Look
from cubing_algs.display.numeric import is_finite_number
from cubing_algs.display.rotation import rotation_argument
from cubing_algs.exceptions import UnknownOptionError

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.algorithm import Algorithm

# The most moves whose trails are drawn: past that, a picture is so full
# of light that nothing is read in it.
TRAIL_LIMIT = 1000

# What may be drawn in the mass of a material, nothing coming first. The
# shader knows a pattern by its place here.
PATTERNS = ('', 'marble', 'iridescent', 'lava', 'galaxy', 'neon')

# How far from 0 and from 1 a curve may leave and end, for what a float
# loses on the way.
CURVE_FLAW = 1e-9

# What the mass of a piece does to the light: stop it, let it through, or
# be nothing but light itself.
SOLID = 'solid'
GLASS = 'glass'
LIGHT = 'light'
BODIES = (SOLID, GLASS, LIGHT)

# What a picture may be finished by, nothing coming first: a program of
# the GPU backend each.
PIXEL = 'pixel'
FINISHES = ('', 'comic', 'blueprint', 'riso', PIXEL)

# What may be seen behind a cube in place of a plain color, nothing coming
# first. The shader knows a backdrop by its place here.
ROOM = 'room'
SPACE = 'space'
BACKDROPS = ('', ROOM, SPACE)

# What may be measured of an algorithm on every facelet, nothing coming
# first.
MOBILITY = 'mobility'
IMPACT = 'impact'
CYCLES = 'cycles'
ERGONOMICS = 'ergonomics'
MEASURES = ('', MOBILITY, IMPACT, CYCLES, ERGONOMICS)

# From nothing to the most there is, as a heat camera shows it.
HEAT = (
    '#1b2733', '#1f5673', '#2a9d8f', '#e9c46a', '#f4722b', '#ff3b30',
    '#ffd9d0',
)

# Nothing, then hues as far apart as they come: a cycle is no more than
# another, only another one.
HUES = (
    '#1b2733', '#ff3b30', '#ff9f1c', '#f7e04b', '#3fbf5f', '#22c3c9',
    '#3d7bff', '#c65bff',
)

# The forms of the sound of an instrument.
SINE = 'sine'
TRIANGLE = 'triangle'
SAWTOOTH = 'sawtooth'
WAVES = (SINE, TRIANGLE, SAWTOOTH)

# A color of a ramp, as it is written.
RAMP_COLOR = re.compile(r'#[0-9a-fA-F]{6}')


@dataclass(frozen=True, slots=True)
class Material:
    """
    What the pieces of a cube are made of.

    ``printed`` puts the colors on stickers, over a dark plastic body;
    the pieces are otherwise molded in their colors. The other terms say
    how the colored part takes the light of a studio, from 0 to 1: how
    ``roughness`` blurs what it reflects, how much ``metalness`` gives
    the reflections its color, and how strong ``coat``, the varnish, is.
    ``scatter`` is the share of the light wandering inside before it
    comes out, which softens the shadows. The color of a piece is mixed
    with ``tint``, given in linear light, by a share of ``tinted``.

    ``pattern``, one of ``PATTERNS``, is drawn in the colored part and
    goes wherever the piece does. ``glow`` is how much of its own light
    it gives, and ``flow`` the pace it changes at, zero for a pattern
    that stands still: anything else is drawn again on every frame.

    The classic lighting has no studio to reflect: a shinier material has
    a sharper highlight there, and ``scatter`` means nothing. Stickers
    with no pattern keep the lamp they always had, whatever the rest.

    ``body``, one of ``BODIES``, says what is seen through a piece:
    nothing when it is ``solid``, the other side of the cube when it is
    ``glass``, and everything when it is made of ``light``, every side of
    every piece adding up. ``halo`` is how much what is bright spills
    around it, over the background and the ground. ``lit`` is the share
    of the lighting falling on the cube, which something shining by
    itself is better seen without, and ``shadow`` how dark a shadow it
    casts on a ground.
    """

    name: str
    printed: bool = False
    roughness: float = 0.34
    metalness: float = 0.0
    coat: float = 1.0
    scatter: float = 0.0
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0)
    tinted: float = 0.0
    pattern: str = ''
    glow: float = 1.0
    flow: float = 0.0
    body: str = SOLID
    halo: float = 0.0
    lit: float = 1.0
    shadow: float = 1.0

    def __post_init__(self) -> None:
        """
        Refuse a pattern or a body nobody knows how to draw.

        Raises:
            UnknownOptionError: When there is no such one.

        """
        if self.pattern not in PATTERNS:
            msg = unknown_name('pattern', self.pattern, PATTERNS[1:])
            raise UnknownOptionError(msg)

        if self.body not in BODIES:
            msg = unknown_name('body', self.body, BODIES)
            raise UnknownOptionError(msg)


@dataclass(frozen=True, slots=True)
class Shape:
    """
    The form the pieces of a cube are given, and the cube with them.

    ``rounding`` is how much of the half of a piece its edges are rounded
    over: at one, it is a ball. ``pillow`` is the radius of the ball the
    corners of the cube are pressed into, a face standing at one from the
    center, zero leaving them where they are. ``twist`` is how far the
    top of the cube is turned from its middle, in radians, its bottom
    going as far the other way. ``spread`` is how far every piece flies
    from the center of the cube, as a share of the way it is from it.

    None of it changes how the layers turn. The pieces of the plain cube
    under the classic lighting keep their cut edges and their stickers.
    """

    name: str
    rounding: float = 0.17
    pillow: float = 0.0
    twist: float = 0.0
    spread: float = 0.0

    def __post_init__(self) -> None:
        """
        Refuse a form no piece can be given.

        Raises:
            ValueError: When the edges are not rounded over a part of the
                piece, when the cube is pressed into a ball smaller than
                itself, or when its pieces fly through its center.

        """
        if not 0.0 < self.rounding <= 1.0:
            msg = f'A rounding goes from 0 excluded to 1, got { self.rounding }'
            raise ValueError(msg)

        if self.pillow and not self.pillow > 1.0:
            msg = (
                'A pillow is wider than the faces of the cube, 1, '
                f'got { self.pillow }'
            )
            raise ValueError(msg)

        if not self.spread >= 0.0:
            msg = f'A spread is positive, got { self.spread }'
            raise ValueError(msg)

    @property
    def deformed(self) -> bool:
        """
        Tell whether the cube is bent, and its pieces with it.

        Returns:
            True for a pillow and for a twisted cube.

        """
        return bool(self.pillow or self.twist)

    @property
    def plain(self) -> bool:
        """
        Tell whether the pieces are the ones of the plain cube.

        Returns:
            True for the cube, open or not.

        """
        return not self.deformed and self.rounding == DEFAULT_SHAPE.rounding

    @property
    def closed(self) -> 'Shape':
        """
        Put the pieces back together.

        Returns:
            The same form, or itself when it is not open.

        """
        return replace(self, spread=0.0) if self.spread else self


@dataclass(frozen=True, slots=True)
class Scenery:
    """
    What a cube stands on, and what is seen behind it.

    ``ground`` is the color of both, ``#rrggbb``, the ground melting into
    the background as it goes away; empty, there is neither. ``key`` is
    what the lighting of the cube is multiplied by, ``shine`` how much of
    the cube the ground reflects, from 0 to 1, and ``fill`` how much of
    the picture the cube takes, one being all it can: the rest is left to
    its shadow and its reflection.

    ``backdrop``, one of ``BACKDROPS``, is what is seen behind it in place
    of a plain color. ``room`` closes the ground with walls and a ceiling,
    ruled in the color ``ink``, a circle of the color ``mark`` around the
    cube; it takes a ground, whose color is the one of the walls too.
    ``space`` is the void, and a cube floats in it when there is no
    ground.
    """

    name: str
    ground: str = ''
    key: float = 1.0
    shine: float = 0.0
    fill: float = 1.0
    backdrop: str = ''
    ink: str = '#000000'
    mark: str = '#000000'

    def __post_init__(self) -> None:
        """
        Refuse a surrounding nobody knows how to draw.

        Raises:
            UnknownOptionError: When there is no such backdrop.
            ValueError: When a room has no ground.

        """
        if self.backdrop not in BACKDROPS:
            msg = unknown_name('backdrop', self.backdrop, BACKDROPS[1:])
            raise UnknownOptionError(msg)

        if self.backdrop == ROOM and not self.ground:
            msg = 'A room needs a ground, the color of its walls'
            raise ValueError(msg)

    @property
    def opaque(self) -> bool:
        """
        Tell whether anything is seen around the cube.

        Returns:
            True when there is a ground or a backdrop.

        """
        return bool(self.ground or self.backdrop)


@dataclass(frozen=True, slots=True)
class Drawing:
    """
    The graphic style a picture is finished in.

    ``finish``, one of ``FINISHES``, is what is done to the picture once
    it is made, nothing for a photo. ``flat`` paints the cube in flat
    tones rather than lighting it, and ``blank`` leaves its colors out.
    ``line`` is how far from an edge the ink reaches, zero drawing no
    edge, and ``pitch`` the distance between two dots of a screen, two
    lines of a grid or two pixels of a sprite. Both are shares of the
    smallest side of the picture, so that it is drawn the same at every
    size.
    """

    name: str
    finish: str = ''
    flat: bool = False
    blank: bool = False
    line: float = 0.0
    pitch: float = 0.0

    def __post_init__(self) -> None:
        """
        Refuse a style nobody knows how to draw.

        Raises:
            UnknownOptionError: When there is no such finish.
            ValueError: When a line or a pitch is no share of a picture.

        """
        if self.finish not in FINISHES:
            msg = unknown_name('finish', self.finish, FINISHES[1:])
            raise UnknownOptionError(msg)

        for what in ('line', 'pitch'):
            share = getattr(self, what)

            if not 0.0 <= share < 1.0:
                msg = f'A { what } goes from 0 to 1 excluded, got { share }'
                raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Overlay:
    """
    The analysis painted on the stickers in place of their colors.

    ``measure``, one of ``MEASURES``, is what is told of every facelet,
    nothing leaving the colors alone. ``ramp`` is what it is painted
    with: the first color for zero, the last one for the most there is,
    and as many as wanted in between, evenly apart. ``title`` names the
    measure and ``unit`` what it counts, for whoever writes a legend.
    """

    name: str
    measure: str = ''
    ramp: tuple[str, ...] = HEAT
    title: str = ''
    unit: str = ''

    def __post_init__(self) -> None:
        """
        Refuse a measure nobody takes, and a ramp nobody can paint.

        Raises:
            UnknownOptionError: When there is no such measure.
            ValueError: When the ramp is not made of two colors at least,
                written ``#rrggbb``.

        """
        if self.measure not in MEASURES:
            msg = unknown_name('measure', self.measure, MEASURES[1:])
            raise UnknownOptionError(msg)

        if len(self.ramp) < 2 or not all(
                RAMP_COLOR.fullmatch(color) for color in self.ramp
        ):
            msg = (
                'A ramp is two colors or more, written #rrggbb, '
                f'got { self.ramp }'
            )
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Feel:
    """
    How a layer starts, turns and stops.

    ``curve`` tells how far the turn has gone once a share of its time
    has gone by, both from 0 to 1. It leaves from 0 and ends on 1, and
    may go past it in between.
    """

    name: str
    curve: Curve = ease

    def __post_init__(self) -> None:
        """
        Refuse a curve the layer would jump at one end of.

        Raises:
            ValueError: When it does not go from 0 to 1.

        """
        start, end = self.curve(0.0), self.curve(1.0)

        if not math.hypot(start, end - 1.0) < CURVE_FLAW:
            msg = (
                'A turn goes from 0 to 1, its curve goes '
                f'from { start } to { end }'
            )
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Voice:
    """
    The instrument an algorithm is played on.

    ``wave``, one of ``WAVES``, is the form of its sound, ``pitch`` what
    every note is multiplied by and ``ring`` how long one is heard, in
    seconds. What is above ``bright``, in hertz, is dulled; a note growing
    duller as it dies ends on ``dull``.
    """

    name: str
    wave: str
    pitch: float
    ring: float
    bright: float
    dull: float

    def __post_init__(self) -> None:
        """
        Refuse an instrument nobody can play.

        Raises:
            UnknownOptionError: When there is no such wave.
            ValueError: When one of its numbers is not more than zero.

        """
        if self.wave not in WAVES:
            msg = unknown_name('wave', self.wave, WAVES)
            raise UnknownOptionError(msg)

        for what in ('pitch', 'ring', 'bright', 'dull'):
            if not 0.0 < getattr(self, what) < math.inf:
                msg = (
                    f'The { what } of a voice is more than 0, '
                    f'got { getattr(self, what) }'
                )
                raise ValueError(msg)


# The values every option names. The default comes first.
LIGHTINGS: dict[str, Look] = {
    'studio': STUDIO_LOOK,
    'classic': CLASSIC_LOOK,
}
MATERIALS: dict[str, Material] = {
    'stickerless': Material('stickerless'),
    'stickers': Material('stickers', printed=True, roughness=0.22),
    'frosted': Material('frosted', roughness=0.62, coat=0.7, scatter=0.55),
    'metal': Material(
        'metal', roughness=0.2, metalness=0.85,
        tint=(0.9, 0.9, 0.9), tinted=0.18,
    ),
    'clay': Material(
        'clay', roughness=1.0, coat=0.0,
        tint=(0.55, 0.5, 0.46), tinted=0.18,
    ),
    'glass': Material(
        'glass', roughness=0.05, body=GLASS, shadow=0.55,
    ),
    'hologram': Material('hologram', body=LIGHT, halo=1.0, shadow=0.0),
    'neon': Material(
        'neon', printed=True, roughness=0.3, coat=0.6, pattern='neon',
        halo=1.0, lit=0.22,
    ),
    'lava': Material(
        'lava', roughness=0.8, coat=0.25, pattern='lava', flow=1.0, halo=1.0,
    ),
    'galaxy': Material(
        'galaxy', roughness=0.08, pattern='galaxy', flow=1.0, halo=1.0,
    ),
    'iridescent': Material(
        'iridescent', roughness=0.16, metalness=1.0, pattern='iridescent',
    ),
    'marble': Material('marble', roughness=0.12, pattern='marble'),
}
SHAPES: dict[str, Shape] = {
    'cube': Shape('cube'),
    'balls': Shape('balls', rounding=1.0),
    'pillow': Shape('pillow', pillow=1.27),
    'twisted': Shape('twisted', twist=0.5),
    'apart': Shape('apart', spread=0.7),
}
SCENERIES: dict[str, Scenery] = {
    'none': Scenery('none'),
    'day': Scenery('day', '#b9c4cf', key=1.0, shine=0.16, fill=0.74),
    'night': Scenery('night', '#0d1014', key=0.62, shine=0.45, fill=0.74),
    'red': Scenery('red', '#b3262b', key=1.0, shine=0.2, fill=0.74),
    'water': Scenery('water', '#24505c', key=0.9, shine=0.8, fill=0.74),
    'rose': Scenery('rose', '#e6a3b4', key=1.05, shine=0.25, fill=0.74),
    'training': Scenery(
        'training', '#dfe3e8', key=1.0, shine=0.18, fill=0.62,
        backdrop=ROOM, ink='#4b545f', mark='#c8322f',
    ),
    'training-dark': Scenery(
        'training-dark', '#141a24', key=0.85, shine=0.35, fill=0.62,
        backdrop=ROOM, ink='#4aa0dc', mark='#f0822a',
    ),
    'space': Scenery('space', key=0.85, fill=0.58, backdrop=SPACE),
}
DRAWINGS: dict[str, Drawing] = {
    'photo': Drawing('photo'),
    'comic': Drawing(
        'comic', 'comic', flat=True, line=0.0042, pitch=6 / 480,
    ),
    'blueprint': Drawing(
        'blueprint', 'blueprint', flat=True, blank=True,
        line=0.0018, pitch=24 / 480,
    ),
    'riso': Drawing('riso', 'riso', pitch=5 / 480),
    'pixel': Drawing('pixel', PIXEL, flat=True, pitch=1 / 72),
}
OVERLAYS: dict[str, Overlay] = {
    'none': Overlay('none'),
    'mobility': Overlay('mobility', MOBILITY, HEAT, 'Mobility', 'moves'),
    'impact': Overlay('impact', IMPACT, HEAT, 'Impact', 'facelets'),
    'cycles': Overlay('cycles', CYCLES, HUES, 'Cycles', 'cycles'),
    'ergonomics': Overlay('ergonomics', ERGONOMICS, HEAT, 'Effort'),
}
QUALITIES: dict[str, str] = {'realtime': 'realtime', 'poster': 'poster'}
FEELS: dict[str, Feel] = {
    'smooth': Feel('smooth', ease),
    'magnetic': Feel('magnetic', magnetic),
    'spring': Feel('spring', spring),
    'robot': Feel('robot', robot),
}
CAMERAS: dict[str, str] = {'fixed': 'fixed', 'director': 'director'}
VOICES: dict[str, Voice] = {
    'music-box': Voice('music-box', TRIANGLE, 1.0, 1.1, 5000.0, 5000.0),
    'bass': Voice('bass', SAWTOOTH, 0.25, 0.34, 900.0, 180.0),
    'glass': Voice('glass', SINE, 2.0, 1.9, 9000.0, 9000.0),
}

# What is drawn when nothing is asked for.
DEFAULT_MATERIAL = MATERIALS['stickerless']
DEFAULT_SHAPE = SHAPES['cube']
DEFAULT_SCENERY = SCENERIES['none']
DEFAULT_DRAWING = DRAWINGS['photo']
DEFAULT_OVERLAY = OVERLAYS['none']
POSTER = QUALITIES['poster']
DEFAULT_QUALITY = QUALITIES['realtime']
DEFAULT_FEEL = FEELS['smooth']
DEFAULT_CAMERA = CAMERAS['fixed']
DEFAULT_VOICE = VOICES['music-box']

# The camera going where the moves are best seen from.
DIRECTOR = CAMERAS['director']

# The palette of a cube lit by the studio when none is asked for. Its
# colors leave the light some room, where the ones of ``default`` are
# saturated already. Writing ``default`` here gives them back.
STUDIO_PALETTE = 'studio'


class CubeOptions(TypedDict, total=False):
    """
    The cube itself, whatever is made of it.

    Every option left out, or left empty, keeps its default.

    - ``mode``: display preset setting the mask and the orientation
      together: ``oll``, ``pll``, ``cross``, ``f2l``... A name that is
      no preset masks nothing.
    - ``mask``: one code per facelet, saying which ones are shown. It
      wins over the mask of the mode.
    - ``orientation``: the top and front faces the cube is turned to
      before anything else, ``DF`` for instance.
    - ``palette``: name of the colors of the stickers. Left out, it is
      ``studio`` under the ``studio`` lighting and ``default`` under the
      ``classic`` one; a palette asked for is always the one drawn. An
      unknown one is drawn in the ``default`` palette.
    - ``material``: what the pieces are made of, a name of ``MATERIALS``
      or a ``Material``. ``stickerless``, the default, is plastic molded
      in the colors; ``stickers`` is black plastic wearing colored
      stickers. ``frosted`` is a translucent plastic, ``metal`` anodized
      aluminium and ``clay`` dull and bare. ``glass`` shows the other
      side of the cube through the near one, slightly bent: a drawing of
      glass, which the ``poster`` quality computes. ``hologram`` is made
      of light alone, every side of every piece seen through the others,
      the holes of a mask staying holes. ``neon`` is a cube of lit
      stickers in a dark room, whatever the lighting. ``marble`` is veined
      and ``iridescent`` covered with a film of oil the colors are lost
      in, on purpose: it is made to be looked at, not to be read, be it a
      scramble, a mask or an overlay. ``lava`` glows through the cracks
      of a dark crust and ``galaxy`` holds a cloud of stars: both live in
      an animation, and in a window even when nothing turns. A pattern
      goes with its piece when it turns; an image always holds the same
      one, drawn as if the cube had never been turned. The patterns are
      dearer to draw than the plain materials, and so is ``glass``,
      which is drawn three times over.
      ``hologram``, ``neon``, ``lava`` and ``galaxy`` spill a halo around
      them, half transparent where there is no scenery: it is right over
      any background, brightest over a dark one. A GIF, which knows no
      half transparency, only keeps it on a scenery. The cube is drawn a
      little smaller, for its halo to end inside the image.
      All of them work under either lighting, the classic one having
      nothing for them to reflect.
    - ``shape``: the form of the pieces, a name of ``SHAPES`` or a
      ``Shape``. ``cube`` is the plain one. ``balls`` makes a ball of
      every piece, of its colors all over, or with round stickers under a
      material which has some. ``pillow`` presses the corners of the cube
      into a ball, ``twisted`` turns its top one way and its bottom the
      other: its layers still turn, bending as they go. ``apart`` opens
      the cube, its pieces standing away from each other, and the image
      holds it whole; in a window, TAB opens any cube as far, and closes
      this one. All of them are drawn at any size, with any material.
    """

    mode: str
    mask: CubeDisplayMask
    orientation: CubeOrientation
    palette: str
    material: str | Material
    shape: str | Shape


class FingerprintOptions(CubeOptions, total=False):
    """
    What a picture looks like, on top of ``CubeOptions``.

    They are the options of every image. A fingerprint takes them all,
    but shows no cube: what is only seen on one - its material, its
    overlay - changes nothing there.

    - ``image_size``: width and height of the image in pixels, 512 by
      default. In a window, the side of a square one. In a terminal, all
      the room there is by default, and never more: a column is one pixel
      wide, but where the terminal shows true images.
    - ``rotation``: where the cube is looked at from, as axis and angle
      pairs: ``y45x-34`` by default. One that cannot be read is drawn as
      the default, in silence, as in the other backends; only the command
      line refuses it.
    - ``distance``: how far the camera stands from the center of the
      cube, 10 by default. The cube is framed the same: what changes is
      the perspective.
    - ``lighting``: how the light falls, a name of ``LIGHTINGS`` or a
      ``Look``. ``studio``, the default, surrounds the cube with
      softboxes its plastic reflects, and shades the pieces by one
      another. ``classic`` is one lamp, and colors close to the ones of
      the palette; with ``material='stickers'`` it is the rendering
      that was the only one before ``studio``.
    - ``scenery``: what surrounds the cube, a name of ``SCENERIES`` or a
      ``Scenery``. ``none`` leaves the background transparent. ``day``,
      ``night``, ``red``, ``water`` and ``rose`` stand the cube on a
      ground of that color, which takes its shadow and reflects it, more
      or less, and make the image opaque. The cube is drawn smaller, to
      leave them some room. The ground stays where it is when a layer
      turns, follows a cube held or opened, never hides any part of it,
      and is gone once looked at from below. ``training`` is the empty
      room of a fighting game, ruled on every side, and ``training-dark``
      the same one, its lights out: their walls stay when the ground is
      gone. ``space`` has no ground: the cube floats in the void, among a
      few stars. Over a transparent window, only the shadow and the
      reflection are drawn, over the desktop, and nothing of ``space``.
    - ``drawing``: the graphic style of the image, a name of
      ``DRAWINGS`` or a ``Drawing``. ``photo`` adds nothing to what the
      light does. ``comic`` paints the cube in flat tones, prints dots
      where it is dark and draws every edge of every piece in ink,
      whatever the colors on both sides of it. ``blueprint`` keeps the
      edges alone, in white on blue squared paper: no color and no
      material is left, but for ``glass`` and ``hologram`` whose hidden
      edges show, fainter, and of a mask only its holes. ``riso`` prints
      the finished image, light and shadows included, with the three inks
      of a risograph. ``pixel`` is a sprite of 72 pixels a side in flat
      tones. The flat tones take the place of the lighting, of which only
      the palette and the direction are left; what shines by itself still
      does, its halo with it. Every shape and every scenery goes through
      all of them, a ground being the sheet of a ``blueprint``. Without
      one the background stays transparent, the paper being printed under
      the cube alone and its outline drawn just past it. Dots, lines and
      pixels are shares of the image, the same at every size, and stay in
      place when the cube moves. A blurred image is blurred first, and
      drawn then. A drawing costs about twice a photo at most.
    - ``overlay``: the analysis painted on the stickers in place of
      their colors, a name of ``OVERLAYS`` or an ``Overlay``. ``none``
      keeps them. ``mobility`` counts the moves which carried a sticker.
      ``impact`` is how far it ended from where it started, in facelets
      walked along the faces on a 3x3x3; on the other sizes, whether it
      moved. ``cycles`` gives a color to each cycle of pieces trading
      places, a piece turned on the spot being one. ``ergonomics`` adds
      up how awkward the moves which carried it are for a right hand,
      from 0 to 1 each.
      What is described is the algorithm of an ``Algorithm`` and the
      history of a ``VCube``, which has nothing to show without one:
      every sticker is then at zero. An animation describes the moves it
      plays, and those alone; a window goes on from the history. A
      rotation of the whole cube counts for nothing, no piece being told
      apart by it, so that a cube reads the same however it is held.
      The colors go with their stickers, and change while a layer turns.
      The scale ends on the highest value reached, over the whole of an
      animation; in a window it follows the moves as they come.
      The mask has the last word: only a facelet it plainly shows is
      painted, a dimmed, masked, oriented or hidden one staying as it is.
      It goes with every material, shape, scenery and drawing, but a
      ``blueprint``, which has no color. It costs nothing to draw.
      ``cubing_algs.display.gl.legend()`` gives the ramp and its bounds.
    - ``quality``: how the image is computed, a name of ``QUALITIES``.
      ``realtime`` takes milliseconds. ``poster`` follows the light from
      one bounce to the next: ``glass`` bends and dyes what is behind it,
      a color spills on the ones next to it, the shadows are soft.
      It takes seconds, and grows with the number of pixels: some 2 for
      an image of 512 pixels, 4 in ``glass``, 15 for the same at 1024,
      35 on a 7x7x7 and a minute or two once ``pillow`` or ``twisted``,
      measured on integrated graphics, whose desktop stays usable
      meanwhile. A driver new to it takes a second or two more. The same
      picture comes out every time on the same machine.
      Every frame of an animation is a poster, with an eighth of the
      samples, hence some grain: on a scenery, 0.15 second each at
      320 pixels and 0.25 in ``glass``, hence 4 and 8 seconds for four
      moves. A GIF takes twice that, drawing them twice.
      A window shows the real time as long as something moves, and lets
      the poster take its place in a few seconds once nothing does; a
      material living by itself, ``lava`` or ``galaxy``, always moves.
      A ``drawing`` in flat tones has no light to follow, and is the same
      in both. Glass with no scenery behind it is half transparent, and
      shows the studio it stands in.
    """

    image_size: int
    rotation: str
    distance: float
    lighting: str | Look
    scenery: str | Scenery
    drawing: str | Drawing
    overlay: str | Overlay
    quality: str


class PictureOptions(FingerprintOptions, total=False):
    """
    What a picture of the cube looks like.

    On top of ``FingerprintOptions``, which has all of it but this:

    - ``trails``: an algorithm, whose every move leaves the way the
      stickers it carries would take, as ribbons of light of their colors
      around the cube. It starts from the cube as it is drawn, or as an
      animation or a window finds it, and is turned with it by
      ``orientation``. The ribbons go behind the cube and through its
      holes, show fainter through ``glass`` and plainly through a
      ``hologram``, and follow the ``shape``. They are laid over the
      finished image, whatever its ``drawing``, and have neither shadow
      nor reflection in a ``scenery``. A facelet the mask hides leaves
      none, a dimmed one a dim one. They stay still while an animation
      plays. The cube is drawn smaller, to leave them some room. Past
      ``TRAIL_LIMIT`` moves the rest is left out, and a ``UserWarning``
      says so. A GIF, which knows no half transparency, only keeps them
      whole on a scenery. ``Algorithm.fingerprint()`` draws them alone.
    """

    trails: 'str | Algorithm'


class StripOptions(PictureOptions, total=False):
    """
    What a strip looks like, on top of ``PictureOptions``.

    Every drawing of it takes all of them, ``image_size`` being the side
    of each one: 256 pixels by default there. ``trails`` stay the same
    from one to the next, and an ``overlay`` heats up along the strip, its
    legend under it. A ``poster`` takes as long as that many images.

    - ``columns``: how many drawings a row holds at the most, 4 by
      default. The rows follow one another as the lines of a page.
    """

    columns: int


class MotionOptions(PictureOptions, total=False):
    """
    How the cube moves, on top of ``PictureOptions``.

    - ``feel``: how a layer turns, a name of ``FEELS`` or a ``Feel``.
      ``smooth`` starts and stops gently. ``magnetic`` leaves slowly,
      snaps onto its place and rings once, ``spring`` starts at once and
      swings well past its place, ``robot`` turns evenly, twice as fast,
      and waits. All of them last as long, and land on the same place.
    - ``shutter``: how long the shutter stays open, as a share of the
      time between two images, from 0 to 1. At 0, the default, every
      image is sharp; 0.5 is the shutter of a film camera, and what
      moves is blurred along its way, its halo, its shadow and its
      reflection with it. Such an image is made of several, more of them
      the faster the cube moves, and takes as many times longer: 24 of
      them at the most in a file, 4 in a window, 2 when it shows a
      scenery, a halo, flat tones or something seen through. An image in which
      nothing moves costs nothing more. A GIF, which knows no half
      transparency, cuts the blur off along the outline of the cube,
      unless it stands on a scenery.
    - ``speed``: how fast everything goes, 1 by default: at 0.5 the
      moves, the pauses, the timestamps and the materials that live all
      take twice as long. The holds of an animation are left alone, and
      so are the moves played in a window: they start when they are
      played, whatever the time they take.
    - ``camera``: who holds the camera, a name of ``CAMERAS``.
      ``fixed`` leaves it where ``rotation`` puts it. ``director`` goes
      where each move is best seen, a little before it starts, and comes
      back to ``rotation`` when nothing turns: an animation lasts until
      it is back. It may look from below, where a ``scenery`` has no
      ground. In a window, dragging the mouse takes the camera from it,
      and Space gives it back.
    - ``move_duration``: how long a quarter turn lasts, in seconds, 0.28
      by default. A half turn lasts 1.4 times that, and a move carrying
      a timestamp the time left until the next one.
    """

    feel: str | Feel
    shutter: float
    speed: float
    camera: str
    move_duration: float


class PlayOptions(MotionOptions, total=False):
    """
    How an animation runs from end to end, on top of ``MotionOptions``.

    They are the options of the ones played in a terminal.

    - ``frame_rate``: images per second, 25 by default. A GIF holds 100
      at most, a WebP 1000. A terminal skips the images it has no time
      to draw.
    - ``loop``: how many times the animation plays, 0 for ever, which is
      the default of a file. A terminal plays it once by default.
    - ``hold_start``, ``hold_end``: how long the first and the last
      images are held, in seconds, 1 by default. No image is added.
    """

    frame_rate: float
    loop: int
    hold_start: float
    hold_end: float


class AnimationOptions(PlayOptions, total=False):
    """
    How an animation is written, on top of ``PlayOptions``.

    A series of PNG frames, asked for or written where Pillow is missing,
    only reads ``frame_rate``: it carries no timing of its own.

    - ``lossless``: whether a WebP keeps every pixel as it was drawn. It
      is otherwise compressed at quality 90, some three times lighter. A
      GIF, which holds 256 colors, refuses it.
    - ``dither``: whether a GIF mixes its 256 colors in a fine grid to
      show the ones between, which hides the bands of a gradient and
      makes a heavier file. A WebP has no use for it, and refuses it.
    """

    lossless: bool
    dither: bool


class PageOptions(PlayOptions, total=False):
    """
    What a cube is in a web page, on top of ``PlayOptions``.

    The browser draws it, with the very shaders of the other pictures, as
    often as its screen changes. What says how a file is compressed,
    ``lossless`` and ``dither``, means nothing there and is refused.

    - ``image_size``: how wide the cube is at the most, in pixels of the
      page, 480 by default. It is narrower where there is less room, and as
      fine as the screen is.
    - ``frame_rate``: images per second at the most. As many as the screen
      shows when left out.
    - ``quality``: a ``poster`` starts still. What is at rest is refined
      little by little, and what moves is drawn in real time.
    - ``voice``: the instrument its moves are played on, a name of
      ``VOICES`` or a ``Voice``, ``music-box`` by default. A page is
      silent until its button is pressed.
    - ``title``: what the page is called, its algorithm by default.
    """

    voice: str | Voice
    title: str


class WindowOptions(MotionOptions, total=False):
    """
    What belongs to a window, on top of ``MotionOptions``.

    - ``window_size``: width and height of the window in pixels, 720 by
      720 by default. It wins over ``image_size``.
    - ``debug``: whether the performance of the rendering is measured
      and shown in the title. F3 turns it on and off once the window is
      open, F4 writes a full report, F5 frees the frames from the vsync.
    - ``show_axes``: whether the three axes of the grid are shown, X
      red, Y green and Z blue. F2 turns them on and off.
    """

    window_size: tuple[int, int] | None
    debug: bool
    show_axes: bool


class StillModelOptions(CubeOptions, total=False):
    """
    The 3D object a cube is written as, on top of ``CubeOptions``.

    An object is not a picture: the light, the ground, the camera and the
    drawing belong to whoever shows it, and are refused. Every material
    and every shape goes through, in the terms such a file has for them:

    - ``material``: the plain ones say the same as in a picture.
      ``frosted`` gives back a little light of its color for the one that
      wanders inside. ``glass`` is transmissive in a ``.glb``, where most
      viewers show no piece through another one, and see-through in a
      ``.usdz``. ``hologram`` is made of colors without any light,
      half transparent, its edges brighter. ``marble``, ``iridescent``,
      ``lava`` and ``galaxy`` are baked in textures, which takes the
      ``opengl`` extra, and are still there: the lava does not flow, and
      the film of ``iridescent`` keeps the colors it has seen from the
      default angle. A halo is the one the viewer draws, if it does,
      around what shines.
    - ``palette``: ``studio`` when left out, as under the ``studio``
      lighting.
    - ``overlay``: as in a picture, the mask having the last word. In an
      object that moves, the colors of a piece change at once, halfway
      through each move carrying it.
    """

    overlay: str | Overlay


class ModelOptions(StillModelOptions, total=False):
    """
    A 3D object that plays an algorithm, on top of ``StillModelOptions``.

    Its moves start and last as the ones of an animation do, timestamps,
    pauses and half turns included. The object says nothing of how many
    times it plays: most viewers start over for ever.

    - ``feel``: how a layer turns, as in ``MotionOptions``.
    - ``speed``: how fast everything goes, 1 by default.
    - ``move_duration``: how long a quarter turn lasts, in seconds, 0.28
      by default.

    The layers of a ``twisted`` cube bend as they turn: they are written
    as forms melting into one another, for fifteen moves some 9 MiB in a
    ``.glb`` and 30 in a ``.usdz``, where others take one or two.
    """

    feel: str | Feel
    speed: float
    move_duration: float


class SoundOptions(TypedDict, total=False):
    """
    How an algorithm sounds.

    - ``voice``: the instrument, a name of ``VOICES`` or a ``Voice``.
      ``music-box``, the default, is bright and rings for a second.
      ``bass`` is two octaves lower and short, ``glass`` one octave
      higher and long.
    - ``speed``: how fast the moves follow one another, 1 by default. The
      notes stay the same.
    - ``move_duration``: how long a quarter turn lasts, in seconds, 0.28
      by default.
    """

    voice: str | Voice
    speed: float
    move_duration: float


# How many cubes a row of a mosaic holds when nothing is said.
MOSAIC_WIDTH = 44


class MosaicOptions(TypedDict, total=False):
    """
    What a wall of cubes looks like, as the options of a picture say it.

    They are the ones of ``PictureOptions`` meaning something on a wall,
    and mean the same. A cube there is held to show one side, and none is
    solved or turned: ``mode``, ``mask``, ``orientation``, ``overlay``
    and ``trails`` are refused.

    - ``palette``: the one the photo was reduced to when left out.
    - ``shape``: ``balls`` and ``pillow`` make every cube one, ``twisted``
      bends the whole wall and ``apart`` opens all of it.
    - ``image_size``: the longest side of the image, 1320 pixels by
      default; the other one follows the wall.
    - ``rotation``: the wall is seen from the front by default. It has
      nothing to show from behind.
    - ``drawing``: dots, lines and pixels follow the size of the cubes.
    - ``quality``: a ``poster`` grows with the number of pixels far more
      than with the one of cubes. It refuses the shapes that bend,
      ``pillow`` and ``twisted``.
    """

    palette: str
    material: str | Material
    shape: str | Shape
    image_size: int
    rotation: str
    distance: float
    lighting: str | Look
    scenery: str | Scenery
    drawing: str | Drawing
    quality: str


class MosaicPageOptions(MosaicOptions, total=False):
    """
    What a wall of cubes is in a web page, on top of ``MosaicOptions``.

    - ``image_size``: the longest side of the wall, in pixels of the page,
      480 by default.
    - ``speed``: how fast the materials that live do, 1 by default.
    - ``title``: what the page is called, the size of the wall by default.
    """

    speed: float
    title: str


class MosaicWindowOptions(MosaicOptions, total=False):
    """
    What belongs to the window of a wall, on top of ``MosaicOptions``.

    Nothing turns in it: what is about moves is refused.

    - ``speed``: how fast the materials that live do, 1 by default.
    - ``window_size``, ``debug``: as in ``WindowOptions``, the window
      having the proportions of the wall when no size is said.
    """

    speed: float
    window_size: tuple[int, int] | None
    debug: bool


def size_argument(size: str) -> tuple[int, int]:
    """
    Read the size of a window, as a command line writes it.

    Args:
        size: The width and the height, e.g. ``800x600``.

    Returns:
        The width and the height, in pixels.

    """
    width, height = size.split('x')

    return (int(width), int(height))


@dataclass(frozen=True, slots=True)
class Option:
    """
    What is known of an option, outside of its type.

    ``values`` is the registry an option names its values in, empty for
    one taking anything: it is held, not copied, so a value registered
    later is a value of the option. ``read`` turns a command line
    argument into the option, and is ``bool`` for a mere flag. ``default``
    says in words what one without any registry is when it is left out.
    """

    summary: str
    values: Mapping[str, object] = field(default_factory=dict)
    read: Callable[[str], object] = str
    metavar: str = 'NAME'
    default: str = ''

    @property
    def help(self) -> str:
        """
        Describe the option on one line, its values included.

        Returns:
            The summary, followed by the values, the default one first
            and said to be.

        """
        if self.values:
            first, *others = self.values
            names = ', '.join([f'{ first } (default)', *others])

            return f'{ self.summary }: { names }'

        if self.default:
            return f'{ self.summary } (default: { self.default })'

        return self.summary


# Every option of every output, by name.
OPTIONS: dict[str, Option] = {
    'mode': Option(
        'Display mode, e.g. oll, pll, f2l', default='every sticker shown',
    ),
    'mask': Option('Display mask', metavar='MASK'),
    'orientation': Option(
        'Orientation the cube is held in, e.g. DF', metavar='FACES',
        default='as it is',
    ),
    'palette': Option(
        'Color palette', default='studio, or default in classic lighting',
    ),
    'material': Option('What the pieces are made of', MATERIALS),
    'shape': Option('Form of the pieces', SHAPES),
    'image_size': Option(
        'Width and height of the image, or of the window',
        read=int, metavar='PIXELS',
        default='512, 256 in a strip, 1320 for a mosaic, 480 in a page',
    ),
    'rotation': Option(
        "Camera rotation string, e.g. 'y45x-34'",
        read=rotation_argument, metavar='ROTATION',
        default='y45x-34, or the front of a mosaic',
    ),
    'distance': Option(
        'Camera distance from the cube center',
        read=float, metavar='DISTANCE', default='10',
    ),
    'lighting': Option('How the light falls', LIGHTINGS),
    'scenery': Option('What surrounds the cube', SCENERIES),
    'drawing': Option('Graphic style of the image', DRAWINGS),
    'overlay': Option('Analysis painted on the stickers', OVERLAYS),
    'quality': Option('How the image is computed', QUALITIES),
    'trails': Option(
        'Algorithm whose moves leave trails of light', metavar='MOVES',
    ),
    'columns': Option(
        'How many drawings a row of the strip holds',
        read=int, metavar='COUNT', default='4',
    ),
    'feel': Option('How a layer turns', FEELS),
    'shutter': Option(
        'Share of the time between two images the shutter is open, 0 to 1',
        read=float, metavar='SHARE', default='0',
    ),
    'speed': Option(
        'How fast everything goes, 0.5 for twice as slow',
        read=float, metavar='FACTOR', default='1',
    ),
    'camera': Option('Who holds the camera', CAMERAS),
    'voice': Option('What the moves sound like', VOICES),
    'title': Option(
        'What the page is called', metavar='TEXT', default='its algorithm',
    ),
    'move_duration': Option(
        'How long a quarter turn lasts', read=float, metavar='SECONDS',
        default='0.28',
    ),
    'frame_rate': Option(
        'Images per second of the animation', read=float, metavar='RATE',
        default='25, or as the screen in a page',
    ),
    'loop': Option(
        'How many times the animation plays, 0 for ever',
        read=int, metavar='TIMES', default='0, or 1 in a terminal',
    ),
    'hold_start': Option(
        'How long the first image is held', read=float, metavar='SECONDS',
        default='1',
    ),
    'hold_end': Option(
        'How long the last image is held', read=float, metavar='SECONDS',
        default='1',
    ),
    'lossless': Option('Keep every pixel of a WebP', read=bool),
    'dither': Option('Hide the bands of color of a GIF', read=bool),
    'window_size': Option(
        'Size of the window, e.g. 800x600',
        read=size_argument, metavar='WIDTHxHEIGHT', default='720x720',
    ),
    'debug': Option(
        'Monitor the performance in the title of the window', read=bool,
    ),
    'show_axes': Option('Show the X/Y/Z axes in the window', read=bool),
}

# Options whose name is not the one of the field they land in.
RENAMED = {'lighting': 'look', 'move_duration': 'duration'}


def option_names(kind: type) -> list[str]:
    """
    List the options an output takes.

    Args:
        kind: The ``TypedDict`` of the output, ``PictureOptions`` for
            instance.

    Returns:
        The names of its options, in the order they are declared.

    """
    return list(inspect.get_annotations(kind))


def unknown_name(what: str, name: str, known: Collection[str]) -> str:
    """
    Say what exists, for a name that does not.

    Args:
        what: What was being named, e.g. ``material``.
        name: The name that means nothing.
        known: The names that would have.

    Returns:
        The message of the error, giving the closest name and all of them.

    """
    close = get_close_matches(name, known, n=1)
    hint = f', did you mean "{ close[0] }"?' if close else '.'

    return (
        f'Unknown { what } "{ name }"{ hint } '
        f'Available: { ", ".join(known) }'
    )


def check_options(kind: type, options: Mapping[str, object]) -> None:
    """
    Refuse the options an output does not take.

    Args:
        kind: The ``TypedDict`` of the output.
        options: The options it is given.

    Raises:
        UnknownOptionError: When one of them is not an option of it.

    """
    known = option_names(kind)

    for name in options:
        if name not in known:
            msg = unknown_name('option', name, known)
            raise UnknownOptionError(msg)


def resolve_option(name: str, value: object) -> object:
    """
    Read the value of an option, given by its name or as it is.

    Args:
        name: The name of the option.
        value: The value it is given.

    Returns:
        The value of the registry when it is named, the value itself
        otherwise.

    Raises:
        UnknownOptionError: When the option has no such value.
        TypeError: When the value is neither a name nor a value of the
            kind the option takes.
        ValueError: When a number is infinite, not a number, or too long
            for a float.

    """
    values = OPTIONS[name].values

    if not values:
        # A pace that is no number would never come to its end
        if isinstance(value, int | float) and not is_finite_number(value):
            msg = f'{ name } must be a finite number'
            raise ValueError(msg)

        return value

    if isinstance(value, str):
        if value not in values:
            msg = unknown_name(name, value, values)
            raise UnknownOptionError(msg)

        return values[value]

    kind = type(next(iter(values.values())))

    if not isinstance(value, kind):
        msg = f'{ name } takes a name or a { kind.__name__ }, got { value !r}'
        raise TypeError(msg)

    # A value is told apart by its name: under one nobody registered, it
    # would be drawn as something else.
    if (named := getattr(value, 'name', None)) and named not in values:
        msg = unknown_name(name, named, values)
        raise UnknownOptionError(msg)

    return value


def land_options(
        options: Mapping[str, object],
        fields: Collection[str],
) -> dict[str, Any]:
    """
    Turn options into the fields of the object holding them.

    An option left empty is left out, the default of the field answering
    for it. An option landing in none of the fields is left out too: it
    belongs to another object, and ``check_options()`` is what refuses
    the ones belonging nowhere.

    Args:
        options: The options, by name.
        fields: The fields of the object to build.

    Returns:
        The value of every field the options settle.

    """
    return {
        landing: resolve_option(name, value)
        for name, value in options.items()
        if (landing := RENAMED.get(name, name)) in fields
        # An algorithm is a list, which no set can look for
        and value is not None and value != ''  # ruff: ignore[compare-to-empty-string]
    }

# 3D rendering

![Eight looks of the same cube](images/hero.webp)

Everything here is drawn by the library, with the code next to it. The fastest way to choose is to look:

```bash
pip install 'cubing-algs[opengl]' pillow

# A window: one key per option, and the code of what is shown in the terminal
python -m cubing_algs showroom

# No screen? A page with every look, its Python and its command, 3.4 MiB
python -m cubing_algs showroom --sheet showroom.html
```

- [In one minute](#in-one-minute)
- [The looks](#the-looks): [material](#material), [shape](#shape),
  [scenery](#scenery), [drawing](#drawing), [lighting](#lighting),
  [overlay](#overlay), [quality](#quality), [feel](#feel), [camera](#camera)
- [Combinations](#combinations)
- [Films](#films)
- [Every option](#every-option)
- [Every output](#every-output)
- [The window](#the-window)
- [Command line](#command-line)
- [Limits](#limits)
- [Diagnosing](#diagnosing)

## In one minute

```python
from pathlib import Path

from cubing_algs import Algorithm, VCube

cube = VCube()
cube.rotate("R U R' U'")

# The bytes of a PNG: no display server, no window
Path('cube.png').write_bytes(cube.render(material='lava', scenery='night'))

# An algorithm being played, on a solved cube
algo = Algorithm.parse_moves("R U R' U'")
algo.animate('sexy.webp', feel='magnetic', scenery='day')

# A window to turn it in
cube.view(shape='pillow')
```

`VCube` draws the cube as it stands. `Algorithm` applies itself to a solved cube
first, of the size given first, and dims the stickers it leaves alone:

```python
algo.render()                          # What the algorithm changed
algo.render(5, impact_mask=False)      # A 5x5x5, every sticker shown
```

All the methods take their options by keyword, and refuse one they do not know with
an `UnknownOptionError` naming the ones there are. Every option goes with the
others: `material='marble', shape='twisted', drawing='riso'` is a picture as well.

## The looks

Each value is shown alone, the rest being left as it is by default. Pictures are
transparent without a `scenery`: the dark backdrop is the one of this page.

### Material

| ![material stickerless](images/material-stickerless.webp) | ![material stickers](images/material-stickers.webp) | ![material frosted](images/material-frosted.webp) | ![material metal](images/material-metal.webp) |
|---|---|---|---|
| `stickerless` | `stickers` | `frosted` | `metal` |
| ![material clay](images/material-clay.webp) | ![material glass](images/material-glass.webp) | ![material hologram](images/material-hologram.webp) | ![material neon](images/material-neon.webp) |
| `clay` | `glass` | `hologram` | `neon` |
| ![material lava](images/material-lava.webp) | ![material galaxy](images/material-galaxy.webp) | ![material iridescent](images/material-iridescent.webp) | ![material marble](images/material-marble.webp) |
| `lava` | `galaxy` | `iridescent` | `marble` |

- **`stickerless`** (default): plastic molded in the colors
- **`stickers`**: black plastic, colored stickers
- **`frosted`**: translucent plastic
- **`metal`**: anodized aluminium
- **`clay`**: dull and bare
- **`glass`**: the other side shows through; truly bent in `poster`
- **`hologram`**: made of light, every side seen
- **`neon`**: lit stickers in a dark room
- **`lava`**: glows through its crust, and flows
- **`galaxy`**: a cloud of stars, which drifts
- **`iridescent`**: a film of oil: made to be looked at, not to be read
- **`marble`**: veined stone

```python
cube.render(material='glass', scenery='day')
```

A vein or a crack stays on its piece when a layer turns. `lava` and `galaxy` live
in an animation, and in a window even when nothing turns. `hologram`, `neon`, `lava`
and `galaxy` spill a halo, at its best over something dark.

### Shape

| ![shape cube](images/shape-cube.webp) | ![shape balls](images/shape-balls.webp) | ![shape pillow](images/shape-pillow.webp) | ![shape twisted](images/shape-twisted.webp) |
|---|---|---|---|
| `cube` | `balls` | `pillow` | `twisted` |
| ![shape apart](images/shape-apart.webp) |  |  |  |
| `apart` |  |  |  |

- **`cube`** (default): the plain one
- **`balls`**: a ball for every piece
- **`pillow`**: its corners pressed into a ball
- **`twisted`**: turned on itself, layers still turn
- **`apart`**: opened, as Tab does in a window

```python
cube.render(shape='twisted', material='metal')
```

### Scenery

| ![scenery none](images/scenery-none.webp) | ![scenery day](images/scenery-day.webp) | ![scenery night](images/scenery-night.webp) | ![scenery red](images/scenery-red.webp) |
|---|---|---|---|
| `none` | `day` | `night` | `red` |
| ![scenery water](images/scenery-water.webp) | ![scenery rose](images/scenery-rose.webp) | ![scenery training](images/scenery-training.webp) | ![scenery training-dark](images/scenery-training-dark.webp) |
| `water` | `rose` | `training` | `training-dark` |
| ![scenery space](images/scenery-space.webp) |  |  |  |
| `space` |  |  |  |

- **`none`** (default): a transparent background
- **`day`**: pale grey
- **`night`**: black, for what shines
- **`red`**: red
- **`water`**: deep green, a clear reflection
- **`rose`**: pink
- **`training`**: the empty room of a fighting game, ruled on every side
- **`training-dark`**: the same room, its lights out
- **`space`**: the void and a few stars, the cube floating in it

```python
cube.render(scenery='water')
```

A scenery is a ground, which takes the shadow of the cube and reflects it. The
picture is then opaque, and the cube a little smaller. The ground goes away once it is
looked at from below. The walls of a room stay, and `space` has no ground at all: no
shadow, no reflection, and nothing to draw over the desktop of a transparent window.

What is behind the cube is only seen, through glass too in the `poster` quality:
a metal goes on reflecting the studio. A room is painted in the colors one likes:

```python
from dataclasses import replace

from cubing_algs.display.options import SCENERIES

cube.render(scenery=replace(SCENERIES['training'], ground='#f3e3c3', ink='#7a4b2a'))
```

### Drawing

| ![drawing photo](images/drawing-photo.webp) | ![drawing comic](images/drawing-comic.webp) | ![drawing blueprint](images/drawing-blueprint.webp) | ![drawing riso](images/drawing-riso.webp) |
|---|---|---|---|
| `photo` | `comic` | `blueprint` | `riso` |
| ![drawing pixel](images/drawing-pixel.webp) |  |  |  |
| `pixel` |  |  |  |

- **`photo`** (default): what the light does
- **`comic`**: flat tones, dots and ink
- **`blueprint`**: the edges alone, on squared paper
- **`riso`**: printed with three inks
- **`pixel`**: a sprite of 72 pixels a side

```python
cube.render(drawing='blueprint', material='glass')    # Its hidden edges too
```

`comic`, `blueprint` and `pixel` take the place of the light, `riso` prints the
finished picture. A `blueprint` has no color: of a material, it only keeps whether
one sees through it.

### Lighting

| ![lighting studio](images/lighting-studio.webp) | ![lighting classic](images/lighting-classic.webp) |
|---|---|
| `studio` | `classic` |

- **`studio`** (default): softboxes, shadows between the pieces
- **`classic`**: one lamp, colors close to the palette

```python
cube.render(lighting='classic', material='stickers')  # The former rendering
cube.render(material='stickers')                      # Stickers in the studio
cube.render(palette='default')                        # The former colors
```

Without a `palette`, the studio uses its own, `studio`, whose colors are those of
true plastic, and `classic` uses `default`. The one asked for always wins.

### Overlay

| ![overlay none](images/overlay-none.webp) | ![overlay mobility](images/overlay-mobility.webp) | ![overlay impact](images/overlay-impact.webp) | ![overlay cycles](images/overlay-cycles.webp) |
|---|---|---|---|
| `none` | `mobility` | `impact` | `cycles` |
| ![overlay ergonomics](images/overlay-ergonomics.webp) |  |  |  |
| `ergonomics` |  |  |  |

- **`none`** (default): the colors of the stickers
- **`mobility`**: how many moves carried each
- **`impact`**: how far each ended from its place
- **`cycles`**: which pieces trade places
- **`ergonomics`**: how awkward its moves are for a right hand

The pictures show a T perm. An overlay reads the algorithm, or the history of a cube,
and heats up as an animation plays. A mask has the last word over it. `legend()` gives
its scale:

```python
from cubing_algs.display.gl import legend

algo.render(overlay='mobility')

scale = legend("R U R' U'", 'mobility')
print(scale.title, scale.low, scale.high, scale.color(3))
# Mobility 0.0 3.0 #ffd9d0
```

### Quality

| ![quality realtime](images/quality-realtime.webp) | ![quality poster](images/quality-poster.webp) |
|---|---|
| `realtime` | `poster` |

- **`realtime`** (default): milliseconds
- **`poster`**: seconds: the light is followed from bounce to bounce

```python
cube.render(quality='poster', material='glass', image_size=256)
```

A `poster` is for a picture to be printed: glass bends what is behind it, colors spill
on one another, shadows are soft. A window shows the real time while something moves,
and refines the picture once nothing does. See [what it costs](#limits).

### Feel

| ![feel smooth](images/feel-smooth.webp) | ![feel magnetic](images/feel-magnetic.webp) | ![feel spring](images/feel-spring.webp) | ![feel robot](images/feel-robot.webp) |
|---|---|---|---|
| `smooth` | `magnetic` | `spring` | `robot` |

- **`smooth`** (default): starts and stops gently
- **`magnetic`**: snaps onto its place, rings once
- **`spring`**: swings past its place
- **`robot`**: even, twice as fast, then waits

```python
algo.animate('spring.webp', feel='spring', shutter=0.5)
```

`shutter` blurs what moves along its way, as a camera does: 0.5 is the one of a film.
`speed=0.5` plays everything twice as slowly.

### Camera

| ![camera fixed](images/camera-fixed.webp) | ![camera director](images/camera-director.webp) |
|---|---|
| `fixed` | `director` |

- **`fixed`** (default): where `rotation` puts it
- **`director`**: goes where each move is best seen

```python
algo.animate('film.webp', camera='director')
```

In a window, dragging the mouse takes the camera from the director, and Space gives it
back.

## Combinations

A few that go well together.

### Embers

![Embers](images/choice-embers.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("R U R' U'")
image = cube.render(material='lava', shape='pillow', scenery='night')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "R U R' U'" --render cube.png --material lava --shape pillow --scenery night
```

### Glass beads

![Glass beads](images/choice-glass-beads.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
image = cube.render(
    material='glass',
    shape='balls',
    scenery='day',
    quality='poster',
)
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "" --render cube.png --material glass --shape balls --scenery day --quality poster
```

### Cast metal

![Cast metal](images/choice-cast-metal.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("F L F U' R U F2 L2 U' L' B D' B' L2 U")
image = cube.render(material='metal', shape='pillow', scenery='water')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "F L F U' R U F2 L2 U' L' B D' B' L2 U" --render cube.png --material metal --shape pillow --scenery water
```

### Ink

![Ink](images/choice-ink.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("R U R' U' R' F R2 U' R' U' R U R' F'")
image = cube.render(drawing='comic', shape='twisted', scenery='day')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "R U R' U' R' F R2 U' R' U' R U R' F'" --render cube.png --drawing comic --shape twisted --scenery day
```

### Neon signs

![Neon signs](images/choice-neon-signs.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
image = cube.render(material='neon', shape='apart', scenery='night')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "" --render cube.png --material neon --shape apart --scenery night
```

### Soft stone

![Soft stone](images/choice-soft-stone.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("U' L' U' F' R2 B' R F U B2 U B' L U' F U R F'")
image = cube.render(material='marble', shape='twisted', scenery='rose')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "U' L' U' F' R2 B' R F U B2 U B' L U' F U R F'" --render cube.png --material marble --shape twisted --scenery rose
```

### T perm, drawn with light

![T perm, drawn with light](images/choice-t-perm-drawn-with-light.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("R U R' U'")
image = cube.render(
    material='glass',
    scenery='night',
    trails="R U R' U' R' F R2 U' R' U' R U R' F'",
)
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "R U R' U'" --render cube.png --material glass --scenery night --trails "R U R' U' R' F R2 U' R' U' R U R' F'"
```

### Exploded view

![Exploded view](images/choice-exploded-view.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("R U R' U'")
image = cube.render(
    drawing='blueprint',
    material='glass',
    shape='apart',
    scenery='day',
)
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "R U R' U'" --render cube.png --drawing blueprint --material glass --shape apart --scenery day
```

### Ghost of a checkerboard

![Ghost of a checkerboard](images/choice-ghost-of-a-checkerboard.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("U2 D2 R2 L2 F2 B2")
image = cube.render(material='hologram', scenery='night')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "U2 D2 R2 L2 F2 B2" --render cube.png --material hologram --scenery night
```

### Sweets

![Sweets](images/choice-sweets.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("F2 R' B' U R' L F' L F' B D' R B L2")
image = cube.render(shape='balls', scenery='rose', quality='poster')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "F2 R' B' U R' L F' L F' B D' R B L2" --render cube.png --shape balls --scenery rose --quality poster
```

### Sprite

![Sprite](images/choice-sprite.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("F2 R' B' U R' L F' L F' B D' R B L2")
image = cube.render(drawing='pixel', scenery='water')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "F2 R' B' U R' L F' L F' B D' R B L2" --render cube.png --drawing pixel --scenery water
```

### Three inks

![Three inks](images/choice-three-inks.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("F L F U' R U F2 L2 U' L' B D' B' L2 U")
image = cube.render(drawing='riso', material='frosted', scenery='day')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "F L F U' R U F2 L2 U' L' B D' B' L2 U" --render cube.png --drawing riso --material frosted --scenery day
```

### Training mode

![Training mode](images/choice-training-mode.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("F L F U' R U F2 L2 U' L' B D' B' L2 U")
image = cube.render(material='stickers', scenery='training')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "F L F U' R U F2 L2 U' L' B D' B' L2 U" --render cube.png --material stickers --scenery training
```

### After hours

![After hours](images/choice-after-hours.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("U2 D2 R2 L2 F2 B2")
image = cube.render(material='neon', scenery='training-dark')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "U2 D2 R2 L2 F2 B2" --render cube.png --material neon --scenery training-dark
```

### Adrift

![Adrift](images/choice-adrift.webp)

```python
from pathlib import Path

from cubing_algs import VCube

cube = VCube()
cube.rotate("R U R' U'")
image = cube.render(shape='apart', scenery='space')
Path('cube.png').write_bytes(image)
```

```bash
python -m cubing_algs apply "R U R' U'" --render cube.png --shape apart --scenery space
```

### A film of it

![A film of it](images/choice-a-film-of-it.webp)

```python
from cubing_algs import VCube

VCube().animate(
    "R U R' U'",
    'cube.webp',
    material='marble',
    scenery='day',
    feel='magnetic',
    camera='director',
    shutter=0.5,
)
```

```bash
python -m cubing_algs animate "R U R' U'" --out cube.webp --material marble --scenery day --feel magnetic --camera director --shutter 0.5
```

## Films

![A 5x5x5 of glass solved by its slices](images/film-slices-5x5.webp)

`quality='poster'` follows the light in an animation too. Glass then bends what is
behind it, and its shadow takes the colors of the cube, as under a stained glass window:

```python
from cubing_algs import Algorithm, VCube
from cubing_algs.transform.invert import invert_moves

slices = Algorithm.parse_moves("3R 3U 3R' 3U' 2-4Uw 2-4Rw 2-4Uw' 2-4Rw'")

cube = VCube(size=5)
cube.rotate(slices.transform(invert_moves))
cube.animate(
    slices,
    'slices.webp',
    material='glass',
    palette='neon',
    scenery='day',
    quality='poster',
    image_size=128,
)
```

The camera of the film above goes its own way, which no option says: it dives, stands
still while the moves are played, and swings once the cube is solved.
[`examples/gl_film.py`](../examples/gl_film.py) is that camera, to be changed at will.
It films these two as well:

| ![A T perm on a cube of glass](images/film-t-perm.webp) | ![A 7x7x7 of metal balls leaving its checkerboard](images/film-slices-7x7.webp) |
|---|---|
| `t-perm` | `slices-7x7` |

```bash
# A draft first, then the film: a few seconds an image
python examples/gl_film.py slices-5x5 --size 200 --paths 16 --rate 15
python examples/gl_film.py slices-5x5 --out slices.webp
```

Fewer `--paths` leave some grain. These films were drawn at 800 pixels, 64 to 112 paths,
then cleaned of it (`nlmeans` of ffmpeg) and reduced.

## Every option

What the cube is, wherever it goes:

| Option | Values, the default first | What it says |
|---|---|---|
| `mode` | every sticker shown | Display mode, e.g. oll, pll, f2l |
| `mask` | none | Display mask |
| `orientation` | as it is | Orientation the cube is held in, e.g. DF |
| `palette` | studio, or default in classic lighting | Color palette |
| `material` | **`stickerless`**, `stickers`, `frosted`, `metal`, `clay`, `glass`, `hologram`, `neon`, `lava`, `galaxy`, `iridescent`, `marble` | What the pieces are made of |
| `shape` | **`cube`**, `balls`, `pillow`, `twisted`, `apart` | Form of the pieces |
| `overlay` | **`none`**, `mobility`, `impact`, `cycles`, `ergonomics` | Analysis painted on the stickers |

What a picture is:

| Option | Values, the default first | What it says |
|---|---|---|
| `image_size` | 512, 256 in a strip, 1320 for a mosaic, 480 in a page | Width and height of the image, or of the window |
| `rotation` | y45x-34, or the front of a mosaic | Camera rotation string, e.g. 'y45x-34' |
| `distance` | 10 | Camera distance from the cube center |
| `lighting` | **`studio`**, `classic` | How the light falls |
| `scenery` | **`none`**, `day`, `night`, `red`, `water`, `rose`, `training`, `training-dark`, `space` | What surrounds the cube |
| `drawing` | **`photo`**, `comic`, `blueprint`, `riso`, `pixel` | Graphic style of the image |
| `quality` | **`realtime`**, `poster` | How the image is computed |
| `trails` | none | Algorithm whose moves leave trails of light |
| `columns` | 4 | How many drawings a row of the strip holds |

How it moves:

| Option | Values, the default first | What it says |
|---|---|---|
| `feel` | **`smooth`**, `magnetic`, `spring`, `robot` | How a layer turns |
| `shutter` | 0 | Share of the time between two images the shutter is open, 0 to 1 |
| `speed` | 1 | How fast everything goes, 0.5 for twice as slow |
| `camera` | **`fixed`**, `director` | Who holds the camera |
| `move_duration` | 0.28 | How long a quarter turn lasts |

What a file, a page or a window adds:

| Option | Values, the default first | What it says |
|---|---|---|
| `frame_rate` | 25, or as the screen in a page | Images per second of the animation |
| `loop` | 0, or 1 in a terminal | How many times the animation plays, 0 for ever |
| `hold_start` | 1 | How long the first image is held |
| `hold_end` | 1 | How long the last image is held |
| `lossless` | off | Keep every pixel of a WebP |
| `dither` | off | Hide the bands of color of a GIF |
| `voice` | **`music-box`**, `bass`, `glass` | What the moves sound like |
| `title` | its algorithm | What the page is called |
| `window_size` | 720x720 | Size of the window, e.g. 800x600 |
| `debug` | off | Monitor the performance in the title of the window |
| `show_axes` | off | Show the X/Y/Z axes in the window |

An output refuses the options that mean nothing to it. Which ones each takes, and the
details of all of them, are in the docstrings of `cubing_algs.display.options`:

```python
from cubing_algs.display import options

help(options.PictureOptions)     # render(), show_3d(), and all that follow
help(options.StripOptions)       # strip()
help(options.AnimationOptions)   # animate()
help(options.PlayOptions)        # play_3d()
help(options.WindowOptions)      # view()
help(options.PageOptions)        # to_html()
help(options.ModelOptions)       # to_model()
help(options.SoundOptions)       # to_wav()
help(options.MosaicOptions)      # Mosaic.render()
```

A name can be replaced by a value of one's own, made from a registered one:

```python
from dataclasses import replace

from cubing_algs.display.options import SCENERIES

dusk = replace(SCENERIES['night'], shine=0.9)
cube.render(scenery=dusk)
```

## Every output

### Animations

The extension says what is written:

| File | Colors | Background | Weight, four moves |
|---|---|---|---|
| `.webp` | all of them | soft edges and halos over any page | 400 KiB |
| `.gif` | 256, mixed by `dither=True` | cut out, halos lost without a scenery | 760 KiB |
| `.png` | all of them | soft | one numbered file per image |

```python
algo.animate('sexy.gif', scenery='day', dither=True, image_size=256)
algo.animate('exact.webp', lossless=True, image_size=256)
algo.animate('slow.webp', move_duration=0.6, frame_rate=50, loop=1, image_size=128)
```

A timed algorithm plays at the speed it was made, its recognition pauses kept, and a
written pause `.` holds the cube for a second. `timetable()` gives the dates without
drawing anything:

```python
from cubing_algs.display.gl import timetable

Algorithm.parse_moves('R@0 U@120 F@240 R@1500').animate('solve.webp')

for cue in timetable("R U2 R'"):
    print(cue.move, round(cue.start, 2), round(cue.duration, 2))
# R 0.0 0.28
# U2 0.28 0.39
# R' 0.67 0.28
```

### Strip

![The four moves of an algorithm, one after the other](images/strip.webp)

Every move caught halfway, for a page nothing plays on. `image_size` is the side of a
drawing; the scale of an `overlay` goes under.

```python
algo.strip(overlay='mobility', scenery='day', columns=4)
```

### Trails and fingerprints

![The way the stickers take through an algorithm](images/fingerprint.webp)

`trails` draws the way the stickers take around a cube. A fingerprint draws nothing
else, and repeats the algorithm until every sticker is back, for the curves to close.

```python
cube.render(trails="R U R' U'", scenery='night')
algo.fingerprint(scenery='night')
```

### Duel

![Two algorithms solving the same case, the first one done](images/duel.webp)

Two algorithms from the same cube, each in the time `ergonomics` estimates for a hand.
They must leave the cube in the same state, unless `check=False`.

```python
from cubing_algs.display.gl import Duel

case = VCube()
case.rotate("F R U' R' U R U R2 F' R U R U' R'")

duel = Duel(
    case,
    "R U R' U' R' F R2 U' R' U' R U R' F'",
    "U F2 U' F2 D R2 B2 U B2 D' R2",
    labels=('T perm', 'Fewest moves'),
)
for side in duel.contenders():
    print(side.label, len(side.moves), round(side.time, 2))
# T perm 14 2.92
# Fewest moves 11 3.53

duel.render()
duel.animate('duel.webp', camera='director', image_size=128)
duel.view()
```

### Identicon

![The cubes of four texts](images/identicon.webp)

The cube standing for a text, always the same one. An option given wins over its own.

```python
from cubing_algs.display.gl import identicon

seal = identicon('cubing-algs', version=1)
print(seal.algorithm)
# F2 B2 R2 U2 R F2 R D2 F' L' F2 L' B U'
print(seal.options['material'], seal.options['scenery'])
# lava night

seal.render(image_size=128, scenery='day')
```

### Mosaic

![A cube of lava drawn with a wall of cubes](images/mosaic.webp)

A photo drawn by the faces of a wall of cubes, and the moves making each of them. The
page it writes is its assembly plan, to print or to tick. The photo is a JPEG, PNG, WebP,
GIF, BMP or TIFF, read by Pillow; any other format, AVIF and HEIC included, is refused.
So is a photo whose proportions ask for more than 15,000 cubes, with a `MosaicError`.

```python
from cubing_algs.display.gl import Mosaic

mosaic = Mosaic.from_image('cube.png', width=12)
mosaic.render(image_size=600)
mosaic.algorithm(0, 0)           # The moves of the top left cube
mosaic.to_html('plan.html')
```

### Web page

One file to open, to mail or to host: play, pause, orbit, click a move. The browser
draws it with WebGL 2, and nothing is asked of the network.

```python
from cubing_algs.display.gl import WebPage

algo.to_html('sexy.html', material='marble', voice='glass')

page = WebPage.gather('Two cubes', [algo.to_html(), cube.to_html()])
page.write('two.html')
```

In a notebook, the `WebPage` shows itself; the plan of a mosaic is printed from its file.

### Object, terminal, sound

```python
# To turn in a web page (.glb) or in a room (.usdz)
algo.to_model('sexy.glb', material='metal')

# True images in a terminal reading the protocol of Kitty, half blocks elsewhere
algo.show_3d(image_size=16)
algo.play_3d(image_size=8, speed=4)

# A note per face: music-box, bass or glass. Ten minutes at the most
algo.to_wav('sexy.wav', voice='glass')
```

## The window

```
cubing-algs viewer
  Drag             Orbit the cube
  Ctrl Drag        Carry the window across the screen
  Wheel            Zoom in and out
  R U F L D B      Turn a face
  M E S            Turn a slice
  X Y Z            Turn the whole cube
  Shift            Primes a face turn as in R'
  Ctrl             Doubles a face turn as in R2
  Alt              Widen a face turn, as in Rw
  Space            Frame the cube again
  Backspace        Put the cube back as it was
  Tab              Open the cube up, and put it back together
  F2               Show the X/Y/Z axes, red green blue
  F3               Monitor the rendering performance
  F4               Print a performance report
  F5               Turn the vsync on and off
  F12              Write a screenshot
  Esc, Q           Close the window
```

`F3` writes the frame rate, the processor time and the GPU time in the title, and `F4`
prints a full report. A rate held by the vsync is the one of the screen and nothing
else, so `F5` frees the frames from it.

```
cubing-algs debug - 240 frames over 2.4 s, 0 dropped
  frame      10.02 ms   min   9.81   p95  10.42   max  22.40
  advance     0.41 ms   min   0.30   p95   0.62   max   1.90
  draw        1.32 ms   min   1.10   p95   1.71   max   3.40
  swap        8.21 ms   min   7.60   p95   8.80   max   9.10   vsync on
  gpu         0.72 ms   min   0.61   p95   0.94   max   1.60
  headroom  83%   budget 10.00 ms (100 Hz screen)
  scene     26 instances, 1456 triangles, 2.5 KiB
  target    720x720, 8 samples, 2 draw calls
  context   Mesa Intel(R) Iris(R) Xe Graphics - 4.6
```

### Driving it

For an orientation pushed from outside, or moves queued while the window is open, build
the viewer directly. Its state can be reached while it runs:

```python
from cubing_algs.display.gl import OrientationTracker, Quat, Viewer

# This sensor's own axis convention - the driver decoding its raw
# bytes is the one that knows this value.
basis = Quat(w=0.7071067811865476, x=-0.7071067811865476, y=0.0, z=0.0)
tracker = OrientationTracker(basis=basis)
viewer = Viewer(cube, mode='f2l', debug=True, orientation=tracker)

tracker.update(w=1.0, x=0.0, y=0.0, z=0.0)  # Raw quaternion of a bluetooth cube
viewer.push("R U R'")                       # Queue moves to be played
viewer.run()
```

`push()` is safe to call from a producer thread, and dates what it is handed: the cube
turns at the cadence of whoever is pushing, a single move behind it. A producer stamping
its moves - `R@100` - is honored as well.

### On the desktop

The window belongs to `GlfwHost`, which `run()` builds behind the scenes. Reaching for it
directly lays a cube on the desktop, without background nor decoration, above everything:

```python
from cubing_algs.display.gl.host import GlfwHost

GlfwHost(viewer, transparent=True).run()
```

A compositor is free to refuse, and says so in a logged line. A transparent visual and a
multisampled window being mutually exclusive on some drivers, the cube is then antialiased
offscreen and copied to the window; `msaa=False` draws straight into it instead. `Ctrl` and
the left button carry a window that has no bar to grab.
`examples/gl_transparent_window.py` is a subclass overriding `frame()` alone.

`hide()` and `show()` take a window off the screen without giving it back, for a tray or a
launcher, and `visible=False` opens one already hidden. The loop goes on behind it: moves
are played, a tracker catches up. The keys closing a window go through `on_close()`, so a
host driven from outside can put its window away instead.

## Command line

Every option above is an argument, `--move-duration` for `move_duration`, and
`--help` lists them all with their values and their defaults. `--image-size` counts
pixels, where `--size` counts the cubies of an edge. An option no output reads is
reported as a warning.

```bash
# A cube, once an algorithm is applied
python -m cubing_algs apply "R U R' U'" --render cube.png
python -m cubing_algs apply "R U R' U'" --render lava.png --material lava --shape pillow --scenery night
python -m cubing_algs apply "R U R' U'" --render oll.png --mode oll --size 5 --image-size 256
python -m cubing_algs apply "" --render poster.png --material glass --scenery day --quality poster --image-size 128
python -m cubing_algs apply "R U R' U'" --render heat.png --overlay mobility
python -m cubing_algs apply "R U R' U'" --view --drawing comic --feel spring
python -m cubing_algs apply "R U R' U'" --terminal --scenery rose
python -m cubing_algs apply "R U R' U'" --model cube.glb --material metal

# An algorithm being played
python -m cubing_algs animate "R U R' U'" --out sexy.webp
python -m cubing_algs animate "R U R' U'" --out sexy.gif --scenery day --speed 0.5
python -m cubing_algs animate "R U R' U'" --out film.webp --camera director --feel magnetic --shutter 0.5 --image-size 256
python -m cubing_algs animate "R U R' U'" --terminal --speed 2
python -m cubing_algs animate "R U R' U'" --model sexy.glb
python -m cubing_algs animate "R U R' U'" --html sexy.html --drawing blueprint --voice glass

# A tune
python -m cubing_algs wav "R U R' U'" --out sexy.wav --voice glass

# The way of the stickers, alone
python -m cubing_algs fingerprint "R U R' U'" --out fingerprint.png --scenery night

# Every move on a page
python -m cubing_algs strip "R U R' U'" --out strip.png --columns 2
python -m cubing_algs strip "R U R' U'" --out heat.png --overlay mobility --drawing comic --scenery rose

# Two algorithms side by side
python -m cubing_algs duel "R L" "L R" --labels Left Right --animate duel.webp
python -m cubing_algs duel "R L" "L R" --view --material glass

# The cube of a text
python -m cubing_algs identicon cubing-algs --render seal.png
python -m cubing_algs identicon cubing-algs --animate seal.webp --image-size 128

# A photo made of cubes
python -m cubing_algs mosaic photo.png --width 12 --render wall.png
python -m cubing_algs mosaic photo.png --width 12 --html plan.html

# Every look
python -m cubing_algs showroom
python -m cubing_algs showroom "Rw U 3Rw'" --size 5
python -m cubing_algs showroom --sheet showroom.html

# A case of a collection, or its algorithm solving it
python -m cubing_algs case OLL 27 --render oll27.png --palette pastel
python -m cubing_algs case OLL 27 --animate oll27.webp
```

## Limits

- **WebP or GIF.** A GIF holds 256 colors and no half transparency: halos, trails and
  motion blur are cut off along the cube, unless a `scenery` stands behind. It is heavy in
  what lives (`lava`: 5 MiB for four moves) and takes a `poster` twice as long. Prefer WebP, and keep
  GIF for where nothing else plays. Both need Pillow; without it, an animation comes out as
  numbered PNG files. A long one takes memory: 160 moves, 160 MiB in WebP and 460 in GIF.
- **How long a poster takes**, on integrated graphics: 2 seconds at 512 pixels, 4 in
  `glass`, 15 in glass at 1024, 35 on a 7x7x7, and a minute or two for glass in `pillow` or
  `twisted`. Every image of an animation is one, with an eighth of the samples, hence some
  grain.
- **`iridescent`** loses the colors of the cube on purpose. So does it with a mask, a mode or
  an overlay: choose another material for a picture to be read.
- **Real time glass** is a drawing of glass. Only `poster` bends the light.
- **Trails stop at 1000 moves**, with a `UserWarning`. A long fingerprint, whose algorithm is
  repeated many times, draws an even sample of its repetitions rather than all of them,
  and says so.
- **3D objects** hold a cube and not a picture: no light, ground, camera, drawing nor halo.
  The lava does not flow, and `iridescent` keeps the colors seen from the default angle.
  `marble`, `iridescent`, `lava` and `galaxy` need the `opengl` extra to be written. A
  `.usdz`, whose format says less, approximates glass and films. A cube weighs 0.4 MiB,
  `twisted` 8 in `.glb` and 28 in `.usdz`.
- **The terminal** shows two pixels a character in 24 bit colors, or true images where it
  reads the protocol of Kitty. Half blocks have no half transparency: add a `scenery` for a halo.
  Images the terminal has no time to draw are skipped.
- **The captions** of a strip or a duel are written with the font of Pillow, 10.1 or later,
  without which neither is drawn. It holds printable ASCII: an accent is dropped, and another
  letter comes out as a box.
- **Web pages** need WebGL 2, and say so without it.
- **A mode, a palette, a rotation**: an unknown mode masks nothing, an unknown palette is
  drawn as `default` and a `rotation` that cannot be read as the default one, in silence, as in
  the other backends. The command line refuses such a rotation.
- **Sizes**: an image is as large as the GPU can draw, `max_texture_size` in what the `doctor`
  reports, and a `poster` 8192 pixels at the most. Past that, `ValueError` says so.

## Diagnosing

```bash
python -m cubing_algs.display.gl.doctor
```

Reports the contexts that can be created on this machine, what they support, and writes a
gradient PNG proving the pipeline works end to end. Without a GPU, Mesa draws on the processor.

"""
How a picture of a cube is put together, whatever there is around it.

``paint()`` is the one way in, for an image as for a window, and
``expose()`` goes through it once per moment of a blurred one. A plain cube
goes straight through the pipeline, as if there was nothing here. One
standing on a ground, spilling a halo or seen through is drawn in steps:

1. the cube is drawn from the light, which gives its shadow, and from
   under the ground, which gives its reflection;
2. the cube itself is drawn alone, over nothing;
3. what is bright of it is blurred twice, for a halo;
4. the ground and the backdrop are laid under all that, and the whole of
   it lands.

A drawing is finished from there by ``draw()``, once every moment is in,
and the trails of an algorithm are laid over that by ``lay_trails()``.

The ground being laid under a cube already drawn, it cannot hide any of
it, wherever the camera goes.
"""
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import replace
from typing import TYPE_CHECKING

from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import DEFAULT_LOOK
from cubing_algs.display.gl.constants import WINDOW_SAMPLES
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.drawing import blank_material
from cubing_algs.display.gl.drawing import finish_draw_calls
from cubing_algs.display.gl.drawing import finish_values
from cubing_algs.display.gl.drawing import flat_look
from cubing_algs.display.gl.drawing import ink_values
from cubing_algs.display.gl.drawing import trace_scale
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.pipeline import is_staged
from cubing_algs.display.gl.poster import BOUNCES
from cubing_algs.display.gl.poster import FADED_PATHS
from cubing_algs.display.gl.poster import LAYER_BOUNCES
from cubing_algs.display.gl.poster import SUMS
from cubing_algs.display.gl.poster import Tracer
from cubing_algs.display.gl.poster import Tracing
from cubing_algs.display.gl.poster import pack_tables
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scenery import Ground
from cubing_algs.display.gl.scenery import dimmed_look
from cubing_algs.display.gl.scenery import scenery_uniforms
from cubing_algs.display.gl.scenery import view_rays
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.uniforms import Framing
from cubing_algs.display.gl.uniforms import is_light
from cubing_algs.display.gl.uniforms import look_uniforms
from cubing_algs.display.gl.uniforms import material_uniforms
from cubing_algs.display.gl.uniforms import scene_uniforms
from cubing_algs.display.options import DEFAULT_DRAWING
from cubing_algs.display.options import DEFAULT_MATERIAL
from cubing_algs.display.options import DEFAULT_SCENERY
from cubing_algs.display.options import GLASS
from cubing_algs.display.options import LIGHT
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Drawing
from cubing_algs.display.options import Material
from cubing_algs.display.options import Scenery

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.gl.renderer import AxesRenderer
    from cubing_algs.display.gl.renderer import Renderer

# Side of the picture the shadow is drawn in, in pixels. It is blurred
# afterwards, so nothing of its grid is ever seen.
SHADOW_SIZE = 512

# The two blurs a halo is made of: how high the picture each is made in
# is, in pixels, and how wide the blur is there. Being as many pixels at
# any size, a halo is the same share of a thumbnail and of a poster, and
# costs the same.
HALOS = {'near_halo': (256, 2.56), 'far_halo': (128, 5.12)}

# Draw calls a cube with a core takes, by what it is made of: the core and
# the pieces; for glass, the depth of the pieces and what is behind them
# on top of that.
CUBE_DRAW_CALLS = {SOLID: 2, GLASS: 7, LIGHT: 2}

# The ones a studio adds: the depth of the pieces, and the tone mapping.
STUDIO_DRAW_CALLS = 2

# The ones finishing a picture with something around the cube, then the
# ones of a ground, a shadow and a reflection, and of the blurs of a halo.
STAGED_DRAW_CALLS = 2
GROUND_DRAW_CALLS = 4
HALO_DRAW_CALLS = 2 * len(HALOS)

# How much light a ground takes from something shining next to it.
SPILL = 0.7

# Where the pictures the last pass reads are bound.
UNITS = {
    'picture': 0,
    'near_halo': 1,
    'far_halo': 2,
    'shadows': 3,
    'mirror': 4,
    'pieces': 5,
}

# Draw calls the trails take: the depth of the cube and of its core, the
# ribbons, twice when they are seen through it, the two passes of their
# glow and what lays them.
TRAIL_DRAW_CALLS = {SOLID: 6, GLASS: 7, LIGHT: 7}

# The samples the edge of a cube hides a ribbon with. More of them take
# twice as long and show no better, the threads being smoothed on their own.
TRAIL_SAMPLES = 2

# The glow of a ribbon, as the ones of ``HALOS``.
GLOW = (256, 2.67)

# Where the pass laying the trails reads what it is given.
TRAIL_UNITS = {'picture': 0, 'ribbons': 1, 'glow': 2}

# The same for the one having a poster take the place of a live picture.
FADE_UNITS = {'before': 0, 'after': 1}

# The same for the pass finishing a drawing, and what finds its edges.
INK_UNITS = {'picture': 0, 'inks': 1}
TRACES = {'traces': 0}


@dataclass(frozen=True, slots=True)
class Shot:
    """
    Everything one picture shows, and where it is seen from.

    ``see_through`` lays it over a desktop: a ground is then its shadow
    and its reflection alone. ``tracing`` has its light followed from one
    bounce to the next, which is what makes a poster of it.
    """

    scene: Scene
    camera: OrbitCamera
    look: Look = DEFAULT_LOOK
    orientation: Quat = IDENTITY
    material: Material = DEFAULT_MATERIAL
    scenery: Scenery = DEFAULT_SCENERY
    drawing: Drawing = DEFAULT_DRAWING
    see_through: bool = False
    tracing: Tracing | None = None

    @property
    def traced(self) -> Tracing | None:
        """
        Tell what is spent on following the light of the picture.

        Returns:
            Nothing when there is no light to follow: flat tones are none,
            and trails alone are no cube.

        """
        if self.drawing.flat or self.scene.hidden:
            return None

        return self.tracing

    @property
    def light(self) -> Look:
        """
        Tell the light truly falling on the cube.

        Returns:
            The look, as the drawing, the material and the scenery leave
            it. The very same object every time.

        """
        look = self.look

        if self.drawing.flat:
            look = flat_look(look)

        if (self.material.lit, self.scenery.key) != (1.0, 1.0):
            look = dimmed_look(look, self.material, self.scenery)

        return look


def draw_calls(
        look: Look,
        material: Material,
        scenery: Scenery,
        drawing: Drawing = DEFAULT_DRAWING,
        *,
        trails: bool = False,
) -> int:
    """
    Count the draw calls a picture takes, its axes left out.

    The most it can: a ground costs nothing once looked at from below, nor
    does the core of a 2x2x2 seen through, which has none.

    Args:
        look: How the light falls on the cube.
        material: What its pieces are made of.
        scenery: What it stands on.
        drawing: The style it is drawn in.
        trails: Whether an algorithm leaves its trails around it.

    Returns:
        How many there are.

    """
    finishing = finish_draw_calls(material, drawing)
    material = blank_material(material, drawing)
    calls = finishing + CUBE_DRAW_CALLS[material.body]
    staged = is_staged(material, scenery, drawing)

    if look.is_studio and material.body == SOLID and not drawing.flat:
        # The tone mapping of a staged picture is among its last passes
        calls += STUDIO_DRAW_CALLS - int(staged)

    if staged:
        calls += STAGED_DRAW_CALLS

    if scenery.ground:
        calls += GROUND_DRAW_CALLS

    if material.halo:
        calls += HALO_DRAW_CALLS

    if trails:
        calls += TRAIL_DRAW_CALLS[material.body]

    return calls


def paint(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shot: Shot,
        *,
        straight: bool = False,
        axes: 'AxesRenderer | None' = None,
) -> None:
    """
    Make a picture, and land it in the framebuffer in use.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube.
        shot: The picture to make.
        straight: Whether the framebuffer is empty, and read back as an
            image.
        axes: What draws the axes of the cube among its pieces, when
            they are shown.

    """
    look = shot.light

    if tracing := shot.traced:
        if tracing.budget:
            refine(pipeline, renderer, shot, axes)
        else:
            follow(pipeline, renderer, shot, straight=straight, axes=axes)

        return

    def draw() -> None:
        """Draw the cube, and what goes along with it."""
        renderer.draw(
            shot.scene, shot.camera, look, shot.orientation, shot.material,
        )

        if axes is not None:
            axes.draw(
                shot.camera, shot.orientation,
                lit=is_light(look, shot.material),
            )

    if not is_staged(shot.material, shot.scenery, shot.drawing):
        with pipeline.picture(look, straight=straight):
            draw()

        return

    context = pipeline.context
    landing = context.fbo
    viewport = context.viewport
    size = (viewport[2], viewport[3])
    values: dict[str, object] = {}

    try:
        if shot.scenery.opaque:
            values |= draw_ground(pipeline, renderer, shot, look, size)

        light = pipeline.fit(size, min(look.samples, pipeline.limit))
        light.use()
        draw()
    finally:
        landing.use()
        context.viewport = viewport

    light.resolve()

    cube = pipeline.aside('cube', size)
    cube.use()
    light.texture.use()
    pipeline.cover('develop', {
        'mapped': is_light(look, shot.material),
        'shining': shot.material.body == LIGHT,
    })

    renderer.places.use(UNITS['pieces'])

    landing.use()
    context.viewport = viewport
    compose(pipeline, shot, cube, values | UNITS, straight=straight)


def compose(
        pipeline: Pipeline,
        shot: Shot,
        cube: OffscreenTarget,
        values: dict[str, object],
        *,
        straight: bool,
) -> None:
    """
    Put what is around a cube around it, and land the whole of it.

    Args:
        pipeline: What the blurs of the halo are kept in.
        shot: The picture being made.
        cube: The cube alone, in the colors of a screen.
        values: What the last pass is given of the ground.
        straight: Whether the framebuffer in use is empty, and read back
            as an image.

    """
    context = pipeline.context
    landing = context.fbo
    viewport = context.viewport

    if shot.material.halo:
        cube.texture.build_mipmaps()

        for halo, (height, width) in HALOS.items():
            blur(pipeline, cube, halo, height, width).texture.use(UNITS[halo])

        landing.use()
        context.viewport = viewport

    cube.texture.use(UNITS['picture'])
    pipeline.cover(
        'poster-compose' if shot.traced else 'compose',
        values | {
            'straight': straight,
            'halo': shot.material.halo,
            'surrounded': shot.scenery.opaque,
            'see_through': shot.see_through,
        },
        over=not straight,
    )


def follow(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shot: Shot,
        *,
        straight: bool,
        axes: 'AxesRenderer | None',
) -> None:
    """
    Make a picture whose light is followed, with the samples there are.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube, here the depth its axes go behind.
        shot: The picture to make.
        straight: Whether the framebuffer is empty, and read back as an
            image.
        axes: What draws the axes of the cube, when they are shown.

    """
    context = pipeline.context
    landing = context.fbo
    viewport = context.viewport
    size = (viewport[2], viewport[3])
    values = traced_values(renderer, shot, size)
    tracing = shot.tracing or Tracing(0)
    tracer = tracer_of(pipeline, shot.material)
    key = traced_key(shot, size)

    try:
        if key != tracer.key or not tracing.budget:
            tracer.begin(key, size, pack_tables(
                shot.scene, shot.orientation.to_matrix(),
            ), tracing)

        tracer.add(values, tracing.budget)

        cube = pipeline.aside('cube', size)
        cube.use()
        tracer.read()
        pipeline.cover('poster-develop', values | SUMS)

        if axes is not None:
            lay_axes(pipeline, renderer, shot, axes, cube)
    finally:
        landing.use()
        context.viewport = viewport

    # A blur reads its picture where one of the sums is bound
    compose(pipeline, shot, cube, values | UNITS | SUMS, straight=straight)


def tracer_of(pipeline: Pipeline, material: Material) -> Tracer:
    """
    Give the tracer of a pipeline, set up on its first use.

    Args:
        pipeline: The passes.
        material: What the pieces are made of, which tells the program.

    Returns:
        What adds up the samples of its pictures.

    """
    if pipeline.tracer is None:
        pipeline.tracer = Tracer(pipeline)

    if material.body == LIGHT:
        program = 'poster-light'
    elif material.pattern:
        program = 'poster-patterned'
    else:
        program = 'poster-plain'

    pipeline.tracer.warm(program)

    return pipeline.tracer


def traced_key(shot: Shot, size: tuple[int, int]) -> object:
    """
    Tell a picture whose light is followed from any other.

    Args:
        shot: The picture.
        size: Its width and height, in pixels.

    Returns:
        What only is the same for a picture whose samples are the same.

    """
    return (
        shot.scene, Framing.of(shot.camera, shot.orientation), shot.light,
        shot.material, shot.scenery, shot.tracing, size,
    )


def refine(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shot: Shot,
        axes: 'AxesRenderer | None',
) -> None:
    """
    Make a picture of a window, whose light is followed once it is still.

    What moves is drawn in real time. As soon as the same picture is asked
    for again, its samples start coming in, a few at every frame, and take
    the place of the one that was there.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube.
        shot: The picture to make.
        axes: What draws the axes of the cube, when they are shown.

    """
    tracer = tracer_of(pipeline, shot.material)
    context = pipeline.context
    landing = context.fbo
    viewport = context.viewport
    size = (viewport[2], viewport[3])
    traced = traced_key(shot, size)
    key = (traced, axes is None)
    live = replace(shot, tracing=None)

    if traced == tracer.key and tracer.done >= FADED_PATHS:
        follow(pipeline, renderer, shot, straight=False, axes=axes)
        return

    if key != tracer.watched:
        tracer.watched, tracer.leaving = key, None
        paint(pipeline, renderer, live, axes=axes)
        return

    before = pipeline.aside('before', size, min(
        pipeline.limit, Pipeline.landing_samples(
            shot.look, shot.material, shot.scenery, shot.drawing,
        ),
    ))
    after = pipeline.aside('after', size)

    try:
        # Nothing moves: the picture leaving is drawn once
        if key != tracer.leaving:
            tracer.leaving = key
            before.use()
            paint(pipeline, renderer, live, axes=axes)
            before.resolve()

        after.use()
        follow(pipeline, renderer, shot, straight=False, axes=axes)
    finally:
        landing.use()
        context.viewport = viewport

    tracer.read()
    before.texture.use(FADE_UNITS['before'])
    after.texture.use(FADE_UNITS['after'])
    pipeline.cover(
        'refine', FADE_UNITS | SUMS | {'faded_paths': float(FADED_PATHS)},
        over=True,
    )


def traced_values(
        renderer: 'Renderer',
        shot: Shot,
        size: tuple[int, int],
) -> dict[str, object]:
    """
    Tell the passes of a poster all they are given of a picture.

    Args:
        renderer: What knows the core of a cube seen through.
        shot: The picture.
        size: Width and height of the picture, in pixels.

    Returns:
        The value of every uniform, the sums and the tables left out.

    """
    material, scene, scenery = shot.material, shot.scene, shot.scenery
    look = shot.light
    solid = material.body == SOLID
    ground = Ground.under(scene, look, shot.orientation)
    values = (
        look_uniforms(look) | material_uniforms(material)
        | scene_uniforms(scene)
    )

    if not solid:
        values['core_radius'] = renderer.heart_radius

    return values | scenery_uniforms(scenery) | {
        'bounces': BOUNCES + LAYER_BOUNCES * max(scene.size - 3, 0),
        'camera_position': shot.camera.position,
        'floor_height': ground.height,
        'glassy': material.body == GLASS,
        'ground_shadow': material.shadow if solid else 1.0,
        'ground_shine': scenery.shine * (material.shadow or 1.0),
        'ground_spill': SPILL * material.halo,
        'lamplit': not is_light(look, material),
        'picture_size': size,
        'shining': material.body == LIGHT,
        'view_rays': view_rays(shot.camera),
        'world': shot.orientation.to_matrix().values,
    }


def lay_axes(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shot: Shot,
        axes: 'AxesRenderer',
        cube: OffscreenTarget,
) -> None:
    """
    Lay the axes of a cube over a picture of it made without them.

    Args:
        pipeline: What they are drawn in.
        renderer: What draws the depth of the pieces they go behind.
        shot: The picture.
        axes: What draws them.
        cube: The cube alone, in the colors of a screen.

    """
    light = pipeline.fit(cube.size, min(shot.look.samples, pipeline.limit))
    light.use()
    renderer.draw_hiding(
        shot.scene, Framing.of(shot.camera, shot.orientation), shot.material,
    )
    axes.draw(shot.camera, shot.orientation)
    light.resolve()
    light.texture.use()
    cube.framebuffer.use()
    pipeline.cover('copy', {}, over=True)


def expose(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shots: Sequence[Shot],
        *,
        straight: bool = False,
        axes: 'AxesRenderer | None' = None,
) -> None:
    """
    Make a picture of several moments, as an open shutter does.

    Each one is a whole picture, its halo, its shadow and its reflection
    with it. They are added up as light: averaged as the colors of a
    screen, something bright moving over something dark would come out too
    dark. A single moment is ``paint()`` and nothing else.

    A drawing is finished once all of them are in: ink and dots are laid
    on the paper, and move with nothing. So are trails, over all of it.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube.
        shots: The moments, in order, each lasting as long as the others.
            They only differ by where the cube and the camera are.
        straight: Whether the framebuffer is empty, and read back as an
            image.
        axes: What draws the axes of the cube, when they are shown.

    """
    if shots[0].scene.trails is not None:
        lay_trails(pipeline, renderer, shots, straight=straight, axes=axes)
    else:
        finish(pipeline, renderer, shots, straight=straight, axes=axes)


def finish(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shots: Sequence[Shot],
        *,
        straight: bool,
        axes: 'AxesRenderer | None',
) -> None:
    """
    Make a picture of several moments, whatever its style.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube.
        shots: The moments, in order.
        straight: Whether the framebuffer is empty, and read back as an
            image.
        axes: What draws the axes of the cube, when they are shown.

    """
    if shots[0].drawing.finish:
        draw(pipeline, renderer, shots, straight=straight, axes=axes)
    else:
        take(pipeline, renderer, shots, straight=straight, axes=axes)


def lay_trails(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shots: Sequence[Shot],
        *,
        straight: bool,
        axes: 'AxesRenderer | None',
) -> None:
    """
    Make a picture of several moments, and lay its trails over it.

    They are drawn on their own, hidden by the cube of each moment, so
    that no style, no ground and no halo changes anything to them.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube and its trails.
        shots: The moments, in order.
        straight: Whether the framebuffer is empty, and read back as an
            image.
        axes: What draws the axes of the cube, when they are shown.

    """
    first = shots[0]
    context = pipeline.context
    landing = context.fbo
    viewport = context.viewport
    size = (viewport[2], viewport[3])
    beneath = pipeline.aside('beneath', size, min(
        pipeline.limit, Pipeline.landing_samples(
            first.look, first.material, first.scenery, first.drawing,
        ),
    ))
    ribbons = pipeline.aside('ribbons', size, TRAIL_SAMPLES)

    try:
        beneath.use()
        finish(pipeline, renderer, shots, straight=False, axes=axes)
        beneath.resolve()

        ribbons.use()

        for shot in shots:
            renderer.draw_trails(
                shot.scene, Framing.of(shot.camera, shot.orientation),
                blank_material(shot.material, shot.drawing), size,
                1.0 / len(shots),
            )

        ribbons.resolve()
        ribbons.texture.build_mipmaps()
        blur(pipeline, ribbons, 'glow', *GLOW).texture.use(
            TRAIL_UNITS['glow'],
        )
    finally:
        landing.use()
        context.viewport = viewport

    beneath.texture.use(TRAIL_UNITS['picture'])
    ribbons.texture.use(TRAIL_UNITS['ribbons'])
    pipeline.cover(
        'lay-trails', TRAIL_UNITS | {
            'straight': straight, 'opaque': first.scenery.opaque,
        },
        over=not straight,
    )


def draw(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shots: Sequence[Shot],
        *,
        straight: bool,
        axes: 'AxesRenderer | None',
) -> None:
    """
    Make a picture of several moments, and finish it as a drawing.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube.
        shots: The moments, in order.
        straight: Whether the framebuffer is empty, and read back as an
            image.
        axes: What draws the axes of the cube, when they are shown. The
            colors of a cube left blank would hide them: they are drawn
            over it.

    """
    drawing, material = shots[0].drawing, shots[0].material
    context = pipeline.context
    landing = context.fbo
    viewport = context.viewport
    size = (viewport[2], viewport[3])
    unfinished = replace(drawing, finish='')
    picture = pipeline.aside('picture', size, min(
        pipeline.limit, Pipeline.landing_samples(
            shots[0].look, material, shots[0].scenery, unfinished,
        ),
    ))

    try:
        picture.use()
        take(
            pipeline, renderer,
            [
                replace(
                    shot, material=blank_material(material, drawing),
                    drawing=unfinished,
                )
                for shot in shots
            ],
            axes=None if drawing.blank else axes,
        )
        picture.resolve()

        if drawing.line:
            ink(pipeline, renderer, shots, size).texture.use(
                INK_UNITS['inks'],
            )
    finally:
        landing.use()
        context.viewport = viewport

    picture.texture.use(INK_UNITS['picture'])
    pipeline.cover(
        drawing.finish,
        finish_values(drawing, size) | INK_UNITS | {'straight': straight},
        over=not straight,
    )

    if drawing.blank and axes is not None:
        axes.draw(shots[-1].camera, shots[-1].orientation)


def ink(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shots: Sequence[Shot],
        size: tuple[int, int],
) -> OffscreenTarget:
    """
    Find the edges of a cube, from its pieces and not from its colors.

    Args:
        pipeline: What the result is kept in.
        renderer: What draws the cube.
        shots: The moments, in order, each inking its share of an edge.
        size: Width and height of the picture, in pixels.

    Returns:
        How much ink every pixel takes, for the edges that are seen, then
        for the ones behind a cube seen through.

    """
    scale = trace_scale(size)
    traces = pipeline.aside('traces', (size[0] * scale, size[1] * scale))
    inks = pipeline.aside('inks', size)
    inks.use()
    values = ink_values(shots[0].drawing, size) | TRACES | {
        'share': 1.0 / len(shots),
    }

    for shot in shots:
        traces.use()
        renderer.draw_trace(
            shot.scene, Framing.of(shot.camera, shot.orientation),
            hidden=shot.material.body != SOLID,
        )

        inks.framebuffer.use()
        traces.texture.use(TRACES['traces'])
        pipeline.cover('ink', values, added=True)

    return inks


def take(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shots: Sequence[Shot],
        *,
        straight: bool = False,
        axes: 'AxesRenderer | None' = None,
) -> None:
    """
    Make a picture of several moments, before it is a drawing of any kind.

    Args:
        pipeline: The passes, and what they are kept in.
        renderer: What draws the cube.
        shots: The moments, in order.
        straight: Whether the framebuffer is empty, and read back as an
            image.
        axes: What draws the axes of the cube, when they are shown.

    """
    if len(shots) == 1:
        paint(pipeline, renderer, shots[0], straight=straight, axes=axes)
        return

    context = pipeline.context
    landing = context.fbo
    viewport = context.viewport
    size = (viewport[2], viewport[3])
    samples = min(pipeline.limit, Pipeline.landing_samples(
        shots[0].look, shots[0].material, shots[0].scenery,
        shots[0].drawing,
    ))
    moment = pipeline.aside('moment', size, samples)
    exposure = pipeline.aside('exposure', size)

    try:
        exposure.use()

        for shot in shots:
            moment.use()
            paint(pipeline, renderer, shot, axes=axes)
            moment.resolve()

            exposure.framebuffer.use()
            moment.texture.use()
            pipeline.cover(
                'expose', {'share': 1.0 / len(shots)}, added=True,
            )
    finally:
        landing.use()
        context.viewport = viewport

    # Drawn where they land, colors are read back multiplied by what they
    # cover: a blurred image keeps to what the sharp ones around it do
    pipeline.tone(exposure, straight=straight and not samples, mapped=False)


def draw_ground(
        pipeline: Pipeline,
        renderer: 'Renderer',
        shot: Shot,
        look: Look,
        size: tuple[int, int],
) -> dict[str, object]:
    """
    Draw the cube for its ground: its shadow, then its reflection.

    Neither is drawn from under the ground, where it is gone, nor when
    there is only a backdrop, which the last pass is told of all the same.

    Args:
        pipeline: What the two of them are kept in.
        renderer: What draws the cube.
        shot: The picture being made.
        look: The light truly falling on the cube.
        size: Width and height of the picture, in pixels.

    Returns:
        What the last pass is to be given of the ground.

    """
    material, scene = shot.material, shot.scene
    ground = Ground.under(scene, look, shot.orientation)
    framing = Framing.of(shot.camera, shot.orientation)

    if shot.scenery.ground and framing.position.y > ground.height:
        shadows = pipeline.aside('shadows', (SHADOW_SIZE, SHADOW_SIZE))
        shadows.use()
        renderer.draw_shadow(scene, Framing(
            ground.shadow.pack(), framing.world, framing.position,
        ))
        shadows.texture.build_mipmaps()
        shadows.texture.use(UNITS['shadows'])

        mirror = pipeline.aside(
            'mirror', size, min(look.samples, WINDOW_SAMPLES),
        )
        mirror.use()
        renderer.draw_mirror(
            scene,
            Framing(
                (
                    shot.camera.view_projection() @ ground.reflection()
                ).pack(),
                framing.world,
                ground.reflection().transform_point(framing.position),
            ),
            look, material, ground.height,
        )
        mirror.resolve()

        if material.halo:
            mirror.texture.build_mipmaps()

        mirror.texture.use(UNITS['mirror'])

    values = look_uniforms(look) | scene_uniforms(scene)

    return values | scenery_uniforms(shot.scenery) | {
        'camera_position': framing.position,
        'world': shot.orientation.to_matrix().values,
        'view_rays': view_rays(shot.camera),
        'floor_height': ground.height,
        'floor_spread': ground.spread,
        # What lets the light through is reflected as faintly
        'ground_shine': shot.scenery.shine * (material.shadow or 1.0),
        'ground_shadow': 0.0 if scene.hidden else material.shadow,
        'ground_spill': SPILL * material.halo,
        'shadow_projection': ground.shadow.values,
        'shadow_reach': ground.reach,
        'shadow_extent': ground.extent,
    }


def blur(
        pipeline: Pipeline,
        source: OffscreenTarget,
        name: str,
        height: int,
        width: float,
) -> OffscreenTarget:
    """
    Blur a picture, one direction after the other.

    Args:
        pipeline: What the result is kept in.
        source: The picture to blur.
        name: The name of the result.
        height: How high it is, in pixels.
        width: How wide the blur is there, in pixels.

    Returns:
        The blurred picture.

    """
    size = (max(round(height * source.size[0] / source.size[1]), 1), height)

    for step, along in ((f'{ name }_step', (1.0, 0.0)), (name, (0.0, 1.0))):
        blurred = pipeline.aside(step, size)
        blurred.use()
        source.texture.use()
        pipeline.cover('blur', {
            'blur_size': size, 'blur_along': along, 'blur_width': width,
        })
        source = blurred

    return source

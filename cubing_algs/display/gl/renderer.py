# ruff: file-ignore[import-outside-top-level]
"""
Renderer of the GPU rendering backend.

Consumes a ``Scene`` and a camera, produces pixels. The mesh of a cubie
is uploaded once, the cubies come as instances, and the whole cube is
drawn in a single instanced call whatever its size, by the program its
look and its material ask for. The ball core comes
first, in a call of its own: it is the inside of the cube, hidden by the
pieces until a hole is dug in them.

Nothing here creates a context: the very same renderer draws into the
framebuffer of a window and into an offscreen one, which is the whole
point of the backend. moderngl is imported lazily, as everywhere else in
this sub-module.
"""
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Iterable
from contextlib import ExitStack
from contextlib import contextmanager
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING
from typing import Self

from cubing_algs.display.gl import poster
from cubing_algs.display.gl import states
from cubing_algs.display.gl.camera import OrbitCamera
from cubing_algs.display.gl.constants import DEFAULT_LOOK
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.constants import convert_runs
from cubing_algs.display.gl.context import check_image_size
from cubing_algs.display.gl.context import create_standalone_context
from cubing_algs.display.gl.film import Frame
from cubing_algs.display.gl.film import Moment
from cubing_algs.display.gl.geometry import AXES_VERTEX_ATTRIBUTES
from cubing_algs.display.gl.geometry import AXES_VERTEX_FORMAT
from cubing_algs.display.gl.geometry import CORE_VERTEX_ATTRIBUTES
from cubing_algs.display.gl.geometry import CORE_VERTEX_FORMAT
from cubing_algs.display.gl.geometry import FACELESS_ATTRIBUTES
from cubing_algs.display.gl.geometry import FACELESS_FORMAT
from cubing_algs.display.gl.geometry import POSITION_ATTRIBUTES
from cubing_algs.display.gl.geometry import POSITION_FORMAT
from cubing_algs.display.gl.geometry import VERTEX_ATTRIBUTES
from cubing_algs.display.gl.geometry import VERTEX_FORMAT
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.geometry import build_core_mesh
from cubing_algs.display.gl.geometry import pack_axes
from cubing_algs.display.gl.geometry import pack_core
from cubing_algs.display.gl.pipeline import LIGHT_TYPE
from cubing_algs.display.gl.pipeline import SCREEN_VERTICES
from cubing_algs.display.gl.pipeline import OffscreenTarget
from cubing_algs.display.gl.pipeline import Pipeline
from cubing_algs.display.gl.pipeline import build_program
from cubing_algs.display.gl.poster import share_paths
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import INSTANCE_ATTRIBUTES
from cubing_algs.display.gl.scene import INSTANCE_FORMAT
from cubing_algs.display.gl.scene import INSTANCE_SIZE
from cubing_algs.display.gl.scene import MODEL_ATTRIBUTES
from cubing_algs.display.gl.scene import MODEL_FORMAT
from cubing_algs.display.gl.scene import PLACELESS_ATTRIBUTES
from cubing_algs.display.gl.scene import PLACELESS_FORMAT
from cubing_algs.display.gl.scene import PLAIN_ATTRIBUTES
from cubing_algs.display.gl.scene import PLAIN_FORMAT
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.staging import Shot
from cubing_algs.display.gl.staging import expose
from cubing_algs.display.gl.trails import ARC_ATTRIBUTES
from cubing_algs.display.gl.trails import ARC_FORMAT
from cubing_algs.display.gl.trails import THREAD_VERTICES
from cubing_algs.display.gl.trails import THREADS
from cubing_algs.display.gl.trails import Trails
from cubing_algs.display.gl.transforms import IDENTITY
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.uniforms import Framing
from cubing_algs.display.gl.uniforms import look_uniforms
from cubing_algs.display.gl.uniforms import material_uniforms
from cubing_algs.display.gl.uniforms import scene_uniforms
from cubing_algs.display.gl.uniforms import shape_uniforms
from cubing_algs.display.gl.uniforms import trail_uniforms
from cubing_algs.display.gl.uniforms import uniform
from cubing_algs.display.gl.uniforms import write_uniforms
from cubing_algs.display.look import CLASSIC
from cubing_algs.display.look import FLAT
from cubing_algs.display.look import STUDIO
from cubing_algs.display.options import DEFAULT_MATERIAL
from cubing_algs.display.options import GLASS
from cubing_algs.display.options import LIGHT
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Material

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

# Bytes of an index of the triangle buffer, packed as a 32 bit integer.
INDEX_SIZE = 4

# What a timer query counts in, and what a second holds of them.
NANOSECONDS = 1_000_000_000

# Name of the program lighting the chamfered cube, whose mesh carries its
# own stickers: the classic rendering, untouched.
CHAMFERED = 'cube'

# Name of the program writing the depth of the pieces and nothing else.
DEPTH = 'depth'

# The programs painting the pieces, by whether something is drawn in
# their material: one for each lighting.
PLAIN = 'piece'
PATTERNED = 'patterned'

# The programs of the pieces drawn for the ground they stand on.
SHADOW = 'shadow'
MIRROR = 'mirror'

# The program telling the pieces and their sides apart, for the edges of
# a drawing.
TRACE = 'trace'

# The program of the pieces, and of the core, made of light.
HOLOGRAM = 'hologram'

# The program of the ribbons an algorithm leaves around a cube.
TRAIL = 'trail'

# How much of a ribbon shows through what is in front of it.
SEEN_THROUGH = {SOLID: 0.0, GLASS: 0.45, LIGHT: 1.0}

# How opaque the two layers seen through a glass cube are: the sides
# closing it at the back, then the walls right behind the ones in front.
FAR_VEIL = 0.80
WALL_VEIL = 0.40

# The most samples what is seen through a piece is drawn with, being
# bent, dyed and covered afterwards.
BEHIND_SAMPLES = 4

# The core of a cube seen through leaves room for the pieces, where the
# other one sinks into them. A cube with nothing inside has none.
HEART_SHARE = 0.9
HOLLOW_SIZE = 3

# What the programs drawing the pieces read of the vertex buffer, and of
# the instance one: the plain painting ones by default.
PAINTED_LAYOUT = (
    (FACELESS_FORMAT, *FACELESS_ATTRIBUTES),
    (PLAIN_FORMAT, *PLAIN_ATTRIBUTES),
)
PATTERNED_LAYOUT = (
    (FACELESS_FORMAT, *FACELESS_ATTRIBUTES),
    (INSTANCE_FORMAT, *INSTANCE_ATTRIBUTES),
)
LAYOUTS = {
    CHAMFERED: (
        (VERTEX_FORMAT, *VERTEX_ATTRIBUTES),
        (PLACELESS_FORMAT, *PLACELESS_ATTRIBUTES),
    ),
    DEPTH: (
        (POSITION_FORMAT, *POSITION_ATTRIBUTES),
        (MODEL_FORMAT, *MODEL_ATTRIBUTES),
    ),
    SHADOW: (
        (POSITION_FORMAT, *POSITION_ATTRIBUTES),
        (MODEL_FORMAT, *MODEL_ATTRIBUTES),
    ),
    TRACE: (
        (FACELESS_FORMAT, *FACELESS_ATTRIBUTES),
        (MODEL_FORMAT, *MODEL_ATTRIBUTES),
    ),
    f'{ MIRROR }-{ PATTERNED }': PATTERNED_LAYOUT,
    f'{ PATTERNED }-{ FLAT }': PATTERNED_LAYOUT,
    f'{ PATTERNED }-{ CLASSIC }': PATTERNED_LAYOUT,
    f'{ PATTERNED }-{ STUDIO }': PATTERNED_LAYOUT,
}


@dataclass(slots=True)
class Brush:
    """
    A program bound to a mesh, and what it was last given.

    A ``Scene``, a ``Look`` and a ``Material`` are frozen, so the one that
    was not replaced cannot have changed: each is compared by identity,
    and handed over once however many frames it is drawn for. A window
    holds the same look for the whole of a session, and a viewer rebuilds
    its scene when a move lands and not one frame sooner.
    """

    program: 'moderngl.Program'
    vertex_array: 'moderngl.VertexArray'

    look: Look | None = field(init=False, default=None)
    material: Material | None = field(init=False, default=None)
    scene: Scene | None = field(init=False, default=None)

    def write(
            self,
            framing: Framing,
            look: Look,
            material: Material,
            scene: Scene,
    ) -> None:
        """
        Hand over everything the program reads, unless it is there.

        Args:
            framing: Where the cube is looked at from.
            look: How the light falls on it.
            material: What its pieces are made of.
            scene: The cube to draw.

        """
        program = self.program

        framing.write(program)
        write_uniforms(program, {'camera_position': framing.position})

        if look is not self.look:
            write_uniforms(program, look_uniforms(look))
            self.look = look

        if material is not self.material:
            write_uniforms(program, material_uniforms(material))
            self.material = material

        if scene is not self.scene:
            write_uniforms(program, scene_uniforms(scene))
            self.scene = scene

    def release(self) -> None:
        """Give the program and its vertex array back."""
        self.vertex_array.release()
        self.program.release()


@dataclass(slots=True)
class CoreRenderer:
    """
    The ball core, the sphere filling the middle of the cube.

    Owned by the ``Renderer`` of the cube rather than held next to it,
    as the axes are: the inside of a cube is not an option one turns on,
    so it must reach every path drawing the cube, the offscreen ones
    included.

    Bound to the radius it was built with, hence to a cube size, exactly
    as a ``Renderer`` is bound to a geometry.
    """

    context: 'moderngl.Context'
    vertex_buffer: 'moderngl.Buffer'
    index_buffer: 'moderngl.Buffer'

    brushes: dict[str, Brush] = field(init=False, default_factory=dict)

    @classmethod
    def create(cls, context: 'moderngl.Context', radius: float) -> Self:
        """
        Build the renderer of a ball core.

        Args:
            context: The context owning the buffers and the programs.
            radius: Radius of the core, as its geometry sizes it.

        Returns:
            A renderer ready to draw the core.

        """
        mesh = build_core_mesh(radius)

        return cls(
            context=context,
            vertex_buffer=context.buffer(pack_core(mesh)),
            index_buffer=context.buffer(mesh.pack_indices()),
        )

    def brush(self, kind: str) -> Brush:
        """
        Give a program bound to the mesh, built on its first use.

        Args:
            kind: What the core is drawn as, the shading of a look for
                instance.

        Returns:
            The program and its vertex array.

        """
        name = f'core-{ kind }'

        if name not in self.brushes:
            program = build_program(self.context, name)
            self.brushes[name] = Brush(program, self.context.vertex_array(
                program,
                [
                    (
                        self.vertex_buffer,
                        CORE_VERTEX_FORMAT,
                        *CORE_VERTEX_ATTRIBUTES,
                    ),
                ],
                self.index_buffer,
                index_element_size=INDEX_SIZE,
            ))

        return self.brushes[name]

    def draw(
            self,
            framing: Framing,
            look: Look,
            material: Material,
            scene: Scene,
    ) -> None:
        """
        Draw the core into the framebuffer currently in use.

        The framing comes from the ``Renderer`` owning the core, which
        has just built it for the cube: the inside and the outside of a
        cube are looked at from the same place, and computing that place
        twice was pure waste.

        Args:
            framing: Where the cube is looked at from, and how it is
                held, which the core follows as the piece of it that it
                is.
            look: How the light falls on it, the core taking the lamp or
                the studio of the very same one, plus the color, the
                highlight and the rim written for it alone.
            material: What the pieces are made of, which the core is not.
            scene: The cube it is the inside of, whose pieces hide it
                from the light.

        """
        brush = self.brush(look.shading)
        brush.write(framing, look, material, scene)

        self.context.enable_only(states.DEPTH_TEST | states.CULL_FACE)

        brush.vertex_array.render()

    def release(self) -> None:
        """Give every GPU resource of the core back."""
        for brush in self.brushes.values():
            brush.release()

        self.brushes.clear()
        self.index_buffer.release()
        self.vertex_buffer.release()


@dataclass(slots=True)
class RibbonRenderer:
    """
    The ribbons an algorithm leaves around a cube.

    Owned by the ``Renderer`` of the cube, which knows what hides them,
    and holding one ``Trails`` at a time.
    """

    context: 'moderngl.Context'
    trails: Trails
    program: 'moderngl.Program'
    buffer: 'moderngl.Buffer'
    vertex_array: 'moderngl.VertexArray'

    @classmethod
    def create(
            cls,
            context: 'moderngl.Context',
            trails: Trails,
            geometry: CubeGeometry,
    ) -> Self:
        """
        Upload some ribbons.

        Args:
            context: The context owning the buffer and the program.
            trails: The ribbons, one arc at least.
            geometry: The cube, whose form they follow.

        Returns:
            A renderer ready to draw them.

        """
        program = build_program(context, TRAIL)
        write_uniforms(program, shape_uniforms(geometry))
        buffer = context.buffer(trails.pack())

        return cls(
            context, trails, program, buffer,
            context.vertex_array(
                program, [(buffer, ARC_FORMAT, *ARC_ATTRIBUTES)],
            ),
        )

    def draw(self, share: float) -> None:
        """
        Add the ribbons to what the framebuffer in use holds.

        Args:
            share: How much of them is added.

        """
        uniform(self.program, 'trail_share').value = share
        self.vertex_array.render(
            states.TRIANGLE_STRIP, vertices=THREAD_VERTICES * THREADS,
            instances=len(self.trails.arcs),
        )

    def release(self) -> None:
        """Give every GPU resource of the renderer back."""
        self.vertex_array.release()
        self.buffer.release()
        self.program.release()


@dataclass(slots=True)
class Renderer:
    """
    The GPU side of a cube: one mesh, one instance buffer.

    A renderer is bound to a geometry, hence to a cube size, and can
    draw any scene built on it: changing the state of the cube, its
    palette or its mask only rewrites the instance buffer. It draws it
    under any look and in any material, the program each one takes being
    compiled the first time it is asked for.
    """

    context: 'moderngl.Context'
    geometry: CubeGeometry
    vertex_buffer: 'moderngl.Buffer'
    index_buffer: 'moderngl.Buffer'
    instance_buffer: 'moderngl.Buffer'
    places: 'moderngl.Texture3D'
    core: CoreRenderer

    heart: CoreRenderer | None = field(init=False, default=None)
    ribbons: RibbonRenderer | None = field(init=False, default=None)
    behind: OffscreenTarget | None = field(init=False, default=None)
    copy: 'moderngl.VertexArray | None' = field(init=False, default=None)
    brushes: dict[str, Brush] = field(init=False, default_factory=dict)
    uploaded: Scene | None = field(init=False, default=None)
    packed: list[bytes] = field(init=False, default_factory=list)
    occupied: bytes = field(init=False, default=b'')

    @classmethod
    def create(
            cls,
            context: 'moderngl.Context',
            geometry: CubeGeometry,
    ) -> Self:
        """
        Build the renderer of a cube geometry.

        Args:
            context: The context owning the buffers and the programs.
            geometry: The mesh of a cubie and the cubies to place it on.

        Returns:
            A renderer ready to draw any scene of that geometry.

        """
        mesh = geometry.mesh
        size = geometry.size

        return cls(
            context=context,
            geometry=geometry,
            vertex_buffer=context.buffer(mesh.pack_vertices()),
            index_buffer=context.buffer(mesh.pack_indices()),
            instance_buffer=context.buffer(
                reserve=len(geometry.cubies) * INSTANCE_SIZE,
                dynamic=True,
            ),
            places=context.texture3d((size, size, size), 1, alignment=1),
            core=CoreRenderer.create(context, geometry.core),
        )

    def painter(self, look: Look, material: Material) -> str:
        """
        Name the program painting the pieces.

        The chamfered mesh carries stickers of its own, which the classic
        lighting reads off it. Everything else is painted by the shader,
        on whichever mesh the renderer holds, by a program of its own
        when something is drawn in the material.

        Args:
            look: How the light falls on the cube.
            material: What its pieces are made of.

        Returns:
            The name of the program.

        """
        if material.pattern:
            return f'{ PATTERNED }-{ look.shading }'

        if (
                material.printed
                and look.shading == CLASSIC
                and not self.geometry.rounded
        ):
            return CHAMFERED

        return f'{ PLAIN }-{ look.shading }'

    def brush(self, name: str) -> Brush:
        """
        Give a program bound to the mesh, built on its first use.

        Args:
            name: The name of the program.

        Returns:
            The program and its vertex array.

        """
        if name not in self.brushes:
            vertex, instance = LAYOUTS.get(name, PAINTED_LAYOUT)
            program = build_program(self.context, name)
            # The form is the one of the mesh, whatever scene is drawn
            write_uniforms(program, shape_uniforms(self.geometry))
            self.brushes[name] = Brush(program, self.context.vertex_array(
                program,
                [
                    (self.vertex_buffer, *vertex),
                    (self.instance_buffer, *instance),
                ],
                self.index_buffer,
                index_element_size=INDEX_SIZE,
            ))

        return self.brushes[name]

    def draw_depth(self, framing: Framing, instances: int) -> None:
        """
        Draw where the pieces are, and no color.

        Half of the sides facing the camera are buried in the cube. Lit
        first and covered later, they cost as much as the ones that are
        seen: twice the time on a 7x7.

        Args:
            framing: Where the cube is looked at from.
            instances: How many pieces there are.

        """
        brush = self.brush(DEPTH)
        framing.write(brush.program)

        framebuffer = self.context.fbo
        mask = framebuffer.color_mask
        framebuffer.color_mask = (False, False, False, False)
        # The masks of a framebuffer are only read when it is bound
        framebuffer.use()
        brush.vertex_array.render(instances=instances)
        framebuffer.color_mask = mask
        framebuffer.use()

    def draw_trails(
            self,
            scene: Scene,
            framing: Framing,
            material: Material,
            size: tuple[int, int],
            share: float,
    ) -> None:
        """
        Add the ribbons of a cube to the picture in use, over nothing.

        The cube is drawn first, its depth and no color, for the ribbons
        to go behind it. What is seen through a piece is drawn on its
        own, fainter.

        Args:
            scene: The cube, and its ribbons.
            framing: Where it is looked at from.
            material: What its pieces are made of.
            size: Width and height of the picture, in pixels.
            share: How much of the ribbons this picture is.

        """
        context, trails = self.context, scene.trails

        if trails is None or not trails.arcs:
            return

        if self.ribbons is None or self.ribbons.trails is not trails:
            if self.ribbons is not None:
                self.ribbons.release()

            self.ribbons = RibbonRenderer.create(
                context, trails, self.geometry,
            )

        framebuffer = context.fbo
        framebuffer.color_mask = (False, False, False, False)
        framebuffer.clear(depth=1.0)
        context.enable_only(states.DEPTH_TEST | states.CULL_FACE)

        if not scene.hidden:
            self.write_instances(scene)
            self.draw_depth(framing, len(scene.instances))
            self.draw_core_depth(framing, material)

        framebuffer.color_mask = (True, True, True, True)
        framebuffer.depth_mask = False
        # The masks of a framebuffer are only read when it is bound
        framebuffer.use()
        context.enable_only(states.DEPTH_TEST | states.BLEND)
        context.blend_func = states.ONE, states.ONE

        framing.write(self.ribbons.program)
        write_uniforms(
            self.ribbons.program,
            trail_uniforms(scene, trails, size) | {
                'camera_position': framing.position,
            },
        )
        self.ribbons.draw(share)

        if through := SEEN_THROUGH[material.body]:
            context.depth_func = '>='
            self.ribbons.draw(share * through)
            context.depth_func = '<'

        context.blend_func = states.SRC_ALPHA, states.ONE_MINUS_SRC_ALPHA
        framebuffer.depth_mask = True
        framebuffer.use()

    def draw_core_depth(self, framing: Framing, material: Material) -> None:
        """
        Draw where the core is, and no color.

        Args:
            framing: Where the cube is looked at from.
            material: What its pieces are made of, the core of a cube
                seen through being another one.

        """
        core = self.core if material.body == SOLID else self.inner_core()

        if core is not None:
            brush = core.brush(SHADOW)
            framing.write(brush.program)
            framebuffer = self.context.fbo
            mask = framebuffer.color_mask
            framebuffer.color_mask = (False, False, False, False)
            # The masks of a framebuffer are only read when it is bound
            framebuffer.use()
            brush.vertex_array.render()
            framebuffer.color_mask = mask
            framebuffer.use()

    def draw_hiding(
            self,
            scene: Scene,
            framing: Framing,
            material: Material,
    ) -> None:
        """
        Draw what hides what is about to be drawn, and none of its color.

        Args:
            scene: The cube.
            framing: Where it is looked at from.
            material: What its pieces are made of, light hiding nothing.

        """
        if scene.hidden or material.body == LIGHT:
            return

        self.write_instances(scene)
        self.context.enable_only(states.DEPTH_TEST | states.CULL_FACE)
        self.draw_depth(framing, len(scene.instances))
        self.draw_core_depth(framing, material)

    def draw_shadow(self, scene: Scene, framing: Framing) -> None:
        """
        Draw how far over the ground the lowest part of a cube is.

        Args:
            scene: The cube.
            framing: The ground, as the light sees it.

        """
        self.write_instances(scene)

        if scene.hidden:
            return

        # The light comes through the ground: no side is the front one
        self.context.enable_only(states.DEPTH_TEST)

        pieces = self.brush(SHADOW)
        framing.write(pieces.program)
        pieces.vertex_array.render(instances=len(scene.instances))

        core = self.core.brush(SHADOW)
        framing.write(core.program)
        core.vertex_array.render()

    def draw_trace(
            self,
            scene: Scene,
            framing: Framing,
            *,
            hidden: bool,
    ) -> None:
        """
        Draw which piece is seen where, and which of its sides.

        The numbers of what is seen are the first two channels, and the
        ones of the sides closing the cube at the back the last two.

        Args:
            scene: The cube.
            framing: Where it is looked at from.
            hidden: Whether the pieces are seen through, hence what is
                behind them told as well.

        """
        context = self.context
        self.write_instances(scene)

        if scene.hidden:
            return

        context.enable_only(states.DEPTH_TEST | states.CULL_FACE)
        pieces = self.brush(TRACE)
        framing.write(pieces.program)
        pieces.vertex_array.render(instances=len(scene.instances))

        core = self.inner_core() if hidden else self.core

        if core is not None:
            ball = core.brush(TRACE)
            framing.write(ball.program)
            ball.vertex_array.render()

        if not hidden:
            return

        framebuffer = context.fbo
        framebuffer.color_mask = (False, False, True, True)
        framebuffer.clear(depth=0.0)
        context.cull_face = 'front'
        context.depth_func = '>'
        pieces.vertex_array.render(instances=len(scene.instances))

        context.depth_func = '<'
        context.cull_face = 'back'
        framebuffer.color_mask = (True, True, True, True)

    def draw_mirror(
            self,
            scene: Scene,
            framing: Framing,
            look: Look,
            material: Material,
            height: float,
    ) -> None:
        """
        Draw a cube as the ground it stands on reflects it.

        Args:
            scene: The cube.
            framing: The reflection of the camera, under the ground.
            look: How the light falls on the cube.
            material: What its pieces are made of.
            height: Where the ground is.

        """
        self.write_instances(scene)

        if scene.hidden:
            return

        if material.body == LIGHT:
            self.draw_light(scene, framing, look, material, {
                'floor_height': height, 'mirroring': True,
            })
            return

        self.context.enable_only(states.DEPTH_TEST | states.CULL_FACE)
        # A reflection is inside out
        self.context.front_face = 'cw'

        pieces = self.brush(
            f'{ MIRROR }-{ PATTERNED if material.pattern else PLAIN }',
        )
        core = self.core.brush(MIRROR)

        for brush, instances in ((pieces, len(scene.instances)), (core, 1)):
            brush.write(framing, look, material, scene)
            write_uniforms(brush.program, {'floor_height': height})
            brush.vertex_array.render(instances=instances)

        self.context.front_face = 'ccw'

    @property
    def heart_radius(self) -> float:
        """
        Size the core of a cube seen through.

        Returns:
            Its radius, in world units, zero for a cube with no room for
            one.

        """
        if self.geometry.size < HOLLOW_SIZE:
            return 0.0

        return HEART_SHARE * self.geometry.cavity

    def inner_core(self) -> CoreRenderer | None:
        """
        Give the core of a cube seen through, built on its first use.

        Returns:
            The renderer of a smaller ball, or nothing for a cube with
            no room for one.

        """
        if self.heart is None and self.heart_radius:
            self.heart = CoreRenderer.create(self.context, self.heart_radius)

        return self.heart

    def draw_light(
            self,
            scene: Scene,
            framing: Framing,
            look: Look,
            material: Material,
            mirror: dict[str, object],
    ) -> None:
        """
        Draw a cube made of light, all of its sides adding up.

        Args:
            scene: The cube.
            framing: Where it is looked at from.
            look: How the light falls on it, of which only the color of
                the core is read.
            material: What its pieces are made of.
            mirror: Whether it is a reflection, and in which ground.

        """
        # Nothing hides nothing, so nothing has to come first
        self.context.enable_only(states.BLEND)
        self.context.blend_func = states.ONE, states.ONE

        drawn = [(self.brush(HOLOGRAM), len(scene.instances))]

        if (heart := self.inner_core()) is not None:
            drawn.append((heart.brush(HOLOGRAM), 1))

        for brush, instances in drawn:
            brush.write(framing, look, material, scene)
            write_uniforms(brush.program, mirror)
            brush.vertex_array.render(instances=instances)

        self.context.blend_func = (
            states.SRC_ALPHA, states.ONE_MINUS_SRC_ALPHA,
        )

    def draw_behind(
            self,
            scene: Scene,
            framing: Framing,
            look: Look,
            material: Material,
    ) -> OffscreenTarget:
        """
        Draw what is seen through a glass cube, on its own.

        Two layers of it, whatever the size of the cube: the sides
        closing it at the back, which are the furthest ones, and the
        walls right behind the front, the core gleaming in between.
        Each is picked by its depth, so that nothing has to be sorted
        when the cube turns.

        Args:
            scene: The cube.
            framing: Where it is looked at from.
            look: How the light falls on it.
            material: What its pieces are made of.

        Returns:
            The picture, its samples resolved.

        """
        context = self.context
        size = (context.viewport[2], context.viewport[3])
        instances = len(scene.instances)
        samples = min(context.fbo.samples, BEHIND_SAMPLES)

        if self.behind is None or not self.behind.fits(size, samples):
            if self.behind is not None:
                self.behind.release()

            self.behind = OffscreenTarget.create(
                context, size, samples, LIGHT_TYPE,
            )
            texture = self.behind.texture
            texture.repeat_x = texture.repeat_y = False

        target = self.behind.framebuffer
        target.use()
        target.clear(depth=0.0)

        brush = self.brush(f'{ GLASS }-far')
        brush.write(framing, look, material, scene)

        context.enable_only(states.DEPTH_TEST | states.CULL_FACE)
        context.cull_face = 'front'
        context.depth_func = '>'
        uniform(brush.program, 'veil').value = FAR_VEIL
        brush.vertex_array.render(instances=instances)

        context.depth_func = '<'
        target.color_mask = (False, False, False, False)
        target.clear(depth=1.0)
        target.color_mask = (True, True, True, True)
        # The masks of a framebuffer are only read when it is bound
        target.use()

        if (heart := self.inner_core()) is not None:
            # A gleam: opaque, it is a stain in the middle of the cube
            context.enable_only(states.CULL_FACE | states.BLEND)
            context.cull_face = 'back'
            context.blend_func = states.ONE, states.ONE
            core = heart.brush(HOLOGRAM)
            core.write(framing, look, material, scene)
            write_uniforms(core.program, {'mirroring': False})
            core.vertex_array.render()
            context.cull_face = 'front'
            context.enable_only(states.DEPTH_TEST | states.CULL_FACE)

        self.draw_depth(framing, instances)

        context.enable(states.BLEND)
        context.blend_func = states.ONE, states.ONE_MINUS_SRC_ALPHA
        context.depth_func = '<='
        uniform(brush.program, 'veil').value = WALL_VEIL
        brush.vertex_array.render(instances=instances)

        context.blend_func = states.SRC_ALPHA, states.ONE_MINUS_SRC_ALPHA
        context.depth_func = '<'
        context.cull_face = 'back'

        return self.behind

    def draw_glass(
            self,
            scene: Scene,
            framing: Framing,
            look: Look,
            material: Material,
    ) -> None:
        """
        Draw a glass cube over what is seen through it.

        Args:
            scene: The cube.
            framing: Where it is looked at from.
            look: How the light falls on it.
            material: What its pieces are made of.

        """
        context = self.context
        landing = context.fbo
        viewport = context.viewport

        behind = self.draw_behind(scene, framing, look, material)

        landing.use()
        context.viewport = viewport
        behind.resolve()
        behind.texture.use()

        # What shows through a hole, no piece being in front of it
        if self.copy is None:
            self.copy = context.vertex_array(build_program(context, 'copy'), [])

        context.enable_only(states.NOTHING)
        self.copy.render(states.TRIANGLES, vertices=SCREEN_VERTICES)

        context.enable_only(states.DEPTH_TEST | states.CULL_FACE)
        self.draw_depth(framing, len(scene.instances))
        context.depth_func = '<='

        brush = self.brush(GLASS)
        brush.write(framing, look, material, scene)
        brush.vertex_array.render(instances=len(scene.instances))

        context.depth_func = '<'

    def write_instances(self, scene: Scene) -> None:
        """
        Hand the instances of a scene over, unless they are already there.

        A viewer rebuilds its scene when a move lands and not one frame
        sooner, so a still cube hands the very same one over frame after
        frame: packing twenty-six instances in Python and uploading them
        again buys nothing, and it is the bulk of what such a frame costs
        on the processor.

        Compared by identity, which is exactly the question being asked
        - are these the pieces already on the GPU? They are frozen, so
        the ones that were not replaced cannot have changed, and an
        effect moving some through ``replace()`` hands over new ones,
        which are uploaded as they must be. The pieces and not the scene,
        which is another one at every frame when its material lives.

        The places left empty go with them, which only a mask changes.

        Args:
            scene: The cube to draw.

        """
        if (
                self.uploaded is not None
                and scene.instances is self.uploaded.instances
        ):
            return

        packed = scene.pack_instances(self.uploaded, self.packed)
        self.instance_buffer.write(b''.join(packed))

        occupied = scene.occupancy()

        if occupied and occupied != self.occupied:
            self.places.write(occupied)
            self.occupied = occupied

        self.packed = packed
        self.uploaded = scene

    def draw(
            self,
            scene: Scene,
            camera: OrbitCamera,
            look: Look = DEFAULT_LOOK,
            orientation: Quat = IDENTITY,
            material: Material = DEFAULT_MATERIAL,
    ) -> None:
        """
        Draw a scene into the framebuffer currently in use.

        The framebuffer is neither bound nor cleared here: a viewer and
        an offscreen render own theirs, and only they know what to do
        with it once the cube is drawn. A studio look answers with light
        rather than with colors, and is drawn inside
        ``Pipeline.picture()``, which turns the one into the other. So
        does a material seen through, or anything painted flat, which
        ``paint()`` takes care of.

        Args:
            scene: The cube to draw.
            camera: The camera looking at it.
            look: How the light falls on the cube.
            orientation: How the whole cube is held, on top of what the
                scene already places. The light stays where it is, as a
                lamp does when a cube turns under it.
            material: What its pieces are made of.

        """
        framing = Framing.of(camera, orientation)

        self.write_instances(scene)

        if scene.hidden:
            return

        if material.body == GLASS:
            self.draw_glass(scene, framing, look, material)
            return

        if material.body == LIGHT:
            self.draw_light(
                scene, framing, look, material, {'mirroring': False},
            )
            return

        self.places.use()

        instances = len(scene.instances)

        self.context.enable_only(states.DEPTH_TEST | states.CULL_FACE)

        if look.is_studio:
            self.draw_depth(framing, instances)
            self.context.depth_func = '<='

        brush = self.brush(self.painter(look, material))
        brush.write(framing, look, material, scene)
        brush.vertex_array.render(instances=instances)

        self.context.depth_func = '<'

        # Last, most of it being hidden by then, hence never shaded
        self.core.draw(framing, look, material, scene)

    def release(self) -> None:
        """Give every GPU resource of the renderer back."""
        self.core.release()

        if self.heart is not None:
            self.heart.release()

        if self.ribbons is not None:
            self.ribbons.release()

        if self.behind is not None:
            self.behind.release()

        if self.copy is not None:
            self.copy.program.release()
            self.copy.release()

        self.heart = self.behind = self.copy = self.ribbons = None

        for brush in self.brushes.values():
            brush.release()

        self.brushes.clear()
        self.places.release()
        self.instance_buffer.release()
        self.index_buffer.release()
        self.vertex_buffer.release()


@dataclass(slots=True)
class AxesRenderer:
    """
    The three axes of the grid, drawn as colored segments.

    A marker rather than a solid: no light, no instance, no depth of its
    own. Bound to the length it was built with, hence to a cube size,
    exactly as a ``Renderer`` is bound to a geometry.
    """

    context: 'moderngl.Context'
    program: 'moderngl.Program'
    vertex_buffer: 'moderngl.Buffer'
    vertex_array: 'moderngl.VertexArray'

    @classmethod
    def create(cls, context: 'moderngl.Context', length: float) -> Self:
        """
        Build the renderer of the axes.

        Args:
            context: The context owning the buffer and the program.
            length: How far an axis reaches from the center of the cube,
                in world units.

        Returns:
            A renderer ready to draw the axes.

        """
        program = build_program(context, 'axes')

        vertex_buffer = context.buffer(pack_axes(length))

        return cls(
            context=context,
            program=program,
            vertex_buffer=vertex_buffer,
            vertex_array=context.vertex_array(
                program,
                [
                    (
                        vertex_buffer,
                        AXES_VERTEX_FORMAT,
                        *AXES_VERTEX_ATTRIBUTES,
                    ),
                ],
            ),
        )

    def draw(
            self,
            camera: OrbitCamera,
            orientation: Quat = IDENTITY,
            *,
            lit: bool = False,
    ) -> None:
        """
        Draw the axes into the framebuffer currently in use.

        The depth test is kept on, so that the half of an axis running
        inside the cube stays hidden by it: that is what tells which way
        an axis points rather than merely where it lies.

        Args:
            camera: The camera looking at them.
            orientation: How the whole cube is held, the axes being the
                ones of the cube and not the ones of the world.
            lit: Whether they are drawn among light, inside
                ``Pipeline.picture()``, rather than among colors.

        """
        Framing.of(camera, orientation).write(self.program)
        uniform(self.program, 'lit').value = lit

        self.context.enable_only(states.DEPTH_TEST)

        self.vertex_array.render(states.LINES)

    def release(self) -> None:
        """Give every GPU resource of the renderer back."""
        self.vertex_array.release()
        self.vertex_buffer.release()
        self.program.release()


@dataclass(slots=True)
class GpuTimer:
    """
    How long the GPU truly worked on a frame, read one frame late.

    The one measure a vsync cannot flatter, and the one the processor
    cannot see: a draw call returns as soon as the commands are queued,
    long before anything is drawn.

    **The result is read at the start of the next frame**, never right
    after the draw: asking for it earlier blocks until the GPU is done,
    which would serialize the very pipeline the timer is there to
    measure. One query is enough for that, a result being read before
    the next one starts.

    A query is given back by the garbage collector - moderngl exposes no
    release for it - so a stage simply drops the timer it holds.
    """

    query: 'moderngl.Query'
    running: bool = False
    elapsed: float = 0.0

    @classmethod
    def create(cls, context: 'moderngl.Context') -> 'Self | None':
        """
        Build a timer on a context, when the driver has one to give.

        Args:
            context: The context the frames are drawn with.

        Returns:
            A timer, or nothing at all when timer queries are refused.
            Losing a line of the report is no reason to bring a window
            down.

        """
        import moderngl

        try:
            return cls(query=context.query(time=True))
        except moderngl.Error:  # pragma: no cover
            return None

    @contextmanager
    def timing(self) -> Generator[None]:
        """
        Time what is drawn inside, and read what the last frame took.

        Yields:
            Nothing: the frame is drawn by whoever entered.

        """
        if self.running:
            self.elapsed = self.query.elapsed / NANOSECONDS

        with self.query:
            yield

        self.running = True


@contextmanager
def film_studio(
        geometry: CubeGeometry,
        presentation: Presentation = DEFAULT_PRESENTATION,
        *,
        context: 'moderngl.Context | None' = None,
        paths: int = 0,
) -> Generator[Callable[[Frame], bytes]]:
    """
    Set up what draws frames offscreen, and reads their pixels back.

    Every frame shares one context, one framebuffer and one program: a
    headless context alone costs more than the whole animation it would
    otherwise be created for. They are released on the way out.

    Args:
        geometry: The pieces of the cubes being filmed.
        presentation: The picture to make. The image size, the look, the
            material, the scenery, the drawing and the orientation are read
            here: the palette, the mode and the mask were spent building
            the scenes.
        context: A context to draw with. A headless one is created, and
            released, when left out.
        paths: How many samples a pixel is given when the light is
            followed, zero for the ones of a frame of an animation.

    Yields:
        What draws a frame, given its moments, as rows of RGBA pixels,
        bottom row first.

    """
    with ExitStack() as built:
        if context is None:
            context = create_standalone_context()
            built.callback(context.release)

        check_image_size(context, presentation.size)

        target = OffscreenTarget.create(
            context, presentation.size, Pipeline.landing_samples(
                presentation.look, presentation.material,
                presentation.scenery, presentation.drawing,
            ),
        )
        built.callback(target.release)

        pipeline = Pipeline(context)
        built.callback(pipeline.release)

        renderer = Renderer.create(context, geometry)
        built.callback(renderer.release)

        def draw(frame: Frame) -> bytes:
            """
            Draw one frame, and read its pixels back.

            Returns:
                The rows of RGBA pixels, bottom row first.

            """
            target.use()

            expose(pipeline, renderer, [
                Shot(
                    scene, camera, presentation.look, presentation.orientation,
                    presentation.material, presentation.scenery,
                    presentation.drawing,
                    tracing=share_paths(
                        presentation.quality, paths or poster.FRAME_PATHS,
                        number, len(frame),
                    ),
                )
                for number, (scene, camera) in enumerate(frame)
            ], straight=True)

            return target.read()

        yield draw


@contextmanager
def render_film(
        film: Iterable[Frame],
        geometry: CubeGeometry,
        presentation: Presentation = DEFAULT_PRESENTATION,
        *,
        context: 'moderngl.Context | None' = None,
        paths: int = 0,
) -> Generator[Callable[[], Iterable[bytes]]]:
    """
    Render a series of frames offscreen, and read the pixels back.

    What is entered is a function drawing the whole series, one frame at
    a time as they are asked for: no frame is kept, and a reader needing
    the series twice calls it twice rather than holding it.

    Every frame of every pass is drawn in the same ``film_studio()``, which
    is closed on the way out, however far the reading went.

    A frame handed over several times in a row, as a cube at rest is, is
    drawn and read once a pass: its entries are the same ``bytes``
    object.

    Args:
        film: The moments each frame is made of, read once per pass.
        geometry: The pieces of the cube being filmed.
        presentation: The picture to make. The image size, the look, the
            material, the scenery, the drawing and the orientation are read
            here: the palette, the mode and the mask were spent building
            the scenes.
        context: A context to draw with. A headless one is created, and
            released, when left out.
        paths: How many samples a pixel is given when the light is
            followed, zero for the ones of a frame of an animation.

    Yields:
        What draws the series: one frame per entry, as rows of RGBA
        pixels, bottom row first.

    """
    with film_studio(
            geometry, presentation, context=context, paths=paths,
    ) as draw:
        yield lambda: convert_runs(draw, film)


@contextmanager
def render_frames(
        scenes: Iterable[Scene],
        camera: OrbitCamera,
        presentation: Presentation = DEFAULT_PRESENTATION,
        *,
        context: 'moderngl.Context | None' = None,
        paths: int = 0,
) -> Generator[Callable[[], Iterable[bytes]]]:
    """
    Render a series of scenes offscreen, and read the pixels back.

    The film of a camera nobody moves and of a shutter nobody leaves
    open: ``render_film()`` says how it is entered and what it costs.

    Args:
        scenes: The cubes to draw, all of the same geometry.
        camera: The camera looking at them.
        presentation: The picture to make. The image size, the look, the
            material, the scenery, the drawing and the orientation are read
            here: the palette, the mode and the mask were spent building
            the scenes.
        context: A context to draw with. A headless one is created, and
            released, when left out.
        paths: How many samples a pixel is given when the light is
            followed, zero for the ones of a frame of an animation.

    Yields:
        What draws the series: one frame per scene, as rows of RGBA
        pixels, bottom row first.

    """
    ordered = list(scenes)
    if not ordered:
        yield lambda: ()
        return

    film = list(convert_runs(
        lambda scene: (Moment(scene, camera),), ordered,
    ))

    with render_film(
            film, ordered[0].geometry, presentation, context=context,
            paths=paths,
    ) as frames:
        yield frames


def render_scene(
        scene: Scene,
        camera: OrbitCamera,
        presentation: Presentation = DEFAULT_PRESENTATION,
        *,
        context: 'moderngl.Context | None' = None,
) -> bytes:
    """
    Render a scene offscreen, and read the pixels back.

    Args:
        scene: The cube to draw.
        camera: The camera looking at it.
        presentation: The picture to make, of which the image size, the
            look, the material, the scenery, the drawing and the orientation
            are read.
        context: A context to draw with. A headless one is created, and
            released, when left out.

    Returns:
        The rows of RGBA pixels, bottom row first.

    """
    with render_frames(
            [scene], camera, presentation, context=context,
            paths=poster.IMAGE_PATHS,
    ) as frames:
        pixels, = frames()

    return pixels

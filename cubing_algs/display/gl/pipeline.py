"""
What a picture goes through between the drawing and the screen.

The studio computes light, which has no upper bound, in linear space: it
is drawn into a floating point framebuffer, its samples resolved there,
and then brought to the colors of a screen by a tone mapping. The classic
lighting answers with colors, and is drawn where it lands: the pipeline
is empty for it.

Whoever draws a cube enters ``Pipeline.picture()`` and draws as if it
were the framebuffer in use: neither the renderer nor the axes know there
is a detour. moderngl is imported lazily, as everywhere else in this
sub-module.
"""
from collections.abc import Generator
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING
from typing import Self
from typing import cast

from cubing_algs.display.gl import states
from cubing_algs.display.gl.constants import BACKGROUND_COLOR
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import RENDER_SAMPLES
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.context import allocating
from cubing_algs.display.gl.glsl import program_sources
from cubing_algs.display.gl.uniforms import write_uniforms
from cubing_algs.display.options import DEFAULT_DRAWING
from cubing_algs.display.options import DEFAULT_MATERIAL
from cubing_algs.display.options import DEFAULT_SCENERY
from cubing_algs.display.options import SOLID
from cubing_algs.display.options import Drawing
from cubing_algs.display.options import Material
from cubing_algs.display.options import Scenery

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

    from cubing_algs.display.gl.poster import Tracer

# How a channel of light is stored: sixteen bits of floating point, which
# hold a highlight many times brighter than white.
LIGHT_TYPE = 'f2'

# How a channel of an image is stored.
IMAGE_TYPE = 'f1'

# Vertices of the triangle covering the picture.
SCREEN_VERTICES = 3


def build_program(
        context: 'moderngl.Context',
        name: str,
) -> 'moderngl.Program':
    """
    Compile one of the programs of the backend.

    Args:
        context: The context to compile it on.
        name: The name of the program, a key of ``PROGRAMS``.

    Returns:
        The program.

    """
    vertex, fragment = program_sources(name)

    return context.program(vertex_shader=vertex, fragment_shader=fragment)


@dataclass(slots=True)
class OffscreenTarget:
    """
    A framebuffer rendered to without any window.

    Multisampling cannot be read back directly, so a second, plain
    framebuffer is kept to resolve the samples into before reading.
    ``samples`` is how many were asked for, whatever the context gave.
    """

    framebuffer: 'moderngl.Framebuffer'
    resolved: 'moderngl.Framebuffer'
    size: tuple[int, int]
    samples: int

    @classmethod
    def create(
            cls,
            context: 'moderngl.Context',
            size: tuple[int, int],
            samples: int = RENDER_SAMPLES,
            channel: str = IMAGE_TYPE,
    ) -> Self:
        """
        Build an offscreen framebuffer of a given size.

        Args:
            context: The context owning the framebuffers.
            size: Width and height of the image, in pixels.
            samples: Samples of the multisampled framebuffer, clamped to
                what the context supports. Zero disables antialiasing.
            channel: How a channel is stored, as moderngl names it.

        Returns:
            A target ready to be drawn into.

        """
        with allocating(size):
            # Light is read by the next pass, an image by the processor alone
            resolved = (
                context.simple_framebuffer(size, COLOR_CHANNELS)
                if channel == IMAGE_TYPE
                else context.framebuffer(
                    context.texture(size, COLOR_CHANNELS, dtype=channel),
                    context.depth_renderbuffer(size),
                )
            )
            given = min(samples, context.max_samples)

            if not given:
                return cls(resolved, resolved, size, samples)

            return cls(
                framebuffer=context.framebuffer(
                    context.renderbuffer(
                        size, COLOR_CHANNELS, samples=given, dtype=channel,
                    ),
                    context.depth_renderbuffer(size, samples=given),
                ),
                resolved=resolved,
                size=size,
                samples=samples,
            )

    def fits(self, size: tuple[int, int], samples: int) -> bool:
        """
        Tell whether the target is the one a picture asks for.

        Args:
            size: Width and height of the picture, in pixels.
            samples: Samples of every pixel.

        Returns:
            True when there is no need to build another one.

        """
        return self.size == size and self.samples == samples

    @property
    def texture(self) -> 'moderngl.Texture':
        """
        Give what was drawn, its samples resolved, to the next pass.

        Returns:
            The texture, which only a target holding light has.

        """
        return cast('moderngl.Texture', self.resolved.color_attachments[0])

    def use(
            self,
            background: tuple[float, float, float, float] = BACKGROUND_COLOR,
    ) -> None:
        """
        Make the target current and clear it.

        Args:
            background: Color the framebuffer is cleared with, alpha
                included.

        """
        self.framebuffer.use()
        self.framebuffer.clear(color=background)

    def resolve(self) -> None:
        """Bring the samples of every pixel together, if there are any."""
        if self.framebuffer is not self.resolved:
            self.framebuffer.ctx.copy_framebuffer(
                self.resolved,
                self.framebuffer,
            )

    def read(self) -> bytes:
        """
        Read the pixels of the target back.

        Returns:
            The rows of RGBA pixels, the first one being the bottom of
            the image, as OpenGL stores them.

        """
        self.resolve()

        return self.resolved.read(components=COLOR_CHANNELS)

    def release(self) -> None:
        """
        Give every GPU resource of the target back.

        moderngl forgets what is attached to a framebuffer it releases
        without releasing it, hence the attachments given back one by
        one. A target already released has nothing attached any more.
        """
        for framebuffer in (self.framebuffer, self.resolved):
            attachments = (
                *(framebuffer.color_attachments or ()),
                framebuffer.depth_attachment,
            )
            framebuffer.release()

            for attachment in attachments:
                if attachment is not None:
                    attachment.release()


def is_staged(
        material: Material,
        scenery: Scenery,
        drawing: Drawing = DEFAULT_DRAWING,
) -> bool:
    """
    Tell whether a picture takes more than the drawing of its cube.

    Args:
        material: What the pieces are made of.
        scenery: What the cube stands on.
        drawing: The style it is drawn in.

    Returns:
        True when there is a ground, a backdrop, a halo, something seen
        through, or flat tones, which are light under any lighting.

    """
    return bool(
        scenery.opaque or material.halo or material.body != SOLID
        or drawing.flat,
    )


@dataclass(slots=True)
class Pipeline:
    """
    The passes between the drawing of a cube and where it lands.

    Nothing of it is built until a picture needs it, and what is built is
    kept for the next one: the size of a window hardly ever changes.
    ``limit`` is the most samples a pixel is given, whatever the look asks
    for: a window has a frame to draw before the next refresh, an image
    has not. ``tracer`` is there once a picture was traced.
    """

    context: 'moderngl.Context'
    limit: int = RENDER_SAMPLES

    light: OffscreenTarget | None = field(init=False, default=None)
    covers: dict[str, 'moderngl.VertexArray'] = field(
        init=False, default_factory=dict[str, 'moderngl.VertexArray'],
    )
    targets: dict[str, OffscreenTarget] = field(
        init=False, default_factory=dict[str, OffscreenTarget],
    )
    tracer: 'Tracer | None' = field(init=False, default=None)

    @staticmethod
    def landing_samples(
            look: Look,
            material: Material = DEFAULT_MATERIAL,
            scenery: Scenery = DEFAULT_SCENERY,
            drawing: Drawing = DEFAULT_DRAWING,
    ) -> int:
        """
        Tell how many samples what a picture lands on should have.

        Args:
            look: How the light falls on the cube.
            material: What its pieces are made of.
            scenery: What it stands on.
            drawing: The style the picture is finished in.

        Returns:
            The samples of the look, or none when the pipeline has
            already resolved them on the way.

        """
        if (
                look.is_studio
                or drawing.finish
                or is_staged(material, scenery, drawing)
        ):
            return 0

        return look.samples

    @contextmanager
    def picture(
            self,
            look: Look,
            *,
            straight: bool = False,
    ) -> Generator[None]:
        """
        Draw a picture, and land it in the framebuffer in use.

        The picture is laid over what the framebuffer holds, a window
        being cleared to its background beforehand. Its depth is not
        brought along: whatever is to be hidden by the cube is drawn
        inside.

        Args:
            look: How the light falls on the cube, which decides what
                there is to do.
            straight: Whether the framebuffer is empty, and read back as
                an image: its colors are then left as they are along the
                outline of the cube, where a screen wants them multiplied
                by what they cover.

        Yields:
            Nothing: the cube is drawn by whoever entered.

        """
        if not look.is_studio:
            yield
            return

        landing = self.context.fbo
        viewport = self.context.viewport
        light = self.fit(
            (viewport[2], viewport[3]),
            min(look.samples, self.limit),
        )
        light.use()

        try:
            yield
        finally:
            landing.use()
            self.context.viewport = viewport

        light.resolve()
        self.tone(light, straight=straight)

    def fit(self, size: tuple[int, int], samples: int) -> OffscreenTarget:
        """
        Give the target the light is drawn into, at the size asked for.

        Args:
            size: Width and height of the picture, in pixels.
            samples: Samples of every pixel.

        Returns:
            The target, built again when it is not the last one.

        """
        if self.light is not None and self.light.fits(size, samples):
            return self.light

        if self.light is not None:
            self.light.release()

        self.light = OffscreenTarget.create(
            self.context, size, samples, LIGHT_TYPE,
        )

        return self.light

    def aside(
            self,
            name: str,
            size: tuple[int, int],
            samples: int = 0,
    ) -> OffscreenTarget:
        """
        Give a target a pass is kept in for a later one, by name.

        Args:
            name: The name of the pass.
            size: Width and height of what it draws, in pixels.
            samples: Samples of every pixel.

        Returns:
            The target, built again when it is not the last one.

        """
        target = self.targets.get(name)

        if target is not None and target.fits(size, samples):
            return target

        if target is not None:
            target.release()

        target = OffscreenTarget.create(
            self.context, size, samples, LIGHT_TYPE,
        )
        target.texture.repeat_x = target.texture.repeat_y = False

        self.targets[name] = target

        return target

    def pass_of(self, name: str) -> 'moderngl.VertexArray':
        """
        Give a pass over the whole picture, built on its first use.

        Args:
            name: The name of its program.

        Returns:
            What draws it.

        """
        if name not in self.covers:
            self.covers[name] = self.context.vertex_array(
                build_program(self.context, name), [],
            )

        return self.covers[name]

    def cover(
            self,
            name: str,
            values: 'Mapping[str, object]',
            *,
            over: bool = False,
            added: bool = False,
    ) -> None:
        """
        Run a pass over the whole of the picture.

        It takes the viewport in use, which may be a part of a window.

        Args:
            name: The name of its program.
            values: What it is given, by the name of each uniform.
            over: Whether what it draws, multiplied by what it covers,
                is laid over what is there rather than in its place.
            added: Whether it is added to what is there.

        """
        cover = self.pass_of(name)
        write_uniforms(cover.program, {
            'landing': self.context.viewport[:2], **values,
        })

        self.context.enable_only(
            states.BLEND if over or added else states.NOTHING,
        )
        self.context.blend_func = (
            states.ONE,
            states.ONE if added else states.ONE_MINUS_SRC_ALPHA,
        )

        cover.render(states.TRIANGLES, vertices=SCREEN_VERTICES)

        # What moderngl starts a context with
        self.context.blend_func = (
            states.SRC_ALPHA, states.ONE_MINUS_SRC_ALPHA,
        )

    def tone(
            self,
            light: OffscreenTarget,
            *,
            straight: bool,
            mapped: bool = True,
    ) -> None:
        """
        Turn light into the colors of a screen.

        Args:
            light: What was drawn, its samples resolved.
            straight: Whether the colors are left as they are along the
                outline of the cube.
            mapped: Whether a highlight is still to be brought down to
                what a screen shows.

        """
        light.texture.use()
        self.cover(
            'tone', {'straight': straight, 'mapped': mapped},
            over=not straight,
        )

    def release(self) -> None:
        """Give every GPU resource of the pipeline back."""
        if self.light is not None:
            self.light.release()

        for target in self.targets.values():
            target.release()

        for cover in self.covers.values():
            # A vertex array released has forgotten its program
            cover.program.release()
            cover.release()

        if self.tracer is not None:
            self.tracer.release()

        self.light = self.tracer = None
        self.targets.clear()
        self.covers.clear()

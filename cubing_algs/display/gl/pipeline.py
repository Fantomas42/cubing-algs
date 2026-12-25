# ruff: file-ignore[import-outside-top-level]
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
from contextlib import contextmanager
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING
from typing import Self
from typing import cast

from cubing_algs.display.gl.constants import BACKGROUND_COLOR
from cubing_algs.display.gl.constants import COLOR_CHANNELS
from cubing_algs.display.gl.constants import RENDER_SAMPLES
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.glsl import program_sources

if TYPE_CHECKING:  # pragma: no cover
    import moderngl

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
    """

    framebuffer: 'moderngl.Framebuffer'
    resolved: 'moderngl.Framebuffer'
    size: tuple[int, int]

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
        # Light is read by the next pass, an image by the processor alone
        resolved = (
            context.simple_framebuffer(size, COLOR_CHANNELS)
            if channel == IMAGE_TYPE
            else context.framebuffer(
                context.texture(size, COLOR_CHANNELS, dtype=channel),
                context.depth_renderbuffer(size),
            )
        )
        samples = min(samples, context.max_samples)

        if not samples:
            return cls(framebuffer=resolved, resolved=resolved, size=size)

        return cls(
            framebuffer=context.framebuffer(
                context.renderbuffer(
                    size, COLOR_CHANNELS, samples=samples, dtype=channel,
                ),
                context.depth_renderbuffer(size, samples=samples),
            ),
            resolved=resolved,
            size=size,
        )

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


@dataclass(slots=True)
class Pipeline:
    """
    The passes between the drawing of a cube and where it lands.

    Nothing of it is built until a picture needs it, and what is built is
    kept for the next one: the size of a window hardly ever changes.
    ``limit`` is the most samples a pixel is given, whatever the look asks
    for: a window has a frame to draw before the next refresh, an image
    has not.
    """

    context: 'moderngl.Context'
    limit: int = RENDER_SAMPLES

    light: OffscreenTarget | None = field(init=False, default=None)
    samples: int = field(init=False, default=0)
    program: 'moderngl.Program | None' = field(init=False, default=None)
    screen: 'moderngl.VertexArray | None' = field(init=False, default=None)

    @staticmethod
    def landing_samples(look: Look) -> int:
        """
        Tell how many samples what a picture lands on should have.

        Args:
            look: How the light falls on the cube.

        Returns:
            The samples of the look, or none when the pipeline has
            already resolved them on the way.

        """
        return 0 if look.is_studio else look.samples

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
        if (
                self.light is not None
                and self.light.size == size
                and self.samples == samples
        ):
            return self.light

        if self.light is not None:
            self.light.release()

        self.light = OffscreenTarget.create(
            self.context, size, samples, LIGHT_TYPE,
        )
        self.samples = samples

        return self.light

    def tone(self, light: OffscreenTarget, *, straight: bool) -> None:
        """
        Turn light into the colors of a screen.

        Args:
            light: What was drawn, its samples resolved.
            straight: Whether the colors are left as they are along the
                outline of the cube.

        """
        import moderngl

        if self.screen is None or self.program is None:
            self.program = build_program(self.context, 'tone')
            self.screen = self.context.vertex_array(self.program, [])

        cast('moderngl.Uniform', self.program['straight']).value = straight
        cast('moderngl.Texture', light.resolved.color_attachments[0]).use()

        if straight:
            self.context.enable_only(moderngl.NOTHING)
        else:
            self.context.enable_only(moderngl.BLEND)
            self.context.blend_func = (
                moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA,
            )

        self.screen.render(moderngl.TRIANGLES, vertices=SCREEN_VERTICES)

        # What moderngl starts a context with
        self.context.blend_func = (
            moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA,
        )

    def release(self) -> None:
        """Give every GPU resource of the pipeline back."""
        for built in (self.light, self.screen, self.program):
            if built is not None:
                built.release()

        self.light = self.screen = self.program = None

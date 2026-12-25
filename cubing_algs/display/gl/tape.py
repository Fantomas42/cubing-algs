"""
What is asked of a GPU to draw a picture, written down instead of done.

A ``Tape`` stands where the renderer expects a context: the passes of a
picture go through it, and each one is written with all it takes, its
program, its values, its textures and its states. Whoever holds a GPU,
a browser for instance, only has to do what is written: the way a picture
is made is told once, by the renderer, for a window as for a page.

What changes from a picture to the next - the camera, the layer turning,
the size of the picture - is written by its name: ``live`` says under
which values it is recognized, and what it is then called.

Pure Python: nothing here draws, nor needs moderngl.
"""
import re
import struct
from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from functools import cache
from typing import cast

from cubing_algs.display.gl import states
from cubing_algs.display.gl.glsl import PROGRAMS
from cubing_algs.display.gl.glsl import program_sources

# The size a picture is recorded at: like no other one a pass may ask for,
# so that each of them is told from it.
PICTURE = (1000, 700)

# How a channel is stored where the samples of a poster are added up.
SUM_KIND = 'f4'

# The name of the buffer the pieces of the cube are written in, which is
# no part of the tape.
INSTANCES = -1

# How many bytes a number takes, in a buffer or in a packed value.
FLOAT_SIZE = 4

# The most samples of a pixel a recording asks for.
MOST_SAMPLES = 8

# The kind of the texture telling which places of the cube hold a piece.
GRID = 'grid'

# The uniforms telling a size in pixels, which follows the one of the picture.
SIZES = frozenset({'blur_size', 'draw_size', 'ink_size', 'picture_size'})

# What the tables of a poster hold, in the order they are asked for.
TABLES = ('pieces', 'boxes')

# Where a poster draws something nobody sees before its first tile.
NOWHERE = (-2, -2, 1, 1)

UNIFORM = re.compile(r'^uniform (\w+) (\w+);', re.MULTILINE)
OUTPUT = re.compile(r'^(?:layout\(.+\) )?out \w+ \w+;', re.MULTILINE)

# What a value is written as.
type Json = (
    str | float | tuple[Json, ...] | Mapping[str, Json] | None
)

# What a value known by a name is called: its kind, then what it takes.
type Tag = tuple[Json, ...]

type Mask = tuple[bool, bool, bool, bool]


@cache
def program_names() -> dict[tuple[str, str], str]:
    """
    Tell the programs of the backend by their sources.

    Returns:
        The name of each one.

    """
    return {program_sources(name): name for name in PROGRAMS}


@cache
def declared_uniforms(name: str) -> dict[str, str]:
    """
    Read what a program is given.

    Args:
        name: The name of the program.

    Returns:
        The type of every uniform, by its name.

    """
    return {
        uniform: kind
        for source in program_sources(name)
        for kind, uniform in UNIFORM.findall(source)
    }


@cache
def paints(name: str) -> bool:
    """
    Tell whether a program gives a pixel a color.

    One which only writes how far things are leaves the colors undefined
    on a desktop, where nothing complains, and is refused by a browser
    unless they are masked.

    Args:
        name: The name of the program.

    Returns:
        True when its last shader has an output.

    """
    return OUTPUT.search(program_sources(name)[1]) is not None


def plain(value: object) -> Json:
    """
    Write a value of a uniform as numbers.

    Args:
        value: A number, or several of them, possibly packed.

    Returns:
        The number, or all of them, as precise as a GPU is.

    Raises:
        TypeError: When it is nothing a uniform takes.

    """
    if isinstance(value, bytes):
        value = struct.unpack(f'<{ len(value) // FLOAT_SIZE }f', value)

    if isinstance(value, int):
        return int(value)

    if isinstance(value, float):
        return float(f'{ value:.8g}')

    if isinstance(value, Sequence) and not isinstance(value, str):
        return tuple(plain(channel) for channel in value)

    msg = f'A uniform takes numbers, got { value !r}'
    raise TypeError(msg)


def extent(size: tuple[int, int]) -> Tag:
    """
    Tell a size from the one of the picture.

    Args:
        size: A width and a height, in pixels.

    Returns:
        How many times the picture it is, how high it is in the same
        proportions, or its very width and height.

    """
    width, height = PICTURE

    for scale in (1, 2):
        if size == (width * scale, height * scale):
            return ('picture', scale)

    if size[0] == round(size[1] * width / height):
        return ('high', size[1])

    return ('fixed', *size)


class Held:
    """What a renderer gives back once done with it."""

    __slots__ = ()

    def release(self) -> None:
        """Do nothing, no GPU holding anything."""


@dataclass(slots=True, eq=False)
class TapeUniform:
    """A uniform of a program: what it was last given, if anything."""

    value: object = None

    def write(self, data: bytes) -> None:
        """
        Take a value already packed.

        Args:
            data: Its numbers, on four bytes each.

        """
        self.value = data


@dataclass(slots=True, eq=False)
class TapeProgram(Held):
    """A program, known by its name."""

    name: str
    uniforms: dict[str, TapeUniform]

    def get(self, name: str, default: None) -> TapeUniform | None:
        """
        Give a uniform, if the program has it.

        Args:
            name: The name of the uniform.
            default: What to give back otherwise.

        Returns:
            The uniform, or the default.

        """
        return self.uniforms.get(name, default)

    def __getitem__(self, name: str) -> TapeUniform:
        """
        Give a uniform the program has.

        Args:
            name: The name of the uniform.

        Returns:
            The uniform.

        """
        return self.uniforms[name]


@dataclass(slots=True, eq=False)
class TapeBuffer(Held):
    """
    Some vertices, triangles or instances.

    ``number`` is where the reel keeps what it holds, ``INSTANCES`` for the
    pieces of the cube, written while the picture is made.
    """

    tape: 'Tape'
    number: int

    def write(self, data: bytes) -> None:
        """
        Take the pieces of the cube at one of the moments of the picture.

        Args:
            data: Its instances, packed.

        """
        self.tape.steps.append({
            'do': 'place', 'moment': self.tape.moments.index(data),
        })


@dataclass(slots=True, eq=False)
class TapeTexture(Held):
    """
    A texture, or where a framebuffer keeps its samples.

    ``number`` is its place among the ones of the tape. ``table`` names
    what it is filled with by whoever plays the tape, which knows it.
    """

    tape: 'Tape'
    number: int
    kind: str
    size: tuple[int, int] = (1, 1)
    samples: int = 0
    table: str = ''
    repeat_x: bool = True
    repeat_y: bool = True
    filter: tuple[int, int] = (states.LINEAR, states.LINEAR)

    def use(self, location: int = 0) -> None:
        """
        Hand the texture over to the next draws.

        Args:
            location: The unit they read it from.

        """
        # A flat texture and a deep one share a unit without a fight
        self.tape.units[location, self.kind == GRID] = self

    def write(self, data: bytes) -> None:
        """
        Take what the texture holds, and leave it.

        Args:
            data: The places of the grid holding a piece, which whoever
                plays the tape reads off its pieces.

        """

    def build_mipmaps(self) -> None:
        """Make the smaller versions of the texture."""
        self.filter = (states.LINEAR_MIPMAP_LINEAR, states.LINEAR)
        self.tape.steps.append({'do': 'mips', 'texture': self.number})

    def written(self) -> Json:
        """
        Write what it takes to make the texture.

        Returns:
            Its kind, its size and its samples.

        """
        return {
            'kind': self.kind, 'size': extent(self.size),
            'samples': self.samples, 'table': self.table,
            'repeat': int(self.repeat_x and self.repeat_y),
            'filter': self.filter[0],
        }


@dataclass(slots=True, eq=False)
class TapeFramebuffer(Held):
    """
    What a picture is drawn into.

    ``number`` is its place among the ones of the tape. Its masks are only
    read when it is used or cleared, as moderngl does: a mask changed in
    between is without effect until then, here as on a screen.
    """

    ctx: 'Tape'
    number: int
    color_attachments: tuple[TapeTexture, ...]
    depth_attachment: TapeTexture | None = None
    color_mask: Mask = (True, True, True, True)
    depth_mask: bool = True

    @property
    def size(self) -> tuple[int, int]:
        """
        Tell how large the picture is.

        Returns:
            Its width and height, in pixels.

        """
        return self.color_attachments[0].size

    @property
    def samples(self) -> int:
        """
        Tell how many samples a pixel has.

        Returns:
            Their number, zero for a plain one.

        """
        return self.color_attachments[0].samples

    @property
    def summing(self) -> bool:
        """
        Tell whether the samples of a poster are added up there.

        Returns:
            True when they are, over many pictures.

        """
        return self.color_attachments[0].kind == SUM_KIND

    def use(self) -> None:
        """Have the next draws land there."""
        self.ctx.fbo = self
        self.ctx.viewport = (0, 0, *self.size)
        self.ctx.masks = self.masks()

    def clear(
            self,
            color: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0),
            depth: float = 1.0,
    ) -> None:
        """
        Forget what was drawn there, where the masks let it.

        The samples of a poster stay from a picture to the next: starting
        them over belongs to whoever plays the tape.

        Args:
            color: What every pixel is given.
            depth: How far every pixel is.

        """
        self.ctx.masks = self.masks()

        if not self.summing:
            self.ctx.steps.append({
                'do': 'clear', 'into': self.number, 'color': plain(color),
                'far': depth, **self.ctx.masks,
            })

    def masks(self) -> dict[str, Json]:
        """
        Write what is let through.

        Returns:
            Which channels of a color, and whether the depth is.

        """
        return {
            'mask': plain(self.color_mask), 'deep': int(self.depth_mask),
        }

    def written(self) -> Json:
        """
        Write what it takes to make the framebuffer.

        Returns:
            Where its colors and its depth are.

        """
        depth = self.depth_attachment

        return {
            'colors': tuple(color.number for color in self.color_attachments),
            'depth': None if depth is None else depth.number,
        }


@dataclass(slots=True, eq=False)
class TapeVertexArray(Held):
    """
    A program, and the vertices it reads.

    ``buffers`` are written with their layout and the names of what is in
    them, ``index`` being the triangles.
    """

    tape: 'Tape'
    program: TapeProgram
    buffers: tuple[tuple[int, *tuple[str, ...]], ...]
    index: int | None

    @property
    def placed(self) -> bool:
        """
        Tell whether the pieces of the cube are what is drawn.

        Returns:
            True when they are read.

        """
        return any(number == INSTANCES for number, *_ in self.buffers)

    def render(
            self,
            mode: int = states.TRIANGLES,
            vertices: int = 0,
            instances: int = 1,
    ) -> None:
        """
        Write a draw down, with all it takes.

        Args:
            mode: What the vertices are put together as.
            vertices: How many there are, all of the triangles when left
                out.
            instances: How many times they are drawn.

        """
        self.tape.draw(self, mode, vertices, instances)


@dataclass(slots=True, eq=False)
class Reel:
    """
    What several tapes have in common, each of it kept once.

    ``buffers`` are the meshes, and ``values`` what the programs are given
    that stays the same from a picture to the next. ``programs`` are the
    names of all that are used.
    """

    buffers: list[bytes] = field(default_factory=list)
    values: list[Json] = field(default_factory=list)
    programs: list[str] = field(default_factory=list)

    @staticmethod
    def keep[Item](kept: list[Item], item: Item) -> int:
        """
        Keep something, unless it is there.

        Args:
            kept: What is.
            item: What to keep.

        Returns:
            Its place.

        """
        if item not in kept:
            kept.append(item)

        return kept.index(item)


@dataclass(slots=True, eq=False)
class Tape:
    """
    A context which writes down what it is asked.

    ``moments`` are the packed pieces of the cube at each moment of the
    picture, and ``live`` what a value of a uniform is called when it is
    known by a name. The rest is what the renderer uses of a context of
    moderngl, under the same names.
    """

    reel: Reel
    moments: list[bytes]
    live: Mapping[str, Mapping[Json, Tag]]

    steps: list[Json] = field(default_factory=list)
    textures: list[TapeTexture] = field(default_factory=list)
    framebuffers: list[TapeFramebuffer] = field(default_factory=list)
    units: dict[tuple[int, bool], TapeTexture] = field(default_factory=dict)

    max_samples: int = MOST_SAMPLES
    flags: int = states.NOTHING
    blend_func: tuple[int, int] = (
        states.SRC_ALPHA, states.ONE_MINUS_SRC_ALPHA,
    )
    depth_func: str = '<'
    cull_face: str = 'back'
    front_face: str = 'ccw'
    viewport: tuple[int, int, int, int] = (0, 0, *PICTURE)
    fbo: TapeFramebuffer = field(init=False)
    masks: dict[str, Json] = field(init=False)

    @staticmethod
    def program(
            vertex_shader: str,
            fragment_shader: str,
    ) -> TapeProgram:
        """
        Give a program of the backend.

        Args:
            vertex_shader: The source of its first shader.
            fragment_shader: The one of its second.

        Returns:
            The program, under its name.

        """
        name = program_names()[vertex_shader, fragment_shader]

        return TapeProgram(name, {
            uniform: TapeUniform() for uniform in declared_uniforms(name)
        })

    def buffer(
            self,
            data: bytes = b'',
            *,
            reserve: int = 0,
            dynamic: bool = False,
    ) -> TapeBuffer:
        """
        Keep some vertices or some triangles.

        Args:
            data: What they are, packed.
            reserve: The room of what is written later, the pieces.
            dynamic: Whether they change.

        Returns:
            The buffer.

        """
        return TapeBuffer(self, (
            INSTANCES if reserve and dynamic
            else self.reel.keep(self.reel.buffers, data)
        ))

    def vertex_array(
            self,
            program: TapeProgram,
            content: Sequence[tuple[TapeBuffer, *tuple[str, ...]]],
            index_buffer: TapeBuffer | None = None,
            index_element_size: int = 4,
    ) -> TapeVertexArray:
        """
        Tell a program where to read its vertices.

        Args:
            program: The program.
            content: The buffers, each with its layout and the names of
                what is in it.
            index_buffer: The triangles, when there are some.
            index_element_size: How many bytes a number of them takes.

        Returns:
            What draws them.

        Raises:
            ValueError: When it does not take four, as whoever plays the
                tape reads them.

        """
        if index_element_size != FLOAT_SIZE:
            msg = f'An index takes 4 bytes, got { index_element_size }'
            raise ValueError(msg)

        return TapeVertexArray(
            self, program,
            tuple((buffer.number, *layout) for buffer, *layout in content),
            None if index_buffer is None else index_buffer.number,
        )

    def keep_texture(
            self,
            kind: str,
            size: tuple[int, int],
            samples: int = 0,
            table: str = '',
    ) -> TapeTexture:
        """
        Write down that a texture is needed.

        Args:
            kind: How it is stored.
            size: Its width and height, in pixels.
            samples: How many samples a pixel has.
            table: What it is filled with.

        Returns:
            The texture.

        """
        texture = TapeTexture(
            self, len(self.textures), kind, size, samples, table,
        )
        self.textures.append(texture)

        return texture

    def texture(
            self,
            size: tuple[int, int],
            _components: int,
            data: bytes | None = None,
            *,
            dtype: str = 'f1',
    ) -> TapeTexture:
        """
        Write down that a texture is needed.

        The ones given what they hold are the tables of a poster, the
        pieces then their boxes.

        Args:
            size: Its width and height.
            data: What it holds.
            dtype: How a channel is stored, of the four there always are.

        Returns:
            The texture.

        """
        if data is None:
            return self.keep_texture(dtype, size)

        known = sum(texture.table in TABLES for texture in self.textures)

        return self.keep_texture(dtype, (1, 1), table=TABLES[known])

    def texture3d(
            self,
            _size: tuple[int, int, int],
            _components: int,
            alignment: int = 1,
    ) -> TapeTexture:
        """
        Write down that the places of the grid are needed.

        Args:
            alignment: What the length of a row is a multiple of.

        Returns:
            The texture, told by its kind alone.

        """
        return self.keep_texture(GRID, (alignment, alignment), table=GRID)

    def renderbuffer(
            self,
            size: tuple[int, int],
            _components: int,
            *,
            samples: int,
            dtype: str,
    ) -> TapeTexture:
        """
        Write down that the samples of a picture are to be kept.

        Args:
            size: The width and height of the picture.
            samples: How many samples a pixel has.
            dtype: How a channel is stored, of the four there always are.

        Returns:
            Where they are kept.

        """
        return self.keep_texture(dtype, size, samples)

    def depth_renderbuffer(
            self,
            size: tuple[int, int],
            samples: int = 0,
    ) -> TapeTexture:
        """
        Write down that the depth of a picture is to be kept.

        Args:
            size: The width and height of the picture.
            samples: How many samples a pixel has.

        Returns:
            Where it is kept.

        """
        return self.keep_texture('depth', size, samples)

    def framebuffer(
            self,
            color_attachments: TapeTexture | Sequence[TapeTexture],
            depth_attachment: TapeTexture | None = None,
    ) -> TapeFramebuffer:
        """
        Put together what a picture is drawn into.

        Args:
            color_attachments: Where its colors are kept.
            depth_attachment: Where its depth is.

        Returns:
            The framebuffer.

        """
        framebuffer = TapeFramebuffer(
            self, len(self.framebuffers),
            (color_attachments,) if isinstance(color_attachments, TapeTexture)
            else tuple(color_attachments),
            depth_attachment,
        )
        self.framebuffers.append(framebuffer)

        return framebuffer

    def simple_framebuffer(
            self,
            size: tuple[int, int],
            components: int,
    ) -> TapeFramebuffer:
        """
        Put together what an image is drawn into.

        Args:
            size: Its width and height, in pixels.
            components: How many channels it has.

        Returns:
            The framebuffer.

        """
        return self.framebuffer(
            self.texture(size, components), self.depth_renderbuffer(size),
        )

    def copy_framebuffer(
            self,
            target: TapeFramebuffer,
            source: TapeFramebuffer,
    ) -> None:
        """
        Bring the samples of every pixel together.

        Args:
            target: Where they land.
            source: Where they are.

        """
        self.steps.append({
            'do': 'resolve', 'from': source.number, 'into': target.number,
        })

    def enable_only(self, flags: int) -> None:
        """
        Turn some tests on, and the others off.

        Args:
            flags: Which ones, as ``states`` counts them.

        """
        self.flags = flags

    def enable(self, flags: int) -> None:
        """
        Turn some tests on, the others staying as they are.

        Args:
            flags: Which ones, as ``states`` counts them.

        """
        self.flags |= flags

    def finish(self) -> None:
        """Do nothing, no GPU being busy."""

    def draw(
            self,
            array: TapeVertexArray,
            mode: int,
            vertices: int,
            instances: int,
    ) -> None:
        """
        Write a draw down.

        The samples of a poster are written once, where nobody sees them:
        cutting them in tiles belongs to whoever has a GPU.

        Args:
            array: What is drawn.
            mode: What its vertices are put together as.
            vertices: How many there are.
            instances: How many times they are drawn.

        """
        into = self.fbo

        if into.summing and self.viewport != NOWHERE:
            return

        name = array.program.name
        self.reel.keep(self.reel.programs, name)
        reads: dict[str, Json] = {}
        still: dict[str, Json] = {}
        live: dict[str, Json] = {}

        for uniform, kind in declared_uniforms(name).items():
            value = array.program.uniforms[uniform].value

            if kind.startswith('sampler'):
                unit = value if isinstance(value, int) else 0
                texture = self.units.get((unit, kind == 'sampler3D'))

                # One nobody has bound is one the program does not read
                if texture is not None:
                    reads[uniform] = texture.number
            elif value is not None:
                self.sort(uniform, value, still, live)

        if into.summing:
            live['sample_index'] = ('sample',)

        self.steps.append({
            'do': 'trace' if into.summing else 'draw',
            'program': name, 'into': into.number,
            'still': self.reel.keep(self.reel.values, still),
            'live': live, 'reads': reads,
            'buffers': array.buffers, 'index': array.index,
            'mode': mode, 'vertices': vertices,
            # As many as there are pieces, for the ones of a cube
            'instances': 0 if array.placed else instances,
            'flags': self.flags, 'blend': self.blend_func,
            'depth': self.depth_func, 'cull': self.cull_face,
            'front': self.front_face, **self.masks,
            **({} if paints(name) else {'mask': (0, 0, 0, 0)}),
        })

    def sort(
            self,
            uniform: str,
            value: object,
            still: dict[str, Json],
            live: dict[str, Json],
    ) -> None:
        """
        Tell what changes from a picture to the next from what does not.

        Args:
            uniform: The name of a uniform.
            value: What it is given.
            still: Where it goes when it always is.
            live: Where what it is called goes when it is known by a name.

        """
        number = plain(value)

        if uniform in SIZES:
            live[uniform] = ('size', *extent(cast('tuple[int, int]', value)))
        elif (tag := self.live.get(uniform, {}).get(number)) is not None:
            live[uniform] = tag
        else:
            still[uniform] = number

    def written(self, landing: TapeFramebuffer) -> Json:
        """
        Write the whole of the tape.

        Args:
            landing: Where the picture is at the end.

        Returns:
            What it takes to make the picture again.

        """
        return {
            'textures': tuple(texture.written() for texture in self.textures),
            'framebuffers': tuple(
                framebuffer.written() for framebuffer in self.framebuffers
            ),
            'steps': tuple(self.steps),
            'landing': landing.number,
        }

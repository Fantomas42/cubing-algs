"""
A 3D object written as USDZ, what augmented reality opens at Apple.

The file is an archive that is not compressed, holding the description of
the object in the text form of USD and its textures, everything starting
on a multiple of 64 bytes.

The materials are the ones every viewer has, ``UsdPreviewSurface``, which
cannot say all a picture shows. What it approximates:

- the varnish is told by the index of what reflects, a duller one bending
  the light less;
- ``glass`` is seen through and takes its reflections, but bends nothing
  of what is behind it;
- ``hologram`` is a glow half seen through, over a black no light changes:
  the lights of the viewer still shine a little on it;
- a light brighter than white is told as such, and most viewers stop at
  white.

The layers of a ``twisted`` cube are told point by point along time, which
some viewers do not play: the pieces then turn without bending.

Pure Python, no external dependency.
"""
import math
import zipfile
from collections.abc import Iterable
from collections.abc import Sequence
from io import BytesIO
from itertools import chain

from cubing_algs.display.gl.baking import GLOW_PEAK
from cubing_algs.display.gl.model import Bend
from cubing_algs.display.gl.model import Coat
from cubing_algs.display.gl.model import Model
from cubing_algs.display.gl.model import Solid
from cubing_algs.display.gl.paint import GLASS_INDEX
from cubing_algs.display.gl.paint import Paint
from cubing_algs.display.gl.transforms import Vec3

# What every file of the archive starts on a multiple of.
ALIGNMENT = 64

# How long the header of a file of the archive is, short of its name, and
# the number its filling goes by, which nobody reads.
HEADER = 30
FILLING = b'\x86\x19'

# The archive tells the same date whenever it is written: the first one it
# has a word for.
WRITTEN = (1980, 1, 1, 0, 0, 0)

# How many units of time a second is made of.
TIME_CODES = 60

# How much of the light an ordinary plastic reflects.
PLASTIC_SHARE = 0.04

# How finely a number is told, then a place, the half of a cube being one,
# and then a direction: text takes room.
DECIMALS = 6
PLACE_DECIMALS = 4
NORMAL_DECIMALS = 3

# What lets a mesh wear a material.
BINDING = 'prepend apiSchemas = ["MaterialBindingAPI"]'

INDENT = '    '


def number(value: float, decimals: int = DECIMALS) -> str:
    """
    Write a number.

    Args:
        value: The number.
        decimals: How finely.

    Returns:
        It, as short as it can be.

    """
    return f'{ round(value, decimals) + 0.0:.{ decimals + 1 }g}'


def group(values: Iterable[float], decimals: int = DECIMALS) -> str:
    """
    Write a vector or a color.

    Args:
        values: Its numbers.
        decimals: How finely each one is written.

    Returns:
        It, between brackets.

    """
    # As number() does, a million times over for a twisted cube
    form = f'.{ decimals + 1 }g'
    written = [f'{ round(value, decimals) + 0.0:{ form }}' for value in values]

    return f'({ ",".join(written) })'


def row(
        values: Iterable[Iterable[float]],
        decimals: int = PLACE_DECIMALS,
) -> str:
    """
    Write a list of vectors.

    Args:
        values: The vectors.
        decimals: How finely each number is written.

    Returns:
        The list.

    """
    return f'[{ ",".join(group(value, decimals) for value in values) }]'


def samples(moments: Iterable[tuple[float, str]]) -> str:
    """
    Write what a value is along time.

    Args:
        moments: The dates in seconds, and the value at each one.

    Returns:
        The values by date.

    """
    return '{ ' + ', '.join(
        f'{ time * TIME_CODES:.4f}: { value }' for time, value in moments
    ) + ' }'


def nested(head: str, lines: Iterable[str]) -> list[str]:
    """
    Write a block of the description.

    Args:
        head: What it is.
        lines: What it holds.

    Returns:
        Its lines.

    """
    return [head, '{', *(INDENT + line for line in lines), '}']


def shine_index(gloss: float) -> float:
    """
    Find what reflects a share of what an ordinary plastic does.

    Args:
        gloss: The share.

    Returns:
        How much it bends the light.

    """
    reflected = math.sqrt(gloss * PLASTIC_SHARE)

    return (1.0 + reflected) / (1.0 - reflected)


def reader(name: str, material: str, *, scale: float) -> list[str]:
    """
    Read a texture.

    Args:
        name: The name of the texture.
        material: The place of the material reading it.
        scale: What it is multiplied by.

    Returns:
        The lines of the shader reading it.

    """
    return nested(f'def Shader "{ name }"', (
        'uniform token info:id = "UsdUVTexture"',
        f'asset inputs:file = @textures/{ name }.png@',
        f'float2 inputs:st.connect = <{ material }/places.outputs:result>',
        f'float4 inputs:scale = { group([scale] * 3 + [1.0]) }',
        'token inputs:sourceColorSpace = "sRGB"',
        'token inputs:wrapS = "clamp"',
        'token inputs:wrapT = "clamp"',
        'float3 outputs:rgb',
    ))


def write_material(name: str, paint: Paint, *, glowing: bool) -> list[str]:
    """
    Write a material.

    Args:
        name: Its name.
        paint: The paint.
        glowing: Whether the object has a texture of the light it gives.

    Returns:
        Its lines.

    """
    place = f'/cube/materials/{ name }'
    # What no light falls on is black, and gives its color as a light
    color, glow = (
        (paint.color, paint.glow) if paint.lit
        else ((0.0, 0.0, 0.0), paint.color)
    )
    told = [f'color3f inputs:diffuseColor = { group(color) }']
    glowed = [f'color3f inputs:emissiveColor = { group(glow) }']
    readers = []

    if paint.baked:
        source = f'<{ place }/color.outputs:rgb>'
        told = [f'color3f inputs:diffuseColor.connect = { source }']
        readers = [
            *nested('def Shader "places"', (
                'uniform token info:id = "UsdPrimvarReader_float2"',
                'string inputs:varname = "st"',
                'float2 outputs:result',
            )),
            *reader('color', place, scale=color[0]),
        ]

        if glowing:
            source = f'<{ place }/glow.outputs:rgb>'
            glowed = [f'color3f inputs:emissiveColor.connect = { source }']
            readers += reader('glow', place, scale=GLOW_PEAK)

    index = GLASS_INDEX if paint.through else shine_index(
        paint.gloss if paint.lit else 0.0,
    )

    opacity = paint.opacity * (1.0 - paint.through)

    return nested(f'def Material "{ name }"', (
        f'token outputs:surface.connect = <{ place }/surface.outputs:surface>',
        *nested('def Shader "surface"', (
            'uniform token info:id = "UsdPreviewSurface"',
            *told,
            *glowed,
            f'float inputs:roughness = { number(paint.roughness) }',
            f'float inputs:metallic = { number(paint.metalness) }',
            f'float inputs:ior = { number(index) }',
            f'float inputs:opacity = { number(opacity) }',
            'token outputs:surface',
        )),
        *readers,
    ))


def write_vectors(
        what: str,
        forms: Sequence[Sequence[Vec3]],
        bends: Sequence[Bend],
        decimals: int,
) -> list[str]:
    """
    Write points or normals, along time when they change.

    Args:
        what: What they are.
        forms: The ones of each form, the first one being at rest.
        bends: When each form is taken.
        decimals: How finely each number is written.

    Returns:
        The lines.

    """
    written = [row(form, decimals) for form in forms]
    lines = [f'{ what } = { written[0] }']

    if bends:
        lines.append(f'{ what }.timeSamples = ' + samples(
            (bend.time, written[bend.form]) for bend in bends
        ))

    return lines


def write_part(
        solid: Solid,
        coat: Coat,
        place: int,
        material: str,
) -> list[str]:
    """
    Write a part of a piece.

    Args:
        solid: The piece.
        coat: Its paints.
        place: Which part it is.
        material: The name of its material.

    Returns:
        Its lines.

    """
    form, places, bends = solid.forms[place], coat.places[place], solid.bends
    points = [form.points, *(points for points, _ in form.bends)]
    bounds = [
        [choose(column) for column in zip(*chain(*points), strict=True)]
        for choose in (min, max)
    ]
    corners = [str(index) for index in form.indices]
    triangles = len(corners) // 3

    upright = [(across, 1.0 - down) for across, down in places]

    return nested(
        f'def Mesh "part_{ place }" ({ BINDING })',
        (
            f'uniform bool doubleSided = { int(coat.paints[place].sheer) }',
            'uniform token subdivisionScheme = "none"',
            f'float3[] extent = { row(bounds) }',
            f'int[] faceVertexCounts = [{ ", ".join(["3"] * triangles) }]',
            f'int[] faceVertexIndices = [{ ", ".join(corners) }]',
            *write_vectors(
                'point3f[] points', points, bends, PLACE_DECIMALS,
            ),
            *write_vectors(
                'normal3f[] normals',
                [form.normals, *(normals for _, normals in form.bends)],
                bends, NORMAL_DECIMALS,
            ),
            'uniform token normals:interpolation = "vertex"',
            *([
                # Its pictures are read from the bottom up
                f'texCoord2f[] primvars:st = { row(upright) }',
                'uniform token primvars:st:interpolation = "vertex"',
            ] if places else []),
            f'rel material:binding = </cube/materials/{ material }>',
        ),
    )


def write_coat(
        name: str,
        solid: Solid,
        coat: Coat,
        materials: dict[Paint, str],
) -> list[str]:
    """
    Write a piece as it is for some time, or for ever.

    Args:
        name: Its name.
        solid: The piece.
        coat: Its paints.
        materials: The names of the materials.

    Returns:
        Its lines.

    """
    moments = [
        (time, '"invisible"' if place % 2 else '"inherited"')
        for place, time in enumerate(coat.shown)
    ]

    if moments and moments[0][0] > 0.0:
        moments.insert(0, (0.0, '"invisible"'))

    return nested(f'def Xform "{ name }"', chain(
        [f'token visibility.timeSamples = { samples(moments) }']
        if moments else [],
        *(
            write_part(solid, coat, place, materials[paint])
            for place, paint in enumerate(coat.paints)
        ),
    ))


def write_solid(solid: Solid, materials: dict[Paint, str]) -> list[str]:
    """
    Write a piece.

    Args:
        solid: The piece.
        materials: The names of the materials.

    Returns:
        Its lines.

    """
    turned = [
        'quatf xformOp:orient = (1, 0, 0, 0)',
        'quatf xformOp:orient.timeSamples = ' + samples(
            (time, group(turned)) for time, turned in solid.postures
        ),
        'uniform token[] xformOpOrder = ["xformOp:orient"]',
    ] if solid.postures else []

    return nested(
        f'def Xform "{ solid.name.replace("-", "_") }"',
        chain(turned, *(
            write_coat(f'coat_{ place }', solid, coat, materials)
            for place, coat in enumerate(solid.coats)
        )),
    )


def write_stage(model: Model) -> str:
    """
    Describe an object.

    Args:
        model: The object.

    Returns:
        The text of its description.

    """
    materials = {
        paint: f'paint_{ place }'
        for place, paint in enumerate(dict.fromkeys(
            paint for solid in model.solids
            for coat in solid.coats for paint in coat.paints
        ))
    }
    glowing = bool(model.textures and model.textures.glow)
    lift = model.lift * model.scale
    order = '["xformOp:translate", "xformOp:scale"]'
    head = [
        '#usda 1.0', '(',
        '    defaultPrim = "cube"',
        '    metersPerUnit = 1',
        '    upAxis = "Y"',
    ]

    if model.duration:
        head += [
            '    autoPlay = true',
            '    playbackMode = "loop"',
            '    startTimeCode = 0',
            f'    endTimeCode = { model.duration * TIME_CODES:.4f}',
            f'    timeCodesPerSecond = { TIME_CODES }',
            f'    framesPerSecond = { TIME_CODES }',
        ]

    return '\n'.join([*head, ')', '', *nested(
        'def Xform "cube" (kind = "component")', chain(
            [
                f'double3 xformOp:translate = (0, { lift:.6f}, 0)',
                f'float3 xformOp:scale = { group([model.scale] * 3) }',
                f'uniform token[] xformOpOrder = { order }',
            ],
            *(write_solid(solid, materials) for solid in model.solids),
            nested('def Scope "materials"', chain.from_iterable(
                write_material(name, paint, glowing=glowing)
                for paint, name in materials.items()
            )),
        ),
    ), ''])


def encode_usdz(model: Model) -> bytes:
    """
    Write an object as a ``.usdz`` file.

    Args:
        model: The object.

    Returns:
        The bytes of the file, the same ones for the same object.

    """
    # The description comes first: it is what a viewer opens
    files = {'cube.usda': write_stage(model).encode()}

    if model.textures:
        files |= {
            f'textures/{ name }.png': picture
            for name, picture in model.textures._asdict().items() if picture
        }

    return write_package(files)


def write_package(files: dict[str, bytes]) -> bytes:
    """
    Gather files the way a viewer reads them without unpacking them.

    Args:
        files: The files, by name.

    Returns:
        The archive, each file starting at a multiple of ``ALIGNMENT``.

    """
    written = BytesIO()

    with zipfile.ZipFile(written, 'w', zipfile.ZIP_STORED) as archive:
        for name, data in files.items():
            entry = zipfile.ZipInfo(name, WRITTEN)
            start = written.tell() + HEADER + len(name)
            room = -start % ALIGNMENT

            if room < len(FILLING) + 2:
                # Too little for the filling to tell its own length
                room += ALIGNMENT

            room -= len(FILLING) + 2
            entry.extra = FILLING + room.to_bytes(2, 'little') + bytes(room)
            archive.writestr(entry, data)

    return written.getvalue()

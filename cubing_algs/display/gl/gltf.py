"""
A 3D object written as binary glTF, the ``.glb`` files.

The format is the one of Khronos, version 2.0: a list of nodes, meshes and
materials in JSON, followed by all the numbers in one block. What a plain
material has no word for goes through extensions, none of which is
required: a viewer that does not know one shows the object all the same.

- ``KHR_materials_specular``: how much of a varnish there is.
- ``KHR_materials_emissive_strength``: a light brighter than white.
- ``KHR_materials_transmission``, ``KHR_materials_ior`` and
  ``KHR_materials_volume``: the glass.
- ``KHR_materials_unlit``: the hologram, which no light falls on.

Pure Python, no external dependency.
"""
import json
import sys
from array import array
from collections.abc import Iterable
from dataclasses import dataclass
from dataclasses import field
from itertools import chain
from operator import sub
from struct import pack

from cubing_algs.display.gl.baking import GLOW_PEAK
from cubing_algs.display.gl.model import Bend
from cubing_algs.display.gl.model import Coat
from cubing_algs.display.gl.model import Model
from cubing_algs.display.gl.model import Solid
from cubing_algs.display.gl.paint import GLASS_INDEX
from cubing_algs.display.gl.paint import Paint
from cubing_algs.display.gl.transforms import Vec3

MAGIC = b'glTF'
VERSION = 2
JSON_CHUNK = b'JSON'
BINARY_CHUNK = b'BIN\0'

# Everything starts on a multiple of four bytes.
ALIGNMENT = 4

# What the format calls the numbers, and what they are used for.
FLOAT = 5126
UNSIGNED_SHORT = 5123
UNSIGNED_INT = 5125
VERTICES = 34962
INDICES = 34963

# The most points indices of two bytes tell apart, the last number being
# kept by the format.
SHORT_POINTS = 65535

# How many numbers make a value of each type.
WIDTHS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}

type Json = dict[str, object]


def aligned(data: bytes, filler: bytes = b'\0') -> bytes:
    """
    Fill a block up to a multiple of four bytes.

    Args:
        data: The block.
        filler: What it is filled with.

    Returns:
        The block, filled.

    """
    return data + filler * (-len(data) % ALIGNMENT)


@dataclass(slots=True)
class Scribe:
    """
    Writes an object down, everything alike being written once.

    ``document`` is the lists of the format, by name, and ``block`` the
    numbers they refer to.
    """

    model: Model
    block: bytearray = field(init=False, default_factory=bytearray)
    document: dict[str, list[Json]] = field(init=False, default_factory=dict)
    written: dict[object, int] = field(init=False, default_factory=dict)
    extensions: set[str] = field(init=False, default_factory=set)
    channels: list[Json] = field(init=False, default_factory=list)
    samplers: list[Json] = field(init=False, default_factory=list)

    def add(self, name: str, item: Json) -> int:
        """
        Add an item to a list of the document.

        Args:
            name: The list.
            item: The item.

        Returns:
            Its place in the list.

        """
        items = self.document.setdefault(name, [])
        items.append(item)

        return len(items) - 1

    def view(self, data: bytes, **details: object) -> int:
        """
        Write bytes in the block.

        Args:
            data: The bytes.
            details: What the format has to know of them.

        Returns:
            The number of the view on them.

        """
        start = len(self.block)
        self.block += aligned(data)

        return self.add('bufferViews', {
            'buffer': 0, 'byteOffset': start, 'byteLength': len(data),
            **details,
        })

    def numbers(
            self,
            values: Iterable[float],
            kind: str,
            target: int = 0,
            *,
            bounded: bool = False,
    ) -> int:
        """
        Write numbers, or find the same ones already written.

        Args:
            values: The numbers, all in a row.
            kind: The type of a value, a key of ``WIDTHS``.
            target: What a graphics card does with them, if anything.
            bounded: Whether their bounds are told.

        Returns:
            The number of their accessor.

        """
        written = array('f', values)

        if sys.byteorder == 'big':  # pragma: no cover
            data = pack(f'<{ len(written) }f', *written)
        else:
            data = written.tobytes()

        key = (data, kind, target, bounded)

        if key not in self.written:
            width = WIDTHS[kind]
            columns = [written[place::width] for place in range(width)]
            self.written[key] = self.add('accessors', {
                'bufferView': self.view(
                    data, **({'target': target} if target else {}),
                ),
                'componentType': FLOAT,
                'count': len(columns[0]),
                'type': kind,
                **({
                    'min': [min(column) for column in columns],
                    'max': [max(column) for column in columns],
                } if bounded else {}),
            })

        return self.written[key]

    def vectors(
            self,
            vectors: Iterable[Vec3],
            rest: Iterable[Vec3] = (),
            *,
            bounded: bool,
    ) -> int:
        """
        Write points or normals.

        Args:
            vectors: The vectors.
            rest: The ones they are told from, for another form of a
                piece.
            bounded: Whether their bounds are told, as for all points.

        Returns:
            The number of their accessor.

        """
        values = chain.from_iterable(vectors)

        return self.numbers(
            map(sub, values, chain.from_iterable(rest)) if rest else values,
            'VEC3', VERTICES, bounded=bounded,
        )

    def indices(self, indices: tuple[int, ...], points: int) -> int:
        """
        Write the corners of triangles.

        Args:
            indices: The corners.
            points: How many points they are chosen from.

        Returns:
            The number of their accessor.

        """
        key = (indices, points > SHORT_POINTS)

        if key not in self.written:
            letter, kind = (
                ('I', UNSIGNED_INT) if points > SHORT_POINTS
                else ('H', UNSIGNED_SHORT)
            )
            self.written[key] = self.add('accessors', {
                'bufferView': self.view(
                    pack(f'<{ len(indices) }{ letter }', *indices),
                    target=INDICES,
                ),
                'componentType': kind,
                'count': len(indices),
                'type': 'SCALAR',
            })

        return self.written[key]

    def texture(self, name: str, picture: bytes) -> Json:
        """
        Write a texture.

        Args:
            name: What it is.
            picture: The bytes of its PNG file.

        Returns:
            What a material refers to it by.

        """
        return {'index': self.add('textures', {
            'source': self.add('images', {
                'name': name, 'mimeType': 'image/png',
                'bufferView': self.view(picture),
            }),
        })}

    def extend(self, paint: Paint) -> Json:
        """
        Say what the format has no plain word for.

        Args:
            paint: The paint.

        Returns:
            The extensions of its material, by name.

        """
        if not paint.lit:
            return {'KHR_materials_unlit': {}}

        extensions: Json = {}

        if paint.gloss < 1.0:
            extensions['KHR_materials_specular'] = {
                'specularFactor': paint.gloss,
            }

        if paint.through:
            extensions |= {
                'KHR_materials_transmission': {
                    'transmissionFactor': paint.through,
                },
                'KHR_materials_ior': {'ior': GLASS_INDEX},
                'KHR_materials_volume': {
                    'thicknessFactor': self.model.thickness,
                },
            }

        return extensions

    def material(self, paint: Paint) -> int:
        """
        Write a material.

        Args:
            paint: The paint.

        Returns:
            Its number.

        """
        if paint in self.written:
            return self.written[paint]

        surface: Json = {
            'baseColorFactor': [*paint.color, paint.opacity],
            'metallicFactor': paint.metalness,
            'roughnessFactor': paint.roughness,
        }
        material: Json = {'pbrMetallicRoughness': surface}
        extensions = self.extend(paint)
        glow, strength = paint.glow, max(*paint.glow, 1.0)
        textures = self.model.textures if paint.baked else None

        if textures:
            surface['baseColorTexture'] = self.texture('color', textures.color)

            if textures.glow:
                material['emissiveTexture'] = self.texture(
                    'glow', textures.glow,
                )
                glow, strength = (GLOW_PEAK,) * 3, GLOW_PEAK

        if any(glow):
            material['emissiveFactor'] = [
                channel / strength for channel in glow
            ]

            if strength > 1.0:
                extensions['KHR_materials_emissive_strength'] = {
                    'emissiveStrength': strength,
                }

        if paint.opacity < 1.0:
            material['alphaMode'] = 'BLEND'

        if paint.sheer:
            material['doubleSided'] = True

        if extensions:
            material['extensions'] = extensions
            self.extensions.update(extensions)

        self.written[paint] = self.add('materials', material)

        return self.written[paint]

    def mesh(self, solid: Solid, coat: Coat) -> int:
        """
        Write the triangles of a piece, with some of its paints.

        Args:
            solid: The piece.
            coat: The paints.

        Returns:
            The number of the mesh.

        """
        primitives: list[Json] = []

        for form, paint, places in zip(
                solid.forms, coat.paints, coat.places, strict=True,
        ):
            attributes: Json = {
                'POSITION': self.vectors(form.points, bounded=True),
                'NORMAL': self.vectors(form.normals, bounded=False),
            }

            if places:
                attributes['TEXCOORD_0'] = self.numbers(
                    chain.from_iterable(places), 'VEC2', VERTICES,
                )

            primitives.append({
                'attributes': attributes,
                'indices': self.indices(form.indices, len(form.points)),
                'material': self.material(paint),
                **({'targets': [
                    {
                        'POSITION': self.vectors(
                            points, form.points, bounded=True,
                        ),
                        'NORMAL': self.vectors(
                            normals, form.normals, bounded=False,
                        ),
                    }
                    for points, normals in form.bends
                ]} if form.bends else {}),
            })

        return self.add('meshes', {
            'primitives': primitives,
            **({
                'weights': [0.0] * len(solid.forms[0].bends),
            } if solid.bends else {}),
        })

    def animate(
            self,
            node: int,
            path: str,
            times: Iterable[float],
            output: int,
            interpolation: str = 'LINEAR',
    ) -> None:
        """
        Have something of a node change along time.

        Args:
            node: The number of the node.
            path: What changes.
            times: The dates it is told at, in seconds.
            output: The accessor of its values.
            interpolation: What happens between two dates.

        """
        self.samplers.append({
            'input': self.numbers(times, 'SCALAR', bounded=True),
            'output': output, 'interpolation': interpolation,
        })
        self.channels.append({
            'sampler': len(self.samplers) - 1,
            'target': {'node': node, 'path': path},
        })

    def weigh(self, node: int, bends: tuple[Bend, ...], forms: int) -> None:
        """
        Have a node take a form after the other.

        Args:
            node: The number of the node.
            bends: When it takes each one.
            forms: How many there are, besides the first one.

        """
        self.animate(
            node, 'weights', (bend.time for bend in bends),
            self.numbers((
                float(bend.form == form + 1)
                for bend in bends for form in range(forms)
            ), 'SCALAR'),
        )

    def hang(self, solid: Solid) -> int:
        """
        Write a piece, and everything it does.

        Args:
            solid: The piece.

        Returns:
            The number of its node.

        """
        worn = [
            self.add('nodes', {'mesh': self.mesh(solid, coat)})
            for coat in solid.coats
        ]

        for node, coat in zip(worn, solid.coats, strict=True):
            if solid.bends:
                self.weigh(node, solid.bends, len(solid.forms[0].bends))

            if coat.shown:
                # What is not worn is brought down to nothing
                shares = [float(not place % 2) for place in range(
                    len(coat.shown),
                )]
                times = list(coat.shown)

                if times[0] > 0.0:
                    times.insert(0, 0.0)
                    shares.insert(0, 0.0)

                self.document['nodes'][node]['scale'] = [shares[0]] * 3
                self.animate(node, 'scale', times, self.numbers(
                    (share for share in shares for _ in range(3)), 'VEC3',
                ), 'STEP')

        piece = self.add('nodes', {'name': solid.name, 'children': worn})

        if solid.postures:
            self.animate(
                piece, 'rotation', (at for at, _ in solid.postures),
                self.numbers((
                    value for _, (w, x, y, z) in solid.postures
                    for value in (x, y, z, w)
                ), 'VEC4'),
            )

        return piece

    def write(self) -> bytes:
        """
        Write the whole object.

        Returns:
            The bytes of the file.

        """
        model = self.model
        pieces = [self.hang(solid) for solid in model.solids]
        root = self.add('nodes', {
            'name': 'cube', 'children': pieces,
            'scale': [model.scale] * 3,
            'translation': [0.0, model.lift * model.scale, 0.0],
        })

        if self.channels:
            self.add('animations', {
                'name': 'algorithm', 'channels': self.channels,
                'samplers': self.samplers,
            })

        document = json.dumps({
            'asset': {'version': '2.0', 'generator': 'cubing-algs'},
            'scene': 0,
            'scenes': [{'nodes': [root]}],
            **self.document,
            'buffers': [{'byteLength': len(self.block)}],
            **({
                'extensionsUsed': sorted(self.extensions),
            } if self.extensions else {}),
        }, separators=(',', ':')).encode()
        chunks = b''.join(
            pack('<I4s', len(chunk), kind) + chunk
            for kind, chunk in (
                (JSON_CHUNK, aligned(document, b' ')),
                (BINARY_CHUNK, bytes(self.block)),
            )
        )

        return pack('<4sII', MAGIC, VERSION, 12 + len(chunks)) + chunks


def encode_glb(model: Model) -> bytes:
    """
    Write an object as a ``.glb`` file.

    Args:
        model: The object.

    Returns:
        The bytes of the file, the same ones for the same object.

    """
    return Scribe(model).write()

"""
A strict reader of the 3D objects the library writes.

No validator of glTF nor of USD is around when the tests run. What the
two formats demand, as far as the library goes, is held here to every
object that is read: a file opening without an exception is a sound one.
"""
import json
import math
import re
import zipfile
from io import BytesIO
from itertools import batched
from itertools import chain
from itertools import pairwise
from itertools import starmap
from struct import iter_unpack
from struct import unpack_from
from typing import Any

from cubing_algs.display.gl.transforms import Quat

WIDTHS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
LETTERS = {5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}

EXTENSIONS = {
    'KHR_materials_emissive_strength', 'KHR_materials_ior',
    'KHR_materials_specular', 'KHR_materials_transmission',
    'KHR_materials_unlit', 'KHR_materials_volume',
}

JSON_CHUNK = b'JSON'
BINARY_CHUNK = b'BIN\0'

# How far from one the length of a normal and of a rotation may be: the
# numbers of a file are half as long as the ones of the library.
FLAW = 1e-5

PNG = b'\x89PNG\r\n\x1a\n'

type Values = list[tuple[float, ...]]


class ObjectError(ValueError):
    """What a file says goes against its format."""


def hold(told: object, *what: object) -> None:
    """
    Hold a file to what its format demands.

    Args:
        told: Whether it does.
        what: What is wrong otherwise.

    Raises:
        ObjectError: When it does not.

    """
    if not told:
        raise ObjectError(*what)


class Glb:
    """A binary glTF file, everything in it read and checked."""

    def __init__(self, data: bytes) -> None:
        """
        Read a file.

        Args:
            data: Its bytes.

        """
        self.data = data
        magic, version, length = unpack_from('<4sII', data)
        hold(
            (magic, version, length) == (b'glTF', 2, len(data)), 'header',
        )
        size, kind = unpack_from('<I4s', data, 12)
        hold(kind == JSON_CHUNK and size % 4 == 0, 'first chunk')
        self.document: dict[str, Any] = json.loads(data[20:20 + size])
        rest, kind = unpack_from('<I4s', data, 20 + size)
        hold(kind == BINARY_CHUNK and rest % 4 == 0, 'second chunk')
        self.block = data[28 + size:]
        hold(len(self.block) == rest, 'length of the block')
        hold(self.document['buffers'] == [{'byteLength': rest}], 'buffer')
        hold(self.document['asset']['version'] == '2.0', 'version')
        self.accessors = [
            self.read(accessor) for accessor in self.document['accessors']
        ]
        self.nodes: list[dict[str, Any]] = self.document['nodes']
        self.check_materials()
        self.check_nodes()

        for mesh in self.document['meshes']:
            self.check_mesh(mesh)

        self.channels: dict[tuple[int, str], tuple[list[float], Values]] = {}

        for animation in self.document.get('animations', []):
            self.check_animation(animation)

    def view(self, number: int) -> bytes:
        """
        Read a part of the block.

        Returns:
            Its bytes.

        """
        view = self.document['bufferViews'][number]
        start, length = view['byteOffset'], view['byteLength']
        hold(start % 4 == 0 and length > 0, 'alignment', view)
        hold(start + length <= len(self.block), 'out of the block', view)

        return self.block[start:start + length]

    def read(self, accessor: dict[str, Any]) -> Values:
        """
        Read numbers.

        Returns:
            The values.

        """
        letter, size = LETTERS[accessor['componentType']]
        width = WIDTHS[accessor['type']]
        data = self.view(accessor['bufferView'])
        hold(len(data) == accessor['count'] * width * size, 'count', accessor)
        values = list(iter_unpack(f'<{ width }{ letter }', data))
        columns = list(zip(*values, strict=True))

        for name, choose in (('min', min), ('max', max)):
            if name in accessor:
                hold(
                    accessor[name] == [choose(column) for column in columns],
                    'bounds', name,
                )

        return values

    def check_materials(self) -> None:
        """Check the materials, their textures and their extensions."""
        used = set()

        for image in self.document.get('images', []):
            hold(self.view(image['bufferView']).startswith(PNG), 'picture')

        for material in self.document['materials']:
            surface = material['pbrMetallicRoughness']
            shares = [
                *surface['baseColorFactor'], surface['metallicFactor'],
                surface['roughnessFactor'],
                *material.get('emissiveFactor', []),
            ]
            hold(all(0.0 <= share <= 1.0 for share in shares), material)
            used |= material.get('extensions', {}).keys()

            for texture in (
                    surface.get('baseColorTexture'),
                    material.get('emissiveTexture'),
            ):
                if texture is not None:
                    source = self.document['textures'][texture['index']]
                    hold(
                        source['source'] < len(self.document['images']),
                        'texture',
                    )

        hold(used <= EXTENSIONS, 'unknown extension', used)
        hold(
            sorted(used) == self.document.get('extensionsUsed', []),
            'extensions', used,
        )

    def check_nodes(self) -> None:
        """Check that every node hangs from one other, but for the root."""
        root, = self.document['scenes'][self.document['scene']]['nodes']
        children = [
            child for node in self.nodes
            for child in node.get('children', [])
        ]
        hold(
            sorted([root, *children]) == list(range(len(self.nodes))), 'tree',
        )

    def check_mesh(self, mesh: dict[str, Any]) -> None:
        """
        Check the triangles of a mesh.

        Args:
            mesh: The mesh.

        """
        for primitive in mesh['primitives']:
            attributes = primitive['attributes']
            points = self.accessors[attributes['POSITION']]
            hold(
                'min' in self.document['accessors'][attributes['POSITION']],
                'points have bounds',
            )
            hold(
                {len(self.accessors[number]) for number in attributes.values()}
                == {len(points)}, 'as many of everything',
            )
            lengths = list(starmap(
                math.hypot, self.accessors[attributes['NORMAL']],
            ))
            hold(
                min(lengths) > 1.0 - FLAW and max(lengths) < 1.0 + FLAW,
                'normals',
            )
            corners = list(starmap(int, self.accessors[primitive['indices']]))
            hold(
                set(corners) == set(range(len(points)))
                and len(corners) % 3 == 0, 'corners',
            )
            hold(
                primitive['material'] < len(self.document['materials']),
                'material',
            )

            if 'TEXCOORD_0' in attributes:
                shares = list(chain.from_iterable(
                    self.accessors[attributes['TEXCOORD_0']],
                ))
                hold(min(shares) >= 0.0 and max(shares) <= 1.0, 'textures')

            targets = primitive.get('targets', [])
            hold(len(targets) == len(mesh.get('weights', [])), 'weights')

            for target in targets:
                for number in target.values():
                    hold(len(self.accessors[number]) == len(points), 'target')

    def check_animation(self, animation: dict[str, Any]) -> None:
        """
        Check what moves, and keep it by node and by what changes.

        Args:
            animation: The animation.

        """
        for channel in animation['channels']:
            target = (channel['target']['node'], channel['target']['path'])
            sampler = animation['samplers'][channel['sampler']]
            hold(target not in self.channels, 'twice', target)
            hold(
                'min' in self.document['accessors'][sampler['input']],
                'dates have bounds',
            )
            times = [time for time, in self.accessors[sampler['input']]]
            hold(
                all(before < after for before, after in pairwise(times))
                and times[0] >= 0.0, 'dates go up', times,
            )
            values = self.accessors[sampler['output']]
            hold(len(values) % len(times) == 0, 'as many values', target)

            if target[1] == 'rotation':
                hold(
                    all(
                        abs(sum(part ** 2 for part in value) - 1.0) < FLAW
                        for value in values
                    ), 'rotations are of length one',
                )

            self.channels[target] = (times, [
                tuple(part for value in group for part in value)
                for group in batched(values, len(values) // len(times))
            ])

    def turned(self, node: int, time: float) -> Quat:
        """
        Tell how a node is turned, as a viewer works it out.

        Args:
            node: The number of the node.
            time: The time, in seconds.

        Returns:
            The rotation.

        """
        if (node, 'rotation') not in self.channels:
            return Quat.identity()

        times, values = self.channels[node, 'rotation']
        turns = [Quat(w, x, y, z) for x, y, z, w in values]
        after = next(
            (place for place, date in enumerate(times) if date >= time),
            len(times) - 1,
        )
        before = max(after - 1, 0)
        room = times[after] - times[before]
        share = min(max(
            (time - times[before]) / room if room else 1.0, 0.0,
        ), 1.0)

        return turns[before].slerp(turns[after], share)


def open_package(data: bytes) -> dict[str, bytes]:
    """
    Read the files of a USDZ archive, and check where they are.

    Args:
        data: The bytes of the archive.

    Returns:
        The files, by name.

    """
    with zipfile.ZipFile(BytesIO(data)) as archive:
        hold(archive.testzip() is None, 'archive')

        for entry in archive.infolist():
            name, extra = unpack_from('<HH', data, entry.header_offset + 26)
            hold(
                entry.compress_type == zipfile.ZIP_STORED
                and (entry.header_offset + 30 + name + extra) % 64 == 0,
                'alignment', entry,
            )

        return {
            entry.filename: archive.read(entry)
            for entry in archive.infolist()
        }


class Usdz:
    """A USDZ archive, its form checked and its description read."""

    def __init__(self, data: bytes) -> None:
        """
        Read a file.

        Args:
            data: Its bytes.

        """
        self.data = data

        self.files = open_package(data)
        hold(next(iter(self.files)) == 'cube.usda', 'description first')
        self.stage = self.files['cube.usda'].decode()
        hold(self.stage.startswith('#usda 1.0\n'), 'header')

        for opened, closed in ('{}', '()', '[]'):
            hold(
                self.stage.count(opened) == self.stage.count(closed),
                'brackets', opened,
            )

        hold('nan' not in self.stage and 'inf' not in self.stage.replace(
            'info:', '',
        ), 'numbers')
        # Every place something refers to is there, by its last name
        named = set(re.findall(r'def \w+ "(\w+)"', self.stage))

        for place in re.findall(r'<([^>]+)>', self.stage):
            path = place.split('.')[0].split('/')[1:]
            hold(set(path) <= named, 'no such place', place)

        for asset in re.findall(r'@([^@]+)@', self.stage):
            hold(self.files[asset].startswith(PNG), 'picture', asset)

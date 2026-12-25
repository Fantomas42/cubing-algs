"""
The seal of a text: a cube of its own, always the same one.

A text is hashed, and what comes out picks a scramble, a material, a
scenery, a shape, colors and an angle. Two texts are told apart at a
glance, and the same one gives the same cube on every machine.

What is picked from is written in ``TABLES``, by version, and never read
from the registries of the options: a material added to the library would
otherwise change every seal ever drawn. **A version is never modified**:
other choices make a new one.
"""
import hashlib
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from typing import TYPE_CHECKING
from typing import NamedTuple
from typing import Unpack
from typing import cast

from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import PageOptions
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import PlayOptions
from cubing_algs.display.options import StillModelOptions
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import option_names
from cubing_algs.parsing import parse_moves

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.algorithm import Algorithm
    from cubing_algs.display.gl.web import WebPage
    from cubing_algs.vcube import VCube


class Setting(NamedTuple):
    """
    A material or a drawing, and where it is at its best.

    What washes the colors out or hides them is in none of them: the seals
    are told apart by their colors first.
    """

    material: str
    drawing: str
    sceneries: tuple[str, ...]
    palettes: tuple[str, ...]


class Tables(NamedTuple):
    """
    Everything a version picks from.

    A value written twice is picked twice as often.
    """

    length: int
    faces: str
    turns: tuple[str, ...]
    settings: tuple[Setting, ...]
    shapes: tuple[str, ...]
    rotations: tuple[str, ...]


# The colors standing any light, and the ones what shines does not wash out.
COLORS_1 = (
    'studio', 'vibrant', 'sunset', 'ocean', 'synthwave', 'retro',
    'dracula', 'cyberpunk', 'forest', 'halloween', 'pastel', 'fire',
)
BRIGHT_1 = (
    'studio', 'synthwave', 'cyberpunk', 'forest', 'halloween', 'fire',
)

TABLES: dict[int, Tables] = {
    1: Tables(
        length=14,
        faces='URFDLB',
        turns=('', "'", '2'),
        settings=(
            Setting(
                'stickerless', 'photo',
                ('day', 'rose', 'water', 'night'), COLORS_1,
            ),
            Setting(
                'stickers', 'photo', ('day', 'rose', 'red', 'water'), COLORS_1,
            ),
            Setting(
                'frosted', 'photo', ('day', 'rose', 'water', 'red'), COLORS_1,
            ),
            Setting(
                'clay', 'photo', ('day', 'rose', 'water', 'red'), COLORS_1,
            ),
            Setting(
                'marble', 'photo', ('day', 'rose', 'water'), COLORS_1,
            ),
            Setting(
                'glass', 'photo', ('day', 'night', 'rose'), BRIGHT_1,
            ),
            Setting(
                'neon', 'photo', ('night', 'red'), BRIGHT_1,
            ),
            Setting(
                'lava', 'photo', ('night', 'day'), BRIGHT_1,
            ),
            Setting(
                'galaxy', 'photo', ('night', 'red'), BRIGHT_1,
            ),
            Setting(
                'stickerless', 'comic',
                ('day', 'rose', 'water', 'red'), COLORS_1,
            ),
            Setting(
                'stickerless', 'pixel',
                ('day', 'rose', 'water', 'night'), COLORS_1,
            ),
        ),
        shapes=('cube', 'cube', 'cube', 'pillow', 'twisted', 'balls'),
        rotations=('y45x-34', 'y32x-30', 'y58x-30', 'y45x-24'),
    ),
}

LATEST = max(TABLES)


class Draw:
    """
    Picks drawn from a text, one after the other.

    The hash is read as one large number, each pick taking what it needs
    of it: 256 bits are many times what a seal spends.
    """

    def __init__(self, text: str) -> None:
        """
        Hash a text.

        Args:
            text: The text, whose accents may be written either way.

        """
        self.left = int.from_bytes(hashlib.sha256(
            unicodedata.normalize('NFC', text).encode(),
        ).digest())

    def pick[Value](self, values: Sequence[Value]) -> Value:
        """
        Pick one of a few values.

        Args:
            values: The values.

        Returns:
            One of them, the same one for the same text.

        """
        self.left, number = divmod(self.left, len(values))

        return values[number]


@dataclass(frozen=True, slots=True)
class Identicon:
    """
    The cube standing for a text.

    ``algorithm`` scrambles a solved cube into it and ``options`` are the
    ones it is drawn with. ``render()``, ``animate()``, ``view()``,
    ``show_3d()``, ``play_3d()``, ``to_model()`` and ``to_html()`` take the
    options a cube takes, and one given there wins over its own.
    """

    algorithm: 'Algorithm'
    options: PictureOptions = field(default_factory=PictureOptions)

    def cube(self) -> 'VCube':
        """
        Scramble the cube of the text.

        Returns:
            The cube.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.vcube import VCube

        cube = VCube()
        cube.rotate(self.algorithm)

        return cube

    def render(self, **options: Unpack[PictureOptions]) -> bytes:
        """
        Draw the seal.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.render()``, described in
                ``cubing_algs.display.options.PictureOptions``.

        Returns:
            The bytes of a PNG image.

        """
        asked: PictureOptions = {**self.options, **options}

        return self.cube().render(**asked)

    def animate(
            self,
            path: str | Path,
            **options: Unpack[AnimationOptions],
    ) -> list[Path]:
        """
        Write the seal being made, from a solved cube.

        Requires the ``opengl`` extra.

        Args:
            path: Where the animation is written, its extension saying
                what it is, as for ``VCube.animate()``.
            options: The options of ``VCube.animate()``, described in
                ``cubing_algs.display.options.AnimationOptions``.

        Returns:
            The paths written to: the animation alone, or one per frame.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.vcube import VCube

        asked: AnimationOptions = {**self.options, **options}

        return VCube().animate(self.algorithm, path, **asked)

    def show_3d(self, **options: Unpack[PictureOptions]) -> None:
        """
        Print the seal in the terminal.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.show_3d()``, described in
                ``cubing_algs.display.options.PictureOptions``.

        """
        asked: PictureOptions = {**self.options, **options}

        self.cube().show_3d(**asked)

    def play_3d(self, **options: Unpack[PlayOptions]) -> None:
        """
        Play the seal being made in the terminal, from a solved cube.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.play_3d()``, described in
                ``cubing_algs.display.options.PlayOptions``.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.vcube import VCube

        asked: PlayOptions = {**self.options, **options}

        VCube().play_3d(self.algorithm, **asked)

    def to_model(
            self,
            path: str | Path,
            **options: Unpack[StillModelOptions],
    ) -> Path:
        """
        Write the seal as a 3D object.

        Its scenery, its drawing and its angle belong to a picture, and
        are left out: seals differing by nothing else are the same object.

        Args:
            path: Where the object is written, ``.glb`` or ``.usdz``.
            options: The options of ``VCube.to_model()`` for a cube which
                does not move, described in
                ``cubing_algs.display.options.StillModelOptions``.

        Returns:
            The path written to.

        """
        kept = {
            name: value for name, value in self.options.items()
            if name in option_names(StillModelOptions)
        }
        asked = cast('StillModelOptions', {**kept, **options})

        return self.cube().to_model(path, **asked)

    def to_html(
            self,
            path: str | Path | None = None,
            **options: Unpack[PageOptions],
    ) -> 'WebPage':
        """
        Put the seal being made, from a solved cube, in a web page.

        Args:
            path: Where the page is written, nowhere when left out.
            options: The options of ``VCube.to_html()``, described in
                ``cubing_algs.display.options.PageOptions``.

        Returns:
            The page, which a notebook shows when it is the value of a cell.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.vcube import VCube

        asked: PageOptions = {**self.options, **options}

        return VCube().to_html(path, self.algorithm, **asked)

    def view(self, **options: Unpack[WindowOptions]) -> None:
        """
        Open a window on the seal.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``VCube.view()``, described in
                ``cubing_algs.display.options.WindowOptions``.

        """
        asked: WindowOptions = {**self.options, **options}

        self.cube().view(**asked)


def identicon(text: str, version: int = LATEST) -> Identicon:
    """
    Make the seal of a text.

    Args:
        text: The text: a name, a session, the hash of a commit.
        version: Which tables it is picked from. Name it wherever a seal
            is to stay the same through the versions of the library.

    Returns:
        The seal, the same one on every machine.

    Raises:
        ValueError: When there is no such version.

    """
    if version not in TABLES:
        known = ', '.join(map(str, TABLES))
        msg = f'Unknown version of identicon: { version }, known: { known }'
        raise ValueError(msg)

    tables = TABLES[version]
    draw = Draw(text)
    moves: list[str] = []
    face = ''

    for _ in range(tables.length):
        # Never twice the same one in a row, which would make one move
        face = draw.pick([
            other for other in tables.faces if other != face
        ])
        moves.append(face + draw.pick(tables.turns))

    setting = draw.pick(tables.settings)

    return Identicon(parse_moves(' '.join(moves)), {
        'material': setting.material,
        'drawing': setting.drawing,
        'scenery': draw.pick(setting.sceneries),
        'palette': draw.pick(setting.palettes),
        'shape': draw.pick(tables.shapes),
        'rotation': draw.pick(tables.rotations),
    })

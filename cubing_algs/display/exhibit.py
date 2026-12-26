"""
What there is to see in 3D, and the code that makes each picture.

A rendering nobody finds is a rendering lost. The showroom, the page it
writes and the guide all show the same things: every value of every
option which names its values, read from the registries, and a few
combinations picked by eye. Each comes with the Python and the command
line that make it again.

Pure Python, no external dependency, and nothing of the GPU backend.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace

from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.display.options import OPTIONS
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import option_names
from cubing_algs.patterns import PATTERNS

COMMAND = 'python -m cubing_algs'

# The files the code of an exhibit writes.
IMAGE = 'cube.png'
ANIMATION = 'cube.webp'

# The longest line of the code of an exhibit.
LINE = 79

SEXY = "R U R' U'"
T_PERM = "R U R' U' R' F R2 U' R' U' R U R' F'"


def axes() -> dict[str, tuple[str, ...]]:
    """
    List what a window lets one choose, and among which values.

    Returns:
        The names of the values of every option having a registry, the
        default one first, by option.

    """
    return {
        name: tuple(OPTIONS[name].values)
        for name in option_names(WindowOptions)
        if OPTIONS[name].values
    }


def is_motion(name: str) -> bool:
    """
    Tell whether an option is about how the cube moves.

    Args:
        name: The name of the option.

    Returns:
        True when it changes nothing to a still picture, which refuses it.

    """
    return name not in option_names(PictureOptions)


def flag(name: str) -> str:
    """
    Write an option the way a command line does.

    Args:
        name: The name of the option.

    Returns:
        Its flag.

    """
    return f'--{ name.replace("_", "-") }'


def argument(value: str | float) -> str:
    """
    Write a value the way a command line takes it.

    Args:
        value: The value of an option, an algorithm being one.

    Returns:
        The value, quoted when it holds spaces.

    """
    return f'"{ value }"' if ' ' in str(value) else str(value)


@dataclass(frozen=True, slots=True)
class Exhibit:
    """
    A cube in 3D, and the code making its picture.

    ``moves`` are what was played on the cube, of ``size`` layers. They are
    played in the picture itself, an animation, once ``played`` or once one
    of the ``options`` is about motion. ``title`` says what it is, the
    values of its options by default.
    """

    moves: str = SEXY
    options: Mapping[str, str | float] = field(
        default_factory=dict[str, str | float],
    )
    size: int = DEFAULT_CUBE_SIZE
    played: bool = False
    title: str = ''

    @property
    def moving(self) -> bool:
        """
        Tell whether its picture is an animation.

        Returns:
            True when the moves are seen being played.

        """
        return self.played or any(map(is_motion, self.options))

    @property
    def label(self) -> str:
        """
        Name what is shown.

        Returns:
            The title, or the options and their values.

        """
        return self.title or ', '.join(
            f'{ name } { value }' for name, value in self.options.items()
        ) or 'the default look'

    @property
    def python(self) -> str:
        """
        Write the Python making the picture.

        Returns:
            A few lines, their imports included, which write a file.

        """
        size = '' if self.size == DEFAULT_CUBE_SIZE else f'size={ self.size }'
        options = [f'{ name }={ value !r}' for name, value in (
            self.options.items()
        )]

        if self.moving:
            return '\n'.join([
                'from cubing_algs import VCube',
                '',
                python_call(
                    f'VCube({ size }).animate',
                    [f'"{ self.moves }"', repr(ANIMATION), *options],
                ),
            ])

        return '\n'.join([
            'from pathlib import Path',
            '',
            'from cubing_algs import VCube',
            '',
            f'cube = VCube({ size })',
            *([f'cube.rotate("{ self.moves }")'] if self.moves else []),
            python_call('image = cube.render', options),
            f'Path({ IMAGE !r}).write_bytes(image)',
        ])

    @property
    def command(self) -> str:
        """
        Write the command line making the picture.

        Returns:
            One line, which writes the same file.

        """
        verb, target = (
            ('animate', f'--out { ANIMATION }') if self.moving
            else ('apply', f'--render { IMAGE }')
        )

        return ' '.join([
            COMMAND, verb, f'"{ self.moves }"',
            *(
                [] if self.size == DEFAULT_CUBE_SIZE
                else [f'--size { self.size }']
            ),
            target,
            *(f'{ flag(name) } { argument(value) }' for name, value in (
                self.options.items()
            )),
        ])


def python_call(called: str, arguments: list[str]) -> str:
    """
    Write a call, on as many lines as it takes.

    Args:
        called: What is called, with what is before it on the line.
        arguments: The arguments, already written.

    Returns:
        The call, on a single line when it holds there.

    """
    line = f'{ called }({ ", ".join(arguments) })'

    if len(line) <= LINE:
        return line

    return '\n'.join([
        f'{ called }(', *(f'    { argument },' for argument in arguments), ')',
    ])


# What a value is best seen with, by option: a plain cube otherwise.
SETTINGS: dict[str, Exhibit] = {
    'overlay': Exhibit(T_PERM),
    'quality': Exhibit(options={'material': 'glass', 'scenery': 'day'}),
}


def exhibits_of(name: str) -> tuple[Exhibit, ...]:
    """
    Show every value of an option.

    Args:
        name: The name of the option, a key of ``axes()``.

    Returns:
        An exhibit for each value, the default one first.

    """
    setting = SETTINGS.get(name, Exhibit())

    return tuple(
        replace(setting, options={**setting.options, name: value}, title=value)
        for value in axes()[name]
    )


def chosen(values: Mapping[str, str]) -> dict[str, str]:
    """
    Keep what is not drawn by default.

    Args:
        values: The value of some options, by name.

    Returns:
        The ones that change something.

    """
    known = axes()

    return {
        name: value for name, value in values.items()
        if value != known[name][0]
    }


# Combinations picked by eye, for what one option does to another. Their
# order is the one they are shown in.
SELECTION: tuple[Exhibit, ...] = (
    Exhibit(
        options={'material': 'lava', 'shape': 'pillow', 'scenery': 'night'},
        title='Embers',
    ),
    Exhibit(
        '', {
            'material': 'glass', 'shape': 'balls', 'scenery': 'day',
            'quality': 'poster',
        },
        title='Glass beads',
    ),
    Exhibit(
        PATTERNS['CubeInTheCube'],
        {'material': 'metal', 'shape': 'pillow', 'scenery': 'water'},
        title='Cast metal',
    ),
    Exhibit(
        T_PERM,
        {'drawing': 'comic', 'shape': 'twisted', 'scenery': 'day'},
        title='Ink',
    ),
    Exhibit(
        '', {'material': 'neon', 'shape': 'apart', 'scenery': 'night'},
        title='Neon signs',
    ),
    Exhibit(
        PATTERNS['CubeInACubeInACube'],
        {'material': 'marble', 'shape': 'twisted', 'scenery': 'rose'},
        title='Soft stone',
    ),
    Exhibit(
        options={'material': 'glass', 'scenery': 'night', 'trails': T_PERM},
        title='T perm, drawn with light',
    ),
    Exhibit(
        options={
            'drawing': 'blueprint', 'material': 'glass', 'shape': 'apart',
            'scenery': 'day',
        },
        title='Exploded view',
    ),
    Exhibit(
        PATTERNS['EasyCheckerboard'],
        {'material': 'hologram', 'scenery': 'night'},
        title='Ghost of a checkerboard',
    ),
    Exhibit(
        PATTERNS['Python'],
        {'shape': 'balls', 'scenery': 'rose', 'quality': 'poster'},
        title='Sweets',
    ),
    Exhibit(
        PATTERNS['Python'], {'drawing': 'pixel', 'scenery': 'water'},
        title='Sprite',
    ),
    Exhibit(
        PATTERNS['CubeInTheCube'],
        {'drawing': 'riso', 'material': 'frosted', 'scenery': 'day'},
        title='Three inks',
    ),
    Exhibit(
        PATTERNS['CubeInTheCube'],
        {'material': 'stickers', 'scenery': 'training'},
        title='Training mode',
    ),
    Exhibit(
        PATTERNS['EasyCheckerboard'],
        {'material': 'neon', 'scenery': 'training-dark'},
        title='After hours',
    ),
    Exhibit(options={'shape': 'apart', 'scenery': 'space'}, title='Adrift'),
    Exhibit(
        options={
            'material': 'marble', 'scenery': 'day', 'feel': 'magnetic',
            'camera': 'director', 'shutter': 0.5,
        },
        title='A film of it',
    ),
)

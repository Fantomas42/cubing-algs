"""Color palette management and conversion utilities for cube visualization."""
import re
from typing import NotRequired
from typing import Required
from typing import TypedDict

from cubing_algs.annotations import RegexPattern
from cubing_algs.constants import FACE_ORDER
from cubing_algs.exceptions import PaletteAlreadyExistsError

LOADED_PALETTES: dict[str, dict[str, str]] = {}

# A 24-bit color in an ANSI sequence. Foregrounds are matched too, for
# their channels not to be read as the start of a background.
ANSI_COLOR_PATTERN: RegexPattern = re.compile(
    r'\b([34]8);2;(\d+);(\d+);(\d+)',
)

# A 24-bit or numbered color in an ANSI sequence, matched with all its
# parameters, for a channel of 48 not to be read as a background.
ANSI_DOMAIN_PATTERN: RegexPattern = re.compile(
    r'\b[34]8;(2;\d+;\d+;\d+|5;\d+)',
)


class FaceColorConfig(TypedDict):
    """
    Per-face color configuration.

    A face background is always required; the font colors used in the
    normal, masked, and adjacent display states are optional and fall
    back to palette-level defaults.
    """

    background: str
    font: NotRequired[str]
    font_masked: NotRequired[str]
    font_adjacent: NotRequired[str]


class PaletteConfig(TypedDict, total=False):
    """
    Configuration structure for cube face color palettes.

    Defines the complete color scheme for a cube display, including face colors,
    font settings, and various background states used in different contexts.
    """

    faces: Required[tuple[str | FaceColorConfig, ...]]
    font: str
    cube_color: str
    masked_background: str
    adjacent_background: str
    oriented_background: str
    hidden_ansi: str
    hidden_adjacent_ansi: str
    arrow: str


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """
    Convert hexadecimal color string to RGB tuple.

    Args:
        hex_color: Hexadecimal color string (e.g., '#FF0000' or 'F00').

    Returns:
        Tuple of (red, green, blue) values (0-255).

    Raises:
        ValueError: If hex color format is invalid.

    """
    hex_color = hex_color.lstrip('#')

    if len(hex_color) == 3:
        hex_color = ''.join(c * 2 for c in hex_color)

    if len(hex_color) != 6:
        msg = f'Invalid hex color format: { hex_color }'
        raise ValueError(msg)

    try:
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
    except ValueError as e:
        msg = f'Invalid hex color format: { hex_color }'
        raise ValueError(msg) from e

    return (r, g, b)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    """
    Convert an RGB tuple back to a hexadecimal color string.

    The inverse of :func:`hex_to_rgb`, so that a color computed from a
    palette entry comes back written the way the palette writes it.

    Args:
        rgb: Tuple of (red, green, blue) values (0-255).

    Returns:
        Hexadecimal color string, lowercase (e.g., '#ff0000').

    """
    red, green, blue = rgb

    return f'#{ red:02x}{ green:02x}{ blue:02x}'


def hex_to_rgba(hex_color: str) -> tuple[int, int, int, float]:
    """
    Convert hex color to RGBA tuple.

    Accepts ``#rrggbb`` or ``#rrggbbaa`` format.

    Returns:
        Tuple of (red, green, blue, opacity) where RGB
        values are 0-255 and opacity is 0.0-1.0.

    """
    h = hex_color.lstrip('#')

    alpha = (
        int(h[6:8], 16) / 255.0
        if len(h) == 8
        else 1.0
    )

    r, g, b = hex_to_rgb(
        h[:6]
        if len(h) == 8
        else hex_color,
    )

    return (r, g, b, alpha)


def hex_to_ansi(domain: str, hex_color: str) -> str:
    """
    Convert hexadecimal color value to ANSI escape code.

    Args:
        domain: ANSI domain code ('38' for foreground, '48' for background).
        hex_color: Hexadecimal color string.

    Returns:
        ANSI escape sequence for the color.

    """
    r, g, b = hex_to_rgb(hex_color)
    return f'\x1b[{ domain };2;{ r };{ g };{ b }m'


def background_hex_to_ansi(hex_color: str) -> str:
    """
    Convert hexadecimal color value to ANSI background color code.

    Args:
        hex_color: Hexadecimal color string.

    Returns:
        ANSI background color escape sequence.

    """
    return hex_to_ansi('48', hex_color)


def foreground_hex_to_ansi(hex_color: str) -> str:
    """
    Convert hexadecimal color value to ANSI foreground color code.

    Args:
        hex_color: Hexadecimal color string.

    Returns:
        ANSI foreground color escape sequence.

    """
    return hex_to_ansi('38', hex_color)


def build_ansi_color(background_hex: str, foreground_hex: str) -> str:
    """
    Build a complete ANSI escape sequence with background and foreground.

    Args:
        background_hex: Hexadecimal background color.
        foreground_hex: Hexadecimal foreground color.

    Returns:
        Combined ANSI escape sequence for both colors.

    """
    return (
        background_hex_to_ansi(background_hex)
        + foreground_hex_to_ansi(foreground_hex)
    )


def ansi_background_to_hex(sequence: str) -> str:
    """
    Read the background color that an ANSI sequence sets.

    Only a 24-bit color is read, the one form ``build_ansi_color()``
    writes: what a numbered color looks like is up to the terminal.

    Args:
        sequence: ANSI escape sequence, in one part or several.

    Returns:
        Hexadecimal color string, or an empty string when the sequence
        sets no 24-bit background.

    """
    color = ''

    for domain, red, green, blue in ANSI_COLOR_PATTERN.findall(sequence):
        if domain == '48':
            color = rgb_to_hex((int(red), int(green), int(blue)))

    return color


def ansi_background_to_foreground(sequence: str) -> str:
    """
    Turn the background color that an ANSI sequence sets into a foreground.

    Only the first escape code is kept, the one that sets the background
    in what ``build_ansi_color()`` writes.

    Args:
        sequence: ANSI escape sequence, in one part or several.

    Returns:
        ANSI foreground color escape sequence.

    """
    escape_code = sequence.split('\x1b')[1]

    return '\x1b' + ANSI_DOMAIN_PATTERN.sub(r'38;\1', escape_code)


PALETTES: dict[str, PaletteConfig] = {
    'default': {
        'faces': (
            '#F5F5F5',
            '#FF0000',
            '#00D700',
            '#FFFF00',
            {
                'background': '#FF8700',
                'font_masked': '#FFAA00',
            },
            {
                'background': '#0000FF',
                'font': '#FFFFFF',
                'font_masked': '#007FFF',
                'font_adjacent': '#007FFF',
            },
        ),
    },
    'studio': {
        'faces': (
            '#F4F5F4',
            '#D8101F',
            '#00A651',
            '#FFD400',
            '#FF6A00',
            {
                'background': '#0B4FD0',
                'font': '#FFFFFF',
                'font_masked': '#5C93FF',
                'font_adjacent': '#5C93FF',
            },
        ),
        'cube_color': '#1D1D1D',
    },
    'rgb': {
        'faces': (
            '#FFFFFF',
            '#FF0000',
            '#00FF00',
            '#FFFF00',
            '#FF7F00',
            '#0000FF',
        ),
        'font': '#000000',
        'masked_background': '#000000',
        'adjacent_background': '#7F7F7F',
        'hidden_ansi': build_ansi_color('#000', '#fff'),
        'hidden_adjacent_ansi': build_ansi_color('#7F7F7F', '#fff'),
        'cube_color': '#000000',
    },
    'vibrant': {
        'faces': (
            '#FFFFFF',
            '#FF4136',
            '#2ED573',
            '#FFEAA7',
            '#FF9F43',
            '#74B9FF',
        ),
    },
    'neon': {
        'faces': (
            '#FFFFFF',
            '#FF1493',
            '#00FF7F',
            '#FFFF00',
            '#FF8C00',
            '#00BFFF',
        ),
    },
    'metal': {
        'faces': (
            '#DCDCDC',
            '#B4643C',
            '#788C50',
            '#C8A032',
            '#C87850',
            '#64A0C8',
        ),
        'adjacent_background': '#3F3F3F',
        'cube_color': '#303030',
    },
    'pastel': {
        'faces': (
            '#FFFFFF',
            '#FFB6C1',
            '#98FB98',
            '#FFF192',
            '#FFDAB9',
            '#ADD8E6',
        ),
        'adjacent_background': '#666694',
        'cube_color': '#303030',
    },
    'retro': {
        'faces': (
            '#FFF8DC',
            '#CC6666',
            '#90EE90',
            '#FFFF9A',
            '#FFA500',
            '#87CEFA',
        ),
        'adjacent_background': '#5555A4',
        'cube_color': '#302010',
    },
    'minecraft': {
        'faces': (
            {
                'background': '#717171',
                'font_masked': '#C8C8C8',
            },
            '#E51A02',
            '#8FCA5C',
            {
                'background': '#FAE544',
                'font': '#3C3C3C',
            },
            {
                'background': '#854F2B',
                'font_masked': '#D59F7B',
            },
            '#81ACFF',
        ),
        'font': '#FFFFFF',
        'masked_background': '#575757',
        'adjacent_background': '#000016',
        'hidden_ansi': build_ansi_color('#363636', '#DDDDDD'),
        'hidden_adjacent_ansi': build_ansi_color('#000016', '#DDDDDD'),
        'cube_color': '#000000',
    },
    'colorblind': {
        'faces': (
            '#FFFFFF',
            '#FF2120',
            '#21FF90',
            {
                'background': '#000',
                'font': '#FFF',
                'font_masked': '#C8C8C8',
            },
            '#FFA1FF',
            {
                'background': '#1A1BFF',
                'font': '#FFF',
            },
        ),
        'font': '#000',
        'masked_background': '#202020',
        'adjacent_background': '#4B0092',
        'hidden_ansi': build_ansi_color('#5D3A9B', '#FFFFFF'),
        'hidden_adjacent_ansi': build_ansi_color('#4B0092', '#FFFFFF'),
    },
    # Known palettes
    'dracula': {
        'faces': (
            '#F8F8F2',
            '#FF5555',
            '#50FA7B',
            '#F1FA8C',
            '#FFB86C',
            '#8BE9FD',
        ),
        'font': '#282A36',
        'masked_background': '#44475A',
        'adjacent_background': '#6272A4',
        'hidden_ansi': build_ansi_color('#282A36', '#F8F8F2'),
        'hidden_adjacent_ansi': build_ansi_color('#6272A4', '#F8F8F2'),
    },
    'alucard': {
        'faces': (
            {
                'background': '#FFFBEB',
                'font': '#1F1F1F',
            },
            '#CB3A2A',
            '#14710A',
            '#846E15',
            '#A34D14',
            '#036A96',
        ),
        'font': '#FFFBEB',
        'masked_background': '#1F1F1F',
        'adjacent_background': '#CFCFDE',
        'hidden_ansi': build_ansi_color('#6C664B', '#FFFBEB'),
        'hidden_adjacent_ansi': build_ansi_color('#CFCFDE', '#FFFBEB'),
    },
    'solarized-dark': {
        'faces': (
            {
                'background': '#073642',
                'font_masked': '#FDF6E3',
                'font_adjacent': '#FDF6E3',
            },
            '#DC322F',
            '#859900',
            '#B58900',
            '#CB4B16',
            '#268BD2',
        ),
        'font': '#FDF6E3',
        'masked_background': '#002B36',
        'adjacent_background': '#073642',
        'hidden_ansi': build_ansi_color('#002B36', '#839496'),
        'hidden_adjacent_ansi': build_ansi_color('#073642', '#839496'),
    },
    'solarized-light': {
        'faces': (
            {
                'background': '#EEE8D5',
                'font_masked': '#002B36',
                'font_adjacent': '#FDF6E3',
            },
            '#DC322F',
            '#859900',
            '#B58900',
            '#CB4B16',
            '#268BD2',
        ),
        'font': '#002B36',
        'masked_background': '#EEE8D5',
        'adjacent_background': '#FDF6E3',
        'hidden_ansi': build_ansi_color('#FDF6E3', '#657B83'),
        'hidden_adjacent_ansi': build_ansi_color('#FDF6E3', '#657B83'),
    },
    # Env
    'halloween': {
        'faces': (
            '#F8F8FF',
            '#FF4500',
            '#32CD32',
            '#FFD700',
            '#FF8C00',
            {
                'background': '#483D8B',
                'font': '#DCDCDC',
                'font_masked': '#8479C7',
                'font_adjacent': '#8479C7',
            },
        ),
        'font': '#191919',
        'masked_background': '#282828',
        'hidden_ansi': build_ansi_color('#191919', '#FFA500'),
        'cube_color': '#000000',
    },
    'galaxy': {
        'faces': (
            {
                'background': '#191970',
                'font_masked': '#4141FF',
                'font_adjacent': '#6666FF',
            },
            '#FF1493',
            '#8A2BE2',
            {
                'background': '#FFD700',
                'font': '#4B4B4B',
            },
            '#FF69B4',
            {
                'background': '#483D8B',
                'font_masked': '#706FD1',
                'font_adjacent': '#AAAAFF',
            },
        ),
        'font': '#FFFFFF',
        'masked_background': '#282846',
        'hidden_ansi': build_ansi_color('#141428', '#FFE1AA'),
        'cube_color': '#200050',
    },
    # Dark / Goth
    'vampire': {
        'faces': (
            '#141414',
            '#181818',
            '#222222',
            '#262626',
            '#303030',
            '#343434',
        ),
        'font': '#DB0000',
        'masked_background': '#AE3030',
        'adjacent_background': '#AE6060',
        'hidden_ansi': build_ansi_color('#000000', '#AE0000'),
        'hidden_adjacent_ansi': build_ansi_color('#AE6060', '#AE0000'),
        'cube_color': '#AA0000',
    },
    'ghoul': {
        'faces': (
            '#141414',
            '#181818',
            '#222222',
            '#262626',
            '#303030',
            '#343434',
        ),
        'font': '#26C4EC',
        'masked_background': '#297E97',
        'adjacent_background': '#8BD8F3',
        'hidden_ansi': build_ansi_color('#000000', '#26C4EC'),
        'hidden_adjacent_ansi': build_ansi_color('#8BD8F3', '#26C4EC'),
        'cube_color': '#0000AA',
    },
    'goblin': {
        'faces': (
            '#141414',
            '#181818',
            '#222222',
            '#262626',
            '#303030',
            '#343434',
        ),
        'font': '#00F253',
        'masked_background': '#5CA165',
        'adjacent_background': '#2AE464',
        'hidden_ansi': build_ansi_color('#000000', '#00F253'),
        'hidden_adjacent_ansi': build_ansi_color('#2AE464', '#00F253'),
        'cube_color': '#00AA00',
    },
    'void': {
        'faces': (
            '#000000',
            '#000000',
            '#000000',
            '#000000',
            '#000000',
            '#000000',
        ),
        'font': '#C200C2',
        'masked_background': '#620062',
        'adjacent_background': '#008282',
        'hidden_ansi': build_ansi_color('#000000', '#00C2C2'),
        'hidden_adjacent_ansi': build_ansi_color('#008282', '#00C2C2'),
        'cube_color': '#030303',
    },
    # Futuristic
    'cyberpunk': {
        'faces': (
            {
                'background': '#0F0F0F',
                'font_masked': '#00FFFF',
                'font_adjacent': '#00FFFF',
            },
            '#FF10F0',
            {
                'background': '#00FF96',
                'font': '#FF10F0',
            },
            {
                'background': '#FFEA00',
                'font': '#FF10F0',
            },
            '#FF4500',
            '#00BFFF',
        ),
        'font': '#00FFFF',
        'masked_background': '#2D2D2D',
        'hidden_ansi': build_ansi_color('#711C91', '#00FFFF'),
        'cube_color': '#000000',
    },
    'synthwave': {
        'faces': (
            {
                'background': '#141428',
                'font_masked': '#FFFFFF',
            },
            '#FF1493',
            '#FF69B4',
            {
                'background': '#FFD700',
                'font': '#000',
            },
            '#FF4500',
            '#8A2BE2',
        ),
        'font': '#FFFFFF',
        'masked_background': '#3C3C64',
        'hidden_ansi': build_ansi_color('#282850', '#FF1493'),
        'cube_color': '#000000',
    },
    'matrix': {
        'faces': (
            {
                'background': '#141414',
                'font': '#00FF00',
                'font_masked': '#009600',
                'font_adjacent': '#B8FFB8',
            },
            {
                'background': '#141414',
                'font': '#64FF64',
                'font_masked': '#009600',
                'font_adjacent': '#B8FFB8',
            },
            {
                'background': '#141414',
                'font': '#C8FFC8',
                'font_masked': '#009600',
                'font_adjacent': '#B8FFB8',
            },
            {
                'background': '#64FF64',
                'font_masked': '#009600',
                'font_adjacent': '#B8FFB8',
            },
            {
                'background': '#96FF96',
                'font_masked': '#009600',
                'font_adjacent': '#B8FFB8',
            },
            {
                'background': '#B8FFB8',
                'font_masked': '#009600',
                'font_adjacent': '#B8FFB8',
            },
        ),
        'font': '#000000',
        'masked_background': '#141414',
        'adjacent_background': '#003200',
        'hidden_ansi': build_ansi_color('#003400', '#00FF00'),
        'hidden_adjacent_ansi': build_ansi_color('#003200', '#00FF00'),
        'cube_color': '#000A00',
    },
    # Nature
    'sunset': {
        'faces': (
            '#FFFFFF',
            '#FF5E4D',
            '#BACB4D',
            '#FFCE54',
            '#FF7675',
            '#6C63FF',
        ),
    },
    'ocean': {
        'faces': (
            '#F0F8FF',
            '#FF6384',
            '#4BC0C0',
            '#FFCD56',
            '#72A2EB',
            '#1E90FF',
        ),
    },
    'forest': {
        'faces': (
            '#F5F5DC',
            '#DC143C',
            '#228B22',
            '#FFD700',
            {
                'background': '#8B4513',
                'font': '#C8C8C8',
                'font_masked': '#B36D45',
                'font_adjacent': '#B36D45',
            },
            {
                'background': '#191970',
                'font': '#C8C8C8',
                'font_masked': '#9B9BFF',
                'font_adjacent': '#6969FF',
            },
        ),
        'adjacent_background': '#003200',
        'cube_color': '#3D2412',
    },
    'fire': {
        'faces': (
            '#FFFAF0',
            '#DC143C',
            '#FF4500',
            '#FFD700',
            '#FF8C00',
            '#8B0000',
        ),
        'adjacent_background': '#320000',
    },
    'ice': {
        'faces': (
            '#F0F8FF',
            '#B0C4DE',
            '#ADD8E6',
            '#E0FFFF',
            '#AFEEEE',
            '#5F9EA0',
        ),
        'adjacent_background': '#2D6CC8',
    },
    # Monochrome
    'white': {
        'faces': (
            '#FFFFFF',
            '#F8F8F8',
            '#F0F0F0',
            '#E8E8E8',
            '#E0E0E0',
            '#D8D8D8',
        ),
        'font': '#000000',
        'masked_background': '#A2A2A2',
        'adjacent_background': '#000000',
        'hidden_ansi': build_ansi_color('#FFFFFF', '#404040'),
        'hidden_adjacent_ansi': build_ansi_color('#000000', '#404040'),
        'cube_color': '#000000',
    },
    'black': {
        'faces': (
            '#000000',
            '#202020',
            '#303030',
            '#404040',
            '#505050',
            '#606060',
        ),
        'font': '#FFFFFF',
        'masked_background': '#989898',
        'adjacent_background': '#C8C8C8',
        'hidden_ansi': build_ansi_color('#000000', '#C0C0C0'),
        'hidden_adjacent_ansi': build_ansi_color('#C8C8C8', '#C0C0C0'),
        'cube_color': '#FFFFFF',
    },
    'red': {
        'faces': (
            '#200000',
            '#300000',
            '#400000',
            '#500000',
            '#600000',
            '#800000',
        ),
        'font': '#FFFFFF',
        'masked_background': '#AA7070',
        'adjacent_background': '#F8C8C8',
        'hidden_ansi': build_ansi_color('#000000', '#BB0000'),
        'hidden_adjacent_ansi': build_ansi_color('#F8C8C8', '#BB0000'),
        'cube_color': '#000000',
    },
    'green': {
        'faces': (
            '#002000',
            '#003000',
            '#004000',
            '#005000',
            '#006000',
            '#008000',
        ),
        'font': '#FFFFFF',
        'masked_background': '#70AA70',
        'adjacent_background': '#C8F8C8',
        'hidden_ansi': build_ansi_color('#000000', '#00BB00'),
        'hidden_adjacent_ansi': build_ansi_color('#C8F8C8', '#00BB00'),
        'cube_color': '#000000',
    },
    'blue': {
        'faces': (
            '#000020',
            '#000030',
            '#000040',
            '#000050',
            '#000060',
            '#000080',
        ),
        'font': '#FFFFFF',
        'masked_background': '#7070AA',
        'adjacent_background': '#C8C8F8',
        'hidden_ansi': build_ansi_color('#000000', '#0000BB'),
        'hidden_adjacent_ansi': build_ansi_color('#C8C8F8', '#0000BB'),
        'cube_color': '#000000',
    },
}

# Default font color used when a palette does not define its own.
DEFAULT_FONT = '#080808'

# Default cube body color for the SVG/image renderer.
DEFAULT_CUBE_COLOR = '#111111'

# Default background color for masked (hidden) facelets.
DEFAULT_MASKED_BACKGROUND = '#444444'

# Default background color for facelets shown as adjacent context.
DEFAULT_ADJACENT_BACKGROUND = '#00004E'

# Default background color for facelets highlighted as oriented.
DEFAULT_ORIENTED_BACKGROUND = '#40E0D0'

# Default foreground color used against DEFAULT_HIDDEN_ANSI-style
# backgrounds for readability.
DEFAULT_HIDDEN_FOREGROUND = '#DADADA'

# Default color for display arrows (piece movement indicators).
DEFAULT_ARROW_COLOR = '#000000'

# Default background color for hidden facelets.
DEFAULT_HIDDEN_BACKGROUND = '#303030'

# Default ANSI sequence for hidden facelets, used when a palette does
# not define its own 'hidden_ansi'.
DEFAULT_HIDDEN_ANSI = build_ansi_color(
    DEFAULT_HIDDEN_BACKGROUND,
    DEFAULT_HIDDEN_FOREGROUND,
)


# ruff: ignore[too-many-parameters, too-many-positional-parameters]
def build_ansi_palette(
        faces: tuple[str | FaceColorConfig, ...],
        font: str = DEFAULT_FONT,
        # ruff: ignore[unused-function-parameter]
        cube_color: str = DEFAULT_CUBE_COLOR,
        masked_background: str = DEFAULT_MASKED_BACKGROUND,
        adjacent_background: str = DEFAULT_ADJACENT_BACKGROUND,
        oriented_background: str = DEFAULT_ORIENTED_BACKGROUND,
        hidden_ansi: str = DEFAULT_HIDDEN_ANSI,
        hidden_adjacent_ansi: str = '',
) -> dict[str, str]:
    """
    Build a complete ANSI color palette for cube face display.

    Creates ANSI escape sequences for each cube face in three states:
      normal, masked, and adjacent.

    Each face can be defined as a simple hex color string
    or a dictionary with custom background, font, and masked font colors.

    Args:
        faces: Tuple of 6 face colors (U/R/F/D/L/B order).
        font: Default font color hex string.
        cube_color: Cube color.
        masked_background: Background color for masked facelets.
        adjacent_background: Background color for adjacent facelets.
        oriented_background: Background color for oriented facelets.
        hidden_ansi: ANSI sequence for hidden facelets.
        hidden_adjacent_ansi: ANSI sequence for hidden facelets in adjacent
            position. Defaults to adjacent_background with a neutral foreground.

    Returns:
        Dictionary mapping color keys to ANSI escape sequences.

    """
    if not hidden_adjacent_ansi:
        hidden_adjacent_ansi = build_ansi_color(
            adjacent_background,
            DEFAULT_HIDDEN_FOREGROUND,
        )

    palette = {
        'reset': '\x1b[0;0m',
        'hidden': hidden_ansi,
        'hidden_adjacent': hidden_adjacent_ansi,
        'oriented': background_hex_to_ansi(oriented_background),
    }

    for face, face_config in zip(FACE_ORDER, faces, strict=True):
        if isinstance(face_config, dict):
            background = face_config['background']
            font_ansi = foreground_hex_to_ansi(
                face_config.get(
                    'font',
                    font,
                ),
            )
            font_masked_ansi = foreground_hex_to_ansi(
                face_config.get(
                    'font_masked',
                    background,
                ),
            )
            font_adjacent_ansi = foreground_hex_to_ansi(
                face_config.get(
                    'font_adjacent',
                    background,
                ),
            )
        else:
            background = face_config
            font_ansi = foreground_hex_to_ansi(font)
            font_masked_ansi = foreground_hex_to_ansi(background)
            font_adjacent_ansi = foreground_hex_to_ansi(background)

        ansi_face = (
            background_hex_to_ansi(background)
            + font_ansi
        )
        ansi_face_masked = (
            background_hex_to_ansi(masked_background)
            + font_masked_ansi
        )
        ansi_face_adjacent = (
            background_hex_to_ansi(adjacent_background)
            + font_adjacent_ansi
        )

        palette[face] = ansi_face
        palette[f'{ face }_masked'] = ansi_face_masked
        palette[f'{ face }_adjacent'] = ansi_face_adjacent

    return palette


def register_palette(
        name: str,
        config: PaletteConfig,
) -> None:
    """
    Register a custom color palette.

    Args:
        name: Unique name for the palette.
        config: Palette configuration with face colors and optional settings.

    Raises:
        PaletteAlreadyExistsError: If the palette's name already exists.

    """
    if name in PALETTES:
        msg = f'Palette already exists: { name }'
        raise PaletteAlreadyExistsError(msg)

    PALETTES[name] = config


def load_palette(palette_name: str) -> dict[str, str]:
    """
    Load and cache an ANSI color palette by name.

    Returns a cached palette if already loaded, otherwise builds
    and caches the palette from the PALETTES dictionary.

    Falls back to 'default' palette if the requested palette name is not found.

    Args:
        palette_name: Name of the palette to load.

    Returns:
        Dictionary mapping color keys to ANSI escape sequences.

    """
    if palette_name not in PALETTES:
        palette_name = 'default'

    if palette_name in LOADED_PALETTES:
        return LOADED_PALETTES[palette_name]

    config = PALETTES[palette_name]
    palette = build_ansi_palette(
        faces=config['faces'],
        font=config.get('font', DEFAULT_FONT),
        cube_color=config.get(
            'cube_color',
            DEFAULT_CUBE_COLOR,
        ),
        masked_background=config.get(
            'masked_background',
            DEFAULT_MASKED_BACKGROUND,
        ),
        adjacent_background=config.get(
            'adjacent_background',
            DEFAULT_ADJACENT_BACKGROUND,
        ),
        oriented_background=config.get(
            'oriented_background',
            DEFAULT_ORIENTED_BACKGROUND,
        ),
        hidden_ansi=config.get('hidden_ansi', DEFAULT_HIDDEN_ANSI),
        hidden_adjacent_ansi=config.get('hidden_adjacent_ansi', ''),
    )

    LOADED_PALETTES[palette_name] = palette

    return palette

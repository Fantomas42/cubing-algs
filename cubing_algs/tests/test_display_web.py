"""Tests for the web pages, none of which needs a browser."""
import base64
import html
import io
import json
import re
import struct
import unittest
import zlib
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from typing import Any
from unittest import mock

from cubing_algs.cli import main
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.glsl import GLSL_WEB
from cubing_algs.display.gl.glsl import program_sources
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.seal import identicon
from cubing_algs.display.gl.web import WebPage
from cubing_algs.display.gl.web import fill_template
from cubing_algs.display.gl.web import read_web
from cubing_algs.display.gl.web import say_progress
from cubing_algs.exceptions import UnknownOptionError
from cubing_algs.parsing import parse_moves
from cubing_algs.vcube import VCube

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.options import PageOptions

HOSTILE = '</title></script><script>alert(1)</script>"\'<img src=x>{{data}}'
WALL = [['UUUUUUUUU', 'FFFFFFFFF', 'UUUUUUUUU']]
T_PERM = "R U R' U' R' F R2 U' R' U' R U R' F'"

# The most a page of a 3x3 weighs, in bytes.
HEAVIEST = 300 * 1024


class PageReader(HTMLParser):
    """What a browser finds in a page."""

    def __init__(self) -> None:
        """Start with nothing found."""
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.texts: dict[str, str] = {}
        self.inside = ''

    def handle_starttag(
            self, tag: str, attrs: list[tuple[str, str | None]],
    ) -> None:
        """Remember an element."""
        self.tags.append((tag, dict(attrs)))
        self.inside = tag

    def handle_data(self, data: str) -> None:
        """Remember the first text of an element."""
        self.texts.setdefault(self.inside, data)


def opened(page: WebPage) -> dict[str, Any]:
    """
    Read what a page is told, as its script does.

    Args:
        page: The page.

    Returns:
        What it is told, its recordings being under ``recordings``.

    """
    packed = re.search(r'id="cubing-data">([^<]*)<', page.html)
    assert packed is not None  # ruff: ignore[assert]
    data = zlib.decompress(base64.b64decode(packed[1]), -zlib.MAX_WBITS)
    long, = struct.unpack_from('<I', data)
    told: dict[str, Any] = json.loads(data[4:4 + long])
    start = 4 + long
    told['recordings'] = []

    for length in told['lengths']:
        told['recordings'].append(data[start:start + length])
        start += length

    return told


class TestPage(unittest.TestCase):
    """Tests for the file itself."""

    def test_hostile_texts(self) -> None:
        """Test that a title or a label is never more than a text."""
        duel = Duel(VCube(), 'R', 'R', labels=(HOSTILE, HOSTILE))

        for page in (
                VCube().to_html(moves='R', title=HOSTILE),
                duel.to_html(), duel.to_html(title=HOSTILE),
                Mosaic(WALL).to_html(title=HOSTILE),
        ):
            reader = PageReader()
            reader.feed(page.html)
            tags = [tag for tag, _ in reader.tags]

            self.assertEqual(tags.count('script'), 2)
            self.assertNotIn('img', tags)
            self.assertIn(HOSTILE, reader.texts['title'])
            self.assertIn(HOSTILE, reader.texts['h1'])

    def test_nothing_is_asked_of_the_network(self) -> None:
        """Test that no address is in a page, and that none could be read."""
        page = VCube().to_html(moves=T_PERM).html
        reader = PageReader()
        reader.feed(page)

        self.assertNotRegex(page, r'https?://|//\w+\.|@import|url\(')
        self.assertNotRegex(
            read_web('player.js'), r'\bfetch\(|XMLHttp|import\(',
        )
        self.assertIn(
            "default-src 'none'",
            ' '.join(
                attributes.get('content') or ''
                for tag, attributes in reader.tags if tag == 'meta'
            ),
        )

        for _, attributes in reader.tags:
            self.assertFalse({'src', 'href', 'onclick'} & set(attributes))

    def test_no_text_is_read_as_markup(self) -> None:
        """Test that the script only writes texts."""
        self.assertNotRegex(
            read_web('player.js'),
            r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(',
        )

    def test_the_weight(self) -> None:
        """Test that a 3x3 fits a mail, whatever it is made of."""
        heavy: PageOptions = {
            'material': 'hologram', 'shape': 'twisted', 'scenery': 'water',
            'drawing': 'riso', 'quality': 'poster', 'shutter': 0.5,
            'camera': 'director', 'overlay': 'impact', 'trails': 'R U',
        }

        plain: PageOptions = {}

        for options in (plain, heavy):
            with self.subTest(options=options):
                page = VCube().to_html(moves=T_PERM, **options)
                self.assertLess(len(page.html.encode()), HEAVIEST)

    def test_the_shaders_are_the_ones_of_the_library(self) -> None:
        """Test that a page puts the very same chunks end to end."""
        told = opened(VCube().to_html(moves='R', quality='poster'))
        shaders = told['shaders']

        self.assertIn('poster-plain', shaders['programs'])

        for name, chunks in shaders['programs'].items():
            for part, expected in zip(
                    chunks, program_sources(name, GLSL_WEB), strict=True,
            ):
                self.assertEqual('\n'.join((
                    shaders['header'],
                    *(shaders['chunks'][chunk] for chunk in part),
                )), expected)

    def test_a_hole_is_filled_once(self) -> None:
        """Test that what goes in a hole is not read for others."""
        self.assertEqual(
            fill_template('{{a}} {{b}}', {'a': '{{b}}', 'b': 'c'}),
            '{{b}} c',
        )

    def test_a_notebook(self) -> None:
        """Test that a page is shown in a frame, apart."""
        page = VCube().to_html(title=HOSTILE)
        reader = PageReader()
        reader.feed(page._repr_html_())
        (tag, attributes), = reader.tags

        self.assertEqual(tag, 'iframe')
        self.assertEqual(attributes['srcdoc'], page.html)
        self.assertEqual(attributes['title'], HOSTILE)
        self.assertEqual(attributes['sandbox'], 'allow-scripts')

    def test_no_dialog(self) -> None:
        """
        Test that a page asks its questions itself.

        The frame of a notebook ignores the dialogs of a browser, the one
        printing included, without a word.
        """
        player = read_web('player.js')

        for dialog in ('confirm(', 'alert(', 'prompt('):
            self.assertNotIn(dialog, player)

        self.assertIn("self !== top && self.origin === 'null'", player)

    def test_gather(self) -> None:
        """Test that several cubes share the shaders of a page."""
        pages = [
            VCube().to_html(moves='R'),
            Duel(VCube(), 'R', 'R').to_html(material='glass'),
        ]
        told = opened(WebPage.gather('Both', pages))

        self.assertEqual(
            [player['title'] for player in told['players']], ['R', 'R / R'],
        )
        self.assertTrue(all(player['heading'] for player in told['players']))
        self.assertEqual(
            told['recordings'],
            [page.players[0].recording.pack() for page in pages],
        )


class TestOutputs(unittest.TestCase):
    """Tests for what is put in a page."""

    def test_defaults(self) -> None:
        """Test how a page runs when nothing is said."""
        told = opened(VCube().to_html(moves='R'))['players'][0]

        self.assertEqual(
            {name: told[name] for name in (
                'title', 'width', 'height', 'loop', 'frame_rate', 'autoplay',
                'heading', 'legend',
            )},
            {
                'title': 'R', 'width': 480, 'height': 480, 'loop': 0,
                'frame_rate': 0, 'autoplay': True, 'heading': False,
                'legend': None,
            },
        )

    def test_options(self) -> None:
        """Test that what is said is told."""
        told = opened(VCube().to_html(
            moves='R', image_size=300, frame_rate=10.0, loop=2,
            hold_start=0.0, hold_end=3.0, quality='poster', voice='bass',
            title='A move', overlay='impact',
        ))['players'][0]

        self.assertEqual(
            [told[name] for name in (
                'title', 'width', 'frame_rate', 'loop', 'hold_start',
                'hold_end', 'autoplay',
            )],
            ['A move', 300, 10.0, 2, 0.0, 3.0, False],
        )
        self.assertIn('facelets', told['legend']['title'])

    def test_refused_options(self) -> None:
        """Test what means nothing in a page."""
        refused: list[dict[str, Any]] = [{'lossless': True}, {'dither': True}]

        for options in refused:
            with (
                    self.subTest(options=options),
                    self.assertRaises(UnknownOptionError),
            ):
                VCube().to_html(**options)

        with self.assertRaisesRegex(ValueError, 'must be positive'):
            VCube().to_html(moves='R', frame_rate=0.0)

    def test_a_cube_that_does_nothing(self) -> None:
        """Test that a page needs no algorithm."""
        page = VCube().to_html()

        self.assertEqual(page.title, 'Cube')

    def test_an_algorithm(self) -> None:
        """Test that it plays from a solved cube, masked when asked to."""
        algo = parse_moves('R U')

        self.assertEqual(
            algo.to_html().html, VCube().to_html(moves='R U').html,
        )
        self.assertNotEqual(
            algo.to_html(impact_mask=True).html, algo.to_html().html,
        )

    def test_a_duel(self) -> None:
        """Test that each side has its name, its length and its time."""
        duel = Duel(VCube(), "R U R' U'", 'U', check=False)
        sides = opened(duel.to_html(camera='director'))['players'][0]['sides']

        self.assertEqual(
            [(side['label'], side['count'], side['kind']) for side in sides],
            [
                ("R U R' U'", '4 moves', ' estimated'),
                ('U', '1 move', ' estimated'),
            ],
        )
        self.assertGreater(sides[0]['late'], 0.0)

        paced = opened(duel.to_html(move_duration=0.5))['players'][0]['sides']
        self.assertEqual((paced[0]['kind'], paced[0]['time']), ('', 2.0))

    def test_an_identicon(self) -> None:
        """Test that a seal is made with its own options."""
        seal = identicon('cubing-algs')

        self.assertEqual(
            seal.to_html().html,
            VCube().to_html(moves=seal.algorithm, **seal.options).html,
        )

    def test_a_mosaic(self) -> None:
        """Test that a wall comes with all it takes to make it."""
        said: list[tuple[int, int]] = []
        told = opened(Mosaic(WALL).to_html(
            progress=lambda done, total: said.append((done, total)),
            title='Wall', speed=2.0,
        ))
        plan = told['plan']

        self.assertEqual(said, [(2, 3), (3, 3)])
        self.assertEqual((plan['columns'], plan['rows']), (3, 1))
        self.assertEqual(
            [[step[0], step[3]] for step in plan['steps']],
            [['UUUUUUUUU', [[0, 0], [0, 2]]], ['FFFFFFFFF', [[0, 1]]]],
        )
        self.assertEqual(plan['steps'][1][1], '')
        self.assertEqual(plan['colors']['U'][1], '#000000')
        self.assertEqual(plan['colors']['B'][1], '#ffffff')
        self.assertEqual(
            (told['players'][0]['width'], told['players'][0]['height']),
            (480, 160),
        )
        self.assertNotEqual(
            plan['key'], opened(Mosaic([WALL[0][:2]]).to_html())['plan']['key'],
        )

    def test_progress_is_for_somebody(self) -> None:
        """Test that nothing is said in a file."""
        for watched, expected in (
                (False, ''),
                (True, '\rSolving: 1 / 2 cubes\rSolving: 2 / 2 cubes\n'),
        ):
            stream = io.StringIO()

            with (
                    self.subTest(watched=watched),
                    mock.patch.object(stream, 'isatty', return_value=watched),
                    mock.patch('sys.stderr', stream),
            ):
                say_progress(1, 2)
                say_progress(2, 2)
                self.assertEqual(stream.getvalue(), expected)


class TestCommands(unittest.TestCase):
    """Tests for the pages the command line writes."""

    def test_every_command(self) -> None:
        """Test that each of them writes its page, and says where."""
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'page.html'

            for command in (
                    ['apply', 'R U'], ['animate', 'R U'], ['case', 'OLL', '27'],
                    ['duel', 'R', 'R'], ['identicon', 'cube'],
            ):
                with (
                        self.subTest(command=command),
                        mock.patch('sys.stdout', io.StringIO()) as output,
                ):
                    self.assertEqual(main([
                        *command, '--html', str(path), '--title', '<Mine>',
                    ]), 0)
                    self.assertIn(f'Page: { path }', output.getvalue())
                    self.assertIn(
                        html.escape('<Mine>'), path.read_text('utf-8'),
                    )
                    path.unlink()

    def test_a_mosaic(self) -> None:
        """Test that a photo becomes a page."""
        with (
                TemporaryDirectory() as directory,
                mock.patch.object(Mosaic, 'from_image') as read,
                mock.patch('sys.stdout', io.StringIO()) as output,
        ):
            read.return_value = Mosaic(WALL)
            path = Path(directory) / 'page.html'

            self.assertEqual(
                main(['mosaic', 'photo.png', '--html', str(path)]), 0,
            )
            self.assertIn('Page: ', output.getvalue())
            self.assertTrue(path.exists())

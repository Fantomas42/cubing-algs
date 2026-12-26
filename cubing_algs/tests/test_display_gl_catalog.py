"""Tests for the page showing every look, and for its pictures."""
import io
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import override
from unittest import mock

from cubing_algs.cli import main
from cubing_algs.display.exhibit import SELECTION
from cubing_algs.display.exhibit import Exhibit
from cubing_algs.display.exhibit import axes
from cubing_algs.display.exhibit import exhibits_of
from cubing_algs.display.gl import catalog
from cubing_algs.display.gl.catalog import CatalogError
from cubing_algs.display.gl.catalog import build_catalog
from cubing_algs.display.gl.catalog import draw_exhibit
from cubing_algs.display.gl.context import GLContextError
from cubing_algs.display.options import MATERIALS
from cubing_algs.display.options import Material
from cubing_algs.tests.gpu import shared_context
from cubing_algs.tests.test_display_gl_studio import probe_gpu

REQUIRES_GPU = unittest.skipUnless(probe_gpu(), 'no OpenGL context')


class Reader(HTMLParser):
    """Read the text of every block of code, and what the page asks for."""

    def __init__(self, page: str) -> None:
        """Read a page."""
        super().__init__()
        self.codes: list[str] = []
        self.asked: list[str] = []
        self.inside = False
        self.feed(page)

    @override
    def handle_starttag(
            self, tag: str, attrs: list[tuple[str, str | None]],
    ) -> None:
        """Enter a tag."""
        self.asked += [
            str(value) for name, value in attrs if name in {'src', 'srcset'}
        ]

        if tag == 'pre':
            self.inside = True
            self.codes.append('')

    @override
    def handle_endtag(self, tag: str) -> None:
        """Leave a tag."""
        self.inside = self.inside and tag != 'pre'

    @override
    def handle_data(self, data: str) -> None:
        """Read some text."""
        if self.inside:
            self.codes[-1] += data


class TestPage(unittest.TestCase):
    """Tests for the page, whose pictures are left out."""

    def setUp(self) -> None:
        """Do without the pictures."""
        self.drawn = self.enterContext(
            mock.patch.object(catalog, 'draw_exhibit', return_value=b'webp'),
        )

    def test_every_look_is_there_with_its_code(self) -> None:
        """Test that what is read under a picture is its code, exactly."""
        page = build_catalog()
        shown = [
            *SELECTION,
            *(exhibit for name in axes() for exhibit in exhibits_of(name)),
        ]

        self.assertEqual(
            Reader(page).codes[2:],
            [
                code for exhibit in shown
                for code in (exhibit.python, exhibit.command)
            ],
        )
        self.assertEqual(page.count('<small>default</small>'), len(axes()))
        self.assertEqual(
            [call.args[0] for call in self.drawn.call_args_list],
            [
                *(exhibit for name in axes() for exhibit in exhibits_of(name)),
                *SELECTION,
            ],
        )

    def test_nothing_is_asked_of_the_network(self) -> None:
        """Test that the pictures are in the page."""
        page = build_catalog()

        self.assertTrue(all(
            path.startswith('data:image/webp;base64,')
            for path in Reader(page).asked
        ))
        self.assertNotRegex(page, r'https?:|url\(|@import|fetch\(')
        self.assertNotIn('{{', page)

    def test_a_registered_value_is_on_the_page(self) -> None:
        """Test that a value added to a registry has its card."""
        with mock.patch.dict(MATERIALS, {'gold': Material('gold')}):
            page = build_catalog()

        self.assertTrue(re.search(r'<h3>gold\s*</h3>', page))
        self.assertIn('--material gold', page)
        self.assertNotIn('--material gold', build_catalog())

    def test_the_command_writes_it(self) -> None:
        """Test the subcommand, and the weight it tells."""
        with (
                TemporaryDirectory() as directory,
                mock.patch('cubing_algs.cli.output') as told,
        ):
            path = Path(directory) / 'showroom.html'

            self.assertEqual(main(['showroom', '--sheet', str(path)]), 0)
            self.assertEqual(path.read_text(encoding='utf-8'), build_catalog())
            told.assert_called_once_with(f'Sheet: { path }, 0.0 MiB')


class TestRefusals(unittest.TestCase):
    """Tests for a machine where the looks cannot be shown."""

    def refusal(self, *command: str) -> str:
        """
        Read the error a command ends on.

        Returns:
            What is written.

        """
        with mock.patch('sys.stderr', io.StringIO()) as errors:
            self.assertEqual(main(['showroom', *command]), 1)

        return errors.getvalue()

    def test_without_a_screen(self) -> None:
        """Test that the page is given for a window that cannot open."""
        with mock.patch(
                'cubing_algs.display.gl.showroom.ShowroomHost.run',
                side_effect=GLContextError('No screen here'),
        ):
            told = self.refusal()

        self.assertIn('No screen here', told)
        self.assertIn('showroom --sheet showroom.html', told)
        self.assertIn('docs/rendering.md', told)

    def test_without_the_extra(self) -> None:
        """Test that the guide is what is left, no page being drawn."""
        with mock.patch.object(
                catalog, 'draw_exhibit',
                side_effect=GLContextError('pip install it'),
        ):
            told = self.refusal('--sheet', 'none.html')

        self.assertIn('pip install it', told)
        self.assertIn('docs/rendering.md', told)
        self.assertNotIn('--sheet', told)

    def test_without_pillow(self) -> None:
        """Test that no page without its pictures is written."""
        with (
                mock.patch.object(catalog, 'has_webp', return_value=False),
                self.assertRaisesRegex(CatalogError, 'Pillow'),
        ):
            draw_exhibit(Exhibit(), 32)


@REQUIRES_GPU
class TestPictures(unittest.TestCase):
    """Tests for the pictures of the page."""

    def test_the_picture_of_an_exhibit(self) -> None:
        """Test that a still one is still, and that the other one moves."""
        # ruff: ignore[import-outside-top-level]
        from PIL import Image

        with shared_context():
            for exhibit, moving in (
                    (Exhibit(options={'scenery': 'red'}), False),
                    (Exhibit(options={'feel': 'robot'}), True),
            ):
                with self.subTest(moving=moving):
                    image = Image.open(io.BytesIO(draw_exhibit(exhibit, 64)))

                    self.assertEqual(image.format, 'WEBP')
                    self.assertEqual(image.size, (64, 64))
                    self.assertEqual(
                        getattr(image, 'n_frames', 1) > 1, moving,
                    )

"""Tests for the files an output is written to, and the ones it cannot be."""
import io
import tempfile
import unittest
from collections.abc import Callable
from collections.abc import Iterator
from contextlib import redirect_stderr
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from cubing_algs.cli import main
from cubing_algs.display.files import check_destination
from cubing_algs.display.files import write_file
from cubing_algs.display.gl.catalog import write_catalog
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.encode import write_frames
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.seal import identicon
from cubing_algs.parsing import parse_moves
from cubing_algs.vcube import VCube

# A frame of a single pixel.
SIZE = (1, 1)
FRAME = b'\xff\x00\x00\xff'

# What each output computes before it has anything to write.
WORK = (
    'cubing_algs.display.gl.api.Film.of',
    'cubing_algs.display.gl.catalog.build_catalog',
    'cubing_algs.display.gl.duel.Duel.film',
    'cubing_algs.display.gl.model_files.build_model',
    'cubing_algs.display.gl.sound.play_sound',
    'cubing_algs.display.gl.web.cube_page',
    'cubing_algs.display.gl.web.duel_page',
    'cubing_algs.display.gl.web.mosaic_page',
    'cubing_algs.vcube.VCube.render',
    'cubing_algs.vcube.VCube.strip',
    'cubing_algs.algorithm.Algorithm.fingerprint',
    'cubing_algs.display.gl.duel.Duel.render',
)


class FolderTestCase(unittest.TestCase):
    """Base class giving each test a folder of its own."""

    def setUp(self) -> None:
        """Make the folder, and forbid nothing yet."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def forbid_work(self) -> None:
        """Fail the test when anything is computed."""
        for name in WORK:
            patch = mock.patch(name, side_effect=AssertionError(name))
            patch.start()
            self.addCleanup(patch.stop)


class TestCheckDestination(FolderTestCase):
    """Tests for where a file can be written."""

    def test_what_can_be_written(self) -> None:
        """Test a new file, one that is there, and none at all."""
        there = self.folder / 'there.png'
        there.write_bytes(b'before')

        check_destination(self.folder / 'new.png')
        check_destination(str(there))
        check_destination(None)

        self.assertEqual(there.read_bytes(), b'before')
        self.assertFalse((self.folder / 'new.png').exists())

    def test_what_cannot(self) -> None:
        """Test that the error says what is wrong, and with what."""
        nowhere = self.folder / 'none'

        with self.assertRaises(FileNotFoundError) as missing:
            check_destination(nowhere / 'x.png')

        self.assertEqual(missing.exception.filename, str(nowhere))

        with self.assertRaises(IsADirectoryError):
            check_destination(self.folder)

        with (
                mock.patch('os.access', return_value=False),
                self.assertRaises(PermissionError),
        ):
            check_destination(self.folder / 'x.png')


class TestWriteFile(FolderTestCase):
    """Tests for the writing itself."""

    def test_it_is_written(self) -> None:
        """Test that the bytes land, over the ones that were there."""
        path = self.folder / 'x'

        self.assertEqual(write_file(path, b'long before'), path)
        write_file(path, b'after')

        self.assertEqual(path.read_bytes(), b'after')

    def test_a_file_cut_short_is_not_left(self) -> None:
        """Test that a full disk leaves no half of a picture."""
        path = self.folder / 'x'

        # The second time as if it was a device, which is no file to delete
        for plain in (True, False):
            path.touch()
            opened = mock.mock_open()
            opened.return_value.write.side_effect = OSError(28, 'full')

            with (
                    self.subTest(plain=plain),
                    mock.patch.object(Path, 'open', opened),
                    mock.patch.object(Path, 'is_file', return_value=plain),
                    self.assertRaises(OSError),
            ):
                write_file(path, b'data')

            self.assertEqual(path.exists(), not plain)

    def test_a_file_that_cannot_be_opened_is_kept(self) -> None:
        """Test that nothing is taken away before it is written over."""
        path = self.folder / 'x'
        path.write_bytes(b'before')

        with (
                mock.patch.object(Path, 'open', side_effect=PermissionError),
                self.assertRaises(PermissionError),
        ):
            write_file(path, b'data')

        self.assertTrue(path.exists())

    def test_a_series_cut_short_is_not_left(self) -> None:
        """Test that Ctrl-C leaves no beginning of an animation."""
        def frames() -> Iterator[bytes]:
            yield FRAME
            yield FRAME
            raise KeyboardInterrupt

        (self.folder / 'other.png').touch()

        with self.assertRaises(KeyboardInterrupt):
            write_frames(self.folder / 'x.png', frames(), SIZE)

        self.assertEqual(
            [path.name for path in self.folder.iterdir()], ['other.png'],
        )


class TestOutputs(FolderTestCase):
    """Tests for every output, given somewhere nothing can be written."""

    def test_methods(self) -> None:
        """Test that each one refuses before it computes anything."""
        cube = VCube()
        algo = parse_moves('R')
        duel = Duel(cube, 'R', 'R')
        wall = Mosaic([['UUUUUUUUU']])
        outputs: dict[str, Callable[[Path], object]] = {
            'animate.webp': lambda path: cube.animate('R', path),
            'animate.png': algo.animate,
            'duel.gif': duel.animate,
            'duel.html': duel.to_html,
            'cube.html': cube.to_html,
            'cube.glb': cube.to_model,
            'algo.wav': algo.to_wav,
            'wall.html': wall.to_html,
            'seal.html': identicon('x').to_html,
            'sheet.html': write_catalog,
        }
        self.forbid_work()

        for name, write in outputs.items():
            with (
                    self.subTest(output=name),
                    self.assertRaises(FileNotFoundError),
            ):
                write(self.folder / 'none' / name)

    def test_a_folder_named_as_the_series(self) -> None:
        """Test that numbered files only need their own names."""
        (self.folder / 'x_0000.png').mkdir()

        with self.assertRaises(IsADirectoryError):
            VCube().animate('R', self.folder / 'x.png')

    def test_commands(self) -> None:
        """Test that the command line says it on one line."""
        path = str(self.folder / 'none' / 'x')
        photo = str(self.folder / 'photo.png')
        self.forbid_work()

        for argv in (
                ('apply', 'R', '--render', f'{ path }.png'),
                ('apply', 'R', '--model', f'{ path }.glb'),
                ('apply', 'R', '--html', f'{ path }.html'),
                ('animate', 'R', '--out', f'{ path }.gif'),
                ('case', 'OLL', '27', '--animate', f'{ path }.gif'),
                ('duel', 'R', 'R', '--render', f'{ path }.png'),
                ('identicon', 'x', '--render', f'{ path }.png'),
                ('mosaic', photo, '--render', f'{ path }.png'),
                ('fingerprint', 'R', '--out', f'{ path }.png'),
                ('strip', 'R', '--out', f'{ path }.png'),
                ('wav', 'R', '--out', f'{ path }.wav'),
                ('showroom', '--sheet', f'{ path }.html'),
        ):
            said, wrong = io.StringIO(), io.StringIO()

            with (
                    self.subTest(argv=argv),
                    redirect_stdout(said), redirect_stderr(wrong),
            ):
                self.assertEqual(main(argv), 1)
                self.assertEqual(said.getvalue(), '')
                self.assertEqual(
                    wrong.getvalue(),
                    f'Error: { self.folder / "none" }: No such folder\n',
                )

    def test_an_error_of_the_system(self) -> None:
        """Test that one naming no file is said as it is."""
        wrong = io.StringIO()

        with (
                mock.patch(
                    'cubing_algs.cli.parse_moves', side_effect=OSError('odd'),
                ),
                redirect_stderr(wrong),
        ):
            self.assertEqual(main(['parse', 'R']), 1)

        self.assertEqual(wrong.getvalue(), 'Error: odd\n')

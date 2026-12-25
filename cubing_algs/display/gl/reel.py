"""
A series of images Pillow reads one after the other.

Pillow writes an animation out of a list of images, which it holds until
the file is written: a minute of a cube at 1024 pixels is six gigabytes.
It also takes a single image made of several, as an animated file it has
opened, and then asks for them one by one. A ``Reel`` is such an image,
of which only the current one exists.

The one module of the backend which imports Pillow when it is loaded: it
is itself imported when a file is being written, and never before.
"""
from collections.abc import Iterator

from PIL import Image


class Reel(Image.Image):
    """An image made of several, each made when it is asked for."""

    def __init__(
            self,
            images: Iterator[Image.Image],
            size: tuple[int, int],
            count: int,
    ) -> None:
        """
        Load a series of images.

        Args:
            images: The images, all RGBA and of the same size.
            size: Their width and height, in pixels.
            count: How many of them there are.

        """
        super().__init__()

        self.images = images
        self.n_frames = count
        self.reached = 0

        # What an image is made of, for whoever writes one for Pillow
        self._mode = 'RGBA'
        self._size = size
        self.im = next(images).im

    def tell(self) -> int:
        """
        Tell which image is the current one.

        Returns:
            Its place, from 0.

        """
        return self.reached

    def seek(self, frame: int) -> None:
        """
        Go on to an image.

        Args:
            frame: The place of the image. One already gone by is left
                there: nothing is read again.

        """
        while self.reached < frame:
            self.im = next(self.images).im
            self.reached += 1

"""Tests for the scrambler constants."""
import multiprocessing
import unittest
from multiprocessing.queues import Queue

from cubing_algs.scrambler.nxn import scramble


def draw_scramble(queue: Queue[str]) -> None:
    """Put one 3x3x3 scramble drawn with the default generator."""
    queue.put(str(scramble(3, 20)))


@unittest.skipUnless(
    'fork' in multiprocessing.get_all_start_methods(),
    'fork is not available on this platform',
)
class TestDefaultRngAfterFork(unittest.TestCase):
    """The default generator is reseeded in every forked child."""

    def test_forked_children_draw_different_scrambles(self) -> None:
        """Two children forked in turn draw two different scrambles."""
        context = multiprocessing.get_context('fork')
        queue: Queue[str] = context.Queue()
        scrambles = []
        for _ in range(2):
            process = context.Process(target=draw_scramble, args=(queue,))
            process.start()
            scrambles.append(queue.get(timeout=30))
            process.join()

        self.assertNotEqual(scrambles[0], scrambles[1])

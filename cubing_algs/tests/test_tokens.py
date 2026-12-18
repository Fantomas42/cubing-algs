"""Tests for the cutting of a text of moves into tokens."""
import time
import unittest

from cubing_algs.constants import MOVE_SPLIT
from cubing_algs.tokens import count_moves
from cubing_algs.tokens import split_tokens

# Long enough for a run to be read by MOVE_OR_RUN
RUN = '12-' * 40


class TokensTestCase(unittest.TestCase):
    """Tests for split_tokens and count_moves."""

    def test_same_tokens_as_the_pattern(self) -> None:
        """Test that the cut is the one of MOVE_SPLIT, long runs or not."""
        for text in (
                '',
                'Q',
                "R U2 R' 3Rw 2-4u' . .@12 M2@5",
                "R23U'2R-3U@12-4F2-5",
                RUN,
                f'{ RUN }R',
                f'{ RUN }R-{ RUN }3U',
                f'R{ RUN }U',
                f'R2{ RUN }',
                f'R@1{ RUN }',
                f'R@12-{ RUN }U',
                f' Q { RUN } Q R{ RUN }. Q',
                f'2{ RUN }@{ RUN }-x{ RUN }1-R-',
        ):
            with self.subTest(text=text):
                self.assertEqual(split_tokens(text), MOVE_SPLIT.split(text))
                self.assertEqual(
                    count_moves(text),
                    len(MOVE_SPLIT.findall(text)),
                )

    def test_long_runs_without_move_in_linear_time(self) -> None:
        """Test that a run of digits that no move follows is read once."""
        for text in ('1' * 64000, '1-' * 32000):
            with self.subTest(text=text[:4]):
                start = time.perf_counter()
                tokens = split_tokens(text)
                elapsed = time.perf_counter() - start

                self.assertEqual(tokens, [text])
                self.assertLess(elapsed, 0.5)

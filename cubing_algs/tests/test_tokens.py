"""Tests for the cutting of a text of moves into tokens."""
import unittest
from collections.abc import Iterator
from re import Match
from re import Pattern
from unittest.mock import patch

from cubing_algs.constants import MOVE_SPLIT
from cubing_algs.tokens import MOVE_OR_RUN
from cubing_algs.tokens import count_moves
from cubing_algs.tokens import split_tokens

# Long enough for a run to be read by MOVE_OR_RUN
RUN = '12-' * 40


class StartCounter:
    """
    A pattern counting the characters it tries to start a match from.

    A match is tried once from where it starts, and once from each of
    the characters no match covers: from each of them, a pattern of moves
    goes over all that is left of a run of digits.
    """

    def __init__(self, pattern: Pattern[str]) -> None:
        """Wrap a pattern."""
        self.pattern = pattern
        self.starts = 0

    def finditer(self, text: str) -> Iterator[Match[str]]:
        """
        Find the matches of a text, and count the characters tried.

        Returns:
            The matches, as the pattern finds them.

        """
        matches = list(self.pattern.finditer(text))
        covered = sum(len(match[0]) for match in matches)
        self.starts += len(matches) + len(text) - covered
        return iter(matches)

    def split(self, text: str) -> list[str]:
        """
        Split a text, and count the characters tried.

        Returns:
            What the pattern cuts the text into.

        """
        self.finditer(text)
        return self.pattern.split(text)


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
        for text in ('1' * 4000, '1-' * 2000):
            move_split = StartCounter(MOVE_SPLIT)
            move_or_run = StartCounter(MOVE_OR_RUN)

            with (
                    self.subTest(text=text[:4]),
                    patch.multiple(
                        'cubing_algs.tokens',
                        MOVE_SPLIT=move_split,
                        MOVE_OR_RUN=move_or_run,
                    ),
            ):
                self.assertEqual(split_tokens(text), [text])
                self.assertEqual(move_split.starts + move_or_run.starts, 1)

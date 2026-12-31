"""
Counters of what a function reads, standing in for a clock.

A loaded machine, a slower one or the coverage tracer changes the seconds
a text takes, never the characters read in it: they double with the text
as long as it is read a fixed number of times, and grow by four once it
is read again for each of its groups.
"""
from collections.abc import Callable
from re import Pattern
from typing import Any

# More than twice the work for twice the text, far less than four times
LINEAR_GROWTH = 2.5


class ReadCounter:
    """What the functions and the patterns it wraps are handed."""

    def __init__(self) -> None:
        """Start from nothing read."""
        self.read = 0

    def counted[**P, T](
            self,
            function: Callable[P, T],
            size: Callable[..., int],
    ) -> Callable[P, T]:
        """
        Wrap a function so that what it is handed is counted.

        Args:
            function: The function to wrap.
            size: What a call reads, from the arguments of the function.

        Returns:
            The function, counting at each call.

        """
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            self.read += size(*args, **kwargs)
            return function(*args, **kwargs)

        return wrapper


class CountedPattern:
    """A compiled pattern, counting the texts its methods are handed."""

    def __init__(self, pattern: Pattern[str], counter: ReadCounter) -> None:
        """Wrap a pattern for a counter."""
        self.pattern = pattern
        self.counter = counter

    def __getattr__(self, name: str) -> Callable[[str], Any]:
        """
        Wrap a method of the pattern, whichever the code calls.

        Returns:
            The method, counting the whole text at each call.

        """
        return self.counter.counted(getattr(self.pattern, name), len)

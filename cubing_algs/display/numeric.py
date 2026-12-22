"""Checks of the numbers a caller hands to the display backends."""
import math


def is_finite_number(value: float) -> bool:
    """
    Tell whether a number can be computed with, as a float.

    An integer too long for a float overflows instead of saying so.

    Args:
        value: The number to check.

    Returns:
        True when the number is a finite float, or converts to one.

    """
    try:
        return math.isfinite(value)
    except OverflowError:
        return False

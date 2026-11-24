"""Review maths (F11, D-49). Pure functions."""

from decimal import ROUND_HALF_UP, Decimal

TWO_DP = Decimal("0.01")


def overall_rating(*ratings) -> Decimal | None:
    """Average of the ratings, 2 decimals, ROUND_HALF_UP. None while any rating is missing."""
    if not ratings or any(r is None for r in ratings):
        return None
    return (Decimal(sum(ratings)) / len(ratings)).quantize(TWO_DP, rounding=ROUND_HALF_UP)

"""Shared cosine similarity for aligned module vectors."""

import math
from collections.abc import Sequence


def cosine_similarity(
    vector_a: Sequence[float],
    vector_b: Sequence[float],
) -> float:
    """Compare aligned vectors; return zero when either norm is zero."""
    if len(vector_a) != len(vector_b):
        raise ValueError("Vectors must have the same length.")

    a = tuple(float(value) for value in vector_a)
    b = tuple(float(value) for value in vector_b)

    if not all(math.isfinite(value) for value in (*a, *b)):
        raise ValueError("Vector values must be finite.")

    scale_a = max((abs(value) for value in a), default=0.0)
    scale_b = max((abs(value) for value in b), default=0.0)

    if scale_a == 0.0 or scale_b == 0.0:
        return 0.0

    a = tuple(value / scale_a for value in a)
    b = tuple(value / scale_b for value in b)

    dot = math.fsum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(math.fsum(value * value for value in a))
    norm_b = math.sqrt(math.fsum(value * value for value in b))

    similarity = dot / (norm_a * norm_b)
    return max(-1.0, min(1.0, similarity))

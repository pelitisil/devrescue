import math

import pytest

from devrescue.graphs.similarity import cosine_similarity


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ([1, 2], [1, 2], 1.0),
        ([1, 2], [2, 4], 1.0),
        ([1, 0], [0, 1], 0.0),
        ([0, 0], [1, 2], 0.0),
        ([1, 2], [0, 0], 0.0),
        ([], [], 0.0),
        ([1, 0], [-1, 0], -1.0),
        ([1, 1], [1, 0], 1 / math.sqrt(2)),
        ([1e308, 1e308], [1e308, 1e308], 1.0),
    ],
)
def test_cosine_values(a, b, expected):
    assert cosine_similarity(a, b) == pytest.approx(expected)


def test_similarity_is_symmetric():
    a = [2, 0, 3]
    b = [1, 4, 2]

    assert cosine_similarity(a, b) == pytest.approx(
        cosine_similarity(b, a)
    )


def test_different_lengths_are_rejected():
    with pytest.raises(ValueError):
        cosine_similarity([1, 2], [1])


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_nonfinite_values_are_rejected_even_with_zero_vector(value):
    with pytest.raises(ValueError):
        cosine_similarity([value], [0])

    with pytest.raises(ValueError):
        cosine_similarity([0], [value])

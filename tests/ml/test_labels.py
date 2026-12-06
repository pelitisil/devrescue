from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from devrescue.ml.labels import LabelingError, label_candidate_pairs

CUTOFF = datetime(2020, 1, 1, tzinfo=timezone.utc)
LABEL_END = datetime(2020, 7, 1, tzinfo=timezone.utc)


def comment(commenter_id, author_id, created_at):
    return {
        "commenter_id": commenter_id,
        "author_id": author_id,
        "created_at": created_at,
    }


def test_either_comment_direction_labels_the_same_pair_positive():
    pairs = [("dev:a", "dev:b")]

    forward = label_candidate_pairs(
        pairs,
        [comment("dev:a", "dev:b", CUTOFF + timedelta(days=1))],
        CUTOFF,
        LABEL_END,
        LABEL_END,
    )
    reverse = label_candidate_pairs(
        pairs,
        [comment("dev:b", "dev:a", CUTOFF + timedelta(days=1))],
        CUTOFF,
        LABEL_END,
        LABEL_END,
    )

    assert forward == reverse == [1]


def test_label_window_includes_cutoff_and_excludes_label_end():
    pairs = [
        ("dev:a", "dev:b"),
        ("dev:a", "dev:c"),
        ("dev:a", "dev:d"),
        ("dev:d", "dev:e"),
    ]
    comments = [
        comment("dev:a", "dev:b", CUTOFF),
        comment("dev:a", "dev:c", LABEL_END),
        comment("dev:a", "dev:d", CUTOFF - timedelta(microseconds=1)),
        comment("dev:e", "dev:d", LABEL_END - timedelta(microseconds=1)),
    ]

    assert label_candidate_pairs(pairs, comments, CUTOFF, LABEL_END, LABEL_END) == [
        1,
        0,
        0,
        1,
    ]


def test_repeated_comments_do_not_duplicate_or_change_label():
    pair = ("dev:a", "dev:b")
    repeated = comment("dev:b", "dev:a", CUTOFF + timedelta(days=3))

    labels = label_candidate_pairs(
        [pair],
        [repeated, repeated.copy(), repeated.copy()],
        CUTOFF,
        LABEL_END,
        LABEL_END,
    )

    assert labels == [1]
    assert len(labels) == 1


def test_comments_cannot_expand_the_frozen_candidate_set():
    pairs = [("dev:a", "dev:b")]
    comments = [
        comment("dev:a", "dev:future", CUTOFF + timedelta(days=1)),
        comment("dev:future", "dev:b", CUTOFF + timedelta(days=2)),
    ]

    assert label_candidate_pairs(pairs, comments, CUTOFF, LABEL_END, LABEL_END) == [0]


def test_complete_empty_target_returns_zero_labels():
    pairs = [("dev:a", "dev:b"), ("dev:a", "dev:c")]

    assert label_candidate_pairs(pairs, [], CUTOFF, LABEL_END, LABEL_END) == [0, 0]


def test_incomplete_observation_horizon_has_explicit_error_code():
    with pytest.raises(LabelingError, match="observed_until must reach label_end") as error:
        label_candidate_pairs(
            [("dev:a", "dev:b")],
            [],
            CUTOFF,
            LABEL_END,
            LABEL_END - timedelta(microseconds=1),
        )

    assert error.value.error_code == "INCOMPLETE_HORIZON"


@pytest.mark.parametrize(
    "pairs",
    [
        [("dev:b", "dev:a")],
        [("dev:a", "dev:a")],
        [("dev:a", "dev:b"), ("dev:a", "dev:b")],
        [("dev:a",)],
        [("dev:a", " ")],
    ],
)
def test_invalid_candidate_pairs_are_rejected(pairs):
    with pytest.raises(LabelingError) as error:
        label_candidate_pairs(pairs, [], CUTOFF, LABEL_END, LABEL_END)

    assert error.value.error_code == "INVALID_INPUT"


@pytest.mark.parametrize("missing_field", ["commenter_id", "author_id", "created_at"])
def test_missing_comment_fields_are_rejected(missing_field):
    record = comment("dev:a", "dev:b", CUTOFF)
    del record[missing_field]

    with pytest.raises(LabelingError, match=missing_field) as error:
        label_candidate_pairs(
            [("dev:a", "dev:b")], [record], CUTOFF, LABEL_END, LABEL_END
        )

    assert error.value.error_code == "INVALID_INPUT"


@pytest.mark.parametrize(
    "field",
    ["cutoff", "label_end", "observed_until", "comment.created_at"],
)
@pytest.mark.parametrize(
    "invalid_time",
    [
        datetime(2020, 1, 1),
        datetime(2020, 1, 1, tzinfo=timezone(timedelta(hours=2))),
    ],
)
def test_naive_or_non_utc_datetimes_are_rejected(field, invalid_time):
    cutoff = CUTOFF
    label_end = LABEL_END
    observed_until = LABEL_END
    comments = []
    if field == "cutoff":
        cutoff = invalid_time
    elif field == "label_end":
        label_end = invalid_time
    elif field == "observed_until":
        observed_until = invalid_time
    else:
        comments = [comment("dev:a", "dev:b", invalid_time)]

    with pytest.raises(LabelingError, match="timezone-aware UTC datetime") as error:
        label_candidate_pairs(
            [("dev:a", "dev:b")],
            comments,
            cutoff,
            label_end,
            observed_until,
        )

    assert error.value.error_code == "INVALID_INPUT"


def test_output_order_and_inputs_are_preserved():
    pairs = [("dev:c", "dev:d"), ("dev:a", "dev:b")]
    comments = [
        comment("dev:b", "dev:a", CUTOFF + timedelta(days=1)),
    ]
    original_pairs = deepcopy(pairs)
    original_comments = deepcopy(comments)

    labels = label_candidate_pairs(pairs, comments, CUTOFF, LABEL_END, LABEL_END)

    assert labels == [0, 1]
    assert pairs == original_pairs
    assert comments == original_comments

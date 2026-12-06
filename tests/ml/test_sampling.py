from copy import deepcopy

import pytest

from contracts.types import TemporalDataset
from devrescue.ml.sampling import sample_training_negatives


def make_row(split, cutoff, u, v, y, marker=None):
    return {
        "cutoff": cutoff,
        "u": u,
        "v": v,
        "feature": float(len(u) + len(v)),
        "y": y,
        "split": split,
        "label_end": cutoff + "-end",
        "marker": marker,
    }


def make_dataset(rows, quality=None):
    return TemporalDataset(
        rows=tuple(rows),
        feature_columns=("feature",),
        quality=quality if quality is not None else {"periods": {"train_a": {"candidate_count": 99}}},
    )


def make_overrepresented_training_rows():
    rows = [
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:z", 1),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:b", "dev:z", 1),
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:b", 0),
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:c", 0),
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:d", 0),
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:e", 0),
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:f", 0),
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:g", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:h", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:i", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:j", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:k", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:l", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:m", 0),
        make_row("validation", "2014-07-01T00:00:00Z", "dev:a", "dev:b", 0, "val-first"),
        make_row("validation", "2014-07-01T00:00:00Z", "dev:b", "dev:c", 1, "val-second"),
        make_row("test", "2015-01-01T00:00:00Z", "dev:c", "dev:d", 1, "test-first"),
        make_row("test", "2015-01-01T00:00:00Z", "dev:d", "dev:e", 0, "test-second"),
    ]
    return rows


def training_keys(dataset):
    return {
        (row["split"], row["cutoff"], row["u"], row["v"])
        for row in dataset.rows
        if row["split"] in {"train_a", "train_b"}
    }


def test_positive_rows_are_kept_and_negative_count_is_capped():
    dataset = make_dataset(make_overrepresented_training_rows())

    sampled = sample_training_negatives(dataset)

    selected_training = [
        row for row in sampled.rows if row["split"] in {"train_a", "train_b"}
    ]
    assert sum(row["y"] == 1 for row in selected_training) == 2
    assert sum(row["y"] == 0 for row in selected_training) == 10
    assert len({(row["cutoff"], row["u"], row["v"]) for row in selected_training}) == 12
    assert {
        (row["split"], row["u"], row["v"])
        for row in selected_training
        if row["y"] == 1
    } == {("train_a", "dev:a", "dev:z"), ("train_b", "dev:b", "dev:z")}


def test_seed_repeats_sampling_and_selected_negatives_are_not_first_rows():
    dataset = make_dataset(make_overrepresented_training_rows())

    first = sample_training_negatives(dataset)
    second = sample_training_negatives(dataset)

    selected = training_keys(first)
    assert selected == training_keys(second)
    ordered_negatives = sorted(
        [
            row
            for row in make_overrepresented_training_rows()
            if row["split"] in {"train_a", "train_b"} and row["y"] == 0
        ],
        key=lambda row: (row["cutoff"], row["u"], row["v"]),
    )
    first_ten = {
        (row["split"], row["cutoff"], row["u"], row["v"])
        for row in ordered_negatives[:10]
    }
    selected_negatives = {
        (row["split"], row["cutoff"], row["u"], row["v"])
        for row in first.rows
        if row["split"] in {"train_a", "train_b"} and row["y"] == 0
    }
    assert selected_negatives != first_ten


def test_training_selection_is_independent_of_input_row_order():
    rows = make_overrepresented_training_rows()
    original = sample_training_negatives(make_dataset(rows))
    reordered = sample_training_negatives(make_dataset(list(reversed(rows))))

    assert training_keys(original) == training_keys(reordered)


def test_fewer_negatives_than_limit_are_all_kept():
    rows = [
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:z", 1),
        make_row("train_a", "2013-07-01T00:00:00Z", "dev:a", "dev:b", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:c", 0),
        make_row("train_b", "2014-01-01T00:00:00Z", "dev:a", "dev:d", 0),
    ]

    sampled = sample_training_negatives(make_dataset(rows))

    assert training_keys(sampled) == {
        (row["split"], row["cutoff"], row["u"], row["v"]) for row in rows
    }


def test_validation_and_test_rows_keep_contents_order_and_do_not_affect_sampling():
    rows = make_overrepresented_training_rows()
    dataset = make_dataset(rows)
    changed_rows = [
        {**row, "y": 1 - row["y"]} if row["split"] in {"validation", "test"} else row
        for row in rows
    ]

    sampled = sample_training_negatives(dataset)
    sampled_with_changed_holdouts = sample_training_negatives(make_dataset(changed_rows))

    assert training_keys(sampled) == training_keys(sampled_with_changed_holdouts)
    for split in ("validation", "test"):
        expected = [row for row in rows if row["split"] == split]
        actual = [row for row in sampled.rows if row["split"] == split]
        assert actual == expected


def test_output_orders_training_rows_by_period_and_key():
    rows = list(reversed(make_overrepresented_training_rows()))

    sampled = sample_training_negatives(make_dataset(rows))
    training_rows = [
        row for row in sampled.rows if row["split"] in {"train_a", "train_b"}
    ]

    assert [row["split"] for row in training_rows] == sorted(
        (row["split"] for row in training_rows),
        key=lambda split: ("train_a", "train_b").index(split),
    )
    for split in ("train_a", "train_b"):
        period_rows = [row for row in training_rows if row["split"] == split]
        assert [(row["cutoff"], row["u"], row["v"]) for row in period_rows] == sorted(
            (row["cutoff"], row["u"], row["v"]) for row in period_rows
        )


def test_quality_is_copied_and_sampling_counts_do_not_replace_full_candidate_counts():
    quality = {
        "periods": {
            "train_a": {"candidate_count": 7, "positive_count": 1, "negative_count": 6},
            "train_b": {"candidate_count": 7, "positive_count": 1, "negative_count": 6},
        },
        "label_class_status": "two_classes",
    }
    dataset = make_dataset(make_overrepresented_training_rows(), quality)
    original_quality = deepcopy(quality)

    sampled = sample_training_negatives(dataset)

    assert dataset.quality == original_quality
    assert sampled.quality["periods"] == original_quality["periods"]
    assert sampled.quality["sampling"] == {
        "seed": 42,
        "negative_sampling_ratio": 5,
        "training_class_counts_before": {"positive": 2, "negative": 12, "total": 14},
        "training_class_counts_after": {"positive": 2, "negative": 10, "total": 12},
        "selected_counts_by_split": {
            "train_a": {
                "positive": 1,
                "negative": sum(
                    row["split"] == "train_a" and row["y"] == 0
                    for row in sampled.rows
                ),
                "total": sum(row["split"] == "train_a" for row in sampled.rows),
            },
            "train_b": {
                "positive": 1,
                "negative": sum(
                    row["split"] == "train_b" and row["y"] == 0
                    for row in sampled.rows
                ),
                "total": sum(row["split"] == "train_b" for row in sampled.rows),
            },
        },
    }
    assert sampled.feature_columns == dataset.feature_columns


@pytest.mark.parametrize("rows", [[], [make_row("validation", "c", "dev:a", "dev:b", 1)]])
def test_empty_training_pool_is_rejected(rows):
    with pytest.raises(ValueError, match="training pool is empty"):
        sample_training_negatives(make_dataset(rows))


@pytest.mark.parametrize(
    "rows",
    [
        [make_row("train_a", "c", "dev:a", "dev:b", 1)],
        [make_row("train_b", "c", "dev:a", "dev:b", 0)],
    ],
)
def test_single_class_training_pool_is_rejected(rows):
    with pytest.raises(ValueError, match="both positive and negative classes"):
        sample_training_negatives(make_dataset(rows))


@pytest.mark.parametrize("label", [True, False, 2, -1, 1.0, None])
def test_invalid_training_labels_are_rejected(label):
    rows = [
        make_row("train_a", "c", "dev:a", "dev:b", 1),
        make_row("train_a", "c", "dev:a", "dev:c", label),
    ]

    with pytest.raises(ValueError, match="integer 0 or 1"):
        sample_training_negatives(make_dataset(rows))


def test_unknown_split_is_rejected():
    rows = [
        make_row("train_a", "c", "dev:a", "dev:b", 1),
        make_row("train_a", "c", "dev:a", "dev:c", 0),
        make_row("future", "c", "dev:d", "dev:e", 0),
    ]

    with pytest.raises(ValueError, match="split is unknown"):
        sample_training_negatives(make_dataset(rows))


def test_duplicate_cutoff_pair_key_is_rejected():
    row = make_row("train_a", "c", "dev:a", "dev:b", 1)

    with pytest.raises(ValueError, match="duplicates cutoff,u,v key"):
        sample_training_negatives(make_dataset([row, dict(row)]))


def test_input_rows_and_quality_are_not_mutated():
    dataset = make_dataset(
        make_overrepresented_training_rows(),
        {"periods": {"train_a": {"candidate_count": 12}}},
    )
    original = deepcopy(dataset)

    sample_training_negatives(dataset)

    assert dataset == original

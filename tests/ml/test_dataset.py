import json
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from contracts.types import FEATURE_COLUMNS, GraphSnapshot, Metadata
from devrescue.errors import ModuleNotReady
from devrescue.ml.candidates import generate_candidates
from devrescue.ml.dataset import (
    PreparedSplit,
    assemble_temporal_dataset,
    build_temporal_dataset,
)
from devrescue.ml.labels import LabelingError
from devrescue.ml.splits import SplitPeriod, validate_split_spec


def read_split_spec():
    path = Path(__file__).resolve().parents[2] / "config" / "splits.json"
    return json.loads(path.read_text(encoding="utf-8"))


def comment(commenter_id, author_id, created_at):
    return {
        "commenter_id": commenter_id,
        "author_id": author_id,
        "created_at": created_at,
    }


def make_snapshot(period: SplitPeriod, *, empty=False):
    social_nodes = () if empty else ("dev:a", "dev:b", "dev:c", "dev:d")
    social_edges = (
        ()
        if empty
        else (
            {"src": "dev:a", "dst": "dev:c", "weight": 1},
            {"src": "dev:b", "dst": "dev:c", "weight": 1},
        )
    )
    return GraphSnapshot(
        metadata=Metadata(
            run_id=f"run-{period.name}",
            source_manifest_hash=f"manifest-{period.name}",
            config_hash=f"config-{period.name}",
            analysis_cutoff=period.cutoff,
            purpose="ml",
            status="ok",
            window_start=period.feature_start,
            window_end=period.cutoff,
        ),
        social_nodes=social_nodes,
        social_edges=social_edges,
        technical_developers=(),
        modules=(),
        technical_edges=(),
    )


def make_prepared_splits(split_spec, *, empty=False):
    periods = validate_split_spec(split_spec)
    history = (
        frozenset()
        if empty
        else frozenset(
            {
                ("dev:a", "dev:c"),
                ("dev:b", "dev:c"),
                ("dev:a", "dev:d"),
            }
        )
    )
    return {
        period.name: PreparedSplit(
            snapshot=make_snapshot(period, empty=empty),
            history_social_pairs=history,
            comments=(),
            observed_until=period.label_end,
        )
        for period in periods
    }


def test_assembles_expected_rows_features_labels_and_metadata():
    split_spec = read_split_spec()
    periods = {period.name: period for period in validate_split_spec(split_spec)}
    prepared = make_prepared_splits(split_spec)
    prepared["train_a"] = replace(
        prepared["train_a"],
        comments=(comment("dev:a", "dev:b", periods["train_a"].cutoff),),
    )
    prepared["train_b"] = replace(
        prepared["train_b"],
        comments=(comment("dev:a", "dev:b", periods["train_b"].label_end),),
    )
    prepared["validation"] = replace(
        prepared["validation"],
        comments=(
            comment(
                "dev:b",
                "dev:a",
                periods["validation"].cutoff + timedelta(days=1),
            ),
        ),
    )

    dataset = assemble_temporal_dataset(split_spec, prepared)

    expected_pairs = [("dev:a", "dev:b"), ("dev:b", "dev:d"), ("dev:c", "dev:d")]
    assert dataset.feature_columns == FEATURE_COLUMNS
    assert [
        (row["split"], row["u"], row["v"])
        for row in dataset.rows
    ] == [
        (period_name, u, v)
        for period_name in ("train_a", "train_b", "validation", "test")
        for u, v in expected_pairs
    ]
    actual_features = [
        tuple(row[column] for column in FEATURE_COLUMNS)
        for row in dataset.rows[:3]
    ]
    expected_features = [
        (1, 1.0, 0, 0.0, 1 / 3, 1 / 3),
        (0, 0.0, 0, 0.0, 0.0, 1 / 3),
        (0, 0.0, 0, 0.0, 0.0, 2 / 3),
    ]
    for actual, expected in zip(actual_features, expected_features, strict=True):
        assert actual == pytest.approx(expected)
    assert [row["y"] for row in dataset.rows] == [
        1, 0, 0,
        0, 0, 0,
        1, 0, 0,
        0, 0, 0,
    ]
    assert all(
        tuple(row)
        == ("cutoff", "u", "v", *FEATURE_COLUMNS, "y", "split", "label_end")
        for row in dataset.rows
    )
    keys = [(row["cutoff"], row["u"], row["v"]) for row in dataset.rows]
    assert len(keys) == len(set(keys)) == 12
    assert dataset.rows[0]["cutoff"] == "2013-07-01T00:00:00Z"
    assert dataset.rows[0]["label_end"] == "2014-01-01T00:00:00Z"
    assert dataset.quality["periods"]["train_a"] == {
        "candidate_count": 3,
        "positive_count": 1,
        "negative_count": 2,
        "label_class_status": "two_classes",
        "observed_until": "2014-01-01T00:00:00Z",
        "metadata": {
            "run_id": "run-train_a",
            "source_manifest_hash": "manifest-train_a",
            "config_hash": "config-train_a",
            "schema_version": 3,
            "purpose": "ml",
            "status": "ok",
            "analysis_cutoff": "2013-07-01T00:00:00Z",
            "window_start": "2013-01-01T00:00:00Z",
            "window_end": "2013-07-01T00:00:00Z",
            "warnings": [],
        },
    }
    assert dataset.quality["label_class_status"] == "two_classes"


def test_target_comments_change_only_labels_and_label_counts():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)
    baseline = assemble_temporal_dataset(split_spec, prepared)
    train_a = prepared["train_a"]
    updated = dict(prepared)
    updated["train_a"] = replace(
        train_a,
        comments=(
            comment("dev:b", "dev:a", train_a.snapshot.metadata.analysis_cutoff),
            comment(
                "dev:a",
                "dev:new",
                train_a.snapshot.metadata.analysis_cutoff + timedelta(days=2),
            ),
        ),
    )

    relabeled = assemble_temporal_dataset(split_spec, updated)

    assert len(relabeled.rows) == len(baseline.rows)
    for before, after in zip(baseline.rows, relabeled.rows, strict=True):
        assert {key: value for key, value in before.items() if key != "y"} == {
            key: value for key, value in after.items() if key != "y"
        }
        assert after["y"] == int(
            (after["split"], after["u"], after["v"])
            == ("train_a", "dev:a", "dev:b")
        )
    for split_name in ("train_b", "validation", "test"):
        assert (
            relabeled.quality["periods"][split_name]
            == baseline.quality["periods"][split_name]
        )
    assert relabeled.quality["periods"]["train_a"]["candidate_count"] == 3
    assert relabeled.quality["periods"]["train_a"]["positive_count"] == 1
    assert relabeled.quality["periods"]["train_a"]["negative_count"] == 2
    assert relabeled.quality["periods"]["train_a"]["metadata"] == (
        baseline.quality["periods"]["train_a"]["metadata"]
    )


def test_historical_and_snapshot_edges_are_excluded_from_candidates():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)["train_a"]

    assert generate_candidates(
        prepared.snapshot, prepared.history_social_pairs
    ) == [
        ("dev:a", "dev:b"),
        ("dev:b", "dev:d"),
        ("dev:c", "dev:d"),
    ]


@pytest.mark.parametrize("period_change", ["missing", "extra"])
def test_prepared_periods_must_match_exactly(period_change):
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)
    if period_change == "missing":
        del prepared["train_a"]
    else:
        prepared["extra"] = prepared["train_a"]

    with pytest.raises(ValueError, match="missing periods|unexpected periods"):
        assemble_temporal_dataset(split_spec, prepared)


def test_snapshot_from_another_split_is_rejected():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)
    prepared["train_b"] = replace(
        prepared["train_b"],
        snapshot=prepared["train_a"].snapshot,
    )

    with pytest.raises(ValueError, match="snapshot time metadata"):
        assemble_temporal_dataset(split_spec, prepared)


def test_incomplete_horizon_fails_even_without_candidates():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec, empty=True)
    train_a = prepared["train_a"]
    prepared["train_a"] = replace(
        train_a,
        observed_until=train_a.observed_until - timedelta(microseconds=1),
    )

    with pytest.raises(LabelingError) as error:
        assemble_temporal_dataset(split_spec, prepared)

    assert error.value.error_code == "INCOMPLETE_HORIZON"


def test_empty_candidate_periods_are_preserved_with_zero_counts():
    split_spec = read_split_spec()

    dataset = assemble_temporal_dataset(
        split_spec,
        make_prepared_splits(split_spec, empty=True),
    )

    assert dataset.rows == ()
    assert dataset.quality["label_class_status"] == "no_candidates"
    assert dataset.quality["candidate_count"] == 0
    assert all(
        period["candidate_count"] == period["positive_count"] == period["negative_count"] == 0
        and period["label_class_status"] == "no_candidates"
        for period in dataset.quality["periods"].values()
    )


def test_single_class_dataset_is_reported_without_claiming_training_readiness():
    split_spec = read_split_spec()

    dataset = assemble_temporal_dataset(
        split_spec,
        make_prepared_splits(split_spec),
    )

    assert dataset.quality["label_class_status"] == "single_class"
    assert dataset.quality["positive_count"] == 0
    assert dataset.quality["negative_count"] == 12
    assert all(
        period["label_class_status"] == "single_class"
        for period in dataset.quality["periods"].values()
    )


def test_assembly_does_not_mutate_inputs():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)
    original_spec = deepcopy(split_spec)
    original_prepared = deepcopy(prepared)

    assemble_temporal_dataset(split_spec, prepared)

    assert split_spec == original_spec
    assert prepared == original_prepared


def test_repeated_assembly_with_positive_labels_is_identical():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)
    train_a = prepared["train_a"]
    prepared["train_a"] = replace(
        train_a,
        comments=(
            comment(
                "dev:b",
                "dev:a",
                train_a.snapshot.metadata.analysis_cutoff,
            ),
        ),
    )

    first = assemble_temporal_dataset(split_spec, prepared)
    second = assemble_temporal_dataset(split_spec, prepared)

    assert first.rows == second.rows
    assert first.quality == second.quality
    assert first.quality["positive_count"] > 0


def test_generator_comments_are_rejected():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)
    prepared["train_a"] = replace(
        prepared["train_a"],
        comments=(record for record in ()),
    )

    with pytest.raises(ValueError, match=r"\.comments must be a tuple"):
        assemble_temporal_dataset(split_spec, prepared)


def test_generator_history_pairs_are_rejected():
    split_spec = read_split_spec()
    prepared = make_prepared_splits(split_spec)
    prepared["train_a"] = replace(
        prepared["train_a"],
        history_social_pairs=(pair for pair in ()),
    )

    with pytest.raises(ValueError, match="history_social_pairs must be a frozenset"):
        assemble_temporal_dataset(split_spec, prepared)


def test_build_temporal_dataset_remains_not_ready():
    with pytest.raises(ModuleNotReady):
        build_temporal_dataset(None, {})

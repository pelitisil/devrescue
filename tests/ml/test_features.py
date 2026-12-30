import math
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from contracts.types import FEATURE_COLUMNS, GraphSnapshot, Metadata
from devrescue.ml.features import compute_pair_features


def make_snapshot(
    *,
    social_nodes=(),
    social_edges=(),
    technical_developers=(),
    modules=(),
    technical_edges=(),
    status="ok",
    analysis_cutoff=datetime(2020, 7, 1, tzinfo=timezone.utc),
    window_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
    window_end=datetime(2020, 7, 1, tzinfo=timezone.utc),
):
    return GraphSnapshot(
        metadata=Metadata(
            run_id="synthetic",
            source_manifest_hash="synthetic",
            config_hash="synthetic",
            analysis_cutoff=analysis_cutoff,
            purpose="ml",
            status=status,
            window_start=window_start,
            window_end=window_end,
        ),
        social_nodes=tuple(social_nodes),
        social_edges=tuple(social_edges),
        technical_developers=tuple(technical_developers),
        modules=tuple(modules),
        technical_edges=tuple(technical_edges),
    )


def test_all_six_features_match_hand_calculated_snapshot():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b", "dev:c", "dev:e"),
        social_edges=(
            {"src": "dev:a", "dst": "dev:c", "weight": 1},
            {"src": "dev:c", "dst": "dev:a", "weight": 1},
            {"src": "dev:b", "dst": "dev:c", "weight": 1},
            {"src": "dev:a", "dst": "dev:e", "weight": 1},
        ),
        technical_developers=("dev:a", "dev:b", "dev:d"),
        modules=("module:one", "module:two", "module:three"),
        technical_edges=(
            {"developer_id": "dev:a", "module_id": "module:one", "weight": 3},
            {"developer_id": "dev:a", "module_id": "module:two", "weight": 4},
            {"developer_id": "dev:b", "module_id": "module:one", "weight": 4},
            {"developer_id": "dev:b", "module_id": "module:two", "weight": 3},
            {"developer_id": "dev:d", "module_id": "module:three", "weight": 1},
        ),
    )

    features = compute_pair_features(snapshot, ("dev:a", "dev:b"))

    assert tuple(features) == FEATURE_COLUMNS
    assert features == pytest.approx(
        {
            "common_neighbors": 1,
            "jaccard": 0.5,
            "common_modules": 2,
            "technical_cosine": 0.96,
            "degree_min": 0.25,
            "degree_max": 0.5,
        }
    )


def test_reversed_pair_has_identical_features():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b", "dev:c"),
        social_edges=(
            {"src": "dev:a", "dst": "dev:c", "weight": 1},
            {"src": "dev:b", "dst": "dev:c", "weight": 1},
        ),
    )

    assert compute_pair_features(snapshot, ("dev:a", "dev:b")) == compute_pair_features(
        snapshot, ("dev:b", "dev:a")
    )


def test_empty_neighborhood_and_zero_norm_return_zero_similarity_features():
    snapshot = make_snapshot(social_nodes=("dev:a", "dev:b"))

    features = compute_pair_features(snapshot, ("dev:a", "dev:b"))

    assert features["common_neighbors"] == 0
    assert features["jaccard"] == 0
    assert features["common_modules"] == 0
    assert features["technical_cosine"] == 0


def test_technical_only_developer_is_in_degree_denominator():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b", "dev:c"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 1},),
        technical_developers=("dev:technical",),
        modules=("module:one",),
        technical_edges=(
            {
                "developer_id": "dev:technical",
                "module_id": "module:one",
                "weight": 1,
            },
        ),
    )

    features = compute_pair_features(snapshot, ("dev:a", "dev:b"))

    assert features["degree_min"] == pytest.approx(1 / 3)
    assert features["degree_max"] == pytest.approx(1 / 3)


def test_feature_computation_does_not_mutate_snapshot():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 2},),
    )
    original_snapshot = deepcopy(snapshot)

    compute_pair_features(snapshot, ("dev:a", "dev:b"))

    assert snapshot == original_snapshot


def test_pair_outside_u6_is_rejected():
    snapshot = make_snapshot(social_nodes=("dev:a", "dev:b"))

    with pytest.raises(ValueError, match="U6"):
        compute_pair_features(snapshot, ("dev:a", "dev:future"))


def test_ok_and_partial_snapshots_produce_identical_features():
    graph = {
        "social_nodes": ("dev:a", "dev:b", "dev:c"),
        "social_edges": (
            {"src": "dev:a", "dst": "dev:c", "weight": 1},
            {"src": "dev:b", "dst": "dev:c", "weight": 1},
        ),
    }
    complete = make_snapshot(**graph)
    partial = make_snapshot(**graph, status="partial")

    assert compute_pair_features(complete, ("dev:a", "dev:b")) == compute_pair_features(
        partial, ("dev:a", "dev:b")
    )


def test_partial_snapshot_still_rejects_bad_time_and_graph():
    bad_time = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        status="partial",
        window_start=datetime(2020, 1, 2, tzinfo=timezone.utc),
    )
    with pytest.raises(ValueError, match="six calendar months"):
        compute_pair_features(bad_time, ("dev:a", "dev:b"))

    bad_graph = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:missing", "weight": 1},),
        status="partial",
    )
    with pytest.raises(ValueError, match="endpoints"):
        compute_pair_features(bad_graph, ("dev:a", "dev:b"))


@pytest.mark.parametrize("status", ["error", "unsupported", "unknown"])
def test_non_ml_statuses_are_rejected(status):
    snapshot = make_snapshot(social_nodes=("dev:a", "dev:b"), status=status)

    with pytest.raises(ValueError, match="status must be 'ok' or 'partial'"):
        compute_pair_features(snapshot, ("dev:a", "dev:b"))


@pytest.mark.parametrize(
    ("edge_kind", "weight"),
    [
        ("social", True),
        ("social", 0),
        ("social", -1),
        ("social", 1.5),
        ("social", math.inf),
        ("social", -math.inf),
        ("social", math.nan),
        ("technical", True),
        ("technical", 0),
        ("technical", -1),
        ("technical", 1.5),
        ("technical", math.inf),
        ("technical", -math.inf),
        ("technical", math.nan),
    ],
)
def test_invalid_edge_weights_are_rejected_for_features(edge_kind, weight):
    if edge_kind == "social":
        snapshot = make_snapshot(
            social_nodes=("dev:a", "dev:b"),
            social_edges=({"src": "dev:a", "dst": "dev:b", "weight": weight},),
        )
    else:
        snapshot = make_snapshot(
            technical_developers=("dev:a",),
            modules=("module:one",),
            technical_edges=(
                {"developer_id": "dev:a", "module_id": "module:one", "weight": weight},
            ),
        )

    with pytest.raises(ValueError, match="finite positive integer count"):
        compute_pair_features(snapshot, ("dev:a", "dev:b"))


def test_integer_valued_float_technical_weight_is_accepted():
    snapshot = make_snapshot(
        technical_developers=("dev:a", "dev:b"),
        modules=("module:one",),
        technical_edges=(
            {"developer_id": "dev:a", "module_id": "module:one", "weight": 1.0},
            {"developer_id": "dev:b", "module_id": "module:one", "weight": 2.0},
        ),
    )

    features = compute_pair_features(snapshot, ("dev:a", "dev:b"))

    assert features["technical_cosine"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("metadata_changes", "message"),
    [
        ({"window_start": None}, "window_start"),
        ({"window_end": None}, "window_end"),
        (
            {"window_start": datetime(2020, 1, 2, tzinfo=timezone.utc)},
            "six calendar months",
        ),
        (
            {"window_end": datetime(2020, 6, 30, tzinfo=timezone.utc)},
            "window_end",
        ),
        (
            {"analysis_cutoff": datetime(2020, 7, 1)},
            "analysis_cutoff",
        ),
        (
            {
                "window_start": datetime(
                    2020, 1, 1, tzinfo=timezone(timedelta(hours=1))
                )
            },
            "window_start",
        ),
    ],
)
def test_incomplete_or_inconsistent_time_metadata_is_rejected(
    metadata_changes, message
):
    snapshot = make_snapshot(**metadata_changes)

    with pytest.raises(ValueError, match=message):
        compute_pair_features(snapshot, ("dev:a", "dev:b"))

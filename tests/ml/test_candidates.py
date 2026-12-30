import math
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from contracts.types import GraphSnapshot, Metadata
from devrescue.ml.candidates import generate_candidates
from devrescue.ml.features import compute_pair_features


def make_snapshot(
    *,
    social_nodes=(),
    social_edges=(),
    technical_developers=(),
    modules=(),
    technical_edges=(),
    purpose="ml",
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
            purpose=purpose,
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


@pytest.mark.parametrize("version", [3.0, "3", True, False, None, 2, 4])
@pytest.mark.parametrize("operation", [generate_candidates, compute_pair_features])
def test_snapshot_schema_version_requires_integer_three(version, operation):
    pair = ("dev:a", "dev:b")
    snapshot = make_snapshot(social_nodes=pair)
    snapshot = replace(snapshot, metadata=replace(snapshot.metadata, schema_version=version))
    with pytest.raises(ValueError, match="snapshot.metadata.schema_version"):
        operation(snapshot, pair if operation is compute_pair_features else [])


def test_old_tie_is_excluded_independent_of_pair_direction():
    snapshot = make_snapshot(social_nodes=("dev:a", "dev:b", "dev:c"))

    from_forward = generate_candidates(snapshot, [("dev:a", "dev:b")])
    from_reverse = generate_candidates(snapshot, [("dev:b", "dev:a")])

    assert from_forward == from_reverse == [
        ("dev:a", "dev:c"),
        ("dev:b", "dev:c"),
    ]


def test_snapshot_social_edge_requires_matching_history_pair():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 1},),
    )

    with pytest.raises(ValueError, match="missing the current social edge"):
        generate_candidates(snapshot, [])


def test_snapshot_social_edge_accepts_reversed_history_pair():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b", "dev:c"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 1},),
    )

    assert generate_candidates(snapshot, [("dev:b", "dev:a")]) == [
        ("dev:a", "dev:c"),
        ("dev:b", "dev:c"),
    ]


def test_candidates_are_canonical_unique_sorted_and_deterministic():
    snapshot = make_snapshot(social_nodes=("dev:c", "dev:a", "dev:b"))

    first = generate_candidates(snapshot, [])
    second = generate_candidates(snapshot, [])

    assert first == second == [
        ("dev:a", "dev:b"),
        ("dev:a", "dev:c"),
        ("dev:b", "dev:c"),
    ]
    assert len(first) == len(set(first))
    assert all(u < v for u, v in first)


@pytest.mark.parametrize(
    "snapshot",
    [
        make_snapshot(),
        make_snapshot(social_nodes=("dev:only",)),
    ],
)
def test_zero_or_one_developer_has_no_candidates(snapshot):
    assert generate_candidates(snapshot, []) == []


def test_technical_only_developer_is_in_u6():
    snapshot = make_snapshot(
        social_nodes=("dev:social",),
        technical_developers=("dev:technical",),
        modules=("module:core",),
        technical_edges=(
            {"developer_id": "dev:technical", "module_id": "module:core", "weight": 1},
        ),
    )

    assert generate_candidates(snapshot, []) == [("dev:social", "dev:technical")]


def test_candidate_generation_does_not_mutate_inputs():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 2},),
    )
    history = [("dev:b", "dev:a")]
    original_snapshot = deepcopy(snapshot)
    original_history = deepcopy(history)

    assert generate_candidates(snapshot, history) == []
    assert snapshot == original_snapshot
    assert history == original_history


def test_ok_and_partial_snapshots_produce_identical_candidates():
    observed_graph = {
        "social_nodes": ("dev:a", "dev:b", "dev:c"),
        "social_edges": ({"src": "dev:a", "dst": "dev:b", "weight": 1},),
    }

    complete = make_snapshot(**observed_graph)
    partial = make_snapshot(**observed_graph, status="partial")

    assert generate_candidates(complete, [("dev:a", "dev:b")]) == generate_candidates(
        partial, [("dev:a", "dev:b")]
    )


def test_partial_snapshot_still_rejects_bad_time_graph_and_missing_history():
    bad_time = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        status="partial",
        window_start=datetime(2020, 1, 2, tzinfo=timezone.utc),
    )
    with pytest.raises(ValueError, match="six calendar months"):
        generate_candidates(bad_time, [])

    bad_graph = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:missing", "weight": 1},),
        status="partial",
    )
    with pytest.raises(ValueError, match="endpoints"):
        generate_candidates(bad_graph, [])

    missing_history = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 1},),
        status="partial",
    )
    with pytest.raises(ValueError, match="missing the current social edge"):
        generate_candidates(missing_history, [])


@pytest.mark.parametrize("status", ["error", "unsupported", "unknown"])
def test_non_ml_statuses_are_rejected(status):
    snapshot = make_snapshot(social_nodes=("dev:a", "dev:b"), status=status)

    with pytest.raises(ValueError, match="status must be 'ok' or 'partial'"):
        generate_candidates(snapshot, [])


def test_incompatible_snapshot_fails_explicitly():
    snapshot = make_snapshot(social_nodes=("dev:a",), purpose="historical")

    with pytest.raises(ValueError, match="purpose"):
        generate_candidates(snapshot, [])


def test_edge_endpoint_outside_snapshot_fails_explicitly():
    snapshot = make_snapshot(
        social_nodes=("dev:a",),
        social_edges=({"src": "dev:a", "dst": "dev:missing", "weight": 1},),
    )

    with pytest.raises(ValueError, match="endpoints"):
        generate_candidates(snapshot, [])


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
def test_non_positive_non_integer_or_non_finite_edge_weights_are_rejected(
    edge_kind, weight
):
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
        generate_candidates(snapshot, [])


def test_integer_valued_float_edge_weights_are_accepted():
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 1.0},),
    )

    assert generate_candidates(snapshot, [("dev:b", "dev:a")]) == []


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
def test_incomplete_or_inconsistent_time_metadata_is_rejected(metadata_changes, message):
    snapshot = make_snapshot(**metadata_changes)

    with pytest.raises(ValueError, match=message):
        generate_candidates(snapshot, [])

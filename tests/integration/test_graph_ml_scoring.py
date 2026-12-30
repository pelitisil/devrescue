from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from sklearn.ensemble import RandomForestClassifier

from contracts.types import (
    FEATURE_COLUMNS,
    SCHEMA_VERSION,
    AnalysisContext,
    AsOfEventBundle,
    Metadata,
    ModelBundle,
)
from devrescue.graphs.builders import build_snapshot
from devrescue.ml.candidates import generate_candidates
from devrescue.ml.features import compute_pair_features
from devrescue.ml.scoring import score_pairs
from devrescue.ml.splits import canonical_split_periods

UTC = timezone.utc
SYNTHETIC_IDENTITY_PROVENANCE = {
    "identity_policy": "strict_historical",
    "sha_reference_version": None,
    "sha_reference_manifest_hash": None,
    "sha_observed_on": None,
}
CUTOFF = datetime(2015, 1, 1, tzinfo=UTC)
F6_START = datetime(2014, 7, 1, tzinfo=UTC)
R12_START = datetime(2014, 1, 1, tzinfo=UTC)
LATER_CUTOFF = datetime(2015, 7, 1, tzinfo=UTC)


def _comment(event_id, commenter, author, created_at):
    return {
        "event_id": event_id,
        "commenter_id": commenter,
        "author_id": author,
        "created_at": created_at,
    }


def _contribution(sha, developer, module, committed_at):
    return {
        "commit_sha": sha,
        "developer_id": developer,
        "module_id": module,
        "committed_at": committed_at,
        "has_main": True,
        "has_test": False,
    }


def _asof_bundle():
    comments = (
        _comment("old-ab", "dev:a", "dev:b", F6_START - timedelta(days=1)),
        _comment("start-ac", "dev:a", "dev:c", F6_START),
        _comment("inside-bc", "dev:b", "dev:c", F6_START + timedelta(days=1)),
        _comment("at-cutoff-future", "dev:future", "dev:d", CUTOFF),
    )
    contributions = (
        _contribution("a-core-start", "dev:a", "module:core", F6_START),
        _contribution("a-core-later", "dev:a", "module:core", F6_START + timedelta(days=2)),
        _contribution("a-ui", "dev:a", "module:ui", F6_START + timedelta(days=3)),
        _contribution("b-core", "dev:b", "module:core", F6_START + timedelta(days=4)),
        _contribution("c-ui", "dev:c", "module:ui", F6_START + timedelta(days=5)),
        _contribution("d-core", "dev:d", "module:core", F6_START + timedelta(days=6)),
        _contribution("d-ui", "dev:d", "module:ui", F6_START + timedelta(days=7)),
        _contribution(
            "old-contribution",
            "dev:old",
            "module:legacy",
            R12_START + timedelta(days=1),
        ),
        _contribution("at-cutoff-future", "dev:future", "module:future", CUTOFF),
    )
    return AsOfEventBundle(
        metadata=Metadata(
            run_id="synthetic-graph-ml",
            source_manifest_hash="synthetic",
            config_hash="synthetic",
            analysis_cutoff=CUTOFF,
            purpose="asof",
            status="ok",
        ),
        developers=tuple(
            {"developer_id": developer}
            for developer in ("dev:a", "dev:b", "dev:c", "dev:d")
        ),
        comments=comments,
        contributions=contributions,
        module_map=(),
        quality={"coverage_complete": True},
    )


def _graph_tables(snapshot):
    return (
        snapshot.social_nodes,
        snapshot.social_edges,
        snapshot.technical_developers,
        snapshot.modules,
        snapshot.technical_edges,
    )


def _model_bundle(feature_vectors):
    model = RandomForestClassifier(
        n_estimators=16,
        max_features=None,
        bootstrap=False,
        random_state=42,
    )
    model.fit(
        [feature_vectors[("dev:a", "dev:d")],
         feature_vectors[("dev:b", "dev:d")],
         feature_vectors[("dev:c", "dev:d")]],
        [1, 0, 0],
    )
    periods = {
        period.name: {
            "feature_start": period.feature_start.isoformat().replace("+00:00", "Z"),
            "cutoff": period.cutoff.isoformat().replace("+00:00", "Z"),
            "label_end": period.label_end.isoformat().replace("+00:00", "Z"),
        }
        for period in canonical_split_periods()
    }
    return ModelBundle(
        model=model,
        model_id="synthetic-integration-rf",
        feature_columns=FEATURE_COLUMNS,
        feature_schema_version=SCHEMA_VERSION,
        model_card={
            "feature_columns": list(FEATURE_COLUMNS),
            "feature_schema_version": SCHEMA_VERSION,
            "final_refit_periods": ["train_a", "train_b", "validation"],
            "periods": periods,
            "identity_provenance": dict(SYNTHETIC_IDENTITY_PROVENANCE),
        },
        evaluation={},
        artifact_paths={},
    )


def test_real_graph_snapshots_flow_through_ml_candidates_features_and_scoring():
    asof = _asof_bundle()
    historical = build_snapshot(asof, None, CUTOFF, "historical")
    ml_snapshot = build_snapshot(asof, F6_START, CUTOFF, "ml")
    technical_active = build_snapshot(asof, R12_START, CUTOFF, "technical_active")

    assert historical.metadata.status == ml_snapshot.metadata.status == "ok"
    assert historical.metadata.analysis_cutoff == ml_snapshot.metadata.analysis_cutoff == CUTOFF
    assert ml_snapshot.metadata.window_start == F6_START
    assert ml_snapshot.metadata.window_end == CUTOFF
    assert technical_active.metadata.window_start == R12_START
    assert technical_active.metadata.window_end == CUTOFF

    historical_pairs = frozenset(
        tuple(sorted((edge["src"], edge["dst"])))
        for edge in historical.social_edges
    )
    assert ("dev:a", "dev:b") in historical_pairs
    assert ("dev:a", "dev:b") not in {
        tuple(sorted((edge["src"], edge["dst"])))
        for edge in ml_snapshot.social_edges
    }
    assert ("dev:a", "dev:c") in {
        (edge["src"], edge["dst"]) for edge in ml_snapshot.social_edges
    }
    assert any(
        edge["weight"] == 2
        for edge in ml_snapshot.technical_edges
        if edge["developer_id"] == "dev:a" and edge["module_id"] == "module:core"
    )
    assert "dev:future" not in historical.social_nodes
    assert "dev:future" not in ml_snapshot.social_nodes
    assert "dev:future" not in ml_snapshot.technical_developers
    assert "dev:old" in technical_active.technical_developers
    assert "dev:old" not in ml_snapshot.technical_developers

    candidates = generate_candidates(ml_snapshot, historical_pairs)
    assert candidates == [
        ("dev:a", "dev:d"),
        ("dev:b", "dev:d"),
        ("dev:c", "dev:d"),
    ]
    assert "dev:d" in ml_snapshot.social_nodes
    assert not any(
        "dev:d" in (edge["src"], edge["dst"])
        for edge in ml_snapshot.social_edges
    )

    expected_vectors = {
        ("dev:a", "dev:d"): [0, 0, 2, 0.9486832980505138, 0, 1 / 3],
        ("dev:b", "dev:d"): [0, 0, 1, 0.7071067811865475, 0, 1 / 3],
        ("dev:c", "dev:d"): [0, 0, 1, 0.7071067811865475, 0, 2 / 3],
    }
    for pair, expected in expected_vectors.items():
        features = compute_pair_features(ml_snapshot, pair)
        assert tuple(features) == FEATURE_COLUMNS
        assert [features[column] for column in FEATURE_COLUMNS] == pytest.approx(expected)

    bundle = _model_bundle(expected_vectors)
    final_refit_label_ends = [
        datetime.fromisoformat(
            bundle.model_card["periods"][period]["label_end"].replace("Z", "+00:00")
        )
        for period in bundle.model_card["final_refit_periods"]
    ]
    assert max(final_refit_label_ends) <= CUTOFF

    context = AnalysisContext(
        metadata=Metadata(
            run_id="synthetic-analysis",
            source_manifest_hash="synthetic",
            config_hash="synthetic",
            analysis_cutoff=CUTOFF,
            purpose="analysis",
            status="ok",
        ),
        historical_snapshot=historical,
        technical_active_snapshot=technical_active,
        ml_snapshot=ml_snapshot,
        history_social_pairs=historical_pairs,
        quality={
            "coverage_complete": True,
            "identity_provenance": dict(SYNTHETIC_IDENTITY_PROVENANCE),
        },
        model_info={"model_id": bundle.model_id},
    )
    requested_pairs = [("dev:a", "dev:b"), *candidates]
    results = score_pairs(context, requested_pairs, bundle)
    positive_index = list(bundle.model.classes_).index(1)
    expected_scores = bundle.model.predict_proba(
        [expected_vectors[pair] for pair in candidates]
    )[:, positive_index]

    assert results[0].score is None
    assert results[0].eligible is False
    assert "historical" in results[0].reason
    assert [(result.u, result.v) for result in results[1:]] == candidates
    assert [result.score for result in results[1:]] == pytest.approx(expected_scores)
    assert all(result.score_type == "rf_uncalibrated" for result in results[1:])


def test_future_events_do_not_change_past_candidates_or_features():
    source = _asof_bundle()
    baseline = replace(
        source,
        comments=tuple(row for row in source.comments if row["created_at"] < CUTOFF),
        contributions=tuple(
            row for row in source.contributions if row["committed_at"] < CUTOFF
        ),
    )
    assert all(row["created_at"] < CUTOFF for row in baseline.comments)
    assert all(row["committed_at"] < CUTOFF for row in baseline.contributions)

    future_comments = (
        _comment("at-cutoff-active-pair", "dev:a", "dev:d", CUTOFF),
        _comment(
            "after-cutoff-new-developer",
            "dev:new",
            "dev:a",
            CUTOFF + timedelta(days=1),
        ),
    )
    future_contributions = (
        _contribution("at-cutoff-new-module", "dev:new", "module:future", CUTOFF),
        _contribution(
            "after-cutoff-active-contributor",
            "dev:d",
            "module:future",
            CUTOFF + timedelta(days=2),
        ),
    )
    with_future = replace(
        baseline,
        developers=baseline.developers + ({"developer_id": "dev:new"},),
        comments=baseline.comments + future_comments,
        contributions=baseline.contributions + future_contributions,
    )

    baseline_historical = build_snapshot(baseline, None, CUTOFF, "historical")
    future_historical = build_snapshot(with_future, None, CUTOFF, "historical")
    baseline_ml = build_snapshot(baseline, F6_START, CUTOFF, "ml")
    future_ml = build_snapshot(with_future, F6_START, CUTOFF, "ml")

    assert _graph_tables(baseline_historical) == _graph_tables(future_historical)
    assert _graph_tables(baseline_ml) == _graph_tables(future_ml)
    assert "dev:new" not in future_historical.social_nodes
    assert "dev:new" not in future_ml.social_nodes
    assert "dev:new" not in future_ml.technical_developers
    assert "module:future" not in future_ml.modules

    baseline_history = frozenset(
        tuple(sorted((edge["src"], edge["dst"])))
        for edge in baseline_historical.social_edges
    )
    future_history = frozenset(
        tuple(sorted((edge["src"], edge["dst"])))
        for edge in future_historical.social_edges
    )
    baseline_candidates = generate_candidates(baseline_ml, baseline_history)
    future_candidates = generate_candidates(future_ml, future_history)
    assert baseline_history == future_history
    assert baseline_candidates
    assert baseline_candidates == future_candidates

    baseline_vectors = []
    for pair in baseline_candidates:
        features = compute_pair_features(baseline_ml, pair)
        baseline_vectors.append(
            (pair, tuple(features[column] for column in FEATURE_COLUMNS))
        )
    baseline_vectors = tuple(baseline_vectors)

    future_vectors = []
    for pair in future_candidates:
        features = compute_pair_features(future_ml, pair)
        future_vectors.append((pair, tuple(features[column] for column in FEATURE_COLUMNS)))
    future_vectors = tuple(future_vectors)
    assert baseline_vectors == future_vectors

    later_baseline = replace(
        baseline,
        metadata=replace(baseline.metadata, analysis_cutoff=LATER_CUTOFF),
    )
    later_with_future = replace(
        with_future,
        metadata=replace(with_future.metadata, analysis_cutoff=LATER_CUTOFF),
    )
    later_f6_start = datetime(2015, 1, 1, tzinfo=UTC)
    later_baseline_historical = build_snapshot(
        later_baseline, None, LATER_CUTOFF, "historical"
    )
    later_future_historical = build_snapshot(
        later_with_future, None, LATER_CUTOFF, "historical"
    )
    later_baseline_ml = build_snapshot(
        later_baseline, later_f6_start, LATER_CUTOFF, "ml"
    )
    later_future_ml = build_snapshot(
        later_with_future, later_f6_start, LATER_CUTOFF, "ml"
    )

    assert _graph_tables(later_baseline_historical) != _graph_tables(
        later_future_historical
    )
    assert _graph_tables(later_baseline_ml) != _graph_tables(later_future_ml)
    assert "dev:new" not in later_baseline_ml.technical_developers
    assert "dev:new" in later_future_ml.technical_developers
    assert "module:future" not in later_baseline_ml.modules
    assert "module:future" in later_future_ml.modules
    assert (
        "dev:a",
        "dev:d",
    ) in {
        (edge["src"], edge["dst"])
        for edge in later_future_ml.social_edges
    }

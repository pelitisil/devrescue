from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from contracts.types import (
    FEATURE_COLUMNS,
    SCHEMA_VERSION,
    AnalysisContext,
    GraphSnapshot,
    Metadata,
    ModelBundle,
)
from devrescue.ml import scoring
from devrescue.ml.features import compute_pair_features
from devrescue.ml.scoring import score_pairs
from devrescue.ml.splits import canonical_split_periods

SYNTHETIC_IDENTITY_PROVENANCE = {
    "identity_policy": "strict_historical",
    "sha_reference_version": None,
    "sha_reference_manifest_hash": None,
    "sha_observed_on": None,
}
SYNTHETIC_RETROSPECTIVE_PROVENANCE = {
    "identity_policy": "retrospective_sha_standardization",
    "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
    "sha_reference_manifest_hash": "7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852",
    "sha_observed_on": "2026-12-06",
}


def make_snapshot(
    *,
    cutoff=datetime(2015, 1, 1, tzinfo=timezone.utc),
    status="ok",
    window_start=None,
    social_nodes=("dev:a", "dev:b", "dev:c"),
    social_edges=(),
    technical_developers=(),
    modules=(),
    technical_edges=(),
):
    month = cutoff.month - 6
    year = cutoff.year
    if month <= 0:
        month += 12
        year -= 1
    if cutoff.day > 28 and month in (2, 4, 6, 9, 11):
        day = 30 if month != 2 else 28
    else:
        day = cutoff.day
    if window_start is None:
        window_start = cutoff.replace(year=year, month=month, day=day)
    return GraphSnapshot(
        metadata=Metadata(
            run_id="synthetic",
            source_manifest_hash="synthetic",
            config_hash="synthetic",
            analysis_cutoff=cutoff,
            purpose="ml",
            status=status,
            window_start=window_start,
            window_end=cutoff,
        ),
        social_nodes=tuple(social_nodes),
        social_edges=tuple(social_edges),
        technical_developers=tuple(technical_developers),
        modules=tuple(modules),
        technical_edges=tuple(technical_edges),
    )


def make_context(
    snapshot=None,
    *,
    status="ok",
    history_social_pairs=(),
    quality=None,
    warnings=(),
):
    snapshot = snapshot or make_snapshot()
    return AnalysisContext(
        metadata=Metadata(
            run_id="synthetic-context",
            source_manifest_hash="synthetic",
            config_hash="synthetic",
            analysis_cutoff=snapshot.metadata.analysis_cutoff,
            purpose="analysis",
            status=status,
            warnings=warnings,
        ),
        historical_snapshot=snapshot,
        technical_active_snapshot=snapshot,
        ml_snapshot=snapshot,
        history_social_pairs=frozenset(history_social_pairs),
        quality=quality
        if quality is not None
        else {"identity_provenance": deepcopy(SYNTHETIC_IDENTITY_PROVENANCE)},
        model_info={},
    )


def make_bundle(model=None, *, card_changes=None, columns=FEATURE_COLUMNS, schema=SCHEMA_VERSION):
    if model is None:
        model = RandomForestClassifier(n_estimators=7, random_state=42)
        model.fit(
            [
                [0.0, 0.1, 0.2, 0.3, 0.4, 0.5],
                [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
                [0.8, 0.7, 0.6, 0.5, 0.4, 0.3],
                [0.9, 0.8, 0.7, 0.6, 0.5, 0.4],
            ],
            [0, 0, 1, 1],
        )
    periods = {
        period.name: {
            "feature_start": period.feature_start.isoformat().replace("+00:00", "Z"),
            "cutoff": period.cutoff.isoformat().replace("+00:00", "Z"),
            "label_end": period.label_end.isoformat().replace("+00:00", "Z"),
        }
        for period in canonical_split_periods()
    }
    card = {
        "periods": periods,
        "final_refit_periods": ["train_a", "train_b", "validation"],
        "feature_columns": list(columns),
        "feature_schema_version": schema,
        "identity_provenance": deepcopy(SYNTHETIC_IDENTITY_PROVENANCE),
    }
    card.update(card_changes or {})
    return ModelBundle(
        model=model,
        model_id="synthetic-rf",
        feature_columns=columns,
        feature_schema_version=schema,
        model_card=card,
        evaluation={},
        artifact_paths={},
    )


def test_real_random_forest_scores_match_direct_positive_probabilities(monkeypatch):
    snapshot = make_snapshot(
        social_nodes=("dev:a", "dev:b", "dev:c", "dev:d"),
        social_edges=(
            {"src": "dev:a", "dst": "dev:c", "weight": 1},
            {"src": "dev:c", "dst": "dev:a", "weight": 1},
            {"src": "dev:b", "dst": "dev:c", "weight": 1},
            {"src": "dev:c", "dst": "dev:b", "weight": 1},
            {"src": "dev:c", "dst": "dev:d", "weight": 1},
            {"src": "dev:d", "dst": "dev:c", "weight": 1},
        ),
        technical_developers=("dev:a", "dev:b", "dev:d", "dev:e"),
        modules=("module:core", "module:docs", "module:ui"),
        technical_edges=(
            {"developer_id": "dev:a", "module_id": "module:core", "weight": 2},
            {"developer_id": "dev:a", "module_id": "module:ui", "weight": 1},
            {"developer_id": "dev:b", "module_id": "module:core", "weight": 1},
            {"developer_id": "dev:d", "module_id": "module:core", "weight": 2},
            {"developer_id": "dev:d", "module_id": "module:docs", "weight": 3},
            {"developer_id": "dev:e", "module_id": "module:docs", "weight": 1},
        ),
    )
    context = make_context(
        snapshot,
        history_social_pairs=(
            ("dev:a", "dev:c"),
            ("dev:b", "dev:c"),
            ("dev:c", "dev:d"),
            ("dev:a", "dev:d"),
        ),
    )
    expected_vectors = {
        ("dev:a", "dev:b"): [1, 1, 1, 0.8944271909999159, 0.25, 0.25],
        ("dev:b", "dev:d"): [1, 1, 1, 0.5547001962252291, 0.25, 0.25],
    }
    for pair, expected in expected_vectors.items():
        computed = compute_pair_features(snapshot, pair)
        assert [computed[column] for column in FEATURE_COLUMNS] == pytest.approx(expected)

    training_vectors = [
        expected_vectors[("dev:a", "dev:b")],
        expected_vectors[("dev:a", "dev:b")],
        expected_vectors[("dev:b", "dev:d")],
        expected_vectors[("dev:b", "dev:d")],
    ]
    rf = RandomForestClassifier(
        n_estimators=10,
        max_features=None,
        bootstrap=False,
        random_state=42,
    ).fit(training_vectors, [1, 1, 0, 0])
    model = make_bundle(rf)
    positive_index = list(rf.classes_).index(1)
    expected_scores = rf.predict_proba(list(expected_vectors.values()))[:, positive_index]
    assert expected_scores[0] != expected_scores[1]

    feature_calls = []
    original_compute = scoring.compute_pair_features

    def spy_compute(snapshot_arg, pair):
        feature_calls.append(pair)
        return original_compute(snapshot_arg, pair)

    monkeypatch.setattr(scoring, "compute_pair_features", spy_compute)
    pairs = [
        ("dev:b", "dev:a"),
        ("dev:a", "dev:d"),
        ("dev:b", "dev:d"),
        ("dev:a", "dev:outside"),
        ("dev:a", "dev:b"),
        ("dev:d", "dev:b"),
    ]
    results = score_pairs(context, pairs, model)

    assert feature_calls == [("dev:a", "dev:b"), ("dev:b", "dev:d")]
    assert [(result.u, result.v) for result in results] == [
        ("dev:a", "dev:b"),
        ("dev:a", "dev:d"),
        ("dev:b", "dev:d"),
        ("dev:a", "dev:outside"),
        ("dev:a", "dev:b"),
        ("dev:b", "dev:d"),
    ]
    assert [results[index].score for index in (0, 2)] == pytest.approx(expected_scores)
    assert results[0].score == results[4].score
    assert results[2].score == results[5].score
    assert [result.eligible for result in results] == [
        True,
        False,
        True,
        False,
        True,
        True,
    ]
    assert results[1].score is None and "historical" in results[1].reason
    assert results[3].score is None and "U6" in results[3].reason
    assert all(result.score_type == "rf_uncalibrated" for result in (results[0], results[2]))


def test_pair_direction_order_duplicates_and_canonical_ids_are_preserved():
    context = make_context()
    model = make_bundle()
    pairs = [
        ("dev:b", "dev:a"),
        ("dev:a", "dev:b"),
        ("dev:a", "dev:c"),
    ]

    results = score_pairs(context, pairs, model)

    assert [(result.u, result.v) for result in results] == [
        ("dev:a", "dev:b"),
        ("dev:a", "dev:b"),
        ("dev:a", "dev:c"),
    ]
    assert results[0].score == results[1].score


def test_historical_outside_u6_and_self_pairs_do_not_call_predict_proba(monkeypatch):
    snapshot = make_snapshot()
    context = AnalysisContext(
        metadata=make_context(snapshot).metadata,
        historical_snapshot=snapshot,
        technical_active_snapshot=snapshot,
        ml_snapshot=snapshot,
        history_social_pairs=frozenset({("dev:b", "dev:a")}),
        quality={},
        model_info={},
    )
    model = make_bundle()
    calls = []
    original_predict = model.model.predict_proba

    def record_predict(features):
        calls.append(features)
        return original_predict(features)

    monkeypatch.setattr(model.model, "predict_proba", record_predict)
    results = score_pairs(
        context,
        [("dev:a", "dev:b"), ("dev:a", "dev:outside"), ("dev:c", "dev:c")],
        model,
    )

    assert calls == []
    assert [result.eligible for result in results] == [False, False, False]
    assert all(result.score is None and result.score_type == "unavailable" for result in results)
    assert "historical" in results[0].reason
    assert "U6" in results[1].reason
    assert "self-pairs" in results[2].reason


def test_current_snapshot_edge_is_historical_even_if_history_is_reversed():
    snapshot = make_snapshot(
        status="partial",
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 1},),
    )
    context = make_context(
        snapshot,
        status="partial",
        history_social_pairs={("dev:b", "dev:a")},
    )
    model = make_bundle()
    calls = []
    model.model.predict_proba = lambda features: calls.append(features)

    result = score_pairs(context, [("dev:a", "dev:b")], model)[0]

    assert result.eligible is False
    assert result.score is None
    assert calls == []


def test_missing_model_and_feature_or_schema_mismatch_are_unavailable():
    context = make_context()

    missing = score_pairs(context, [("dev:a", "dev:b")], None)[0]
    wrong_features = score_pairs(
        context,
        [("dev:a", "dev:b")],
        make_bundle(columns=("jaccard", *FEATURE_COLUMNS[1:])),
    )[0]
    wrong_schema = score_pairs(
        context,
        [("dev:a", "dev:b")],
        make_bundle(schema=SCHEMA_VERSION + 1),
    )[0]

    assert all(
        result.score is None
        and result.score_type == "unavailable"
        and result.eligible
        and result.reason
        for result in (missing, wrong_features, wrong_schema)
    )


def test_model_feature_order_count_and_binary_classes_are_validated():
    training_rows = [
        [0.0, 0.1, 0.2, 0.3, 0.4, 0.5],
        [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        [0.8, 0.7, 0.6, 0.5, 0.4, 0.3],
        [0.9, 0.8, 0.7, 0.6, 0.5, 0.4],
    ]
    wrong_order = RandomForestClassifier(n_estimators=3, random_state=42).fit(
        pd.DataFrame(training_rows, columns=tuple(reversed(FEATURE_COLUMNS))),
        [0, 0, 1, 1],
    )
    wrong_count = RandomForestClassifier(n_estimators=3, random_state=42).fit(
        [row[:-1] for row in training_rows],
        [0, 0, 1, 1],
    )
    one_class = RandomForestClassifier(n_estimators=3, random_state=42).fit(
        training_rows,
        [0, 0, 0, 0],
    )

    results = [
        score_pairs(make_context(), [("dev:a", "dev:b")], make_bundle(wrong_order))[0],
        score_pairs(make_context(), [("dev:a", "dev:b")], make_bundle(wrong_count))[0],
        score_pairs(make_context(), [("dev:a", "dev:b")], make_bundle(one_class))[0],
    ]

    assert "feature order" in results[0].reason
    assert "feature count" in results[1].reason
    assert "classes_" in results[2].reason
    assert all(result.score is None and result.score_type == "unavailable" for result in results)


@pytest.mark.parametrize(
    ("model", "card_changes", "message"),
    [
        (
            RandomForestClassifier(n_estimators=2, random_state=42),
            None,
            "not fitted",
        ),
        (
            None,
            {"feature_columns": ["jaccard", *FEATURE_COLUMNS[1:]]},
            "model_card feature_columns",
        ),
        (None, {"feature_schema_version": SCHEMA_VERSION + 1}, "model_card feature_schema_version"),
    ],
)
def test_unfitted_and_model_card_incompatibilities_are_unavailable(
    model, card_changes, message
):
    result = score_pairs(
        make_context(),
        [("dev:a", "dev:b")],
        make_bundle(model, card_changes=card_changes),
    )[0]

    assert result.score is None
    assert result.score_type == "unavailable"
    assert message in result.reason


def test_positive_class_column_is_resolved_from_model_classes():
    base = make_bundle().model

    class ReversedClassView(RandomForestClassifier):
        def predict_proba(self, features):
            return super().predict_proba(features)[:, ::-1]

    reversed_model = ReversedClassView(n_estimators=7, random_state=42)
    reversed_model.fit(
        [
            [0.0, 0.1, 0.2, 0.3, 0.4, 0.5],
            [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
            [0.8, 0.7, 0.6, 0.5, 0.4, 0.3],
            [0.9, 0.8, 0.7, 0.6, 0.5, 0.4],
        ],
        [0, 0, 1, 1],
    )
    reversed_model.classes_ = np.array([1, 0])

    context = make_context()
    model = make_bundle(reversed_model)
    feature_row = [
        list(compute_pair_features(context.ml_snapshot, ("dev:a", "dev:b")).values())
    ]
    expected = base.predict_proba(feature_row)[0, 1]

    result = score_pairs(context, [("dev:a", "dev:b")], model)[0]

    assert result.score == pytest.approx(expected), result.reason


@pytest.mark.parametrize(
    ("cutoff", "expected_score"),
    [
        (datetime(2015, 1, 1, tzinfo=timezone.utc), True),
        (datetime(2014, 12, 31, tzinfo=timezone.utc), False),
    ],
)
def test_training_horizon_must_not_exceed_inference_cutoff(cutoff, expected_score):
    snapshot = make_snapshot(cutoff=cutoff)

    result = score_pairs(make_context(snapshot), [("dev:a", "dev:b")], make_bundle())[0]

    assert (result.score is not None) is expected_score
    if not expected_score:
        assert "later than the inference cutoff" in result.reason


@pytest.mark.parametrize(
    ("card_changes", "reason"),
    [
        ({"final_refit_periods": None}, "final_refit_periods"),
        ({"final_refit_periods": ["train_a", "train_b", "test"]}, "final_refit_periods"),
        (
            {"periods": {"train_a": {"cutoff": "not-a-date", "label_end": "2014-01-01T00:00:00Z"}}},
            "missing or invalid dates",
        ),
        (
            {
                "periods": {
                    **make_bundle().model_card["periods"],
                    "train_a": {
                        "cutoff": "2013-07-01T00:00:00Z",
                        "label_end": "2014-01-02T00:00:00Z",
                    },
                }
            },
            "canonical training period",
        ),
    ],
)
def test_missing_or_invalid_final_refit_period_data_is_unavailable(card_changes, reason):
    result = score_pairs(
        make_context(),
        [("dev:a", "dev:b")],
        make_bundle(card_changes=card_changes),
    )[0]

    assert result.score is None
    assert result.score_type == "unavailable"
    assert result.eligible is True
    assert reason in result.reason


@pytest.mark.parametrize("version", [3.0, "3", True, False, None, 2, 4])
def test_context_schema_version_requires_integer_three(version):
    context = make_context()
    context = replace(context, metadata=replace(context.metadata, schema_version=version))
    with pytest.raises(ValueError, match="context.metadata.schema_version"):
        score_pairs(context, [("dev:a", "dev:b")], None)


def test_context_and_snapshot_cutoffs_must_match():
    context = make_context()
    mismatched_metadata = Metadata(
        run_id=context.metadata.run_id,
        source_manifest_hash=context.metadata.source_manifest_hash,
        config_hash=context.metadata.config_hash,
        analysis_cutoff=datetime(2015, 1, 2, tzinfo=timezone.utc),
        purpose=context.metadata.purpose,
        status=context.metadata.status,
    )
    mismatched_context = AnalysisContext(
        metadata=mismatched_metadata,
        historical_snapshot=context.historical_snapshot,
        technical_active_snapshot=context.technical_active_snapshot,
        ml_snapshot=context.ml_snapshot,
        history_social_pairs=context.history_social_pairs,
        quality=context.quality,
        model_info=context.model_info,
    )

    with pytest.raises(ValueError, match="analysis_cutoff values must match"):
        score_pairs(mismatched_context, [("dev:a", "dev:b")], make_bundle())


@pytest.mark.parametrize(
    ("prediction", "reason"),
    [
        ([[0.4]], "incompatible shape"),
        ([[float("nan"), 1.0]], "finite [0, 1]"),
        ([[-0.1, 1.1]], "finite [0, 1]"),
    ],
)
def test_invalid_predict_proba_output_is_unavailable(monkeypatch, prediction, reason):
    model = make_bundle()
    monkeypatch.setattr(model.model, "predict_proba", lambda features: prediction)

    result = score_pairs(make_context(), [("dev:a", "dev:b")], model)[0]

    assert result.score is None
    assert result.score_type == "unavailable"
    assert result.eligible is True
    assert reason in result.reason


def test_empty_input_does_not_predict_and_inputs_are_not_mutated(monkeypatch):
    context = make_context()
    pairs = []
    model = make_bundle()
    before_context = deepcopy(context)
    before_model = deepcopy(model)
    calls = []
    monkeypatch.setattr(model.model, "predict_proba", lambda values: calls.append(values))

    assert score_pairs(context, pairs, model) == []
    assert calls == []
    assert context == before_context
    assert pairs == []
    assert model.model_id == before_model.model_id
    assert model.feature_columns == before_model.feature_columns


def test_nonempty_scoring_does_not_mutate_inputs_or_refit_model(monkeypatch):
    context = make_context()
    pairs = [("dev:b", "dev:a"), ("dev:a", "dev:b")]
    model = make_bundle()
    before_context = deepcopy(context)
    before_pairs = deepcopy(pairs)
    before_card = deepcopy(model.model_card)
    probe = [[0.25] * len(FEATURE_COLUMNS)]
    before_prediction = model.model.predict_proba(probe).copy()
    fit_calls = []
    monkeypatch.setattr(model.model, "fit", lambda *args, **kwargs: fit_calls.append(args))

    results = score_pairs(context, pairs, model)

    after_prediction = model.model.predict_proba(probe)
    assert len(results) == 2
    assert context == before_context
    assert pairs == before_pairs
    assert model.model_card == before_card
    assert fit_calls == []
    np.testing.assert_array_equal(after_prediction, before_prediction)


@pytest.mark.parametrize(
    ("context_status", "snapshot_status"),
    [("partial", "partial"), ("partial", "ok"), ("ok", "partial")],
)
def test_partial_context_and_snapshot_can_score_with_compatible_provenance(
    context_status, snapshot_status
):
    partial_quality = {
        "identity_provenance": deepcopy(SYNTHETIC_IDENTITY_PROVENANCE),
        "technical_coverage": {"unmatched_contributions": 3},
        "warnings": ["synthetic coverage warning"],
    }
    context = make_context(
        make_snapshot(status=snapshot_status),
        status=context_status,
        quality=partial_quality,
        warnings=("synthetic partial coverage warning",),
    )
    before_context = deepcopy(context)

    result = score_pairs(context, [("dev:a", "dev:b")], make_bundle())[0]

    assert result.score is not None
    assert result.score_type == "rf_uncalibrated"
    assert context == before_context
    assert context.quality == partial_quality
    assert context.metadata.warnings == ("synthetic partial coverage warning",)


def test_synthetic_retrospective_provenance_scores_partial_context_and_snapshot():
    provenance = dict(SYNTHETIC_RETROSPECTIVE_PROVENANCE)
    context = make_context(
        make_snapshot(status="partial"),
        status="partial",
        quality={"identity_provenance": dict(provenance)},
        warnings=("synthetic partial coverage warning",),
    )
    model = make_bundle(card_changes={"identity_provenance": dict(provenance)})

    result = score_pairs(context, [("dev:a", "dev:b")], model)[0]

    assert result.score is not None
    assert result.score_type == "rf_uncalibrated"
    assert context.quality["identity_provenance"] == provenance
    assert model.model_card["identity_provenance"] == provenance
    assert context.metadata.warnings == ("synthetic partial coverage warning",)


def test_partial_scoring_rejects_bad_time_graph_and_missing_history():
    bad_time = make_context(
        make_snapshot(
            status="partial",
            window_start=datetime(2014, 7, 2, tzinfo=timezone.utc),
        ),
        status="partial",
    )
    with pytest.raises(ValueError, match="six calendar months"):
        score_pairs(bad_time, [("dev:a", "dev:b")], make_bundle())

    bad_graph = make_context(
        make_snapshot(
            status="partial",
            social_edges=({"src": "dev:a", "dst": "dev:missing", "weight": 1},),
        ),
        status="partial",
    )
    with pytest.raises(ValueError, match="endpoints"):
        score_pairs(bad_graph, [("dev:a", "dev:b")], make_bundle())

    missing_history = make_context(
        make_snapshot(
            status="partial",
            social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 1},),
        ),
        status="partial",
    )
    with pytest.raises(ValueError, match="include every current ML snapshot social edge"):
        score_pairs(missing_history, [("dev:a", "dev:c")], make_bundle())


@pytest.mark.parametrize("status", ["error", "unsupported", "unknown"])
def test_non_ml_context_statuses_are_rejected(status):
    context = make_context(status=status)

    with pytest.raises(ValueError, match="status must be 'ok' or 'partial'"):
        score_pairs(context, [("dev:a", "dev:b")], make_bundle())


@pytest.mark.parametrize("status", ["error", "unsupported", "unknown"])
def test_non_ml_snapshot_statuses_are_rejected(status):
    context = make_context(make_snapshot(status=status))

    with pytest.raises(ValueError, match="status must be 'ok' or 'partial'"):
        score_pairs(context, [("dev:a", "dev:b")], make_bundle())


@pytest.mark.parametrize(
    ("context_provenance", "model_provenance", "message"),
    [
        (
            SYNTHETIC_IDENTITY_PROVENANCE,
            {"identity_policy": "strict_historical"},
            "missing required fields",
        ),
        (
            None,
            SYNTHETIC_IDENTITY_PROVENANCE,
            "context.quality.identity_provenance is missing or invalid",
        ),
        (
            {
                **SYNTHETIC_IDENTITY_PROVENANCE,
                "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
                "sha_reference_manifest_hash": "0" * 64,
                "sha_observed_on": "2026-12-06",
            },
            {
                **SYNTHETIC_IDENTITY_PROVENANCE,
                "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
                "sha_reference_manifest_hash": "7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852",
                "sha_observed_on": "2026-12-06",
            },
            "incompatible SHA reference provenance",
        ),
    ],
)
def test_missing_or_incompatible_identity_provenance_is_unavailable(
    context_provenance, model_provenance, message, monkeypatch
):
    context = make_context(quality={"identity_provenance": context_provenance})
    model = make_bundle(card_changes={"identity_provenance": model_provenance})
    calls = []
    monkeypatch.setattr(
        model.model,
        "predict_proba",
        lambda features: calls.append(features),
    )

    result = score_pairs(context, [("dev:a", "dev:b")], model)[0]

    assert result.score is None
    assert result.score_type == "unavailable"
    assert result.eligible is True
    assert message in result.reason
    assert calls == []


def test_model_and_context_identity_policies_must_match():
    retrospective = {
        "identity_policy": "retrospective_sha_standardization",
        "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
        "sha_reference_manifest_hash": "7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852",
        "sha_observed_on": "2026-12-06",
    }
    context = make_context(quality={"identity_provenance": SYNTHETIC_IDENTITY_PROVENANCE})
    model = make_bundle(card_changes={"identity_provenance": retrospective})

    result = score_pairs(context, [("dev:a", "dev:b")], model)[0]

    assert result.score is None
    assert result.score_type == "unavailable"
    assert "identity policies do not match" in result.reason


@pytest.mark.parametrize(
    "pairs",
    [
        [("dev:a",)],
        [("dev:a", 1)],
        [["dev:a", "dev:b"]],
    ],
)
def test_malformed_pairs_raise_descriptive_error(pairs):
    with pytest.raises(ValueError, match=r"pairs\[0\]"):
        score_pairs(make_context(), pairs, make_bundle())

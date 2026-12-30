import builtins
import json
import sys
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from contracts.types import (
    FEATURE_COLUMNS,
    AnalysisContext,
    CleanEventBundle,
    GraphSnapshot,
    Metadata,
)
from devrescue.errors import ModuleNotReady
from devrescue.ml.artifacts import load_model_bundle, save_model_bundle
from devrescue.ml.candidates import generate_candidates
from devrescue.ml.dataset import (
    PreparedSplit,
    assemble_temporal_dataset,
    build_temporal_dataset,
)
from devrescue.ml.labels import LabelingError
from devrescue.ml.splits import SplitPeriod, validate_split_spec
from devrescue.ml.training import refit_and_evaluate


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


def test_build_temporal_dataset_without_provider(monkeypatch):
    monkeypatch.setitem(sys.modules, "devrescue.data.event_provider", None)
    with pytest.raises(ModuleNotReady, match="prepare_ml_event_inputs"):
        build_temporal_dataset(None, {})


def test_missing_provider_dependency_propagates(monkeypatch):
    original_import = builtins.__import__

    def import_module(name, *args, **kwargs):
        if name == "devrescue.data.event_provider":
            raise ModuleNotFoundError("dependency missing", name="dependency")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_module)
    with pytest.raises(ModuleNotFoundError, match="dependency missing"):
        build_temporal_dataset(None, {})


@pytest.fixture
def fake_provider(monkeypatch):
    spec = read_split_spec()
    periods = validate_split_spec(spec)
    splits = make_prepared_splits(spec)
    provenance = {
        "identity_policy": "strict_historical",
        "sha_reference_version": None,
        "sha_reference_manifest_hash": None,
        "sha_observed_on": None,
        "observed_until": None,
    }
    clean = CleanEventBundle(
        metadata=replace(
            splits["train_a"].snapshot.metadata, purpose="archive", status="partial",
            warnings=("archive_coverage",), window_start=None, window_end=None,
        ),
        raw_comments=(), raw_commit_files=(), identity_map=(), module_rules={},
        quality={"identity_provenance": provenance, "archive": {"counts": [42]}},
    )
    inputs = {}
    for period in periods:
        split = splits[period.name]
        snapshot = replace(
            split.snapshot, metadata=replace(split.snapshot.metadata, status="partial")
        )
        context = AnalysisContext(
            metadata=replace(snapshot.metadata, warnings=(f"coverage-{period.name}",)),
            historical_snapshot=make_snapshot(period, empty=True),
            technical_active_snapshot=make_snapshot(period, empty=True),
            ml_snapshot=snapshot,
            history_social_pairs=split.history_social_pairs,
            model_info={},
            quality={
                "identity_provenance": provenance.copy(),
                "cutoff": {"identity": {"period": period.name}},
                "coverage_warnings": [{"module": period.name}],
                "archive_comment_reconciliation": {"counts": [3]},
                "label_horizon_status": "INCOMPLETE_HORIZON",
                "technical": {
                    "identity_provenance": provenance.copy(),
                    "unmatched": {period.name: 2},
                },
                "social_quarantine": (comment("dev:b", "dev:d", period.cutoff),),
            },
        )
        inputs[period.name] = SimpleNamespace(
            context=context,
            horizon_status="INCOMPLETE_HORIZON",
            observed_until=period.label_end,
            target_comments=(
                comment("dev:b", "dev:a", period.cutoff),
                comment("dev:a", "dev:new", period.cutoff),
                comment("dev:a", "dev:d", period.cutoff),
            ),
        )
    prepare = Mock(side_effect=lambda clean_events, period: inputs[period.name])
    monkeypatch.setitem(
        sys.modules, "devrescue.data.event_provider", SimpleNamespace(prepare_ml_event_inputs=prepare)
    )
    return clean, spec, inputs, prepare


@pytest.fixture
def synthetic_complete_provider(fake_provider):
    for events in fake_provider[2].values():
        events.horizon_status = "COMPLETE_HORIZON"
        events.context.quality["label_horizon_status"] = events.horizon_status
    return fake_provider


def test_build_from_synthetic_provider(synthetic_complete_provider):
    clean, spec, inputs, prepare = synthetic_complete_provider
    original = deepcopy((clean, spec, inputs))
    baseline = assemble_temporal_dataset(spec, make_prepared_splits(spec))
    dataset = build_temporal_dataset(clean, spec)

    assert prepare.call_args_list == [call(clean, p) for p in validate_split_spec(spec)]
    assert dataset.feature_columns == FEATURE_COLUMNS
    assert dataset.rows == tuple(
        row | {"y": int((row["u"], row["v"]) == ("dev:a", "dev:b"))}
        for row in baseline.rows
    )
    quality = dataset.quality
    assert quality["identity_provenance"] == clean.quality["identity_provenance"]
    assert quality["source_metadata"]["source_manifest_hash"] == clean.metadata.source_manifest_hash
    assert quality["source_metadata"]["window_end"] is None
    assert quality["status"] == "partial"
    assert quality["archive"] == clean.quality["archive"]
    quality["archive"]["counts"].clear()
    assert set(quality["warnings"]) == {"archive_coverage", *(f"coverage-{n}" for n in inputs)}
    for name, events in inputs.items():
        period = quality["periods"][name]
        assert period["metadata"]["status"] == "partial"
        assert period["technical"] == events.context.quality["technical"]
        assert "archive" not in period
        for key in (
            "cutoff", "social_quarantine", "label_horizon_status",
            "coverage_warnings", "archive_comment_reconciliation",
        ):
            assert period[key] == events.context.quality[key]
        period["cutoff"]["identity"].clear()
        period["social_quarantine"][0].clear()
        period["coverage_warnings"][0].clear()
        period["archive_comment_reconciliation"]["counts"].clear()
        assert period["observed_until"] == baseline.quality["periods"][name]["observed_until"]
    quality["periods"]["test"]["technical"]["unmatched"].clear()
    quality["identity_provenance"].clear()
    assert (clean, spec, inputs) == original


@pytest.mark.parametrize("name", ["train_a", "train_b", "validation", "test"])
@pytest.mark.parametrize("missing", [True, False])
def test_provider_checks_horizons_before_any_label(synthetic_complete_provider, monkeypatch, name, missing):
    clean, spec, inputs, prepare = synthetic_complete_provider
    events = inputs[name]
    events.observed_until = None if missing else events.observed_until - timedelta(microseconds=1)
    label = Mock()
    monkeypatch.setattr("devrescue.ml.dataset.label_candidate_pairs", label)
    with pytest.raises(LabelingError, match=name) as error:
        build_temporal_dataset(clean, spec)
    assert error.value.error_code == "INCOMPLETE_HORIZON"
    assert prepare.call_count == 4
    label.assert_not_called()


@pytest.mark.parametrize("status", ["INCOMPLETE_HORIZON", "unknown", None])
def test_sufficient_date_cannot_override_unverified_status(
    synthetic_complete_provider, monkeypatch, status
):
    clean, spec, inputs, prepare = synthetic_complete_provider
    if status is None:
        del inputs["test"].horizon_status
    else:
        inputs["test"].horizon_status = status
    label = Mock()
    monkeypatch.setattr("devrescue.ml.dataset.label_candidate_pairs", label)
    with pytest.raises(LabelingError, match="test: .*horizon_status") as error:
        build_temporal_dataset(clean, spec)
    assert error.value.error_code == "INCOMPLETE_HORIZON"
    assert prepare.call_count == 4
    label.assert_not_called()


def test_incomplete_status_blocks_labels_without_proxy(fake_provider):
    clean, spec, _, _ = fake_provider
    with pytest.raises(LabelingError, match="horizon_status") as error:
        build_temporal_dataset(clean, spec)
    assert error.value.error_code == "INCOMPLETE_HORIZON"


@pytest.mark.parametrize(
    "field",
    ["identity_policy", "sha_reference_version", "sha_reference_manifest_hash", "sha_observed_on"],
)
@pytest.mark.parametrize("technical", [True, False])
def test_conflicting_provider_provenance(synthetic_complete_provider, field, technical):
    clean, spec, inputs, _ = synthetic_complete_provider
    quality = inputs["test"].context.quality
    if technical:
        quality = quality["technical"]
    quality["identity_provenance"][field] = "different"
    original = deepcopy((clean, spec, inputs))
    with pytest.raises(ValueError, match=field):
        build_temporal_dataset(clean, spec)
    assert (clean, spec, inputs) == original


def test_provider_runtime_error_propagates(fake_provider):
    clean, spec, _, prepare = fake_provider
    prepare.side_effect = ModuleNotFoundError("dependency missing", name="dependency")
    with pytest.raises(ModuleNotFoundError, match="dependency missing"):
        build_temporal_dataset(clean, spec)


@pytest.fixture
def proxy_provider(fake_provider):
    clean, spec, inputs, _ = fake_provider
    clean.quality["label_horizon_status"] = "INCOMPLETE_HORIZON"
    for events in inputs.values():
        events.observed_until = None
    path = Path(__file__).resolve().parents[2] / "config" / "ml.json"
    return clean, spec, inputs, json.loads(path.read_text(encoding="utf-8"))


def test_assumed_coverage_round_trip(proxy_provider, tmp_path):
    clean, spec, inputs, config = proxy_provider
    original = deepcopy(proxy_provider)
    proxy = config["assumed_coverage"]
    with pytest.raises(LabelingError, match="horizon_status"):
        build_temporal_dataset(clean, spec)
    dataset = build_temporal_dataset(clean, spec, assumed_coverage=proxy)
    assert any("not observed in the archive" in msg for msg in dataset.quality["limitations"])
    assert all(
        period["label_class_status"] == "two_classes"
        for period in dataset.quality["periods"].values()
    )
    before = deepcopy(dataset)
    bundle = refit_and_evaluate(dataset, config)
    path = tmp_path / "model.joblib"
    save_model_bundle(bundle, path)
    loaded = load_model_bundle(path)
    assert loaded.model_card == bundle.model_card
    assert set(dataset.quality["limitations"]) <= set(loaded.model_card["limitations"])
    assert loaded.model_card["identity_provenance"] == clean.quality["identity_provenance"]
    assert loaded.model_card["status"] == "partial"
    for result in loaded.evaluation.values():
        assert any("not observed in the archive" in msg for msg in result["warnings"])
    assert any("not observed in the archive" in msg for msg in loaded.model_card["limitations"])
    for record in (dataset.quality, loaded.model_card, *dataset.quality["periods"].values(),
                   *loaded.model_card["periods"].values(), *loaded.evaluation.values()):
        assert record["observed_until"] is None
        assert record["label_horizon_status"] == "INCOMPLETE_HORIZON"
        assert proxy.items() <= record.items()
    assert dataset == before
    assert proxy_provider == original


@pytest.mark.parametrize("invalid", [None, "coverage_basis", "coverage_status", "assumed_observed_until"])
def test_proxy_training_requires_matching_config(proxy_provider, invalid, monkeypatch):
    clean, spec, _, config = proxy_provider
    dataset = build_temporal_dataset(clean, spec, assumed_coverage=config["assumed_coverage"])
    if invalid is None:
        del config["assumed_coverage"]
    else:
        config["assumed_coverage"][invalid] = "unknown"
    factory = Mock()
    monkeypatch.setattr("devrescue.ml.training._new_random_forest", factory)
    with pytest.raises(LabelingError, match="assumed_coverage"):
        refit_and_evaluate(dataset, config)
    factory.assert_not_called()


def test_proxy_rejects_conflicting_source(proxy_provider):
    clean, spec, inputs, config = proxy_provider
    inputs["test"].context.quality["label_horizon_status"] = "COMPLETE_HORIZON"
    with pytest.raises(LabelingError, match="test: conflicting horizon_status"):
        build_temporal_dataset(clean, spec, assumed_coverage=config["assumed_coverage"])


@pytest.mark.parametrize("field", ["coverage_basis", "coverage_status", "assumed_observed_until"])
@pytest.mark.parametrize("missing", [True, False])
def test_invalid_assumption(proxy_provider, field, missing):
    clean, spec, _, config = proxy_provider
    proxy = config["assumed_coverage"]
    if missing:
        del proxy[field]
    else:
        proxy[field] = "2015-06-30T00:00:00Z" if field == "assumed_observed_until" else "unknown"
    with pytest.raises(LabelingError, match="assumed_coverage"):
        build_temporal_dataset(clean, spec, assumed_coverage=proxy)


@pytest.mark.parametrize("name", ["train_a", "train_b", "validation", "test"])
def test_proxy_conflict_before_labels(proxy_provider, name, monkeypatch):
    clean, spec, inputs, config = proxy_provider
    inputs[name].observed_until = inputs[name].context.metadata.analysis_cutoff
    label = Mock()
    monkeypatch.setattr("devrescue.ml.dataset.label_candidate_pairs", label)
    with pytest.raises(LabelingError, match=name):
        build_temporal_dataset(clean, spec, assumed_coverage=config["assumed_coverage"])
    label.assert_not_called()


@pytest.mark.parametrize("name", ["train_a", "train_b", "validation", "test"])
def test_training_checks_proxy_before_fit(proxy_provider, name, monkeypatch):
    clean, spec, _, config = proxy_provider
    dataset = build_temporal_dataset(clean, spec, assumed_coverage=config["assumed_coverage"])
    del dataset.quality["periods"][name]["coverage_basis"]
    fit = Mock()
    monkeypatch.setattr("devrescue.ml.training._new_random_forest", fit)
    with pytest.raises(ValueError, match=name):
        refit_and_evaluate(dataset, config)
    fit.assert_not_called()

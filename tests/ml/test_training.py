import json
import math
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sklearn.ensemble import RandomForestClassifier

from contracts.types import FEATURE_COLUMNS, SCHEMA_VERSION, ModelBundle, TemporalDataset
from devrescue.config import ProjectConfig
from devrescue.ml import training
from devrescue.ml.artifacts import load_model_bundle
from devrescue.ml.sampling import sample_training_negatives
from devrescue.ml.splits import validate_split_spec
from devrescue.ml.training import (
    _positive_class_scores,
    _select_threshold,
    _validate_observed_horizons,
    _validate_split_dates,
    fit_and_select_threshold,
    refit_and_evaluate,
)

IDENTITY_PROVENANCE = {
    "identity_policy": "retrospective_sha_standardization",
    "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
    "sha_reference_manifest_hash": "7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852",
    "observed_until": "2015-07-01T00:00:00Z",
    "sha_observed_on": "2026-12-06",
}


def read_ml_config():
    path = Path(__file__).resolve().parents[2] / "config" / "ml.json"
    return json.loads(path.read_text(encoding="utf-8"))


def read_split_spec():
    path = Path(__file__).resolve().parents[2] / "config" / "splits.json"
    return json.loads(path.read_text(encoding="utf-8"))


def isoformat(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def make_dataset(validation_labels=(1, 0, 1, 0), test_labels=(1, 0)):
    periods = {period.name: period for period in validate_split_spec(read_split_spec())}
    period_quality = {
        name: {
            "candidate_count": 0,
            "positive_count": 0,
            "negative_count": 0,
            "metadata": {
                "analysis_cutoff": isoformat(period.cutoff),
                "window_start": isoformat(period.feature_start),
                "window_end": isoformat(period.cutoff),
            },
            "observed_until": isoformat(period.label_end),
        }
        for name, period in periods.items()
    }

    def row(split, u, v, label, value, *, extra=None):
        period = periods[split]
        result = {
            "cutoff": isoformat(period.cutoff),
            "u": u,
            "v": v,
            "y": label,
            "split": split,
            "label_end": isoformat(period.label_end),
        }
        result.update(
            {
                feature: value + (index / 100)
                for index, feature in enumerate(FEATURE_COLUMNS)
            }
        )
        if extra is not None:
            result.update(extra)
        period_quality[split]["candidate_count"] += 1
        if label == 1:
            period_quality[split]["positive_count"] += 1
        elif label == 0:
            period_quality[split]["negative_count"] += 1
        return result

    rows = [
        row("train_a", "dev:a", "dev:z", 1, 0.9),
        row("train_a", "dev:a", "dev:b", 0, 0.1),
        row("train_a", "dev:a", "dev:c", 0, 0.2),
        row("train_a", "dev:a", "dev:d", 0, 0.3),
        row("train_a", "dev:a", "dev:e", 0, 0.1),
        row("train_a", "dev:a", "dev:f", 0, 0.2),
        row("train_a", "dev:a", "dev:g", 0, 0.3),
        row("train_b", "dev:b", "dev:z", 1, 0.9),
        row("train_b", "dev:b", "dev:c", 0, 0.1),
        row("train_b", "dev:b", "dev:d", 0, 0.2),
        row("train_b", "dev:b", "dev:e", 0, 0.3),
        row("train_b", "dev:b", "dev:f", 0, 0.1),
        row("train_b", "dev:b", "dev:g", 0, 0.2),
        row("train_b", "dev:b", "dev:h", 0, 0.3),
    ]
    for index, label in enumerate(validation_labels):
        rows.append(
            row(
                "validation",
                f"dev:v{index}",
                f"dev:w{index}",
                label,
                0.85 if label == 1 else 0.15,
            )
        )
    for index, label in enumerate(test_labels):
        rows.append(
            row(
                "test",
                f"dev:x{index + 1}",
                f"dev:y{index + 1}",
                label,
                0.95 if index == 0 else 0.05,
            )
        )
    return TemporalDataset(
        rows=tuple(rows),
        feature_columns=FEATURE_COLUMNS,
        quality={"periods": period_quality, "label_class_status": "two_classes"},
    )


def test_fits_real_rf_with_prd_parameters_and_only_feature_columns(monkeypatch):
    dataset = make_dataset()
    original_sampler = training.sample_training_negatives
    calls = []

    def record_sampling(value):
        calls.append(value)
        return original_sampler(value)

    monkeypatch.setattr(training, "sample_training_negatives", record_sampling)
    result = fit_and_select_threshold(dataset, read_ml_config())

    assert calls == [dataset]
    assert isinstance(result.model, RandomForestClassifier)
    assert result.model.get_params()["n_estimators"] == 300
    assert result.model.get_params()["max_depth"] == 8
    assert result.model.get_params()["min_samples_leaf"] == 2
    assert result.model.get_params()["class_weight"] == "balanced_subsample"
    assert result.model.get_params()["random_state"] == 42
    assert result.model.n_features_in_ == len(FEATURE_COLUMNS) == 6
    assert result.feature_columns == FEATURE_COLUMNS
    assert result.sampling["seed"] == 42
    assert result.sampling["negative_sampling_ratio"] == 5


def test_positive_probability_column_is_resolved_from_classes():
    class ReversedClassesModel:
        classes_ = [1, 0]

        def predict_proba(self, features):
            return [[0.8, 0.2], [0.1, 0.9]]

    assert _positive_class_scores(ReversedClassesModel(), [[0.0], [1.0]]) == [0.8, 0.1]


def test_threshold_selection_uses_f1_and_prefers_higher_tied_threshold():
    threshold, scores = _select_threshold(
        [0.9, 0.8, 0.4, 0.2],
        [1, 0, 1, 0],
    )

    assert threshold == 0.4
    assert [row["threshold"] for row in scores] == [
        0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9
    ]
    assert scores[2]["f1"] == scores[3]["f1"] == pytest.approx(0.8)


def test_score_equal_to_threshold_is_predicted_positive():
    threshold, scores = _select_threshold([0.5, 0.49], [1, 0])

    assert threshold == 0.5
    assert scores[4]["f1"] == pytest.approx(1.0)


def test_validation_full_distribution_metrics_and_confusion_matrix_are_returned():
    dataset = make_dataset()

    result = fit_and_select_threshold(dataset, read_ml_config())

    assert result.validation["row_count"] == 4
    assert result.validation["class_counts"] == {"negative": 2, "positive": 2}
    matrix = result.validation["confusion_matrix"]
    assert len(matrix) == 2 and all(len(row) == 2 for row in matrix)
    assert sum(sum(row) for row in matrix) == 4
    assert set(result.validation) >= {
        "precision",
        "recall",
        "f1",
        "confusion_matrix",
        "class_counts",
        "threshold",
        "threshold_scores",
    }


@pytest.mark.parametrize(
    ("split", "short_value"),
    [
        ("train_a", "2013-12-31T23:59:59Z"),
        ("train_b", "2014-06-30T23:59:59Z"),
        ("validation", "2014-12-31T23:59:59Z"),
    ],
)
@pytest.mark.parametrize("coverage", ["missing", "short"])
def test_incomplete_tuning_horizon_is_rejected_before_rf_fit(
    monkeypatch,
    split,
    short_value,
    coverage,
):
    dataset = make_dataset()
    quality = deepcopy(dataset.quality)
    if coverage == "missing":
        del quality["periods"][split]["observed_until"]
    else:
        quality["periods"][split]["observed_until"] = short_value
    dataset = replace(dataset, quality=quality)

    fit_calls = []
    original_fit = RandomForestClassifier.fit

    def record_fit(model, features, labels, *args, **kwargs):
        fit_calls.append(model)
        return original_fit(model, features, labels, *args, **kwargs)

    monkeypatch.setattr(RandomForestClassifier, "fit", record_fit)
    with pytest.raises(ValueError, match=f"{split} observed_until"):
        fit_and_select_threshold(dataset, read_ml_config())

    assert fit_calls == []


def test_training_and_validation_observed_until_at_label_end_is_accepted():
    dataset = make_dataset()

    _validate_observed_horizons(dataset)
    result = fit_and_select_threshold(dataset, read_ml_config())

    assert isinstance(result.model, RandomForestClassifier)


@pytest.mark.parametrize(
    ("split", "observed_until"),
    [
        ("train_a", "2014-01-01T00:00:00"),
        ("train_b", "2014-01-01T01:00:00+01:00"),
        ("validation", "2015-01-01T00:00:00"),
    ],
)
def test_non_utc_tuning_horizon_is_rejected_before_rf_fit(
    monkeypatch,
    split,
    observed_until,
):
    dataset = make_dataset()
    quality = deepcopy(dataset.quality)
    quality["periods"][split]["observed_until"] = observed_until
    dataset = replace(dataset, quality=quality)
    fit_calls = []
    original_fit = RandomForestClassifier.fit

    def record_fit(model, features, labels, *args, **kwargs):
        fit_calls.append(model)
        return original_fit(model, features, labels, *args, **kwargs)

    monkeypatch.setattr(RandomForestClassifier, "fit", record_fit)
    with pytest.raises(ValueError, match=f"{split} observed_until"):
        fit_and_select_threshold(dataset, read_ml_config())

    assert fit_calls == []


def test_test_labels_and_features_do_not_change_model_sampling_or_threshold():
    dataset = make_dataset()
    changed_rows = []
    for row in dataset.rows:
        changed = dict(row)
        if row["split"] == "test":
            changed["y"] = not row["y"]
            for feature in FEATURE_COLUMNS:
                changed[feature] = math.nan
        changed_rows.append(changed)
    changed_dataset = replace(dataset, rows=tuple(changed_rows))

    original_result = fit_and_select_threshold(dataset, read_ml_config())
    changed_result = fit_and_select_threshold(changed_dataset, read_ml_config())

    assert original_result.threshold == changed_result.threshold
    assert original_result.sampling == changed_result.sampling
    assert original_result.validation == changed_result.validation
    probe = [[0.25] * len(FEATURE_COLUMNS), [0.75] * len(FEATURE_COLUMNS)]
    assert original_result.model.predict_proba(probe) == pytest.approx(
        changed_result.model.predict_proba(probe)
    )


def test_feature_order_must_match_contract():
    dataset = make_dataset()
    bad_order = ("jaccard", "common_neighbors", *FEATURE_COLUMNS[2:])
    with pytest.raises(ValueError, match="feature_columns"):
        fit_and_select_threshold(replace(dataset, feature_columns=bad_order), read_ml_config())


@pytest.mark.parametrize(
    ("split", "field"),
    [
        ("train_a", "common_neighbors"),
        ("validation", "jaccard"),
    ],
)
def test_missing_features_are_rejected(split, field):
    dataset = make_dataset()
    rows = [dict(row) for row in dataset.rows]
    selected = next(i for i, row in enumerate(rows) if row["split"] == split)
    del rows[selected][field]

    with pytest.raises(ValueError, match="missing feature"):
        fit_and_select_threshold(replace(dataset, rows=tuple(rows)), read_ml_config())


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, True, "0.5"])
def test_non_finite_or_non_numeric_features_are_rejected(value):
    dataset = make_dataset()
    rows = [dict(row) for row in dataset.rows]
    rows[0]["common_neighbors"] = value

    with pytest.raises(ValueError, match="feature 'common_neighbors'"):
        fit_and_select_threshold(replace(dataset, rows=tuple(rows)), read_ml_config())


@pytest.mark.parametrize(
    ("split", "field", "value"),
    [
        ("train_a", "cutoff", "2015-01-01T00:00:00Z"),
        ("train_b", "label_end", "2015-07-01T00:00:00Z"),
        ("validation", "cutoff", "2015-01-01T00:00:00Z"),
    ],
)
def test_training_and_validation_rows_must_match_validated_periods(split, field, value):
    dataset = make_dataset()
    rows = [dict(row) for row in dataset.rows]
    selected = next(i for i, row in enumerate(rows) if row["split"] == split)
    rows[selected][field] = value

    with pytest.raises(ValueError, match="do not match the canonical PRD"):
        fit_and_select_threshold(replace(dataset, rows=tuple(rows)), read_ml_config())


def test_canonical_periods_are_accepted():
    _validate_split_dates(make_dataset())


def test_shifted_metadata_and_training_validation_rows_are_rejected():
    dataset = make_dataset()

    def shift_year(value):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return isoformat(parsed.replace(year=parsed.year + 1))

    quality = deepcopy(dataset.quality)
    for period in quality["periods"].values():
        metadata = period["metadata"]
        for field in ("analysis_cutoff", "window_start", "window_end"):
            metadata[field] = shift_year(metadata[field])

    rows = []
    for row in dataset.rows:
        changed = dict(row)
        if row["split"] in {"train_a", "train_b", "validation"}:
            changed["cutoff"] = shift_year(changed["cutoff"])
            changed["label_end"] = shift_year(changed["label_end"])
        rows.append(changed)

    shifted = replace(dataset, rows=tuple(rows), quality=quality)
    with pytest.raises(ValueError, match="canonical PRD dates"):
        fit_and_select_threshold(shifted, read_ml_config())


def test_noncanonical_f6_start_is_rejected():
    dataset = make_dataset()
    quality = deepcopy(dataset.quality)
    quality["periods"]["train_a"]["metadata"]["window_start"] = "2013-02-01T00:00:00Z"

    with pytest.raises(ValueError, match="canonical PRD dates"):
        fit_and_select_threshold(
            replace(dataset, quality=quality),
            read_ml_config(),
        )


def test_malformed_feature_on_sampled_out_training_negative_is_rejected():
    dataset = make_dataset()
    sampled = training.sample_training_negatives(dataset)
    selected_keys = {
        (row["cutoff"], row["u"], row["v"])
        for row in sampled.rows
        if row["split"] in {"train_a", "train_b"}
    }
    excluded_negative = next(
        row
        for row in dataset.rows
        if row["split"] in {"train_a", "train_b"}
        and row["y"] == 0
        and (row["cutoff"], row["u"], row["v"]) not in selected_keys
    )
    rows = [dict(row) for row in dataset.rows]
    excluded_index = next(
        index
        for index, row in enumerate(rows)
        if (row["cutoff"], row["u"], row["v"])
        == (excluded_negative["cutoff"], excluded_negative["u"], excluded_negative["v"])
    )
    rows[excluded_index]["technical_cosine"] = math.nan

    with pytest.raises(ValueError, match="feature 'technical_cosine'.*finite"):
        fit_and_select_threshold(
            replace(dataset, rows=tuple(rows)),
            read_ml_config(),
        )


def test_empty_validation_is_rejected():
    dataset = make_dataset()
    rows = tuple(row for row in dataset.rows if row["split"] != "validation")

    with pytest.raises(ValueError, match="validation split is empty"):
        fit_and_select_threshold(replace(dataset, rows=rows), read_ml_config())


@pytest.mark.parametrize("label", [True, False, 2, 1.0])
def test_validation_labels_must_be_integer_zero_or_one(label):
    dataset = make_dataset()
    rows = [dict(row) for row in dataset.rows]
    selected = next(i for i, row in enumerate(rows) if row["split"] == "validation")
    rows[selected]["y"] = label

    with pytest.raises(ValueError, match="validation row .* y must be integer 0 or 1"):
        fit_and_select_threshold(replace(dataset, rows=tuple(rows)), read_ml_config())


def test_single_class_validation_returns_explicit_warnings():
    dataset = make_dataset(validation_labels=(0, 0, 0, 0))

    result = fit_and_select_threshold(dataset, read_ml_config())

    assert any("single class" in warning for warning in result.warnings)
    assert any("no positive labels" in warning for warning in result.warnings)
    assert result.validation["class_counts"] == {"negative": 4, "positive": 0}


def test_existing_sampling_quality_is_rejected():
    dataset = make_dataset()
    quality = deepcopy(dataset.quality)
    quality["sampling"] = {"seed": 42}

    with pytest.raises(ValueError, match="full candidate dataset"):
        fit_and_select_threshold(replace(dataset, quality=quality), read_ml_config())


def test_repeated_training_is_deterministic_and_does_not_mutate_input():
    dataset = make_dataset()
    original = deepcopy(dataset)

    first = fit_and_select_threshold(dataset, read_ml_config())
    second = fit_and_select_threshold(dataset, read_ml_config())

    assert dataset == original
    assert first.threshold == second.threshold
    assert first.validation == second.validation
    assert first.sampling == second.sampling
    probe = [[0.35] * len(FEATURE_COLUMNS)]
    assert first.model.predict_proba(probe) == pytest.approx(second.model.predict_proba(probe))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("model", "OtherClassifier"),
        ("negative_sampling_ratio", 4),
        ("threshold_tie_break", "lower"),
        ("feature_columns", ["jaccard"]),
    ],
)
def test_configuration_must_match_prd(field, value):
    ml_config = read_ml_config()
    ml_config[field] = value

    with pytest.raises(ValueError, match="ml_config|must apply"):
        fit_and_select_threshold(make_dataset(), ml_config)


def test_refit_fits_selected_training_plus_full_validation_and_returns_final_model(monkeypatch):
    dataset = make_dataset()
    ml_config = read_ml_config()
    sampled = sample_training_negatives(dataset)
    expected_rows = [
        row for row in sampled.rows if row["split"] in {"train_a", "train_b"}
    ] + [row for row in dataset.rows if row["split"] == "validation"]
    expected_features = [
        [row[feature] for feature in FEATURE_COLUMNS]
        for row in expected_rows
    ]
    expected_labels = [row["y"] for row in expected_rows]

    original_fit = RandomForestClassifier.fit
    fit_calls = []

    def record_fit(model, features, labels, *args, **kwargs):
        fit_calls.append((model, [list(row) for row in features], list(labels)))
        return original_fit(model, features, labels, *args, **kwargs)

    monkeypatch.setattr(RandomForestClassifier, "fit", record_fit)
    original_select = training.fit_and_select_threshold
    selection_calls = []

    def record_selection(value, config):
        selection_calls.append(value)
        return original_select(value, config)

    monkeypatch.setattr(training, "fit_and_select_threshold", record_selection)
    original_sampler = training.sample_training_negatives
    sampling_calls = []

    def record_sampling(value):
        sampling_calls.append(value)
        return original_sampler(value)

    monkeypatch.setattr(training, "sample_training_negatives", record_sampling)

    result = refit_and_evaluate(dataset, ml_config)

    assert isinstance(result, ModelBundle)
    assert len(selection_calls) == 1 and selection_calls[0] is dataset
    assert len(sampling_calls) == 2 and all(value is dataset for value in sampling_calls)
    assert len(fit_calls) == 2
    assert result.model is fit_calls[-1][0]
    assert result.model is not fit_calls[0][0]
    assert fit_calls[-1][1] == expected_features
    assert fit_calls[-1][2] == expected_labels
    assert len(fit_calls[-1][1]) == len(expected_rows) == 16
    assert result.model.n_features_in_ == len(FEATURE_COLUMNS)


def test_refit_evaluation_and_model_card_follow_bundle_contract():
    dataset = make_dataset()
    result = refit_and_evaluate(dataset, read_ml_config())

    assert result.feature_columns == FEATURE_COLUMNS
    assert result.feature_schema_version == SCHEMA_VERSION
    assert result.artifact_paths == {}
    assert result.model_id.startswith("devrescue-rf-")
    assert set(result.evaluation) == {"validation", "test"}
    assert result.evaluation["validation"]["row_count"] == 4
    assert result.evaluation["validation"]["period"] == "validation"
    assert result.evaluation["test"]["row_count"] == 2
    assert result.evaluation["test"]["class_counts"] == {"negative": 1, "positive": 1}
    test_rows = [row for row in dataset.rows if row["split"] == "test"]
    test_features = [
        [row[feature] for feature in FEATURE_COLUMNS]
        for row in test_rows
    ]
    test_labels = [row["y"] for row in test_rows]
    test_scores = _positive_class_scores(result.model, test_features)
    test_threshold = result.evaluation["test"]["threshold"]
    test_predictions = [int(score >= test_threshold) for score in test_scores]
    expected_confusion = [
        [
            sum(label == actual and prediction == predicted for label, prediction in zip(
                test_labels, test_predictions, strict=True
            ))
            for predicted in (0, 1)
        ]
        for actual in (0, 1)
    ]
    assert result.evaluation["test"]["confusion_matrix"] == expected_confusion
    assert result.evaluation["test"]["period"] == "test"
    assert result.evaluation["test"]["cutoff"] == "2015-01-01T00:00:00Z"
    assert result.evaluation["test"]["label_end"] == "2015-07-01T00:00:00Z"
    assert result.model_card["final_refit_periods"] == [
        "train_a",
        "train_b",
        "validation",
    ]
    assert result.model_card["final_fit_class_counts"] == {
        "negative": 12,
        "positive": 4,
        "total": 16,
    }
    assert result.model_card["feature_columns"] == list(FEATURE_COLUMNS)
    assert result.model_card["feature_schema_version"] == SCHEMA_VERSION
    assert result.model_card["seed"] == 42
    assert result.model_card["sampling"]["seed"] == 42
    assert result.model_card["sampling"]["training_class_counts_before"] == {
        "positive": 2,
        "negative": 12,
        "total": 14,
    }
    assert result.model_card["identity_map_version"] is None
    assert result.model_card["source_file_version"] is None
    assert result.model_card["real_data_integration"] is None
    assert result.model_card["identity_provenance"] is None
    assert any(
        "identity_provenance is absent" in message
        for message in result.model_card["limitations"]
    )
    assert all("open dependency" not in message for message in result.model_card["limitations"])
    assert result.model_card["probability_calibration"] == "uncalibrated"
    assert result.model_card["source_metadata"]["train_a"] == dataset.quality["periods"]["train_a"]["metadata"]
    assert set(result.model_card["package_versions"]) == {
        "python",
        "numpy",
        "scikit-learn",
        "scipy",
    }


def test_explicit_dataset_quality_versions_and_integration_are_preserved():
    dataset = make_dataset()
    quality = deepcopy(dataset.quality)
    quality.update(
        {
            "source_file_version": "archive-v2",
            "identity_map_version": "identity-map-v7",
            "real_data_integration": {"status": "completed", "provider": "test-provider"},
        }
    )
    dataset = replace(dataset, quality=quality)

    result = refit_and_evaluate(dataset, read_ml_config())

    assert result.model_card["source_file_version"] == "archive-v2"
    assert result.model_card["identity_map_version"] == "identity-map-v7"
    assert result.model_card["real_data_integration"] == {
        "status": "completed",
        "provider": "test-provider",
    }


def test_partial_identity_provenance_is_preserved_and_reported_as_incomplete():
    dataset = make_dataset()
    provenance = {"identity_policy": "strict_historical"}
    quality = {**dataset.quality, "identity_provenance": provenance}
    dataset = replace(dataset, quality=quality)
    original_quality = deepcopy(dataset.quality)

    result = refit_and_evaluate(dataset, read_ml_config())

    assert result.model_card["identity_provenance"] == provenance
    assert result.model_card["identity_provenance"] is not provenance
    assert dataset.quality == original_quality
    assert any(
        "identity_provenance is incomplete" in message
        and "sha_reference_version" in message
        for message in result.model_card["limitations"]
    )


def test_strict_historical_allows_null_sha_provenance_and_preserves_it():
    dataset = make_dataset()
    provenance = {
        "identity_policy": "strict_historical",
        "sha_reference_version": None,
        "sha_reference_manifest_hash": None,
        "observed_until": None,
        "sha_observed_on": None,
    }
    dataset = replace(
        dataset,
        quality={**dataset.quality, "identity_provenance": provenance},
    )

    result = refit_and_evaluate(dataset, read_ml_config())

    assert result.model_card["identity_provenance"] == provenance
    assert any(
        "identity_provenance is incomplete" in message
        and "sha_reference_version" in message
        and "sha_observed_on" in message
        and "observed_until" in message
        for message in result.model_card["limitations"]
    )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("identity_policy", [], "identity_policy"),
        ("sha_reference_version", "v2", "sha_reference_version"),
        ("sha_reference_manifest_hash", "not-a-hash", "sha_reference_manifest_hash"),
        ("observed_until", "2015-07-01", "observed_until"),
        ("sha_observed_on", "2026-02-30", "sha_observed_on"),
    ],
)
def test_invalid_identity_provenance_is_rejected_with_field_name(field, value, message):
    dataset = make_dataset()
    provenance = {**IDENTITY_PROVENANCE, field: value}
    dataset = replace(
        dataset,
        quality={**dataset.quality, "identity_provenance": provenance},
    )

    with pytest.raises(ValueError, match=message):
        refit_and_evaluate(dataset, read_ml_config())


def test_non_object_identity_provenance_is_rejected():
    dataset = make_dataset()
    dataset = replace(
        dataset,
        quality={**dataset.quality, "identity_provenance": ["not", "an", "object"]},
    )

    with pytest.raises(ValueError, match="identity_provenance must be an object"):
        refit_and_evaluate(dataset, read_ml_config())


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("sha_reference_version", "rxjava-sha-account-2026-12-06-v2", "sha_reference_version"),
        ("sha_reference_manifest_hash", "a" * 64, "sha_reference_manifest_hash"),
    ],
)
def test_invalid_retrospective_provenance_is_rejected_before_random_forest_fit(
    monkeypatch, field, value, message
):
    dataset = make_dataset()
    provenance = {**IDENTITY_PROVENANCE, field: value}
    dataset = replace(
        dataset,
        quality={**dataset.quality, "identity_provenance": provenance},
    )
    original_quality = deepcopy(dataset.quality)

    def unexpected_fit(*args, **kwargs):
        raise AssertionError("invalid provenance must be rejected before RF fitting")

    monkeypatch.setattr(RandomForestClassifier, "fit", unexpected_fit)
    with pytest.raises(ValueError, match=message):
        refit_and_evaluate(dataset, read_ml_config())
    assert dataset.quality == original_quality


def test_test_label_changes_only_test_evaluation_not_threshold_or_final_model():
    original = make_dataset()
    changed = make_dataset(test_labels=(0, 0))

    first = refit_and_evaluate(original, read_ml_config())
    second = refit_and_evaluate(changed, read_ml_config())

    assert first.model_id == second.model_id
    assert first.model_card == second.model_card
    assert first.evaluation["validation"] == second.evaluation["validation"]
    assert first.evaluation["test"] != second.evaluation["test"]
    assert first.evaluation["test"]["class_counts"] == {"negative": 1, "positive": 1}
    assert second.evaluation["test"]["class_counts"] == {"negative": 2, "positive": 0}
    probe = [[0.25] * len(FEATURE_COLUMNS), [0.75] * len(FEATURE_COLUMNS)]
    assert first.model.predict_proba(probe) == pytest.approx(second.model.predict_proba(probe))


def test_refit_is_repeatable_and_does_not_mutate_input():
    dataset = make_dataset()
    original = deepcopy(dataset)

    first = refit_and_evaluate(dataset, read_ml_config())
    second = refit_and_evaluate(dataset, read_ml_config())

    assert dataset == original
    assert first.model_id == second.model_id
    assert first.evaluation == second.evaluation
    probe = [[0.4] * len(FEATURE_COLUMNS)]
    assert first.model.predict_proba(probe) == pytest.approx(second.model.predict_proba(probe))


def test_empty_test_split_is_rejected():
    dataset = make_dataset()
    rows = tuple(row for row in dataset.rows if row["split"] != "test")

    with pytest.raises(ValueError, match="test split is empty"):
        refit_and_evaluate(replace(dataset, rows=rows), read_ml_config())


@pytest.mark.parametrize("observed_until", [None, "2015-06-30T23:59:59Z"])
def test_incomplete_or_unknown_test_observation_horizon_is_rejected(observed_until):
    dataset = make_dataset()
    quality = deepcopy(dataset.quality)
    if observed_until is None:
        del quality["periods"]["test"]["observed_until"]
    else:
        quality["periods"]["test"]["observed_until"] = observed_until

    with pytest.raises(ValueError, match="test observed_until|does not reach"):
        refit_and_evaluate(replace(dataset, quality=quality), read_ml_config())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cutoff", "2015-01-02T00:00:00Z"),
        ("label_end", "2015-07-02T00:00:00Z"),
    ],
)
def test_noncanonical_test_period_dates_are_rejected(field, value):
    dataset = make_dataset()
    rows = [dict(row) for row in dataset.rows]
    selected = next(index for index, row in enumerate(rows) if row["split"] == "test")
    rows[selected][field] = value

    with pytest.raises(ValueError, match="canonical test period"):
        refit_and_evaluate(replace(dataset, rows=tuple(rows)), read_ml_config())


@pytest.mark.parametrize(
    ("feature", "value"),
    [("jaccard", math.nan), ("degree_max", None)],
)
def test_invalid_test_features_are_rejected(feature, value):
    dataset = make_dataset()
    rows = [dict(row) for row in dataset.rows]
    selected = next(index for index, row in enumerate(rows) if row["split"] == "test")
    rows[selected][feature] = value

    with pytest.raises(ValueError, match=f"test row 0 feature '{feature}'"):
        refit_and_evaluate(replace(dataset, rows=tuple(rows)), read_ml_config())


@pytest.mark.parametrize("label", [True, False, 2, 1.0])
def test_invalid_test_labels_are_rejected(label):
    dataset = make_dataset()
    rows = [dict(row) for row in dataset.rows]
    selected = next(index for index, row in enumerate(rows) if row["split"] == "test")
    rows[selected]["y"] = label

    with pytest.raises(ValueError, match="test row 0 y must be integer 0 or 1"):
        refit_and_evaluate(replace(dataset, rows=tuple(rows)), read_ml_config())


def test_single_class_test_has_explicit_warning():
    result = refit_and_evaluate(
        make_dataset(test_labels=(0, 0)),
        read_ml_config(),
    )

    assert any("single class" in warning for warning in result.evaluation["test"]["warnings"])
    assert any("no positive labels" in warning for warning in result.evaluation["test"]["warnings"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("final_refit", ["train_a", "validation"]),
        ("test_usage", "evaluate_more_than_once"),
    ],
)
def test_refit_requires_frozen_configuration(field, value):
    ml_config = read_ml_config()
    ml_config[field] = value

    with pytest.raises(ValueError, match="ml_config"):
        refit_and_evaluate(make_dataset(), ml_config)


def make_project_config(root):
    config_directory = root / "config"
    config_directory.mkdir(parents=True, exist_ok=True)
    (config_directory / "ml.json").write_text(
        json.dumps(read_ml_config()),
        encoding="utf-8",
    )
    return ProjectConfig(
        path=config_directory / "default.json",
        root=root,
        values={"model_path": "artifacts/ml/evaluation_model.joblib"},
    )


def test_main_entry_reads_config_calls_refit_once_and_saves_resolved_path(
    tmp_path,
    monkeypatch,
):
    config = make_project_config(tmp_path)
    dataset = make_dataset()
    bundle = object()
    calls = {"refit": [], "save": []}

    def fake_refit(value, ml_config):
        calls["refit"].append((value, ml_config))
        return bundle

    def fake_save(value, model_path):
        calls["save"].append((value, model_path))
        return value

    monkeypatch.setattr(training, "refit_and_evaluate", fake_refit)
    monkeypatch.setattr(training, "save_model_bundle", fake_save)

    result = training.train_and_evaluate(dataset, config)

    assert result is bundle
    assert len(calls["refit"]) == 1
    assert calls["refit"][0][0] is dataset
    assert calls["refit"][0][1] == read_ml_config()
    assert calls["save"] == [
        (bundle, config.resolve("model_path"))
    ]


def test_main_entry_rejects_existing_output_before_refit(tmp_path, monkeypatch):
    config = make_project_config(tmp_path)
    output = config.resolve("model_path")
    output.parent.mkdir(parents=True)
    (output.parent / "evaluation.json").write_text("existing", encoding="utf-8")
    calls = []

    def unexpected_refit(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("existing outputs must prevent refit")

    monkeypatch.setattr(training, "refit_and_evaluate", unexpected_refit)

    with pytest.raises(FileExistsError, match="already exists"):
        training.train_and_evaluate(make_dataset(), config)

    assert calls == []


def test_main_entry_validates_ml_configuration_before_refit(tmp_path, monkeypatch):
    config = make_project_config(tmp_path)
    ml_config_path = config.root / "config" / "ml.json"
    ml_config = read_ml_config()
    ml_config["final_refit"] = ["train_a", "validation"]
    ml_config_path.write_text(json.dumps(ml_config), encoding="utf-8")
    calls = []
    monkeypatch.setattr(
        training,
        "refit_and_evaluate",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    with pytest.raises(ValueError, match="final_refit"):
        training.train_and_evaluate(make_dataset(), config)

    assert calls == []


def test_main_entry_trains_saves_and_reloads_real_bundle_in_temporary_paths(tmp_path):
    config = make_project_config(tmp_path)
    dataset = make_dataset()
    dataset = replace(
        dataset,
        quality={
            **dataset.quality,
            "identity_provenance": deepcopy(IDENTITY_PROVENANCE),
        },
    )
    original_dataset = deepcopy(dataset)

    saved = training.train_and_evaluate(dataset, config)
    loaded = load_model_bundle(saved.artifact_paths["evaluation_model"])

    assert dataset == original_dataset
    assert set(saved.artifact_paths) == {
        "evaluation_model",
        "model_card",
        "evaluation",
        "feature_columns",
    }
    assert all(path.is_file() for path in saved.artifact_paths.values())
    assert loaded.model_id == saved.model_id
    assert loaded.feature_columns == saved.feature_columns == FEATURE_COLUMNS
    assert loaded.feature_schema_version == saved.feature_schema_version == SCHEMA_VERSION
    assert loaded.model_card == saved.model_card
    assert saved.model_card["identity_provenance"] == IDENTITY_PROVENANCE
    assert loaded.model_card["identity_provenance"] == IDENTITY_PROVENANCE
    assert loaded.evaluation == saved.evaluation
    probe = [[0.25] * len(FEATURE_COLUMNS), [0.75] * len(FEATURE_COLUMNS)]
    assert loaded.model.predict_proba(probe) == pytest.approx(
        saved.model.predict_proba(probe)
    )

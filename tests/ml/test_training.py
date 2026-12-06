import json
import math
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sklearn.ensemble import RandomForestClassifier

from contracts.types import FEATURE_COLUMNS, TemporalDataset
from devrescue.ml import training
from devrescue.ml.splits import validate_split_spec
from devrescue.ml.training import (
    _positive_class_scores,
    _select_threshold,
    _validate_split_dates,
    fit_and_select_threshold,
)


def read_ml_config():
    path = Path(__file__).resolve().parents[2] / "config" / "ml.json"
    return json.loads(path.read_text(encoding="utf-8"))


def read_split_spec():
    path = Path(__file__).resolve().parents[2] / "config" / "splits.json"
    return json.loads(path.read_text(encoding="utf-8"))


def isoformat(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def make_dataset(validation_labels=(1, 0, 1, 0)):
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
    rows.extend(
        [
            row("test", "dev:x1", "dev:y1", 1, 0.95),
            row("test", "dev:x2", "dev:y2", 0, 0.05),
        ]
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

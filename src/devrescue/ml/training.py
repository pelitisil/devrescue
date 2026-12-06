import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from numbers import Real
from typing import Any

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

from contracts.types import FEATURE_COLUMNS, ModelBundle, Row, TemporalDataset
from devrescue.config import ConfigError, ProjectConfig, parse_utc
from devrescue.errors import ModuleNotReady
from devrescue.ml.sampling import sample_training_negatives
from devrescue.ml.splits import canonical_split_periods

_THRESHOLDS = tuple(value / 10 for value in range(1, 10))
_CANONICAL_PERIODS = canonical_split_periods()
_PERIOD_ORDER = tuple(period.name for period in _CANONICAL_PERIODS)
_TRAIN_SPLITS = frozenset(("train_a", "train_b"))
_DATE_VALIDATION_SPLITS = ("train_a", "train_b", "validation")


@dataclass(frozen=True)
class TrainingResult:
    model: RandomForestClassifier
    feature_columns: tuple[str, ...]
    threshold: float
    validation: Row
    sampling: Row
    warnings: tuple[str, ...]


def train_and_evaluate(dataset: TemporalDataset, config: ProjectConfig) -> ModelBundle:
    """Tek RF, validation eşiği ve kilitli 2015 testi. Testle ayar yapılmaz."""
    raise ModuleNotReady("train_and_evaluate", "Kişi 3 — Nisanur Gören")


def fit_and_select_threshold(
    dataset: TemporalDataset,
    ml_config: Mapping[str, object],
) -> TrainingResult:
    _validate_ml_config(ml_config)
    if not isinstance(dataset, TemporalDataset):
        raise ValueError("dataset must be a TemporalDataset.")
    if not isinstance(dataset.feature_columns, tuple) or dataset.feature_columns != FEATURE_COLUMNS:
        raise ValueError("dataset.feature_columns must match FEATURE_COLUMNS in order.")
    if not isinstance(dataset.quality, dict):
        raise ValueError("dataset.quality must be an object.")
    if "sampling" in dataset.quality:
        raise ValueError(
            "fit_and_select_threshold requires the full candidate dataset; "
            "quality already contains sampling metadata."
        )
    if not isinstance(dataset.rows, tuple):
        raise ValueError("dataset.rows must be a tuple.")

    _validate_split_dates(dataset)
    validation_rows = [
        row for row in dataset.rows if row.get("split") == "validation"
    ]
    if not validation_rows:
        raise ValueError("validation split is empty.")
    validation_labels = [
        _binary_label(row, index, "validation")
        for index, row in enumerate(validation_rows)
    ]
    validation_features = _feature_matrix(validation_rows, "validation")

    full_training_rows = [
        row for row in dataset.rows if row.get("split") in _TRAIN_SPLITS
    ]
    full_training_features = _feature_matrix(full_training_rows, "training")
    sampled = sample_training_negatives(dataset)
    training_rows = [
        row for row in sampled.rows if row.get("split") in _TRAIN_SPLITS
    ]
    training_labels = [row["y"] for row in training_rows]
    features_by_key = {
        (row["cutoff"], row["u"], row["v"]): features
        for row, features in zip(
            full_training_rows, full_training_features, strict=True
        )
    }
    training_features = [
        features_by_key[(row["cutoff"], row["u"], row["v"])]
        for row in training_rows
    ]

    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=8,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        random_state=42,
    )
    model.fit(training_features, training_labels)

    validation_scores = _positive_class_scores(model, validation_features)
    threshold, threshold_scores = _select_threshold(validation_scores, validation_labels)
    validation_predictions = [
        int(score >= threshold) for score in validation_scores
    ]
    warnings = _validation_warnings(validation_labels, validation_predictions)
    metrics: Row = {
        "threshold": threshold,
        "precision": float(
            precision_score(validation_labels, validation_predictions, zero_division=0)
        ),
        "recall": float(
            recall_score(validation_labels, validation_predictions, zero_division=0)
        ),
        "f1": float(f1_score(validation_labels, validation_predictions, zero_division=0)),
        "confusion_matrix": confusion_matrix(
            validation_labels, validation_predictions, labels=[0, 1]
        ).tolist(),
        "class_counts": {
            "negative": sum(label == 0 for label in validation_labels),
            "positive": sum(label == 1 for label in validation_labels),
        },
        "row_count": len(validation_rows),
        "threshold_scores": threshold_scores,
    }

    return TrainingResult(
        model=model,
        feature_columns=FEATURE_COLUMNS,
        threshold=threshold,
        validation=metrics,
        sampling=sampled.quality["sampling"],
        warnings=warnings,
    )


def _validate_ml_config(ml_config: Mapping[str, object]) -> None:
    if not isinstance(ml_config, Mapping):
        raise ValueError("ml_config must be an object.")
    if ml_config.get("model") != "RandomForestClassifier":
        raise ValueError("ml_config.model must be 'RandomForestClassifier'.")

    parameters = ml_config.get("parameters")
    expected_parameters = {
        "n_estimators": 300,
        "max_depth": 8,
        "min_samples_leaf": 2,
        "class_weight": "balanced_subsample",
        "random_state": 42,
    }
    if not isinstance(parameters, Mapping) or set(parameters) != set(expected_parameters):
        raise ValueError("ml_config.parameters must contain exactly the PRD RF parameters.")
    for name, expected in expected_parameters.items():
        actual = parameters[name]
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(f"ml_config.parameters.{name} must be {expected!r}.")

    if type(ml_config.get("negative_sampling_ratio")) is not int:
        raise ValueError("ml_config.negative_sampling_ratio must be integer 5.")
    if ml_config["negative_sampling_ratio"] != 5:
        raise ValueError("ml_config.negative_sampling_ratio must be 5.")
    if ml_config.get("sampling_applies_to") != ["train_a", "train_b"]:
        raise ValueError("negative sampling must apply only to train_a and train_b.")
    if ml_config.get("threshold_candidates") != list(_THRESHOLDS):
        raise ValueError("ml_config.threshold_candidates must be 0.1 through 0.9.")
    if ml_config.get("threshold_tie_break") != "higher":
        raise ValueError("ml_config.threshold_tie_break must be 'higher'.")
    if ml_config.get("feature_columns") != list(FEATURE_COLUMNS):
        raise ValueError("ml_config.feature_columns must match FEATURE_COLUMNS in order.")


def _validate_split_dates(dataset: TemporalDataset) -> None:
    periods = dataset.quality.get("periods")
    if not isinstance(periods, Mapping):
        raise ValueError("dataset.quality.periods must contain validated split metadata.")

    canonical_periods = {period.name: period for period in _CANONICAL_PERIODS}
    for split in _PERIOD_ORDER:
        period = periods.get(split)
        metadata = period.get("metadata") if isinstance(period, Mapping) else None
        if not isinstance(metadata, Mapping):
            raise ValueError(f"dataset.quality.periods[{split!r}].metadata is required.")
        cutoff = _parse_utc(metadata.get("analysis_cutoff"), f"{split} analysis_cutoff")
        window_start = _parse_utc(metadata.get("window_start"), f"{split} window_start")
        window_end = _parse_utc(metadata.get("window_end"), f"{split} window_end")
        canonical_period = canonical_periods[split]
        if (
            cutoff != canonical_period.cutoff
            or window_start != canonical_period.feature_start
            or window_end != canonical_period.cutoff
        ):
            raise ValueError(f"metadata dates for split {split!r} do not match canonical PRD dates.")

    for index, row in enumerate(dataset.rows):
        if not isinstance(row, dict):
            raise ValueError(f"dataset.rows[{index}] must be an object.")
        split = row.get("split")
        if not isinstance(split, str) or split not in _PERIOD_ORDER:
            raise ValueError(f"dataset.rows[{index}].split is unknown: {split!r}.")
        if split not in _DATE_VALIDATION_SPLITS:
            continue
        cutoff = _parse_utc(row.get("cutoff"), f"dataset.rows[{index}].cutoff")
        label_end = _parse_utc(row.get("label_end"), f"dataset.rows[{index}].label_end")
        canonical_period = canonical_periods[split]
        if cutoff != canonical_period.cutoff or label_end != canonical_period.label_end:
            raise ValueError(
                f"dataset.rows[{index}] dates do not match the canonical PRD {split} period."
            )


def _parse_utc(value: object, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a timezone-aware UTC ISO 8601 string.")
    try:
        return parse_utc(value)
    except ConfigError as error:
        raise ValueError(f"{field} must be a timezone-aware UTC ISO 8601 string.") from error


def _binary_label(row: Row, index: int, split: str) -> int:
    label = row.get("y")
    if type(label) is not int or label not in (0, 1):
        raise ValueError(f"{split} row {index} y must be integer 0 or 1.")
    return label


def _feature_matrix(rows: Sequence[Row], split: str) -> list[list[float]]:
    matrix = []
    for index, row in enumerate(rows):
        values = []
        for feature in FEATURE_COLUMNS:
            if feature not in row:
                raise ValueError(f"{split} row {index} is missing feature {feature!r}.")
            value = row[feature]
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"{split} row {index} feature {feature!r} must be numeric.")
            try:
                numeric_value = float(value)
            except (OverflowError, ValueError) as error:
                raise ValueError(
                    f"{split} row {index} feature {feature!r} must be finite."
                ) from error
            if not math.isfinite(numeric_value):
                raise ValueError(f"{split} row {index} feature {feature!r} must be finite.")
            values.append(numeric_value)
        matrix.append(values)
    return matrix


def _positive_class_scores(model: Any, features: Sequence[Sequence[float]]) -> list[float]:
    classes = list(model.classes_)
    positive_columns = [
        index for index, label in enumerate(classes) if not isinstance(label, bool) and label == 1
    ]
    if len(positive_columns) != 1:
        raise ValueError("fitted model must have exactly one positive class 1 column.")

    probabilities = model.predict_proba(features)
    if len(probabilities) != len(features):
        raise ValueError("predict_proba returned an unexpected number of rows.")
    positive_scores = []
    for index, row in enumerate(probabilities):
        if len(row) != len(classes):
            raise ValueError(f"predict_proba row {index} does not match model.classes_.")
        score = float(row[positive_columns[0]])
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            raise ValueError(f"positive class probability at row {index} is invalid.")
        positive_scores.append(score)
    return positive_scores


def _select_threshold(
    scores: Sequence[float],
    labels: Sequence[int],
) -> tuple[float, list[Row]]:
    if not scores or len(scores) != len(labels):
        raise ValueError("threshold selection requires matching non-empty scores and labels.")

    best_threshold = _THRESHOLDS[0]
    best_f1 = -1.0
    threshold_scores = []
    for threshold in _THRESHOLDS:
        predictions = [int(score >= threshold) for score in scores]
        validation_f1 = float(f1_score(labels, predictions, zero_division=0))
        threshold_scores.append({"threshold": threshold, "f1": validation_f1})
        if validation_f1 >= best_f1:
            best_threshold = threshold
            best_f1 = validation_f1
    return best_threshold, threshold_scores


def _validation_warnings(labels: Sequence[int], predictions: Sequence[int]) -> tuple[str, ...]:
    warnings = []
    if len(set(labels)) == 1:
        warnings.append("Validation contains a single class.")
    if not any(labels):
        warnings.append("Validation contains no positive labels; recall is undefined.")
    if not any(predictions):
        warnings.append("Validation predicts no positives; precision is undefined.")
    return tuple(warnings)

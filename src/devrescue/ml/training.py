import hashlib
import json
import math
import platform
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from importlib.metadata import version
from numbers import Real
from typing import Any

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

from contracts.types import FEATURE_COLUMNS, SCHEMA_VERSION, ModelBundle, Row, TemporalDataset
from devrescue.config import ConfigError, ProjectConfig, parse_utc
from devrescue.ml.artifacts import assert_artifact_paths_available, save_model_bundle
from devrescue.ml.coverage import APPROVED_PROXY, LIMITATION, effective_limit, validate_proxy
from devrescue.ml.sampling import sample_training_negatives
from devrescue.ml.splits import canonical_split_periods

_THRESHOLDS = tuple(value / 10 for value in range(1, 10))
_CANONICAL_PERIODS = canonical_split_periods()
_PERIOD_ORDER = tuple(period.name for period in _CANONICAL_PERIODS)
_TRAIN_SPLITS = frozenset(("train_a", "train_b"))
_DATE_VALIDATION_SPLITS = ("train_a", "train_b", "validation")
SHA_REFERENCE_VERSION = "rxjava-sha-account-2026-12-06-v1"
SHA_REFERENCE_MANIFEST_HASH = "7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852"
_RF_PARAMETERS = {
    "n_estimators": 300,
    "max_depth": 8,
    "min_samples_leaf": 2,
    "class_weight": "balanced_subsample",
    "random_state": 42,
}


@dataclass(frozen=True)
class TrainingResult:
    model: RandomForestClassifier
    feature_columns: tuple[str, ...]
    threshold: float
    validation: Row
    sampling: Row
    warnings: tuple[str, ...]


def train_and_evaluate(dataset: TemporalDataset, config: ProjectConfig) -> ModelBundle:
    if not isinstance(config, ProjectConfig):
        raise ValueError("config must be a ProjectConfig.")
    ml_config_path = config.root / "config" / "ml.json"
    try:
        ml_config = json.loads(ml_config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"ML yapılandırması okunamadı: {ml_config_path}") from error
    if not isinstance(ml_config, dict):
        raise ConfigError("config/ml.json must contain a JSON object.")

    _validate_ml_config(ml_config)
    _validate_refit_config(ml_config)
    model_path = config.resolve("model_path")
    assert_artifact_paths_available(model_path)
    bundle = refit_and_evaluate(dataset, ml_config)
    return save_model_bundle(bundle, model_path)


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
    _validate_observed_horizons(dataset, ml_config)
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

    model = _new_random_forest()
    model.fit(training_features, training_labels)

    validation_scores = _positive_class_scores(model, validation_features)
    threshold, threshold_scores = _select_threshold(validation_scores, validation_labels)
    metrics, warnings = _classification_metrics(
        validation_labels,
        validation_scores,
        threshold,
        "Validation",
    )
    metrics["threshold_scores"] = threshold_scores
    if dataset.quality.get("coverage_status") == "assumed":
        metrics.update(_coverage_fields(dataset.quality))
        warnings = (*warnings, LIMITATION)

    return TrainingResult(
        model=model,
        feature_columns=FEATURE_COLUMNS,
        threshold=threshold,
        validation=metrics,
        sampling=sampled.quality["sampling"],
        warnings=warnings,
    )


def refit_and_evaluate(
    dataset: TemporalDataset,
    ml_config: Mapping[str, object],
) -> ModelBundle:
    _validate_ml_config(ml_config)
    _validate_refit_config(ml_config)
    if not isinstance(dataset, TemporalDataset):
        raise ValueError("dataset must be a TemporalDataset.")
    if not isinstance(dataset.quality, dict):
        raise ValueError("dataset.quality must be an object.")
    quality_metadata = _model_card_quality_metadata(dataset.quality)

    selection = fit_and_select_threshold(dataset, ml_config)
    canonical_periods = {period.name: period for period in _CANONICAL_PERIODS}
    test_period = canonical_periods["test"]
    test_rows = [row for row in dataset.rows if row.get("split") == "test"]
    if not test_rows:
        raise ValueError("test split is empty.")

    coverage = _coverage_fields(dataset.quality)
    for index, row in enumerate(test_rows):
        cutoff = _parse_utc(row.get("cutoff"), f"test row {index} cutoff")
        label_end = _parse_utc(row.get("label_end"), f"test row {index} label_end")
        if cutoff != test_period.cutoff or label_end != test_period.label_end:
            raise ValueError(f"test row {index} dates do not match the canonical test period.")
    test_labels = [
        _binary_label(row, index, "test")
        for index, row in enumerate(test_rows)
    ]
    test_features = _feature_matrix(test_rows, "test")

    sampled = sample_training_negatives(dataset)
    sampled_training_rows = [
        row for row in sampled.rows if row.get("split") in _TRAIN_SPLITS
    ]
    validation_rows = [
        row for row in dataset.rows if row.get("split") == "validation"
    ]
    validation_labels = [
        _binary_label(row, index, "validation")
        for index, row in enumerate(validation_rows)
    ]
    validation_features = _feature_matrix(validation_rows, "final validation")
    training_labels = [
        _binary_label(row, index, "training")
        for index, row in enumerate(sampled_training_rows)
    ]
    training_features = _feature_matrix(sampled_training_rows, "final training")

    final_rows = [*sampled_training_rows, *validation_rows]
    final_labels = [*training_labels, *validation_labels]
    final_features = [*training_features, *validation_features]
    if set(final_labels) != {0, 1}:
        raise ValueError("final refit pool must contain both positive and negative classes.")

    final_model = _new_random_forest()
    final_model.fit(final_features, final_labels)
    test_scores = _positive_class_scores(final_model, test_features)
    test_metrics, test_warnings = _classification_metrics(
        test_labels,
        test_scores,
        selection.threshold,
        "Test",
    )

    if coverage.get("coverage_status") == "assumed":
        test_warnings = (*test_warnings, LIMITATION)
    evaluation: Row = {
        "validation": {
            **selection.validation,
            **_coverage_fields(dataset.quality["periods"]["validation"]),
            "period": "validation",
            "cutoff": _utc_isoformat(canonical_periods["validation"].cutoff),
            "label_end": _utc_isoformat(canonical_periods["validation"].label_end),
            "warnings": list(selection.warnings),
        },
        "test": {
            **test_metrics,
            "period": "test",
            "cutoff": _utc_isoformat(test_period.cutoff),
            "label_end": _utc_isoformat(test_period.label_end),
            **_coverage_fields(dataset.quality["periods"]["test"]),
            "warnings": list(test_warnings),
        },
    }

    package_versions = {
        "python": platform.python_version(),
        "numpy": version("numpy"),
        "scikit-learn": version("scikit-learn"),
        "scipy": version("scipy"),
    }
    source_metadata = {
        split: deepcopy(dataset.quality["periods"][split]["metadata"])
        for split in _PERIOD_ORDER
    }
    period_details = {
        period.name: {
            **_coverage_fields(dataset.quality["periods"][period.name]),
            "feature_start": _utc_isoformat(period.feature_start),
            "cutoff": _utc_isoformat(period.cutoff),
            "label_end": _utc_isoformat(period.label_end),
        }
        for period in _CANONICAL_PERIODS
    }
    final_class_counts = {
        "negative": sum(label == 0 for label in final_labels),
        "positive": sum(label == 1 for label in final_labels),
        "total": len(final_labels),
    }
    model_card: Row = {
        "model": "RandomForestClassifier",
        "periods": period_details,
        "training_periods": ["train_a", "train_b"],
        "validation_period": "validation",
        "test_period": "test",
        "final_refit_periods": ["train_a", "train_b", "validation"],
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_schema_version": SCHEMA_VERSION,
        "parameters": dict(_RF_PARAMETERS),
        "seed": _RF_PARAMETERS["random_state"],
        "threshold": selection.threshold,
        "sampling": deepcopy(sampled.quality["sampling"]),
        "final_fit_class_counts": final_class_counts,
        "source_metadata": source_metadata,
        **quality_metadata,
        **coverage,
        "identity_standardization_assumption": (
            "Historical link prediction uses backward-standardized identities; "
            "identity observation time is not treated as historical event time."
        ),
        "probability_calibration": "uncalibrated",
        "package_versions": package_versions,
    }
    model_id = _stable_model_id(
        final_model,
        final_rows,
        final_features,
        final_labels,
        selection.threshold,
        model_card,
    )
    return ModelBundle(
        model=final_model,
        model_id=model_id,
        feature_columns=FEATURE_COLUMNS,
        feature_schema_version=SCHEMA_VERSION,
        model_card=model_card,
        evaluation=evaluation,
        artifact_paths={},
    )


def _validate_ml_config(ml_config: Mapping[str, object]) -> None:
    if not isinstance(ml_config, Mapping):
        raise ValueError("ml_config must be an object.")
    if ml_config.get("model") != "RandomForestClassifier":
        raise ValueError("ml_config.model must be 'RandomForestClassifier'.")

    parameters = ml_config.get("parameters")
    if not isinstance(parameters, Mapping) or set(parameters) != set(_RF_PARAMETERS):
        raise ValueError("ml_config.parameters must contain exactly the PRD RF parameters.")
    for name, expected in _RF_PARAMETERS.items():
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


def _validate_refit_config(ml_config: Mapping[str, object]) -> None:
    if ml_config.get("final_refit") != ["train_a", "train_b", "validation"]:
        raise ValueError("ml_config.final_refit must be ['train_a', 'train_b', 'validation'].")
    if ml_config.get("test_usage") != "evaluate_once_after_freeze":
        raise ValueError(
            "ml_config.test_usage must be 'evaluate_once_after_freeze'."
        )


def _new_random_forest() -> RandomForestClassifier:
    return RandomForestClassifier(**_RF_PARAMETERS)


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


def _coverage_fields(record: Mapping) -> Row:
    keys = ("observed_until", "label_horizon_status", *APPROVED_PROXY)
    return {key: record[key] for key in keys if key in record}


def _validate_observed_horizons(
    dataset: TemporalDataset, ml_config: Mapping | None = None
) -> None:
    quality = dataset.quality
    periods = quality["periods"]
    assumed = any(
        APPROVED_PROXY.keys() & record.keys()
        for record in (quality, *(periods[name] for name in _PERIOD_ORDER))
    )
    if assumed:
        validate_proxy((ml_config or {}).get("assumed_coverage"))
        expected = dict(
            APPROVED_PROXY, observed_until=None, label_horizon_status="INCOMPLETE_HORIZON"
        )
        provenance = quality.get("identity_provenance")
        if (
            _coverage_fields(quality) != expected
            or not isinstance(provenance, Mapping)
            or "observed_until" not in provenance
            or provenance["observed_until"] is not None
            or APPROVED_PROXY.keys() & provenance.keys()
        ):
            raise ValueError("Inconsistent assumed coverage or identity_provenance.")
    elif quality.get("label_horizon_status", "COMPLETE_HORIZON") != "COMPLETE_HORIZON":
        raise ValueError("Incomplete provider horizon without assumed coverage.")

    for period in _CANONICAL_PERIODS:
        record = periods[period.name]
        if assumed:
            if _coverage_fields(record) != expected:
                raise ValueError(f"{period.name}: inconsistent assumed coverage.")
            effective_limit(period, None, APPROVED_PROXY)
        else:
            if record.get("label_horizon_status", "COMPLETE_HORIZON") != "COMPLETE_HORIZON":
                raise ValueError(f"{period.name}: unverified horizon_status.")
            observed = _parse_utc(record.get("observed_until"), f"{period.name} observed_until")
            effective_limit(period, observed, None)


def _model_card_quality_metadata(quality: Mapping[str, object]) -> Row:
    keys = ("source_file_version", "identity_map_version", "real_data_integration")
    values = {
        key: deepcopy(quality[key]) if key in quality else None
        for key in keys
    }
    missing = [key for key, value in values.items() if value is None]
    limitations = []
    if quality.get("coverage_status") == "assumed":
        limitations.append(LIMITATION)
    if missing:
        limitations.append(
            f"dataset.quality does not provide values for: {', '.join(missing)}."
        )

    provenance_fields = (
        "identity_policy",
        "sha_reference_version",
        "sha_reference_manifest_hash",
        "observed_until",
        "sha_observed_on",
    )
    provenance_value = quality.get("identity_provenance")
    if provenance_value is not None and not isinstance(provenance_value, Mapping):
        raise ValueError("dataset.quality.identity_provenance must be an object.")

    provenance = (
        deepcopy(dict(provenance_value))
        if isinstance(provenance_value, Mapping)
        else None
    )
    missing_provenance = (
        list(provenance_fields)
        if provenance is None
        else [
            field
            for field in provenance_fields
            if field not in provenance or provenance[field] is None
        ]
    )
    if provenance is not None:
        _validate_identity_provenance(provenance)
    if missing_provenance:
        if provenance is None:
            limitations.append(
                "dataset.quality.identity_provenance is absent; identity provenance "
                f"is not recorded for this model (missing: {', '.join(missing_provenance)})."
            )
        else:
            limitations.append(
                "dataset.quality.identity_provenance is incomplete; "
                f"missing fields: {', '.join(missing_provenance)}."
            )
    return {
        **values,
        **{
            key: deepcopy(quality[key])
            for key in ("status", "warnings", "coverage_warnings")
            if key in quality
        },
        "identity_provenance": provenance,
        "limitations": limitations,
    }


def _validate_identity_provenance(provenance: Mapping[str, object]) -> None:
    policy = provenance.get("identity_policy")
    if policy is not None and (
        not isinstance(policy, str)
        or policy
        not in ("strict_historical", "retrospective_sha_standardization")
    ):
        raise ValueError(
            "dataset.quality.identity_provenance.identity_policy must be "
            "'strict_historical' or 'retrospective_sha_standardization'."
        )

    if provenance.get("observed_until") is not None:
        _parse_utc(
            provenance["observed_until"],
            "dataset.quality.identity_provenance.observed_until",
        )

    sha_values = (
        provenance.get("sha_reference_version"),
        provenance.get("sha_reference_manifest_hash"),
        provenance.get("sha_observed_on"),
    )
    if policy == "retrospective_sha_standardization" or any(
        value is not None for value in sha_values
    ):
        version_value, manifest_hash, observed_on = sha_values
        if version_value is not None and version_value != SHA_REFERENCE_VERSION:
            raise ValueError(
                "dataset.quality.identity_provenance.sha_reference_version must be "
                f"'{SHA_REFERENCE_VERSION}'."
            )
        if manifest_hash is not None and manifest_hash != SHA_REFERENCE_MANIFEST_HASH:
            raise ValueError(
                "dataset.quality.identity_provenance.sha_reference_manifest_hash "
                f"must be '{SHA_REFERENCE_MANIFEST_HASH}'."
            )
        if observed_on is not None:
            try:
                valid_observed_on = (
                    isinstance(observed_on, str)
                    and date.fromisoformat(observed_on).isoformat() == observed_on
                )
            except ValueError:
                valid_observed_on = False
            if not valid_observed_on:
                raise ValueError(
                    "dataset.quality.identity_provenance.sha_observed_on "
                    "must be a valid ISO 8601 calendar date (YYYY-MM-DD)."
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


def _classification_metrics(
    labels: Sequence[int],
    scores: Sequence[float],
    threshold: float,
    period: str,
) -> tuple[Row, tuple[str, ...]]:
    predictions = [int(score >= threshold) for score in scores]
    metrics: Row = {
        "threshold": threshold,
        "precision": float(precision_score(labels, predictions, zero_division=0)),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "f1": float(f1_score(labels, predictions, zero_division=0)),
        "confusion_matrix": confusion_matrix(labels, predictions, labels=[0, 1]).tolist(),
        "class_counts": {
            "negative": sum(label == 0 for label in labels),
            "positive": sum(label == 1 for label in labels),
        },
        "row_count": len(labels),
    }
    return metrics, _classification_warnings(labels, predictions, period)


def _classification_warnings(
    labels: Sequence[int],
    predictions: Sequence[int],
    period: str,
) -> tuple[str, ...]:
    warnings = []
    if len(set(labels)) == 1:
        warnings.append(f"{period} contains a single class.")
    if not any(labels):
        warnings.append(f"{period} contains no positive labels; recall is undefined.")
    if not any(predictions):
        warnings.append(f"{period} predicts no positives; precision is undefined.")
    return tuple(warnings)


def _stable_model_id(
    model: RandomForestClassifier,
    fit_rows: Sequence[Row],
    fit_features: Sequence[Sequence[float]],
    fit_labels: Sequence[int],
    threshold: float,
    model_card: Row,
) -> str:
    fit_data = [
        {
            "split": row["split"],
            "cutoff": row["cutoff"],
            "u": row["u"],
            "v": row["v"],
            "y": label,
            "features": list(features),
        }
        for row, features, label in zip(fit_rows, fit_features, fit_labels, strict=True)
    ]
    forest = []
    for estimator in model.estimators_:
        tree = estimator.tree_
        forest.append(
            {
                "children_left": tree.children_left.tolist(),
                "children_right": tree.children_right.tolist(),
                "feature": tree.feature.tolist(),
                "threshold": tree.threshold.tolist(),
                "value": tree.value.tolist(),
            }
        )
    trace = {
        "parameters": model_card["parameters"],
        "feature_columns": model_card["feature_columns"],
        "feature_schema_version": model_card["feature_schema_version"],
        "threshold": threshold,
        "sampling": model_card["sampling"],
        "source_metadata": {
            split: model_card["source_metadata"][split]
            for split in ("train_a", "train_b", "validation")
        },
        "coverage": _coverage_fields(model_card),
        "quality_metadata": {
            key: model_card[key]
            for key in (
                "source_file_version",
                "identity_map_version",
                "real_data_integration",
            )
        },
        "package_versions": model_card["package_versions"],
        "fit_data": fit_data,
        "forest": forest,
    }
    serialized = json.dumps(
        trace,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return f"devrescue-rf-{hashlib.sha256(serialized).hexdigest()[:20]}"


def _utc_isoformat(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")

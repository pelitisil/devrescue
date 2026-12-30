import json
import math
import os
import pickle
import tempfile
import zlib
from collections.abc import Mapping
from dataclasses import replace
from numbers import Real
from pathlib import Path, PureWindowsPath
from typing import Any

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import NotFittedError
from sklearn.utils.validation import check_is_fitted

from contracts.types import FEATURE_COLUMNS, SCHEMA_VERSION, ModelBundle

_SIDECAR_FILENAMES = {
    "model_card": "model_card.json",
    "evaluation": "evaluation.json",
    "feature_columns": "feature_columns.json",
}


def save_model_bundle(bundle: ModelBundle, model_path: str | Path) -> ModelBundle:
    paths = _artifact_paths(model_path)
    _validate_bundle(bundle)
    payloads = {
        paths["model_card"]: _encode_json(bundle.model_card),
        paths["evaluation"]: _encode_json(bundle.evaluation),
        paths["feature_columns"]: _encode_json(
            {
                "feature_columns": list(bundle.feature_columns),
                "feature_schema_version": bundle.feature_schema_version,
            }
        ),
    }

    parent = paths["evaluation_model"].parent
    parent.mkdir(parents=True, exist_ok=True)
    assert_artifact_paths_available(model_path)

    temporary_paths: list[Path] = []
    published_paths: list[Path] = []
    completed = False
    try:
        model_temp = _temporary_path(parent)
        temporary_paths.append(model_temp)
        joblib.dump(replace(bundle, artifact_paths={}), model_temp, compress=3)
        with model_temp.open("r+b") as stream:
            os.fsync(stream.fileno())

        for destination, content in payloads.items():
            temporary = _temporary_path(parent)
            temporary_paths.append(temporary)
            temporary.write_text(content, encoding="utf-8", newline="\n")

        staged = [(model_temp, paths["evaluation_model"])]
        staged.extend(
            (temporary, destination)
            for temporary, destination in zip(
                temporary_paths[1:], payloads, strict=True
            )
        )
        for temporary, destination in staged:
            os.link(temporary, destination)
            published_paths.append(destination)
        completed = True
    except OSError as error:
        raise OSError(f"Could not write ModelBundle artifacts: {error}") from error
    finally:
        if not completed:
            for published in published_paths:
                published.unlink(missing_ok=True)
        for temporary in temporary_paths:
            temporary.unlink(missing_ok=True)

    return replace(bundle, artifact_paths=paths)


def load_model_bundle(model_path: str | Path) -> ModelBundle:
    paths = _artifact_paths(model_path)
    try:
        bundle = joblib.load(paths["evaluation_model"])
    except (
        OSError,
        EOFError,
        ValueError,
        TypeError,
        ImportError,
        AttributeError,
        pickle.UnpicklingError,
        zlib.error,
    ) as error:
        raise ValueError(f"Could not load trusted local model artifact: {error}") from error

    _validate_bundle(bundle)
    model_card = _read_json(paths["model_card"], "model_card.json")
    evaluation = _read_json(paths["evaluation"], "evaluation.json")
    feature_columns = _read_json(paths["feature_columns"], "feature_columns.json")

    expected_card = json.loads(_encode_json(bundle.model_card))
    if not _has_current_schema(model_card) or model_card != expected_card:
        raise ValueError("model_card.json does not match the saved ModelBundle.")
    if evaluation != json.loads(_encode_json(bundle.evaluation)):
        raise ValueError("evaluation.json does not match the saved ModelBundle.")
    expected_features = {
        "feature_columns": list(bundle.feature_columns),
        "feature_schema_version": bundle.feature_schema_version,
    }
    if not _has_current_schema(feature_columns) or feature_columns != expected_features:
        raise ValueError("feature_columns.json does not match the saved ModelBundle.")

    return replace(bundle, artifact_paths=paths)


def assert_artifact_paths_available(model_path: str | Path) -> None:
    paths = _artifact_paths(model_path)
    existing = [str(path) for path in paths.values() if os.path.lexists(path)]
    if existing:
        raise FileExistsError(
            "ModelBundle artifact output already exists: " + ", ".join(existing)
        )


def _artifact_paths(model_path: str | Path) -> dict[str, Path]:
    supplied_path = Path(model_path).expanduser()
    if PureWindowsPath(supplied_path).drive.startswith("\\\\"):
        raise ValueError("ModelBundle artifacts must use a local filesystem path.")
    model = supplied_path.resolve()
    paths = {"evaluation_model": model}
    paths.update(
        {
            key: model.parent / filename
            for key, filename in _SIDECAR_FILENAMES.items()
        }
    )
    if len(set(paths.values())) != len(paths):
        raise ValueError("model_path conflicts with a required JSON sidecar path.")
    return paths


def _validate_bundle(bundle: Any) -> None:
    if not isinstance(bundle, ModelBundle):
        raise ValueError("Saved artifact must contain a ModelBundle.")
    if not isinstance(bundle.model, RandomForestClassifier):
        raise ValueError("ModelBundle.model must be a RandomForestClassifier.")
    try:
        check_is_fitted(bundle.model)
    except (NotFittedError, TypeError, AttributeError) as error:
        raise ValueError("ModelBundle.model must be a fitted classifier.") from error
    if getattr(bundle.model, "n_features_in_", None) != len(FEATURE_COLUMNS):
        raise ValueError("Fitted model must use exactly six features.")
    if hasattr(bundle.model, "feature_names_in_") and tuple(
        str(name) for name in bundle.model.feature_names_in_
    ) != FEATURE_COLUMNS:
        raise ValueError("Fitted model feature order does not match FEATURE_COLUMNS.")
    if tuple(getattr(bundle.model, "classes_", ())) != (0, 1):
        raise ValueError("Fitted model classes must be ordered as integer labels [0, 1].")
    if not isinstance(bundle.model_id, str) or not bundle.model_id.strip():
        raise ValueError("ModelBundle.model_id must be a non-empty string.")
    if not isinstance(bundle.feature_columns, tuple) or bundle.feature_columns != FEATURE_COLUMNS:
        raise ValueError("ModelBundle.feature_columns must match FEATURE_COLUMNS in order.")
    if (
        type(bundle.feature_schema_version) is not int
        or bundle.feature_schema_version != SCHEMA_VERSION
    ):
        raise ValueError("ModelBundle.feature_schema_version does not match the schema.")
    if not isinstance(bundle.model_card, dict) or not isinstance(bundle.evaluation, dict):
        raise ValueError("ModelBundle model_card and evaluation must be JSON objects.")
    if bundle.model_card.get("feature_columns") != list(FEATURE_COLUMNS):
        raise ValueError("ModelBundle model_card feature order does not match the schema.")
    if not _has_current_schema(bundle.model_card):
        raise ValueError("ModelBundle model_card feature schema version is invalid.")

    card_threshold = _validated_threshold(bundle.model_card.get("threshold"), "model_card")
    for split in ("validation", "test"):
        result = bundle.evaluation.get(split)
        if not isinstance(result, Mapping):
            raise ValueError(f"ModelBundle.evaluation.{split} must be an object.")
        threshold = _validated_threshold(result.get("threshold"), f"evaluation.{split}")
        if threshold != card_threshold:
            raise ValueError(f"ModelBundle threshold is inconsistent for {split}.")

    _encode_json(bundle.model_card)
    _encode_json(bundle.evaluation)


def _validated_threshold(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} threshold must be a finite number in [0, 1].")
    threshold = float(value)
    if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        raise ValueError(f"{field} threshold must be a finite number in [0, 1].")
    return threshold


def _encode_json(value: Any) -> str:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ) + "\n"
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"Artifact metadata is not valid standard JSON: {error}") from error


def _has_current_schema(data: Any) -> bool:
    if not isinstance(data, Mapping):
        return False
    version = data.get("feature_schema_version")
    return type(version) is int and version == SCHEMA_VERSION


def _read_json(path: Path, label: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read {label}: {error}") from error


def _temporary_path(parent: Path) -> Path:
    descriptor, name = tempfile.mkstemp(prefix=".devrescue-", suffix=".tmp", dir=parent)
    os.close(descriptor)
    return Path(name)

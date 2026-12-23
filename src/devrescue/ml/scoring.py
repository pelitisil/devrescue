from collections.abc import Mapping
from datetime import date, datetime, timedelta
from numbers import Integral

import numpy as np
from sklearn.exceptions import NotFittedError
from sklearn.utils.validation import check_is_fitted

from contracts.types import (
    FEATURE_COLUMNS,
    SCHEMA_VERSION,
    AnalysisContext,
    GraphSnapshot,
    Metadata,
    ModelBundle,
    PairScore,
)
from devrescue.ml.candidates import (
    _canonical_pairs,
    _identifier,
    _validate_ml_snapshot,
    _validate_ml_status,
)
from devrescue.ml.features import compute_pair_features
from devrescue.ml.splits import canonical_split_periods
from devrescue.ml.training import SHA_REFERENCE_MANIFEST_HASH, SHA_REFERENCE_VERSION

_FINAL_REFIT_PERIODS = ("train_a", "train_b", "validation")


def score_pairs(
    context: AnalysisContext, pairs: list[tuple[str, str]], model: ModelBundle | None
) -> list[PairScore]:
    if not isinstance(context, AnalysisContext):
        raise ValueError("context must be an AnalysisContext.")
    if not isinstance(context.metadata, Metadata):
        raise ValueError("context.metadata must be a Metadata value.")
    if not isinstance(context.ml_snapshot, GraphSnapshot):
        raise ValueError("context.ml_snapshot must be a GraphSnapshot.")
    metadata = context.metadata
    snapshot = context.ml_snapshot
    if type(metadata.schema_version) is not int or metadata.schema_version != SCHEMA_VERSION:
        raise ValueError("context.metadata.schema_version must match the current schema.")
    _validate_ml_status(metadata.status, "context metadata")
    if not _is_utc_datetime(metadata.analysis_cutoff):
        raise ValueError("context.metadata.analysis_cutoff must be a timezone-aware UTC datetime.")

    developers, _, _, _ = _validate_ml_snapshot(snapshot)
    if metadata.analysis_cutoff != snapshot.metadata.analysis_cutoff:
        raise ValueError(
            "context and ML snapshot analysis_cutoff values must match."
        )
    if (metadata.window_start is None) != (metadata.window_end is None):
        raise ValueError("context metadata must provide both window_start and window_end.")
    if metadata.window_start is not None and (
        not _is_utc_datetime(metadata.window_start)
        or not _is_utc_datetime(metadata.window_end)
        or metadata.window_start != snapshot.metadata.window_start
        or metadata.window_end != snapshot.metadata.window_end
    ):
        raise ValueError("context and ML snapshot window metadata must match.")

    if not isinstance(pairs, list):
        raise ValueError("pairs must be a list of two-item tuples.")
    canonical_pairs = []
    for index, pair in enumerate(pairs):
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError(f"pairs[{index}] must be a two-item tuple.")
        u = _identifier(pair[0], f"pairs[{index}] developer")
        v = _identifier(pair[1], f"pairs[{index}] developer")
        canonical_pairs.append((u, v) if u < v else (v, u))

    history_pairs = _canonical_pairs(context.history_social_pairs, "history_social_pairs")
    current_pairs = _canonical_pairs(
        [
            (edge["src"], edge["dst"])
            for edge in snapshot.social_edges
        ],
        "ml_snapshot.social_edges",
    )
    if not current_pairs.issubset(history_pairs):
        raise ValueError(
            "history_social_pairs must include every current ML snapshot social edge."
        )

    eligible_pairs = {
        pair
        for pair in canonical_pairs
        if pair[0] != pair[1]
        and pair[0] in developers
        and pair[1] in developers
        and pair not in history_pairs
    }
    model_id = (
        model.model_id
        if isinstance(model, ModelBundle)
        and isinstance(model.model_id, str)
        and model.model_id.strip()
        else None
    )
    unavailable_reason = (
        _model_unavailability_reason(
            model,
            snapshot.metadata.analysis_cutoff,
            context.quality,
        )
        if eligible_pairs
        else None
    )

    scored: dict[tuple[str, str], float] = {}
    if eligible_pairs and unavailable_reason is None:
        ordered_pairs = sorted(eligible_pairs)
        feature_rows = []
        for pair in ordered_pairs:
            features = compute_pair_features(snapshot, pair)
            feature_rows.append([features[column] for column in FEATURE_COLUMNS])
        raw_probabilities = model.model.predict_proba(feature_rows)
        try:
            probabilities = np.asarray(raw_probabilities, dtype=float)
        except (TypeError, ValueError, OverflowError):
            probabilities = np.asarray([], dtype=float)
        classes = tuple(model.model.classes_)
        positive_index = next(index for index, label in enumerate(classes) if label == 1)
        if probabilities.shape != (len(ordered_pairs), len(classes)):
            unavailable_reason = "model.predict_proba returned an incompatible shape."
        elif not np.isfinite(probabilities).all() or (
            (probabilities < 0.0) | (probabilities > 1.0)
        ).any():
            unavailable_reason = (
                "model.predict_proba returned probabilities outside finite [0, 1]."
            )
        else:
            scored = {
                pair: float(probabilities[index, positive_index])
                for index, pair in enumerate(ordered_pairs)
            }

    results = []
    for pair in canonical_pairs:
        u, v = pair
        if u == v:
            eligible = False
            reason = "self-pairs are not eligible for scoring."
        elif u not in developers or v not in developers:
            eligible = False
            reason = "both developers must belong to the ML snapshot U6."
        elif pair in history_pairs:
            eligible = False
            reason = "the pair already has a historical social connection."
        elif unavailable_reason is not None:
            eligible = True
            reason = unavailable_reason
        else:
            eligible = True
            reason = "eligible new U6 pair scored with the fitted model."

        score = scored.get(pair)
        results.append(
            PairScore(
                u=u,
                v=v,
                score=score,
                score_type="rf_uncalibrated" if score is not None else "unavailable",
                eligible=eligible,
                reason=reason,
                model_id=model_id,
                feature_cutoff=snapshot.metadata.analysis_cutoff,
            )
        )
    return results


def _model_unavailability_reason(
    bundle: ModelBundle | None,
    inference_cutoff: datetime,
    context_quality: object,
) -> str | None:
    if not isinstance(bundle, ModelBundle):
        return "a compatible ModelBundle is unavailable."
    if not isinstance(bundle.model_id, str) or not bundle.model_id.strip():
        return "ModelBundle.model_id must be a non-empty string."
    if bundle.feature_columns != FEATURE_COLUMNS:
        return "ModelBundle.feature_columns do not match FEATURE_COLUMNS."
    if (
        type(bundle.feature_schema_version) is not int
        or bundle.feature_schema_version != SCHEMA_VERSION
    ):
        return "ModelBundle.feature_schema_version does not match the current schema."
    if not isinstance(bundle.model_card, Mapping):
        return "ModelBundle.model_card must be an object."
    if bundle.model_card.get("feature_columns") != list(FEATURE_COLUMNS):
        return "model_card feature_columns do not match FEATURE_COLUMNS."
    if (
        type(bundle.model_card.get("feature_schema_version")) is not int
        or bundle.model_card.get("feature_schema_version") != SCHEMA_VERSION
    ):
        return "model_card feature_schema_version does not match the current schema."
    provenance_reason = _identity_provenance_reason(context_quality, bundle.model_card)
    if provenance_reason is not None:
        return provenance_reason

    model = bundle.model
    predict_proba = getattr(model, "predict_proba", None)
    if not callable(predict_proba):
        return "model does not provide predict_proba."
    try:
        check_is_fitted(model)
    except (NotFittedError, TypeError, AttributeError):
        return "model is not fitted."

    feature_count = getattr(model, "n_features_in_", None)
    if (
        isinstance(feature_count, bool)
        or not isinstance(feature_count, Integral)
        or feature_count != len(FEATURE_COLUMNS)
    ):
        return "model feature count does not match FEATURE_COLUMNS."
    feature_names = getattr(model, "feature_names_in_", None)
    if feature_names is not None and tuple(str(name) for name in feature_names) != FEATURE_COLUMNS:
        return "model feature order does not match FEATURE_COLUMNS."
    classes = getattr(model, "classes_", None)
    if classes is None:
        return "model.classes_ is unavailable."
    classes = tuple(classes)
    if (
        len(classes) != 2
        or any(isinstance(label, bool) or not isinstance(label, Integral) for label in classes)
        or {int(label) for label in classes} != {0, 1}
    ):
        return "model.classes_ must contain the binary labels 0 and 1."

    cutoff_reason = _training_horizon_reason(bundle.model_card, inference_cutoff)
    if cutoff_reason is not None:
        return cutoff_reason
    return None


def _identity_provenance_reason(context_quality: object, model_card: Mapping) -> str | None:
    if not isinstance(context_quality, Mapping):
        return "context.quality must provide identity provenance for model scoring."
    context_provenance = context_quality.get("identity_provenance")
    model_provenance = model_card.get("identity_provenance")
    if not isinstance(context_provenance, Mapping):
        return "context.quality.identity_provenance is missing or invalid."
    if not isinstance(model_provenance, Mapping):
        return "model_card.identity_provenance is missing or invalid."

    fields = (
        "identity_policy",
        "sha_reference_version",
        "sha_reference_manifest_hash",
        "sha_observed_on",
    )
    for label, provenance in (
        ("context.quality.identity_provenance", context_provenance),
        ("model_card.identity_provenance", model_provenance),
    ):
        missing = [field for field in fields if field not in provenance]
        if missing:
            return f"{label} is missing required fields: {', '.join(missing)}."
        policy = provenance["identity_policy"]
        if policy not in ("strict_historical", "retrospective_sha_standardization"):
            return f"{label}.identity_policy is missing or unsupported."
        reference_version = provenance["sha_reference_version"]
        manifest_hash = provenance["sha_reference_manifest_hash"]
        observed_on = provenance["sha_observed_on"]
        if reference_version is None and manifest_hash is None:
            if policy != "strict_historical" or observed_on is not None:
                return f"{label} has incomplete SHA reference provenance."
        elif (
            reference_version != SHA_REFERENCE_VERSION
            or manifest_hash != SHA_REFERENCE_MANIFEST_HASH
        ):
            return f"{label} has incompatible SHA reference provenance."
        elif not _valid_observed_on(observed_on):
            return f"{label}.sha_observed_on is missing or invalid."

    if context_provenance["identity_policy"] != model_provenance["identity_policy"]:
        return "model and context identity policies do not match."
    if any(context_provenance[field] != model_provenance[field] for field in fields[1:]):
        return "model and context SHA reference provenance do not match."
    return None


def _valid_observed_on(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _training_horizon_reason(model_card: Mapping, inference_cutoff: datetime) -> str | None:
    final_refit_periods = model_card.get("final_refit_periods")
    if final_refit_periods != list(_FINAL_REFIT_PERIODS):
        return "model_card.final_refit_periods must identify the final training refit."
    periods = model_card.get("periods")
    if not isinstance(periods, Mapping):
        return "model_card.periods is required to validate the training horizon."

    canonical_periods = {period.name: period for period in canonical_split_periods()}
    label_ends = []
    for name in final_refit_periods:
        period = periods.get(name)
        if not isinstance(period, Mapping):
            return f"model_card.periods[{name!r}] is required for the final refit."
        expected = canonical_periods[name]
        cutoff = _model_card_datetime(period.get("cutoff"))
        label_end = _model_card_datetime(period.get("label_end"))
        if cutoff is None or label_end is None:
            return f"model_card.periods[{name!r}] has missing or invalid dates."
        if cutoff != expected.cutoff or label_end != expected.label_end:
            return f"model_card.periods[{name!r}] does not match the canonical training period."
        label_ends.append(label_end)

    if max(label_ends) > inference_cutoff:
        return "model training label_end is later than the inference cutoff."
    return None


def _model_card_datetime(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        return None
    return parsed


def _is_utc_datetime(value: object) -> bool:
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() == timedelta(0)
    )

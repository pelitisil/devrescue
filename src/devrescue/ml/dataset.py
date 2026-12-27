from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from contracts.types import (
    FEATURE_COLUMNS,
    AnalysisContext,
    CleanEventBundle,
    GraphSnapshot,
    Metadata,
    Row,
    TemporalDataset,
)
from devrescue.errors import ModuleNotReady
from devrescue.ml.candidates import generate_candidates
from devrescue.ml.coverage import APPROVED_PROXY, LIMITATION, effective_limit, validate_proxy
from devrescue.ml.features import compute_pair_features
from devrescue.ml.labels import LabelingError, label_candidate_pairs
from devrescue.ml.splits import SplitPeriod, validate_split_spec


@dataclass(frozen=True)
class PreparedSplit:
    snapshot: GraphSnapshot
    history_social_pairs: frozenset[tuple[str, str]]
    comments: tuple[Row, ...]
    observed_until: datetime | None


def build_temporal_dataset(
    clean_events: CleanEventBundle, split_spec: Row, *, assumed_coverage: Mapping | None = None
) -> TemporalDataset:
    """Aday/X geçmişten; y ayrı hedef yorumlarından. Rastgele train/test ayrımı yapılmaz."""
    try:
        from devrescue.data.event_provider import prepare_ml_event_inputs
    except ModuleNotFoundError as exc:
        if exc.name != "devrescue.data.event_provider":
            raise
        raise ModuleNotReady("devrescue.data.event_provider.prepare_ml_event_inputs", "Kişi 1") from exc

    periods = validate_split_spec(split_spec)
    if assumed_coverage is not None:
        validate_proxy(assumed_coverage)
        if "observed_until" not in clean_events.quality.get("identity_provenance", {}):
            raise LabelingError("INVALID_INPUT", "Missing provider observed_until.")
    expected = "INCOMPLETE_HORIZON" if assumed_coverage is not None else "COMPLETE_HORIZON"
    inputs = {p.name: prepare_ml_event_inputs(clean_events, p) for p in periods}
    prepared = {}
    for name, events in inputs.items():
        status = getattr(events, "horizon_status", None)
        if status != expected:
            raise LabelingError(
                "INCOMPLETE_HORIZON", f"{name}: unverified horizon_status {status!r}."
            )
        context_quality = events.context.quality
        for source in (clean_events.quality, context_quality, context_quality["technical"]):
            if source.get("label_horizon_status", status) != status:
                raise LabelingError("INVALID_INPUT", f"{name}: conflicting horizon_status.")
            provenance = source.get("identity_provenance", {})
            for record in (source, provenance):
                if APPROVED_PROXY.keys() & record.keys():
                    raise LabelingError("INVALID_INPUT", f"{name}: unexpected provider assumption.")
                if assumed_coverage is not None and record.get("observed_until") is not None:
                    raise LabelingError("INVALID_INPUT", f"{name}: conflicting observed_until.")
        prepared[name] = PreparedSplit(
            snapshot=events.context.ml_snapshot,
            history_social_pairs=events.context.history_social_pairs,
            comments=events.target_comments,
            observed_until=events.observed_until,
        )

    contexts = {name: events.context for name, events in inputs.items()}
    quality = _provider_quality(clean_events, contexts)
    dataset = _assemble(periods, prepared, assumed_coverage)
    quality["label_horizon_status"] = inputs[periods[0].name].horizon_status
    if assumed_coverage is not None:
        quality.update(assumed_coverage, observed_until=None, limitations=[LIMITATION])
    for name, context in contexts.items():
        period_quality = dataset.quality["periods"][name]
        period_quality["label_horizon_status"] = inputs[name].horizon_status
        period_quality["context_metadata"] = _metadata_summary(context.metadata)
        for key in (
            "technical", "cutoff", "social_quarantine", "social", "windows",
            "coverage_warnings", "warnings", "archive_comment_reconciliation",
        ):
            if key in context.quality:
                period_quality[key] = deepcopy(context.quality[key])
        if "archive" not in quality and "archive" in context.quality:
            quality["archive"] = deepcopy(context.quality["archive"])
    return replace(dataset, quality=dataset.quality | quality)


def _provider_quality(clean: CleanEventBundle, contexts: Mapping[str, AnalysisContext]) -> Row:
    provenance = clean.quality["identity_provenance"]
    metadata = [clean.metadata]
    for name, context in contexts.items():
        metadata.extend((context.metadata, context.ml_snapshot.metadata))
        technical = context.quality["technical"]
        for quality in (context.quality, technical):
            if "identity_provenance" not in quality:
                continue
            other = quality["identity_provenance"]
            for field in (
                "identity_policy", "sha_reference_version", "sha_reference_manifest_hash",
                "sha_observed_on",
            ):
                if other.get(field) != provenance.get(field):
                    raise ValueError(f"{name}: conflicting identity_provenance.{field}.")

    if any(item.status not in ("ok", "partial") for item in metadata):
        raise ValueError("Provider metadata must have ok or partial status.")
    result: Row = {
        "identity_provenance": deepcopy(provenance),
        "source_metadata": _metadata_summary(clean.metadata),
        "status": "partial" if any(item.status == "partial" for item in metadata) else "ok",
        "warnings": sorted({warning for item in metadata for warning in item.warnings}),
    }
    for key in ("archive", "coverage_warnings"):
        if key in clean.quality:
            result[key] = deepcopy(clean.quality[key])
    return result


def assemble_temporal_dataset(
    split_spec: Mapping[str, object],
    prepared_splits: Mapping[str, PreparedSplit],
) -> TemporalDataset:
    return _assemble(validate_split_spec(split_spec), prepared_splits, None)


def _assemble(
    periods: tuple[SplitPeriod, ...],
    prepared_splits: Mapping[str, PreparedSplit],
    assumed_coverage: Mapping | None,
) -> TemporalDataset:
    if not isinstance(prepared_splits, Mapping):
        raise ValueError("prepared_splits must map split names to PreparedSplit values.")

    expected_names = tuple(period.name for period in periods)
    supplied_names = tuple(prepared_splits)
    if any(not isinstance(name, str) for name in supplied_names):
        raise ValueError("prepared_splits keys must be split names.")
    missing = [name for name in expected_names if name not in prepared_splits]
    unexpected = [name for name in supplied_names if name not in expected_names]
    if missing or unexpected:
        details = []
        if missing:
            details.append(f"missing periods: {', '.join(missing)}")
        if unexpected:
            details.append(f"unexpected periods: {', '.join(unexpected)}")
        raise ValueError(f"prepared_splits must contain each required period exactly once ({'; '.join(details)}).")

    rows: list[Row] = []
    period_quality: Row = {}
    seen_row_keys: set[tuple[datetime, str, str]] = set()

    limits = {}
    for period in periods:
        prepared = prepared_splits[period.name]
        if not isinstance(prepared, PreparedSplit):
            raise ValueError(f"prepared_splits[{period.name!r}] must be a PreparedSplit.")
        if not isinstance(prepared.comments, tuple):
            raise ValueError(f"prepared_splits[{period.name!r}].comments must be a tuple.")
        if not isinstance(prepared.history_social_pairs, frozenset):
            raise ValueError(
                f"prepared_splits[{period.name!r}].history_social_pairs must be a frozenset."
            )
        _validate_snapshot_period(period, prepared.snapshot)

        limits[period.name] = effective_limit(period, prepared.observed_until, assumed_coverage)

    for period in periods:
        prepared = prepared_splits[period.name]
        candidates = generate_candidates(prepared.snapshot, prepared.history_social_pairs)
        feature_rows = [
            compute_pair_features(prepared.snapshot, pair)
            for pair in candidates
        ]
        labels = label_candidate_pairs(
            candidates,
            prepared.comments,
            period.cutoff,
            period.label_end,
            limits[period.name],
        )

        for (u, v), features, label in zip(
            candidates, feature_rows, labels, strict=True
        ):
            key = (period.cutoff, u, v)
            if key in seen_row_keys:
                raise ValueError(f"duplicate TemporalDataset row key: {key!r}.")
            seen_row_keys.add(key)
            row: Row = {
                "cutoff": _utc_isoformat(period.cutoff),
                "u": u,
                "v": v,
            }
            row.update(features)
            row.update(
                {
                    "y": label,
                    "split": period.name,
                    "label_end": _utc_isoformat(period.label_end),
                }
            )
            rows.append(row)

        positive_count = sum(labels)
        period_quality[period.name] = {
            "candidate_count": len(candidates),
            "positive_count": positive_count,
            "negative_count": len(candidates) - positive_count,
            "label_class_status": _label_class_status(labels),
            "observed_until": (
                _utc_isoformat(prepared.observed_until) if prepared.observed_until else None
            ),
            **(assumed_coverage or {}),
            "metadata": _metadata_summary(prepared.snapshot.metadata),
        }

    total_labels = [row["y"] for row in rows]
    total_positive = sum(total_labels)
    quality: Row = {
        "periods": period_quality,
        "candidate_count": len(rows),
        "positive_count": total_positive,
        "negative_count": len(rows) - total_positive,
        "label_class_status": _label_class_status(total_labels),
    }
    return TemporalDataset(
        rows=tuple(rows),
        feature_columns=FEATURE_COLUMNS,
        quality=quality,
    )


def _validate_snapshot_period(period: SplitPeriod, snapshot: GraphSnapshot) -> None:
    if not isinstance(snapshot, GraphSnapshot):
        raise ValueError(f"prepared snapshot for {period.name!r} must be a GraphSnapshot.")
    if not isinstance(snapshot.metadata, Metadata):
        raise ValueError(f"snapshot metadata for {period.name!r} must be a Metadata value.")
    expected = (period.cutoff, period.feature_start, period.cutoff)
    actual = (
        snapshot.metadata.analysis_cutoff,
        snapshot.metadata.window_start,
        snapshot.metadata.window_end,
    )
    if actual != expected:
        raise ValueError(
            f"snapshot time metadata for {period.name!r} must match its split cutoff and F6 window."
        )


def _metadata_summary(metadata: Metadata) -> dict[str, Any]:
    return {
        "run_id": metadata.run_id,
        "source_manifest_hash": metadata.source_manifest_hash,
        "config_hash": metadata.config_hash,
        "schema_version": metadata.schema_version,
        "purpose": metadata.purpose,
        "status": metadata.status,
        "analysis_cutoff": _utc_isoformat(metadata.analysis_cutoff),
        "window_start": _utc_isoformat(metadata.window_start) if metadata.window_start else None,
        "window_end": _utc_isoformat(metadata.window_end) if metadata.window_end else None,
        "warnings": list(metadata.warnings),
    }


def _label_class_status(labels: list[int]) -> str:
    if not labels:
        return "no_candidates"
    if len(set(labels)) == 1:
        return "single_class"
    return "two_classes"


def _utc_isoformat(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")

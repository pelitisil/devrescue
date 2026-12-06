from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from contracts.types import (
    FEATURE_COLUMNS,
    CleanEventBundle,
    GraphSnapshot,
    Metadata,
    Row,
    TemporalDataset,
)
from devrescue.errors import ModuleNotReady
from devrescue.ml.candidates import generate_candidates
from devrescue.ml.features import compute_pair_features
from devrescue.ml.labels import label_candidate_pairs
from devrescue.ml.splits import SplitPeriod, validate_split_spec


@dataclass(frozen=True)
class PreparedSplit:
    snapshot: GraphSnapshot
    history_social_pairs: frozenset[tuple[str, str]]
    comments: tuple[Row, ...]
    observed_until: datetime


def build_temporal_dataset(clean_events: CleanEventBundle, split_spec: Row) -> TemporalDataset:
    """Aday/X geçmişten; y ayrı hedef yorumlarından. Rastgele train/test ayrımı yapılmaz."""
    raise ModuleNotReady("build_temporal_dataset", "Kişi 3 — Nisanur Gören")


def assemble_temporal_dataset(
    split_spec: Mapping[str, object],
    prepared_splits: Mapping[str, PreparedSplit],
) -> TemporalDataset:
    periods = validate_split_spec(split_spec)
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
            prepared.observed_until,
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
            "observed_until": _utc_isoformat(prepared.observed_until),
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
        "window_start": _utc_isoformat(metadata.window_start),
        "window_end": _utc_isoformat(metadata.window_end),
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

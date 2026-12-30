"""Kişi 2: H, R12 ve F6 için ortak grafik tabloları."""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta

from contracts.types import SCHEMA_VERSION, AsOfEventBundle, GraphSnapshot, Purpose, Row
from devrescue.data.technical_contributions import deduplicate_contributions


def build_snapshot(
    asof_events: AsOfEventBundle, start: datetime | None, end: datetime, purpose: Purpose
) -> GraphSnapshot:
    """Build windowed graph tables from a snapshot already resolved at end.

    No identity inference, raw reading, cleaning or metrics are performed here.
    The caller selects window boundaries. A later as-of bundle cannot be reused
    for an earlier end, because its identity/rename resolution may use the future.
    """
    if (
        type(asof_events.metadata.schema_version) is not int
        or asof_events.metadata.schema_version != SCHEMA_VERSION
    ):
        raise ValueError("AsOfEventBundle schema_version is incompatible.")
    if asof_events.metadata.status not in {"ok", "partial"}:
        raise ValueError("AsOfEventBundle must have ok or partial status.")
    if purpose not in {"historical", "technical_active", "ml"}:
        raise ValueError("Unsupported graph purpose.")
    _utc(end, "end")
    _utc(asof_events.metadata.analysis_cutoff, "analysis_cutoff")
    if end != asof_events.metadata.analysis_cutoff:
        raise ValueError("Graph end must equal the input as-of cutoff.")
    if start is not None:
        _utc(start, "start")
        if start >= end:
            raise ValueError("Window start must precede end.")
    if purpose == "historical" and start is not None:
        raise ValueError("Historical view must start at the archive beginning (None).")
    if purpose != "historical" and start is None:
        raise ValueError("technical_active and ml require an explicit start.")

    contribution_rows = []
    for row in asof_events.contributions:
        _utc(row.get("committed_at"), "committed_at")
        if _in_window(row["committed_at"], start, end):
            contribution_rows.append(row)
    contributions = deduplicate_contributions(contribution_rows)
    for row in contributions:
        _developer(row["developer_id"])
        if not row["module_id"].removeprefix("module:").strip():
            raise ValueError("Graph endpoints require a module_id.")
    technical_counts = Counter((row["developer_id"], row["module_id"]) for row in contributions)
    technical_developers = {developer for developer, module in technical_counts}
    modules = {module for developer, module in technical_counts}

    social_nodes: set[str] = set()
    social_counts: Counter[tuple[str, str]] = Counter()
    if purpose != "technical_active":
        seen_event_ids = set()
        for row in asof_events.comments:
            _utc(row.get("created_at"), "created_at")
            if not _in_window(row["created_at"], start, end):
                continue
            source, destination = row.get("commenter_id"), row.get("author_id")
            _developer(source)
            _developer(destination)
            if source == destination:
                raise ValueError("Clean comments must not contain self interactions.")
            event_id = row.get("event_id")
            if not isinstance(event_id, str) or not event_id:
                raise ValueError("Clean comments require event_id.")
            if event_id in seen_event_ids:
                raise ValueError("Clean comments must have unique event_id values.")
            seen_event_ids.add(event_id)
            social_nodes.update((source, destination))
            social_counts[(source, destination)] += 1
        if purpose == "ml":
            social_nodes.update(technical_developers)

    return GraphSnapshot(
        metadata=replace(
            asof_events.metadata,
            purpose=purpose,
            window_start=start,
            window_end=end,
        ),
        social_nodes=tuple(sorted(social_nodes)),
        social_edges=tuple(
            {"src": source, "dst": destination, "weight": weight}
            for (source, destination), weight in sorted(social_counts.items())
        ),
        technical_developers=tuple(sorted(technical_developers)),
        modules=tuple(sorted(modules)),
        technical_edges=tuple(
            {"developer_id": developer, "module_id": module, "weight": weight}
            for (developer, module), weight in sorted(technical_counts.items())
        ),
    )


def build_undirected_social_edges(snapshot: GraphSnapshot) -> tuple[Row, ...]:
    """Sum the two directions for Gu; do not invent technical social links."""
    weights: Counter[tuple[str, str]] = Counter()
    for row in snapshot.social_edges:
        source, destination = row.get("src"), row.get("dst")
        _developer(source)
        _developer(destination)
        if source == destination:
            raise ValueError("Social projection must not contain self interactions.")
        weight = row.get("weight")
        if type(weight) is not int or weight <= 0:
            raise ValueError("Social weights must be positive integers.")
        weights[tuple(sorted((source, destination)))] += weight
    return tuple(
        {"src": source, "dst": destination, "weight": weight}
        for (source, destination), weight in sorted(weights.items())
    )


def _utc(value: object, field: str) -> None:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError(f"{field} must be a UTC datetime.")


def _developer(value: object) -> None:
    if not isinstance(value, str) or not value.startswith("dev:") or not value[4:].strip():
        raise ValueError("Graph endpoints require a developer_id.")


def _in_window(value: datetime, start: datetime | None, end: datetime) -> bool:
    return value < end and (start is None or value >= start)

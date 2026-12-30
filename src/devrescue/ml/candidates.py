import math
from calendar import monthrange
from collections.abc import Iterable
from datetime import datetime, timedelta
from numbers import Real

from contracts.types import SCHEMA_VERSION, GraphSnapshot, Metadata


def generate_candidates(
    snapshot: GraphSnapshot,
    history_social_pairs: Iterable[tuple[str, str]],
) -> list[tuple[str, str]]:
    developers, _, _, _ = _validate_ml_snapshot(snapshot)
    historical_pairs = _canonical_pairs(history_social_pairs, "history_social_pairs")
    for edge in snapshot.social_edges:
        pair = tuple(sorted((edge["src"], edge["dst"])))
        if pair not in historical_pairs:
            raise ValueError(
                f"history_social_pairs is missing the current social edge {pair!r}."
            )
    ordered_developers = sorted(developers)

    return [
        (u, v)
        for index, u in enumerate(ordered_developers)
        for v in ordered_developers[index + 1 :]
        if (u, v) not in historical_pairs
    ]


def _validate_ml_snapshot(
    snapshot: GraphSnapshot,
) -> tuple[
    set[str],
    dict[str, set[str]],
    tuple[str, ...],
    dict[tuple[str, str], float],
]:
    if not isinstance(snapshot, GraphSnapshot):
        raise TypeError("snapshot must be a GraphSnapshot.")
    if not isinstance(snapshot.metadata, Metadata):
        raise ValueError("snapshot.metadata must be a Metadata value.")
    version = snapshot.metadata.schema_version
    if type(version) is not int or version != SCHEMA_VERSION:
        raise ValueError("snapshot.metadata.schema_version must match the current schema.")
    if snapshot.metadata.purpose != "ml":
        raise ValueError("snapshot.metadata.purpose must be 'ml'.")
    _validate_ml_status(snapshot.metadata.status, "snapshot metadata")
    _validate_time_window(snapshot.metadata)

    social_nodes = set(_unique_identifiers(snapshot.social_nodes, "social_nodes"))
    technical_developers = set(
        _unique_identifiers(snapshot.technical_developers, "technical_developers")
    )
    modules = _unique_identifiers(snapshot.modules, "modules")
    if not all(
        isinstance(rows, tuple)
        for rows in (snapshot.social_edges, snapshot.technical_edges)
    ):
        raise ValueError("snapshot edge collections must be tuples.")

    developers = social_nodes | technical_developers
    adjacency = {developer: set() for developer in social_nodes}
    seen_social_edges: set[tuple[str, str]] = set()
    for edge in snapshot.social_edges:
        if not isinstance(edge, dict):
            raise ValueError("social_edges entries must be objects.")
        src = _identifier(edge.get("src"), "social edge src")
        dst = _identifier(edge.get("dst"), "social edge dst")
        _positive_weight(edge.get("weight"), "social edge weight")
        if src == dst:
            raise ValueError("social_edges must not contain self-loops.")
        if src not in social_nodes or dst not in social_nodes:
            raise ValueError("social edge endpoints must belong to social_nodes.")
        if (src, dst) in seen_social_edges:
            raise ValueError(f"duplicate directed social edge: {src!r} -> {dst!r}.")
        seen_social_edges.add((src, dst))
        adjacency[src].add(dst)
        adjacency[dst].add(src)

    module_set = set(modules)
    technical_weights: dict[tuple[str, str], float] = {}
    developers_with_contributions: set[str] = set()
    for edge in snapshot.technical_edges:
        if not isinstance(edge, dict):
            raise ValueError("technical_edges entries must be objects.")
        developer = _identifier(edge.get("developer_id"), "technical edge developer_id")
        module = _identifier(edge.get("module_id"), "technical edge module_id")
        weight = _positive_weight(edge.get("weight"), "technical edge weight")
        if developer not in technical_developers:
            raise ValueError("technical edge developer_id must belong to technical_developers.")
        if module not in module_set:
            raise ValueError("technical edge module_id must belong to modules.")
        key = (developer, module)
        if key in technical_weights:
            raise ValueError(f"duplicate technical edge for {developer!r}, {module!r}.")
        technical_weights[key] = weight
        developers_with_contributions.add(developer)

    if developers_with_contributions != technical_developers:
        raise ValueError("every technical_developer must have a positive technical edge.")

    return developers, adjacency, modules, technical_weights


def _validate_ml_status(status: object, field: str) -> None:
    if not isinstance(status, str) or status not in ("ok", "partial"):
        raise ValueError(f"{field} status must be 'ok' or 'partial' for ML calculations.")


def _canonical_pairs(
    pairs: Iterable[tuple[str, str]],
    field: str,
) -> set[tuple[str, str]]:
    canonical: set[tuple[str, str]] = set()
    try:
        iterator = iter(pairs)
    except TypeError as error:
        raise ValueError(f"{field} must be an iterable of developer pairs.") from error

    for pair in iterator:
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError(f"{field} entries must be two-item tuples.")
        u = _identifier(pair[0], f"{field} developer")
        v = _identifier(pair[1], f"{field} developer")
        if u == v:
            raise ValueError(f"{field} must not contain self-pairs.")
        canonical.add((u, v) if u < v else (v, u))
    return canonical


def _unique_identifiers(values: object, field: str) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise ValueError(f"snapshot.{field} must be a tuple.")
    identifiers = [_identifier(value, field) for value in values]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError(f"snapshot.{field} must not contain duplicates.")
    return tuple(identifiers)


def _identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    if value != value.strip():
        raise ValueError(f"{field} must not have leading or trailing whitespace.")
    return value


def _positive_weight(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} must be a finite positive integer count.")
    try:
        weight = float(value)
    except (OverflowError, ValueError) as error:
        raise ValueError(f"{field} must be a finite positive integer count.") from error
    if not math.isfinite(weight) or weight <= 0.0 or not weight.is_integer():
        raise ValueError(f"{field} must be a finite positive integer count.")
    return weight


def _validate_time_window(metadata: Metadata) -> None:
    datetimes = {
        "analysis_cutoff": metadata.analysis_cutoff,
        "window_start": metadata.window_start,
        "window_end": metadata.window_end,
    }
    for field, value in datetimes.items():
        if not isinstance(value, datetime):
            raise ValueError(f"snapshot.metadata.{field} must be a timezone-aware UTC datetime.")
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValueError(f"snapshot.metadata.{field} must be a timezone-aware UTC datetime.")

    expected_start = _six_calendar_months_before(metadata.analysis_cutoff)
    if metadata.window_end != metadata.analysis_cutoff:
        raise ValueError("snapshot.metadata.window_end must equal analysis_cutoff.")
    if metadata.window_start != expected_start:
        raise ValueError(
            "snapshot.metadata.window_start must be six calendar months before analysis_cutoff."
        )


def _six_calendar_months_before(value: datetime) -> datetime:
    month_index = value.year * 12 + value.month - 1 - 6
    year, month_index = divmod(month_index, 12)
    if year < 1:
        raise ValueError("analysis_cutoff must allow a six-calendar-month window.")
    month = month_index + 1
    day = min(value.day, monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)

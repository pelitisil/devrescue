"""Sosyal ağdan geliştirici çıkarma ve aktif modül riski — Kişi 4, Elif Nur Aydın."""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta
from fractions import Fraction

from contracts.types import SCHEMA_VERSION, AnalysisContext, GraphSnapshot, RemovalResult, Row
from devrescue.analysis.metrics import _build_social_graph, _summarize_directed_graph


def simulate_removal(context: AnalysisContext, developer_id: str) -> RemovalResult:
    """Tarihsel sosyal ağdaki değişimi ve R12 modül riskini hesapla."""
    if not isinstance(context, AnalysisContext):
        raise ValueError("context must be an AnalysisContext.")
    if (
        not isinstance(developer_id, str)
        or not developer_id.startswith("dev:")
        or not developer_id[4:].strip()
    ):
        raise ValueError("developer_id must be a non-empty dev:<login> identifier.")

    social = context.historical_snapshot
    active = context.technical_active_snapshot
    if social.metadata.purpose != "historical" or active.metadata.purpose != "technical_active":
        raise ValueError("Removal requires historical and technical_active snapshots.")
    metadata_sources = (context.metadata, social.metadata, active.metadata)
    cutoff = context.metadata.analysis_cutoff
    if not isinstance(cutoff, datetime) or cutoff.utcoffset() != timedelta(0):
        raise ValueError("The analysis cutoff must be in UTC.")
    for metadata in metadata_sources:
        if metadata.schema_version != SCHEMA_VERSION:
            raise ValueError("Incompatible schema_version in removal input.")
        if metadata.status not in {"ok", "partial"}:
            raise ValueError("Removal input must have ok or partial status.")
        if (
            metadata.analysis_cutoff != cutoff
            or metadata.analysis_cutoff.utcoffset() != timedelta(0)
        ):
            raise ValueError("Removal input snapshots must have the same UTC analysis cutoff.")

    graph = _build_social_graph(social)
    before = _summarize_directed_graph(graph)
    was_present = graph.has_node(developer_id)
    before["developer_present"] = was_present
    if was_present:
        graph.remove_node(developer_id)
    after = _summarize_directed_graph(graph)
    after["developer_present"] = False

    commits_by_module = _module_contributions(active)
    before_counts: Counter[int] = Counter()
    after_counts: Counter[int] = Counter()
    affected = []
    preexisting_fragile = []
    for module_id, contributions in sorted(commits_by_module.items()):
        k = contributions.get(developer_id, 0)
        total = sum(contributions.values())
        a_before = len(contributions)
        a_after = a_before - int(k > 0)
        before_counts[a_before] += 1
        after_counts[a_after] += 1
        if a_before <= 1:
            preexisting_fragile.append(
                {"module_id": module_id, "a_before": a_before, "a_after": a_after, "K": total}
            )
        if k:
            affected.append(
                {
                    "module_id": module_id,
                    "k": k,
                    "K": total,
                    "a_before": a_before,
                    "a_after": a_after,
                    "R": k / total,
                    "fragile": a_after <= 1,
                    "newly_fragile": a_before > 1 and a_after <= 1,
                }
            )

    affected.sort(
        key=lambda row: (
            -Fraction(row["k"], row["K"]),
            row["a_after"],
            -row["K"],
            row["module_id"],
        )
    )
    before["technical"] = _technical_summary(before_counts)
    after["technical"] = {
        **_technical_summary(after_counts),
        "affected_module_count": len(affected),
        "affected_fragile_module_count": sum(row["fragile"] for row in affected),
        "newly_fragile_module_count": sum(row["newly_fragile"] for row in affected),
    }
    warnings = tuple(
        dict.fromkeys(warning for metadata in metadata_sources for warning in metadata.warnings)
    )
    return RemovalResult(
        metadata=replace(
            context.metadata,
            purpose="removal",
            status=(
                "partial" if any(item.status == "partial" for item in metadata_sources) else "ok"
            ),
            warnings=warnings,
            window_start=active.metadata.window_start,
            window_end=active.metadata.window_end,
        ),
        developer_id=developer_id,
        before=before,
        after=after,
        affected_modules=tuple(affected),
        preexisting_fragile=tuple(preexisting_fragile),
        coverage_warnings=warnings,
    )


def _module_contributions(snapshot: GraphSnapshot) -> dict[str, dict[str, int]]:
    contributions: dict[str, dict[str, int]] = {module_id: {} for module_id in snapshot.modules}
    developers = set(snapshot.technical_developers)
    for edge in snapshot.technical_edges:
        developer_id = edge["developer_id"]
        module_id = edge["module_id"]
        weight = edge["weight"]
        if developer_id not in developers or module_id not in contributions:
            raise ValueError("Technical edge endpoints must belong to the active graph.")
        if type(weight) is not int or weight <= 0:
            raise ValueError("Technical edge weights must be positive integers.")
        if developer_id in contributions[module_id]:
            raise ValueError("Technical developer–module edges must be unique.")
        contributions[module_id][developer_id] = weight
    return contributions


def _technical_summary(counts: Counter[int]) -> Row:
    return {
        "module_count": counts.total(),
        "zero_contributor_module_count": counts[0],
        "single_contributor_module_count": counts[1],
        "fragile_module_count": counts[0] + counts[1],
    }

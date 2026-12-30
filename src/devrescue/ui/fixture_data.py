"""Kişi 5 — Açıkça etiketli sentetik fixture önizleme sağlayıcısı (G0/KAB06).

Gerçek veri veya bağımlı modüller eksik olduğunda arayüz sessizce buraya geçmez;
yalnızca kullanıcı açıkça 'Sentetik Fixture Önizleme Modu'nu seçtiğinde kullanılır.
"""

from __future__ import annotations

from datetime import UTC, datetime

from contracts.types import (
    SCHEMA_VERSION,
    AnalysisBundle,
    GraphSnapshot,
    Metadata,
    Recommendation,
    RemovalResult,
    Row,
)
from devrescue.analysis.metrics import compute_metrics
from devrescue.context import subtract_calendar_months

FIXTURE_CUTOFF = datetime(2015, 8, 6, 0, 0, 0, tzinfo=UTC)


def build_fixture_bundle(
    *,
    analysis_cutoff: datetime = FIXTURE_CUTOFF,
    developer_id: str | None = None,
    selection_mode: str = "pagerank",
    include_model: bool = False,
) -> tuple[AnalysisBundle, tuple[str, ...], Row]:
    """Açıkça sentetik etiketli bir AnalysisBundle ve seçilebilir geliştirici listesi üret."""
    r12_start = subtract_calendar_months(analysis_cutoff, 12)
    f6_start = subtract_calendar_months(analysis_cutoff, 6)
    hist_meta = Metadata(
        run_id="synthetic-fixture-run",
        source_manifest_hash="fixture-manifest-sha256",
        config_hash="fixture-config-sha256",
        analysis_cutoff=analysis_cutoff,
        purpose="historical",
        status="ok",
        warnings=("SYNTHETIC_FIXTURE_PREVIEW",),
        schema_version=SCHEMA_VERSION,
        window_start=None,
        window_end=analysis_cutoff,
    )
    historical = GraphSnapshot(
        metadata=hist_meta,
        social_nodes=("dev:a", "dev:b", "dev:c", "dev:d"),
        social_edges=(
            {"src": "dev:a", "dst": "dev:b", "weight": 12},
            {"src": "dev:b", "dst": "dev:a", "weight": 7},
            {"src": "dev:a", "dst": "dev:c", "weight": 5},
            {"src": "dev:b", "dst": "dev:d", "weight": 3},
            {"src": "dev:c", "dst": "dev:d", "weight": 2},
        ),
        technical_developers=("dev:a", "dev:b", "dev:c", "dev:d", "dev:tech_only"),
        modules=("module:rx.operators", "module:rx.subjects", "module:rxjava-scala"),
        technical_edges=(
            {"developer_id": "dev:a", "module_id": "module:rx.operators", "weight": 40},
            {"developer_id": "dev:b", "module_id": "module:rx.operators", "weight": 9},
            {"developer_id": "dev:a", "module_id": "module:rx.subjects", "weight": 15},
            {"developer_id": "dev:c", "module_id": "module:rx.subjects", "weight": 4},
            {"developer_id": "dev:d", "module_id": "module:rxjava-scala", "weight": 22},
            {"developer_id": "dev:tech_only", "module_id": "module:rx.operators", "weight": 3},
        ),
    )

    metrics = compute_metrics(historical)
    selectable = tuple(
        sorted(set(historical.social_nodes) | set(historical.technical_developers))
    )

    if developer_id is not None and developer_id in selectable:
        chosen = developer_id
    elif selection_mode == "betweenness":
        ranked = sorted(
            metrics.developer_metrics,
            key=lambda r: (-float(r["betweenness_centrality"]), str(r["developer_id"])),
        )
        chosen = str(ranked[0]["developer_id"])
    else:
        ranked = sorted(
            metrics.developer_metrics,
            key=lambda r: (-float(r["pagerank"]), str(r["developer_id"])),
        )
        chosen = str(ranked[0]["developer_id"])

    in_social = chosen in historical.social_nodes
    before_summary: Row = dict(metrics.graph_summary)
    if in_social:
        after_summary: Row = {
            "node_count": max(0, int(before_summary["node_count"]) - 1),
            "edge_count": max(0, int(before_summary["edge_count"]) - 2),
            "weak_component_count": int(before_summary["weak_component_count"]),
            "largest_component_size": max(0, int(before_summary["largest_component_size"]) - 1),
            "density": float(before_summary["density"]),
            "social_note": "Sosyal ağdan düğüm çıkarıldı (sentetik önizleme).",
        }
    else:
        after_summary = {
            **before_summary,
            "social_note": "düğüm yok, değişiklik yok (seçilen kişi tarihsel sosyal ağda değil).",
        }

    # Seçilen geliştiriciye göre R12 etkilenen modüller
    mod_totals: dict[str, int] = {}
    mod_devs: dict[str, dict[str, int]] = {}
    for edge in historical.technical_edges:
        m = str(edge["module_id"])
        u = str(edge["developer_id"])
        w = int(edge["weight"])
        mod_totals[m] = mod_totals.get(m, 0) + w
        mod_devs.setdefault(m, {})[u] = w

    affected_rows: list[Row] = []
    for mod_id, devs in sorted(mod_devs.items()):
        if chosen in devs:
            k_dm = devs[chosen]
            total_k = mod_totals[mod_id]
            a_before = len(devs)
            a_after = a_before - 1
            affected_rows.append(
                {
                    "module_id": mod_id,
                    "a_before": a_before,
                    "a_after": a_after,
                    "R": round(k_dm / total_k, 4),
                    "K": total_k,
                }
            )
    affected_rows.sort(
        key=lambda r: (-float(r["R"]), int(r["a_after"]), -int(r["K"]), str(r["module_id"]))
    )

    removal_meta = Metadata(
        run_id="synthetic-fixture-run",
        source_manifest_hash="fixture-manifest-sha256",
        config_hash="fixture-config-sha256",
        analysis_cutoff=analysis_cutoff,
        purpose="removal",
        status="ok",
        warnings=("SYNTHETIC_FIXTURE_PREVIEW",),
        schema_version=SCHEMA_VERSION,
        window_start=r12_start,
        window_end=analysis_cutoff,
    )
    removal = RemovalResult(
        metadata=removal_meta,
        developer_id=chosen,
        before=before_summary,
        after=after_summary,
        affected_modules=tuple(affected_rows),
        preexisting_fragile=(),
        coverage_warnings=("Sentetik önizleme verisidir; gerçek SNet sonuçları değildir.",),
    )

    fragile = [r for r in affected_rows if int(r["a_after"]) <= 1]
    recs: list[Recommendation] = []
    used_candidates: set[str] = set()
    candidate_pool = [u for u in ("dev:a", "dev:b", "dev:c", "dev:d") if u != chosen]
    for mod_row in fragile:
        if len(recs) >= 3:
            break
        mod_id = str(mod_row["module_id"])
        active_in_module = set(mod_devs.get(mod_id, ()))
        available = [u for u in candidate_pool if u not in active_in_module and u not in used_candidates]
        if not available:
            continue
        cand = available[0]
        used_candidates.add(cand)
        s_val = 0.62 if include_model else 0.0
        t_val = 0.45
        r_val = float(mod_row["R"])
        score = round(0.50 * s_val + 0.30 * t_val + 0.20 * r_val, 4)
        a_after = int(mod_row["a_after"])
        a_pot = a_after + 1
        recs.append(
            Recommendation(
                rank=len(recs) + 1,
                developer_id=chosen,
                candidate_id=cand,
                module_id=mod_id,
                S=s_val,
                T=t_val,
                R=r_val,
                score=score,
                social_basis="new_predicted" if include_model else "technical_only",
                reason=(
                    f"[Sentetik Fixture] {cand}, {chosen} projedeyken {mod_id} "
                    f"modülünde önleyici iş birliği adayıdır."
                ),
                potential_after={
                    "a_before": int(mod_row["a_before"]),
                    "a_after": a_after,
                    "a_potential": a_pot,
                    "still_fragile": a_pot <= 1,
                    "transition": f"{a_after}->{a_pot}",
                    "assumption": "Yeterli eğitim varsayımı altındaki varsayımsal etki.",
                },
                metadata=removal_meta,
            )
        )

    warnings = ["SYNTHETIC_FIXTURE_PREVIEW"]
    if not include_model:
        warnings.append("MODEL_UNAVAILABLE")

    bundle_meta = Metadata(
        run_id="synthetic-fixture-run",
        source_manifest_hash="fixture-manifest-sha256",
        config_hash="fixture-config-sha256",
        analysis_cutoff=analysis_cutoff,
        purpose="analysis_bundle",
        status="partial" if not include_model else "ok",
        warnings=tuple(warnings),
        schema_version=SCHEMA_VERSION,
        window_start=f6_start,
        window_end=analysis_cutoff,
    )

    quality: Row = {
        "is_synthetic_fixture": True,
        "data_source": "Sentetik Önizleme (Gerçek SNet RxJava verisi değildir)",
        "identity_provenance": {
            "identity_policy": "synthetic_fixture",
            "sha_reference_version": "fixture",
            "sha_reference_manifest_hash": "fixture-manifest-sha256",
            "observed_until": None,
            "coverage_status": "synthetic",
        },
        "windows": {
            "historical": {"start": None, "end": analysis_cutoff.isoformat()},
            "technical_active": {
                "start": r12_start.isoformat(),
                "end": analysis_cutoff.isoformat(),
            },
            "ml": {
                "start": f6_start.isoformat(),
                "end": analysis_cutoff.isoformat(),
            },
        },
        "reference_report_counts": {
            "social_nodes": 167,
            "social_edges": 404,
            "social_comments": 2409,
            "truck_factor": 1,
        },
        "current_run_counts": {
            "social_nodes": len(historical.social_nodes),
            "social_edges": len(historical.social_edges),
            "technical_developers": len(historical.technical_developers),
            "modules": len(historical.modules),
        },
    }

    if include_model:
        model_card: Row = {
            "available": True,
            "model_id": "fixture-rf-v1",
            "feature_schema_version": SCHEMA_VERSION,
            "periods": {
                "train_a": {"cutoff": "2013-07-01T00:00:00Z", "label_end": "2014-01-01T00:00:00Z"},
                "train_b": {"cutoff": "2014-01-01T00:00:00Z", "label_end": "2014-07-01T00:00:00Z"},
                "validation": {
                    "cutoff": "2014-07-01T00:00:00Z",
                    "label_end": "2015-01-01T00:00:00Z",
                },
                "test": {"cutoff": "2015-01-01T00:00:00Z", "label_end": "2015-07-01T00:00:00Z"},
            },
        }
        evaluation: Row = {
            "available": True,
            "precision": 0.5,
            "recall": 0.5,
            "f1": 0.5,
            "positive_count": 2,
            "negative_count": 10,
            "note": "Sentetik fixture önizleme metrikleri — gerçek test sonucu değildir.",
        }
    else:
        model_card = {"available": False, "status": "MODEL_UNAVAILABLE"}
        evaluation = {"available": False, "status": "MODEL_UNAVAILABLE"}

    bundle = AnalysisBundle(
        metadata=bundle_meta,
        quality=quality,
        historical_metrics=metrics,
        removal=removal,
        recommendations=tuple(recs),
        model_card=model_card,
        evaluation=evaluation,
    )
    active_tech_summary: Row = {
        "modules": list(historical.modules),
        "technical_edges": list(historical.technical_edges),
    }
    return bundle, selectable, active_tech_summary

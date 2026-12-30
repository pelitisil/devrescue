"""Kişi 5 — Ömer Faruk Bakırcı: Uçtan uca analiz orkestrasyonu (U3).

Bu modül alan fonksiyonlarını (Kişi 1-4 ve Kişi 5 öneri motoru) ortak sözleşmeyle birleştirir;
hiçbir veri temizleme, kimlik eşleme, grafik, ML veya ayrılma hesabını yeniden yazmaz.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Literal

from contracts.types import (
    AnalysisBundle,
    AnalysisContext,
    GraphSnapshot,
    MetricsBundle,
    ModelBundle,
    PairScore,
    Recommendation,
    RemovalResult,
    Row,
    ScoreProvider,
    VisualBundle,
)
from devrescue.analysis.metrics import compute_metrics
from devrescue.config import ProjectConfig
from devrescue.context import build_analysis_context
from devrescue.data.raw_io import load_events
from devrescue.errors import ModuleNotReady
from devrescue.ml.artifacts import load_model_bundle
from devrescue.ml.scoring import score_pairs
from devrescue.recommendations.engine import recommend
from devrescue.risk.removal import simulate_removal
from devrescue.visuals.networks import render_networks

SelectionMode = Literal["pagerank", "betweenness", "manual"]


def list_selectable_developers(context: AnalysisContext) -> tuple[str, ...]:
    """Elle seçim listesi: tarihsel sosyal ve aktif teknik geliştiricilerin birleşimi."""
    return tuple(
        sorted(
            set(context.historical_snapshot.social_nodes)
            | set(context.technical_active_snapshot.technical_developers)
        )
    )


def select_developer(
    context: AnalysisContext,
    metrics: MetricsBundle,
    *,
    mode: SelectionMode = "pagerank",
    manual_developer_id: str | None = None,
) -> str | None:
    """PRD §13'e göre geliştirici seç: varsayılan en yüksek PageRank (eşitlikte en küçük ID)."""
    selectable = list_selectable_developers(context)
    if not selectable:
        return None

    if mode == "manual":
        if manual_developer_id is None:
            raise ValueError("manual selection mode requires manual_developer_id.")
        if manual_developer_id not in selectable:
            raise ValueError(
                f"Selected developer {manual_developer_id!r} is not in selectable developers."
            )
        return manual_developer_id

    if mode not in {"pagerank", "betweenness"}:
        raise ValueError(f"Unsupported selection mode: {mode!r}")

    metric_key = "pagerank" if mode == "pagerank" else "betweenness_centrality"
    if not metrics.developer_metrics:
        # Sosyal ağ boşsa, aktif teknik geliştiricilerin ilkini döndürmek yerine None/ilk seçilebilir
        return selectable[0]

    ranked = sorted(
        metrics.developer_metrics,
        key=lambda row: (-float(row[metric_key]), str(row["developer_id"])),
    )
    return str(ranked[0]["developer_id"])


def _build_score_provider(
    context: AnalysisContext,
    model: ModelBundle | None,
) -> ScoreProvider:
    def _provider(pairs: list[tuple[str, str]]) -> list[PairScore]:
        return score_pairs(context, pairs, model)

    return _provider


def _try_load_model(model_path: Path) -> tuple[ModelBundle | None, Row, tuple[str, ...]]:
    """Model varsa yükle; yoksa veya bozuksa sessizce sahte model üretmeden unavailable dön."""
    if not model_path.is_file():
        return (
            None,
            {
                "available": False,
                "model_id": None,
                "model_path": str(model_path),
                "reason": "Eğitilmiş model dosyası henüz bulunamadı (MODEL_UNAVAILABLE).",
            },
            ("MODEL_UNAVAILABLE",),
        )
    try:
        bundle = load_model_bundle(model_path)
    except (OSError, ValueError) as exc:
        return (
            None,
            {
                "available": False,
                "model_id": None,
                "model_path": str(model_path),
                "reason": f"Model yüklenemedi: {exc}",
            },
            ("MODEL_UNAVAILABLE",),
        )
    return (
        bundle,
        {
            "available": True,
            "model_id": bundle.model_id,
            "model_path": str(model_path),
            "feature_schema_version": bundle.feature_schema_version,
        },
        (),
    )


def assemble_from_context(
    context: AnalysisContext,
    *,
    model: ModelBundle | None = None,
    selection_mode: SelectionMode = "pagerank",
    developer_id: str | None = None,
    limit: int = 3,
    compute_metrics_fn: Callable[[GraphSnapshot], MetricsBundle] = compute_metrics,
    simulate_removal_fn: Callable[[AnalysisContext, str], RemovalResult] = simulate_removal,
    recommend_fn: Callable[
        [AnalysisContext, RemovalResult, ScoreProvider, int], list[Recommendation]
    ] = recommend,
) -> AnalysisBundle:
    """Hazır AnalysisContext üzerinden metrik, ayrılma ve öneri adımlarını birleştir."""
    historical_metrics = compute_metrics_fn(context.historical_snapshot)
    chosen_dev = select_developer(
        context,
        historical_metrics,
        mode=selection_mode,
        manual_developer_id=developer_id,
    )

    warnings_list = list(context.metadata.warnings)
    if model is None and "MODEL_UNAVAILABLE" not in warnings_list:
        warnings_list.append("MODEL_UNAVAILABLE")

    removal: RemovalResult | None = None
    recommendations: tuple[Recommendation, ...] = ()

    if chosen_dev is not None:
        removal = simulate_removal_fn(context, chosen_dev)
        provider = _build_score_provider(context, model)
        recs = recommend_fn(context, removal, provider, limit)
        recommendations = tuple(recs)
        for rec in recommendations:
            for w in rec.metadata.warnings:
                if w not in warnings_list:
                    warnings_list.append(w)

    bundle_status = context.metadata.status
    if model is None and bundle_status == "ok":
        bundle_status = "partial"

    bundle_metadata = replace(
        context.metadata,
        purpose="analysis_bundle",
        status=bundle_status,
        warnings=tuple(warnings_list),
    )

    model_card: Row = dict(model.model_card) if model is not None else {
        "available": False,
        "status": "MODEL_UNAVAILABLE",
        "model_info": dict(context.model_info),
    }
    evaluation: Row = dict(model.evaluation) if model is not None else {
        "available": False,
        "status": "MODEL_UNAVAILABLE",
    }

    quality_out = dict(context.quality)
    quality_out["selectable_developers"] = list(list_selectable_developers(context))
    quality_out.setdefault(
        "active_technical_summary",
        {
            "modules": list(context.technical_active_snapshot.modules),
            "technical_edges": [
                dict(edge) for edge in context.technical_active_snapshot.technical_edges
            ],
        },
    )

    return AnalysisBundle(
        metadata=bundle_metadata,
        quality=quality_out,
        historical_metrics=historical_metrics,
        removal=removal,
        recommendations=recommendations,
        model_card=model_card,
        evaluation=evaluation,
    )


def _prepare_analysis_context(
    config: ProjectConfig,
) -> tuple[AnalysisContext, ModelBundle | None]:
    """Config üzerinden model ve birleşik AnalysisContext hazırla."""
    if not isinstance(config, ProjectConfig):
        raise ValueError("config must be a ProjectConfig.")

    model_path = config.resolve("model_path")
    model_bundle, model_info, model_warnings = _try_load_model(model_path)

    clean_events = load_events(config)
    context = build_analysis_context(clean_events, config.cutoff, model_info)
    if model_warnings:
        merged_warnings = tuple(dict.fromkeys((*context.metadata.warnings, *model_warnings)))
        context = replace(
            context,
            metadata=replace(context.metadata, warnings=merged_warnings),
        )
    return context, model_bundle


def assemble_analysis(
    config: ProjectConfig,
    *,
    developer_id: str | None = None,
    selection_mode: SelectionMode = "pagerank",
) -> AnalysisBundle:
    """Alan fonksiyonlarını çağır; hiçbir veri/ML/risk hesabını yeniden yazma."""
    try:
        context, model_bundle = _prepare_analysis_context(config)
        return assemble_from_context(
            context,
            model=model_bundle,
            selection_mode=selection_mode,
            developer_id=developer_id,
            limit=int(config.values["max_recommendations"]),
        )
    except ModuleNotReady as exc:
        raise ModuleNotReady(
            f"assemble_analysis (beklenen bağımlılık: {exc})",
            "Kişi 5 — Ömer Faruk Bakırcı",
        ) from exc


def assemble_analysis_with_visuals(
    config: ProjectConfig,
    *,
    developer_id: str | None = None,
    selection_mode: SelectionMode = "pagerank",
    visuals_output_dir: Path | None = None,
    render_networks_fn: Callable[
        [GraphSnapshot, MetricsBundle, Path], VisualBundle
    ] = render_networks,
) -> tuple[AnalysisBundle, VisualBundle]:
    """Analiz paketini ve Kişi 4'ün render_networks görsellerini tek bağlamdan üret."""
    try:
        context, model_bundle = _prepare_analysis_context(config)
        bundle = assemble_from_context(
            context,
            model=model_bundle,
            selection_mode=selection_mode,
            developer_id=developer_id,
            limit=int(config.values["max_recommendations"]),
        )
        safe_run_id = (
            re.sub(r"[^A-Za-z0-9._-]+", "_", bundle.metadata.run_id).strip("._-") or "run"
        )
        output_dir = (
            visuals_output_dir
            if visuals_output_dir is not None
            else config.resolve("artifact_dir") / "visuals" / safe_run_id
        )
        visuals = render_networks_fn(
            context.historical_snapshot,
            bundle.historical_metrics,
            output_dir,
        )
        return bundle, visuals
    except ModuleNotReady as exc:
        raise ModuleNotReady(
            f"assemble_analysis_with_visuals (beklenen bağımlılık: {exc})",
            "Kişi 5 — Ömer Faruk Bakırcı",
        ) from exc

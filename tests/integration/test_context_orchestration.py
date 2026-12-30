"""Kişi 5 — AnalysisContext (context.py) ve orkestrasyon (orchestration.py) testleri (U3)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from contracts.types import (
    SCHEMA_VERSION,
    AnalysisContext,
    AsOfEventBundle,
    Metadata,
    Recommendation,
    RemovalResult,
)
from devrescue.analysis.metrics import compute_metrics
from devrescue.config import load_config
from devrescue.context import build_analysis_context_from_asof, subtract_calendar_months
from devrescue.ml.scoring import score_pairs
from devrescue.orchestration import (
    assemble_analysis_with_visuals,
    assemble_from_context,
    list_selectable_developers,
    select_developer,
)

CUTOFF = datetime(2015, 8, 6, 0, 0, 0, tzinfo=UTC)


def _asof_bundle() -> AsOfEventBundle:
    meta = Metadata(
        run_id="u3-test-run",
        source_manifest_hash="a" * 64,
        config_hash="b" * 64,
        analysis_cutoff=CUTOFF,
        purpose="asof",
        status="ok",
        schema_version=SCHEMA_VERSION,
    )
    comments = (
        # Eski tarihsel bağ (R12 ve F6 öncesi): dev:old -> dev:a
        {
            "event_id": "issue_comment:1",
            "pr_id": "10",
            "commenter_id": "dev:old",
            "author_id": "dev:a",
            "created_at": datetime(2014, 1, 10, 12, 0, 0, tzinfo=UTC),
            "comment_kind": "issue_comment",
        },
        # F6 içinde aktif sosyal bağ: dev:b -> dev:a ve dev:c -> dev:a
        {
            "event_id": "issue_comment:2",
            "pr_id": "20",
            "commenter_id": "dev:b",
            "author_id": "dev:a",
            "created_at": datetime(2015, 5, 1, 10, 0, 0, tzinfo=UTC),
            "comment_kind": "issue_comment",
        },
        {
            "event_id": "issue_comment:3",
            "pr_id": "21",
            "commenter_id": "dev:c",
            "author_id": "dev:a",
            "created_at": datetime(2015, 6, 1, 10, 0, 0, tzinfo=UTC),
            "comment_kind": "issue_comment",
        },
    )
    contributions = (
        # R12 öncesi eski teknik katkı (sadece H'de görünmeli, R12'de değil)
        {
            "commit_sha": "sha_old",
            "developer_id": "dev:old",
            "module_id": "module:m1",
            "committed_at": datetime(2014, 2, 1, 0, 0, 0, tzinfo=UTC),
            "has_main": True,
            "has_test": False,
        },
        # R12 içinde ama F6 öncesinde teknik katkı (dev:tech_only sosyal ağda yok!)
        {
            "commit_sha": "sha_r12_1",
            "developer_id": "dev:a",
            "module_id": "module:m1",
            "committed_at": datetime(2014, 11, 1, 0, 0, 0, tzinfo=UTC),
            "has_main": True,
            "has_test": False,
        },
        {
            "commit_sha": "sha_r12_2",
            "developer_id": "dev:tech_only",
            "module_id": "module:m2",
            "committed_at": datetime(2014, 12, 1, 0, 0, 0, tzinfo=UTC),
            "has_main": True,
            "has_test": False,
        },
        # F6 içinde teknik katkı
        {
            "commit_sha": "sha_f6_1",
            "developer_id": "dev:b",
            "module_id": "module:m2",
            "committed_at": datetime(2015, 4, 1, 0, 0, 0, tzinfo=UTC),
            "has_main": True,
            "has_test": False,
        },
    )
    return AsOfEventBundle(
        metadata=meta,
        developers=(),
        comments=comments,
        contributions=contributions,
        module_map=(),
        quality={
            "identity_policy": "retrospective_sha_standardization",
            "sha_reference_version": "v1",
            "observed_until": "2015-08-05T23:59:59Z",
        },
    )


def test_subtract_calendar_months_handles_normal_and_month_end_clamping():
    assert subtract_calendar_months(CUTOFF, 12) == datetime(2014, 8, 6, 0, 0, 0, tzinfo=UTC)
    assert subtract_calendar_months(CUTOFF, 6) == datetime(2015, 2, 6, 0, 0, 0, tzinfo=UTC)
    assert subtract_calendar_months(datetime(2015, 3, 31, 0, 0, 0, tzinfo=UTC), 1) == datetime(
        2015, 2, 28, 0, 0, 0, tzinfo=UTC
    )
    assert subtract_calendar_months(datetime(2016, 3, 31, 0, 0, 0, tzinfo=UTC), 1) == datetime(
        2016, 2, 29, 0, 0, 0, tzinfo=UTC
    )


def test_build_analysis_context_builds_h_r12_f6_and_is_compatible_with_ml_scoring():
    asof = _asof_bundle()
    context = build_analysis_context_from_asof(asof, CUTOFF, {"available": False})

    # H(C): başlangıçtan C'ye tüm sosyal bağlar (dev:old dahil)
    assert context.historical_snapshot.metadata.window_start is None
    assert context.historical_snapshot.metadata.window_end == CUTOFF
    assert ("dev:a", "dev:old") in context.history_social_pairs
    assert ("dev:a", "dev:b") in context.history_social_pairs
    assert ("dev:a", "dev:c") in context.history_social_pairs
    assert "dev:tech_only" not in context.historical_snapshot.social_nodes

    # R12(C): [2014-08-06, 2015-08-06) -> dev:old dışarıda, dev:tech_only içeride
    assert context.technical_active_snapshot.metadata.window_start == datetime(
        2014, 8, 6, 0, 0, 0, tzinfo=UTC
    )
    assert "dev:old" not in context.technical_active_snapshot.technical_developers
    assert "dev:tech_only" in context.technical_active_snapshot.technical_developers

    # F6(C): [2015-02-06, 2015-08-06) ve metadata Kişi 3 score_pairs ile uyumlu
    assert context.ml_snapshot.metadata.window_start == datetime(2015, 2, 6, 0, 0, 0, tzinfo=UTC)
    assert context.metadata.window_start == context.ml_snapshot.metadata.window_start
    assert context.metadata.window_end == context.ml_snapshot.metadata.window_end

    # Provenans bilgileri korunmuş olmalı
    assert context.quality["identity_policy"] == "retrospective_sha_standardization"
    assert context.quality["sha_reference_version"] == "v1"

    # Kişi 3'ün gerçek score_pairs doğrulamasından hatasız geçmeli
    scores = score_pairs(context, [("dev:b", "dev:c")], model=None)
    assert len(scores) == 1
    assert scores[0].score_type == "unavailable"


def test_select_developer_supports_pagerank_betweenness_and_manual_union():
    context = build_analysis_context_from_asof(_asof_bundle(), CUTOFF, {"available": False})
    metrics = compute_metrics(context.historical_snapshot)

    # Elle seçim listesi sosyal + aktif teknik birleşimi olmalı
    selectable = list_selectable_developers(context)
    assert "dev:tech_only" in selectable
    assert "dev:old" in selectable

    # Varsayılan: en yüksek PageRank (dev:a'ya hem b hem c'den ok geliyor)
    default_dev = select_developer(context, metrics, mode="pagerank")
    assert default_dev == "dev:a"

    # Elle seçim: sosyal ağda olmayan teknik katkıcı seçilebilmeli
    assert (
        select_developer(context, metrics, mode="manual", manual_developer_id="dev:tech_only")
        == "dev:tech_only"
    )

    with pytest.raises(ValueError, match="not in selectable"):
        select_developer(context, metrics, mode="manual", manual_developer_id="dev:unknown")


def test_assemble_from_context_runs_pipeline_and_marks_missing_model_partial():
    context = build_analysis_context_from_asof(_asof_bundle(), CUTOFF, {"available": False})

    def fake_removal(ctx: AnalysisContext, dev_id: str) -> RemovalResult:
        return RemovalResult(
            metadata=ctx.metadata,
            developer_id=dev_id,
            before={"node_count": len(ctx.historical_snapshot.social_nodes)},
            after={"node_count": len(ctx.historical_snapshot.social_nodes) - 1},
            affected_modules=(
                {"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 1},
            ),
            preexisting_fragile=(),
            coverage_warnings=(),
        )

    def fake_recommend(ctx, removal, provider, limit) -> list[Recommendation]:
        # score_provider'ın gerçekten çağrılabilir olduğunu da doğrulayalım
        _ = provider([("dev:b", "dev:c")])
        return []

    bundle = assemble_from_context(
        context,
        model=None,
        selection_mode="pagerank",
        simulate_removal_fn=fake_removal,
        recommend_fn=fake_recommend,
    )

    assert bundle.metadata.status == "partial"
    assert "MODEL_UNAVAILABLE" in bundle.metadata.warnings
    assert bundle.removal is not None
    assert bundle.removal.developer_id == "dev:a"
    assert bundle.historical_metrics.graph_summary["node_count"] == 4
    assert bundle.evaluation["status"] == "MODEL_UNAVAILABLE"


def test_assemble_analysis_with_visuals_renders_three_pngs_from_historical_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    root = Path(__file__).resolve().parents[2]
    config = load_config(root / "config/default.json")
    context = build_analysis_context_from_asof(_asof_bundle(), CUTOFF, {"available": False})

    monkeypatch.setattr(
        "devrescue.orchestration._prepare_analysis_context",
        lambda _cfg: (context, None),
    )

    out_dir = tmp_path / "visuals"
    bundle, visuals = assemble_analysis_with_visuals(
        config,
        selection_mode="pagerank",
        visuals_output_dir=out_dir,
    )

    assert bundle.removal is not None
    assert bundle.removal.developer_id == "dev:a"
    assert tuple(path.name for path in visuals.files) == (
        "social_network.png",
        "technical_network.png",
        "network_schema.png",
    )
    assert len(visuals.files) == len(visuals.captions) == 3
    for path in visuals.files:
        assert path.is_file()
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

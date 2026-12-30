"""Kişi 5 — KAB05 önleyici iş birliği öneri motoru kabul ve birim testleri."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import numpy as np
import pytest
from sklearn.ensemble import RandomForestClassifier

from contracts.types import (
    FEATURE_COLUMNS,
    SCHEMA_VERSION,
    AnalysisContext,
    GraphSnapshot,
    Metadata,
    ModelBundle,
    PairScore,
    RemovalResult,
    Row,
)
from devrescue.recommendations.engine import (
    EXISTING_SOCIAL_DAMPING,
    RISK_WEIGHT,
    SOCIAL_WEIGHT,
    TECHNICAL_WEIGHT,
    make_score_provider,
    recommend,
)

CUTOFF = datetime(2015, 8, 6, 0, 0, 0, tzinfo=UTC)
R12_START = datetime(2014, 8, 6, 0, 0, 0, tzinfo=UTC)
F6_START = datetime(2015, 2, 6, 0, 0, 0, tzinfo=UTC)
SYNTHETIC_IDENTITY_PROVENANCE = {
    "identity_policy": "strict_historical",
    "sha_reference_version": None,
    "sha_reference_manifest_hash": None,
    "sha_observed_on": None,
}


def _meta(
    purpose: str = "analysis",
    *,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    status: str = "ok",
) -> Metadata:
    return Metadata(
        run_id="test-run-1",
        source_manifest_hash="a" * 64,
        config_hash="b" * 64,
        analysis_cutoff=CUTOFF,
        purpose=purpose,
        status=status,  # type: ignore[arg-type]
        schema_version=SCHEMA_VERSION,
        window_start=window_start,
        window_end=window_end,
    )


def _make_context(
    *,
    hist_social_nodes: tuple[str, ...] = (),
    hist_social_edges: tuple[Row, ...] = (),
    hist_tech_edges: tuple[Row, ...] = (),
    r12_tech_edges: tuple[Row, ...] = (),
    r12_modules: tuple[str, ...] | None = None,
    f6_social_nodes: tuple[str, ...] = (),
    f6_social_edges: tuple[Row, ...] = (),
    f6_tech_edges: tuple[Row, ...] = (),
    history_social_pairs: frozenset[tuple[str, str]] | None = None,
) -> AnalysisContext:
    hist_devs = tuple(sorted({e["developer_id"] for e in hist_tech_edges}))
    hist_mods = tuple(sorted({e["module_id"] for e in hist_tech_edges}))
    historical = GraphSnapshot(
        metadata=_meta("historical", window_start=None, window_end=CUTOFF),
        social_nodes=tuple(sorted(hist_social_nodes)),
        social_edges=hist_social_edges,
        technical_developers=hist_devs,
        modules=hist_mods,
        technical_edges=hist_tech_edges,
    )

    r12_devs = tuple(sorted({e["developer_id"] for e in r12_tech_edges}))
    derived_r12_mods = (
        tuple(sorted(r12_modules))
        if r12_modules is not None
        else tuple(sorted({e["module_id"] for e in r12_tech_edges}))
    )
    active_tech = GraphSnapshot(
        metadata=_meta("technical_active", window_start=R12_START, window_end=CUTOFF),
        social_nodes=(),
        social_edges=(),
        technical_developers=r12_devs,
        modules=derived_r12_mods,
        technical_edges=r12_tech_edges,
    )

    f6_devs = tuple(sorted({e["developer_id"] for e in f6_tech_edges}))
    f6_mods = tuple(sorted({e["module_id"] for e in f6_tech_edges}))
    ml_snapshot = GraphSnapshot(
        metadata=_meta("ml", window_start=F6_START, window_end=CUTOFF),
        social_nodes=tuple(sorted(f6_social_nodes)),
        social_edges=f6_social_edges,
        technical_developers=f6_devs,
        modules=f6_mods,
        technical_edges=f6_tech_edges,
    )

    if history_social_pairs is None:
        pairs = {
            (e["src"], e["dst"]) if e["src"] < e["dst"] else (e["dst"], e["src"])
            for e in hist_social_edges
        }
        history_social_pairs = frozenset(pairs)

    return AnalysisContext(
        metadata=_meta("analysis", window_start=F6_START, window_end=CUTOFF),
        historical_snapshot=historical,
        technical_active_snapshot=active_tech,
        ml_snapshot=ml_snapshot,
        history_social_pairs=history_social_pairs,
        quality={},
        model_info={},
    )


def _make_removal(developer_id: str, affected_modules: tuple[Row, ...]) -> RemovalResult:
    return RemovalResult(
        metadata=_meta("removal", window_start=R12_START, window_end=CUTOFF),
        developer_id=developer_id,
        before={},
        after={},
        affected_modules=affected_modules,
        preexisting_fragile=(),
        coverage_warnings=(),
    )


def test_existing_historical_link_never_calls_rf_and_uses_damping_formula():
    # A->B (2) + B->A (3) => yönsüz ağırlık w=5 => S = 5 / (5 + 5) = 0.5
    context = _make_context(
        hist_social_nodes=("dev:a", "dev:b"),
        hist_social_edges=(
            {"src": "dev:a", "dst": "dev:b", "weight": 2},
            {"src": "dev:b", "dst": "dev:a", "weight": 3},
        ),
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 10},
            {"developer_id": "dev:a", "module_id": "module:shared", "weight": 4},
            {"developer_id": "dev:b", "module_id": "module:shared", "weight": 4},
        ),
        f6_social_nodes=("dev:a", "dev:b"),
    )
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 10},),
    )

    called_pairs: list[tuple[str, str]] = []

    def spy_provider(pairs: list[tuple[str, str]]) -> list[PairScore]:
        called_pairs.extend(pairs)
        return []

    recs = recommend(context, removal, spy_provider)
    assert called_pairs == [], "Mevcut tarihsel sosyal bağ için RF kesinlikle çağrılmamalı!"
    assert len(recs) == 1
    rec = recs[0]
    assert rec.candidate_id == "dev:b"
    assert rec.module_id == "module:m1"
    assert rec.social_basis == "existing"
    expected_s = 5.0 / (5.0 + EXISTING_SOCIAL_DAMPING)
    assert rec.S == pytest.approx(expected_s)
    assert rec.T > 0.0
    assert rec.R == pytest.approx(1.0)
    assert rec.score == pytest.approx(
        SOCIAL_WEIGHT * rec.S + TECHNICAL_WEIGHT * rec.T + RISK_WEIGHT * rec.R
    )
    assert rec.potential_after["a_after"] == 0
    assert rec.potential_after["a_potential"] == 1
    assert rec.potential_after["still_fragile"] is True


def test_silent_last_six_months_still_preserves_existing_historical_link():
    # Son 6 ayda (F6) hiçbir sosyal kenar yok, ama H(C)'de eski bağ var (w=5)
    context = _make_context(
        hist_social_nodes=("dev:a", "dev:b"),
        hist_social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 5},),
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 8},
            {"developer_id": "dev:b", "module_id": "module:other", "weight": 3},
        ),
        f6_social_nodes=("dev:a", "dev:b"),
        f6_social_edges=(),
    )
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 8},),
    )

    def fail_if_called(pairs: list[tuple[str, str]]) -> list[PairScore]:
        raise AssertionError(f"Eski tarihsel bağ RF'ye gitmemeliydi: {pairs}")

    recs = recommend(context, removal, fail_if_called)
    assert len(recs) == 1
    assert recs[0].social_basis == "existing"
    assert recs[0].S == pytest.approx(0.5)
    assert recs[0].T == pytest.approx(0.0)


def test_active_module_contributor_excluded_while_past_contributor_eligible():
    # dev:b m1'de R12 içinde aktif -> ELENMELİ.
    # dev:c m1'de yalnızca geçmişte (H) katkı yapmış, R12'de başka modülde aktif -> ADAY OLABİLİR.
    context = _make_context(
        hist_social_nodes=("dev:a", "dev:b", "dev:c"),
        hist_social_edges=(
            {"src": "dev:a", "dst": "dev:b", "weight": 10},
            {"src": "dev:a", "dst": "dev:c", "weight": 5},
        ),
        hist_tech_edges=(
            {"developer_id": "dev:c", "module_id": "module:m1", "weight": 2},
        ),
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 8},
            {"developer_id": "dev:b", "module_id": "module:m1", "weight": 2},
            {"developer_id": "dev:c", "module_id": "module:m2", "weight": 5},
        ),
    )
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 2, "a_after": 1, "R": 0.8, "K": 10},),
    )

    recs = recommend(context, removal, lambda pairs: [])
    assert len(recs) == 1
    assert recs[0].candidate_id == "dev:c"
    assert recs[0].potential_after["a_after"] == 1
    assert recs[0].potential_after["a_potential"] == 2
    assert recs[0].potential_after["still_fragile"] is False
    assert "geçmiş katkı deneyimi" in recs[0].reason


def test_zero_social_and_zero_technical_candidate_is_eliminated():
    # dev:b'nin dev:a ile ne sosyal bağı (RF=0) ne de ortak modülü (T=0) var -> elenmeli
    context = _make_context(
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 10},
            {"developer_id": "dev:b", "module_id": "module:unrelated", "weight": 5},
        ),
        f6_social_nodes=("dev:a", "dev:b"),
    )
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 10},),
    )

    def zero_rf(pairs: list[tuple[str, str]]) -> list[PairScore]:
        return [
            PairScore(
                u=u,
                v=v,
                score=0.0,
                score_type="rf_uncalibrated",
                eligible=True,
                reason="ok",
                model_id="rf-v1",
                feature_cutoff=CUTOFF,
            )
            for u, v in pairs
        ]

    assert recommend(context, removal, zero_rf) == []


def test_tie_breaking_selects_smallest_candidate_id():
    context = _make_context(
        hist_social_nodes=("dev:a", "dev:b", "dev:c"),
        hist_social_edges=(
            {"src": "dev:a", "dst": "dev:c", "weight": 5},
            {"src": "dev:a", "dst": "dev:b", "weight": 5},
        ),
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 10},
            {"developer_id": "dev:b", "module_id": "module:other", "weight": 3},
            {"developer_id": "dev:c", "module_id": "module:other", "weight": 3},
        ),
    )
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 10},),
    )

    recs = recommend(context, removal, lambda pairs: [])
    assert len(recs) == 1
    assert recs[0].candidate_id == "dev:b"


def test_unique_candidate_and_module_greedy_respects_r_order_and_limit_three():
    # KAB04/KAB05: R=0.9 (a_after=1) modülü, R=0.8 (a_after=0) modülünden ÖNCE gelmeli!
    # 4 kırılgan modül ve 4 aday varken en fazla 3 öneri, benzersiz aday ve modül dönmeli.
    context = _make_context(
        hist_social_nodes=("dev:a", "dev:c1", "dev:c2", "dev:c3", "dev:c4"),
        hist_social_edges=(
            {"src": "dev:a", "dst": "dev:c1", "weight": 20},
            {"src": "dev:a", "dst": "dev:c2", "weight": 10},
            {"src": "dev:a", "dst": "dev:c3", "weight": 5},
            {"src": "dev:a", "dst": "dev:c4", "weight": 2},
        ),
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m_high_r", "weight": 9},
            {"developer_id": "dev:a", "module_id": "module:m_zero_after", "weight": 8},
            {"developer_id": "dev:a", "module_id": "module:m_third", "weight": 7},
            {"developer_id": "dev:a", "module_id": "module:m_fourth", "weight": 6},
            {"developer_id": "dev:c1", "module_id": "module:other", "weight": 3},
            {"developer_id": "dev:c2", "module_id": "module:other", "weight": 3},
            {"developer_id": "dev:c3", "module_id": "module:other", "weight": 3},
            {"developer_id": "dev:c4", "module_id": "module:other", "weight": 3},
        ),
    )
    # Bilerek ters sırada veriyoruz: motor R azalan sırayı korumalı
    removal = _make_removal(
        "dev:a",
        (
            {"module_id": "module:m_fourth", "a_before": 1, "a_after": 0, "R": 0.6, "K": 6},
            {"module_id": "module:m_zero_after", "a_before": 1, "a_after": 0, "R": 0.8, "K": 8},
            {"module_id": "module:m_high_r", "a_before": 2, "a_after": 1, "R": 0.9, "K": 10},
            {"module_id": "module:m_third", "a_before": 1, "a_after": 0, "R": 0.7, "K": 7},
        ),
    )

    recs = recommend(context, removal, lambda pairs: [], limit=3)
    assert len(recs) == 3
    assert [r.rank for r in recs] == [1, 2, 3]
    assert [r.module_id for r in recs] == [
        "module:m_high_r",
        "module:m_zero_after",
        "module:m_third",
    ]
    assert [r.candidate_id for r in recs] == ["dev:c1", "dev:c2", "dev:c3"]
    assert len({r.candidate_id for r in recs}) == 3
    assert len({r.module_id for r in recs}) == 3


def test_new_predicted_pair_and_out_of_f6_technical_only_and_bot_exclusion():
    context = _make_context(
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 10},
            {"developer_id": "dev:a", "module_id": "module:m2", "weight": 5},
            {"developer_id": "dev:a", "module_id": "module:shared", "weight": 4},
            # dev:new_u6 -> F6 içinde, RF skoru alacak
            {"developer_id": "dev:new_u6", "module_id": "module:shared", "weight": 4},
            # dev:tech_only -> F6 dışında ama ortak modülü var (T > 0)
            {"developer_id": "dev:tech_only", "module_id": "module:shared", "weight": 4},
            # bot kesinlikle elenmeli
            {"developer_id": "dev:ghost", "module_id": "module:shared", "weight": 100},
        ),
        f6_social_nodes=("dev:a", "dev:new_u6"),
    )
    removal = _make_removal(
        "dev:a",
        (
            {"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 10},
            {"module_id": "module:m2", "a_before": 1, "a_after": 0, "R": 0.9, "K": 5},
        ),
    )

    seen_pairs: list[tuple[str, str]] = []

    def rf_provider(pairs: list[tuple[str, str]]) -> list[PairScore]:
        seen_pairs.extend(pairs)
        return [
            PairScore(
                u=u,
                v=v,
                score=0.75,
                score_type="rf_uncalibrated",
                eligible=True,
                reason="ok",
                model_id="rf-eval-1",
                feature_cutoff=CUTOFF,
            )
            for u, v in pairs
        ]

    recs = recommend(context, removal, rf_provider)
    assert seen_pairs == [("dev:a", "dev:new_u6")]
    assert len(recs) == 2
    assert recs[0].candidate_id == "dev:new_u6"
    assert recs[0].social_basis == "new_predicted"
    assert recs[0].S == pytest.approx(0.75)

    assert recs[1].candidate_id == "dev:tech_only"
    assert recs[1].social_basis == "technical_only"
    assert recs[1].S == pytest.approx(0.0)
    assert recs[1].T > 0.0
    assert all(r.candidate_id != "dev:ghost" for r in recs)


def test_model_unavailable_falls_back_to_technical_only_with_warning():
    context = _make_context(
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 10},
            {"developer_id": "dev:a", "module_id": "module:shared", "weight": 5},
            {"developer_id": "dev:b", "module_id": "module:shared", "weight": 5},
        ),
        f6_social_nodes=("dev:a", "dev:b"),
    )
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 10},),
    )

    provider = make_score_provider(context, model=None)
    recs = recommend(context, removal, provider)
    assert len(recs) == 1
    assert recs[0].candidate_id == "dev:b"
    assert recs[0].social_basis == "technical_only"
    assert recs[0].S == pytest.approx(0.0)
    assert recs[0].T > 0.0
    assert "rf_score_unavailable" in recs[0].metadata.warnings


def test_make_score_provider_integrates_with_trained_rf_model():
    # Kişi 3'ün gerçek ml.scoring.score_pairs fonksiyonu ile uçtan uca entegrasyon
    X = np.array(
        [
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            [2.0, 0.5, 2.0, 0.8, 0.5, 0.5],
            [0.0, 0.0, 0.0, 0.1, 0.2, 0.2],
            [3.0, 0.7, 3.0, 0.9, 0.6, 0.8],
        ]
    )
    y = np.array([0, 1, 0, 1])
    clf = RandomForestClassifier(n_estimators=10, random_state=42).fit(X, y)

    model_bundle = ModelBundle(
        model=clf,
        model_id="rf-test-v1",
        feature_columns=FEATURE_COLUMNS,
        feature_schema_version=SCHEMA_VERSION,
        model_card={
            "feature_columns": list(FEATURE_COLUMNS),
            "feature_schema_version": SCHEMA_VERSION,
            "final_refit_periods": ["train_a", "train_b", "validation"],
            "identity_provenance": dict(SYNTHETIC_IDENTITY_PROVENANCE),
            "periods": {
                "train_a": {
                    "feature_start": "2013-01-01T00:00:00Z",
                    "cutoff": "2013-07-01T00:00:00Z",
                    "label_end": "2014-01-01T00:00:00Z",
                },
                "train_b": {
                    "feature_start": "2013-07-01T00:00:00Z",
                    "cutoff": "2014-01-01T00:00:00Z",
                    "label_end": "2014-07-01T00:00:00Z",
                },
                "validation": {
                    "feature_start": "2014-01-01T00:00:00Z",
                    "cutoff": "2014-07-01T00:00:00Z",
                    "label_end": "2015-01-01T00:00:00Z",
                },
            },
        },
        evaluation={},
        artifact_paths={},
    )

    context = _make_context(
        hist_social_nodes=("dev:a", "dev:b", "dev:hub"),
        hist_social_edges=(
            {"src": "dev:a", "dst": "dev:hub", "weight": 3},
            {"src": "dev:b", "dst": "dev:hub", "weight": 3},
        ),
        r12_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:m1", "weight": 10},
            {"developer_id": "dev:a", "module_id": "module:shared", "weight": 5},
            {"developer_id": "dev:b", "module_id": "module:shared", "weight": 5},
        ),
        f6_social_nodes=("dev:a", "dev:b", "dev:hub"),
        f6_social_edges=(
            {"src": "dev:a", "dst": "dev:hub", "weight": 2},
            {"src": "dev:b", "dst": "dev:hub", "weight": 2},
        ),
        f6_tech_edges=(
            {"developer_id": "dev:a", "module_id": "module:shared", "weight": 5},
            {"developer_id": "dev:b", "module_id": "module:shared", "weight": 5},
        ),
    )
    context = replace(
        context,
        quality={"identity_provenance": dict(SYNTHETIC_IDENTITY_PROVENANCE)},
    )
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 10},),
    )

    provider = make_score_provider(context, model_bundle)
    recs = recommend(context, removal, provider)
    assert len(recs) == 1
    assert recs[0].candidate_id == "dev:b"
    assert recs[0].social_basis == "new_predicted"
    assert 0.0 < recs[0].S <= 1.0
    assert "rf-test-v1" in recs[0].reason


def test_no_fragile_modules_or_limit_zero_returns_empty():
    context = _make_context(
        r12_tech_edges=({"developer_id": "dev:a", "module_id": "module:m1", "weight": 5},)
    )
    # a_after = 2 -> kırılgan değil
    removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 3, "a_after": 2, "R": 0.5, "K": 10},),
    )
    assert recommend(context, removal, lambda pairs: []) == []

    fragile_removal = _make_removal(
        "dev:a",
        ({"module_id": "module:m1", "a_before": 1, "a_after": 0, "R": 1.0, "K": 5},),
    )
    assert recommend(context, fragile_removal, lambda pairs: [], limit=0) == []

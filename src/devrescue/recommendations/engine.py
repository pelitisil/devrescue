"""Kişi 5 — Ömer Faruk Bakırcı: Sabit kurallı önleyici iş birliği öneri motoru (U1 / KAB05).

Bu modül:
- Kişi 4'ün RemovalResult çıktısını ve Kişi 5'in AnalysisContext bağlamını tüketir.
- Sosyal yakınlık (S) için mevcut tarihsel bağlarda w/(w+5) kullanır ve RF çağırmaz;
  yeni ve F6 kapsamındaki çiftler için ScoreProvider adaptörü üzerinden RF skoru alır.
- Teknik yakınlık (T) için Kişi 2'nin ortak cosine_similarity fonksiyonunu R12 vektörleriyle çağırır.
- Sabit 0.50*S + 0.30*T + 0.20*R puanıyla en fazla 3 benzersiz aday/modül önerisi üretir.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Literal

from contracts.types import (
    SCHEMA_VERSION,
    AnalysisContext,
    GraphSnapshot,
    ModelBundle,
    PairScore,
    Recommendation,
    RemovalResult,
    Row,
    ScoreProvider,
)
from devrescue.graphs.builders import build_undirected_social_edges
from devrescue.graphs.similarity import cosine_similarity
from devrescue.ml.scoring import score_pairs

SOCIAL_WEIGHT = 0.50
TECHNICAL_WEIGHT = 0.30
RISK_WEIGHT = 0.20
EXISTING_SOCIAL_DAMPING = 5.0

_EXCLUDED_NON_HUMAN_IDS = frozenset(
    {
        "dev:cloudbees-pull-request-builder",
        "dev:ghost",
        "dev:bob t builder",
    }
)


def make_score_provider(
    context: AnalysisContext,
    model: ModelBundle | None,
) -> ScoreProvider:
    """Kişi 3'ün score_pairs yüzeyini Recommendation motorunun ScoreProvider protokolüne bağlar."""

    def _provider(pairs: list[tuple[str, str]]) -> list[PairScore]:
        return score_pairs(context, pairs, model)

    return _provider


def recommend(
    context: AnalysisContext,
    removal: RemovalResult,
    score_provider: ScoreProvider,
    limit: int = 3,
) -> list[Recommendation]:
    """0–3 benzersiz aday/modül önerisi üret; tüm puanları d çıkarılmadan önceki grafiklerden hesapla."""
    _validate_inputs(context, removal, score_provider, limit)
    if limit == 0:
        return []

    developer_id = removal.developer_id
    fragile_modules = _ordered_fragile_modules(removal.affected_modules)
    if not fragile_modules:
        return []

    historical = context.historical_snapshot
    active_tech = context.technical_active_snapshot
    ml_snapshot = context.ml_snapshot

    # 1. R12 teknik katkı haritaları (d çıkarılmadan önceki gerçek katkılar)
    active_modules = tuple(sorted(active_tech.modules))
    dev_module_weights, module_active_devs = _build_technical_maps(active_tech)
    historical_module_devs = _build_historical_module_devs(historical)

    # R12'de aktif teknik katkısı bulunan aday havuzu (d ve bot/ghost hariç)
    eligible_pool = sorted(
        dev
        for dev, mod_map in dev_module_weights.items()
        if dev != developer_id
        and dev not in _EXCLUDED_NON_HUMAN_IDS
        and any(w > 0 for w in mod_map.values())
    )
    if not eligible_pool:
        return []

    # 2. Tarihsel sosyal ağdan yönsüz ağırlıklar (H(C)) ve tüm geçmiş çiftler
    undirected_weights = _build_undirected_weight_map(historical)
    history_pairs = _normalize_history_pairs(context.history_social_pairs, undirected_weights)

    # 3. Yeni bağlantı adayları için RF skorlarını TEK SEFERDE ve sadece mevcut bağı OLMAYAN,
    #    F6 (U6) kapsamındaki çiftler için iste (KAB05: mevcut tarihsel bağ RF'ye gitmez!)
    u6_nodes = set(ml_snapshot.social_nodes)
    pairs_for_rf: list[tuple[str, str]] = []
    seen_rf_pairs: set[tuple[str, str]] = set()

    if developer_id in u6_nodes:
        for candidate_id in eligible_pool:
            pair = _canonical_pair(developer_id, candidate_id)
            if pair in history_pairs:
                continue
            if candidate_id in u6_nodes and pair not in seen_rf_pairs:
                seen_rf_pairs.add(pair)
                pairs_for_rf.append(pair)

    rf_scores_by_pair: dict[tuple[str, str], PairScore] = {}
    if pairs_for_rf:
        pair_results = score_provider(sorted(pairs_for_rf))
        for item in pair_results:
            rf_scores_by_pair[_canonical_pair(item.u, item.v)] = item

    # 4. d'nin R12 modül vektörü
    d_vector = _module_vector(dev_module_weights.get(developer_id, {}), active_modules)

    # 5. Her riskli modül için (R azalan sırada) en yüksek skorlu benzersiz adayı seç (greedy)
    recommendations: list[Recommendation] = []
    used_candidates: set[str] = set()
    used_modules: set[str] = set()

    for mod_row in fragile_modules:
        if len(recommendations) >= limit:
            break

        module_id = str(mod_row["module_id"])
        if module_id in used_modules:
            continue

        risk_r = float(mod_row["R"])
        a_after = int(mod_row["a_after"])
        a_before = int(mod_row["a_before"]) if "a_before" in mod_row else a_after + 1
        active_in_module = module_active_devs.get(module_id, set())

        best_choice: tuple[
            float,
            str,
            float,
            float,
            Literal["existing", "new_predicted", "technical_only"],
            str,
            tuple[str, ...],
        ] | None = None

        for candidate_id in eligible_pool:
            if candidate_id in used_candidates:
                continue
            # Hedef modülde R12 içinde aktif katkısı bulunan geliştirici aday olamaz (KAB05)
            if candidate_id in active_in_module:
                continue

            # Sosyal yakınlık S
            social_s, social_basis, social_note, extra_warnings = _compute_social_score(
                developer_id=developer_id,
                candidate_id=candidate_id,
                undirected_weights=undirected_weights,
                history_pairs=history_pairs,
                u6_nodes=u6_nodes,
                rf_scores_by_pair=rf_scores_by_pair,
            )

            # Teknik yakınlık T (Kişi 2'nin ortak cosine_similarity fonksiyonu ile)
            c_vector = _module_vector(dev_module_weights.get(candidate_id, {}), active_modules)
            tech_t = max(0.0, float(cosine_similarity(d_vector, c_vector)))

            # Destek yokluğu elemesi: S=0 ve T=0 olan aday elenir (KAB05)
            if social_s == 0.0 and tech_t == 0.0:
                continue

            total_score = (
                SOCIAL_WEIGHT * social_s
                + TECHNICAL_WEIGHT * tech_t
                + RISK_WEIGHT * risk_r
            )
            if not math.isfinite(total_score):
                continue

            has_past_module_exp = candidate_id in historical_module_devs.get(module_id, set())
            reason = _build_reason(
                developer_id=developer_id,
                candidate_id=candidate_id,
                module_id=module_id,
                social_note=social_note,
                tech_t=tech_t,
                risk_r=risk_r,
                a_after=a_after,
                has_past_module_exp=has_past_module_exp,
                context=context,
            )

            # En yüksek skor, eşitlikte en küçük candidate_id
            if best_choice is None or (
                total_score > best_choice[0]
                or (total_score == best_choice[0] and candidate_id < best_choice[1])
            ):
                best_choice = (
                    total_score,
                    candidate_id,
                    social_s,
                    tech_t,
                    social_basis,
                    reason,
                    extra_warnings,
                )

        if best_choice is None:
            continue

        (
            best_score,
            best_candidate,
            best_s,
            best_t,
            best_basis,
            best_reason,
            item_warnings,
        ) = best_choice

        used_candidates.add(best_candidate)
        used_modules.add(module_id)

        a_potential = a_after + 1
        potential_after: Row = {
            "a_before": a_before,
            "a_after": a_after,
            "a_potential": a_potential,
            "still_fragile": a_potential <= 1,
            "transition": f"{a_after}->{a_potential}",
            "assumption": (
                "Adayın yeterli eğitimle bağımsız katkı sağlayabildiği varsayımı altındaki "
                "varsayımsal etki; kanıtlanmış bilgi aktarımı değildir."
            ),
        }

        rec_warnings = tuple(dict.fromkeys((*context.metadata.warnings, *item_warnings)))
        rec_metadata = replace(
            context.metadata,
            purpose="recommendations",
            window_start=active_tech.metadata.window_start,
            window_end=active_tech.metadata.window_end,
            warnings=rec_warnings,
        )

        recommendations.append(
            Recommendation(
                rank=len(recommendations) + 1,
                developer_id=developer_id,
                candidate_id=best_candidate,
                module_id=module_id,
                S=best_s,
                T=best_t,
                R=risk_r,
                score=best_score,
                social_basis=best_basis,
                reason=best_reason,
                potential_after=potential_after,
                metadata=rec_metadata,
            )
        )

    return recommendations


def _validate_inputs(
    context: AnalysisContext,
    removal: RemovalResult,
    score_provider: ScoreProvider,
    limit: int,
) -> None:
    if not isinstance(context, AnalysisContext):
        raise ValueError("context must be an AnalysisContext.")
    if not isinstance(removal, RemovalResult):
        raise ValueError("removal must be a RemovalResult.")
    if not callable(score_provider):
        raise ValueError("score_provider must be callable.")
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a non-negative integer.")

    if context.metadata.schema_version != SCHEMA_VERSION:
        raise ValueError("context schema_version is incompatible.")
    if removal.metadata.schema_version != SCHEMA_VERSION:
        raise ValueError("removal schema_version is incompatible.")
    if context.metadata.status not in {"ok", "partial"}:
        raise ValueError("context metadata status must be ok or partial.")
    if removal.metadata.status not in {"ok", "partial"}:
        raise ValueError("removal metadata status must be ok or partial.")

    _ensure_utc(context.metadata.analysis_cutoff, "context.metadata.analysis_cutoff")
    _ensure_utc(removal.metadata.analysis_cutoff, "removal.metadata.analysis_cutoff")
    if context.metadata.analysis_cutoff != removal.metadata.analysis_cutoff:
        raise ValueError("context and removal analysis_cutoff values must match.")

    for snap_name, snap in (
        ("historical_snapshot", context.historical_snapshot),
        ("technical_active_snapshot", context.technical_active_snapshot),
        ("ml_snapshot", context.ml_snapshot),
    ):
        if snap.metadata.schema_version != SCHEMA_VERSION:
            raise ValueError(f"{snap_name} schema_version is incompatible.")
        _ensure_utc(snap.metadata.analysis_cutoff, f"{snap_name}.metadata.analysis_cutoff")
        if snap.metadata.analysis_cutoff != context.metadata.analysis_cutoff:
            raise ValueError(f"{snap_name} analysis_cutoff must match context analysis_cutoff.")

    _ensure_developer_id(removal.developer_id, "removal.developer_id")


def _ordered_fragile_modules(affected_modules: tuple[Row, ...]) -> list[Row]:
    """Kırılgan modülleri (a_after <= 1) PRD §9 sırasıyla döndür (R azalan, eşitlikte a_after artan)."""
    fragile: list[Row] = []
    for row in affected_modules:
        if not isinstance(row, dict):
            raise ValueError("affected_modules entries must be dicts.")
        if "module_id" not in row or "R" not in row or "a_after" not in row:
            raise ValueError("Each affected module row requires module_id, R, and a_after.")
        module_id = row["module_id"]
        if not isinstance(module_id, str) or not module_id.startswith("module:"):
            raise ValueError(f"Invalid module_id: {module_id!r}")
        risk_r = float(row["R"])
        if not math.isfinite(risk_r) or risk_r < 0.0 or risk_r > 1.0:
            raise ValueError(f"Invalid risk score R for {module_id}: {risk_r!r}")
        a_after = row["a_after"]
        if type(a_after) is not int or a_after < 0:
            raise ValueError(f"Invalid a_after for {module_id}: {a_after!r}")
        if a_after <= 1:
            fragile.append(row)

    fragile.sort(
        key=lambda r: (
            -float(r["R"]),
            int(r["a_after"]),
            -int(r.get("K", 0)),
            str(r["module_id"]),
        )
    )
    return fragile


def _build_technical_maps(
    snapshot: GraphSnapshot,
) -> tuple[dict[str, dict[str, int]], dict[str, set[str]]]:
    dev_module_weights: dict[str, dict[str, int]] = defaultdict(dict)
    module_devs: dict[str, set[str]] = defaultdict(set)
    for edge in snapshot.technical_edges:
        dev_id = str(edge["developer_id"])
        mod_id = str(edge["module_id"])
        weight = int(edge["weight"])
        if weight > 0:
            dev_module_weights[dev_id][mod_id] = dev_module_weights[dev_id].get(mod_id, 0) + weight
            module_devs[mod_id].add(dev_id)
    return dev_module_weights, module_devs


def _build_historical_module_devs(historical: GraphSnapshot) -> dict[str, set[str]]:
    module_devs: dict[str, set[str]] = defaultdict(set)
    for edge in historical.technical_edges:
        if int(edge.get("weight", 0)) > 0:
            module_devs[str(edge["module_id"])].add(str(edge["developer_id"]))
    return module_devs


def _build_undirected_weight_map(historical: GraphSnapshot) -> dict[tuple[str, str], int]:
    undirected = build_undirected_social_edges(historical)
    return {
        _canonical_pair(str(edge["src"]), str(edge["dst"])): int(edge["weight"])
        for edge in undirected
    }


def _normalize_history_pairs(
    raw_pairs: frozenset[tuple[str, str]],
    undirected_weights: dict[tuple[str, str], int],
) -> set[tuple[str, str]]:
    normalized = {_canonical_pair(u, v) for u, v in raw_pairs if u != v}
    normalized.update(undirected_weights.keys())
    return normalized


def _compute_social_score(
    *,
    developer_id: str,
    candidate_id: str,
    undirected_weights: dict[tuple[str, str], int],
    history_pairs: set[tuple[str, str]],
    u6_nodes: set[str],
    rf_scores_by_pair: dict[tuple[str, str], PairScore],
) -> tuple[float, Literal["existing", "new_predicted", "technical_only"], str, tuple[str, ...]]:
    pair = _canonical_pair(developer_id, candidate_id)

    # 1. Mevcut tarihsel sosyal bağ (H(C)) -> RF ÇAĞRILMAZ
    if pair in history_pairs:
        weight = undirected_weights.get(pair, 1)
        social_s = float(weight) / (float(weight) + EXISTING_SOCIAL_DAMPING)
        return (
            social_s,
            "existing",
            f"Tarihsel sosyal bağ mevcut (yönsüz ağırlık w={weight}, S={social_s:.3f}; RF çağrılmadı)",
            (),
        )

    # 2. Yeni bağ ve F6 (U6) kapsamında -> RF skoru
    if developer_id in u6_nodes and candidate_id in u6_nodes:
        pair_score = rf_scores_by_pair.get(pair)
        if (
            pair_score is not None
            and pair_score.eligible
            and pair_score.score_type == "rf_uncalibrated"
            and pair_score.score is not None
            and math.isfinite(pair_score.score)
            and 0.0 <= pair_score.score <= 1.0
        ):
            val = float(pair_score.score)
            basis: Literal["new_predicted", "technical_only"] = (
                "new_predicted" if val > 0.0 else "technical_only"
            )
            return (
                val,
                basis,
                (
                    f"Yeni bağlantı için kalibre edilmemiş RF model skoru={val:.3f} "
                    f"(model={pair_score.model_id or 'bilinmiyor'})"
                ),
                (),
            )
        reason_detail = (
            pair_score.reason if pair_score is not None else "RF skoru alınamadı."
        )
        return (
            0.0,
            "technical_only",
            f"RF bağlantı skoru kullanılamadı ({reason_detail}); S=0 alındı",
            ("rf_score_unavailable",),
        )

    # 3. Tarihsel bağ yok ve F6 kapsamı dışında
    return (
        0.0,
        "technical_only",
        "Tarihsel sosyal bağ yok ve çift F6 (son 6 ay) kapsamı dışında; S=0 alındı",
        (),
    )


def _module_vector(weights: dict[str, int], ordered_modules: tuple[str, ...]) -> list[float]:
    return [float(weights.get(mod, 0)) for mod in ordered_modules]


def _build_reason(
    *,
    developer_id: str,
    candidate_id: str,
    module_id: str,
    social_note: str,
    tech_t: float,
    risk_r: float,
    a_after: int,
    has_past_module_exp: bool,
    context: AnalysisContext,
) -> str:
    cutoff_iso = context.metadata.analysis_cutoff.date().isoformat()
    past_exp_note = (
        " Adayın son 12 aydan önce bu modülde geçmiş katkı deneyimi bulunmaktadır."
        if has_past_module_exp
        else ""
    )
    return (
        f"{candidate_id}, {developer_id} projedeyken {module_id} modülündeki PR süreçlerine "
        f"dahil edilmek üzere önerilir (ayrılma sonrası kalan aktif katkıcı={a_after}, "
        f"commit payı R={risk_r:.3f}). {social_note}. R12 teknik modül kosinüs benzerliği "
        f"T={tech_t:.3f}.{past_exp_note} [Kesim={cutoff_iso}; H(C) sosyal, R12(C) teknik, F6(C) ML]"
    )


def _canonical_pair(u: str, v: str) -> tuple[str, str]:
    return (u, v) if u < v else (v, u)


def _ensure_utc(value: object, name: str) -> None:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError(f"{name} must be a timezone-aware UTC datetime.")


def _ensure_developer_id(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.startswith("dev:") or not value[4:].strip():
        raise ValueError(f"{name} must be a valid dev:<login> identifier.")

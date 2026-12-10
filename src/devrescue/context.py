"""Kişi 5 — Ömer Faruk Bakırcı: Ortak C kesiminde AnalysisContext kurucusu (U3).

Bu modül:
- Kişi 1'in get_events_asof ve Kişi 2'nin build_snapshot yüzeylerini çağırır.
- H(C) (historical), R12(C) (son 12 takvim ayı teknik aktif) ve F6(C) (son 6 takvim ayı ML)
  görünümlerini ve H(C)'nin tüm gözlenebilir yönsüz sosyal çiftlerini (history_social_pairs)
  tek bir AnalysisContext nesnesinde birleştirir.
- Kimlik eşleme, temizlik veya grafik algoritmalarını yeniden yazmaz.
"""

from __future__ import annotations

import calendar
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta

from contracts.types import (
    SCHEMA_VERSION,
    AnalysisContext,
    AsOfEventBundle,
    CleanEventBundle,
    Row,
)
from devrescue.data.asof import get_events_asof
from devrescue.graphs.builders import build_snapshot, build_undirected_social_edges

DEFAULT_RISK_MONTHS = 12
DEFAULT_FEATURE_MONTHS = 6


def subtract_calendar_months(dt: datetime, months: int) -> datetime:
    """UTC datetime değerinden tam takvim ayı çıkar (gün taşmalarında ay sonuna kırp)."""
    _ensure_utc(dt, "dt")
    if type(months) is not int or months <= 0:
        raise ValueError("months must be a positive integer.")

    total_months = (dt.year * 12 + (dt.month - 1)) - months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(dt.day, last_day)
    return dt.replace(year=year, month=month, day=day)


def build_analysis_context_from_asof(
    asof_events: AsOfEventBundle,
    cutoff: datetime,
    model_info: Row,
    *,
    risk_months: int = DEFAULT_RISK_MONTHS,
    feature_months: int = DEFAULT_FEATURE_MONTHS,
) -> AnalysisContext:
    """Hazır AsOfEventBundle üzerinden H(C), R12(C), F6(C) ve history_social_pairs üret."""
    if not isinstance(asof_events, AsOfEventBundle):
        raise ValueError("asof_events must be an AsOfEventBundle.")
    _ensure_utc(cutoff, "cutoff")
    if not isinstance(model_info, Mapping):
        raise ValueError("model_info must be a mapping.")
    if asof_events.metadata.schema_version != SCHEMA_VERSION:
        raise ValueError("AsOfEventBundle schema_version is incompatible.")
    if asof_events.metadata.status not in {"ok", "partial"}:
        raise ValueError("AsOfEventBundle must have ok or partial status.")
    _ensure_utc(asof_events.metadata.analysis_cutoff, "asof_events.metadata.analysis_cutoff")
    if asof_events.metadata.analysis_cutoff != cutoff:
        raise ValueError("AsOfEventBundle analysis_cutoff must match requested cutoff.")

    r12_start = subtract_calendar_months(cutoff, risk_months)
    f6_start = subtract_calendar_months(cutoff, feature_months)

    historical_snapshot = build_snapshot(asof_events, None, cutoff, "historical")
    technical_active_snapshot = build_snapshot(
        asof_events, r12_start, cutoff, "technical_active"
    )
    ml_snapshot = build_snapshot(asof_events, f6_start, cutoff, "ml")

    # H(C) içindeki tüm gözlenebilir yönsüz sosyal çiftler (u < v)
    undirected_social = build_undirected_social_edges(historical_snapshot)
    history_social_pairs = frozenset(
        (str(edge["src"]), str(edge["dst"]))
        if str(edge["src"]) < str(edge["dst"])
        else (str(edge["dst"]), str(edge["src"]))
        for edge in undirected_social
    )

    # context.metadata, Kişi 3'ün score_pairs doğrulamasına uygun olarak F6 penceresini taşır
    context_metadata = replace(
        asof_events.metadata,
        purpose="analysis_context",
        analysis_cutoff=cutoff,
        window_start=ml_snapshot.metadata.window_start,
        window_end=ml_snapshot.metadata.window_end,
    )

    quality_copy = dict(asof_events.quality)
    quality_copy.setdefault(
        "windows",
        {
            "historical": {"start": None, "end": cutoff.isoformat()},
            "technical_active": {"start": r12_start.isoformat(), "end": cutoff.isoformat()},
            "ml": {"start": f6_start.isoformat(), "end": cutoff.isoformat()},
        },
    )

    return AnalysisContext(
        metadata=context_metadata,
        historical_snapshot=historical_snapshot,
        technical_active_snapshot=technical_active_snapshot,
        ml_snapshot=ml_snapshot,
        history_social_pairs=history_social_pairs,
        quality=quality_copy,
        model_info=dict(model_info),
    )


def build_analysis_context(
    clean_events: CleanEventBundle,
    cutoff: datetime,
    model_info: Row,
) -> AnalysisContext:
    """H, R12, F6 ve tüm geçmiş sosyal çiftleri ortak C kesiminde birleştir."""
    if not isinstance(clean_events, CleanEventBundle):
        raise ValueError("clean_events must be a CleanEventBundle.")
    _ensure_utc(cutoff, "cutoff")
    if not isinstance(model_info, Mapping):
        raise ValueError("model_info must be a mapping.")

    asof_events = get_events_asof(clean_events, cutoff)
    return build_analysis_context_from_asof(asof_events, cutoff, model_info)


def _ensure_utc(value: object, name: str) -> None:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError(f"{name} must be a timezone-aware UTC datetime.")

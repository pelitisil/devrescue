"""Kişi 5 — UI durum, deterministik cache anahtarı ve güvenli CSV/JSON dışa aktarım (U4 / KAB06)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from contracts.types import SCHEMA_VERSION, AnalysisBundle

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_FORBIDDEN_KEYS = frozenset(
    {
        "email",
        "author_email",
        "committer_email",
        "raw_email",
        "raw_author_key",
        "raw_commenter_key",
        "raw_name",
        "author_name",
    }
)


def build_cache_key(
    *,
    source_manifest_hash: str,
    config_hash: str,
    analysis_cutoff: datetime,
    developer_id: str | None,
    model_id: str | None,
    feature_schema_version: int = SCHEMA_VERSION,
    schema_version: int = SCHEMA_VERSION,
    mode: str = "real",
) -> str:
    """Kişi, C, kaynak/config, model veya şema değiştiğinde deterministik olarak değişen anahtar."""
    payload = {
        "mode": mode,
        "schema_version": schema_version,
        "feature_schema_version": feature_schema_version,
        "source_manifest_hash": source_manifest_hash,
        "config_hash": config_hash,
        "analysis_cutoff": analysis_cutoff.isoformat(),
        "developer_id": developer_id,
        "model_id": model_id,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def sanitize_text(value: object, *, max_length: int = 240) -> str:
    """Uzun metinleri güvenle kısalt ve ham e-posta desenlerini maskele."""
    text = "" if value is None else str(value)
    text = _EMAIL_PATTERN.sub("[redacted-email]", text)
    if len(text) > max_length:
        return text[: max_length - 1] + "…"
    return text


def sanitize_for_export(value: Any) -> Any:
    """NaN/Infinity ve yasaklı ham ad/e-posta alanlarını tüm iç içe yapılardan temizle."""
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str):
        return _EMAIL_PATTERN.sub("[redacted-email]", value)
    if is_dataclass(value) and not isinstance(value, type):
        return sanitize_for_export(asdict(value))
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if key_str.lower() in _FORBIDDEN_KEYS:
                continue
            cleaned[key_str] = sanitize_for_export(v)
        return cleaned
    if isinstance(value, (list, tuple, set, frozenset)):
        return [sanitize_for_export(item) for item in value]
    return sanitize_text(value)


def export_bundle_json(bundle: AnalysisBundle) -> str:
    """AnalysisBundle çıktısını NaN/Infinity ve ham e-posta olmadan JSON olarak dışa aktar."""
    payload = {
        "export_type": "devrescue_analysis_bundle",
        "provenance": {
            "run_id": bundle.metadata.run_id,
            "schema_version": bundle.metadata.schema_version,
            "analysis_cutoff": bundle.metadata.analysis_cutoff.isoformat(),
            "status": bundle.metadata.status,
            "windows": bundle.quality.get("windows", {}),
            "real_vs_hypothetical_note": (
                "Ayrılma sonrası a_after gerçek R12 katkılarından, a_potential ise yeterli eğitim "
                "varsayımı altındaki varsayımsal etkiden türetilmiştir."
            ),
        },
        "bundle": sanitize_for_export(bundle),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def export_risk_csv(bundle: AnalysisBundle) -> str:
    """Modül risk tablosunu run_id, C ve R12 pencere bilgileriyle CSV olarak dışa aktar."""
    buffer = io.StringIO()
    windows = bundle.quality.get("windows", {})
    r12 = windows.get("technical_active", {}) if isinstance(windows, Mapping) else {}
    fieldnames = [
        "run_id",
        "analysis_cutoff",
        "r12_window_start",
        "r12_window_end",
        "developer_id",
        "module_id",
        "a_before",
        "a_after",
        "R",
        "K",
        "is_fragile",
        "measurement_type",
    ]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()

    if bundle.removal is None:
        return buffer.getvalue()

    for row in bundle.removal.affected_modules:
        clean = sanitize_for_export(row)
        a_after = clean.get("a_after")
        writer.writerow(
            {
                "run_id": bundle.metadata.run_id,
                "analysis_cutoff": bundle.metadata.analysis_cutoff.isoformat(),
                "r12_window_start": r12.get("start", ""),
                "r12_window_end": r12.get("end", bundle.metadata.analysis_cutoff.isoformat()),
                "developer_id": bundle.removal.developer_id,
                "module_id": clean.get("module_id", ""),
                "a_before": clean.get("a_before", ""),
                "a_after": a_after if a_after is not None else "",
                "R": clean.get("R", ""),
                "K": clean.get("K", ""),
                "is_fragile": (a_after <= 1) if isinstance(a_after, int) else "",
                "measurement_type": "observed_r12_simulation",
            }
        )
    return buffer.getvalue()


def export_recommendations_csv(bundle: AnalysisBundle) -> str:
    """0-3 öneri listesini gerçek/varsayımsal ayrımı ve pencere bilgisiyle CSV olarak dışa aktar."""
    buffer = io.StringIO()
    windows = bundle.quality.get("windows", {})
    r12 = windows.get("technical_active", {}) if isinstance(windows, Mapping) else {}
    f6 = windows.get("ml", {}) if isinstance(windows, Mapping) else {}
    fieldnames = [
        "run_id",
        "analysis_cutoff",
        "r12_window_start",
        "f6_window_start",
        "rank",
        "developer_id",
        "candidate_id",
        "module_id",
        "S",
        "T",
        "R",
        "score",
        "social_basis",
        "real_a_after",
        "hypothetical_a_potential",
        "still_fragile_after_assumption",
        "reason",
    ]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()

    for rec in bundle.recommendations:
        pot = sanitize_for_export(rec.potential_after)
        writer.writerow(
            {
                "run_id": bundle.metadata.run_id,
                "analysis_cutoff": bundle.metadata.analysis_cutoff.isoformat(),
                "r12_window_start": r12.get("start", ""),
                "f6_window_start": f6.get("start", ""),
                "rank": rec.rank,
                "developer_id": rec.developer_id,
                "candidate_id": rec.candidate_id,
                "module_id": rec.module_id,
                "S": sanitize_for_export(rec.S),
                "T": sanitize_for_export(rec.T),
                "R": sanitize_for_export(rec.R),
                "score": sanitize_for_export(rec.score),
                "social_basis": rec.social_basis,
                "real_a_after": pot.get("a_after", ""),
                "hypothetical_a_potential": pot.get("a_potential", ""),
                "still_fragile_after_assumption": pot.get("still_fragile", ""),
                "reason": sanitize_text(rec.reason, max_length=500),
            }
        )
    return buffer.getvalue()

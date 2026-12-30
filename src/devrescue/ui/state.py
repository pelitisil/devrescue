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
_UNSAFE_PATH_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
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
        "github_user_id",
        "source_location",
        "source_path",
        "social_quarantine",
        "unresolved_records",
        "quarantine",
        "identity_map",
        "comment_audit",
        "archive_only_sha",
        "commit_shas",
    }
)

# UI-04: Genel JSON indirmesinde quality sözlüğünden yalnızca izin verilen özet alanlar seçilir.
_PUBLIC_QUALITY_ALLOWLIST = frozenset(
    {
        "is_synthetic_fixture",
        "data_source",
        "identity_provenance",
        "windows",
        "reference_report_counts",
        "current_run_counts",
        "coverage_complete",
        "deletion_validation_complete",
        "status_counts",
        "reason_counts",
        "contribution_count",
        "unique_commit_count",
        "technical_edge_count",
        "unmatched_commit_count",
        "coverage_warnings",
        "label_horizon_status",
        "archive",
        "cutoff",
        "archive_comment_reconciliation",
        "technical",
    }
)


def sanitize_filename_token(value: object, *, default: str = "run") -> str:
    """Windows/macOS/Linux dosya ve klasör adları için güvenli token üret (':' vb. temizlenir)."""
    raw = "" if value is None else str(value).strip()
    cleaned = _UNSAFE_PATH_CHARS.sub("_", raw).strip("._-")
    return cleaned or default

_PUBLIC_PROVENANCE_ALLOWLIST = frozenset(
    {
        "identity_policy",
        "sha_reference_version",
        "sha_reference_manifest_hash",
        "observed_until",
        "assumed_observed_until",
        "coverage_status",
        "coverage_basis",
        "sha_observed_on",
    }
)


def compute_config_digest(values: Mapping[str, Any]) -> str:
    """Yapılandırma sözlüğünün içeriğinden deterministik SHA-256 özeti üret (UI-02)."""
    encoded = json.dumps(values, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_path_digest(path: Path | None) -> str:
    """Dosya veya dizin içeriğinden deterministik özet üret; yoksa 'missing' döner (UI-02)."""
    if path is None or not path.exists():
        return "missing"
    hasher = hashlib.sha256()
    if path.is_file():
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    if path.is_dir():
        for child in sorted(p for p in path.rglob("*") if p.is_file()):
            rel = child.relative_to(path).as_posix().encode("utf-8")
            hasher.update(rel)
            with child.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    hasher.update(chunk)
        return hasher.hexdigest()
    return "unsupported"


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
    selection_mode: str = "pagerank",
    sha_reference_hash: str = "",
) -> str:
    """Kişi, C, kaynak/config/referans/model içeriği veya şema değiştiğinde değişen anahtar."""
    payload = {
        "mode": mode,
        "selection_mode": selection_mode,
        "schema_version": schema_version,
        "feature_schema_version": feature_schema_version,
        "source_manifest_hash": source_manifest_hash,
        "config_hash": config_hash,
        "sha_reference_hash": sha_reference_hash,
        "analysis_cutoff": analysis_cutoff.isoformat(),
        "developer_id": developer_id,
        "model_id": model_id,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def extract_identity_provenance(quality: Mapping[str, Any]) -> dict[str, Any]:
    """Sözleşme konumundan (quality['identity_provenance']) provenans bilgilerini oku (UI-03)."""
    nested = quality.get("identity_provenance")
    source: Mapping[str, Any] = nested if isinstance(nested, Mapping) else quality
    result: dict[str, Any] = {}
    for key in _PUBLIC_PROVENANCE_ALLOWLIST:
        if key in source:
            result[key] = sanitize_for_export(source[key])
    return result


def build_public_quality_summary(quality: Mapping[str, Any]) -> dict[str, Any]:
    """UI-04: Genel JSON indirmesi için yalnızca izin verilen özet ve provenans alanlarını seç."""
    summary: dict[str, Any] = {}
    for key in sorted(_PUBLIC_QUALITY_ALLOWLIST):
        if key not in quality:
            continue
        if key == "identity_provenance":
            summary[key] = extract_identity_provenance(quality)
        else:
            summary[key] = sanitize_for_export(quality[key])
    if "identity_provenance" not in summary:
        prov = extract_identity_provenance(quality)
        if prov:
            summary["identity_provenance"] = prov
    return summary


def sanitize_text(value: object, *, max_length: int = 240) -> str:
    """Uzun metinleri güvenle kısalt ve ham e-posta desenlerini maskele."""
    text = "" if value is None else str(value)
    text = _EMAIL_PATTERN.sub("[redacted-email]", text)
    if len(text) > max_length:
        return text[: max_length - 1] + "…"
    return text


def sanitize_for_export(value: Any) -> Any:
    """NaN/Infinity ve yasaklı ham/iç denetim alanlarını tüm iç içe yapılardan temizle."""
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
    """AnalysisBundle çıktısını yalnızca izin verilen özetler ve provenansla JSON olarak aktar."""
    public_quality = build_public_quality_summary(bundle.quality)
    public_bundle = {
        "metadata": sanitize_for_export(bundle.metadata),
        "quality": public_quality,
        "historical_metrics": sanitize_for_export(bundle.historical_metrics),
        "removal": sanitize_for_export(bundle.removal),
        "recommendations": sanitize_for_export(bundle.recommendations),
        "model_card": sanitize_for_export(bundle.model_card),
        "evaluation": sanitize_for_export(bundle.evaluation),
    }
    payload = {
        "export_type": "devrescue_analysis_bundle",
        "provenance": {
            "run_id": bundle.metadata.run_id,
            "schema_version": bundle.metadata.schema_version,
            "analysis_cutoff": bundle.metadata.analysis_cutoff.isoformat(),
            "status": bundle.metadata.status,
            "windows": public_quality.get("windows", {}),
            "identity_provenance": public_quality.get("identity_provenance", {}),
            "real_vs_hypothetical_note": (
                "Ayrılma sonrası a_after gerçek R12 katkılarından, a_potential ise yeterli eğitim "
                "varsayımı altındaki varsayımsal etkiden türetilmiştir."
            ),
        },
        "bundle": public_bundle,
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
        "r12_window_end",
        "f6_window_start",
        "f6_window_end",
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
                "r12_window_end": r12.get("end", bundle.metadata.analysis_cutoff.isoformat()),
                "f6_window_start": f6.get("start", ""),
                "f6_window_end": f6.get("end", bundle.metadata.analysis_cutoff.isoformat()),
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

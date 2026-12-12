"""İçerik sahibi: Kişi 1 — Beyza Ayan. Başlangıç dosyası; analiz uygulanmadı."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from contracts.types import AsOfEventBundle, CleanEventBundle
from devrescue.data.identity import build_identity_snapshot, collect_direct_login_evidence
from devrescue.data.quality import summarize_archive_quality, summarize_cutoff_quality
from devrescue.data.social import _utc_time, clean_pr_comments

if TYPE_CHECKING:
    from devrescue.data.identity import IdentitySnapshot
    from devrescue.data.raw_io import RawInput
    from devrescue.data.social import SocialCleaningResult


@dataclass(frozen=True)
class SocialPreparation:
    snapshot: "IdentitySnapshot"
    social: "SocialCleaningResult"
    archive_quality: dict
    cutoff_quality: dict
    reconciliation: dict


def prepare_social_asof(
    raw: "RawInput", snapshot: "IdentitySnapshot", cutoff: datetime
) -> "SocialCleaningResult":
    """Run the social step only when input and output use the requested instant."""
    normalized = _utc_time(cutoff)
    snapshot_cutoff = _utc_time(snapshot.cutoff)
    if normalized is None or snapshot_cutoff is None:
        raise ValueError("The requested cutoff and identity snapshot must be timezone-aware.")
    if normalized != snapshot_cutoff:
        raise ValueError("The identity snapshot cutoff does not match the requested cutoff.")
    for resolution in snapshot.resolutions:
        for evidence in resolution.evidence:
            available_at = _utc_time(evidence.available_at)
            if available_at is None or available_at >= normalized:
                raise ValueError(
                    f"Identity evidence at {evidence.source_path} must have a valid "
                    "timezone-aware available_at strictly before the cutoff."
                )
    social = clean_pr_comments(raw, snapshot)
    if _utc_time(social.cutoff) != normalized:
        raise ValueError("The social result cutoff does not match the requested cutoff.")
    return social


def prepare_social_from_raw(raw: "RawInput", cutoff: datetime) -> SocialPreparation:
    """Build the independent social result and quality summaries from raw data."""
    evidence = collect_direct_login_evidence(raw)
    snapshot = build_identity_snapshot(evidence, cutoff)
    social = prepare_social_asof(raw, snapshot, cutoff)
    quality = summarize_cutoff_quality(snapshot, social, raw)
    return SocialPreparation(
        snapshot,
        social,
        summarize_archive_quality(raw, evidence),
        quality.cutoff_quality,
        quality.reconciliation,
    )


def get_events_asof(clean_events: CleanEventBundle, cutoff: datetime) -> AsOfEventBundle:
    """Build a cutoff-safe social and technical event bundle."""
    from devrescue.data.event_provider import build_events_at

    return build_events_at(clean_events, cutoff)

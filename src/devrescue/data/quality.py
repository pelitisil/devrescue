"""Local summaries for the archive and for one social identity cutoff."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from devrescue.data.identity import collect_undated_rejections
from devrescue.data.social import _utc_time

if TYPE_CHECKING:
    from devrescue.data.identity import IdentityEvidence, IdentitySnapshot
    from devrescue.data.raw_io import RawInput
    from devrescue.data.social import SocialCleaningResult


@dataclass(frozen=True)
class SocialQualitySummary:
    cutoff_quality: dict
    reconciliation: dict


def summarize_archive_quality(raw: "RawInput", evidence: Iterable["IdentityEvidence"]) -> dict:
    """Summarize the input independently of any analysis cutoff."""
    undated = collect_undated_rejections(evidence)
    return {
        "raw_status": raw.status,
        "observed_counts": dict(raw.observed_counts),
        "raw_rejections_by_reason": raw.rejection_counts,
        "undated_identity_rejections_by_reason": dict(Counter(row.reason for row in undated)),
    }


def summarize_cutoff_quality(
    snapshot: "IdentitySnapshot", social: "SocialCleaningResult", raw: "RawInput"
) -> SocialQualitySummary:
    """Separate dated decisions from whole-archive row reconciliation."""
    if snapshot.cutoff != social.cutoff:
        raise ValueError("Social result and identity snapshot must use the same cutoff.")

    cutoff = snapshot.cutoff
    times = {row.source_path: _utc_time(row.created_at) for row in raw.comments}
    observed = raw.observed_counts["pr_comments"]
    output_paths = [row.source_path for row in (*social.comments, *social.exclusions)]
    unique_output_paths = set(output_paths)
    if (
        len(times) != len(raw.comments)
        or len(output_paths) != len(unique_output_paths)
        or len(output_paths) != observed
        or not times.keys() <= unique_output_paths
        or social.raw_comment_count != observed
    ):
        raise ValueError("Social comment source rows do not reconcile.")

    before = {path for path, time in times.items() if time is not None and time < cutoff}
    after = {path for path, time in times.items() if time is not None and time >= cutoff}
    reader_rejections = {row.source_path for row in raw.quarantine}
    clean_paths = set()
    for row in social.comments:
        clean_time = _utc_time(row.created_at)
        if clean_time is None or clean_time >= cutoff or times.get(row.source_path) != clean_time:
            raise ValueError(
                f"Clean comment time at {row.source_path} must match its source "
                "and be strictly before the cutoff."
            )
        clean_paths.add(row.source_path)
    dated_exclusions = Counter()
    unplaced_exclusions = Counter()
    actual_after = set()
    dated_paths = set(clean_paths)
    for row in social.exclusions:
        if row.reason == "at_or_after_cutoff" and row.source_path in after:
            actual_after.add(row.source_path)
        elif row.reason == "raw_quarantine" and (
            row.source_path not in times and row.source_path in reader_rejections
        ):
            unplaced_exclusions[row.reason] += 1
        elif row.source_path in before and row.reason not in {
            "raw_quarantine", "at_or_after_cutoff"
        }:
            dated_paths.add(row.source_path)
            dated_exclusions[row.reason] += 1
        elif row.reason == "invalid_comment" and (
            row.source_path in times and times[row.source_path] is None
        ):
            unplaced_exclusions[row.reason] += 1
        else:
            raise ValueError("Social exclusion does not match its source row.")

    if dated_paths != before or actual_after != after:
        raise ValueError("Social comment cutoff counts do not reconcile.")
    unplaced = sum(unplaced_exclusions.values())
    if observed != len(before) + len(after) + unplaced:
        raise ValueError("Social comment archive counts do not reconcile.")

    cutoff_quality = {
        "cutoff": cutoff,
        "identity": {
            "linked_keys": sum(not row.quarantined for row in snapshot.resolutions),
            "conflicted_keys": sum(row.quarantined for row in snapshot.resolutions),
            "rejections_by_reason": dict(Counter(row.reason for row in snapshot.rejected)),
        },
        "social": {
            "clean_comments": social.clean_comment_count,
            "exclusions_by_reason": dict(sorted(dated_exclusions.items())),
        },
    }
    reconciliation = {
        "raw_comment_rows": observed,
        "dated_before_cutoff_rows": len(before),
        "at_or_after_cutoff_rows": len(after),
        "unplaced_comment_rows": unplaced,
        "unplaced_exclusion_counts": dict(sorted(unplaced_exclusions.items())),
    }
    return SocialQualitySummary(cutoff_quality, reconciliation)

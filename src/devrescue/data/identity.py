"""Kişi 1 için yerel kimlik kanıtları ve zamansal snapshot."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from devrescue.data.raw_io import is_source_login

if TYPE_CHECKING:
    from collections.abc import Iterable

    from devrescue.data.raw_io import CommitAuthor, PullRequestCommitLink, RawInput


@dataclass(frozen=True)
class IdentityEvidence:
    raw_author_key: str
    developer_id: str
    evidence_type: str
    evidence_id: str | None
    available_at: datetime | None
    source_path: str
    source_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvidenceRejection:
    evidence_id: str | None
    source_path: str
    reason: str


@dataclass(frozen=True)
class IdentityResolution:
    raw_author_key: str
    developer_id: str | None
    evidence: tuple[IdentityEvidence, ...]

    @property
    def quarantined(self) -> bool:
        return self.developer_id is None


@dataclass(frozen=True)
class IdentitySnapshot:
    cutoff: datetime
    resolutions: tuple[IdentityResolution, ...]
    rejected: tuple[EvidenceRejection, ...]


@dataclass(frozen=True)
class CommitIdentityCandidate:
    """Tanısal PR üyeliği. Bir zamanlı hesap kanıtına dönüşmez."""

    commit_sha: str
    pr_id: str
    pr_owner_key: str
    single_raw_author_pr: bool
    source_path: str


def _canonical_raw_key(key: str) -> str:
    if key.startswith("login:"):
        return key.lower()
    return key


def _direct_login(
    raw_key: str, evidence_id: str, available_at: datetime, source_path: str
) -> IdentityEvidence:
    login = _canonical_raw_key(raw_key).removeprefix("login:")
    return IdentityEvidence(
        raw_key, f"dev:{login}", "direct_login", evidence_id, available_at, source_path
    )


def collect_direct_login_evidence(raw: RawInput) -> tuple[IdentityEvidence, ...]:
    """Use each social source event's own observed time and provenance."""
    owners = (
        _direct_login(p.raw_author_key, f"pr:{p.pr_id}:owner", p.created_at, p.source_path)
        for p in raw.pr_owners
    )
    commenters = (
        _direct_login(
            c.raw_author_key, f"issue_comment:{c.source_comment_id}:author",
            c.created_at, c.source_path,
        )
        for c in raw.commenters
    )
    return (*owners, *commenters)


def _as_utc(value: datetime | None) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    try:
        if value.utcoffset() is not None:
            return value.astimezone(UTC)
    except (ValueError, OverflowError):
        pass
    return None


def _ordered_rejections(rejected: set[EvidenceRejection]) -> tuple[EvidenceRejection, ...]:
    return tuple(sorted(rejected, key=lambda x: (
        x.source_path, x.reason, x.evidence_id is not None, x.evidence_id or "",
    )))


def collect_undated_rejections(
    evidence: Iterable[IdentityEvidence],
) -> tuple[EvidenceRejection, ...]:
    """Report input quality independently of the snapshot cutoff."""
    rejected = set()
    for item in evidence:
        if _as_utc(item.available_at) is None:
            reason = "missing_available_at" if item.available_at is None else "invalid_available_at"
            evidence_id = item.evidence_id if isinstance(item.evidence_id, str) else None
            rejected.add(EvidenceRejection(evidence_id, item.source_path, reason))
    return _ordered_rejections(rejected)


def _evidence_signature(item: IdentityEvidence) -> tuple:
    return (
        _canonical_raw_key(item.raw_author_key),
        item.developer_id,
        item.evidence_type,
        item.available_at,
    )


def build_identity_snapshot(
    evidence: Iterable[IdentityEvidence], cutoff: datetime
) -> IdentitySnapshot:
    """Resolve only eligible evidence, grouping conflicts after the time filter."""
    utc_cutoff = _as_utc(cutoff)
    if utc_cutoff is None:
        raise ValueError("Identity snapshot cutoff must be a timezone-aware datetime.")

    by_id: dict[str, list[IdentityEvidence]] = defaultdict(list)
    rejected: set[EvidenceRejection] = set()
    for item in evidence:
        available_at = _as_utc(item.available_at)
        if available_at is None or available_at >= utc_cutoff:
            continue
        if not isinstance(item.evidence_id, str) or not item.evidence_id.strip():
            rejected.add(EvidenceRejection(None, item.source_path, "missing_evidence_id"))
            continue
        by_id[item.evidence_id].append(replace(item, available_at=available_at))

    groups: dict[str, list[IdentityEvidence]] = defaultdict(list)
    for evidence_id, items in by_id.items():
        paths = tuple(sorted({
            path for item in items for path in (item.source_path, *item.source_paths)
        }))
        if len({_evidence_signature(item) for item in items}) != 1:
            rejected.update(
                EvidenceRejection(evidence_id, path, "conflicting_evidence_id") for path in paths
            )
            continue

        representative = min(items, key=lambda item: (item.source_path, item.raw_author_key))
        key = _canonical_raw_key(representative.raw_author_key)
        if key.startswith("login:") and not is_source_login(key.removeprefix("login:")):
            rejected.update(
                EvidenceRejection(evidence_id, path, "invalid_login") for path in paths
            )
            continue
        groups[key].append(replace(
            representative, source_path=paths[0], source_paths=paths if len(paths) > 1 else ()
        ))

    resolutions = []
    for key, items in sorted(groups.items()):
        support = tuple(sorted(items, key=lambda x: (
            x.available_at, x.evidence_id, x.evidence_type, x.developer_id,
            x.source_path, x.raw_author_key,
        )))
        developers = {item.developer_id for item in support}
        developer_id = support[0].developer_id if len(developers) == 1 else None
        resolutions.append(IdentityResolution(key, developer_id, support))

    return IdentitySnapshot(utc_cutoff, tuple(resolutions), _ordered_rejections(rejected))


def collect_commit_identity_candidates(
    authors: Iterable[CommitAuthor], links: Iterable[PullRequestCommitLink]
) -> tuple[CommitIdentityCandidate, ...]:
    """Profile matching SHA/author pairs separately from snapshot evidence."""
    root_authors = defaultdict(set)
    for row in authors:
        root_authors[row.commit_sha].add((row.author_name, row.author_email))

    candidates = []
    for link in links:
        author = (link.author_name, link.author_email)
        if root_authors.get(link.commit_sha) != {author}:
            continue
        candidates.append(CommitIdentityCandidate(
            link.commit_sha, link.pr_id, link.pr_owner_key,
            link.pr_commit_list_status == "single_author", link.source_path,
        ))
    return tuple(sorted(candidates, key=lambda x: (
        x.commit_sha, x.pr_id, x.pr_owner_key, x.source_path
    )))

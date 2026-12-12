"""Kişi 1: zamanlı kimliklerle PR yorum temizliği."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from devrescue.data.raw_io import is_source_login

if TYPE_CHECKING:
    from collections.abc import Mapping

    from devrescue.data.identity import IdentitySnapshot
    from devrescue.data.raw_io import RawComment, RawInput, RejectedRecord

# Kaynak proje raporu §2, Ortak PRD 1.3 §4 ve Kişi 1 PRD 1.3 §3.
# Arşivde doğrulanmış tam loginler kullanılır.
_VERIFIED_BOTS = frozenset({"cloudbees-pull-request-builder"})
_GHOST = "ghost"
_PR_COMMENT_KIND = "issue_comment"
_COMMENT_PATH = re.compile(r"\$\.prs\[\d+\]\.comments\[\d+\]")
_SOCIAL_STRUCTURE_PATH = re.compile(r"\$\.prs\[\d+\](?:\.comments|\.created_at)?")

Reason = Literal[
    "at_or_after_cutoff",
    "unsupported_comment_kind",
    "invalid_comment",
    "raw_quarantine",
    "duplicate",
    "conflicting_duplicate",
    "unresolved_commenter",
    "unresolved_author",
    "bot",
    "ghost",
    "self_comment",
]
_QUARANTINE_REASONS = frozenset(
    {
        "invalid_comment",
        "raw_quarantine",
        "conflicting_duplicate",
        "unresolved_commenter",
        "unresolved_author",
    }
)


@dataclass(frozen=True)
class CleanComment:
    event_id: str
    pr_id: str
    commenter_id: str
    author_id: str
    created_at: datetime
    comment_kind: str
    source_comment_id: int
    source_path: str


@dataclass(frozen=True)
class CommentExclusion:
    source_path: str
    source_comment_id: int | None
    reason: Reason
    source_reason: str | None = None


@dataclass(frozen=True)
class SocialCleaningResult:
    cutoff: datetime
    raw_comment_count: int
    comments: tuple[CleanComment, ...]
    exclusions: tuple[CommentExclusion, ...]
    source_issues: tuple[RejectedRecord, ...]

    @property
    def reason_counts(self) -> dict[Reason, int]:
        return dict(Counter(row.reason for row in self.exclusions))

    @property
    def quarantine(self) -> tuple[CommentExclusion, ...]:
        return tuple(row for row in self.exclusions if row.reason in _QUARANTINE_REASONS)

    @property
    def clean_comment_count(self) -> int:
        return len(self.comments)


def _utc_time(value: datetime) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    try:
        if value.utcoffset() is not None:
            return value.astimezone(UTC)
    except (ValueError, OverflowError):
        pass
    return None


def _login_key(value: str) -> str | None:
    if isinstance(value, str) and value.startswith("login:"):
        if is_source_login(value.removeprefix("login:")):
            return value.lower()
    return None


def _initial_exclusion(
    row: RawComment, created_at: datetime | None, cutoff: datetime
) -> Reason | None:
    if created_at is None:
        return "invalid_comment"
    if created_at >= cutoff:
        return "at_or_after_cutoff"
    if row.comment_kind != _PR_COMMENT_KIND:
        return "unsupported_comment_kind"
    if (
        type(row.source_comment_id) is not int
        or row.source_comment_id <= 0
        or row.event_id != f"{_PR_COMMENT_KIND}:{row.source_comment_id}"
        or not isinstance(row.pr_id, str)
        or not row.pr_id.strip()
    ):
        return "invalid_comment"
    return None


def _signature(row: RawComment, endpoints: tuple[str | None, str | None] | None = None) -> tuple:
    commenter = _login_key(row.raw_commenter_key) or row.raw_commenter_key
    author = _login_key(row.raw_author_key) or row.raw_author_key
    if endpoints is not None and all(endpoints):
        commenter, author = endpoints
    return row.pr_id, commenter, author, row.created_at


def _endpoint_exclusion(
    commenter: str | None, author: str | None, bots: frozenset[str] = _VERIFIED_BOTS
) -> Reason | None:
    if commenter is None:
        return "unresolved_commenter"
    if author is None:
        return "unresolved_author"
    logins = {commenter.removeprefix("dev:"), author.removeprefix("dev:")}
    if logins & bots:
        return "bot"
    if _GHOST in logins:
        return "ghost"
    if commenter == author:
        return "self_comment"
    return None


def clean_pr_comments(
    raw: RawInput,
    snapshot: IdentitySnapshot,
    *,
    endpoint_overrides: Mapping[str, tuple[str | None, str | None]] | None = None,
    bots: frozenset[str] = _VERIFIED_BOTS,
) -> SocialCleaningResult:
    """Return comments and mutually exclusive row-level reasons at snapshot.cutoff."""
    cutoff = snapshot.cutoff
    identities = {
        row.raw_author_key: row.developer_id for row in snapshot.resolutions if not row.quarantined
    }
    exclusions = [
        CommentExclusion(row.source_path, row.source_comment_id, "raw_quarantine", row.reason)
        for row in raw.quarantine
        if _COMMENT_PATH.fullmatch(row.source_path)
    ]
    by_event: dict[tuple[str, int], list[RawComment]] = defaultdict(list)
    comments = []
    overrides = endpoint_overrides or {}

    for row in raw.comments:
        created_at = _utc_time(row.created_at)
        reason = _initial_exclusion(row, created_at, cutoff)
        if reason is not None:
            exclusions.append(CommentExclusion(row.source_path, row.source_comment_id, reason))
            continue
        by_event[(row.comment_kind, row.source_comment_id)].append(
            replace(row, created_at=created_at)
        )

    for _, rows in sorted(by_event.items()):
        signature = _signature(rows[0], overrides.get(rows[0].source_path))
        if any(_signature(row, overrides.get(row.source_path)) != signature for row in rows[1:]):
            exclusions.extend(
                CommentExclusion(row.source_path, row.source_comment_id, "conflicting_duplicate")
                for row in rows
            )
            continue

        ordered = sorted(rows, key=lambda row: row.source_path)
        row = ordered[0]
        exclusions.extend(
            CommentExclusion(duplicate.source_path, duplicate.source_comment_id, "duplicate")
            for duplicate in ordered[1:]
        )
        endpoints = overrides.get(row.source_path)
        if endpoints is None:
            endpoints = (
                identities.get(_login_key(row.raw_commenter_key)),
                identities.get(_login_key(row.raw_author_key)),
            )
        commenter, author = endpoints
        reason = _endpoint_exclusion(commenter, author, bots)
        if reason is not None:
            exclusions.append(CommentExclusion(row.source_path, row.source_comment_id, reason))
            continue
        comments.append(
            CleanComment(
                row.event_id,
                row.pr_id,
                commenter,
                author,
                row.created_at,
                row.comment_kind,
                row.source_comment_id,
                row.source_path,
            )
        )

    return SocialCleaningResult(
        cutoff,
        raw.observed_counts["pr_comments"],
        tuple(comments),
        tuple(
            sorted(
                exclusions,
                key=lambda row: (
                    row.source_path,
                    row.reason,
                    row.source_comment_id or 0,
                    row.source_reason or "",
                ),
            )
        ),
        tuple(
            sorted(
                (
                    row
                    for row in raw.quarantine
                    if _SOCIAL_STRUCTURE_PATH.fullmatch(row.source_path)
                ),
                key=lambda row: (row.source_path, row.reason),
            )
        ),
    )

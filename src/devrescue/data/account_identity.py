"""Offline account diagnostics for archived social profiles."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from devrescue.data.raw_io import SourceAccountId, is_source_login

if TYPE_CHECKING:
    from pathlib import Path

    from devrescue.data.raw_io import RawInput


@dataclass(frozen=True)
class AccountObservation:
    github_account_id: int | None
    original_login: str | None
    normalized_login: str | None
    source_kind: Literal["pr_owner", "commenter"]
    source_path: str
    event_at: datetime | None
    id_status: Literal["valid", "missing", "null", "invalid"]


@dataclass(frozen=True)
class AccountGroup:
    github_account_id: int
    normalized_logins: tuple[str, ...]
    observations: tuple[AccountObservation, ...]


@dataclass(frozen=True)
class AccountLoginConflict:
    normalized_login: str
    github_account_ids: tuple[int, ...]
    observations: tuple[AccountObservation, ...]


@dataclass(frozen=True)
class SocialAccountProfile:
    source: Path
    cutoff: datetime | None
    observations: tuple[AccountObservation, ...]
    accounts: tuple[AccountGroup, ...]
    conflicts: tuple[AccountLoginConflict, ...]


def _utc(value: object) -> datetime | None:
    if isinstance(value, datetime):
        try:
            if value.utcoffset() is not None:
                return value.astimezone(UTC)
        except (ValueError, OverflowError):
            pass
    return None


def _observation(
    raw_key: str,
    account_id: SourceAccountId | None,
    source_kind: Literal["pr_owner", "commenter"],
    expected_source_path: str,
    event_at: datetime,
) -> AccountObservation:
    original = raw_key.removeprefix("login:") if isinstance(raw_key, str) else None
    normalized = (
        original.lower()
        if original is not None and raw_key.startswith("login:") and is_source_login(original)
        else None
    )
    value = None
    status = "invalid"
    source_path = expected_source_path
    if account_id is None:
        status = "missing"
    elif isinstance(account_id, SourceAccountId):
        if isinstance(account_id.source_path, str):
            source_path = account_id.source_path
            if source_path == expected_source_path:
                if (
                    account_id.status == "valid"
                    and type(account_id.value) is int
                    and account_id.value > 0
                ):
                    value, status = account_id.value, "valid"
                elif account_id.value is None and account_id.status in ("missing", "null"):
                    status = account_id.status
    return AccountObservation(
        value, original, normalized, source_kind, source_path, _utc(event_at), status
    )


def build_social_account_profile(
    raw: RawInput, *, cutoff: datetime | None = None
) -> SocialAccountProfile:
    """Group archived profiles by ID, without selecting a login or creating identity evidence.

    A cutoff filters social event time strictly before the given instant. This does
    not establish the historical availability of any archived profile field.
    Identical normalized observations count once; distinct provenance is retained.
    """
    boundary = _utc(cutoff)
    if cutoff is not None and boundary is None:
        raise ValueError("Account profile cutoff must be a valid timezone-aware datetime.")
    owners = (
        _observation(
            row.raw_author_key,
            row.github_account_id,
            "pr_owner",
            f"{row.source_path}.id",
            row.created_at,
        )
        for row in raw.pr_owners
    )
    commenters = (
        _observation(
            row.raw_author_key,
            row.github_account_id,
            "commenter",
            f"{row.source_path}.author.id",
            row.created_at,
        )
        for row in raw.commenters
    )
    observations = tuple(
        sorted(
            {
                row
                for row in (*owners, *commenters)
                if boundary is None or (row.event_at is not None and row.event_at < boundary)
            },
            key=lambda row: (
                row.source_kind,
                row.source_path,
                row.event_at.isoformat() if row.event_at else "",
                row.github_account_id or 0,
                row.original_login is not None,
                row.original_login or "",
                row.normalized_login is not None,
                row.normalized_login or "",
                row.id_status,
            ),
        )
    )
    by_account: dict[int, list[AccountObservation]] = defaultdict(list)
    by_login: dict[str, list[AccountObservation]] = defaultdict(list)
    for row in observations:
        if row.github_account_id is not None:
            by_account[row.github_account_id].append(row)
            if row.normalized_login is not None:
                by_login[row.normalized_login].append(row)

    accounts = tuple(
        AccountGroup(
            account_id,
            tuple(
                sorted({row.normalized_login for row in rows if row.normalized_login is not None})
            ),
            tuple(rows),
        )
        for account_id, rows in sorted(by_account.items())
    )
    conflicts = []
    for login, rows in sorted(by_login.items()):
        ids = tuple(
            sorted({row.github_account_id for row in rows if row.github_account_id is not None})
        )
        if len(ids) > 1:
            conflicts.append(AccountLoginConflict(login, ids, tuple(rows)))
    return SocialAccountProfile(raw.source, boundary, observations, accounts, tuple(conflicts))

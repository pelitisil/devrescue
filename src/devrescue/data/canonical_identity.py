"""Build a frozen naming dictionary for retrospective SHA standardization."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from devrescue.data.account_identity import build_social_account_profile
from devrescue.data.raw_io import is_source_login

if TYPE_CHECKING:
    from collections.abc import Mapping

    from devrescue.data.account_identity import AccountObservation
    from devrescue.data.raw_io import RawInput
    from devrescue.data.sha_reference import ShaAccountRecord, ShaReference

REFERENCE_CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)
IDENTITY_POLICY = "retrospective_sha_standardization"
_SOCIAL_ID_PATHS = {
    "pr_owner": re.compile(r"\$\.prs\[[0-9]+\]\.created_by\.id"),
    "commenter": re.compile(r"\$\.prs\[[0-9]+\]\.comments\[[0-9]+\]\.author\.id"),
}


@dataclass(frozen=True)
class CanonicalIdentityConflict:
    reason_code: str
    github_user_ids: tuple[int, ...]
    logins: tuple[str, ...]
    social_observations: tuple[AccountObservation, ...] = ()
    sha_records: tuple[ShaAccountRecord, ...] = ()


@dataclass(frozen=True)
class CanonicalAccount:
    github_user_id: int
    developer_id: str | None
    canonical_login: str | None
    social_logins: tuple[str, ...]
    sha_login: str | None
    selection_reason: str
    identity_status: Literal["matched_retrospective", "unmatched", "conflict"]
    social_observations: tuple[AccountObservation, ...]
    sha_records: tuple[ShaAccountRecord, ...]
    conflicts: tuple[CanonicalIdentityConflict, ...] = ()


@dataclass(frozen=True)
class CanonicalIdentityDictionary:
    accounts: Mapping[int, CanonicalAccount]
    social_diagnostics: tuple[AccountObservation, ...]
    identity_policy: str
    reference_cutoff: datetime
    sha_reference_version: str
    sha_reference_manifest_hash: str
    sha_observed_on: str


def _valid_social_path(row: AccountObservation) -> bool:
    return _SOCIAL_ID_PATHS[row.source_kind].fullmatch(row.source_path) is not None


def validate_sha_account(record: ShaAccountRecord) -> None:
    """Validate account fields on records passed directly by in-memory callers."""
    account, login = record.github_user_id, record.github_login
    if record.status == "matched":
        if type(account) is not int or account <= 0:
            raise ValueError("Matched SHA requires a positive integer GitHub account ID.")
        if not is_source_login(login):
            raise ValueError("Matched SHA requires a valid GitHub login.")
    elif record.status != "unmatched" or account is not None or login is not None:
        raise ValueError("Inconsistent SHA account status or unmatched account fields.")


def _conflicts(
    social: tuple[AccountObservation, ...], sha: tuple[ShaAccountRecord, ...]
) -> dict[int, list[CanonicalIdentityConflict]]:
    by_path: dict[str, list[AccountObservation]] = defaultdict(list)
    social_by_login: dict[str, list[AccountObservation]] = defaultdict(list)
    sha_by_login: dict[str, list[ShaAccountRecord]] = defaultdict(list)
    for row in social:
        by_path[row.source_path].append(row)
        if row.normalized_login is not None:
            social_by_login[row.normalized_login].append(row)
    for record in sha:
        sha_by_login[record.github_login.lower()].append(record)

    conflicts: dict[int, list[CanonicalIdentityConflict]] = defaultdict(list)
    for _, rows in sorted(by_path.items()):
        claims = {
            (row.github_account_id, row.normalized_login or row.original_login) for row in rows
        }
        if len(claims) > 1:
            ids = tuple(sorted({row.github_account_id for row in rows}))
            logins = tuple(sorted({row.normalized_login for row in rows if row.normalized_login}))
            conflict = CanonicalIdentityConflict(
                "conflicting_source_path", ids, logins, tuple(rows)
            )
            for account_id in ids:
                conflicts[account_id].append(conflict)

    for login in sorted(social_by_login.keys() | sha_by_login.keys()):
        social_rows = tuple(social_by_login[login])
        sha_rows = tuple(sha_by_login[login])
        ids = tuple(
            sorted(
                {row.github_account_id for row in social_rows}
                | {record.github_user_id for record in sha_rows}
            )
        )
        if len(ids) > 1:
            conflict = CanonicalIdentityConflict(
                "login_linked_to_multiple_accounts", ids, (login,), social_rows, sha_rows
            )
            for account_id in ids:
                conflicts[account_id].append(conflict)
    return conflicts


def build_canonical_identity_dictionary(
    raw: RawInput, reference: ShaReference
) -> CanonicalIdentityDictionary:
    """Use a validated SHA reference and fixed H(C) to choose names, never activity.

    Reuse the result across ML cuts. A name does not make an account eligible for
    a historical snapshot, and archived ID fields have no inferred availability.
    Undated social rows are outside H(C) and are kept as diagnostics only.
    """
    profile = build_social_account_profile(raw, cutoff=REFERENCE_CUTOFF)
    social_by_id = {account.github_account_id: account for account in profile.accounts}
    for record in reference.records:
        validate_sha_account(record)
    matched = tuple(
        sorted(
            (record for record in reference.records if record.status == "matched"),
            key=lambda record: record.commit_sha,
        )
    )
    sha_by_id: dict[int, list[ShaAccountRecord]] = defaultdict(list)
    for record in matched:
        sha_by_id[record.github_user_id].append(record)

    eligible = tuple(
        row
        for row in profile.observations
        if row.github_account_id is not None and _valid_social_path(row)
    )
    conflicts = _conflicts(eligible, matched)
    accounts = {}
    for account_id in sorted(social_by_id.keys() | sha_by_id.keys()):
        social = social_by_id.get(account_id)
        observations = social.observations if social else ()
        candidates = tuple(
            row
            for row in observations
            if row.normalized_login is not None and _valid_social_path(row)
        )
        sha_records = tuple(sha_by_id.get(account_id, ()))
        sha_login = sha_records[0].github_login if sha_records else None
        account_conflicts = tuple(conflicts.get(account_id, ()))
        login = None
        if account_conflicts:
            status, reason = "conflict", account_conflicts[0].reason_code
        elif candidates:
            latest = max(row.event_at for row in candidates)
            login = min(row.normalized_login for row in candidates if row.event_at == latest)
            status, reason = "matched_retrospective", "latest_social_login"
        elif social is not None:
            status, reason = "unmatched", "no_eligible_social_login"
        else:
            login = sha_login.lower()
            status, reason = "matched_retrospective", "sha_only_login"
        accounts[account_id] = CanonicalAccount(
            account_id,
            f"dev:{login}" if login else None,
            login,
            social.normalized_logins if social else (),
            sha_login,
            reason,
            status,
            observations,
            sha_records,
            account_conflicts,
        )

    diagnostics = tuple(
        row
        for row in profile.observations
        if row.github_account_id is None
        or row.normalized_login is None
        or not _valid_social_path(row)
    )
    archive = build_social_account_profile(raw)
    diagnostics += tuple(row for row in archive.observations if row.event_at is None)
    return CanonicalIdentityDictionary(
        MappingProxyType(accounts),
        diagnostics,
        IDENTITY_POLICY,
        REFERENCE_CUTOFF,
        reference.version,
        reference.manifest_sha256,
        reference.observed_on,
    )

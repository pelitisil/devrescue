"""SNet RxJava ham olay çıkarımı. Kişi 1, V1."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from contracts.types import CleanEventBundle, ErrorCode
from devrescue.config import ProjectConfig


@dataclass(frozen=True)
class RawComment:
    event_id: str
    pr_id: str
    raw_commenter_key: str
    raw_author_key: str
    created_at: datetime
    comment_kind: str
    source_comment_id: int
    source_path: str


@dataclass(frozen=True)
class SourceAccountId:
    """Archived profile field and its JSON path, with no historical availability claim."""

    value: int | None
    source_path: str
    status: Literal["valid", "missing", "null", "invalid"]


@dataclass(frozen=True)
class PullRequestOwner:
    pr_id: str
    raw_author_key: str
    created_at: datetime
    source_path: str
    github_account_id: SourceAccountId | None = None


@dataclass(frozen=True)
class CommenterObservation:
    source_comment_id: int
    raw_author_key: str
    created_at: datetime
    source_path: str
    github_account_id: SourceAccountId | None = None


@dataclass(frozen=True)
class CommitFileInput:
    """Kişi 2 ile karara bağlanacak dosya alanlarından önceki kaynak kaydı."""

    commit_sha: str
    committed_at: datetime
    author_name: str
    author_email: str
    source_file: str
    addition_count: int
    deletion_count: int
    source_path: str


@dataclass(frozen=True)
class PullRequestCommitLink:
    """Arşivdeki üyelik ilişkisi ve iç içe kaydın kökeni."""

    pr_id: str
    pr_owner_key: str
    commit_sha: str
    author_name: str
    author_email: str
    source_path: str
    pr_commit_list_status: str = "incomplete"


@dataclass(frozen=True)
class CommitAuthor:
    commit_sha: str
    author_name: str
    author_email: str
    source_path: str


@dataclass(frozen=True)
class RejectedRecord:
    source_path: str
    reason: str
    source_comment_id: int | None = None


@dataclass(frozen=True)
class RawInput:
    source: Path
    comments: tuple[RawComment, ...]
    commit_file_inputs: tuple[CommitFileInput, ...]
    pr_commit_links: tuple[PullRequestCommitLink, ...]
    observed_counts: dict[str, int]
    quarantine: tuple[RejectedRecord, ...]
    pr_owners: tuple[PullRequestOwner, ...] = ()
    commit_authors: tuple[CommitAuthor, ...] = ()
    commenters: tuple[CommenterObservation, ...] = ()
    pr_commit_list_statuses: tuple[tuple[str, str], ...] = ()
    technical_input_supported: bool = True

    @property
    def status(self) -> str:
        return "partial" if self.quarantine else "ok"

    @property
    def rejection_counts(self) -> dict[str, int]:
        return dict(Counter(record.reason for record in self.quarantine))

    @property
    def comment_counts(self) -> dict[str, int]:
        observed = self.observed_counts["pr_comments"]
        extracted = len(self.comments)
        # Every observed comment omitted by the raw reader has one quarantine entry.
        quarantined = observed - extracted
        return {
            "observed": observed,
            "extracted": extracted,
            "excluded": quarantined,
            "quarantined": quarantined,
        }


class RawInputError(ValueError):
    """Ana dosya okunamadığında veya ana yapı geçersiz olduğunda oluşur."""

    status = "error"

    def __init__(self, error_code: ErrorCode, detail: str):
        self.error_code = error_code
        super().__init__(detail)


class InvalidRecord(ValueError):
    pass


_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _string(record: dict, field: str) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise InvalidRecord(f"invalid_{field}")
    return value


def _integer(record: dict, field: str, *, minimum: int = 0) -> int:
    value = record.get(field)
    if type(value) is not int or value < minimum:
        raise InvalidRecord(f"invalid_{field}")
    return value


def _utc(record: dict, field: str) -> datetime:
    value = _string(record, field)
    if _TIMESTAMP.fullmatch(value):
        try:
            return datetime.fromisoformat(value).astimezone(UTC)
        except (ValueError, OverflowError):
            pass
    raise InvalidRecord(f"invalid_{field}")


def _object(value: object) -> dict:
    if not isinstance(value, dict):
        raise InvalidRecord("expected_object")
    return value


def _rejected_comment(value: object, source_path: str, reason: str) -> RejectedRecord:
    source_id = value.get("id") if isinstance(value, dict) else None
    return RejectedRecord(
        source_path,
        reason,
        source_comment_id=source_id if type(source_id) is int else None,
    )


def is_source_login(value: object) -> bool:
    """Recognize GitHub account names and archived GitHub App bot logins."""
    if not isinstance(value, str):
        return False
    account = value.removesuffix("[bot]")
    return (
        len(account) <= 39 and re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", account) is not None
    )


def _login(record: dict, field: str) -> str:
    profile = record.get(field)
    if isinstance(profile, dict):
        username = profile.get("username")
        if is_source_login(username):
            return f"login:{username}"
    raise InvalidRecord(f"invalid_{field}_username")


def _account_id(profile: dict, profile_path: str) -> SourceAccountId:
    source_path = f"{profile_path}.id"
    if "id" not in profile:
        return SourceAccountId(None, source_path, "missing")
    value = profile["id"]
    if value is None:
        return SourceAccountId(None, source_path, "null")
    if type(value) is int and value > 0:
        return SourceAccountId(value, source_path, "valid")
    return SourceAccountId(None, source_path, "invalid")


def _children(
    parent: dict,
    field: str,
    path: str,
    quarantine: list[RejectedRecord],
) -> list:
    children = parent.get(field)
    if isinstance(children, list):
        return children
    quarantine.append(RejectedRecord(path, f"invalid_{field}_collection"))
    return []


def _reject_constant(_value: str) -> None:
    raise ValueError("JSON contains a non-finite number")


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON contains duplicate object keys")
    return result


def _read_json(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as stream:
            data = json.load(
                stream, parse_constant=_reject_constant, object_pairs_hook=_unique_object
            )
    except FileNotFoundError as exc:
        raise RawInputError("MISSING_DATA", f"Source file missing: {path}") from exc
    except (OSError, ValueError, RecursionError) as exc:
        raise RawInputError("INVALID_INPUT", f"Cannot read source JSON: {path}") from exc

    if not isinstance(data, dict):
        raise RawInputError("SCHEMA_MISMATCH", "Expected a JSON object at the root")
    for key in ("prs", "commits", "issues"):
        if not isinstance(data.get(key), list):
            raise RawInputError("SCHEMA_MISMATCH", f"Expected a list at $.{key}")
    return data


def read_raw_input(path: Path) -> RawInput:
    """Extract V1 inputs with zero-based JSON paths and no time or social filters."""
    data = _read_json(path)
    comments = []
    commit_file_inputs = []
    pr_commit_links = []
    pr_owners = []
    commit_authors = []
    commenters = []
    pr_commit_list_statuses = []
    quarantine = []
    counts = {
        "pull_requests": len(data["prs"]),
        "commits": len(data["commits"]),
        "issues": len(data["issues"]),
        "pr_comments": 0,
        "pr_reviews": 0,
        "pr_commit_records": 0,
        "commit_file_rows": 0,
    }

    for pr_index, value in enumerate(data["prs"]):
        pr_path = f"$.prs[{pr_index}]"
        try:
            pr = _object(value)
        except InvalidRecord as exc:
            quarantine.append(RejectedRecord(pr_path, str(exc)))
            continue

        comment_values = _children(pr, "comments", f"{pr_path}.comments", quarantine)
        link_values = _children(pr, "commits", f"{pr_path}.commits", quarantine)
        reviews = _children(pr, "reviews", f"{pr_path}.reviews", quarantine)
        counts["pr_comments"] += len(comment_values)
        counts["pr_commit_records"] += len(link_values)
        counts["pr_reviews"] += len(reviews)

        parent_reason = None
        try:
            pr_id = str(_integer(pr, "id", minimum=1))
            owner_key = _login(pr, "created_by")
        except InvalidRecord as exc:
            pr_id = owner_key = None
            parent_reason = str(exc)
            if not comment_values:
                quarantine.append(RejectedRecord(pr_path, parent_reason))

        if pr_id is not None:
            try:
                owner_created_at = _utc(pr, "created_at")
            except InvalidRecord as exc:
                quarantine.append(RejectedRecord(f"{pr_path}.created_at", str(exc)))
            else:
                owner_path = f"{pr_path}.created_by"
                pr_owners.append(
                    PullRequestOwner(
                        pr_id,
                        owner_key,
                        owner_created_at,
                        owner_path,
                        github_account_id=_account_id(pr["created_by"], owner_path),
                    )
                )

        for index, value in enumerate(comment_values):
            source_path = f"{pr_path}.comments[{index}]"
            try:
                comment = _object(value)
                source_id = _integer(comment, "id", minimum=1)
                commenter_key = _login(comment, "author")
                created_at = _utc(comment, "created_at")
                commenters.append(
                    CommenterObservation(
                        source_id,
                        commenter_key,
                        created_at,
                        source_path,
                        github_account_id=_account_id(comment["author"], f"{source_path}.author"),
                    )
                )
                if parent_reason is not None:
                    raise InvalidRecord(parent_reason)
                comments.append(
                    RawComment(
                        event_id=f"issue_comment:{source_id}",
                        pr_id=pr_id,
                        raw_commenter_key=commenter_key,
                        raw_author_key=owner_key,
                        created_at=created_at,
                        comment_kind="issue_comment",
                        source_comment_id=source_id,
                        source_path=source_path,
                    )
                )
            except InvalidRecord as exc:
                quarantine.append(_rejected_comment(value, source_path, parent_reason or str(exc)))

        local_links = []
        authors = set()
        complete = isinstance(pr.get("commits"), list)
        for index, value in enumerate(link_values):
            source_path = f"{pr_path}.commits[{index}]"
            try:
                commit = _object(value)
                sha = _string(commit, "commit_hash")
                name = _string(commit, "author_name")
                email = _string(commit, "author_email")
                authors.add((name, email))
                if pr_id is not None:
                    local_links.append(
                        PullRequestCommitLink(pr_id, owner_key, sha, name, email, source_path)
                    )
            except InvalidRecord as exc:
                complete = False
                quarantine.append(RejectedRecord(source_path, str(exc)))

        if not complete:
            list_status = "incomplete"
        elif not authors:
            list_status = "empty"
        elif len(authors) == 1:
            list_status = "single_author"
        else:
            list_status = "multiple_authors"
        pr_commit_list_statuses.append((f"{pr_path}.commits", list_status))
        pr_commit_links.extend(
            replace(link, pr_commit_list_status=list_status) for link in local_links
        )

    has_empty_list = False
    for commit_index, value in enumerate(data["commits"]):
        commit_path = f"$.commits[{commit_index}]"
        try:
            commit = _object(value)
        except InvalidRecord as exc:
            quarantine.append(RejectedRecord(commit_path, str(exc)))
            continue

        changes = _children(commit, "changes", f"{commit_path}.changes", quarantine)
        counts["commit_file_rows"] += len(changes)
        try:
            commit_sha = _string(commit, "commit_hash")
            author_name = _string(commit, "author_name")
            author_email = _string(commit, "author_email")
            commit_authors.append(CommitAuthor(commit_sha, author_name, author_email, commit_path))
            committed_at = _utc(commit, "committer_date")
        except InvalidRecord as exc:
            quarantine.append(RejectedRecord(commit_path, str(exc)))
            continue

        # _children also returns [] for missing or malformed collections.
        if commit.get("changes") == []:
            has_empty_list = True
        for index, value in enumerate(changes):
            source_path = f"{commit_path}.changes[{index}]"
            try:
                change = _object(value)
                commit_file_inputs.append(
                    CommitFileInput(
                        commit_sha=commit_sha,
                        committed_at=committed_at,
                        author_name=author_name,
                        author_email=author_email,
                        source_file=_string(change, "file"),
                        addition_count=_integer(change, "addition_count"),
                        deletion_count=_integer(change, "deletion_count"),
                        source_path=source_path,
                    )
                )
            except InvalidRecord as exc:
                quarantine.append(RejectedRecord(source_path, str(exc)))

    return RawInput(
        source=path,
        comments=tuple(comments),
        commit_file_inputs=tuple(commit_file_inputs),
        pr_commit_links=tuple(pr_commit_links),
        observed_counts=counts,
        quarantine=tuple(quarantine),
        pr_owners=tuple(pr_owners),
        commit_authors=tuple(commit_authors),
        commenters=tuple(commenters),
        pr_commit_list_statuses=tuple(pr_commit_list_statuses),
        technical_input_supported=not data["commits"] or has_empty_list or bool(commit_file_inputs),
    )


def load_events(config: ProjectConfig) -> CleanEventBundle:
    """Load the verified archive and explicitly selected identity policy."""
    from devrescue.data.event_provider import load_verified_events

    return load_verified_events(config)

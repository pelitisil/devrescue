"""SNet RxJava ham olay çıkarımı. Kişi 1, V1."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from contracts.types import CleanEventBundle, ErrorCode
from devrescue.config import ProjectConfig
from devrescue.errors import ModuleNotReady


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


def _login(record: dict, field: str) -> str:
    profile = record.get(field)
    if isinstance(profile, dict):
        try:
            return f"login:{_string(profile, 'username')}"
        except InvalidRecord:
            pass
    raise InvalidRecord(f"invalid_{field}_username")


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

        try:
            pr_id = str(_integer(pr, "id", minimum=1))
            owner_key = _login(pr, "created_by")
        except InvalidRecord as exc:
            if not comment_values:
                quarantine.append(RejectedRecord(pr_path, str(exc)))
            for index, value in enumerate(comment_values):
                source_path = f"{pr_path}.comments[{index}]"
                quarantine.append(_rejected_comment(value, source_path, str(exc)))
            continue

        for index, value in enumerate(comment_values):
            source_path = f"{pr_path}.comments[{index}]"
            try:
                comment = _object(value)
                source_id = _integer(comment, "id", minimum=1)
                comments.append(RawComment(
                    event_id=f"issue_comment:{source_id}",
                    pr_id=pr_id,
                    raw_commenter_key=_login(comment, "author"),
                    raw_author_key=owner_key,
                    created_at=_utc(comment, "created_at"),
                    comment_kind="issue_comment",
                    source_comment_id=source_id,
                    source_path=source_path,
                ))
            except InvalidRecord as exc:
                quarantine.append(_rejected_comment(value, source_path, str(exc)))

        for index, value in enumerate(link_values):
            source_path = f"{pr_path}.commits[{index}]"
            try:
                commit = _object(value)
                pr_commit_links.append(PullRequestCommitLink(
                    pr_id=pr_id,
                    pr_owner_key=owner_key,
                    commit_sha=_string(commit, "commit_hash"),
                    author_name=_string(commit, "author_name"),
                    author_email=_string(commit, "author_email"),
                    source_path=source_path,
                ))
            except InvalidRecord as exc:
                quarantine.append(RejectedRecord(source_path, str(exc)))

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
            committed_at = _utc(commit, "committer_date")
            author_name = _string(commit, "author_name")
            author_email = _string(commit, "author_email")
        except InvalidRecord as exc:
            quarantine.append(RejectedRecord(commit_path, str(exc)))
            continue

        for index, value in enumerate(changes):
            source_path = f"{commit_path}.changes[{index}]"
            try:
                change = _object(value)
                commit_file_inputs.append(CommitFileInput(
                    commit_sha=commit_sha,
                    committed_at=committed_at,
                    author_name=author_name,
                    author_email=author_email,
                    source_file=_string(change, "file"),
                    addition_count=_integer(change, "addition_count"),
                    deletion_count=_integer(change, "deletion_count"),
                    source_path=source_path,
                ))
            except InvalidRecord as exc:
                quarantine.append(RejectedRecord(source_path, str(exc)))

    return RawInput(
        source=path,
        comments=tuple(comments),
        commit_file_inputs=tuple(commit_file_inputs),
        pr_commit_links=tuple(pr_commit_links),
        observed_counts=counts,
        quarantine=tuple(quarantine),
    )


def load_events(config: ProjectConfig) -> CleanEventBundle:
    """Shared data entry point, pending the remaining bundle components."""
    raise ModuleNotReady("load_events", "Kişi 1 — Beyza Ayan")

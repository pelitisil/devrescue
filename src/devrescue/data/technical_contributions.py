"""Deduplicate resolved contributions by commit and module."""

from collections.abc import Iterable
from datetime import datetime, timedelta

from contracts.types import Row


def deduplicate_contributions(rows: Iterable[Row]) -> tuple[Row, ...]:
    """Merge source flags without changing input records."""
    contributions: dict[tuple[str, str], Row] = {}
    commit_metadata: dict[str, tuple[str, datetime]] = {}

    for row in rows:
        for field in ("commit_sha", "developer_id", "module_id"):
            value = row.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid {field}.")

        if not row["developer_id"].startswith("dev:"):
            raise ValueError("Invalid developer_id prefix.")

        if not row["module_id"].startswith("module:"):
            raise ValueError("Invalid module_id prefix.")

        committed_at = row.get("committed_at")
        if (
            not isinstance(committed_at, datetime)
            or committed_at.utcoffset() != timedelta(0)
        ):
            raise ValueError("committed_at must be a UTC datetime.")

        for field in ("has_main", "has_test"):
            if not isinstance(row.get(field), bool):
                raise ValueError(f"{field} must be boolean.")

        if not row["has_main"] and not row["has_test"]:
            raise ValueError("Contribution must include main or test source.")

        sha = row["commit_sha"]
        metadata = (row["developer_id"], committed_at)

        if sha in commit_metadata and commit_metadata[sha] != metadata:
            raise ValueError(f"Conflicting author or timestamp for commit {sha}.")

        commit_metadata[sha] = metadata
        key = (sha, row["module_id"])

        if key not in contributions:
            contributions[key] = {
                "commit_sha": sha,
                "developer_id": row["developer_id"],
                "module_id": row["module_id"],
                "committed_at": committed_at,
                "has_main": row["has_main"],
                "has_test": row["has_test"],
            }
        else:
            existing = contributions[key]
            existing["has_main"] = existing["has_main"] or row["has_main"]
            existing["has_test"] = existing["has_test"] or row["has_test"]

    return tuple(contributions[key] for key in sorted(contributions))

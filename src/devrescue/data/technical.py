"""Kişi 2: modül eşleme, teknik katkı tekilleştirme ve kalite çıktısı."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict
from datetime import date, datetime, timedelta

from contracts.types import Metadata, Row, TechnicalEventBundle
from devrescue.data.technical_contributions import deduplicate_contributions
from devrescue.data.technical_modules import RenameEvidence, map_source_path
from devrescue.data.technical_paths import parse_source_path


def resolve_technical_events(
    raw_commit_files: tuple[Row, ...],
    identity_snapshot: tuple[Row, ...],
    cutoff: datetime,
    module_rules: Row,
) -> TechnicalEventBundle:
    """Consume supplied identities; do not infer identities or call data.asof.

    Times are already-parsed UTC datetimes. source_path is optional: absent
    provenance is explicitly identified as an input tuple position instead.
    deleted/removed rows use their event-time path without subsequent renames.
    """
    _utc(cutoff)
    if not isinstance(module_rules, dict):
        raise ValueError("module_rules must be a dictionary.")
    identities: dict[str, list[Row]] = defaultdict(list)
    policies = set()
    references = set()
    for identity in identity_snapshot:
        if not isinstance(identity, dict):
            raise ValueError("identity_snapshot must contain dictionaries.")
        policy = identity.get("identity_policy", "strict_historical")
        if policy == "strict_historical":
            _utc(identity.get("available_at"))
            if identity["available_at"] >= cutoff:
                continue
        elif policy == "retrospective_sha_standardization":
            references.add(_reference_signature(identity))
        else:
            raise ValueError("Unsupported technical identity policy.")
        if not _text(identity.get("raw_author_key")):
            raise ValueError("Identity evidence requires raw_author_key.")
        identities[identity["raw_author_key"]].append(identity)
        policies.add(policy)
    if len(policies) > 1 or len(references) > 1:
        raise ValueError("A technical snapshot must use one identity policy and reference.")
    policy = next(iter(policies), "strict_historical")
    version, manifest_hash, observed_on = next(iter(references), (None, None, None))
    identity_provenance = {
        "identity_policy": policy,
        "sha_reference_version": version,
        "sha_reference_manifest_hash": manifest_hash,
        "sha_observed_on": observed_on,
        # Archive observation coverage is not supplied by this four-argument API.
        "observed_until": None,
    }
    account_conflicts = _account_conflicts(identity_snapshot)

    records: list[Row] = []
    excluded_after_cutoff = 0
    for index, raw in enumerate(raw_commit_files):
        if not isinstance(raw, dict):
            raise ValueError("raw_commit_files must contain dictionaries.")
        _utc(raw.get("committed_at"))
        if raw["committed_at"] >= cutoff:
            excluded_after_cutoff += 1
            continue
        records.append(
            {
                "input_row_index": index,
                "source_location": raw.get("source_path") or f"raw_commit_files[{index}]",
                "source_location_kind": "source_path" if raw.get("source_path") else "input_row",
                "source_record": deepcopy(raw),
            }
        )

    # A commit has one author/time even when its files touch different modules.
    commit_metadata: dict[str, set[tuple[object, datetime]]] = defaultdict(set)
    evidence: list[RenameEvidence] = []
    for record in records:
        row = record["source_record"]
        if _text(row.get("commit_sha")) and _text(row.get("raw_author_key")):
            commit_metadata[row["commit_sha"]].add((row["raw_author_key"], row["committed_at"]))
        record["input_error"] = _path_error(row)
        if record["input_error"] is not None:
            continue
        parsed = parse_source_path(row["raw_path"])
        previous = parsed.previous_path
        if previous is None and row.get("change_type") == "renamed":
            previous = row.get("previous_path")
        if previous is not None and row.get("change_type") not in {"deleted", "removed"}:
            evidence.append(
                RenameEvidence(
                    previous_path=previous,
                    current_path=parsed.current_path,
                    available_at=row["committed_at"],
                    evidence_id=f"commit:{row['commit_sha']}:{record['source_location']}",
                    source_location=record["source_location"],
                )
            )

    conflicting_commits = {sha for sha, values in commit_metadata.items() if len(values) > 1}
    invalid_rename_ids = {
        f"commit:{record['source_record']['commit_sha']}:{record['source_location']}"
        for record in records
        if _text(record["source_record"].get("commit_sha"))
        and record["source_record"]["commit_sha"] in conflicting_commits
    }
    mapped_rows: list[Row] = []
    module_map: list[Row] = []
    for record in records:
        row = record["source_record"]
        base = {
            **record,
            "commit_sha": row.get("commit_sha"),
            "raw_author_key": row.get("raw_author_key"),
            "raw_path": row.get("raw_path"),
            "committed_at": row["committed_at"],
            "change_type": row.get("change_type"),
            "developer_id": None,
            "module_id": None,
            "rule_id": None,
            "identity_evidence_ids": (),
            "valid_from": None,
            "valid_to": None,
            "evidence_id": None,
        }
        error = base.pop("input_error")
        if error is not None:
            base.update(status="unresolved", reason_code=error)
            module_map.append(base)
            continue
        # A confirmed deletion must not follow a later reuse of its path.
        deleted = row.get("change_type") in {"deleted", "removed"}
        mapping = map_source_path(
            row["raw_path"],
            cutoff,
            module_rules,
            () if deleted else evidence,
            source_location=record["source_location"],
            commit_sha=row["commit_sha"],
            event_committed_at=row["committed_at"],
        )
        base.update(asdict(mapping))
        base["module_reason_code"] = mapping.reason_code
        # This is a per-event as-of mapping, not a permanent path rule.
        # valid_to=None means unknown; future evidence is never inspected.
        base["valid_from"] = max(
            [row["committed_at"]]
            + [
                item.available_at
                for item in evidence
                if item.evidence_id in mapping.applied_evidence_ids
            ]
        )
        base["evidence_id"] = (
            mapping.applied_evidence_ids[-1]
            if mapping.applied_evidence_ids
            else f"commit:{row['commit_sha']}:{record['source_location']}"
        )
        base["mapping_basis"] = "event_time_path" if deleted else "cutoff_normalized_path"
        if mapping.status != "mapped":
            module_map.append(base)
            continue
        if invalid_rename_ids.intersection(mapping.applied_evidence_ids):
            base.update(
                status="unresolved",
                reason_code="conflicting_rename_commit_metadata",
                module_id=None,
                normalized_path=None,
                valid_from=None,
                applied_evidence_ids=(),
            )
            module_map.append(base)
            continue
        developer_id, reason, ids = _consume_identity(identities.get(row["raw_author_key"], []))
        base["identity_evidence_ids"] = ids
        base["identity_policy"] = policy
        if row["raw_author_key"] in account_conflicts:
            reason = "identity_conflict"
        if row["commit_sha"] in conflicting_commits:
            reason = "conflicting_commit_metadata"
        if reason is not None:
            base.update(status="unresolved", reason_code=reason)
        else:
            base["developer_id"] = developer_id
            mapped_rows.append(
                {
                    "commit_sha": row["commit_sha"],
                    "developer_id": developer_id,
                    "module_id": mapping.module_id,
                    "committed_at": row["committed_at"],
                    "has_main": mapping.has_main,
                    "has_test": mapping.has_test,
                }
            )
        module_map.append(base)

    contributions = deduplicate_contributions(mapped_rows)
    unresolved = tuple(deepcopy(row) for row in module_map if row["status"] == "unresolved")
    unmatched: dict[str, set[str]] = defaultdict(set)
    unknown_module_commits: set[str] = set()
    for row in unresolved:
        sha = row.get("commit_sha")
        if not _text(sha):
            continue
        if row.get("module_id") is None:
            unknown_module_commits.add(sha)
        else:
            unmatched[row["module_id"]].add(sha)
    known_change_types = {"added", "modified", "renamed", "deleted", "removed"}
    unknown_change_rows = sum(
        (
            not isinstance(row["source_record"].get("change_type"), str)
            or row["source_record"]["change_type"] not in known_change_types
        )
        for row in records
    )
    warnings = []
    if unresolved:
        warnings.append("unresolved_technical_records")
    if unknown_module_commits:
        warnings.append("unknown_module_coverage_affects_risk_interpretation")
    if unknown_change_rows:
        warnings.append("deletion_semantics_unverified_for_unknown_change_type")
    # This signature has no caller manifest parameter. Do not invent its hash.
    warnings.append("caller_source_manifest_unavailable")
    if policy == "retrospective_sha_standardization":
        warnings.append("caller_observed_until_unavailable")
    config_hash = _digest(module_rules)
    run_id = _digest(
        {
            "cutoff": cutoff,
            "module_map": module_map,
            "config_hash": config_hash,
            "identity_provenance": identity_provenance,
        }
    )
    quality = {
        "identity_provenance": identity_provenance,
        "input_file_row_count": len(raw_commit_files),
        "excluded_at_or_after_cutoff_count": excluded_after_cutoff,
        "asof_file_row_count": len(records),
        "status_counts": dict(Counter(row["status"] for row in module_map)),
        "reason_counts": dict(Counter(row["reason_code"] for row in module_map)),
        "contribution_count": len(contributions),
        "unique_commit_count": len({row["commit_sha"] for row in contributions}),
        "technical_edge_count": len(
            {(row["developer_id"], row["module_id"]) for row in contributions}
        ),
        "deduplicated_file_row_count": len(mapped_rows) - len(contributions),
        "unresolved_records": unresolved,
        "unmatched_by_module": tuple(
            {
                "module_id": module_id,
                "unmatched_commit_count": len(shas),
                "commit_shas": tuple(sorted(shas)),
            }
            for module_id, shas in sorted(unmatched.items())
        ),
        "unknown_module_commit_shas": tuple(sorted(unknown_module_commits)),
        "unknown_change_type_file_row_count": unknown_change_rows,
        "coverage_complete": not unresolved,
        "deletion_validation_complete": unknown_change_rows == 0,
        "source_manifest_available": False,
        "config_hash_scope": "module_rules",
    }
    return TechnicalEventBundle(
        metadata=Metadata(
            run_id=f"technical:{run_id}",
            source_manifest_hash="",
            config_hash=config_hash,
            analysis_cutoff=cutoff,
            purpose="historical",
            status="partial",
            warnings=tuple(warnings),
        ),
        contributions=contributions,
        module_map=tuple(module_map),
        quality=quality,
    )


def _utc(value: object) -> None:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("Technical inputs require parsed UTC datetimes.")


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _path_error(row: Row) -> str | None:
    if not _text(row.get("commit_sha")) or not _text(row.get("raw_author_key")):
        return "missing_commit_or_author_key"
    if row["raw_author_key"].startswith("commit:") and (
        row["raw_author_key"] != f"commit:{row['commit_sha']}"
    ):
        return "commit_identity_key_mismatch"
    if row.get("change_type") is not None and not isinstance(row["change_type"], str):
        return "invalid_change_type"
    if row.get("source_path") is not None and not _text(row.get("source_path")):
        return "invalid_source_path"
    try:
        parsed = parse_source_path(row.get("raw_path"))
        previous = row.get("previous_path")
        if previous is not None:
            old = parse_source_path(previous)
            if old.previous_path is not None:
                return "invalid_previous_path"
            if parsed.previous_path is not None and previous != parsed.previous_path:
                return "conflicting_previous_path"
        if row.get("change_type") == "renamed" and parsed.previous_path is None:
            if previous is None or previous == parsed.current_path:
                return "missing_or_invalid_rename_previous_path"
        if row.get("change_type") in {"deleted", "removed"} and parsed.previous_path is not None:
            return "conflicting_deletion_path"
    except (ValueError, TypeError):
        return "unparsed_path_expression"
    return None


def _consume_identity(rows: list[Row]) -> tuple[str | None, str | None, tuple[str, ...]]:
    """Validate the supplied snapshot, without creating identity evidence."""
    ids = tuple(sorted({row["evidence_id"] for row in rows if _text(row.get("evidence_id"))}))
    if not rows:
        return None, "identity_unresolved", ids
    retrospective = rows[0].get("identity_policy") == "retrospective_sha_standardization"
    if retrospective:
        statuses = {row.get("status") for row in rows}
        if "conflict" in statuses or len(statuses) != 1:
            return None, "identity_conflict", ids
        if statuses == {"unmatched"}:
            return None, "identity_unresolved", ids
        if statuses != {"matched_retrospective"}:
            return None, "identity_not_verified", ids
        accounts = {row.get("github_user_id") for row in rows}
        if len(accounts) != 1 or any(type(v) is not int or v <= 0 for v in accounts):
            return None, "identity_conflict", ids
    elif any(row.get("status") != "verified" for row in rows):
        return None, "identity_not_verified", ids
    if any(
        not _text(row.get("evidence_id")) or not _text(row.get("evidence_type")) for row in rows
    ):
        return None, "invalid_identity_evidence", ids
    developers = {row.get("developer_id") for row in rows if _text(row.get("developer_id"))}
    if len(developers) != 1 or any(not _text(row.get("developer_id")) for row in rows):
        return None, "identity_conflict", ids
    developer = next(iter(developers))
    if not developer.startswith("dev:") or len(developer) <= 4:
        return None, "invalid_identity_developer_id", ids
    if (
        retrospective
        and re.fullmatch(r"dev:[a-z0-9]+(?:-[a-z0-9]+)*(?:\[bot\])?", developer) is None
    ):
        return None, "invalid_identity_developer_id", ids
    return developer, None, ids


def _reference_signature(row: Row) -> tuple[str, str, str]:
    if row.get("available_at") is not None:
        raise ValueError("Retrospective identities must not invent available_at.")
    key = row.get("raw_author_key")
    if not isinstance(key, str) or re.fullmatch(r"commit:[0-9a-f]{40}", key) is None:
        raise ValueError("Retrospective identities require an exact commit:<sha> key.")
    version = row.get("sha_reference_version")
    manifest_hash = row.get("sha_reference_manifest_hash")
    observed = row.get("observed_on")
    if (
        not _text(version)
        or not isinstance(manifest_hash, str)
        or re.fullmatch(r"[0-9a-f]{64}", manifest_hash) is None
    ):
        raise ValueError("Retrospective identities require reference version and manifest hash.")
    try:
        if not isinstance(observed, str) or date.fromisoformat(observed).isoformat() != observed:
            raise ValueError("Invalid observation date.")
    except ValueError as exc:
        raise ValueError("Retrospective identities require an ISO observation date.") from exc
    if row.get("evidence_type") != "github_commit_sha_reference":
        raise ValueError("Retrospective identities require the agreed SHA evidence type.")
    return version, manifest_hash, observed


def _account_conflicts(rows: tuple[Row, ...]) -> set[str]:
    """Reject inconsistent upstream canonicalization; do not choose a login."""
    by_id: dict[int, set[str]] = defaultdict(set)
    by_developer: dict[str, set[int]] = defaultdict(set)
    matched = [
        row
        for row in rows
        if row.get("identity_policy") == "retrospective_sha_standardization"
        and row.get("status") == "matched_retrospective"
        and type(row.get("github_user_id")) is int
        and row["github_user_id"] > 0
        and _text(row.get("developer_id"))
    ]
    for row in matched:
        by_id[row["github_user_id"]].add(row["developer_id"])
        by_developer[row["developer_id"]].add(row["github_user_id"])
    return {
        row["raw_author_key"]
        for row in matched
        if len(by_id[row["github_user_id"]]) > 1 or len(by_developer[row["developer_id"]]) > 1
    }


def _digest(value: object) -> str:
    def encode(item: object) -> str:
        if isinstance(item, datetime):
            return item.isoformat()
        raise TypeError(f"Unsupported digest value: {type(item).__name__}")

    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, default=encode)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

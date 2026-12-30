"""Evidence-bounded source path to technical module mapping."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Literal

from contracts.types import Row
from devrescue.data.technical_paths import parse_source_path

MappingStatus = Literal["mapped", "excluded", "unresolved"]


@dataclass(frozen=True)
class ModuleMapping:
    raw_path: str
    current_path: str | None
    previous_path: str | None
    normalized_path: str | None
    module_id: str | None
    rule_id: str | None
    status: MappingStatus
    reason_code: str
    has_main: bool = False
    has_test: bool = False
    applied_evidence_ids: tuple[str, ...] = ()
    rename_evidence_ids: tuple[str, ...] = ()
    source_location: str | None = None
    commit_sha: str | None = None
    event_committed_at: datetime | None = None


@dataclass(frozen=True)
class RenameEvidence:
    previous_path: str
    current_path: str
    available_at: datetime
    evidence_id: str
    source_location: str


@dataclass(frozen=True)
class RenameResolution:
    normalized_path: str | None
    applied_evidence_ids: tuple[str, ...]
    rename_evidence_ids: tuple[str, ...]
    error_code: str | None = None


def build_rename_evidence(rows: Iterable[Row]) -> tuple[RenameEvidence, ...]:
    """Build exact-path evidence using each rename commit's UTC commit time."""
    evidence: list[RenameEvidence] = []
    for row in rows:
        raw_path = row.get("raw_path", row.get("source_file"))
        if not isinstance(raw_path, str):
            raise ValueError("Rename evidence row requires raw_path or source_file.")
        parsed = parse_source_path(raw_path)
        if parsed.previous_path is None:
            continue

        commit_sha = row.get("commit_sha")
        source_location = row.get("source_path")
        committed_at = row.get("committed_at")
        if not isinstance(commit_sha, str) or not commit_sha:
            raise ValueError("Rename evidence row requires commit_sha.")
        if not isinstance(source_location, str) or not source_location:
            raise ValueError("Rename evidence row requires source_path.")
        _validate_utc_datetime(committed_at, "committed_at")

        evidence.append(
            RenameEvidence(
                previous_path=parsed.previous_path,
                current_path=parsed.current_path,
                available_at=committed_at,
                evidence_id=f"commit:{commit_sha}:{source_location}",
                source_location=source_location,
            )
        )

    return tuple(
        sorted(
            evidence,
            key=lambda item: (item.available_at, item.evidence_id),
        )
    )


def extract_java_package(path: str, source_root: str) -> str:
    """Return the full Java package below an explicit main/test source root."""
    prefix = source_root.rstrip("/") + "/"
    if not path.startswith(prefix) or not path.endswith(".java"):
        raise ValueError("Path must be a Java file below the source root.")

    relative_path = path[len(prefix) :]
    package_path, separator, filename = relative_path.rpartition("/")
    if (
        not separator
        or not package_path
        or not filename
        or any(not part or part in {".", ".."} for part in package_path.split("/"))
    ):
        raise ValueError("Java source path does not contain a package directory.")

    return package_path.replace("/", ".")


def map_source_path(
    raw_path: str,
    cutoff: datetime,
    module_rules: Row,
    rename_evidence: Iterable[RenameEvidence] = (),
    *,
    source_location: str | None = None,
    commit_sha: str | None = None,
    event_committed_at: datetime | None = None,
) -> ModuleMapping:
    """Map one raw path without using rename evidence unavailable at ``cutoff``."""
    _validate_utc_cutoff(cutoff)
    if event_committed_at is not None:
        _validate_utc_datetime(event_committed_at, "event_committed_at")
        if event_committed_at >= cutoff:
            return ModuleMapping(
                raw_path=raw_path,
                current_path=None,
                previous_path=None,
                normalized_path=None,
                module_id=None,
                rule_id=None,
                status="excluded",
                reason_code="event_at_or_after_cutoff",
                source_location=source_location,
                commit_sha=commit_sha,
                event_committed_at=event_committed_at,
            )

    try:
        parsed = parse_source_path(raw_path)
    except (TypeError, ValueError):
        return ModuleMapping(
            raw_path=raw_path,
            current_path=None,
            previous_path=None,
            normalized_path=None,
            module_id=None,
            rule_id=None,
            status="unresolved",
            reason_code="unparsed_path_expression",
            source_location=source_location,
            commit_sha=commit_sha,
            event_committed_at=event_committed_at,
        )

    rename_resolution = _apply_available_renames(
        parsed.current_path,
        cutoff,
        rename_evidence,
        event_committed_at,
    )
    result_fields = {
        "raw_path": parsed.raw_path,
        "current_path": parsed.current_path,
        "previous_path": parsed.previous_path,
        "normalized_path": rename_resolution.normalized_path,
        "applied_evidence_ids": rename_resolution.applied_evidence_ids,
        "rename_evidence_ids": rename_resolution.rename_evidence_ids,
        "source_location": source_location,
        "commit_sha": commit_sha,
        "event_committed_at": event_committed_at,
    }

    if rename_resolution.error_code is not None:
        return ModuleMapping(
            **result_fields,
            module_id=None,
            rule_id=None,
            status="unresolved",
            reason_code=rename_resolution.error_code,
        )

    normalized_path = rename_resolution.normalized_path
    if normalized_path is None:
        raise AssertionError("Successful rename resolution must return a path.")

    if _matches_any(normalized_path, module_rules.get("excluded_path_patterns", [])):
        return ModuleMapping(
            **result_fields,
            module_id=None,
            rule_id="exclude-build-doc",
            status="excluded",
            reason_code="build_or_documentation_path",
        )

    ambiguous_prefix = _matching_prefix(
        normalized_path,
        module_rules.get("ambiguous_source_prefixes", []),
    )
    if ambiguous_prefix is not None:
        return ModuleMapping(
            **result_fields,
            module_id=None,
            rule_id=None,
            status="unresolved",
            reason_code="ambiguous_source_scope",
        )

    subproject = _map_subproject(normalized_path, module_rules.get("subproject_rules", []))
    if subproject is not None:
        return ModuleMapping(**result_fields, **subproject)

    core = _map_core_package(normalized_path, module_rules.get("source_roots", []))
    if core is not None:
        return ModuleMapping(**result_fields, **core)

    source_extensions = set(module_rules.get("observed_source_extensions", []))
    if PurePosixPath(normalized_path).suffix.lower() in source_extensions:
        status: MappingStatus = "unresolved"
        reason_code = "unknown_source_root"
    else:
        status = "excluded"
        reason_code = "non_source_path"

    return ModuleMapping(
        **result_fields,
        module_id=None,
        rule_id=None,
        status=status,
        reason_code=reason_code,
    )


def _validate_utc_cutoff(cutoff: datetime) -> None:
    _validate_utc_datetime(cutoff, "cutoff")


def _validate_utc_datetime(value: object, field: str) -> None:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError(f"{field} must be a UTC datetime.")


def _apply_available_renames(
    path: str,
    cutoff: datetime,
    evidence_rows: Iterable[RenameEvidence],
    event_committed_at: datetime | None,
) -> RenameResolution:
    available_by_previous: dict[str, list[RenameEvidence]] = {}
    for row in evidence_rows:
        if not isinstance(row, RenameEvidence):
            raise ValueError("rename_evidence rows must be RenameEvidence values.")
        _validate_utc_datetime(row.available_at, "available_at")
        if row.available_at < cutoff and (
            event_committed_at is None or event_committed_at < row.available_at
        ):
            available_by_previous.setdefault(row.previous_path, []).append(row)

    if event_committed_at is None and path in available_by_previous:
        # Without the source event time, a reused path cannot be distinguished
        # from an occurrence that predates these rename records.
        return RenameResolution(
            normalized_path=None,
            applied_evidence_ids=(),
            rename_evidence_ids=tuple(
                row.evidence_id
                for row in sorted(
                    available_by_previous[path],
                    key=lambda item: (
                        item.available_at,
                        item.current_path,
                        item.evidence_id,
                    ),
                )
            ),
            error_code="missing_event_committed_at",
        )

    normalized = path
    applied: list[str] = []
    related: list[str] = []
    visited_paths = {path}
    previous_available_at: datetime | None = None

    while normalized in available_by_previous:
        candidates = sorted(
            available_by_previous[normalized],
            key=lambda item: (item.available_at, item.current_path, item.evidence_id),
        )
        signatures = {(item.current_path, item.available_at) for item in candidates}
        candidate_ids = [item.evidence_id for item in candidates]
        related.extend(candidate_ids)
        if len(signatures) != 1:
            return RenameResolution(
                normalized_path=None,
                applied_evidence_ids=(),
                rename_evidence_ids=tuple(related),
                error_code="rename_evidence_conflict",
            )

        candidate = candidates[0]
        if candidate.current_path in visited_paths:
            return RenameResolution(
                normalized_path=None,
                applied_evidence_ids=(),
                rename_evidence_ids=tuple(related),
                error_code="rename_evidence_cycle",
            )
        if previous_available_at is not None and candidate.available_at <= previous_available_at:
            return RenameResolution(
                normalized_path=None,
                applied_evidence_ids=(),
                rename_evidence_ids=tuple(related),
                error_code="rename_evidence_time_reversal",
            )

        normalized = candidate.current_path
        visited_paths.add(normalized)
        previous_available_at = candidate.available_at
        applied.extend(candidate_ids)

    return RenameResolution(
        normalized_path=normalized,
        applied_evidence_ids=tuple(applied),
        rename_evidence_ids=tuple(related),
    )


def _matches_any(path: str, patterns: object) -> bool:
    if not isinstance(patterns, list) or not all(isinstance(item, str) for item in patterns):
        raise ValueError("excluded_path_patterns must be a string list.")
    return any(fnmatchcase(path, pattern) for pattern in patterns)


def _matching_prefix(path: str, prefixes: object) -> str | None:
    if not isinstance(prefixes, list) or not all(isinstance(item, str) for item in prefixes):
        raise ValueError("ambiguous_source_prefixes must be a string list.")
    return next((prefix for prefix in prefixes if path.startswith(prefix)), None)


def _map_subproject(path: str, rules: object) -> Row | None:
    if not isinstance(rules, list):
        raise ValueError("subproject_rules must be a list.")

    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("subproject_rules rows must be objects.")
        prefix = rule.get("prefix")
        if not isinstance(prefix, str) or not path.startswith(prefix):
            continue

        relative = path[len(prefix) :]
        subproject, separator, remainder = relative.partition("/")
        if not separator or not subproject or not remainder:
            return _unresolved("incomplete_subproject_path")

        extension = PurePosixPath(path).suffix.lower()
        extensions = rule.get("source_extensions")
        if not isinstance(extensions, list) or not all(
            isinstance(item, str) for item in extensions
        ):
            raise ValueError("source_extensions must be a string list.")
        if extension not in extensions:
            return _excluded(rule.get("rule_id"), "non_source_subproject_path")

        ambiguous_markers = rule.get("ambiguous_source_markers", [])
        if not isinstance(ambiguous_markers, list) or not all(
            isinstance(item, str) for item in ambiguous_markers
        ):
            raise ValueError("ambiguous_source_markers must be a string list.")
        rooted_remainder = f"/{remainder}"
        if any(marker in rooted_remainder for marker in ambiguous_markers):
            return _unresolved("ambiguous_source_scope")

        has_main = "/src/main/" in rooted_remainder
        has_test = "/src/test/" in rooted_remainder
        if not has_main and not has_test:
            return _unresolved("unrecognized_subproject_source_root")

        module_prefix = rule.get("module_prefix")
        rule_id = rule.get("rule_id")
        if not all(isinstance(value, str) and value for value in (module_prefix, rule_id)):
            raise ValueError("Subproject rule requires module_prefix and rule_id.")
        return {
            "module_id": f"module:{module_prefix}/{subproject}",
            "rule_id": rule_id,
            "status": "mapped",
            "reason_code": "subproject_source",
            "has_main": has_main,
            "has_test": has_test,
        }
    return None


def _map_core_package(path: str, rules: object) -> Row | None:
    if not isinstance(rules, list):
        raise ValueError("source_roots must be a list.")

    candidates = []
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("source_roots rows must be objects.")
        prefix = rule.get("prefix")
        if isinstance(prefix, str) and path.startswith(prefix.rstrip("/") + "/"):
            candidates.append(rule)
    if not candidates:
        return None

    rule = max(candidates, key=lambda item: len(item["prefix"]))
    rule_id = rule.get("rule_id")
    namespace = rule.get("module_namespace")
    source_set = rule.get("source_set")
    if not all(isinstance(value, str) and value for value in (rule_id, namespace, source_set)):
        raise ValueError("Source root requires rule_id, module_namespace, and source_set.")
    if source_set not in {"main", "test"}:
        raise ValueError("source_set must be main or test.")
    if not path.endswith(".java"):
        return _excluded(rule_id, "non_java_core_path")

    try:
        package = extract_java_package(path, rule["prefix"])
    except ValueError:
        return _unresolved("missing_java_package")

    return {
        "module_id": f"module:{namespace}:{package}",
        "rule_id": rule_id,
        "status": "mapped",
        "reason_code": "java_package",
        "has_main": source_set == "main",
        "has_test": source_set == "test",
    }


def _excluded(rule_id: object, reason_code: str) -> Row:
    return {
        "module_id": None,
        "rule_id": rule_id if isinstance(rule_id, str) else None,
        "status": "excluded",
        "reason_code": reason_code,
    }


def _unresolved(reason_code: str) -> Row:
    return {
        "module_id": None,
        "rule_id": None,
        "status": "unresolved",
        "reason_code": reason_code,
    }

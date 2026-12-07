"""Read a frozen SHA/account reference without creating historical evidence."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, fields
from datetime import date, datetime
from pathlib import Path

from devrescue.data.raw_io import is_source_login

_JSON_NAME = "sha_identity_reference_v1.json"
_CSV_NAME = "sha_identity_reference_v1.csv"
_UTC_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|\+00:00)"
)
_MATCH_REASONS = {
    "matched": "github_author_account_present",
    "unmatched": "github_author_account_null",
}


class ShaReferenceError(ValueError):
    def __init__(self, error_code: str, detail: str):
        self.error_code = error_code
        super().__init__(detail)


@dataclass(frozen=True)
class ReferenceFile:
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class ShaAccountRecord:
    identity_key: str
    commit_sha: str
    github_user_id: int | None
    github_login: str | None
    status: str
    reason_code: str
    evidence_type: str
    observed_on: str
    queried_at: None
    recorded_at: str
    time_precision: str
    historical_available_at: None
    request_outcome: str
    http_status: None
    api_request_url: str
    commit_url: str
    raw_response_file: str
    raw_response_sha256: str


@dataclass(frozen=True)
class ShaReference:
    schema_version: int
    version: str
    repository: str
    identity_basis: str
    manifest_sha256: str
    source_json_sha256: str
    observed_on: str
    scan_recorded_at: str
    reference_json: ReferenceFile
    reference_csv: ReferenceFile
    records: tuple[ShaAccountRecord, ...]


_COLUMNS = tuple(field.name for field in fields(ShaAccountRecord))


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError as exc:
        raise ShaReferenceError("missing_file", f"File not found: {path}") from exc
    except OSError as exc:
        raise ShaReferenceError("file_read_error", f"Cannot read: {path}") from exc


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON object key.")
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Non-standard JSON constant: {value}")


def _json_object(payload: bytes, label: str, code: str) -> dict:
    try:
        value = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (ValueError, RecursionError) as exc:
        raise ShaReferenceError(code, f"Invalid {label} JSON.") from exc
    if not isinstance(value, dict):
        raise ShaReferenceError(code, f"{label} must be a JSON object.")
    return value


def _hex(value: object, length: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) == length
        and re.fullmatch(r"[0-9a-f]+", value) is not None
    )


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _nonnegative(value: object) -> bool:
    return type(value) is int and value >= 0


def _check_schema(value: object) -> None:
    if type(value) is not int or value != 1:
        raise ShaReferenceError("unsupported_schema", "Only reference schema 1 is supported.")


def _check_observation(day: object, recorded: object, label: str) -> None:
    try:
        if (
            not isinstance(day, str)
            or date.fromisoformat(day).isoformat() != day
            or not isinstance(recorded, str)
            or not _UTC_TIMESTAMP.fullmatch(recorded)
        ):
            raise ValueError("Expected an ISO date and a UTC timestamp.")
        datetime.fromisoformat(recorded)
    except (ValueError, OverflowError) as exc:
        raise ShaReferenceError("invalid_time", f"Invalid observation time in {label}.") from exc


def _manifest_file(manifest: dict, name: str) -> ReferenceFile:
    files = manifest.get("files")
    entry = files.get(name) if isinstance(files, dict) else None
    if (
        not isinstance(entry, dict)
        or not _nonnegative(entry.get("size_bytes"))
        or not _hex(entry.get("sha256"), 64)
    ):
        raise ShaReferenceError(
            "invalid_manifest", f"Missing or invalid manifest entry for {name}."
        )
    return ReferenceFile(entry["size_bytes"], entry["sha256"])


def _verified_bytes(path: Path, expected: ReferenceFile) -> bytes:
    payload = _read_bytes(path)
    if len(payload) != expected.size_bytes:
        raise ShaReferenceError("file_size_mismatch", f"Size differs from manifest: {path}")
    if hashlib.sha256(payload).hexdigest() != expected.sha256:
        raise ShaReferenceError("file_hash_mismatch", f"SHA256 differs from manifest: {path}")
    return payload


def _source_shas(path: Path, expected_hash: str) -> set[str]:
    payload = _read_bytes(path)
    if hashlib.sha256(payload).hexdigest() != expected_hash:
        raise ShaReferenceError("source_hash_mismatch", "Source JSON SHA256 does not match.")
    source = _json_object(payload, "source", "invalid_source")
    commits = source.get("commits")
    if not isinstance(commits, list):
        raise ShaReferenceError("invalid_source", "Source commits must be a list.")

    shas = set()
    for index, row in enumerate(commits):
        sha = row.get("commit_hash") if isinstance(row, dict) else None
        if not _hex(sha, 40):
            raise ShaReferenceError("invalid_sha", f"Invalid SHA at source commits[{index}].")
        if sha in shas:
            raise ShaReferenceError("duplicate_sha", f"Duplicate source SHA: {sha}")
        shas.add(sha)
    return shas


def _parse_record(row: object, index: int, manifest: dict) -> ShaAccountRecord:
    label = f"reference records[{index}]"
    if not isinstance(row, dict) or row.keys() != set(_COLUMNS):
        raise ShaReferenceError("invalid_record", f"Invalid field set at {label}.")
    sha = row["commit_sha"]
    if not _hex(sha, 40):
        raise ShaReferenceError("invalid_sha", f"Invalid SHA at {label}.")
    if row["identity_key"] != f"commit:{sha}":
        raise ShaReferenceError("invalid_identity_key", f"Unexpected identity key at {label}.")

    status = row["status"]
    if not isinstance(status, str) or status not in _MATCH_REASONS:
        raise ShaReferenceError("invalid_status", f"Unknown account status at {label}.")
    user_id, login = row["github_user_id"], row["github_login"]
    if status == "matched":
        if user_id is None or login is None:
            raise ShaReferenceError("missing_account", f"Matched record has no account at {label}.")
        if type(user_id) is not int or user_id <= 0:
            raise ShaReferenceError("invalid_user_id", f"Invalid GitHub account ID at {label}.")
        if not is_source_login(login):
            raise ShaReferenceError("invalid_login", f"Invalid GitHub login at {label}.")
    elif user_id is not None or login is not None:
        raise ShaReferenceError(
            "unexpected_account", f"Unmatched record has an account at {label}."
        )

    _check_observation(row["observed_on"], row["recorded_at"], label)
    if (
        row["observed_on"] != manifest["observed_on"]
        or row["recorded_at"] != manifest["scan_recorded_at"]
        or row["time_precision"] != "observation_date_and_batch_record_time_only"
        or row["queried_at"] is not None
        or row["historical_available_at"] is not None
    ):
        raise ShaReferenceError("invalid_time", f"Unexpected time provenance at {label}.")
    if (
        row["reason_code"] != _MATCH_REASONS[status]
        or row["evidence_type"] != "github_commit_author_account"
        or row["request_outcome"] != "success"
        or row["http_status"] is not None
        or not _hex(row["raw_response_sha256"], 64)
        or not all(
            _text(row[key])
            for key in (
                "api_request_url",
                "commit_url",
                "raw_response_file",
            )
        )
    ):
        raise ShaReferenceError("invalid_provenance", f"Invalid observation provenance at {label}.")
    return ShaAccountRecord(**row)


def _parse_records(
    rows: list, source_shas: set[str], manifest: dict
) -> tuple[ShaAccountRecord, ...]:
    records: dict[str, ShaAccountRecord] = {}
    id_to_login: dict[int, str] = {}
    login_to_id: dict[str, int] = {}
    for index, row in enumerate(rows):
        record = _parse_record(row, index, manifest)
        if record.commit_sha in records:
            raise ShaReferenceError(
                "duplicate_sha", f"Duplicate reference SHA: {record.commit_sha}"
            )
        records[record.commit_sha] = record
        user_id, login = record.github_user_id, record.github_login
        if user_id is not None and login is not None:
            if (
                id_to_login.setdefault(user_id, login) != login
                or login_to_id.setdefault(login.lower(), user_id) != user_id
            ):
                raise ShaReferenceError(
                    "account_conflict", f"Conflicting GitHub account at records[{index}]."
                )

    missing, extra = source_shas - records.keys(), records.keys() - source_shas
    if missing or extra:
        raise ShaReferenceError(
            "sha_set_mismatch",
            f"Reference SHA coverage differs: {len(missing)} missing, {len(extra)} extra.",
        )
    counts = Counter(record.status for record in records.values())
    expected = {status: counts[status] for status in _MATCH_REASONS}
    if len(records) != manifest["record_count"] or expected != manifest["status_counts"]:
        raise ShaReferenceError("count_mismatch", "Record counts differ from the manifest.")
    return tuple(records[sha] for sha in sorted(records))


def load_sha_reference(
    reference_path: Path,
    manifest_path: Path,
    source_json_path: Path,
    *,
    expected_version: str,
    expected_manifest_sha256: str,
) -> ShaReference:
    """Validate the local package using a manifest digest from a trusted external source."""
    if not isinstance(expected_manifest_sha256, str) or not re.fullmatch(
        r"[0-9a-fA-F]{64}", expected_manifest_sha256
    ):
        raise ShaReferenceError("invalid_manifest_hash", "Expected a 64-digit SHA256 digest.")
    manifest_bytes = _read_bytes(manifest_path)
    manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()
    if manifest_hash != expected_manifest_sha256.lower():
        raise ShaReferenceError("manifest_hash_mismatch", "Manifest SHA256 differs from the pin.")
    manifest = _json_object(manifest_bytes, "manifest", "invalid_manifest")
    if not {"reference_schema_version", "reference_version"} <= manifest.keys():
        raise ShaReferenceError("invalid_manifest", "Manifest is missing its schema or version.")
    _check_schema(manifest.get("reference_schema_version"))
    if manifest.get("reference_version") != expected_version or not _text(expected_version):
        raise ShaReferenceError("version_mismatch", "Manifest does not have the expected version.")
    status_counts = manifest.get("status_counts")
    source_hash = manifest.get("source_json_sha256")
    if (
        not _hex(source_hash, 64)
        or not _nonnegative(manifest.get("record_count"))
        or not isinstance(status_counts, dict)
        or status_counts.keys() != _MATCH_REASONS.keys()
        or not all(_nonnegative(value) for value in status_counts.values())
        or type(manifest.get("request_error_count")) is not int
        or manifest["request_error_count"] != 0
    ):
        raise ShaReferenceError("invalid_manifest", "Invalid source identity or record counts.")
    _check_observation(manifest.get("observed_on"), manifest.get("scan_recorded_at"), "manifest")
    _check_observation(manifest["observed_on"], manifest.get("packaged_at"), "manifest packaging")

    json_file = _manifest_file(manifest, _JSON_NAME)
    csv_file = _manifest_file(manifest, _CSV_NAME)
    reference = _json_object(
        _verified_bytes(reference_path, json_file), "reference", "invalid_json"
    )
    _check_schema(reference.get("reference_schema_version"))
    if reference.get("reference_version") != expected_version:
        raise ShaReferenceError("version_mismatch", "Reference JSON version differs from manifest.")
    if reference.get("source_json_sha256") != source_hash:
        raise ShaReferenceError(
            "source_hash_mismatch", "Reference source hash differs from manifest."
        )
    if (
        reference.get("repository") != "ReactiveX/RxJava"
        or reference.get("identity_basis") != "retrospective_fixed_sha_reference"
        or not isinstance(reference.get("records"), list)
    ):
        raise ShaReferenceError(
            "invalid_reference", "Invalid repository, identity basis or records."
        )

    records = _parse_records(
        reference["records"], _source_shas(source_json_path, source_hash), manifest
    )
    return ShaReference(
        1,
        expected_version,
        reference["repository"],
        reference["identity_basis"],
        manifest_hash,
        source_hash,
        manifest["observed_on"],
        manifest["scan_recorded_at"],
        json_file,
        csv_file,
        records,
    )


def verify_sha_reference_csv(csv_path: Path, reference: ShaReference) -> None:
    """Verify CSV bytes and all fields against the validated JSON records."""
    payload = _verified_bytes(csv_path, reference.reference_csv)
    expected = {record.commit_sha: asdict(record) for record in reference.records}
    try:
        reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
        if (
            reader.fieldnames is None
            or len(reader.fieldnames) != len(_COLUMNS)
            or set(reader.fieldnames) != set(_COLUMNS)
        ):
            raise ShaReferenceError("csv_mismatch", "CSV columns differ from the reference schema.")
        for row in reader:
            record = expected.pop(row["commit_sha"], None)
            if record is None or row != {
                key: "" if value is None else str(value) for key, value in record.items()
            }:
                raise ShaReferenceError(
                    "csv_mismatch", f"CSV differs from JSON at row {reader.line_num}."
                )
    except (UnicodeError, csv.Error) as exc:
        raise ShaReferenceError("csv_mismatch", "Invalid reference CSV.") from exc
    if expected:
        raise ShaReferenceError("csv_mismatch", "CSV is missing reference records.")

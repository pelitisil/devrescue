import csv
import hashlib
import io
import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from devrescue.data.identity import IdentityEvidence, build_identity_snapshot
from devrescue.data.sha_reference import (
    ShaReferenceError,
    load_sha_reference,
    verify_sha_reference_csv,
)

VERSION = "synthetic-reference-v1"
SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40
OBSERVED_ON = "2026-12-06"
RECORDED_AT = "2026-12-06T20:00:00+00:00"


def _row(sha=SHA_A, *, matched=True):
    return {
        "identity_key": f"commit:{sha}",
        "commit_sha": sha,
        "github_user_id": 12 if matched else None,
        "github_login": "Example" if matched else None,
        "status": "matched" if matched else "unmatched",
        "reason_code": "github_author_account_present" if matched else "github_author_account_null",
        "evidence_type": "github_commit_author_account",
        "observed_on": OBSERVED_ON,
        "queried_at": None,
        "recorded_at": RECORDED_AT,
        "time_precision": "observation_date_and_batch_record_time_only",
        "historical_available_at": None,
        "request_outcome": "success",
        "http_status": None,
        "api_request_url": "https://api.github.com/repos/ReactiveX/RxJava/commits",
        "commit_url": f"https://github.com/ReactiveX/RxJava/commit/{sha}",
        "raw_response_file": "api_raw/synthetic.json",
        "raw_response_sha256": "d" * 64,
    }


def _sha(payload):
    return hashlib.sha256(payload).hexdigest()


def _file_spec(payload):
    return {"size_bytes": len(payload), "sha256": _sha(payload)}


def _package(
    root,
    rows=None,
    *,
    source_shas=(SHA_A, SHA_B),
    json_payload=None,
    csv_rows=None,
    recorded_at=RECORDED_AT,
):
    root.mkdir(exist_ok=True)
    if rows is None:
        rows = [
            dict(_row(), recorded_at=recorded_at),
            dict(_row(SHA_B, matched=False), recorded_at=recorded_at),
        ]
    source = root / "source.json"
    source.write_bytes(
        json.dumps(
            {
                "commits": [{"commit_hash": sha} for sha in source_shas],
            }
        ).encode()
    )
    source_hash = _sha(source.read_bytes())
    reference = root / "sha_identity_reference_v1.json"
    csv_path = root / "sha_identity_reference_v1.csv"
    manifest = root / "manifest.json"
    payload = (
        json_payload
        if json_payload is not None
        else json.dumps(
            {
                "reference_schema_version": 1,
                "reference_version": VERSION,
                "repository": "ReactiveX/RxJava",
                "identity_basis": "retrospective_fixed_sha_reference",
                "source_json_sha256": source_hash,
                "records": rows,
            }
        ).encode()
    )
    reference.write_bytes(payload)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(_row()))
    writer.writeheader()
    writer.writerows(rows if csv_rows is None else csv_rows)
    csv_payload = stream.getvalue().encode()
    csv_path.write_bytes(csv_payload)
    manifest.write_bytes(
        json.dumps(
            {
                "reference_schema_version": 1,
                "reference_version": VERSION,
                "source_json_sha256": source_hash,
                "observed_on": OBSERVED_ON,
                "scan_recorded_at": recorded_at,
                "packaged_at": recorded_at,
                "record_count": len(rows),
                "status_counts": {
                    k: sum(row["status"] == k for row in rows) for k in ("matched", "unmatched")
                },
                "request_error_count": 0,
                "files": {
                    reference.name: _file_spec(payload),
                    csv_path.name: _file_spec(csv_payload),
                },
            }
        ).encode()
    )
    return reference, manifest, source, csv_path


def _load(paths, *, pin=None):
    if pin is None:
        pin = _sha(paths[1].read_bytes())
    return load_sha_reference(*paths[:3], expected_version=VERSION, expected_manifest_sha256=pin)


def test_load_preserves_account_observation_and_unmatched_record(tmp_path):
    paths = _package(tmp_path)
    ref = _load(paths)
    assert ref.schema_version == 1 and ref.version == VERSION
    assert ref.manifest_sha256 == _sha(paths[1].read_bytes())
    assert ref.source_json_sha256 == _sha(paths[2].read_bytes())
    matched, unmatched = ref.records
    assert (matched.github_user_id, matched.github_login) == (12, "Example")
    assert matched.identity_key == f"commit:{SHA_A}"
    assert (matched.observed_on, matched.recorded_at) == (OBSERVED_ON, RECORDED_AT)
    assert (matched.queried_at, matched.http_status, matched.historical_available_at) == (
        None,
        None,
        None,
    )
    assert (unmatched.status, unmatched.github_user_id, unmatched.github_login) == (
        "unmatched",
        None,
        None,
    )
    verify_sha_reference_csv(paths[3], ref)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_missing_file(tmp_path, index):
    paths = _package(tmp_path)
    pin = _sha(paths[1].read_bytes())
    paths[index].unlink()
    with pytest.raises(ShaReferenceError) as error:
        _load(paths, pin=pin)
    assert error.value.error_code == "missing_file"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (b"{", "invalid_manifest"),
        (b"{}", "invalid_manifest"),
        (
            b'{"reference_schema_version":2,"reference_version":"synthetic-reference-v1"}',
            "unsupported_schema",
        ),
    ],
)
def test_invalid_manifest(tmp_path, value, expected):
    paths = _package(tmp_path)
    paths[1].write_bytes(value)
    with pytest.raises(ShaReferenceError) as error:
        _load(paths)
    assert error.value.error_code == expected


def test_invalid_json_with_valid_manifest_hash(tmp_path):
    with pytest.raises(ShaReferenceError) as error:
        _load(_package(tmp_path, json_payload=b'{"records":'))
    assert error.value.error_code == "invalid_json"


@pytest.mark.parametrize(
    ("index", "expected"),
    [
        (0, "file_hash_mismatch"),
        (2, "source_hash_mismatch"),
    ],
)
def test_modified_bytes_rejected_at_same_size(tmp_path, index, expected):
    paths = _package(tmp_path)
    payload = paths[index].read_bytes()
    paths[index].write_bytes(payload[:-1] + b"]")
    with pytest.raises(ShaReferenceError) as error:
        _load(paths)
    assert error.value.error_code == expected


def test_wrong_reference_size(tmp_path):
    paths = _package(tmp_path)
    paths[0].write_bytes(paths[0].read_bytes() + b" ")
    with pytest.raises(ShaReferenceError) as error:
        _load(paths)
    assert error.value.error_code == "file_size_mismatch"


def test_version_is_pinned_by_caller(tmp_path):
    paths = _package(tmp_path)
    with pytest.raises(ShaReferenceError) as error:
        load_sha_reference(
            *paths[:3],
            expected_version="another-release",
            expected_manifest_sha256=_sha(paths[1].read_bytes()),
        )
    assert error.value.error_code == "version_mismatch"


def test_manifest_counts_must_match_rows(tmp_path):
    paths = _package(tmp_path)
    manifest = json.loads(paths[1].read_bytes())
    manifest["status_counts"]["matched"] += 1
    paths[1].write_bytes(json.dumps(manifest).encode())
    with pytest.raises(ShaReferenceError) as error:
        _load(paths)
    assert error.value.error_code == "count_mismatch"


@pytest.mark.parametrize(
    ("pin", "code"),
    [
        ("0" * 64, "manifest_hash_mismatch"),
        ("a" * 63, "invalid_manifest_hash"),
        ("g" * 64, "invalid_manifest_hash"),
    ],
)
def test_manifest_pin_is_checked_before_parsing(tmp_path, pin, code):
    paths = _package(tmp_path)
    paths[1].write_bytes(b"{")
    with pytest.raises(ShaReferenceError) as error:
        _load(paths, pin=pin)
    assert error.value.error_code == code


@pytest.mark.parametrize("replace_source", [False, True])
def test_same_version_replacement_rejected_by_original_pin(tmp_path, replace_source):
    paths = _package(tmp_path)
    pin = _sha(paths[1].read_bytes())
    first_sha = SHA_C if replace_source else SHA_A
    changed = dict(_row(first_sha), github_login="Other")
    paths = _package(
        tmp_path, [changed, _row(SHA_B, matched=False)], source_shas=(first_sha, SHA_B)
    )
    internally_consistent = _load(paths)
    assert internally_consistent.version == VERSION
    verify_sha_reference_csv(paths[3], internally_consistent)
    with pytest.raises(ShaReferenceError) as error:
        _load(paths, pin=pin)
    assert error.value.error_code == "manifest_hash_mismatch"


@pytest.mark.parametrize("suffix", ["Z", "+00:00", ".123456Z"])
def test_recorded_utc_timestamp_is_preserved(tmp_path, suffix):
    timestamp = "2026-12-06T20:35:45" + suffix
    paths = _package(tmp_path, recorded_at=timestamp)
    reference = _load(paths)
    assert reference.scan_recorded_at == timestamp
    assert all(row.recorded_at == timestamp for row in reference.records)
    assert all(row.historical_available_at is None for row in reference.records)
    verify_sha_reference_csv(paths[3], reference)


@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-12-06T20:35:45+00:00:00.5",
        "2026-12-06T20:35:45",
        "2026-12-06T20:35Z",
        "2026-02-30T20:35:45Z",
        "2026-12-06T24:00:00Z",
        "2026-12-06T20:35:45-00:00",
    ],
)
def test_invalid_utc_timestamp_is_rejected(tmp_path, timestamp):
    paths = _package(tmp_path, [dict(_row(), recorded_at=timestamp), _row(SHA_B, matched=False)])
    with pytest.raises(ShaReferenceError) as error:
        _load(paths)
    assert error.value.error_code == "invalid_time"


@pytest.mark.parametrize("constant", [b"NaN", b"Infinity", b"-Infinity"])
@pytest.mark.parametrize(
    ("index", "code"), [(0, "invalid_json"), (1, "invalid_manifest"), (2, "invalid_source")]
)
def test_nonstandard_json_constants_are_rejected(tmp_path, index, code, constant):
    reference, manifest, source, _ = paths = _package(tmp_path)
    target = paths[index]
    target.write_bytes(target.read_bytes()[:-1] + b', "extra": ' + constant + b"}")
    if index != 1:
        metadata = json.loads(manifest.read_bytes())
        if index == 2:
            source_hash = _sha(source.read_bytes())
            metadata["source_json_sha256"] = source_hash
            contents = json.loads(reference.read_bytes())
            contents["source_json_sha256"] = source_hash
            reference.write_bytes(json.dumps(contents).encode())
        metadata["files"][reference.name] = _file_spec(reference.read_bytes())
        manifest.write_bytes(json.dumps(metadata).encode())
    with pytest.raises(ShaReferenceError) as error:
        _load(paths)
    assert error.value.error_code == code


@pytest.mark.parametrize(
    ("rows", "expected", "detail"),
    [
        ([_row("abc"), _row(SHA_B)], "invalid_sha", "Invalid SHA"),
        ([_row(), _row()], "duplicate_sha", "Duplicate reference SHA"),
        ([_row()], "sha_set_mismatch", "1 missing, 0 extra"),
        ([_row(), _row(SHA_B), _row(SHA_C)], "sha_set_mismatch", "0 missing, 1 extra"),
        ([_row(), _row(SHA_C)], "sha_set_mismatch", "1 missing, 1 extra"),
    ],
)
def test_reference_sha_validation(tmp_path, rows, expected, detail):
    with pytest.raises(ShaReferenceError, match=detail) as error:
        _load(_package(tmp_path, rows))
    assert error.value.error_code == expected


@pytest.mark.parametrize(
    ("updates", "expected"),
    [
        ({"identity_key": f"commit:{SHA_B}"}, "invalid_identity_key"),
        ({"github_user_id": True}, "invalid_user_id"),
        ({"github_user_id": 0}, "invalid_user_id"),
        ({"github_login": "bad login"}, "invalid_login"),
        ({"github_login": None}, "missing_account"),
        ({"github_user_id": None}, "missing_account"),
        ({"observed_on": "2026-02-30"}, "invalid_time"),
        ({"recorded_at": "2026-12-06T20:00:00"}, "invalid_time"),
        ({"historical_available_at": "2015-01-01T00:00:00Z"}, "invalid_time"),
        ({"queried_at": "2026-12-06T20:00:00Z"}, "invalid_time"),
        ({"request_outcome": "error"}, "invalid_provenance"),
    ],
)
def test_invalid_account_or_provenance(tmp_path, updates, expected):
    rows = [{**_row(), **updates}, _row(SHA_B, matched=False)]
    with pytest.raises(ShaReferenceError) as error:
        _load(_package(tmp_path, rows))
    assert error.value.error_code == expected


@pytest.mark.parametrize("account", [{"github_user_id": 12}, {"github_login": "Example"}])
def test_unmatched_cannot_have_account_data(tmp_path, account):
    rows = [_row(), {**_row(SHA_B, matched=False), **account}]
    with pytest.raises(ShaReferenceError) as error:
        _load(_package(tmp_path, rows))
    assert error.value.error_code == "unexpected_account"


@pytest.mark.parametrize(("user_id", "login"), [(12, "Renamed"), (19, "example")])
def test_cross_row_account_conflicts_are_explicit(tmp_path, user_id, login):
    rows = [_row(), {**_row(SHA_B), "github_user_id": user_id, "github_login": login}]
    with pytest.raises(ShaReferenceError) as error:
        _load(_package(tmp_path, rows))
    assert error.value.error_code == "account_conflict"


def test_csv_verification_checks_content_even_when_manifest_hash_matches(tmp_path):
    altered = {**_row(), "github_login": "Other"}
    paths = _package(tmp_path, csv_rows=[altered, _row(SHA_B, matched=False)])
    with pytest.raises(ShaReferenceError) as error:
        verify_sha_reference_csv(paths[3], _load(paths))
    assert error.value.error_code == "csv_mismatch"


def test_csv_verification_checks_manifest_hash(tmp_path):
    paths = _package(tmp_path)
    reference = _load(paths)
    csv_path = paths[3]
    payload = csv_path.read_bytes()
    csv_path.write_bytes(payload.replace(b"Example", b"Another", 1))
    with pytest.raises(ShaReferenceError) as error:
        verify_sha_reference_csv(csv_path, reference)
    assert error.value.error_code == "file_hash_mismatch"


def test_deterministic_records_and_files_are_read_only(tmp_path):
    paths = _package(tmp_path / "first")
    reversed_paths = _package(tmp_path / "second", [_row(SHA_B, matched=False), _row()])
    before = {path: path.read_bytes() for path in (*paths, *reversed_paths)}
    first, second = _load(paths), _load(reversed_paths)
    assert first.records == second.records
    verify_sha_reference_csv(paths[3], first)
    verify_sha_reference_csv(reversed_paths[3], second)
    assert {path: path.read_bytes() for path in before} == before


def test_loading_reference_does_not_change_strict_snapshot(tmp_path):
    cutoff = datetime(2015, 8, 6, tzinfo=UTC)
    evidence = IdentityEvidence(
        "login:example",
        "dev:example",
        "direct_login",
        "sample",
        datetime(2015, 1, 1, tzinfo=UTC),
        "$.sample",
    )
    future = replace(evidence, evidence_id="future", available_at=cutoff)
    before = build_identity_snapshot([evidence], cutoff)
    ref = _load(_package(tmp_path))
    assert ref.records[0].historical_available_at is None
    assert build_identity_snapshot([evidence, future], cutoff) == before

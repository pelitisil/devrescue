import json
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from devrescue.data import technical_input
from devrescue.data.raw_io import CommitFileInput, RawInput
from devrescue.data.technical_input import (
    PAYLOADS,
    REFERENCE_CUTOFF,
    build_technical_identities,
    consume_technical_inputs,
    load_technical_package,
    normalize_commit_files,
    verify_source_manifest,
)


def _inputs():
    records = tuple(
        SimpleNamespace(
            commit_sha=digit * 40,
            identity_key=f"commit:{digit * 40}",
            github_user_id=user,
            github_login="Alice" if user == 42 else "Shared" if user else None,
            status="matched" if user else "unmatched",
            reason_code="github_author_account_null" if user is None else "present",
        )
        for digit, user in (("a", 42), ("b", None), ("c", 43), ("d", 42))
    )
    reference = SimpleNamespace(
        records=records, version="test-v1", manifest_sha256="a" * 64, observed_on="2026-12-06"
    )
    canonical = SimpleNamespace(
        sha_reference_version=reference.version,
        sha_reference_manifest_hash=reference.manifest_sha256,
        sha_observed_on=reference.observed_on,
        identity_policy="retrospective_sha_standardization",
        accounts={
            42: SimpleNamespace(
                identity_status="matched_retrospective",
                selection_reason="social",
                developer_id="dev:alice",
            ),
            43: SimpleNamespace(
                identity_status="conflict",
                selection_reason="identity_conflict",
                developer_id=None,
                conflicts=(
                    SimpleNamespace(
                        reason_code="identity_conflict",
                        github_user_ids=(42, 43),
                        logins=("shared",),
                        social_observations=(SimpleNamespace(source_path="$.prs[0].id"),),
                        sha_records=(),
                    ),
                ),
            ),
        },
    )
    return reference, canonical


def test_rows_are_unique_deterministic_and_work_with_existing_consumer():
    ref, canonical = _inputs()
    rows, conflicts = build_technical_identities(ref, canonical)
    assert build_technical_identities(
        SimpleNamespace(**(vars(ref) | {"records": ref.records[::-1]})), canonical
    ) == (rows, conflicts)
    assert [r["status"] for r in rows] == [
        "matched_retrospective",
        "unmatched",
        "conflict",
        "matched_retrospective",
    ]
    assert all(r["available_at"] is None for r in rows)
    assert conflicts[rows[2]["raw_author_key"]][0]["social_paths"] == ["$.prs[0].id"]
    before = datetime(2015, 1, 1, tzinfo=UTC)
    source = CommitFileInput(
        "a" * 40,
        before,
        "Name",
        "private@example.invalid",
        "src/main/java/rx/Example.java",
        1,
        0,
        "$.commits[0].changes[0]",
    )
    files = tuple(
        replace(
            source,
            commit_sha=r.commit_sha,
            committed_at=REFERENCE_CUTOFF if r.commit_sha.startswith("d") else before,
        )
        for r in ref.records
    )
    rename = replace(source, source_file="src/{old => new}/File.java")
    (event,) = normalize_commit_files(SimpleNamespace(commit_file_inputs=(rename,)))
    assert event["raw_path"] == rename.source_file and event["source_path"] == rename.source_path
    assert event["committed_at"] is before
    assert event["change_type"] is event["previous_path"] is None
    assert "author_email" not in event
    events = normalize_commit_files(SimpleNamespace(commit_file_inputs=files))
    rules = json.loads(Path("config/modules/rules.json").read_bytes())
    provenance = {
        "source_manifest_hash": "e" * 64,
        "excluded_account_keys": [],
        "identity_provenance": {"observed_until": None},
    }
    result = consume_technical_inputs(events, rows, provenance, rules)
    assert len(result.contributions) == 1
    assert result.quality["excluded_at_or_after_cutoff_count"] == 1
    assert result.quality["reason_counts"]["identity_conflict"] == 1
    assert result.quality["reason_counts"]["identity_unresolved"] == 1
    assert result.quality["identity_provenance"]["observed_until"] is None
    assert result.metadata.source_manifest_hash == "e" * 64
    excluded = consume_technical_inputs(
        events,
        rows,
        {
            **provenance,
            "excluded_account_keys": [rows[0]["raw_author_key"]],
        },
        rules,
    )
    assert not excluded.contributions
    assert len(excluded.module_map) == len(result.module_map)


@pytest.mark.parametrize("duplicate", [False, True])
def test_sha_key_mismatch_and_duplicates_fail(duplicate):
    ref, canonical = _inputs()
    first = ref.records[0]
    ref.records += (
        first if duplicate else SimpleNamespace(**(vars(first) | {"identity_key": "wrong"})),
    )
    with pytest.raises(ValueError, match="Invalid or duplicate"):
        build_technical_identities(ref, canonical)


@pytest.fixture
def package():
    reference, canonical = _inputs()
    identities, _ = build_technical_identities(reference, canonical)
    identity_provenance = {
        "identity_policy": canonical.identity_policy,
        "sha_reference_version": reference.version,
        "sha_reference_manifest_hash": reference.manifest_sha256,
        "sha_observed_on": reference.observed_on,
        "observed_until": None,
    }
    return {
        "raw_commit_files.json": [
            {
                "commit_sha": "a" * 40,
                "raw_author_key": "commit:" + "a" * 40,
                "source_path": "$.commits[0].changes[0]",
                "raw_path": "src/Foo.java",
                "change_type": None,
                "previous_path": None,
                "committed_at": REFERENCE_CUTOFF.isoformat(),
            }
        ],
        "identity_snapshot.json": list(identities),
        "provenance.json": {
            "identity_provenance": identity_provenance,
            "source_manifest_hash": "b" * 64,
            "source_manifest_path": "docs/source_manifest.json",
            "canonical_reference_cutoff": REFERENCE_CUTOFF.isoformat(),
            "excluded_account_keys": [],
        },
        "quality_report.json": {
            "identity_provenance": dict(identity_provenance),
            "warnings": ["rxjava_pr_comment_coverage_unverified"],
        },
    }


def _write_package(path, package):
    manifest = {"schema_version": 3, "files": {}}
    for filename in PAYLOADS:
        value = package.get(filename, b"README")
        payload = value if isinstance(value, bytes) else json.dumps(value).encode()
        (path / filename).write_bytes(payload)
        manifest["files"][filename] = {
            "sha256": sha256(payload).hexdigest(),
            "size_bytes": len(payload),
        }
    payload = json.dumps(manifest).encode()
    (path / "manifest.json").write_bytes(payload)
    return sha256(payload).hexdigest()


def test_package_round_trip_and_hash_mismatch(tmp_path, package):
    pin = _write_package(tmp_path, package)
    events, identities, provenance = load_technical_package(tmp_path, expected_manifest_sha256=pin)
    assert events[0]["committed_at"] == REFERENCE_CUTOFF
    assert identities[0]["available_at"] is None
    assert identities[1]["status"] == "unmatched" and identities[1]["developer_id"] is None
    assert provenance["identity_provenance"]["observed_until"] is None
    (tmp_path / "README.md").write_bytes(b"CHANGED")
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_technical_package(tmp_path, expected_manifest_sha256=pin)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("duplicate_sha", "Duplicate SHA"),
        ("sha_format", "Invalid SHA identity key"),
        ("file_key", "SHA and raw_author_key mismatch"),
        ("file_without_identity", "SHA has no identity row"),
        ("observed_until", "observed_until must be null"),
        ("quality_provenance", "Quality report and package identity provenance differ"),
        ("missing_provenance", "Missing package identity provenance"),
        ("missing_warning", "Missing RxJava coverage warning"),
        ("bad_json", "Invalid JSON in identity_snapshot"),
        ("bad_rows", "expected list"),
        ("bad_row", "Invalid identity row"),
        ("bad_account", "Invalid matched account"),
        ("unmatched_developer", "Invalid unresolved identity"),
    ],
)
def test_rehashed_package_structural_errors(tmp_path, package, name, expected):
    ids = package["identity_snapshot.json"]
    file = package["raw_commit_files.json"][0]
    provenance = package["provenance.json"]
    quality = package["quality_report.json"]
    if name == "duplicate_sha":
        ids.append(dict(ids[0]))
    elif name == "sha_format":
        ids[0]["raw_author_key"] = "commit:invalid"
    elif name == "file_key":
        file["raw_author_key"] = ids[1]["raw_author_key"]
    elif name == "file_without_identity":
        file.update(commit_sha="e" * 40, raw_author_key="commit:" + "e" * 40)
    elif name == "observed_until":
        for item in (provenance, quality):
            item["identity_provenance"]["observed_until"] = "2099-01-01T00:00:00Z"
    elif name == "quality_provenance":
        quality["identity_provenance"]["sha_reference_manifest_hash"] = "c" * 64
    elif name == "missing_provenance":
        del provenance["identity_provenance"]
    elif name == "missing_warning":
        quality["warnings"].clear()
    elif name == "bad_json":
        package["identity_snapshot.json"] = b"[NaN]"
    elif name == "bad_rows":
        package["identity_snapshot.json"] = {}
    elif name == "bad_row":
        ids[0] = []
    elif name == "bad_account":
        ids[0]["github_user_id"] = True
    elif name == "unmatched_developer":
        ids[1]["developer_id"] = "dev:alice"
    pin = _write_package(tmp_path, package)
    with pytest.raises(ValueError, match=expected):
        load_technical_package(tmp_path, expected_manifest_sha256=pin)


@pytest.mark.parametrize(
    ("field", "changed"),
    [
        ("sha_reference_manifest_hash", "c" * 64),
        ("sha_reference_version", "other"),
        ("identity_policy", "strict_historical"),
        ("observed_on", "2026-12-07"),
    ],
)
def test_rehashed_package_rejects_row_provenance_mismatch(tmp_path, package, field, changed):
    package["identity_snapshot.json"][0][field] = changed
    pin = _write_package(tmp_path, package)
    with pytest.raises(ValueError, match=f"provenance mismatch for {field}"):
        load_technical_package(tmp_path, expected_manifest_sha256=pin)


@pytest.fixture
def source_verified_package(tmp_path, package, monkeypatch):
    raw = RawInput(
        source=Path("synthetic.json"),
        comments=(),
        commit_file_inputs=(),
        pr_commit_links=(),
        observed_counts={"pr_comments": 0, "commits": 4, "commit_file_rows": 1},
        quarantine=(),
    )
    package["raw_commit_files.json"][0].update(
        committed_at="2015-01-01T00:00:00+00:00",
        raw_path="src/main/java/rx/Example.java",
    )
    pin = _write_package(tmp_path, package)
    events, identities, provenance = load_technical_package(tmp_path, expected_manifest_sha256=pin)
    reference, _ = _inputs()
    prepared = (raw, reference, events, identities, {}, provenance, 2)
    monkeypatch.setattr(technical_input, "_prepare_inputs", lambda *_: prepared)
    rules = Path("config/modules/rules.json").read_bytes()
    rules_path = tmp_path / "config/modules/rules.json"
    rules_path.parent.mkdir(parents=True)
    rules_path.write_bytes(rules)
    result = consume_technical_inputs(events, identities, provenance, json.loads(rules))
    assert len(result.contributions) == 1
    package["quality_report.json"] = technical_input._quality_report(*prepared, result)
    return package, (events, identities, provenance)


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("none", None),
        ("unknown", "identity rows differ"),
        ("missing", "identity rows differ"),
        ("file_missing", "file events differ"),
        ("changed", "file events differ"),
        ("identity_changed", "identity rows differ"),
    ],
)
def test_source_verification_compares_complete_records(
    tmp_path, source_verified_package, operation, expected
):
    package, inputs = source_verified_package
    ids, files = package["identity_snapshot.json"], package["raw_commit_files.json"]
    if operation == "unknown":
        new_sha = "f" * 40
        ids[0]["raw_author_key"] = f"commit:{new_sha}"
        files[0].update(commit_sha=new_sha, raw_author_key=f"commit:{new_sha}")
    elif operation == "missing":
        ids.pop()
    elif operation == "file_missing":
        files.clear()
    elif operation == "changed":
        files[0]["raw_path"] = "src/Other.java"
    elif operation == "identity_changed":
        ids[0]["developer_id"] = "dev:other"
    _write_package(tmp_path, package)
    if expected is None:
        assert load_technical_package(tmp_path, reference_dir=tmp_path, root=tmp_path) == inputs
    else:
        with pytest.raises(ValueError, match=expected):
            load_technical_package(tmp_path, reference_dir=tmp_path, root=tmp_path)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("technical", "contributions"), 999999),
        (("technical", "scope_commits"), 99),
        (("technical", "module_map_status"), {"mapped": 99}),
        (("technical", "graphs", "H", "technical_edges"), 99),
        (("technical", "graphs", "R12", "modules"), 99),
        (("technical", "graphs", "F6", "technical_developers"), 99),
        (("raw_sha_statuses", "matched"), 99),
        (("identity_statuses", "unmatched"), 99),
        (("canonical_accounts",), 99),
        (("raw_file_rows",), True),
        (("normalized_file_rows",), 99),
    ],
)
def test_source_verification_rejects_rehashed_incorrect_quality(
    tmp_path, source_verified_package, path, value
):
    package, _ = source_verified_package
    section = package["quality_report.json"]
    for field in path[:-1]:
        section = section[field]
    section[path[-1]] = value
    _write_package(tmp_path, package)
    with pytest.raises(ValueError, match=rf"quality report differs.*{path[0]}"):
        load_technical_package(tmp_path, reference_dir=tmp_path, root=tmp_path)


@pytest.mark.parametrize("failure", [None, "pin", "source"])
def test_combined_verification_requires_both_checks(tmp_path, source_verified_package, failure):
    package, inputs = source_verified_package
    if failure == "source":
        package["raw_commit_files.json"][0]["raw_path"] = "src/Changed.java"
    pin = _write_package(tmp_path, package)
    if failure == "pin":
        pin = "0" * 64
    options = dict(expected_manifest_sha256=pin, reference_dir=tmp_path, root=tmp_path)
    if failure is None:
        assert load_technical_package(tmp_path, **options) == inputs
    else:
        message = "independent pin" if failure == "pin" else "file events differ"
        with pytest.raises(ValueError, match=message):
            load_technical_package(tmp_path, **options)


def test_manifest_pin_is_independent_and_mandatory_without_sources(tmp_path, package):
    pin = _write_package(tmp_path, package)
    package["identity_snapshot.json"].append(dict(package["identity_snapshot.json"][0]))
    _write_package(tmp_path, package)
    with pytest.raises(ValueError, match="differs from the independent pin"):
        load_technical_package(tmp_path, expected_manifest_sha256=pin)
    with pytest.raises(ValueError, match="Invalid expected package manifest"):
        load_technical_package(tmp_path, expected_manifest_sha256="bad")
    with pytest.raises(ValueError, match="independent package manifest SHA256 or source"):
        load_technical_package(tmp_path)


@pytest.mark.parametrize("missing", [False, True])
def test_bad_manifest_or_missing_payload(tmp_path, package, missing):
    pin = _write_package(tmp_path, package)
    if missing:
        (tmp_path / "README.md").unlink()
        expected = "Missing package file: README.md"
    else:
        manifest = b"{"
        (tmp_path / "manifest.json").write_bytes(manifest)
        pin = sha256(manifest).hexdigest()
        expected = "Invalid JSON in manifest.json"
    with pytest.raises(ValueError, match=expected):
        load_technical_package(tmp_path, expected_manifest_sha256=pin)


def test_source_manifest_rejects_same_size_wrong_hash(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "archive").write_bytes(b"x")
    manifest = {
        "archive": {
            "local_path": "archive",
            "size_bytes": 1,
            "calculated_sha256": sha256(b"y").hexdigest(),
        },
        "verification": {
            "metadata_path": "metadata",
            "metadata_size_bytes": 0,
            "metadata_sha256": sha256(b"").hexdigest(),
        },
        "extracted_files": [],
    }
    (tmp_path / "docs/source_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="Source manifest mismatch"):
        verify_source_manifest(tmp_path)

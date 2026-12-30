"""V4 integration using the same synthetic pinned provider as V3."""

import csv
import errno
import json
import sys
from collections import Counter
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import pytest
from test_event_provider import CUTOFF, _comment, _reference
from test_event_provider import local_config as local_config

from devrescue.data import event_exports, event_provider
from devrescue.data.asof import get_events_asof
from devrescue.data.event_exports import export_events, verify_delivery
from devrescue.data.raw_io import RawInputError, load_events


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture
def sample(local_config):
    config, archive, persist = local_config
    config = replace(config, values=config.values | {"analysis_cutoff": CUTOFF.isoformat()})
    comments = archive["prs"][0]["comments"]
    comments.extend(
        [
            comments[0].copy(),
            _comment(25, "Bob", 2, "2013-02-01T00:00:00Z"),
            _comment(26, "ghost", 11, "2013-02-01T00:00:00Z"),
            _comment(27, "cloudbees-pull-request-builder", 12, "2013-02-01T00:00:00Z"),
            {"id": 28},
        ]
    )
    archive["commits"][0]["committer_date"] = "2012-07-01T00:00:00Z"
    persist()
    return config


@pytest.fixture
def delivery(sample, tmp_path):
    folder = tmp_path / "delivery"
    digest = export_events(sample, folder, data_mode="fixture")
    return folder, digest


def test_event_columns_and_first_seen_use_only_clean_activity(delivery):
    folder, _ = delivery
    people = read_csv(folder / "developers.csv")
    assert list(people[0]) == ["developer_id", "login", "display_name", "first_seen_at"]
    assert [
        (r["developer_id"], r["login"], r["display_name"], r["first_seen_at"]) for r in people
    ] == [
        ("dev:bob", "bob", "", "2013-01-01T00:00:00+00:00"),
        ("dev:current", "current", "", "2012-07-01T00:00:00+00:00"),
    ]
    comments = read_csv(folder / "comments.csv")
    assert list(comments[0]) == [
        "event_id",
        "pr_id",
        "commenter_id",
        "author_id",
        "created_at",
        "comment_kind",
    ]
    assert {r["event_id"] for r in comments} == {"issue_comment:21", "issue_comment:25"}
    assert len(comments) == 2
    for row in comments:
        assert (row["commenter_id"], row["author_id"]) == ("dev:bob", "dev:current")
        assert row["comment_kind"] == "issue_comment"
        assert datetime.fromisoformat(row["created_at"]) < CUTOFF
    contributions = read_csv(folder / "technical/contributions.csv")
    assert [r["developer_id"] for r in contributions] == ["dev:current"]


def test_evidence_and_archive_scope(delivery):
    folder, _ = delivery
    rows = read_csv(folder / "identity_map.csv")
    assert list(rows[0])[:6] == [
        "raw_author_key",
        "developer_id",
        "evidence_type",
        "evidence_id",
        "available_at",
        "status",
    ]
    (sha,) = [r for r in rows if r["raw_author_key"].startswith("commit:")]
    assert sha["available_at"] == "" and sha["observed_on"] == "2026-12-06"
    assert sha["sha_reference_manifest_hash"] == _reference().manifest_sha256
    assert sha["sha_reference_version"] == _reference().version
    assert sha["status"] == "matched_retrospective" and sha["github_user_id"] == "1"
    assert sha["raw_author_key"] in sha["source_path"]
    (other,) = read_csv(folder / "internal/archive_only_sha.csv")
    assert other["raw_author_key"] == "commit:" + "b" * 40
    assert other not in rows
    (owner,) = [r for r in rows if r["evidence_id"] == "pr:11:owner"]
    assert owner["raw_author_key"] == "login:former" and owner["developer_id"] == "dev:current"
    assert owner["available_at"] == "2012-01-01T00:00:00+00:00"
    assert owner["source_path"] == "$.prs[0].created_by"
    assert all(
        datetime.fromisoformat(r["available_at"]) < CUTOFF for r in rows if r["available_at"]
    )


@pytest.mark.parametrize("status", ["unmatched", "conflict"])
def test_failed_identity_never_becomes_a_contribution(local_config, monkeypatch, tmp_path, status):
    config, archive, persist = local_config
    if status == "conflict":
        archive["prs"][0]["comments"].append(_comment(31, "Former", 77, "2013-05-01T00:00:00Z"))
        persist()
    else:
        ref = _reference()
        first = replace(
            ref.records[0],
            github_user_id=None,
            github_login=None,
            status=status,
            reason_code="github_author_account_null",
        )
        monkeypatch.setattr(
            event_provider,
            "load_pinned_sha_reference",
            lambda *_: replace(ref, records=(first, ref.records[1])),
        )
    folder = tmp_path / "failed"
    export_events(config, folder, data_mode="fixture")
    rows = read_csv(folder / "identity_map.csv")
    assert rows[0]["status"] == status and not rows[0]["developer_id"]
    assert rows[0]["reason_code"] and not rows[0]["available_at"]
    assert all(
        r["commit_sha"] != "a" * 40 for r in read_csv(folder / "technical/contributions.csv")
    )
    if status == "conflict":
        shared = [r for r in rows if r["raw_author_key"] == "login:former"]
        assert len(shared) == 2 and all(
            r["status"] == "conflict" and not r["developer_id"] for r in shared
        )


def test_quality_and_source_reconciliation(delivery, sample):
    folder, digest = delivery
    manifest = verify_delivery(folder, digest)
    report = json.loads((folder / "quality_report.json").read_bytes())
    assert report["metadata"] == manifest["metadata"]
    assert report["metadata"]["schema_version"] == 3
    assert report["metadata"]["status"] == "partial"
    assert "rxjava_pr_comment_coverage_unverified" in report["metadata"]["warnings"]
    assert report["label_horizon_status"] == "INCOMPLETE_HORIZON"
    assert report["identity_provenance"]["observed_until"] is None
    assert report["archive"]["raw_quarantine_count"] == 1
    assert report["archive"]["sha_records"] == 2
    assert report["cutoff"]["identity"]["sha_records"] == 1
    assert report["cutoff"]["social"]["exclusions_by_reason"] == {
        "duplicate": 1,
        "self_comment": 1,
        "bot": 1,
        "ghost": 1,
    }
    audit = read_csv(folder / "internal/comment_audit.csv")
    assert (
        len({r["source_path"] for r in audit})
        == report["archive_comment_reconciliation"]["raw_comment_rows"]
        == 9
    )
    assert Counter(r["reason"] for r in audit) == {
        "kept": 2,
        "at_or_after_cutoff": 2,
        "raw_quarantine": 1,
        "duplicate": 1,
        "self_comment": 1,
        "bot": 1,
        "ghost": 1,
    }
    assert set(report["graphs"]) == {"H", "R12", "F6"}
    assert report["graphs"]["H"]["shared_developers"] == 1
    assert report["graphs"]["H"]["developers"] == 2
    assert report["technical"]["contribution_count"] == 1
    assert (
        manifest["rule_file_sha256"]["module_rules_path"]
        == sha256(sample.resolve("module_rules_path").read_bytes()).hexdigest()
    )
    assert "src/devrescue/data/event_exports.py" in manifest["code"]["source_sha256"]


def test_technical_producer_matches_provider(sample, delivery):
    folder, digest = delivery
    manifest = verify_delivery(folder, digest)
    events = get_events_asof(load_events(sample), CUTOFF)
    internal = json.loads((folder / "technical/quality_report.json").read_bytes())
    assert internal["quality"] == json.loads(
        json.dumps(events.quality["technical"], default=datetime.isoformat)
    )
    assert internal["metadata"]["config_hash"] == manifest["technical_config_hash"]
    assert manifest["files"]["technical/module_map.csv"]["rows"] == len(events.module_map)
    assert manifest["files"]["technical/contributions.csv"]["rows"] == len(events.contributions)
    artifact = json.loads((folder / "technical/technical_artifacts.json").read_bytes())
    assert artifact["artifact_kind"] == "technical_handoff"
    for path, spec in artifact["files"].items():
        assert manifest["files"]["technical/" + path]["sha256"] == spec["sha256"]


def test_comparison_reports_differences_without_ratio_claim(delivery):
    folder, _ = delivery
    rows = {r["metric"]: r for r in read_csv(folder / "source_comparison.csv")}
    assert len(rows) == 11 and all("PRD 1.3" in r["source"] and r["reason"] for r in rows.values())
    assert rows["shared_developers"]["difference"] == "-90"
    assert rows["commit_matching"]["reference"] == "2480/2487"
    assert rows["commit_matching"]["current"] == "1/1"
    assert rows["commit_matching"]["comparability"] == "different_scope"
    assert rows["commit_matching"]["difference"] == ""


def test_no_private_fields_in_public_summaries_or_raw_email_anywhere(delivery):
    folder, _ = delivery
    for file in folder.rglob("*"):
        if file.is_file():
            content = file.read_bytes()
            for value in (
                b"example@example.invalid",
                b"Same author label",
                b"_social_inputs",
                b"author_email",
            ):
                assert value not in content
            if file.name in {"manifest.json", "quality_report.json"} and file.parent == folder:
                # The manifest lists CSV column names but never serializes account records.
                assert b'"github_user_id":' not in content and b"$.prs[" not in content


def test_reproducible_and_refuses_overwrite(sample, delivery, tmp_path):
    folder, digest = delivery
    assert export_events(sample, tmp_path / "second", data_mode="fixture") == digest
    with pytest.raises(FileExistsError):
        export_events(sample, folder, data_mode="fixture")
    verify_delivery(folder, digest)


@pytest.mark.parametrize("name", ["comments.csv", "technical/module_map.csv", "manifest.json"])
def test_detects_same_size_tampering(delivery, name):
    folder, digest = delivery
    path = folder / name
    data = path.read_bytes()
    path.write_bytes(b"X" + data[1:])
    with pytest.raises(ValueError, match="mismatch"):
        verify_delivery(folder, digest)


@pytest.mark.parametrize("value", [float("inf"), -float("inf"), float("nan")])
def test_nonfinite_technical_cell_rejected(sample, monkeypatch, tmp_path, value):
    events = get_events_asof(load_events(sample), CUTOFF)
    events.contributions[0]["bad_extra"] = value
    monkeypatch.setattr(event_exports, "get_events_asof", lambda *_: events)
    with pytest.raises(ValueError):
        export_events(sample, tmp_path / "invalid", data_mode="fixture")
    assert not (tmp_path / "invalid").exists()


@pytest.mark.parametrize(
    "defect", ["duplicate", "self", "cutoff", "naive", "review", "missing_id", "ghost", "wrong_sha"]
)
def test_rejects_invalid_history(sample, monkeypatch, tmp_path, defect):
    events = get_events_asof(load_events(sample), CUTOFF)
    row = events.comments[0]
    if defect == "duplicate":
        events = replace(events, comments=events.comments + (row,))
    elif defect == "self":
        row["author_id"] = row["commenter_id"]
    elif defect == "cutoff":
        row["created_at"] = CUTOFF
    elif defect == "naive":
        row["created_at"] = row["created_at"].replace(tzinfo=None)
    elif defect == "review":
        row["comment_kind"] = "review"
    elif defect == "ghost":
        row["commenter_id"] = "dev:ghost"
    elif defect == "wrong_sha":
        events.contributions[0]["developer_id"] = "dev:bob"
    else:
        events = replace(events, developers=events.developers[:1])
    monkeypatch.setattr(event_exports, "get_events_asof", lambda *_: events)
    with pytest.raises(ValueError):
        export_events(sample, tmp_path / "invalid", data_mode="fixture")


def test_empty_is_valid_broken_source_is_not(local_config, tmp_path):
    config, archive, persist = local_config
    archive.update(prs=[], commits=[])
    persist()
    folder = tmp_path / "empty"
    export_events(config, folder, data_mode="fixture")
    assert read_csv(folder / "developers.csv") == read_csv(folder / "comments.csv") == []
    report = json.loads((folder / "quality_report.json").read_bytes())
    assert report["graphs"]["H"]["developers"] == 0
    assert report["identity_provenance"]["observed_until"] is None
    archive["prs"] = None
    persist()
    with pytest.raises(RawInputError):
        export_events(config, tmp_path / "broken", data_mode="fixture")
    assert not (tmp_path / "broken").exists()


def test_physical_delivery_requires_independent_pin(delivery):
    folder, digest = delivery
    manifest = verify_delivery(folder, digest)
    assert len(manifest["files"]) == 11
    assert manifest["artifact_version"] == 1 and manifest["schema_version"] == 3
    with pytest.raises(ValueError, match="Manifest hash mismatch"):
        verify_delivery(folder, "0" * 64)


def _forbid_payload_reads(monkeypatch):
    def unexpected_read(path, *args, **kwargs):
        pytest.fail(f"Opened {path} before rejecting a package link")

    monkeypatch.setattr(Path, "open", unexpected_read)


@pytest.mark.parametrize(
    "name",
    [
        "comments.csv",
        "manifest.json",
        "internal",
        "technical/contributions.csv",
        "broken",
        "cycle",
        "chain",
        "internal_link",
    ],
)
def test_rejects_links_before_reading(delivery, tmp_path, monkeypatch, name):
    folder, digest = delivery
    entry = folder / name
    if name == "broken":
        dest = tmp_path / "missing"
    elif name == "cycle":
        entry = folder / "internal/back"
        dest = folder
    elif name == "chain":
        dest = tmp_path / "intermediate"
    elif name == "internal_link":
        dest = folder / "comments.csv"
    else:
        dest = entry.rename(tmp_path / ("external-" + entry.name))
    try:
        if name == "chain":
            dest.symlink_to(folder / "comments.csv")
        entry.symlink_to(dest, target_is_directory=name in {"internal", "cycle"})
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314 or exc.errno in {
            errno.EPERM,
            errno.EACCES,
            errno.ENOTSUP,
        }:
            pytest.skip(f"File system or account cannot create symlinks: {exc.strerror}")
        raise
    _forbid_payload_reads(monkeypatch)
    with pytest.raises(ValueError, match="links and junctions"):
        verify_delivery(folder, digest)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows NTFS junction")
@pytest.mark.parametrize("case", ["external", "nested_cycle", "broken", "root"])
def test_windows_junction_is_rejected_before_reading(delivery, tmp_path, monkeypatch, case):
    import _winapi

    folder, digest = delivery
    if case == "external":
        link = folder / "internal"
        target = link.rename(tmp_path / "outside")
    elif case == "nested_cycle":
        link, target = folder / "technical/back", folder
    elif case == "broken":
        link, target = folder / "internal/broken", tmp_path / "temporary"
        target.mkdir()
    else:
        target = folder
        link = folder = tmp_path / "linked-root"
    _winapi.CreateJunction(str(target), str(link))
    try:
        if case == "broken":
            target.rmdir()
        assert link.is_junction()
        _forbid_payload_reads(monkeypatch)
        with pytest.raises(ValueError, match="links and junctions"):
            verify_delivery(folder, digest)
    finally:
        link.rmdir()


@pytest.mark.parametrize(
    "login,kind", [("cloudbees-pull-request-builder", "bot"), ("ghost", "ghost")]
)
def test_excluded_alias_retains_canonical_id_and_evidence(local_config, tmp_path, login, kind):
    config, archive, persist = local_config
    archive["prs"][0]["created_by"]["username"] = login
    persist()
    folder = tmp_path / "aliases"
    export_events(config, folder, data_mode="fixture")
    account = [row for row in read_csv(folder / "identity_map.csv") if row["github_user_id"] == "1"]
    assert len(account) == 3
    assert {r["developer_id"] for r in account} == {"dev:current"}
    (sha,) = [r for r in account if r["status"] == "matched_retrospective"]
    assert not sha["available_at"]
    direct = [r for r in account if r["status"] == "verified"]
    assert {r["raw_author_key"] for r in direct} == {f"login:{login}", "login:current"}
    assert {r["source_path"] for r in direct} == {"$.prs[0].created_by", "$.prs[0].comments[3]"}
    assert all(r["reason_code"] == f"direct_login_excluded_{kind}" for r in direct)
    assert not read_csv(folder / "comments.csv")
    assert all(row["reason"] == kind for row in read_csv(folder / "internal/comment_audit.csv"))
    for name in ("developers.csv", "technical/contributions.csv"):
        assert "dev:current" not in {r["developer_id"] for r in read_csv(folder / name)}


def test_multiple_normal_aliases_use_fixed_canonical_account(local_config, tmp_path):
    config, archive, persist = local_config
    archive["prs"][0]["comments"].append(_comment(32, "Newest", 1, "2014-02-01T00:00:00Z"))
    persist()
    folder = tmp_path / "names"
    export_events(config, folder, data_mode="fixture")
    rows = [r for r in read_csv(folder / "identity_map.csv") if r["github_user_id"] == "1"]
    assert len(rows) == 4 and all(r["developer_id"] == "dev:newest" for r in rows)
    assert all(r["author_id"] == "dev:newest" for r in read_csv(folder / "comments.csv"))
    assert "dev:newest" in {
        r["developer_id"] for r in read_csv(folder / "technical/contributions.csv")
    }


@pytest.mark.parametrize("value", [None, False, -1, "missing"])
def test_login_only_observation_cannot_verify_account(local_config, tmp_path, value):
    config, archive, persist = local_config
    observation = _comment(35, "NewLogin", value, "2013-04-01T00:00:00Z")
    if value == "missing":
        observation["author"].pop("id")
    archive["prs"][0]["comments"].append(observation)
    persist()
    folder = tmp_path / "unverified"
    export_events(config, folder, data_mode="fixture")
    (row,) = [
        r
        for r in read_csv(folder / "identity_map.csv")
        if r["evidence_id"] == "issue_comment:35:author"
    ]
    assert row["status"] == "unmatched" and row["reason_code"] == "unverified_login_account_link"
    assert not row["developer_id"] and not row["github_user_id"]


def test_excluded_account_with_conflicting_alias_is_not_verified(local_config, tmp_path):
    config, archive, persist = local_config
    archive["prs"][0]["created_by"]["username"] = "ghost"
    archive["prs"][0]["comments"].append(_comment(37, "Current", 78, "2014-01-01T00:00:00Z"))
    persist()
    folder = tmp_path / "conflict"
    export_events(config, folder, data_mode="fixture")
    account = [r for r in read_csv(folder / "identity_map.csv") if r["github_user_id"] == "1"]
    assert len(account) == 3
    assert all(r["status"] == "conflict" and not r["developer_id"] for r in account)


def test_strict_events_do_not_use_retroactive_audit(sample, tmp_path):
    config = replace(sample, values=sample.values | {"identity_policy": "strict_historical"})
    archive = load_events(config)
    events = get_events_asof(archive, config.cutoff)
    assert not archive.identity_map and not events.contributions
    assert {r["author_id"] for r in events.comments} == {"dev:former"}
    with pytest.raises(ValueError, match="retrospective"):
        event_exports.social_audit(archive, events)
    with pytest.raises(ValueError, match="retrospective"):
        export_events(config, tmp_path / "strict", data_mode="fixture")


def _repin(folder, manifest, changed=None):
    """Test structure independently of pin mismatch by hashing the changed fixture."""
    if changed:
        payload = (folder / changed).read_bytes()
        manifest["files"][changed].update(
            size_bytes=len(payload), sha256=sha256(payload).hexdigest()
        )
    payload = json.dumps(manifest).encode()
    (folder / "manifest.json").write_bytes(payload)
    return sha256(payload).hexdigest()


def test_rejects_missing_required_csv_even_if_rehashed(delivery):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    manifest["files"].pop("comments.csv")
    (folder / "comments.csv").unlink()
    digest = _repin(folder, manifest)
    with pytest.raises(ValueError, match="Missing package files"):
        verify_delivery(folder, digest)


def test_rejects_extra_file_even_if_rehashed(delivery):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    name = "internal/unexpected.json"
    (folder / name).write_bytes(b"{}")
    manifest["files"][name] = {}
    digest = _repin(folder, manifest, name)
    with pytest.raises(ValueError, match="Unexpected package file"):
        verify_delivery(folder, digest)


@pytest.mark.parametrize(
    "field,value",
    [
        ("artifact_kind", "technical_handoff"),
        ("artifact_version", 2),
        ("artifact_version", True),
        ("schema_version", 4),
        ("schema_version", 3.0),
        ("data_mode", []),
        ("metadata", None),
        ("windows", {}),
        ("files", None),
        ("identity_provenance", {}),
        ("rule_file_sha256", {}),
        ("code", []),
        ("source", "bad"),
        ("label_horizon_status", "OK"),
    ],
)
def test_manifest_fields_are_checked_with_fresh_pin(delivery, field, value):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if value is None:
        del manifest[field]
    else:
        manifest[field] = value
    digest = _repin(folder, manifest)
    with pytest.raises(ValueError):
        verify_delivery(folder, digest)


@pytest.mark.parametrize("key", ["files", "identity_scope", "source_sha256"])
@pytest.mark.parametrize(
    "invalid", ["../outside.csv", "/outside.csv", r"C:\outside.csv", r"..\outside.csv"]
)
def test_rejects_unsafe_references(delivery, key, invalid):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    mapping = manifest["code"][key] if key == "source_sha256" else manifest[key]
    mapping[invalid] = mapping.pop(next(iter(mapping)))
    digest = _repin(folder, manifest)
    with pytest.raises(ValueError):
        verify_delivery(folder, digest)


@pytest.mark.parametrize("field", ["technical_report", "technical_manifest", "source_comparison"])
def test_quality_links_are_fixed(delivery, field):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    name = "quality_report.json"
    report = json.loads((folder / name).read_bytes())
    report[field] = "../wrong"
    (folder / name).write_text(json.dumps(report), encoding="utf8")
    digest = _repin(folder, manifest, name)
    with pytest.raises(ValueError, match=field):
        verify_delivery(folder, digest)


@pytest.mark.parametrize(
    "name",
    ["quality_report.json", "technical/quality_report.json", "technical/technical_artifacts.json"],
)
@pytest.mark.parametrize("version", [True, 3.0, "3", None, 4])
def test_report_schema_version_requires_exact_integer_even_if_rehashed(delivery, name, version):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    document = json.loads((folder / name).read_bytes())
    document["metadata"]["schema_version"] = version
    (folder / name).write_bytes(json.dumps(document).encode())
    digest = _repin(folder, manifest, name)
    if name == "technical/quality_report.json":
        # The technical manifest also pins its own quality report.
        technical = "technical/technical_artifacts.json"
        handoff = json.loads((folder / technical).read_bytes())
        handoff["files"]["quality_report.json"]["sha256"] = manifest["files"][name]["sha256"]
        (folder / technical).write_bytes(json.dumps(handoff).encode())
        digest = _repin(folder, manifest, technical)
    with pytest.raises(ValueError, match="schema_version") as exc:
        verify_delivery(folder, digest)
    assert name in str(exc.value)


@pytest.mark.parametrize("case", ["missing", "outside", "hash", "size", "type", "kind", "metadata"])
def test_technical_manifest_must_describe_the_same_files(delivery, case):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    name = "technical/technical_artifacts.json"
    document = json.loads((folder / name).read_bytes())
    files = document["files"]
    if case == "missing":
        del files["contributions.csv"]
    elif case == "outside":
        files["../outside.csv"] = files.pop("module_map.csv")
    elif case == "type":
        files["module_map.csv"] = None
    elif case == "kind":
        document["artifact_kind"] = "other"
    elif case == "metadata":
        document["metadata"]["config_hash"] = "a" * 64
    elif case == "size":
        files["module_map.csv"]["size_bytes"] = 0
    else:
        files["module_map.csv"]["sha256"] = "a" * 64
    (folder / name).write_text(json.dumps(document), encoding="utf8")
    digest = _repin(folder, manifest, name)
    with pytest.raises(ValueError):
        verify_delivery(folder, digest)


@pytest.mark.parametrize("payload", [b"{", b"[]", b'{"files":{},"files":{}}', b'{"a":NaN}'])
@pytest.mark.parametrize("name", ["manifest.json", "technical/technical_artifacts.json"])
def test_invalid_json_rejected_with_file_name(delivery, name, payload):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    (folder / name).write_bytes(payload)
    digest = (
        sha256(payload).hexdigest() if name == "manifest.json" else _repin(folder, manifest, name)
    )
    with pytest.raises(ValueError, match="JSON") as exc:
        verify_delivery(folder, digest)
    assert Path(name).name in str(exc.value)


@pytest.mark.parametrize("field", ["rows", "size_bytes", "columns", "sha256"])
def test_main_inventory_is_recomputed(delivery, field):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    spec = manifest["files"]["comments.csv"]
    spec[field] = {
        "rows": float(spec["rows"]),
        "size_bytes": -1,
        "columns": [],
        "sha256": "0" * 64,
    }[field]
    digest = _repin(folder, manifest)
    with pytest.raises(ValueError, match="inventory mismatch"):
        verify_delivery(folder, digest)


@pytest.mark.parametrize("damage", ["header", "width", "quoting"])
def test_rehashed_csv_must_have_required_columns_and_correct_width(delivery, damage):
    folder, _ = delivery
    manifest = json.loads((folder / "manifest.json").read_bytes())
    name = "comments.csv"
    data = (folder / name).read_bytes()
    if damage == "header":
        data = data.replace(b"event_id", b"other_id")
        manifest["files"][name]["columns"][0] = "other_id"
    elif damage == "width":
        data = data.replace(b"issue_comment:21,", b"")
    else:
        data += b'"unfinished'
    (folder / name).write_bytes(data)
    digest = _repin(folder, manifest, name)
    with pytest.raises(ValueError, match="CSV"):
        verify_delivery(folder, digest)

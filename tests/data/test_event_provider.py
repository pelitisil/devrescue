import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

import pytest

from contracts.types import AsOfEventBundle, CleanEventBundle
from devrescue.config import load_config
from devrescue.context import build_analysis_context
from devrescue.data import event_provider
from devrescue.data.asof import get_events_asof
from devrescue.data.event_provider import get_target_comments, prepare_ml_event_inputs
from devrescue.data.raw_io import RawInputError, load_events
from devrescue.data.sha_reference import (
    ReferenceFile,
    ShaAccountRecord,
    ShaReference,
    ShaReferenceError,
)
from devrescue.errors import ModuleNotReady
from devrescue.ml.labels import LabelingError, label_candidate_pairs
from devrescue.ml.splits import canonical_split_periods

CUTOFF = datetime(2013, 7, 1, tzinfo=UTC)
END = datetime(2014, 1, 1, tzinfo=UTC)


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value).encode()
    path.write_bytes(data)
    return data


def _comment(number, login, user_id, timestamp):
    return {
        "id": number,
        "author": {"username": login, "id": user_id},
        "created_at": timestamp,
    }


def _commit(digit, timestamp):
    return {
        "commit_hash": digit * 40,
        "committer_date": timestamp,
        "author_name": "Same author label",
        "author_email": "example@example.invalid",
        "changes": [
            {"file": "src/main/java/rx/Foo.java", "addition_count": 1, "deletion_count": 0}
        ],
    }


def _reference():
    ref_file = ReferenceFile(1, "1" * 64)
    records = tuple(
        ShaAccountRecord(
            identity_key=f"commit:{digit * 40}",
            commit_sha=digit * 40,
            github_user_id=user_id,
            github_login=login,
            status="matched",
            reason_code="github_author_account_present",
            evidence_type="github_commit_author_account",
            observed_on="2026-12-06",
            queried_at=None,
            recorded_at="2026-12-06T00:00:00Z",
            time_precision="observation_date_and_batch_record_time_only",
            historical_available_at=None,
            request_outcome="success",
            http_status=None,
            api_request_url="synthetic",
            commit_url="synthetic",
            raw_response_file="synthetic.json",
            raw_response_sha256="2" * 64,
        )
        for digit, user_id, login in (("a", 1, "current"), ("b", 3, "future"))
    )
    return ShaReference(
        1,
        "synthetic-v1",
        "ReactiveX/RxJava",
        "retrospective_fixed_sha_reference",
        "3" * 64,
        "4" * 64,
        "2026-12-06",
        "2026-12-06T00:00:00Z",
        ref_file,
        ref_file,
        records,
    )


@pytest.fixture
def local_config(tmp_path, monkeypatch):
    config = json.loads(Path("config/default.json").read_bytes())
    config.update(project_root=".", sha_reference_dir="reference")
    for setting in ("module_rules_path", "bot_rules_path", "identity_rules_path"):
        _write(tmp_path / config[setting], json.loads(Path(config[setting]).read_bytes()))
    archive = {
        "issues": [],
        "prs": [
            {
                "id": 11,
                "created_by": {"username": "Former", "id": 1},
                "created_at": "2012-01-01T00:00:00Z",
                "reviews": [],
                "commits": [],
                "comments": [
                    _comment(21, "Bob", 2, "2013-01-01T00:00:00Z"),
                    _comment(22, "Bob", 2, CUTOFF.isoformat()),
                    _comment(23, "Future", 3, END.isoformat()),
                    _comment(24, "Current", 1, "2013-03-01T00:00:00Z"),
                ],
            }
        ],
        "commits": [
            _commit("a", "2013-01-01T00:00:00Z"),
            _commit("b", CUTOFF.isoformat()),
        ],
    }

    def write_archive():
        source = config["raw_data_path"]
        source_data = _write(tmp_path / source, archive)
        archive_data = _write(tmp_path / "archive.json", {})
        meta_data = _write(tmp_path / "metadata.json", {})
        _write(
            tmp_path / "docs/source_manifest.json",
            {
                "archive": {
                    "local_path": "archive.json",
                    "size_bytes": len(archive_data),
                    "calculated_sha256": sha256(archive_data).hexdigest(),
                },
                "verification": {
                    "metadata_path": "metadata.json",
                    "metadata_size_bytes": len(meta_data),
                    "metadata_sha256": sha256(meta_data).hexdigest(),
                },
                "extracted_files": [
                    {
                        "local_path": source,
                        "size_bytes": len(source_data),
                        "sha256": sha256(source_data).hexdigest(),
                        "role": "primary_event_source",
                    }
                ],
            },
        )

    write_archive()
    path = tmp_path / "local.json"
    _write(path, config)

    def load_reference(source, reference_dir):
        assert source == tmp_path / config["raw_data_path"]
        if reference_dir != tmp_path / "reference":
            raise ShaReferenceError("missing_file", str(reference_dir))
        return _reference()

    monkeypatch.setattr(event_provider, "load_pinned_sha_reference", load_reference)
    return load_config(path), archive, write_archive


def test_provider_preserves_archive_and_join_uses_only_cutoff_activity(local_config):
    config, _, _ = local_config
    clean = load_events(config)
    assert isinstance(clean, CleanEventBundle)
    assert len(clean.raw_comments) == 4 and len(clean.raw_commit_files) == 2
    assert clean.quality["archive"]["canonical_accounts"] == 3
    result = get_events_asof(clean, CUTOFF)
    assert isinstance(result, AsOfEventBundle)
    assert result == get_events_asof(clean, CUTOFF)
    assert len(result.comments) == len(result.contributions) == 1
    assert (
        result.comments[0]["author_id"] == result.contributions[0]["developer_id"] == "dev:current"
    )
    assert {row["developer_id"] for row in result.developers} == {"dev:bob", "dev:current"}
    assert result.quality["technical"]["excluded_at_or_after_cutoff_count"] == 1
    assert result.quality["cutoff"]["social"]["exclusions_by_reason"] == {"self_comment": 1}
    assert result.metadata.source_manifest_hash == clean.metadata.source_manifest_hash
    assert result.quality["identity_provenance"] == clean.quality["identity_provenance"]
    assert result.quality["identity_provenance"]["observed_until"] is None
    assert result.metadata.status == "partial"
    assert all(row["available_at"] is None for row in clean.identity_map)
    assert "_social_inputs" not in result.quality


def test_strict_policy_keeps_login_social_behavior_and_no_retrospective_commit_map(local_config):
    config, _, _ = local_config
    strict = load_events(
        replace(config, values=config.values | {"identity_policy": "strict_historical"})
    )
    assert not strict.identity_map
    result = get_events_asof(strict, CUTOFF)
    assert {row["author_id"] for row in result.comments} == {"dev:former"}
    assert len(result.comments) == 2 and not result.contributions
    assert result.quality["identity_provenance"]["identity_policy"] == "strict_historical"


def test_observation_after_reference_cutoff_does_not_rename_past_developers(local_config):
    config, archive, persist = local_config
    before = get_events_asof(load_events(config), CUTOFF)
    archive["prs"][0]["comments"].append(_comment(26, "LaterAlias", 1, "2015-09-01T00:00:00Z"))
    persist()
    clean = load_events(config)
    assert len(clean.raw_comments) == 5
    after = get_events_asof(clean, CUTOFF)
    assert (after.comments, after.contributions, after.developers) == (
        before.comments,
        before.contributions,
        before.developers,
    )
    assert after.quality["cutoff"] == before.quality["cutoff"]


def test_cutoff_local_shared_login_conflict_quarantines_both_accounts(local_config):
    config, archive, persist = local_config
    pr = archive["prs"][0]
    pr["comments"].extend(
        [
            _comment(26, "Shared", 101, "2015-08-07T00:00:00Z"),
            _comment(27, "shared", 102, "2015-08-08T00:00:00Z"),
        ]
    )
    persist()
    clean = load_events(config)
    boundary = datetime(2015, 8, 8, tzinfo=UTC)
    before = get_events_asof(clean, boundary)
    assert any(
        row["source_comment_id"] == 26 and row["commenter_id"] == "dev:shared"
        for row in before.comments
    )
    assert all(row["source_comment_id"] != 27 for row in before.comments)
    assert "login_account_conflicts" not in before.quality["cutoff"]["identity"]
    after = get_events_asof(clean, boundary + timedelta(days=1))
    assert all(row["source_comment_id"] not in {26, 27} for row in after.comments)
    assert all(row["developer_id"] != "dev:shared" for row in after.developers)
    conflict = after.quality["cutoff"]["identity"]["login_account_conflicts"]["shared"]
    assert conflict["github_user_ids"] == (101, 102)
    assert conflict["source_paths_by_account"] == {
        101: ("$.prs[0].comments[4].author.id",),
        102: ("$.prs[0].comments[5].author.id",),
    }
    assert [
        (r["source_comment_id"], r["source_reason"])
        for r in after.quality["social_quarantine"]
        if r["source_comment_id"] in {26, 27}
    ] == [(26, "login_account_conflict"), (27, "login_account_conflict")]
    assert get_events_asof(clean, boundary) == before


def test_late_account_cannot_take_reserved_canonical_login(local_config):
    config, archive, persist = local_config
    archive["prs"][0]["comments"].append(_comment(26, "Current", 101, "2015-08-07T00:00:00Z"))
    persist()
    result = get_events_asof(load_events(config), datetime(2015, 8, 8, tzinfo=UTC))
    conflict = result.quality["cutoff"]["identity"]["login_account_conflicts"]["current"]
    assert conflict["github_user_ids"] == (1, 101)
    assert conflict["reserved_github_user_id"] == 1
    assert any(row["author_id"] == "dev:current" for row in result.comments)
    assert all(row["source_comment_id"] != 26 for row in result.comments)


@pytest.mark.parametrize("account_id", [None, True, 0])
def test_missing_or_invalid_id_cannot_join_a_proven_account_by_login(local_config, account_id):
    config, archive, persist = local_config
    archive["prs"][0]["comments"].append(_comment(26, "Bob", account_id, "2015-08-07T00:00:00Z"))
    persist()
    result = get_events_asof(load_events(config), datetime(2015, 8, 8, tzinfo=UTC))
    row = next(row for row in result.quality["social_quarantine"] if row["source_comment_id"] == 26)
    assert row["reason"] == "unresolved_commenter"
    assert row["source_reason"] == "unverified_login_account_link"
    assert any(row["commenter_id"] == "dev:bob" for row in result.comments)


def test_late_alias_of_known_account_remains_a_canonical_self_comment(local_config):
    config, archive, persist = local_config
    archive["prs"][0]["comments"].append(_comment(26, "LaterAlias", 1, "2015-08-07T00:00:00Z"))
    persist()
    result = get_events_asof(load_events(config), datetime(2015, 8, 8, tzinfo=UTC))
    assert all(row["source_comment_id"] != 26 for row in result.comments)
    assert "login_account_conflicts" not in result.quality["cutoff"]["identity"]
    assert result.quality["cutoff"]["social"]["exclusions_by_reason"]["self_comment"] == 2


def test_target_period_is_separate_and_no_labels_are_prepared(local_config):
    config, _, _ = local_config
    clean = load_events(config)
    p = canonical_split_periods()[0]
    prepared = prepare_ml_event_inputs(clean, p)
    assert prepared.target_comments == get_target_comments(clean, CUTOFF, END)
    assert [row["created_at"] for row in prepared.target_comments] == [CUTOFF]
    assert prepared.target_comments[0]["author_id"] == "dev:current"
    assert len(prepared.context.historical_snapshot.social_edges) == 1
    assert prepared.context == build_analysis_context(clean, CUTOFF, {})
    assert prepared.observed_until is None and prepared.horizon_status == "INCOMPLETE_HORIZON"
    with pytest.raises(LabelingError, match="observed_until"):
        label_candidate_pairs(
            [("dev:bob", "dev:current")],
            prepared.target_comments,
            CUTOFF,
            END,
            prepared.observed_until,
        )


def test_conflicted_numeric_identity_does_not_use_a_sha_or_login_fallback(local_config):
    config, archive, persist = local_config
    archive["prs"][0]["comments"].append(_comment(25, "Former", 77, "2013-05-01T00:00:00Z"))
    persist()
    clean = load_events(config)
    assert clean.identity_map[0]["status"] == "conflict"
    assert clean.quality["archive"]["technical_identity_conflicts"]
    result = get_events_asof(clean, CUTOFF)
    assert result.comments == () and result.contributions == ()
    assert result.quality["technical"]["reason_counts"] == {"identity_conflict": 1}
    assert any(row["reason"] == "unresolved_author" for row in result.quality["social_quarantine"])


@pytest.mark.parametrize("change", ["wrong_source", "missing_reference", "no_reference"])
def test_path_errors_do_not_fall_back(local_config, change):
    config, _, _ = local_config
    settings = dict(config.values)
    if change == "no_reference":
        settings.pop("sha_reference_dir")
    elif change == "missing_reference":
        settings["sha_reference_dir"] = "missing"
    else:
        settings["raw_data_path"] = "other.json"
    with pytest.raises(RawInputError) as caught:
        load_events(replace(config, values=settings))
    assert caught.value.error_code == (
        "INVALID_INPUT" if change == "wrong_source" else "MISSING_DATA"
    )
    if change != "wrong_source":
        assert isinstance(caught.value, ModuleNotReady)


@pytest.mark.parametrize("missing", [False, True])
def test_source_manifest_missing_or_mismatched_file(local_config, missing):
    config, _, _ = local_config
    source = config.resolve("raw_data_path")
    if missing:
        source.unlink()
    else:
        source.write_bytes(b"{}")
    with pytest.raises(RawInputError) as caught:
        load_events(config)
    assert caught.value.error_code == ("MISSING_DATA" if missing else "INVALID_INPUT")


@pytest.mark.parametrize(
    "cutoff", [CUTOFF.replace(tzinfo=None), CUTOFF.astimezone(timezone(timedelta(hours=3)))]
)
def test_invalid_cutoff_does_not_run_technical_provider(local_config, cutoff):
    config, _, _ = local_config
    with pytest.raises(RawInputError, match="UTC"):
        get_events_asof(load_events(config), cutoff)


@pytest.mark.parametrize(
    ("changes", "status", "rejected"),
    [
        pytest.param((), "partial", 0, id="no-commits"),
        pytest.param(([], []), "partial", 0, id="valid-empty-lists"),
        pytest.param(("missing", []), "partial", 1, id="missing-and-empty"),
        pytest.param(("missing", "valid"), "partial", 1, id="missing-and-valid"),
        pytest.param(("missing", "missing"), "unsupported", 2, id="all-missing"),
        pytest.param((None, {}), "unsupported", 2, id="invalid-collections"),
        pytest.param(([{}], [None]), "unsupported", 2, id="invalid-rows"),
        pytest.param(("missing", [None]), "unsupported", 2, id="mixed-unusable"),
    ],
)
def test_technical_source_support_preserves_social_events(local_config, changes, status, rejected):
    config, archive, persist = local_config
    archive["commits"] = archive["commits"][: len(changes)]
    for commit, value in zip(archive["commits"], changes, strict=True):
        if value == "missing":
            del commit["changes"]
        elif value != "valid":
            commit["changes"] = value
    persist()

    clean = load_events(config)
    events = get_events_asof(clean, config.cutoff)
    assert clean.metadata.status == events.metadata.status == status
    assert len(clean.raw_commit_files) == len(events.contributions) == changes.count("valid")
    assert len(clean.raw_comments) == 4
    assert {row["source_comment_id"] for row in events.comments} == {21, 22, 23}
    assert [row["source_comment_id"] for row in get_target_comments(clean, CUTOFF, END)] == [22]
    assert events.quality["archive"] == clean.quality["archive"]
    assert len(events.quality["archive"]["quarantined_rows"]) == rejected
    for bundle in (clean, events):
        assert bundle.metadata.schema_version == 3
        assert "rxjava_pr_comment_coverage_unverified" in bundle.metadata.warnings
        unavailable = "technical_changes_unavailable" in bundle.metadata.warnings
        assert unavailable == (status == "unsupported")
        assert bundle.quality["identity_provenance"]["observed_until"] is None
        assert bundle.quality["label_horizon_status"] == "INCOMPLETE_HORIZON"
    if status == "unsupported":
        assert events.quality["technical"]["coverage_complete"] is False
        assert events.quality["technical"]["deletion_validation_complete"] is False
        with pytest.raises(ValueError, match="status"):
            build_analysis_context(clean, config.cutoff, {})


def test_missing_sha_reference_keeps_both_exception_contracts(local_config):
    config, _, _ = local_config
    settings = dict(config.values)
    del settings["sha_reference_dir"]
    with pytest.raises(ModuleNotReady) as caught:
        load_events(replace(config, values=settings))
    error = caught.value
    assert isinstance(error, RawInputError)
    assert error.error_code == "MISSING_DATA"
    assert error.component == "load_events: sha_reference_dir"
    assert error.owner == "Kişi 1"
    assert str(error) == "Configure sha_reference_dir for retrospective identity."

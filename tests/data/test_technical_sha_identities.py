"""Consume the shared SHA contract without changing strict temporal evidence."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from devrescue.data.technical import resolve_technical_events

CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)
AT = CUTOFF - timedelta(days=1)
SHA_A, SHA_B = "a" * 40, "b" * 40


def identity(sha=SHA_A, **changes):
    return {
        "raw_author_key": f"commit:{sha}",
        "developer_id": "dev:alice",
        "github_user_id": 12,
        "status": "matched_retrospective",
        "identity_policy": "retrospective_sha_standardization",
        "evidence_type": "github_commit_sha_reference",
        "evidence_id": f"sha_ref:v1:{sha}",
        "available_at": None,
        "observed_on": "2026-12-06",
        "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
        "sha_reference_manifest_hash": "c" * 64,
        **changes,
    }


def event(sha=SHA_A, **changes):
    return {
        "commit_sha": sha,
        "raw_author_key": f"commit:{sha}",
        "committed_at": AT,
        "raw_path": "src/main/java/rx/Example.java",
        "change_type": "modified",
        "source_path": "$.commits[0].changes[0]",
        **changes,
    }


def resolve(rows, identities):
    rules = json.loads(Path("config/modules/rules.json").read_text(encoding="utf-8"))
    return resolve_technical_events(tuple(rows), tuple(identities), CUTOFF, rules)


def test_matching_contract_record_needs_no_historical_date_and_preserves_provenance():
    rows = [event(), event(raw_path="src/test/java/rx/ExampleTest.java")]
    ids = [identity()]
    before = deepcopy((rows, ids))
    result = resolve(rows, ids)
    assert len(result.contributions) == 1
    assert result.contributions[0]["has_main"] is result.contributions[0]["has_test"] is True
    assert result.contributions[0]["developer_id"] == "dev:alice"
    assert result.quality["identity_provenance"] == {
        "identity_policy": "retrospective_sha_standardization",
        "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
        "sha_reference_manifest_hash": "c" * 64,
        "sha_observed_on": "2026-12-06",
        "observed_until": None,
    }
    assert "caller_observed_until_unavailable" in result.metadata.warnings
    assert result.metadata.status == "partial"
    assert (rows, ids) == before


@pytest.mark.parametrize(
    "status,reason",
    [
        ("unmatched", "identity_unresolved"),
        ("conflict", "identity_conflict"),
        ("verified", "identity_not_verified"),
    ],
)
def test_non_matching_status_does_not_create_contribution(status, reason):
    result = resolve([event()], [identity(status=status, developer_id=None, github_user_id=None)])
    assert result.contributions == ()
    assert result.quality["reason_counts"] == {reason: 1}
    assert result.module_map[0]["identity_evidence_ids"] == (f"sha_ref:v1:{SHA_A}",)


def test_identity_is_not_propagated_to_another_commit():
    result = resolve([event(), event(SHA_B)], [identity()])
    assert [r["commit_sha"] for r in result.contributions] == [SHA_A]
    assert result.quality["reason_counts"]["identity_unresolved"] == 1


def test_wrong_commit_key_cannot_reassign_authorship():
    result = resolve([event(raw_author_key=f"commit:{SHA_B}")], [identity(SHA_B)])
    assert not result.contributions
    assert result.quality["reason_counts"] == {"commit_identity_key_mismatch": 1}


@pytest.mark.parametrize("at", [CUTOFF, CUTOFF + timedelta(seconds=1)])
def test_retrospective_identity_does_not_admit_future_events(at):
    result = resolve([event(committed_at=at)], [identity()])
    assert result.contributions == result.module_map == ()
    assert result.quality["excluded_at_or_after_cutoff_count"] == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"available_at": AT},
        {"sha_reference_manifest_hash": "bad"},
        {"sha_reference_version": ""},
        {"observed_on": "2026-02-30"},
        {"raw_author_key": "author:alice"},
        {"evidence_type": "email_guess"},
        {"identity_policy": "unknown"},
    ],
)
def test_invalid_policy_or_reference_is_rejected(changes):
    with pytest.raises(ValueError):
        resolve([event()], [identity(**changes)])


def test_rows_cannot_mix_reference_versions_or_hashes():
    for change in ({"sha_reference_version": "other"}, {"sha_reference_manifest_hash": "d" * 64}):
        with pytest.raises(ValueError, match="one identity policy and reference"):
            resolve([event()], [identity(), identity(SHA_B, **change)])


@pytest.mark.parametrize(
    "change",
    [
        {"github_user_id": True},
        {"github_user_id": None},
        {"github_user_id": 0},
        {"developer_id": "dev:Alice"},
        {"evidence_id": None},
    ],
)
def test_invalid_verified_account_or_evidence_remains_unresolved(change):
    result = resolve([event()], [identity(**change)])
    assert result.contributions == ()
    assert result.module_map[0]["status"] == "unresolved"


@pytest.mark.parametrize(
    "change",
    [
        {"developer_id": "dev:renamed"},
        {"github_user_id": 13},
    ],
)
def test_conflicting_canonical_accounts_are_quarantined_without_choosing_login(change):
    result = resolve([event(), event(SHA_B)], [identity(), identity(SHA_B, **change)])
    assert result.contributions == ()
    assert result.quality["reason_counts"] == {"identity_conflict": 2}


def test_strict_missing_date_still_fails_and_cutoff_evidence_stays_excluded():
    strict = identity(identity_policy="strict_historical", status="verified", available_at=None)
    with pytest.raises(ValueError, match="UTC"):
        resolve([event()], [strict])
    strict["available_at"] = CUTOFF
    assert not resolve([event()], [strict]).contributions


def test_mixed_policy_snapshot_is_not_silently_accepted():
    strict = identity(
        SHA_B, identity_policy="strict_historical", status="verified", available_at=AT
    )
    with pytest.raises(ValueError, match="one identity policy"):
        resolve([event()], [identity(), strict])


def test_reference_change_is_visible_in_run_identity_even_if_contributions_match():
    first = resolve([event()], [identity()])
    second = resolve([event()], [identity(sha_reference_manifest_hash="d" * 64)])
    assert first.contributions == second.contributions
    assert first.metadata.run_id != second.metadata.run_id

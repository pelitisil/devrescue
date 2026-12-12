from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from devrescue.data.canonical_identity import (
    REFERENCE_CUTOFF,
    build_canonical_identity_dictionary,
)
from devrescue.data.identity import build_identity_snapshot, collect_direct_login_evidence
from devrescue.data.raw_io import CommenterObservation, RawInput, SourceAccountId
from devrescue.data.sha_reference import ReferenceFile, ShaAccountRecord, ShaReference

EARLY = datetime(2014, 1, 1, tzinfo=UTC)
LATE = datetime(2015, 1, 1, tzinfo=UTC)


def _social(account, login, index=0, event_at=EARLY, *, claimed_path=None):
    path = f"$.prs[0].comments[{index}]"
    return CommenterObservation(
        index + 1,
        f"login:{login}",
        event_at,
        path,
        SourceAccountId(account, claimed_path or f"{path}.author.id", "valid"),
    )


def _raw(*rows):
    return RawInput(Path("synthetic.json"), (), (), (), {}, (), commenters=rows)


def _sha(account, login, index=1):
    sha = f"{index:040x}"
    return ShaAccountRecord(
        f"commit:{sha}",
        sha,
        account,
        login,
        "matched" if account is not None else "unmatched",
        "synthetic",
        "github_commit_author_account",
        "2026-12-06",
        None,
        "2026-12-06T00:00:00Z",
        "observation_date_and_batch_record_time_only",
        None,
        "success",
        None,
        "request",
        "commit",
        f"page_{index}.json",
        "d" * 64,
    )


def _reference(*records):
    artifact = ReferenceFile(1, "a" * 64)
    return ShaReference(
        1,
        "synthetic-version",
        "ReactiveX/RxJava",
        "retrospective_fixed_sha_reference",
        "b" * 64,
        "c" * 64,
        "2026-12-06",
        "2026-12-06T00:00:00Z",
        artifact,
        artifact,
        records,
    )


def test_social_latest_login_then_alphabetical_tie_with_sha_secondary():
    first = _social(1, "Aardvark")
    late_z = _social(1, "Zulu", 1, LATE)
    late_b = _social(1, "Beta", 2, LATE)
    social_only = _social(2, "SOLO", 3)
    sha = _sha(1, "Elsewhere")
    base = build_canonical_identity_dictionary(
        _raw(first, late_z, late_b, social_only), _reference(sha)
    )
    assert base == build_canonical_identity_dictionary(
        _raw(social_only, late_b, late_z, first), _reference(sha)
    )
    selected = base.accounts[1]
    assert selected.developer_id == "dev:beta"
    assert selected.social_logins == ("aardvark", "beta", "zulu")
    assert {r.original_login for r in selected.social_observations} == {"Aardvark", "Beta", "Zulu"}
    assert (selected.sha_login, selected.sha_records) == ("Elsewhere", (sha,))
    assert base.accounts[2].developer_id == "dev:solo"
    assert base.accounts[2].sha_records == ()


@pytest.mark.parametrize(
    ("user_id", "login", "status", "expected"),
    [
        (True, "bad login", "matched", "integer GitHub account ID"),
        ("42", "Alice", "matched", "integer GitHub account ID"),
        (42.0, "Alice", "matched", "integer GitHub account ID"),
        (0, "Alice", "matched", "integer GitHub account ID"),
        (-1, "Alice", "matched", "integer GitHub account ID"),
        (None, "Alice", "matched", "integer GitHub account ID"),
        (42, "bad login", "matched", "valid GitHub login"),
        (42, None, "matched", "valid GitHub login"),
        (42, "Alice", "unmatched", "Inconsistent SHA account status"),
        (None, "Alice", "unmatched", "Inconsistent SHA account status"),
        (None, None, "conflict", "Inconsistent SHA account status"),
    ],
)
def test_canonical_builder_rejects_direct_malformed_sha_accounts(user_id, login, status, expected):
    record = replace(_sha(user_id, login), status=status)
    with pytest.raises(ValueError, match=expected):
        build_canonical_identity_dictionary(_raw(), _reference(record))


def test_sha_only_fallback_and_frozen_provenance():
    ref = _reference(_sha(4, "SHA-Only"), _sha(None, None, 2))
    dictionary = build_canonical_identity_dictionary(_raw(), ref)
    assert tuple(dictionary.accounts) == (4,)
    account = dictionary.accounts[4]
    assert (account.developer_id, account.selection_reason) == ("dev:sha-only", "sha_only_login")
    assert account.identity_status == "matched_retrospective"
    assert (dictionary.identity_policy, dictionary.reference_cutoff) == (
        "retrospective_sha_standardization",
        REFERENCE_CUTOFF,
    )
    assert dictionary.sha_reference_version == ref.version
    assert dictionary.sha_reference_manifest_hash == ref.manifest_sha256
    assert dictionary.sha_observed_on == ref.observed_on
    assert not hasattr(dictionary, "observed_until") and not hasattr(account, "available_at")
    with pytest.raises(TypeError):
        dictionary.accounts[5] = account


@pytest.mark.parametrize("cross_source", [False, True])
def test_same_login_different_ids_is_quarantined_even_with_sha_fallback(cross_source):
    first = _social(1, "Shared")
    rows = (first,) if cross_source else (first, _social(2, "SHARED", 1))
    sha = _sha(2, "SHARED" if cross_source else "other", 2)
    result = build_canonical_identity_dictionary(_raw(*rows), _reference(_sha(1, "fallback"), sha))
    one, two = result.accounts.values()
    assert one.conflicts == two.conflicts
    (conflict,) = one.conflicts
    assert conflict.reason_code == "login_linked_to_multiple_accounts"
    assert conflict.github_user_ids == (1, 2) and conflict.logins == ("shared",)
    assert conflict.social_observations[0].source_path == "$.prs[0].comments[0].author.id"
    assert conflict.sha_records == ((sha,) if cross_source else ())
    assert all(a.identity_status == "conflict" and a.developer_id is None for a in (one, two))


@pytest.mark.parametrize("other_id", [1, 2])
def test_incompatible_claims_at_same_path_are_not_aliases(other_id):
    first = _social(1, "first")
    other = _social(other_id, "second")
    result = build_canonical_identity_dictionary(_raw(first, other), _reference())
    assert all(a.developer_id is None for a in result.accounts.values())
    conflict = result.accounts[1].conflicts[0]
    assert conflict.reason_code == "conflicting_source_path"
    assert conflict.logins == ("first", "second")
    assert len(conflict.social_observations) == 2


def test_unusable_social_account_does_not_fall_back_to_sha():
    invalid_login = _social(1, "bad login")
    invalid_id = _social(True, "unused", 1)
    invalid_path = _social(3, "wrong-path", 2, claimed_path="$.prs[0].created_by.id")
    ref = _reference(_sha(1, "fallback"))
    result = build_canonical_identity_dictionary(_raw(invalid_login, invalid_id, invalid_path), ref)
    assert tuple(result.accounts) == (1,)
    assert result.accounts[1].identity_status == "unmatched"
    assert result.accounts[1].developer_id is None
    assert {row.original_login for row in result.social_diagnostics} == {
        "bad login",
        "unused",
        "wrong-path",
    }


def test_cutoff_and_fixed_names_do_not_change_elapsed_activity_or_strict_snapshot():
    early = _social(1, "old")
    newer = _social(1, "chosen", 1, LATE)
    at = _social(1, "at", 2, REFERENCE_CUTOFF)
    after = _social(1, "after", 3, REFERENCE_CUTOFF + timedelta(days=1))
    undated = _social(1, "undated", 4, EARLY.replace(tzinfo=None))
    raw = _raw(early, newer, at, after)
    cutoff = EARLY + timedelta(days=1)
    strict_before = build_identity_snapshot(collect_direct_login_evidence(raw), cutoff)
    sha_only = _sha(2, "inactive")
    ref = _reference(sha_only)
    result = build_canonical_identity_dictionary(raw, ref)
    assert result == build_canonical_identity_dictionary(_raw(early, newer), ref)
    with_undated = build_canonical_identity_dictionary(
        replace(raw, commenters=(*raw.commenters, undated)), ref
    )
    assert with_undated.accounts == result.accounts
    assert [row.original_login for row in with_undated.social_diagnostics] == ["undated"]
    for end in (cutoff, REFERENCE_CUTOFF):
        active_ids = {row.github_account_id.value for row in raw.commenters if row.created_at < end}
        assert {result.accounts[account].developer_id for account in active_ids} == {"dev:chosen"}
    assert result.accounts[2].developer_id == "dev:inactive"
    assert build_identity_snapshot(collect_direct_login_evidence(raw), cutoff) == strict_before
    assert [row.developer_id for row in strict_before.resolutions] == ["dev:old"]

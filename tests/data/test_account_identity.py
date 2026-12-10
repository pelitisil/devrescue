from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from contracts.types import GraphSnapshot, Metadata
from devrescue.data.account_identity import build_social_account_profile
from devrescue.data.identity import build_identity_snapshot, collect_direct_login_evidence
from devrescue.data.raw_io import CommenterObservation, PullRequestOwner, RawInput, SourceAccountId
from devrescue.data.technical import resolve_technical_events
from devrescue.ml.candidates import generate_candidates

BEFORE = datetime(2015, 1, 1, tzinfo=UTC)
CUTOFF = datetime(2015, 8, 1, tzinfo=UTC)
OWNER = "$.prs[0].created_by"
COMMENT = "$.prs[0].comments[0]"


def _raw(*commenters, owner_id=12):
    return RawInput(
        source=Path("synthetic.json"),
        comments=(),
        commit_file_inputs=(),
        pr_commit_links=(),
        observed_counts={},
        quarantine=(),
        pr_owners=(
            PullRequestOwner(
                "1", "login:Alice", BEFORE, OWNER, SourceAccountId(owner_id, f"{OWNER}.id", "valid")
            ),
        ),
        commenters=commenters,
    )


def _comment(login, account_id, *, index=0, event_at=BEFORE):
    path = f"$.prs[0].comments[{index}]"
    return CommenterObservation(
        index + 1,
        f"login:{login}",
        event_at,
        path,
        SourceAccountId(account_id, f"{path}.author.id", "valid"),
    )


def test_same_account_preserves_aliases_case_and_distinct_provenance():
    same = _comment("Alice", 12)
    case = _comment("ALICE", 12, index=1)
    alias = _comment("Alias", 12, index=2)
    profile = build_social_account_profile(_raw(same, case, alias, same))
    (account,) = profile.accounts
    assert account.github_account_id == 12
    assert account.normalized_logins == ("alias", "alice")
    assert {
        (row.original_login, row.normalized_login, row.source_kind, row.source_path)
        for row in account.observations
    } == {
        ("Alice", "alice", "pr_owner", f"{OWNER}.id"),
        ("Alice", "alice", "commenter", f"{COMMENT}.author.id"),
        ("ALICE", "alice", "commenter", "$.prs[0].comments[1].author.id"),
        ("Alias", "alias", "commenter", "$.prs[0].comments[2].author.id"),
    }
    assert len(profile.observations) == 4
    assert profile.conflicts == ()


def test_shared_login_reports_all_evidence_without_merging_accounts():
    shared = _comment("ALICE", 13)
    alias = _comment("Other", 13, index=1)
    first = build_social_account_profile(_raw(shared, alias))
    assert first == build_social_account_profile(_raw(alias, shared))
    assert [group.github_account_id for group in first.accounts] == [12, 13]
    assert [group.normalized_logins for group in first.accounts] == [("alice",), ("alice", "other")]
    (conflict,) = first.conflicts
    assert (conflict.normalized_login, conflict.github_account_ids) == ("alice", (12, 13))
    assert {row.source_path for row in conflict.observations} == {
        f"{OWNER}.id",
        f"{COMMENT}.author.id",
    }


@pytest.mark.parametrize(
    ("status", "value", "expected"),
    [
        ("missing", None, "missing"),
        ("null", None, "null"),
        ("invalid", None, "invalid"),
        ("valid", True, "invalid"),
        ("valid", 12.0, "invalid"),
        ("valid", "12", "invalid"),
        ("valid", 0, "invalid"),
        ("valid", -12, "invalid"),
        ("valid", None, "invalid"),
        ("missing", 12, "invalid"),
        ("null", 12, "invalid"),
        ("invalid", 12, "invalid"),
    ],
)
def test_id_status_and_value_are_checked_together(status, value, expected):
    row = replace(
        _comment("Bob", 12),
        github_account_id=SourceAccountId(value, f"{COMMENT}.author.id", status),
    )
    profile = build_social_account_profile(_raw(row))
    (commenter,) = (item for item in profile.observations if item.source_kind == "commenter")
    assert (commenter.id_status, commenter.github_account_id) == (expected, None)
    assert (commenter.original_login, commenter.source_path) == ("Bob", f"{COMMENT}.author.id")
    assert len(profile.accounts[0].observations) == 1


@pytest.mark.parametrize(
    ("source_kind", "claimed_path", "valid"),
    [
        ("commenter", f"{OWNER}.id", False),
        ("pr_owner", f"{COMMENT}.author.id", False),
        ("pr_owner", "$.prs[1].created_by.id", False),
        ("commenter", "$.prs[1].comments[0].author.id", False),
        ("commenter", "$.prs[0].comments[1].author.id", False),
        ("commenter", "", False),
        ("commenter", None, False),
        ("commenter", ["not", "a", "path"], False),
        ("commenter", f"{COMMENT}.author.id", True),
        ("pr_owner", f"{OWNER}.id", True),
    ],
)
def test_account_id_requires_exact_source_path(source_kind, claimed_path, valid):
    raw = _raw(_comment("Bob", 42), owner_id=43)
    collection = "commenters" if source_kind == "commenter" else "pr_owners"
    (original,) = getattr(raw, collection)
    account = replace(original.github_account_id, source_path=claimed_path)
    altered = replace(raw, **{collection: (replace(original, github_account_id=account),)})

    profile = build_social_account_profile(altered)
    (row,) = (item for item in profile.observations if item.source_kind == source_kind)
    assert row.source_path == (
        claimed_path if isinstance(claimed_path, str) else original.github_account_id.source_path
    )
    assert (row.id_status, row.github_account_id) == (
        ("valid", account.value) if valid else ("invalid", None)
    )
    expected_ids = {42, 43} if valid else {42, 43} - {account.value}
    assert {group.github_account_id for group in profile.accounts} == expected_ids
    assert build_identity_snapshot(collect_direct_login_evidence(altered), CUTOFF) == (
        build_identity_snapshot(collect_direct_login_evidence(raw), CUTOFF)
    )


def test_legacy_record_and_invalid_login_remain_diagnostic():
    legacy = replace(_comment("Bob", 13), github_account_id=None)
    invalid = _comment("bad login", 14, index=1)
    profile = build_social_account_profile(_raw(legacy, invalid))
    first, second = (row for row in profile.observations if row.source_kind == "commenter")
    assert (first.id_status, first.source_path) == ("missing", f"{COMMENT}.author.id")
    assert second.original_login == "bad login" and second.normalized_login is None
    assert profile.accounts[1].normalized_logins == ()


def test_cutoff_uses_event_time_without_historical_identity_evidence():
    early = _comment("Before", 13)
    at = _comment("At", 13, index=1, event_at=CUTOFF)
    later = _comment("After", 13, index=2, event_at=CUTOFF + timedelta(days=1))
    undated = _comment("Unknown", 14, index=3, event_at=BEFORE.replace(tzinfo=None))
    raw = _raw(at, undated, later, early)
    offset = timezone(timedelta(hours=3))
    profile = build_social_account_profile(raw, cutoff=CUTOFF.astimezone(offset))
    assert profile == build_social_account_profile(_raw(early), cutoff=CUTOFF)
    assert profile.cutoff == CUTOFF
    archive = build_social_account_profile(raw)
    assert len(archive.observations) == 5
    assert (
        next(row for row in archive.observations if row.original_login == "Unknown").event_at
        is None
    )
    assert not any(
        hasattr(row, "available_at") or hasattr(row, "historical_available_at")
        for row in archive.observations
    )


@pytest.mark.parametrize("cutoff", [CUTOFF.replace(tzinfo=None), "2015-08-01"])
def test_invalid_cutoff_is_rejected(cutoff):
    with pytest.raises(ValueError, match="timezone-aware"):
        build_social_account_profile(_raw(), cutoff=cutoff)


def test_profile_does_not_change_strict_technical_or_ml_inputs():
    raw = _raw(_comment("Alias", 12))
    evidence = collect_direct_login_evidence(raw)
    strict = build_identity_snapshot(evidence, CUTOFF)
    nodes = tuple(row.developer_id for row in strict.resolutions)
    graph = GraphSnapshot(
        metadata=Metadata(
            run_id="synthetic",
            source_manifest_hash="",
            config_hash="",
            purpose="ml",
            status="ok",
            analysis_cutoff=CUTOFF,
            window_end=CUTOFF,
            window_start=datetime(2015, 2, 1, tzinfo=UTC),
        ),
        social_nodes=nodes,
        social_edges=(),
        technical_developers=(),
        modules=(),
        technical_edges=(),
    )
    technical = resolve_technical_events((), (), CUTOFF, {})
    profile = build_social_account_profile(raw, cutoff=CUTOFF)
    assert profile.accounts[0].normalized_logins == ("alias", "alice")
    assert collect_direct_login_evidence(raw) == evidence
    assert build_identity_snapshot(evidence, CUTOFF) == strict
    assert generate_candidates(graph, ()) == [("dev:alias", "dev:alice")]
    assert generate_candidates(graph, (("dev:alias", "dev:alice"),)) == []
    assert resolve_technical_events((), (), CUTOFF, {}) == technical

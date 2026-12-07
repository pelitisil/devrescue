import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from devrescue.data.identity import (
    IdentityEvidence,
    build_identity_snapshot,
    collect_commit_identity_candidates,
    collect_direct_login_evidence,
    collect_undated_rejections,
)
from devrescue.data.raw_io import CommitAuthor, PullRequestCommitLink, read_raw_input

CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)
BEFORE = CUTOFF - timedelta(seconds=1)


def test_social_evidence_uses_each_event_time_and_keeps_uncommented_owner(tmp_path):
    source = tmp_path / "source.json"
    source.write_text(json.dumps({
        "commits": [], "issues": [],
        "prs": [
            {
                "id": 10, "created_by": {"username": "Alice"},
                "created_at": "2015-08-05T02:00:00+02:00", "commits": [], "reviews": [],
                "comments": [{
                    "id": 25, "author": {"username": "ALICE"},
                    "created_at": "2015-08-05T14:00:00+02:00",
                }],
            },
            {
                "id": 11, "created_by": {"username": "BOb"},
                "created_at": "2015-08-05T00:00:00Z", "commits": [], "reviews": [],
                "comments": [],
            },
        ],
    }), encoding="utf-8")

    evidence = collect_direct_login_evidence(read_raw_input(source))
    by_id = {row.evidence_id: row for row in evidence}
    assert set(by_id) == {"pr:10:owner", "pr:11:owner", "issue_comment:25:author"}
    assert by_id["pr:10:owner"] == IdentityEvidence(
        "login:Alice", "dev:alice", "direct_login", "pr:10:owner",
        datetime(2015, 8, 5, tzinfo=UTC), "$.prs[0].created_by",
    )
    assert by_id["issue_comment:25:author"] == IdentityEvidence(
        "login:ALICE", "dev:alice", "direct_login", "issue_comment:25:author",
        datetime(2015, 8, 5, 12, tzinfo=UTC), "$.prs[0].comments[0]",
    )
    alice, bob = build_identity_snapshot(evidence, CUTOFF).resolutions
    assert (alice.raw_author_key, alice.developer_id, len(alice.evidence)) == (
        "login:alice", "dev:alice", 2
    )
    assert bob.developer_id == "dev:bob"


@pytest.fixture
def evidence():
    return IdentityEvidence("git:author", "dev:alice", "verified_link", "e1", BEFORE, "$.a")


def test_support_and_conflict_are_deterministic(evidence):
    support = replace(evidence, evidence_id="e2", source_path="$.b")
    agreed = build_identity_snapshot([support, evidence, evidence], CUTOFF)
    assert agreed.resolutions[0].developer_id == "dev:alice"
    assert agreed.resolutions[0].evidence == (evidence, support)

    other = replace(support, developer_id="dev:bob")
    conflict = build_identity_snapshot([other, evidence], CUTOFF)
    assert conflict == build_identity_snapshot([evidence, other], CUTOFF)
    (resolution,) = conflict.resolutions
    assert resolution.quarantined
    assert resolution.developer_id is None
    assert resolution.evidence == (evidence, other)


@pytest.mark.parametrize(("fields", "reason"), [
    ({"evidence_id": None}, "missing_evidence_id"),
    ({"evidence_id": " "}, "missing_evidence_id"),
    ({"available_at": None}, "missing_available_at"),
    ({"available_at": datetime(2015, 8, 5)}, "invalid_available_at"),
    ({"available_at": "not a timestamp"}, "invalid_available_at"),
])
def test_invalid_evidence_is_excluded(evidence, fields, reason):
    bad = replace(evidence, **fields)
    result = build_identity_snapshot([bad], CUTOFF)
    assert result.resolutions == ()
    if "available_at" in fields:
        assert result.rejected == ()
        rejections = collect_undated_rejections([bad])
    else:
        rejections = result.rejected
    assert [(row.source_path, row.reason) for row in rejections] == [("$.a", reason)]


@pytest.mark.parametrize("instant", [CUTOFF, CUTOFF + timedelta(seconds=1)])
def test_cutoff_excludes_conflicts_without_changing_snapshot(evidence, instant):
    baseline = build_identity_snapshot([evidence], CUTOFF)
    later = replace(evidence, evidence_id="later", developer_id="dev:bob", available_at=instant)
    assert baseline.resolutions[0].evidence == (evidence,)
    assert build_identity_snapshot([later, evidence], CUTOFF) == baseline
    assert build_identity_snapshot([later], CUTOFF).resolutions == ()


def test_unzoned_cutoff_is_rejected(evidence):
    with pytest.raises(ValueError, match="timezone-aware"):
        build_identity_snapshot([evidence], CUTOFF.replace(tzinfo=None))


def test_commit_membership_and_single_author_remain_diagnostic():
    first = CommitAuthor("sha1", "Same Name", "first@example.invalid", "$.first")
    second = replace(first, commit_sha="sha2", author_email="second@example.invalid")
    a = PullRequestCommitLink(
        "1", "login:SomeoneElse", "sha1", first.author_name, first.author_email, "$.a",
        "single_author",
    )
    b = replace(a, pr_id="2", source_path="$.b", pr_commit_list_status="multiple_authors")
    c = replace(b, commit_sha="sha2", author_email=second.author_email, source_path="$.c")
    bad = replace(c, pr_id="3", author_email="different@example.invalid", source_path="$.bad")

    candidates = collect_commit_identity_candidates([first, second], [bad, c, b, a])
    assert [(row.commit_sha, row.pr_id, row.single_raw_author_pr) for row in candidates] == [
        ("sha1", "1", True), ("sha1", "2", False), ("sha2", "2", False),
    ]
    assert candidates[0].pr_owner_key == "login:SomeoneElse"
    assert candidates == collect_commit_identity_candidates([second, first], [a, b, c, bad])
    assert build_identity_snapshot([], CUTOFF).resolutions == ()


def test_commit_without_file_changes_keeps_membership_candidate(tmp_path):
    source = tmp_path / "source.json"
    author = {
        "commit_hash": "sha1",
        "author_name": "Synthetic Author",
        "author_email": "author@example.invalid",
    }
    source.write_text(json.dumps({
        "issues": [],
        "commits": [{**author, "committer_date": BEFORE.isoformat(), "changes": []}],
        "prs": [{
            "id": 1, "created_by": {"username": "Owner"}, "created_at": BEFORE.isoformat(),
            "comments": [], "reviews": [], "commits": [author],
        }],
    }), encoding="utf-8")

    raw = read_raw_input(source)
    assert raw.commit_file_inputs == ()
    (candidate,) = collect_commit_identity_candidates(raw.commit_authors, raw.pr_commit_links)
    assert candidate.commit_sha == "sha1"
    assert candidate.single_raw_author_pr
    snapshot = build_identity_snapshot(collect_direct_login_evidence(raw), CUTOFF)
    assert [row.raw_author_key for row in snapshot.resolutions] == ["login:owner"]


def test_duplicate_evidence_counts_once_with_all_source_paths(evidence):
    duplicate = replace(evidence, source_path="$.b")
    result = build_identity_snapshot([duplicate, evidence], CUTOFF)
    (resolution,) = result.resolutions
    (item,) = resolution.evidence
    assert item.source_paths == ("$.a", "$.b")
    assert result == build_identity_snapshot([evidence, duplicate], CUTOFF)


@pytest.mark.parametrize("change", [
    {"raw_author_key": "git:other"},
    {"developer_id": "dev:other"},
    {"available_at": BEFORE - timedelta(seconds=1)},
])
def test_conflicting_evidence_id_rejects_all_versions(evidence, change):
    other = replace(evidence, source_path="$.b", **change)
    result = build_identity_snapshot([other, evidence], CUTOFF)
    assert not result.resolutions
    assert [(row.source_path, row.reason) for row in result.rejected] == [
        ("$.a", "conflicting_evidence_id"), ("$.b", "conflicting_evidence_id")
    ]
    assert result == build_identity_snapshot([evidence, other], CUTOFF)


def test_future_and_undated_evidence_leave_entire_snapshot_unchanged(evidence):
    baseline = build_identity_snapshot([evidence], CUTOFF)
    future_support = replace(evidence, available_at=CUTOFF, source_path="$.future")
    future_conflict = replace(future_support, developer_id="dev:other")
    undated = replace(evidence, available_at=None, source_path="$.undated")
    bad_time = replace(evidence, available_at=CUTOFF.replace(tzinfo=None), source_path="$.naive")
    offset = timezone(timedelta(hours=3))
    rows = [
        future_support, future_conflict, undated, bad_time,
        replace(evidence, available_at=BEFORE.astimezone(offset)),
    ]
    assert build_identity_snapshot(rows, CUTOFF.astimezone(offset)) == baseline
    assert build_identity_snapshot(reversed(rows), CUTOFF) == baseline
    assert {row.reason for row in collect_undated_rejections(rows)} == {
        "missing_available_at", "invalid_available_at"
    }


def test_invalid_login_key_does_not_resolve(evidence):
    bad = replace(evidence, raw_author_key="login:bad login", developer_id="dev:bad login")
    result = build_identity_snapshot([bad], CUTOFF)
    assert result.resolutions == ()
    assert [row.reason for row in result.rejected] == ["invalid_login"]


@pytest.mark.parametrize("owner", [None, "bad login", "", 123])
def test_invalid_pr_owner_keeps_commenter_evidence_but_quarantines_social_event(tmp_path, owner):
    source = tmp_path / "source.json"
    pr = {
        "id": 1, "created_at": BEFORE.isoformat(), "reviews": [], "commits": [],
        "comments": [{
            "id": 2, "created_at": BEFORE.isoformat(), "author": {"username": "Ghost"}
        }, {
            "id": 3, "created_at": BEFORE.isoformat(), "author": {"username": "bad login"}
        }],
    }
    if owner is not None:
        pr["created_by"] = {"username": owner}
    source.write_text(json.dumps({"issues": [], "commits": [], "prs": [pr]}), encoding="utf-8")

    raw = read_raw_input(source)
    assert raw.comments == ()
    assert raw.comment_counts == {"observed": 2, "extracted": 0, "excluded": 2, "quarantined": 2}
    assert [row.source_comment_id for row in raw.quarantine] == [2, 3]
    evidence = collect_direct_login_evidence(raw)
    assert [x.developer_id for x in evidence] == ["dev:ghost"]
    assert [x.source_path for x in evidence] == ["$.prs[0].comments[0]"]


def test_commit_list_status_distinguishes_incomplete_empty_and_complete(tmp_path):
    source = tmp_path / "source.json"
    author = {"commit_hash": "sha1", "author_name": "Author", "author_email": "a@example.invalid"}
    other = {**author, "commit_hash": "sha2", "author_email": "b@example.invalid"}
    common = {
        "created_by": {"username": "Owner"}, "created_at": BEFORE.isoformat(),
        "reviews": [], "comments": [],
    }
    source.write_text(json.dumps({
        "issues": [],
        "commits": [{**row, "committer_date": BEFORE.isoformat(), "changes": []}
                    for row in (author, other)],
        "prs": [
            {**common, "id": 1, "commits": [author, {"commit_hash": "missing-author"}, {}]},
            {**common, "id": 2, "commits": []},
            {**common, "id": 3, "commits": [author]},
            {**common, "id": 4, "commits": [author, other]},
            {**common, "id": 5},
            {**common, "id": 6, "commits": {}},
        ],
    }), encoding="utf-8")
    raw = read_raw_input(source)
    assert [status for _, status in raw.pr_commit_list_statuses] == [
        "incomplete", "empty", "single_author", "multiple_authors", "incomplete", "incomplete",
    ]
    candidates = collect_commit_identity_candidates(raw.commit_authors, raw.pr_commit_links)
    assert {row.pr_id: row.single_raw_author_pr for row in candidates} == {
        "1": False, "3": True, "4": False,
    }

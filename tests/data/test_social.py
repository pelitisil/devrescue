import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from devrescue.data import asof
from devrescue.data.asof import prepare_social_asof, prepare_social_from_raw
from devrescue.data.identity import (
    IdentityEvidence,
    build_identity_snapshot,
    collect_direct_login_evidence,
)
from devrescue.data.quality import summarize_archive_quality, summarize_cutoff_quality
from devrescue.data.raw_io import RawComment, RawInput, read_raw_input
from devrescue.data.social import clean_pr_comments

CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)
BEFORE = CUTOFF - timedelta(days=1)
BOT = "cloudbees-pull-request-builder"


def _comment(source_id=1, *, commenter="alice", author="bob", index=0):
    return RawComment(
        f"issue_comment:{source_id}", "23", f"login:{commenter}", f"login:{author}",
        BEFORE, "issue_comment", source_id, f"$.prs[0].comments[{index}]",
    )


def _input(*comments):
    return RawInput(
        source=Path("synthetic.json"), comments=comments, commit_file_inputs=(),
        pr_commit_links=(), observed_counts={"pr_comments": len(comments)}, quarantine=(),
    )


def _evidence(login):
    return IdentityEvidence(
        f"login:{login}", f"dev:{login}", "direct_login", f"synthetic:{login}",
        BEFORE, f"$.synthetic.{login}",
    )


def _snapshot(*extra):
    return build_identity_snapshot(
        [*map(_evidence, ("alice", "bob", BOT, "ghost", "ordinary[bot]")), *extra],
        CUTOFF,
    )


def test_clean_event_preserves_direction_source_and_utc():
    row = _comment(commenter="ALICE", author="Bob")
    result = clean_pr_comments(_input(row), _snapshot())
    (event,) = result.comments
    assert (event.commenter_id, event.author_id) == ("dev:alice", "dev:bob")
    assert (event.event_id, event.source_comment_id, event.source_path, event.pr_id) == (
        row.event_id, row.source_comment_id, row.source_path, row.pr_id,
    )
    assert event.created_at == BEFORE and event.created_at.tzinfo is UTC
    assert event.comment_kind == "issue_comment"
    assert result.exclusions == ()


def test_comments_between_same_pair_remain_separate():
    result = clean_pr_comments(_input(_comment(), _comment(2, index=1)), _snapshot())
    assert [event.source_comment_id for event in result.comments] == [1, 2]
    assert {(event.commenter_id, event.author_id) for event in result.comments} == {
        ("dev:alice", "dev:bob")
    }


@pytest.mark.parametrize(("commenter", "author", "reason", "quarantined"), [
    ("alice", "ALICE", "self_comment", False),
    (BOT, "bob", "bot", False),
    ("alice", BOT, "bot", False),
    ("ghost", "bob", "ghost", False),
    ("alice", "ghost", "ghost", False),
    ("unknown", "bob", "unresolved_commenter", True),
    ("bad login", "bob", "unresolved_commenter", True),
    ("alice", "unknown", "unresolved_author", True),
    ("alice", "bad login", "unresolved_author", True),
])
def test_excludes_only_one_primary_reason(commenter, author, reason, quarantined):
    result = clean_pr_comments(_input(_comment(commenter=commenter, author=author)), _snapshot())
    assert result.comments == ()
    assert result.reason_counts == {reason: 1}
    assert bool(result.quarantine) is quarantined


def test_bot_like_name_is_not_an_exclusion_rule():
    result = clean_pr_comments(_input(_comment(commenter="ordinary[bot]")), _snapshot())
    assert result.clean_comment_count == 1


def test_duplicate_uses_source_id_and_keeps_one_deterministic_provenance():
    first = _comment()
    second = _comment(commenter="ALICE", index=1)
    result = clean_pr_comments(_input(second, first), _snapshot())
    assert result.comments[0].source_path == first.source_path
    assert result.exclusions[0].source_path == second.source_path
    assert result.reason_counts == {"duplicate": 1}
    assert result == clean_pr_comments(_input(first, second), _snapshot())


@pytest.mark.parametrize("change", [
    {"raw_author_key": "login:ghost"},
    {"raw_commenter_key": "login:bob"},
    {"pr_id": "different-pr"},
    {"created_at": BEFORE + timedelta(seconds=1)},
])
def test_conflicting_duplicates_go_to_quarantine(change):
    rows = (_comment(), replace(_comment(index=1), **change))
    result = clean_pr_comments(_input(*rows), _snapshot())
    assert not result.comments
    assert result.reason_counts == {"conflicting_duplicate": 2}
    assert {row.source_path for row in result.quarantine} == {x.source_path for x in rows}
    assert result == clean_pr_comments(_input(*reversed(rows)), _snapshot())


@pytest.mark.parametrize("time", [CUTOFF, CUTOFF + timedelta(seconds=1)])
def test_future_duplicate_cannot_change_past_event(time):
    original = _comment()
    future = replace(_comment(author="ghost", index=1), created_at=time)
    baseline = clean_pr_comments(_input(original), _snapshot())
    result = clean_pr_comments(_input(original, future), _snapshot())
    assert result.comments == baseline.comments
    assert result.reason_counts == {"at_or_after_cutoff": 1}


def test_future_identity_cannot_resolve_or_change_past_comment():
    row = _comment(commenter="unknown")
    future = replace(_evidence("unknown"), available_at=CUTOFF + timedelta(seconds=1))
    conflict = replace(_evidence("alice"), developer_id="dev:other", available_at=CUTOFF)
    assert clean_pr_comments(_input(row), _snapshot(future)) == clean_pr_comments(
        _input(row), _snapshot()
    )
    valid = _input(_comment())
    assert clean_pr_comments(valid, _snapshot(conflict)) == clean_pr_comments(valid, _snapshot())


@pytest.mark.parametrize("kind", ["review", "issue_only"])
def test_unsupported_event_types_are_excluded(kind):
    result = clean_pr_comments(_input(replace(_comment(), comment_kind=kind)), _snapshot())
    assert result.comments == ()
    assert result.reason_counts == {"unsupported_comment_kind": 1}


def test_empty_input_is_valid():
    result = clean_pr_comments(_input(), build_identity_snapshot([], CUTOFF))
    assert result.raw_comment_count == result.clean_comment_count == 0
    assert result.reason_counts == {}
    assert result.quarantine == ()


def test_aware_time_is_normalized_and_naive_time_is_quarantined():
    offset = timezone(timedelta(hours=3))
    good = replace(_comment(), created_at=BEFORE.astimezone(offset))
    bad = replace(_comment(2, index=1), created_at=BEFORE.replace(tzinfo=None))
    result = clean_pr_comments(_input(good, bad), _snapshot())
    assert result.comments[0].created_at.tzinfo is UTC
    assert result.reason_counts == {"invalid_comment": 1}
    assert result.quarantine[0].source_path == bad.source_path


def test_primary_reasons_balance_even_with_overlapping_exclusions():
    rows = (
        _comment(),
        _comment(2, commenter=BOT, author=BOT, index=1),
        _comment(2, commenter=BOT, author=BOT, index=2),
        _comment(3, commenter=BOT, author="ghost", index=3),
        _comment(4, commenter="ghost", author="ghost", index=4),
    )
    result = clean_pr_comments(_input(*rows), _snapshot())
    assert result.reason_counts == {"bot": 2, "duplicate": 1, "ghost": 1}
    assert result.clean_comment_count + sum(result.reason_counts.values()) == result.raw_comment_count
    assert result == clean_pr_comments(_input(*reversed(rows)), _snapshot())


def test_raw_quarantine_is_counted_once_when_owner_is_missing(tmp_path):
    path = tmp_path / "source.json"
    path.write_text(json.dumps({
        "issues": [], "commits": [],
        "prs": [{
            "id": 23, "created_at": BEFORE.isoformat(), "commits": [], "reviews": [],
            "comments": [{"id": 1, "created_at": BEFORE.isoformat(),
                          "author": {"username": "alice"}}],
        }],
    }), encoding="utf-8")

    raw = read_raw_input(path)
    snapshot = build_identity_snapshot(collect_direct_login_evidence(raw), CUTOFF)
    assert [item.developer_id for item in snapshot.resolutions] == ["dev:alice"]
    result = clean_pr_comments(raw, snapshot)
    assert result.raw_comment_count == 1
    assert result.comments == ()
    assert result.reason_counts == {"raw_quarantine": 1}
    (record,) = result.quarantine
    assert record.source_path == "$.prs[0].comments[0]"
    assert record.source_comment_id == 1
    assert record.source_reason == "invalid_created_by_username"
    prepared = prepare_social_from_raw(raw, CUTOFF)
    assert prepared.social == result
    assert prepared.reconciliation == {
        "raw_comment_rows": 1,
        "dated_before_cutoff_rows": 0,
        "at_or_after_cutoff_rows": 0,
        "unplaced_comment_rows": 1,
        "unplaced_exclusion_counts": {"raw_quarantine": 1},
    }


def test_invalid_comment_collection_is_preserved_without_inventing_a_row(tmp_path):
    path = tmp_path / "source.json"
    path.write_text(json.dumps({
        "issues": [], "commits": [],
        "prs": [{
            "id": 23, "created_at": BEFORE.isoformat(), "created_by": {"username": "bob"},
            "commits": [], "reviews": [], "comments": None,
        }],
    }), encoding="utf-8")
    raw = read_raw_input(path)
    result = clean_pr_comments(raw, _snapshot())
    assert result.raw_comment_count == result.clean_comment_count == 0
    assert result.exclusions == ()
    (issue,) = result.source_issues
    assert (issue.source_path, issue.reason) == (
        "$.prs[0].comments", "invalid_comments_collection"
    )
    broken = prepare_social_from_raw(raw, CUTOFF)
    empty = prepare_social_from_raw(_input(), CUTOFF)
    assert broken.archive_quality["raw_status"] == "partial"
    assert broken.archive_quality["raw_rejections_by_reason"] == {
        "invalid_comments_collection": 1
    }
    assert empty.archive_quality["raw_status"] == "ok"
    assert empty.reconciliation == broken.reconciliation


def test_unsupported_type_with_same_source_id_does_not_hide_pr_comment():
    original = _comment()
    review = replace(_comment(index=1), comment_kind="review", event_id="review:1")
    result = clean_pr_comments(_input(review, original), _snapshot())
    assert [row.source_path for row in result.comments] == [original.source_path]
    assert result.reason_counts == {"unsupported_comment_kind": 1}


def test_bad_time_with_same_id_does_not_hide_valid_comment():
    original = _comment()
    malformed = replace(_comment(index=1), created_at=BEFORE.replace(tzinfo=None))
    result = clean_pr_comments(_input(malformed, original), _snapshot())
    assert result.comments == clean_pr_comments(_input(original), _snapshot()).comments
    assert result.reason_counts == {"invalid_comment": 1}
    assert [row.source_path for row in result.quarantine] == [malformed.source_path]


def test_prepare_social_asof_accepts_an_equivalent_offset_cutoff():
    raw = _input(_comment())
    snapshot = _snapshot()
    offset_cutoff = CUTOFF.astimezone(timezone(timedelta(hours=3)))
    assert prepare_social_asof(raw, snapshot, offset_cutoff) == clean_pr_comments(raw, snapshot)


@pytest.mark.parametrize("requested_cutoff", [
    CUTOFF - timedelta(seconds=1),
    CUTOFF + timedelta(seconds=1),
    CUTOFF.replace(tzinfo=None),
])
def test_prepare_social_asof_rejects_mismatched_or_naive_cutoff(requested_cutoff):
    with pytest.raises(ValueError, match="cutoff"):
        prepare_social_asof(_input(_comment()), _snapshot(), requested_cutoff)


def test_cutoff_quality_stays_stable_when_archive_gains_future_and_undated_records():
    valid = _comment()
    excluded = _comment(2, commenter=BOT, index=1)
    base = _input(valid, excluded)
    future = replace(_comment(3, index=2), created_at=CUTOFF)
    expanded = _input(valid, excluded, future)
    evidence = [_evidence(login) for login in ("alice", "bob", BOT)]
    undated = replace(_evidence("late"), available_at=None)
    snapshot = build_identity_snapshot(evidence, CUTOFF)
    expanded_snapshot = build_identity_snapshot([*evidence, undated], CUTOFF)

    baseline_social = prepare_social_asof(base, snapshot, CUTOFF)
    expanded_social = prepare_social_asof(expanded, expanded_snapshot, CUTOFF)
    baseline = summarize_cutoff_quality(snapshot, baseline_social, base).cutoff_quality
    assert baseline == summarize_cutoff_quality(
        expanded_snapshot, expanded_social, expanded
    ).cutoff_quality
    assert baseline["social"] == {"clean_comments": 1, "exclusions_by_reason": {"bot": 1}}
    assert baseline["identity"] == {
        "linked_keys": 3, "conflicted_keys": 0, "rejections_by_reason": {}
    }
    archive = summarize_archive_quality(expanded, [*evidence, undated])
    assert archive["observed_counts"]["pr_comments"] == 3
    assert archive["undated_identity_rejections_by_reason"] == {"missing_available_at": 1}


def test_cutoff_quality_rejects_a_social_result_from_another_cutoff():
    raw = _input(_comment())
    snapshot = _snapshot()
    earlier = build_identity_snapshot([_evidence("alice"), _evidence("bob")], BEFORE)
    with pytest.raises(ValueError, match="same cutoff"):
        summarize_cutoff_quality(snapshot, clean_pr_comments(raw, earlier), raw)


def _read_social_input(tmp_path, *comments):
    path = tmp_path / "raw.json"
    path.write_text(json.dumps({
        "issues": [], "commits": [],
        "prs": [{
            "id": 23, "created_at": BEFORE.isoformat(), "created_by": {"username": "bob"},
            "commits": [], "reviews": [],
            "comments": [
                {"id": index, "author": {"username": login}, "created_at": time}
                for index, (login, time) in enumerate(comments, start=1)
            ],
        }],
    }), encoding="utf-8")
    return read_raw_input(path)


def test_single_call_builds_snapshot_and_preserves_past_with_future_rows(tmp_path):
    past = ("alice", BEFORE.isoformat())
    baseline = prepare_social_from_raw(_read_social_input(tmp_path, past), CUTOFF)
    expanded = _read_social_input(
        tmp_path, past, ("future", (CUTOFF + timedelta(seconds=1)).isoformat())
    )
    result = prepare_social_from_raw(expanded, CUTOFF)
    assert result.snapshot.cutoff == result.social.cutoff == CUTOFF
    assert result.snapshot == baseline.snapshot
    assert result.social.comments == baseline.social.comments
    assert [(row.commenter_id, row.author_id) for row in result.social.comments] == [
        ("dev:alice", "dev:bob")
    ]
    assert result.cutoff_quality == baseline.cutoff_quality
    assert result.archive_quality["observed_counts"]["pr_comments"] == 2
    assert result.reconciliation["at_or_after_cutoff_rows"] == 1


def test_single_call_rejects_a_social_result_from_another_cutoff(tmp_path, monkeypatch):
    raw = _read_social_input(tmp_path, ("alice", BEFORE.isoformat()))
    wrong = replace(prepare_social_from_raw(raw, CUTOFF).social, cutoff=BEFORE)
    monkeypatch.setattr(asof, "clean_pr_comments", lambda *_: wrong)
    with pytest.raises(ValueError, match="social result cutoff"):
        prepare_social_from_raw(raw, CUTOFF)


def test_quality_reconciles_dated_and_undated_malformed_rows(tmp_path):
    raw = _read_social_input(tmp_path, *(("alice", BEFORE.isoformat()),) * 4)
    good, bad_id, bad_date, future = raw.comments
    raw = replace(raw, comments=(
        good,
        replace(bad_id, event_id="invalid"),
        replace(bad_date, created_at=BEFORE.replace(tzinfo=None)),
        replace(future, created_at=CUTOFF),
    ))
    result = prepare_social_from_raw(raw, CUTOFF)
    assert result.cutoff_quality["social"] == {
        "clean_comments": 1, "exclusions_by_reason": {"invalid_comment": 1},
    }
    assert result.reconciliation == {
        "raw_comment_rows": 4, "dated_before_cutoff_rows": 2,
        "at_or_after_cutoff_rows": 1, "unplaced_comment_rows": 1,
        "unplaced_exclusion_counts": {"invalid_comment": 1},
    }


def test_reconciliation_rejects_a_missing_source_row():
    raw = _input(_comment())
    snapshot = _snapshot()
    result = clean_pr_comments(raw, snapshot)
    with pytest.raises(ValueError, match="source rows do not reconcile"):
        summarize_cutoff_quality(snapshot, replace(result, comments=()), raw)


def test_single_call_is_deterministic_with_reversed_rows(tmp_path):
    raw = _read_social_input(tmp_path, ("alice", BEFORE.isoformat()), ("ghost", BEFORE.isoformat()))
    reordered = replace(raw, comments=raw.comments[::-1], commenters=raw.commenters[::-1])
    assert prepare_social_from_raw(raw, CUTOFF) == prepare_social_from_raw(reordered, CUTOFF)


@pytest.mark.parametrize("available_at", [
    CUTOFF + timedelta(seconds=1),
    CUTOFF,
    None,
    BEFORE.replace(tzinfo=None),
])
def test_matching_snapshot_cutoff_does_not_admit_invalid_evidence(available_at, monkeypatch):
    snapshot = _snapshot()
    first, *others = snapshot.resolutions
    (item,) = first.evidence
    bad = replace(first, evidence=(item, replace(item, available_at=available_at)))
    invalid_snapshot = replace(snapshot, resolutions=(bad, *others))

    def unexpected_cleaning(*_args):
        pytest.fail("Cleaning must not run with invalid snapshot evidence.")

    monkeypatch.setattr(asof, "clean_pr_comments", unexpected_cleaning)
    with pytest.raises(ValueError, match=r"available_at strictly before the cutoff"):
        prepare_social_asof(_input(_comment()), invalid_snapshot, CUTOFF)


def test_snapshot_accepts_past_evidence_with_utc_offset():
    snapshot = _snapshot()
    first, *others = snapshot.resolutions
    (item,) = first.evidence
    offset = timezone(timedelta(hours=3))
    past = replace(first, evidence=(replace(item, available_at=BEFORE.astimezone(offset)),))
    raw = _input(_comment())
    result = prepare_social_asof(raw, replace(snapshot, resolutions=(past, *others)), CUTOFF)
    assert result == clean_pr_comments(raw, snapshot)


@pytest.mark.parametrize("created_at", [
    BEFORE + timedelta(seconds=1),
    CUTOFF,
    CUTOFF + timedelta(seconds=1),
    None,
    BEFORE.replace(tzinfo=None),
])
def test_reconciliation_rejects_invalid_clean_time_on_the_same_source_path(created_at):
    raw = _input(_comment())
    snapshot = _snapshot()
    result = clean_pr_comments(raw, snapshot)
    (comment,) = result.comments
    altered = replace(result, comments=(replace(comment, created_at=created_at),))
    with pytest.raises(ValueError, match="must match its source"):
        summarize_cutoff_quality(snapshot, altered, raw)


def test_reconciliation_accepts_clean_time_with_an_equivalent_offset():
    raw = _input(_comment())
    snapshot = _snapshot()
    result = clean_pr_comments(raw, snapshot)
    (comment,) = result.comments
    offset = timezone(timedelta(hours=-4))
    shifted = replace(comment, created_at=comment.created_at.astimezone(offset))
    assert summarize_cutoff_quality(snapshot, replace(result, comments=(shifted,)), raw) == (
        summarize_cutoff_quality(snapshot, result, raw)
    )

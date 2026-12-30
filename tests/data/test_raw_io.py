"""Behavior checks for the V1 raw reader."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from devrescue.data.asof import prepare_social_from_raw
from devrescue.data.raw_io import RawInputError, SourceAccountId, load_events, read_raw_input

if TYPE_CHECKING:
    from pathlib import Path


def _write_json(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def source_data() -> dict:
    author = {"author_name": "Commit Author", "author_email": "author@example.invalid"}
    return {
        "issues": [{"comments": [{"id": 999}]}],
        "prs": [
            {
                "id": 23,
                "number": 91,
                "created_by": {"username": "Owner"},
                "created_at": "2015-01-01T00:00:00Z",
                "comments": [
                    {
                        "id": 42,
                        "author": {"username": "Commenter"},
                        "created_at": "2015-08-06T03:00:00+03:00",
                    }
                ],
                "commits": [{"commit_hash": "nested-sha", **author}],
                "reviews": [],
            }
        ],
        "commits": [
            {
                "commit_hash": "root-sha",
                "author_date": "2015-08-04T00:00:00Z",
                "committer_date": "2015-08-05T22:00:00-02:00",
                **author,
                "changes": [
                    {
                        "file": "src/{old => new}/File.java",
                        "addition_count": 1,
                        "deletion_count": 0,
                    }
                ],
            }
        ],
    }


def test_extracts_comments_and_keeps_commit_sources_separate(tmp_path: Path, source_data: dict):
    path = _write_json(tmp_path / "source.json", source_data)
    result = read_raw_input(path)

    assert result.source == path
    assert result.status == "ok"
    assert not result.quarantine
    assert result.observed_counts == {
        "pull_requests": 1,
        "commits": 1,
        "issues": 1,
        "pr_comments": 1,
        "pr_reviews": 0,
        "pr_commit_records": 1,
        "commit_file_rows": 1,
    }
    (comment,) = result.comments
    assert comment.event_id == "issue_comment:42"
    assert comment.comment_kind == "issue_comment"
    assert comment.source_comment_id == 42
    assert comment.pr_id == "23"
    assert comment.raw_commenter_key == "login:Commenter"
    assert comment.raw_author_key == "login:Owner"
    assert comment.created_at == datetime(2015, 8, 6, tzinfo=UTC)
    assert comment.created_at.tzinfo is UTC
    assert comment.source_path == "$.prs[0].comments[0]"

    (change,) = result.commit_file_inputs
    assert change.commit_sha == "root-sha"
    assert change.committed_at == datetime(2015, 8, 6, tzinfo=UTC)
    assert change.source_file == "src/{old => new}/File.java"
    assert (change.addition_count, change.deletion_count) == (1, 0)
    assert change.source_path == "$.commits[0].changes[0]"

    (link,) = result.pr_commit_links
    assert link.commit_sha == "nested-sha"
    assert link.pr_owner_key == "login:Owner"
    assert link.author_name == "Commit Author"
    assert link.source_path == "$.prs[0].commits[0]"


def test_valid_empty_input(tmp_path: Path):
    path = _write_json(tmp_path / "source.json", {"prs": [], "commits": [], "issues": []})
    result = read_raw_input(path)
    assert result.status == "ok"
    assert not result.comments and not result.commit_file_inputs and not result.pr_commit_links
    assert set(result.observed_counts.values()) == {0}
    assert not result.quarantine


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ('{"prs":', "INVALID_INPUT"),
        ("[]", "SCHEMA_MISMATCH"),
        ('{"prs": [], "commits": []}', "SCHEMA_MISMATCH"),
        ('{"prs": null, "commits": [], "issues": []}', "SCHEMA_MISMATCH"),
        ('{"prs": [], "prs": [], "commits": [], "issues": []}', "INVALID_INPUT"),
        ('{"prs": [NaN], "commits": [], "issues": []}', "INVALID_INPUT"),
    ],
)
def test_invalid_document(tmp_path: Path, content: str, code: str):
    path = tmp_path / "source.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(RawInputError) as error:
        read_raw_input(path)
    assert error.value.status == "error"
    assert error.value.error_code == code


def test_missing_source_file(tmp_path: Path):
    with pytest.raises(RawInputError) as error:
        read_raw_input(tmp_path / "missing.json")
    assert error.value.error_code == "MISSING_DATA"


def test_partial_input_keeps_valid_siblings(tmp_path: Path, source_data: dict):
    comments = source_data["prs"][0]["comments"]
    comments.extend(
        [
            {"id": 43, "author": {"username": "Other"}},
            None,
            {**comments[0], "id": 44, "created_at": "2015-08-06T00:00:00"},
        ]
    )
    source_data["prs"].append({**source_data["prs"][0], "created_by": None, "comments": []})
    source_data["commits"][0]["changes"].append(
        {
            "addition_count": 1,
            "deletion_count": 2,
        }
    )

    result = read_raw_input(_write_json(tmp_path / "source.json", source_data))

    assert result.status == "partial"
    assert result.observed_counts["pr_comments"] == 4
    assert result.observed_counts["commit_file_rows"] == 2
    assert len(result.comments) == len(result.commit_file_inputs) == 1
    assert result.rejection_counts == {
        "invalid_created_at": 2,
        "expected_object": 1,
        "invalid_created_by_username": 1,
        "invalid_file": 1,
    }
    assert [row.source_path for row in result.quarantine] == [
        "$.prs[0].comments[1]",
        "$.prs[0].comments[2]",
        "$.prs[0].comments[3]",
        "$.prs[1]",
        "$.commits[0].changes[1]",
    ]


def test_commit_author_date_is_not_a_fallback(tmp_path: Path, source_data: dict):
    del source_data["commits"][0]["committer_date"]
    result = read_raw_input(_write_json(tmp_path / "source.json", source_data))

    assert result.status == "partial"
    assert result.observed_counts["commit_file_rows"] == 1
    assert not result.commit_file_inputs
    assert result.rejection_counts == {"invalid_committer_date": 1}


@pytest.mark.parametrize("comment_ids", [(41,), (41, 41, None)])
@pytest.mark.parametrize("owner", [None, {"username": "  "}])
def test_invalid_pr_owner_quarantines_each_comment(tmp_path, source_data, comment_ids, owner):
    valid_pr = source_data["prs"][0]
    bad_comments = []
    for comment_id in comment_ids:
        comment = dict(valid_pr["comments"][0])
        del comment["id"]
        if comment_id is not None:
            comment["id"] = comment_id
        bad_comments.append(comment)
    bad_pr = {**valid_pr, "id": 24, "comments": bad_comments}
    del bad_pr["created_by"]
    if owner is not None:
        bad_pr["created_by"] = owner
    source_data["prs"].insert(0, bad_pr)

    result = read_raw_input(_write_json(tmp_path / "source.json", source_data))

    rejected_count = len(comment_ids)
    assert result.status == "partial"
    (valid_comment,) = result.comments
    assert valid_comment.source_path == "$.prs[1].comments[0]"
    assert result.observed_counts["pr_comments"] == rejected_count + 1
    assert result.comment_counts == {
        "observed": rejected_count + 1,
        "extracted": 1,
        "excluded": rejected_count,
        "quarantined": rejected_count,
    }
    assert result.rejection_counts == {"invalid_created_by_username": rejected_count}
    assert [record.source_path for record in result.quarantine] == [
        f"$.prs[0].comments[{index}]" for index in range(rejected_count)
    ]
    assert tuple(record.source_comment_id for record in result.quarantine) == comment_ids


@pytest.mark.parametrize("missing", [True, False])
def test_bad_changes_collection_is_quarantined(tmp_path, source_data, missing):
    commit = source_data["commits"][0]
    if missing:
        del commit["changes"]
    else:
        commit["changes"] = {"file": "File.java"}

    result = read_raw_input(_write_json(tmp_path / "source.json", source_data))

    assert result.status == "partial"
    assert result.observed_counts["commit_file_rows"] == 0
    assert not result.commit_file_inputs
    (record,) = result.quarantine
    assert (record.source_path, record.reason) == (
        "$.commits[0].changes",
        "invalid_changes_collection",
    )


def test_empty_changes_collection_is_valid(tmp_path, source_data):
    source_data["commits"][0]["changes"] = []
    result = read_raw_input(_write_json(tmp_path / "source.json", source_data))
    assert result.status == "ok"
    assert result.observed_counts["commit_file_rows"] == 0
    assert not result.commit_file_inputs and not result.quarantine


@pytest.mark.parametrize("timestamp", ["2015-02-30T00:00:00Z", "2015-08-06T00:00:00+24:00"])
def test_invalid_timestamps_quarantine_comment_and_commit(tmp_path, source_data, timestamp):
    source_data["prs"][0]["comments"][0]["created_at"] = timestamp
    source_data["commits"][0]["committer_date"] = timestamp

    result = read_raw_input(_write_json(tmp_path / "source.json", source_data))

    assert result.status == "partial"
    assert not result.comments and not result.commit_file_inputs
    assert result.rejection_counts == {"invalid_created_at": 1, "invalid_committer_date": 1}
    assert result.quarantine[0].source_comment_id == 42


def test_raw_reader_preserves_duplicate_and_self_comment(tmp_path: Path, source_data: dict):
    comments = source_data["prs"][0]["comments"]
    comments.append({**comments[0], "author": {"username": "Owner"}})

    result = read_raw_input(_write_json(tmp_path / "source.json", source_data))

    assert result.status == "ok"
    first, second = result.comments
    assert first.event_id == second.event_id
    assert first.source_path != second.source_path
    assert second.raw_commenter_key == second.raw_author_key


@pytest.mark.parametrize(
    ("field", "value", "status"),
    [
        ({}, None, "missing"),
        ({"id": None}, None, "null"),
        ({"id": True}, None, "invalid"),
        ({"id": 12.0}, None, "invalid"),
        ({"id": "12"}, None, "invalid"),
        ({"id": 0}, None, "invalid"),
        ({"id": -1}, None, "invalid"),
        ({"id": 12}, 12, "valid"),
    ],
)
def test_account_id_diagnostics_do_not_change_social_results(
    tmp_path, source_data, field, value, status
):
    path = tmp_path / "source.json"
    baseline = read_raw_input(_write_json(path, source_data))
    pr = source_data["prs"][0]
    pr["created_by"].update(field)
    pr["comments"][0]["author"].update(field)
    result = read_raw_input(_write_json(path, source_data))
    assert result.pr_owners[0].github_account_id == SourceAccountId(
        value, "$.prs[0].created_by.id", status
    )
    assert result.commenters[0].github_account_id == SourceAccountId(
        value, "$.prs[0].comments[0].author.id", status
    )
    assert result.pr_owners[0].raw_author_key == "login:Owner"
    assert result.commenters[0].raw_author_key == "login:Commenter"
    assert result.comments == baseline.comments
    assert result.comment_counts == baseline.comment_counts
    assert result.quarantine == baseline.quarantine
    cutoff = datetime(2015, 8, 7, tzinfo=UTC)
    assert prepare_social_from_raw(result, cutoff) == prepare_social_from_raw(baseline, cutoff)


def test_owner_and_commenter_account_ids_use_distinct_source_profiles(tmp_path, source_data):
    pr = source_data["prs"][0]
    pr["created_by"]["id"] = 101
    pr["comments"][0]["author"]["id"] = 202

    raw = read_raw_input(_write_json(tmp_path / "source.json", source_data))

    (owner,) = raw.pr_owners
    (commenter,) = raw.commenters
    assert owner.raw_author_key == "login:Owner"
    assert commenter.raw_author_key == "login:Commenter"
    assert owner.github_account_id == SourceAccountId(101, "$.prs[0].created_by.id", "valid")
    assert commenter.github_account_id == SourceAccountId(
        202, "$.prs[0].comments[0].author.id", "valid"
    )


def test_account_observations_preserve_aliases_conflicts_and_cutoff(tmp_path, source_data):
    path = tmp_path / "source.json"
    pr = source_data["prs"][0]
    pr["created_by"]["id"] = 12
    comment = pr["comments"][0]
    comment["author"]["id"] = 12
    original = read_raw_input(_write_json(path, source_data))
    pr["comments"].append(
        {
            **comment,
            "id": 43,
            "author": {"id": 13, "username": "Commenter"},
            "created_at": "2015-08-08T00:00:00Z",
        }
    )
    extended = read_raw_input(_write_json(path, source_data))
    assert [(c.raw_author_key, c.github_account_id.value) for c in extended.commenters] == [
        ("login:Commenter", 12),
        ("login:Commenter", 13),
    ]
    assert extended.pr_owners == original.pr_owners
    cutoff = datetime(2015, 8, 7, tzinfo=UTC)
    before = prepare_social_from_raw(original, cutoff)
    after = prepare_social_from_raw(extended, cutoff)
    assert after.snapshot == before.snapshot
    assert after.social.comments == before.social.comments
    assert before.social.clean_comment_count == 1


def test_clean_bundle_entry_point_requires_project_config():
    with pytest.raises(RawInputError, match="ProjectConfig") as caught:
        load_events(None)
    assert caught.value.error_code == "INVALID_INPUT"

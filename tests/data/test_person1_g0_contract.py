"""G0: Kişi 1'in sentetik ham olay / kimlik sözleşmesini doğrular.

Bu testler gerçek SNet veri doğrulaması veya KAB01 tamamlandı kanıtı değildir.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from contracts.types import SCHEMA_VERSION

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "person1_raw_social_identity.json"
RAW_COMMENT_KEYS = {
    "event_id", "pr_id", "raw_commenter_key", "raw_author_key", "created_at", "comment_kind"
}
RAW_COMMIT_FILE_KEYS = {
    "commit_sha", "raw_author_key", "raw_path", "committed_at", "change_type", "previous_path"
}
IDENTITY_KEYS = {
    "raw_author_key", "developer_id", "evidence_type", "evidence_id", "available_at", "status"
}


def _load_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _utc(text: str) -> datetime:
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    assert value.tzinfo is not None
    assert value.utcoffset().total_seconds() == 0
    return value


def test_g0_fixture_is_synthetic_schema_v3() -> None:
    fixture = _load_fixture()
    assert fixture["data_mode"] == "synthetic_fixture"
    assert fixture["schema_version"] == SCHEMA_VERSION == 3
    assert fixture["raw_comments"] and fixture["raw_commit_files"] and fixture["identity_map"]


def test_required_raw_fields_and_utc_times() -> None:
    fixture = _load_fixture()
    for comment in fixture["raw_comments"]:
        assert RAW_COMMENT_KEYS <= comment.keys()
        _utc(comment["created_at"])
    for event in fixture["raw_commit_files"]:
        assert RAW_COMMIT_FILE_KEYS <= event.keys()
        _utc(event["committed_at"])
    for mapping in fixture["identity_map"]:
        assert IDENTITY_KEYS <= mapping.keys()
        _utc(mapping["available_at"])


def test_cutoff_fixture_boundaries_and_duplicate_example() -> None:
    fixture = _load_fixture()
    cutoff = _utc(fixture["cutoff"])
    comments = fixture["raw_comments"]
    assert len({c["event_id"] for c in comments}) < len(comments)
    assert any(_utc(c["created_at"]) == cutoff for c in comments)
    assert any(_utc(c["created_at"]) < cutoff for c in comments)


def test_identity_examples_keep_conflicts_unresolved() -> None:
    fixture = _load_fixture()
    assert all(
        item["developer_id"].startswith("dev:")
        for item in fixture["identity_map"]
        if item["status"] == "verified"
    )
    assert any(
        item["status"] == "quarantine" and item["developer_id"] is None
        for item in fixture["identity_map"]
    )

"""Kişi 2 A2: existing mappers and deduplication through the public helper."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from devrescue.data.technical import resolve_technical_events

C = datetime(2015, 8, 6, tzinfo=UTC)
T = C - timedelta(days=20)
MAIN = "src/main/java/rx/A.java"
TEST = "src/test/java/rx/ATest.java"


@pytest.fixture
def rules():
    return json.loads(Path("config/modules/rules.json").read_text(encoding="utf-8"))


def event(**changes):
    return {
        "commit_sha": "one",
        "raw_author_key": "name:A",
        "raw_path": MAIN,
        "committed_at": T,
        "change_type": "modified",
        "previous_path": None,
        "source_path": "$.commits[0].changes[0]",
        **changes,
    }


def identity(**changes):
    return {
        "raw_author_key": "name:A",
        "developer_id": "dev:a",
        "status": "verified",
        "available_at": T,
        "evidence_id": "identity:a",
        "evidence_type": "direct_login",
        **changes,
    }


def run(rules, rows=None, identities=None):
    return resolve_technical_events(
        tuple([event()] if rows is None else rows),
        tuple([identity()] if identities is None else identities),
        C,
        rules,
    )


def test_multifile_main_test_dedup_and_provenance(rules):
    rows = [event(), event(raw_path=TEST), event(raw_path="src/main/java/rx/B.java")]
    result = run(rules, rows)
    assert len(result.contributions) == 1
    contribution = result.contributions[0]
    assert contribution["has_main"] and contribution["has_test"]
    assert contribution["module_id"] == "module:core:rx"
    assert len(result.module_map) == 3
    assert result.module_map[0]["source_record"] == rows[0]
    assert result.module_map[0]["identity_evidence_ids"] == ("identity:a",)
    assert result.quality["deduplicated_file_row_count"] == 2


def test_multiple_commits_modules_and_edge_counts(rules):
    result = run(
        rules,
        [event(), event(raw_path="src/main/java/rx/internal/A.java"), event(commit_sha="two")],
    )
    assert len(result.contributions) == 3
    assert result.quality["unique_commit_count"] == 2
    assert result.quality["technical_edge_count"] == 2


@pytest.mark.parametrize("delta", [timedelta(0), timedelta(seconds=1)])
def test_future_event_cannot_add_rename_evidence(rules, delta):
    future = event(
        commit_sha="future",
        raw_path="src/main/java/rx/A.java => src/main/java/other/A.java",
        committed_at=C + delta,
    )
    result = run(rules, [event(), future])
    assert result.contributions == run(rules).contributions
    assert len(result.module_map) == 1
    assert result.quality["excluded_at_or_after_cutoff_count"] == 1


@pytest.mark.parametrize("delta", [timedelta(0), timedelta(seconds=1)])
def test_future_identity_cannot_resolve_past_contribution(rules, delta):
    result = run(rules, identities=[identity(available_at=C + delta)])
    assert not result.contributions
    assert result.module_map[0]["reason_code"] == "identity_unresolved"


def test_future_conflict_does_not_change_existing_result(rules):
    baseline = run(rules)
    result = run(rules, identities=[identity(), identity(developer_id="dev:b", available_at=C)])
    assert result == baseline


@pytest.mark.parametrize(
    "identity_changes,reason",
    [
        ({"status": "quarantine", "developer_id": None}, "identity_not_verified"),
        ({"developer_id": None}, "identity_conflict"),
        ({"developer_id": "a"}, "invalid_identity_developer_id"),
        ({"evidence_id": ""}, "invalid_identity_evidence"),
    ],
)
def test_unverified_or_invalid_identity_is_quarantined(rules, identity_changes, reason):
    result = run(rules, identities=[identity(**identity_changes)])
    assert not result.contributions
    assert result.module_map[0]["reason_code"] == reason
    assert result.quality["unmatched_by_module"][0]["unmatched_commit_count"] == 1


def test_conflicting_verified_identities_not_selected(rules):
    result = run(
        rules, identities=[identity(), identity(developer_id="dev:b", evidence_id="identity:b")]
    )
    assert not result.contributions
    assert result.module_map[0]["reason_code"] == "identity_conflict"


@pytest.mark.parametrize(
    "changes", [{"raw_author_key": "name:B"}, {"committed_at": T + timedelta(seconds=1)}]
)
def test_conflicting_commit_metadata_quarantines_all_source_modules(rules, changes):
    result = run(rules, [event(), event(raw_path="src/main/java/other/A.java", **changes)])
    assert not result.contributions
    assert all(row["reason_code"] == "conflicting_commit_metadata" for row in result.module_map)


def test_unknown_module_coverage_and_distinct_unmatched_commits(rules):
    result = run(
        rules, [event(), event(raw_path=TEST), event(raw_path="src/perf/java/rx/A.java")], []
    )
    assert len(result.quality["unresolved_records"]) == 3
    assert result.quality["unmatched_by_module"][0]["unmatched_commit_count"] == 1
    assert result.quality["unknown_module_commit_shas"] == ("one",)
    assert not result.quality["coverage_complete"]


def test_documentation_is_excluded_without_identity(rules):
    result = run(rules, [event(raw_path="README.md")], [])
    assert not result.contributions
    assert result.module_map[0]["status"] == "excluded"
    assert not result.quality["unresolved_records"]


def test_malformed_rename_does_not_abort_other_rows(rules):
    result = run(rules, [event(), event(raw_path="a => b => c")])
    assert len(result.contributions) == 1
    assert result.module_map[1]["reason_code"] == "unparsed_path_expression"
    assert result.module_map[1]["source_record"]["raw_path"] == "a => b => c"


def test_display_rename_normalizes_old_contribution(rules):
    rename = event(
        commit_sha="rename",
        raw_path="src/main/java/{rx => other}/A.java",
        committed_at=T + timedelta(days=1),
    )
    result = run(rules, [event(), rename])
    assert {row["module_id"] for row in result.contributions} == {"module:core:other"}
    assert len(result.module_map[0]["applied_evidence_ids"]) == 1
    assert result.module_map[1]["applied_evidence_ids"] == ()


def test_explicit_rename_previous_path_is_supported(rules):
    rename = event(
        commit_sha="rename",
        raw_path="src/main/java/other/A.java",
        previous_path=MAIN,
        change_type="renamed",
        committed_at=T + timedelta(days=1),
    )
    result = run(rules, [event(), rename])
    assert result.contributions[0]["module_id"] == "module:core:other"


def test_rename_does_not_generalize_to_unproven_sibling(rules):
    rename = event(
        commit_sha="rename",
        raw_path="src/main/java/{rx => other}/A.java",
        committed_at=T + timedelta(days=1),
    )
    result = run(rules, [event(raw_path="src/main/java/rx/B.java"), rename])
    assert result.contributions[0]["module_id"] == "module:core:rx"


def test_verified_deletion_stays_at_event_time_module(rules):
    rename = event(
        commit_sha="rename",
        raw_path="src/main/java/{rx => other}/A.java",
        committed_at=T + timedelta(days=1),
    )
    result = run(rules, [event(change_type="deleted"), rename])
    assert result.contributions[0]["module_id"] == "module:core:rx"
    assert result.module_map[0]["mapping_basis"] == "event_time_path"
    assert result.module_map[0]["applied_evidence_ids"] == ()


def test_unknown_change_type_not_inferred_from_line_deletions(rules):
    result = run(rules, [event(change_type=None, addition_count=0, deletion_count=100)])
    assert result.module_map[0]["change_type"] is None
    assert result.quality["unknown_change_type_file_row_count"] == 1
    assert not result.quality["deletion_validation_complete"]


def test_source_tuple_position_is_not_claimed_as_raw_json_location(rules):
    row = event()
    del row["source_path"]
    result = run(rules, [row])
    assert result.module_map[0]["source_location"] == "raw_commit_files[0]"
    assert result.module_map[0]["source_location_kind"] == "input_row"


def test_inputs_and_returned_provenance_are_independent(rules):
    rows, identities = [event()], [identity()]
    original = deepcopy((rows, identities, rules))
    result = run(rules, rows, identities)
    result.module_map[0]["source_record"]["raw_path"] = "changed"
    assert (rows, identities, rules) == original


def test_empty_input_and_explicit_metadata_limit(rules):
    result = run(rules, [], [])
    assert result.contributions == result.module_map == ()
    assert result.metadata.schema_version == 3
    assert result.metadata.status == "partial"
    assert result.metadata.source_manifest_hash == ""
    assert "caller_source_manifest_unavailable" in result.metadata.warnings
    assert result == run(rules, [], [])


@pytest.mark.parametrize("field", ["cutoff", "event", "identity"])
def test_unparsed_or_non_utc_dates_rejected(rules, field):
    rows, ids, cutoff = [event()], [identity()], C
    if field == "cutoff":
        cutoff = C.replace(tzinfo=None)
    elif field == "event":
        rows[0]["committed_at"] = T.isoformat()
    else:
        ids[0]["available_at"] = T.replace(tzinfo=None)
    with pytest.raises(ValueError, match="UTC"):
        resolve_technical_events(tuple(rows), tuple(ids), cutoff, rules)


def test_person1_fixture_can_be_consumed_without_identity_inference(rules):
    fixture = json.loads(
        Path("tests/fixtures/person1_raw_social_identity.json").read_text(encoding="utf-8")
    )
    for row in fixture["raw_commit_files"]:
        row["committed_at"] = datetime.fromisoformat(row["committed_at"].replace("Z", "+00:00"))
    for row in fixture["identity_map"]:
        row["available_at"] = datetime.fromisoformat(row["available_at"].replace("Z", "+00:00"))
    result = run(rules, fixture["raw_commit_files"], fixture["identity_map"])
    assert len(result.contributions) == 1
    assert result.contributions[0]["developer_id"] == "dev:a"


def test_module_map_required_fields_and_cutoff_bounded_validity(rules):
    result = run(rules)
    row = result.module_map[0]
    assert {
        "raw_path",
        "module_id",
        "rule_id",
        "valid_from",
        "valid_to",
        "evidence_id",
    } <= row.keys()
    assert row["valid_from"] == T
    assert row["valid_to"] is None
    assert row["evidence_id"] == "commit:one:$.commits[0].changes[0]"
    assert result.metadata.purpose == "historical"


def test_conflicting_rename_commit_cannot_rewrite_other_commits(rules):
    rows = [
        event(),
        event(
            commit_sha="rename",
            raw_path="src/main/java/{rx => other}/A.java",
            committed_at=T + timedelta(days=1),
        ),
        event(commit_sha="rename", raw_path="README.md", committed_at=T + timedelta(days=2)),
    ]
    result = run(rules, rows)
    assert not result.contributions
    assert result.module_map[0]["reason_code"] == "conflicting_rename_commit_metadata"
    assert result.module_map[0]["module_id"] is None
    assert result.module_map[0]["rename_evidence_ids"]


@pytest.mark.parametrize("change_type", ["unknown", [], None])
def test_unrecognized_change_type_never_claims_deletion_validation(rules, change_type):
    result = run(rules, [event(change_type=change_type)])
    assert not result.quality["deletion_validation_complete"]


def test_duplicate_verified_evidence_for_same_developer_is_not_a_conflict(rules):
    result = run(rules, identities=[identity(), identity(evidence_id="identity:second")])
    assert len(result.contributions) == 1
    assert result.module_map[0]["identity_evidence_ids"] == ("identity:a", "identity:second")


def test_unknown_identity_availability_is_not_assumed_to_be_commit_time(rules):
    with pytest.raises(ValueError, match="UTC"):
        run(rules, identities=[identity(available_at=None)])


@pytest.mark.parametrize("changes", [{"commit_sha": []}, {"raw_author_key": None}])
def test_missing_commit_identity_keys_are_quality_records(rules, changes):
    result = run(rules, [event(**changes)])
    assert not result.contributions
    assert result.module_map[0]["reason_code"] == "missing_commit_or_author_key"

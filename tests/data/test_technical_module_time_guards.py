from datetime import UTC, datetime, timedelta

import pytest

from devrescue.data.technical_modules import RenameEvidence, map_source_path

CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)
PATH = "src/main/java/rx/A.java"
TARGET = "src/main/java/other/A.java"


def evidence(at):
    return RenameEvidence(PATH, TARGET, at, "rename:1", "$.commits[1].files[0]")


def test_missing_event_time_does_not_apply_rename():
    result = map_source_path(
        PATH,
        CUTOFF,
        {},
        [evidence(CUTOFF - timedelta(days=1))],
        commit_sha="source-sha",
        source_location="$.commits[0].files[0]",
    )
    assert result.status == "unresolved"
    assert result.reason_code == "missing_event_committed_at"
    assert result.module_id is result.normalized_path is None
    assert result.applied_evidence_ids == ()
    assert result.rename_evidence_ids == ("rename:1",)
    assert result.raw_path == PATH
    assert result.commit_sha == "source-sha"
    assert result.source_location == "$.commits[0].files[0]"


@pytest.mark.parametrize("delta", [timedelta(0), timedelta(seconds=1)])
def test_event_at_or_after_cutoff_is_excluded_without_reading_evidence(delta):
    def unavailable_evidence():
        raise AssertionError("Out-of-window events must not inspect rename evidence")
        yield

    event_time = CUTOFF + delta
    result = map_source_path(
        PATH,
        CUTOFF,
        {},
        unavailable_evidence(),
        event_committed_at=event_time,
        commit_sha="future-sha",
        source_location="$.commits[2].files[0]",
    )
    assert result.status == "excluded"
    assert result.reason_code == "event_at_or_after_cutoff"
    assert result.module_id is result.normalized_path is None
    assert result.event_committed_at == event_time
    assert result.commit_sha == "future-sha"
    assert result.source_location == "$.commits[2].files[0]"
    assert result.rename_evidence_ids == result.applied_evidence_ids == ()


def test_missing_event_time_does_not_make_future_evidence_visible():
    baseline = map_source_path(PATH, CUTOFF, {})
    result = map_source_path(PATH, CUTOFF, {}, [evidence(CUTOFF)])
    assert result == baseline

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from devrescue.data.technical_modules import (
    RenameEvidence,
    build_rename_evidence,
    extract_java_package,
    map_source_path,
)

RULES_PATH = Path("config/modules/rules.json")
FIRST_RENAME = datetime(2014, 8, 19, 4, 11, 32, tzinfo=UTC)
SECOND_RENAME = datetime(2014, 8, 29, 21, 24, 33, tzinfo=UTC)
FINAL_CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)


@pytest.fixture(scope="module")
def rules():
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def root_rename_chain():
    return (
        RenameEvidence(
            previous_path="rxjava-core/src/main/java/rx/operators/OperatorMap.java",
            current_path="rxjava/src/main/java/rx/operators/OperatorMap.java",
            available_at=FIRST_RENAME,
            evidence_id="commit:first:$.changes[0]",
            source_location="$.changes[0]",
        ),
        RenameEvidence(
            previous_path="rxjava/src/main/java/rx/operators/OperatorMap.java",
            current_path="src/main/java/rx/operators/OperatorMap.java",
            available_at=SECOND_RENAME,
            evidence_id="commit:second:$.changes[0]",
            source_location="$.changes[0]",
        ),
    )


def test_extracts_full_java_package():
    assert (
        extract_java_package(
            "src/main/java/rx/internal/operators/OperatorMap.java",
            "src/main/java",
        )
        == "rx.internal.operators"
    )


def test_java_package_requires_package_directory():
    with pytest.raises(ValueError, match="package"):
        extract_java_package("src/main/java/Example.java", "src/main/java")


def test_main_and_test_share_the_same_core_module(rules):
    main = map_source_path(
        "src/main/java/rx/internal/operators/OperatorMap.java", FINAL_CUTOFF, rules
    )
    test = map_source_path(
        "src/test/java/rx/internal/operators/OperatorMapTest.java", FINAL_CUTOFF, rules
    )

    assert main.module_id == test.module_id == "module:core:rx.internal.operators"
    assert (main.has_main, main.has_test) == (True, False)
    assert (test.has_main, test.has_test) == (False, True)


def test_subproject_priority_prevents_package_collision(rules):
    android = map_source_path(
        "rxjava-contrib/rxjava-android/src/main/java/rx/operators/Widget.java",
        FINAL_CUTOFF,
        rules,
    )
    swing = map_source_path(
        "rxjava-contrib/rxjava-swing/src/main/java/rx/operators/Widget.java",
        FINAL_CUTOFF,
        rules,
    )

    assert android.module_id == "module:rxjava-contrib/rxjava-android"
    assert swing.module_id == "module:rxjava-contrib/rxjava-swing"
    assert android.module_id != swing.module_id


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (
            "language-adaptors/rxjava-scala/src/main/scala/rx/lang/scala/Observable.scala",
            "module:language-adaptors/rxjava-scala",
        ),
        (
            "language-adaptors/rxjava-kotlin/src/test/kotlin/rx/lang/kotlin/ObservableTest.kt",
            "module:language-adaptors/rxjava-kotlin",
        ),
        (
            "rxjava-contrib/rxjava-android-samples/samples/src/main/java/example/App.java",
            "module:rxjava-contrib/rxjava-android-samples",
        ),
    ],
)
def test_observed_subproject_languages_map_to_subproject(path, expected, rules):
    result = map_source_path(path, FINAL_CUTOFF, rules)

    assert result.status == "mapped"
    assert result.module_id == expected


def test_root_rename_chain_uses_only_evidence_known_at_cutoff(rules, root_rename_chain):
    path = "rxjava-core/src/main/java/rx/operators/OperatorMap.java"

    at_first_evidence = map_source_path(
        path,
        FIRST_RENAME,
        rules,
        root_rename_chain,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )
    after_first_evidence = map_source_path(
        path,
        SECOND_RENAME,
        rules,
        root_rename_chain,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )
    after_both = map_source_path(
        path,
        FINAL_CUTOFF,
        rules,
        root_rename_chain,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )

    assert at_first_evidence.module_id == "module:core@rxjava-core:rx.operators"
    assert at_first_evidence.applied_evidence_ids == ()
    assert after_first_evidence.module_id == "module:core@rxjava:rx.operators"
    assert after_first_evidence.applied_evidence_ids == ("commit:first:$.changes[0]",)
    assert after_first_evidence.rename_evidence_ids == ("commit:first:$.changes[0]",)
    assert after_both.module_id == "module:core:rx.operators"
    assert len(after_both.applied_evidence_ids) == 2
    assert after_both.rename_evidence_ids == after_both.applied_evidence_ids


def test_exact_file_evidence_is_not_generalized_to_sibling_path(rules, root_rename_chain):
    result = map_source_path(
        "rxjava-core/src/main/java/rx/operators/UnprovenSibling.java",
        FINAL_CUTOFF,
        rules,
        root_rename_chain,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )

    assert result.normalized_path == ("rxjava-core/src/main/java/rx/operators/UnprovenSibling.java")
    assert result.module_id == "module:core@rxjava-core:rx.operators"
    assert result.applied_evidence_ids == ()
    assert result.rename_evidence_ids == ()


def test_cutoff_and_future_rename_evidence_do_not_change_past_output(rules):
    path = "rxjava-core/src/main/java/rx/Observable.java"
    evidence = (
        RenameEvidence(
            previous_path=path,
            current_path="rxjava/src/main/java/rx/Observable.java",
            available_at=FIRST_RENAME,
            evidence_id="commit:at-cutoff:$.changes[0]",
            source_location="$.changes[0]",
        ),
        RenameEvidence(
            previous_path=path,
            current_path="future/src/main/java/rx/Observable.java",
            available_at=FIRST_RENAME + timedelta(seconds=1),
            evidence_id="commit:future:$.changes[0]",
            source_location="$.changes[0]",
        ),
    )

    baseline = map_source_path(
    path,
    FIRST_RENAME,
    rules,
    event_committed_at=FIRST_RENAME - timedelta(days=1),
)
    result = map_source_path(
        path,
        FIRST_RENAME,
        rules,
        evidence,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )

    assert result == baseline
    assert result.applied_evidence_ids == ()
    assert result.rename_evidence_ids == ()


def test_rename_before_source_event_does_not_rewrite_reused_path(rules):
    path = "rxjava-core/src/main/java/rx/Observable.java"
    evidence = (
        RenameEvidence(
            previous_path=path,
            current_path="rxjava/src/main/java/rx/Observable.java",
            available_at=FIRST_RENAME,
            evidence_id="commit:past:$.changes[0]",
            source_location="$.changes[0]",
        ),
    )

    result = map_source_path(
        path,
        FINAL_CUTOFF,
        rules,
        evidence,
        event_committed_at=SECOND_RENAME,
    )

    assert result.normalized_path == path
    assert result.module_id == "module:core@rxjava-core:rx"
    assert result.applied_evidence_ids == ()
    assert result.rename_evidence_ids == ()
    assert result.event_committed_at == SECOND_RENAME


def test_conflicting_exact_rename_targets_are_unresolved(rules):
    path = "src/main/java/rx/Observable.java"
    evidence = (
        RenameEvidence(
            previous_path=path,
            current_path="src/main/java/rx/ObservableA.java",
            available_at=FIRST_RENAME,
            evidence_id="commit:a:$.changes[0]",
            source_location="$.changes[0]",
        ),
        RenameEvidence(
            previous_path=path,
            current_path="src/main/java/rx/ObservableB.java",
            available_at=SECOND_RENAME,
            evidence_id="commit:b:$.changes[0]",
            source_location="$.changes[0]",
        ),
    )

    result = map_source_path(
        path,
        FINAL_CUTOFF,
        rules,
        evidence,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )

    assert result.status == "unresolved"
    assert result.reason_code == "rename_evidence_conflict"
    assert result.normalized_path is None
    assert result.applied_evidence_ids == ()
    assert result.rename_evidence_ids == (
        "commit:a:$.changes[0]",
        "commit:b:$.changes[0]",
    )
    assert result.raw_path == path


def test_rename_cycle_is_unresolved_without_selecting_a_path(rules):
    path_a = "src/main/java/rx/A.java"
    path_b = "src/main/java/rx/B.java"
    evidence = (
        RenameEvidence(
            previous_path=path_a,
            current_path=path_b,
            available_at=FIRST_RENAME,
            evidence_id="commit:forward:$.changes[0]",
            source_location="$.changes[0]",
        ),
        RenameEvidence(
            previous_path=path_b,
            current_path=path_a,
            available_at=SECOND_RENAME,
            evidence_id="commit:back:$.changes[0]",
            source_location="$.changes[0]",
        ),
    )

    result = map_source_path(
        path_a,
        FINAL_CUTOFF,
        rules,
        evidence,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )

    assert result.status == "unresolved"
    assert result.reason_code == "rename_evidence_cycle"
    assert result.normalized_path is None
    assert result.applied_evidence_ids == ()
    assert result.rename_evidence_ids == (
        "commit:forward:$.changes[0]",
        "commit:back:$.changes[0]",
    )
    assert result.raw_path == path_a


@pytest.mark.parametrize("second_time", [FIRST_RENAME, FIRST_RENAME - timedelta(seconds=1)])
def test_non_increasing_rename_chain_time_is_unresolved(second_time, rules):
    path_a = "src/main/java/rx/A.java"
    path_b = "src/main/java/rx/B.java"
    path_c = "src/main/java/rx/C.java"
    evidence = (
        RenameEvidence(
            previous_path=path_a,
            current_path=path_b,
            available_at=FIRST_RENAME,
            evidence_id="commit:first:$.changes[0]",
            source_location="$.changes[0]",
        ),
        RenameEvidence(
            previous_path=path_b,
            current_path=path_c,
            available_at=second_time,
            evidence_id="commit:out-of-order:$.changes[0]",
            source_location="$.changes[0]",
        ),
    )

    result = map_source_path(
        path_a,
        FINAL_CUTOFF,
        rules,
        evidence,
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )

    assert result.status == "unresolved"
    assert result.reason_code == "rename_evidence_time_reversal"
    assert result.normalized_path is None
    assert result.applied_evidence_ids == ()
    assert result.rename_evidence_ids == (
        "commit:first:$.changes[0]",
        "commit:out-of-order:$.changes[0]",
    )
    assert result.raw_path == path_a


def test_rename_expression_preserves_raw_and_previous_paths(rules, root_rename_chain):
    raw_path = "{rxjava-core => rxjava}/src/main/java/rx/Notification.java"
    notification_evidence = RenameEvidence(
        previous_path="rxjava/src/main/java/rx/Notification.java",
        current_path="src/main/java/rx/Notification.java",
        available_at=SECOND_RENAME,
        evidence_id="commit:second:$.changes[1]",
        source_location="$.changes[1]",
    )
    result = map_source_path(
        raw_path,
        FINAL_CUTOFF,
        rules,
        (*root_rename_chain, notification_evidence),
        event_committed_at=FIRST_RENAME - timedelta(days=1),
    )

    assert result.raw_path == raw_path
    assert result.previous_path == "rxjava-core/src/main/java/rx/Notification.java"
    assert result.current_path == "rxjava/src/main/java/rx/Notification.java"
    assert result.normalized_path == "src/main/java/rx/Notification.java"
    assert result.module_id == "module:core:rx"


def test_rename_available_at_comes_from_commit_utc_time():
    rows = [
        {
            "raw_path": "{rxjava-core => rxjava}/src/main/java/rx/Observable.java",
            "commit_sha": "rename-sha",
            "committed_at": FIRST_RENAME,
            "source_path": "$.commits[4].changes[2]",
        }
    ]

    (evidence,) = build_rename_evidence(rows)

    assert evidence.available_at == FIRST_RENAME
    assert evidence.evidence_id == "commit:rename-sha:$.commits[4].changes[2]"
    assert evidence.source_location == "$.commits[4].changes[2]"


def test_rename_evidence_rejects_non_utc_commit_time():
    rows = [
        {
            "raw_path": "old/File.java => new/File.java",
            "commit_sha": "rename-sha",
            "committed_at": datetime(2014, 8, 19, 4, 11, 32),
            "source_path": "$.commits[4].changes[2]",
        }
    ]

    with pytest.raises(ValueError, match="committed_at must be a UTC datetime"):
        build_rename_evidence(rows)


@pytest.mark.parametrize(
    "path",
    [
        "build.gradle",
        "rxjava-core/README.md",
        "language-adaptors/rxjava-scala/build.gradle",
    ],
)
def test_build_and_documentation_paths_are_explicitly_excluded(path, rules):
    result = map_source_path(path, FINAL_CUTOFF, rules)

    assert result.status == "excluded"
    assert result.reason_code == "build_or_documentation_path"


@pytest.mark.parametrize(
    "path",
    [
        "src/spec/java/rx/ObservableSpec.java",
        "src/examples/java/rx/Example.java",
        "src/perf/java/rx/ObservablePerf.java",
        "rxjava/src/perf/java/rx/ObservablePerf.java",
        "rxjava-core/src/perf/java/rx/ObservablePerf.java",
        "extensions/rxjava-swing/src/main/java/rx/SwingObservable.java",
        "template-client/src/main/java/rx/Client.java",
        "template-server/src/main/java/rx/Server.java",
        "rxjava-examples/src/main/java/rx/Example.java",
        "language-adaptors/rxjava-scala/src/examples/scala/rx/lang/Example.scala",
        "language-adaptors/rxjava-jruby/src/spec/ruby/observable_spec.rb",
    ],
)
def test_undecided_source_scopes_are_reported_not_silently_dropped(path, rules):
    result = map_source_path(
        path,
        FINAL_CUTOFF,
        rules,
        source_location="$.commits[7].changes[3]",
        commit_sha="ambiguous-sha",
        event_committed_at=FIRST_RENAME,
    )

    assert result.status == "unresolved"
    assert result.reason_code == "ambiguous_source_scope"
    assert result.source_location == "$.commits[7].changes[3]"
    assert result.commit_sha == "ambiguous-sha"
    assert result.event_committed_at == FIRST_RENAME
    assert result.raw_path == path


def test_config_records_validated_root_scope_and_exceptions(rules):
    first, second = rules["validated_root_rename_commits"]

    assert first["mapping_mode"] == second["mapping_mode"] == "exact_paths_only"
    assert first["available_at"] == "2014-08-19T04:11:32Z"
    assert second["available_at"] == "2014-08-29T21:24:33Z"
    assert [row["supporting_rename_rows"] for row in first["included_scopes"]] == [
        220,
        154,
    ]
    assert first["exceptions"] == [
        {
            "scope": "rxjava-core/src/perf/",
            "rename_rows": 15,
            "handling": "ambiguous_source_scope",
        },
        {
            "scope": "non_source_root_files",
            "rename_rows": 2,
            "handling": "normal source/build/documentation classification",
        },
    ]
    assert [row["supporting_rename_rows"] for row in second["included_scopes"]] == [
        218,
        153,
    ]
    assert second["exceptions"] == [
        {
            "scope": "rxjava/src/perf/",
            "rename_rows": 16,
            "handling": "ambiguous_source_scope",
        }
    ]


def test_unknown_source_root_is_reported(rules):
    result = map_source_path("other/src/main/java/rx/Other.java", FINAL_CUTOFF, rules)

    assert result.status == "unresolved"
    assert result.reason_code == "unknown_source_root"


def test_invalid_rename_expression_is_reported(rules):
    result = map_source_path("old => new => newest", FINAL_CUTOFF, rules)

    assert result.status == "unresolved"
    assert result.reason_code == "unparsed_path_expression"


def test_naive_cutoff_is_rejected(rules):
    with pytest.raises(ValueError, match="UTC"):
        map_source_path("src/main/java/rx/Observable.java", datetime(2015, 1, 1), rules)


def test_naive_source_event_time_is_rejected(rules):
    with pytest.raises(ValueError, match="event_committed_at must be a UTC datetime"):
        map_source_path(
            "src/main/java/rx/Observable.java",
            FINAL_CUTOFF,
            rules,
            event_committed_at=datetime(2015, 1, 1),
        )

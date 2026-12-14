"""Real archive regression: an empty rename side must not invent rx..functions."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from devrescue.data.technical_modules import (
    build_rename_evidence,
    extract_java_package,
    map_source_path,
)
from devrescue.data.technical_paths import parse_source_path


@pytest.mark.parametrize(
    "raw,old,new",
    [
        (
            "rx/{util => }/functions/Action.java",
            "rx/util/functions/Action.java",
            "rx/functions/Action.java",
        ),
        (
            "rx/{ => util}/functions/Action.java",
            "rx/functions/Action.java",
            "rx/util/functions/Action.java",
        ),
    ],
)
def test_empty_brace_component_reconstructs_directory_separators(raw, old, new):
    result = parse_source_path(raw)
    assert result.raw_path == raw
    assert result.previous_path == old
    assert result.current_path == new


@pytest.mark.parametrize("middle", ["", ".", ".."])
def test_invalid_plain_package_component_does_not_become_a_module(middle):
    with pytest.raises(ValueError):
        extract_java_package(f"src/main/java/rx/{middle}/functions/Action.java", "src/main/java")


def test_real_rename_maps_current_and_earlier_file_to_same_valid_package():
    rules = json.loads(Path("config/modules/rules.json").read_text(encoding="utf-8"))
    event_at = datetime(2013, 1, 1, tzinfo=UTC)
    rename_at = datetime(2013, 2, 1, tzinfo=UTC)
    cutoff = datetime(2015, 8, 6, tzinfo=UTC)
    raw = "rxjava-core/src/main/java/rx/{util => }/functions/Action.java"
    evidence = build_rename_evidence(
        [
            {
                "raw_path": raw,
                "commit_sha": "fixture",
                "committed_at": rename_at,
                "source_path": "$.commits[0].changes[0]",
            }
        ]
    )
    earlier = map_source_path(
        "rxjava-core/src/main/java/rx/util/functions/Action.java",
        cutoff,
        rules,
        evidence,
        event_committed_at=event_at,
    )
    current = map_source_path(raw, cutoff, rules, evidence, event_committed_at=rename_at)
    assert earlier.module_id == current.module_id == "module:core@rxjava-core:rx.functions"
    assert current.raw_path == raw
    at_boundary = map_source_path(
        "rxjava-core/src/main/java/rx/util/functions/Action.java",
        rename_at,
        rules,
        evidence,
        event_committed_at=event_at,
    )
    assert at_boundary.module_id == "module:core@rxjava-core:rx.util.functions"

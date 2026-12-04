from copy import deepcopy
from datetime import UTC, datetime

import pytest

from devrescue.data.technical_contributions import deduplicate_contributions


def contribution(**changes):
    row = {
        "commit_sha": "commit-1",
        "developer_id": "dev:a",
        "module_id": "module:rx",
        "committed_at": datetime(2015, 3, 1, tzinfo=UTC),
        "has_main": True,
        "has_test": False,
    }
    return {**row, **changes}


def test_multiple_files_in_same_commit_module_count_once():
    rows = [contribution(), contribution(), contribution()]

    assert deduplicate_contributions(rows) == (contribution(),)


def test_same_commit_in_different_modules_counts_separately():
    rows = [
        contribution(),
        contribution(module_id="module:rx.internal"),
    ]

    result = deduplicate_contributions(rows)

    assert len(result) == 2
    assert {row["module_id"] for row in result} == {
        "module:rx", "module:rx.internal"
    }


def test_main_and_test_flags_are_combined():
    rows = [
        contribution(),
        contribution(has_main=False, has_test=True),
    ]

    assert deduplicate_contributions(rows) == (
        contribution(has_main=True, has_test=True),
    )


def test_different_commits_are_preserved():
    rows = [contribution(), contribution(commit_sha="commit-2")]

    assert len(deduplicate_contributions(rows)) == 2


def test_input_is_not_modified():
    rows = [
        contribution(),
        contribution(has_main=False, has_test=True),
    ]
    original = deepcopy(rows)

    result = deduplicate_contributions(rows)
    result[0]["has_main"] = False

    assert rows == original


def test_order_does_not_change_output():
    rows = [
        contribution(commit_sha="commit-2"),
        contribution(),
        contribution(has_main=False, has_test=True),
    ]

    assert deduplicate_contributions(rows) == deduplicate_contributions(
        reversed(rows)
    )


def test_empty_input():
    assert deduplicate_contributions([]) == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"developer_id": "dev:b"},
        {"committed_at": datetime(2015, 3, 2, tzinfo=UTC)},
    ],
)
@pytest.mark.parametrize("module_id", ["module:rx", "module:other"])
def test_conflicting_commit_metadata_is_rejected(changes, module_id):
    rows = [
        contribution(),
        contribution(**changes, module_id=module_id),
    ]

    with pytest.raises(ValueError, match="Conflicting"):
        deduplicate_contributions(rows)


@pytest.mark.parametrize(
    "changes",
    [
        {"commit_sha": ""},
        {"developer_id": None},
        {"developer_id": "a"},
        {"module_id": "rx"},
        {"committed_at": "2015-03-01T00:00:00Z"},
        {"committed_at": datetime(2015, 3, 1)},
        {"has_main": 1},
        {"has_test": None},
        {"has_main": False, "has_test": False},
    ],
)
def test_invalid_contribution_is_rejected(changes):
    with pytest.raises(ValueError):
        deduplicate_contributions([contribution(**changes)])

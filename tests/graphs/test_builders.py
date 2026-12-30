from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from contracts.types import AsOfEventBundle, Metadata
from devrescue.graphs.builders import build_snapshot, build_undirected_social_edges

END = datetime(2015, 8, 6, tzinfo=UTC)
START = datetime(2015, 2, 6, tzinfo=UTC)
MID = START + timedelta(days=1)


def comment(i, source="dev:a", destination="dev:b", at=MID):
    return {
        "event_id": f"comment:{i}",
        "commenter_id": source,
        "author_id": destination,
        "created_at": at,
    }


def contribution(sha="one", developer="dev:c", module="module:m", at=MID, **flags):
    return {
        "commit_sha": sha,
        "developer_id": developer,
        "module_id": module,
        "committed_at": at,
        "has_main": True,
        "has_test": False,
        **flags,
    }


def bundle(comments=(), contributions=()):
    return AsOfEventBundle(
        metadata=Metadata(
            run_id="fixture:one",
            source_manifest_hash="source-hash",
            config_hash="config-hash",
            analysis_cutoff=END,
            purpose="asof",
            status="partial",
            warnings=("coverage_warning",),
        ),
        developers=({"developer_id": "dev:unused"},),
        comments=tuple(comments),
        contributions=tuple(contributions),
        module_map=(),
        quality={"coverage_complete": False},
    )


def test_historical_does_not_add_technical_developers_to_social_network():
    result = build_snapshot(bundle([comment(1)], [contribution()]), None, END, "historical")
    assert result.social_nodes == ("dev:a", "dev:b")
    assert result.technical_developers == ("dev:c",)
    assert result.modules == ("module:m",)
    assert "dev:unused" not in result.social_nodes


def test_ml_preserves_technical_isolates_in_u6():
    result = build_snapshot(bundle([comment(1)], [contribution()]), START, END, "ml")
    assert result.social_nodes == ("dev:a", "dev:b", "dev:c")
    assert result.social_edges == ({"src": "dev:a", "dst": "dev:b", "weight": 1},)


def test_two_and_three_comments_project_to_five():
    comments = [comment(1), comment(2)] + [comment(i, "dev:b", "dev:a") for i in (3, 4, 5)]
    result = build_snapshot(bundle(comments), None, END, "historical")
    assert result.social_edges == (
        {"src": "dev:a", "dst": "dev:b", "weight": 2},
        {"src": "dev:b", "dst": "dev:a", "weight": 3},
    )
    assert build_undirected_social_edges(result) == ({"src": "dev:a", "dst": "dev:b", "weight": 5},)


def test_shared_module_does_not_create_social_edge():
    rows = [contribution(), contribution("two", developer="dev:d")]
    result = build_snapshot(bundle(contributions=rows), START, END, "ml")
    assert result.social_nodes == ("dev:c", "dev:d")
    assert result.social_edges == ()
    assert build_undirected_social_edges(result) == ()


def test_commit_module_weight_deduplicates_files_and_merges_source_flags():
    rows = [contribution(), contribution(has_main=False, has_test=True), contribution("two")]
    result = build_snapshot(bundle(contributions=rows), None, END, "historical")
    assert result.technical_edges == (
        {"developer_id": "dev:c", "module_id": "module:m", "weight": 2},
    )


def test_start_included_end_excluded_for_both_event_types():
    comments = [
        comment(1, at=START - timedelta(seconds=1)),
        comment(2, at=START),
        comment(3, at=END),
    ]
    rows = [
        contribution("old", at=START - timedelta(seconds=1)),
        contribution("in", at=START),
        contribution("future", at=END),
    ]
    result = build_snapshot(bundle(comments, rows), START, END, "ml")
    assert result.social_edges[0]["weight"] == result.technical_edges[0]["weight"] == 1


def test_technical_active_social_fields_are_explicitly_unused():
    result = build_snapshot(bundle([comment(1)], [contribution()]), START, END, "technical_active")
    assert result.social_nodes == result.social_edges == ()
    assert result.technical_edges
    assert result.metadata.purpose == "technical_active"


def test_historical_includes_old_events_but_ml_does_not():
    old = START - timedelta(days=10)
    events = bundle([comment(1, at=old)], [contribution(at=old)])
    assert build_snapshot(events, None, END, "historical").technical_edges
    ml = build_snapshot(events, START, END, "ml")
    assert ml.social_nodes == ml.social_edges == ml.technical_edges == ()


def test_input_not_modified_and_provenance_and_warnings_preserved():
    events = bundle([comment(1)], [contribution()])
    original = deepcopy(events)
    result = build_snapshot(events, START, END, "ml")
    result.technical_edges[0]["weight"] = 99
    assert events == original
    assert result.metadata.run_id == events.metadata.run_id
    assert result.metadata.source_manifest_hash == "source-hash"
    assert result.metadata.config_hash == "config-hash"
    assert result.metadata.status == "partial"
    assert result.metadata.warnings == ("coverage_warning",)
    assert (result.metadata.window_start, result.metadata.window_end) == (START, END)


def test_no_later_asof_bundle_for_earlier_window_end():
    with pytest.raises(ValueError, match="as-of cutoff"):
        build_snapshot(bundle(), START, END - timedelta(days=1), "ml")


@pytest.mark.parametrize("purpose", ["historical", "technical_active", "ml"])
def test_empty_input_is_an_empty_graph(purpose):
    result = build_snapshot(bundle(), None if purpose == "historical" else START, END, purpose)
    assert (
        result.social_nodes == result.social_edges == result.technical_edges == result.modules == ()
    )


@pytest.mark.parametrize(
    "purpose,start",
    [("historical", START), ("ml", None), ("technical_active", None), ("bad", START)],
)
def test_invalid_purpose_window_combinations_rejected(purpose, start):
    with pytest.raises(ValueError):
        build_snapshot(bundle(), start, END, purpose)


def test_incompatible_schema_and_failed_source_are_not_successful_graphs():
    events = bundle()
    for change in ({"schema_version": 2}, {"status": "error"}, {"status": "unsupported"}):
        bad = replace(events, metadata=replace(events.metadata, **change))
        with pytest.raises(ValueError):
            build_snapshot(bad, None, END, "historical")


@pytest.mark.parametrize("version", [3.0, "3", True, False, None, 2, 4])
@pytest.mark.parametrize("purpose", ["historical", "technical_active", "ml"])
def test_schema_requires_integer_three_for_every_view(version, purpose):
    events = bundle([comment(1)], [contribution()])
    bad = replace(events, metadata=replace(events.metadata, schema_version=version))
    with pytest.raises(ValueError, match="schema_version"):
        build_snapshot(bad, None if purpose == "historical" else START, END, purpose)


@pytest.mark.parametrize("case", ["start", "end", "comment", "contribution"])
def test_non_utc_dates_rejected(case):
    start, end = START, END
    events = bundle([comment(1)], [contribution()])
    if case == "start":
        start = start.replace(tzinfo=None)
    elif case == "end":
        end = end.replace(tzinfo=None)
    elif case == "comment":
        events = bundle([comment(1, at=MID.replace(tzinfo=None))])
    else:
        events = bundle(contributions=[contribution(at=MID.replace(tzinfo=None))])
    with pytest.raises(ValueError, match="UTC"):
        build_snapshot(events, start, end, "ml")


@pytest.mark.parametrize("comments", [[comment(1), comment(1)], [comment(1, "dev:a", "dev:a")]])
def test_unclean_comments_are_rejected_not_recleaned(comments):
    with pytest.raises(ValueError, match="Clean comments"):
        build_snapshot(bundle(comments), None, END, "historical")


def test_sorted_output_is_independent_of_event_order():
    comments = [comment(1), comment(2, "dev:b", "dev:a")]
    rows = [contribution("one"), contribution("two", developer="dev:d")]
    a = build_snapshot(bundle(comments, rows), START, END, "ml")
    b = build_snapshot(bundle(reversed(comments), reversed(rows)), START, END, "ml")
    assert a == b


@pytest.mark.parametrize("changes", [{"developer": "dev:"}, {"module": "module:"}])
def test_empty_identity_keys_are_not_graph_nodes(changes):
    with pytest.raises(ValueError):
        build_snapshot(bundle(contributions=[contribution(**changes)]), None, END, "historical")

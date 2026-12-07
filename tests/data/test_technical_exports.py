import csv
import hashlib
import json
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from contracts.types import GraphSnapshot, Metadata, TechnicalEventBundle
from devrescue.data.technical import resolve_technical_events
from devrescue.data.technical_exports import export_technical_artifacts

CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)


def test_provider_output_exports_deduplicated_contributions_and_unresolved_quality(tmp_path):
    at = datetime(2015, 3, 1, tzinfo=UTC)
    rules = json.loads(Path("config/modules/rules.json").read_text())
    rows = tuple(
        {
            "commit_sha": "fixture-sha",
            "raw_author_key": "fixture:author",
            "raw_path": path,
            "committed_at": at,
        }
        for path in ("src/main/java/rx/Example.java", "src/test/java/rx/ExampleTest.java")
    )
    rows += (
        {
            "commit_sha": "fixture-unmatched",
            "raw_author_key": "fixture:unknown",
            "raw_path": "src/main/java/rx/Other.java",
            "committed_at": at,
        },
    )
    identities = (
        {
            "raw_author_key": "fixture:author",
            "developer_id": "dev:a",
            "available_at": at,
            "status": "verified",
            "evidence_type": "fixture",
            "evidence_id": "fixture:identity",
        },
    )
    result = resolve_technical_events(rows, identities, CUTOFF, rules)
    export_technical_artifacts(result, tmp_path / "provider", data_mode="fixture")
    with (tmp_path / "provider/contributions.csv").open(newline="") as stream:
        (contribution,) = csv.DictReader(stream)
    assert contribution["has_main"] == contribution["has_test"] == "true"
    quality = json.loads((tmp_path / "provider/quality_report.json").read_text())
    assert quality["quality"]["contribution_count"] == 1
    assert quality["quality"]["reason_counts"]["identity_unresolved"] == 1


def bundle():
    return TechnicalEventBundle(
        metadata=Metadata(
            run_id="fixture:exports",
            source_manifest_hash="",
            config_hash="rules-hash",
            analysis_cutoff=CUTOFF,
            purpose="historical",
            status="partial",
            warnings=("caller_source_manifest_unavailable",),
        ),
        contributions=(
            {
                "commit_sha": "fixture-sha",
                "developer_id": "dev:a",
                "module_id": "module:m",
                "committed_at": datetime(2015, 3, 1, tzinfo=UTC),
                "has_main": True,
                "has_test": False,
            },
        ),
        module_map=(
            {
                "raw_path": "src/main/java/rx/Example.java",
                "module_id": "module:m",
                "rule_id": "fixture",
                "valid_from": datetime(2015, 3, 1, tzinfo=UTC),
                "valid_to": None,
                "evidence_id": "fixture:evidence",
                "identity_evidence_ids": ("identity:1", "identity:2"),
                "source_record": {"source_path": "$.commits[0].changes[0]"},
            },
        ),
        quality={"coverage_complete": False, "unresolved_records": ({"reason": "fixture"},)},
    )


def snapshot(metadata, purpose="ml"):
    return GraphSnapshot(
        metadata=replace(metadata, purpose=purpose),
        social_nodes=("dev:a", "dev:technical-isolate"),
        social_edges=(),
        technical_developers=("dev:a",),
        modules=("module:m",),
        technical_edges=({"developer_id": "dev:a", "module_id": "module:m", "weight": 1},),
    )


def test_csv_and_json_preserve_values_provenance_and_partial_status(tmp_path):
    technical = bundle()
    original = deepcopy(technical)
    output = tmp_path / "exports"
    export_technical_artifacts(
        technical, output, data_mode="fixture", snapshots=(snapshot(technical.metadata),)
    )
    with (output / "contributions.csv").open(newline="", encoding="utf-8") as stream:
        (row,) = csv.DictReader(stream)
    assert row["has_main"] == "true"
    assert row["has_test"] == "false"
    assert row["committed_at"] == "2015-03-01T00:00:00+00:00"
    with (output / "module_map.csv").open(newline="", encoding="utf-8") as stream:
        (row,) = csv.DictReader(stream)
    assert row["valid_to"] == ""
    assert json.loads(row["identity_evidence_ids"]) == ["identity:1", "identity:2"]
    assert json.loads(row["source_record"])["source_path"] == "$.commits[0].changes[0]"
    quality = json.loads((output / "quality_report.json").read_text())
    assert quality["metadata"]["status"] == "partial"
    assert quality["metadata"]["source_manifest_hash"] == ""
    assert quality["metadata"]["warnings"] == ["caller_source_manifest_unavailable"]
    assert quality["quality"]["coverage_complete"] is False
    graph = json.loads((output / "snapshot_ml.json").read_text())
    assert graph["data_mode"] == "fixture"
    assert "dev:technical-isolate" in graph["snapshot"]["social_nodes"]
    assert technical == original


def test_output_hashes_and_bytes_are_reproducible(tmp_path):
    export_technical_artifacts(bundle(), tmp_path / "one", data_mode="fixture")
    export_technical_artifacts(bundle(), tmp_path / "two", data_mode="fixture")
    manifest = json.loads((tmp_path / "one/technical_artifacts.json").read_text())
    for path in (tmp_path / "one").iterdir():
        assert path.read_bytes() == (tmp_path / "two" / path.name).read_bytes()
        if path.name != "technical_artifacts.json":
            assert (
                hashlib.sha256(path.read_bytes()).hexdigest()
                == (manifest["files"][path.name]["sha256"])
            )


def test_empty_tables_keep_headers_without_fabricating_rows(tmp_path):
    export_technical_artifacts(
        replace(bundle(), contributions=(), module_map=()), tmp_path / "empty", data_mode="fixture"
    )
    for name in ("contributions.csv", "module_map.csv"):
        with (tmp_path / "empty" / name).open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            assert reader.fieldnames
            assert list(reader) == []


def test_previous_run_is_not_overwritten(tmp_path):
    output = tmp_path / "run"
    export_technical_artifacts(bundle(), output, data_mode="fixture")
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    with pytest.raises(FileExistsError):
        export_technical_artifacts(bundle(), output, data_mode="real")
    assert {p.name: p.read_bytes() for p in output.iterdir()} == before


@pytest.mark.parametrize("case", ["mode", "schema", "failed", "cutoff", "duplicate", "naive"])
def test_invalid_artifacts_are_rejected_before_any_output(tmp_path, case):
    technical = bundle()
    graphs = ()
    mode = "fixture"
    if case == "mode":
        mode = "unknown"
    elif case == "schema":
        technical = replace(technical, metadata=replace(technical.metadata, schema_version=2))
    elif case == "failed":
        technical = replace(technical, metadata=replace(technical.metadata, status="error"))
    elif case == "cutoff":
        graphs = (
            snapshot(replace(technical.metadata, analysis_cutoff=datetime(2014, 1, 1, tzinfo=UTC))),
        )
    elif case == "duplicate":
        graphs = (snapshot(technical.metadata), snapshot(technical.metadata))
    else:
        technical = replace(
            technical,
            metadata=replace(technical.metadata, analysis_cutoff=CUTOFF.replace(tzinfo=None)),
        )
    with pytest.raises(ValueError):
        export_technical_artifacts(
            technical, tmp_path / "invalid", data_mode=mode, snapshots=graphs
        )
    assert not (tmp_path / "invalid").exists()

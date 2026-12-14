"""Read-only Person 2 acceptance: existing producers, no labels or model training."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from contracts.types import AsOfEventBundle
from devrescue.context import subtract_calendar_months
from devrescue.data.asof import prepare_social_from_raw
from devrescue.data.canonical_identity import build_canonical_identity_dictionary
from devrescue.data.raw_io import read_raw_input
from devrescue.data.sha_reference import load_sha_reference, verify_sha_reference_csv
from devrescue.data.technical import resolve_technical_events
from devrescue.data.technical_exports import export_technical_artifacts
from devrescue.data.technical_input import (
    build_technical_identities,
    consume_technical_inputs,
    load_technical_package,
    normalize_commit_files,
)
from devrescue.graphs.builders import build_snapshot

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--repo", type=Path, default=Path.cwd())
parser.add_argument("--package", type=Path, required=True)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--reference-dir", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
pin = "9f8c90c4518b3786998e3e178de9b4d551887ea68ee85f7f8306d71d2c5354ba"
events, identities, provenance = load_technical_package(args.package, expected_manifest_sha256=pin)
rules = json.loads((args.repo / "config/modules/rules.json").read_text())
source_manifest = (args.repo / "docs/source_manifest.json").read_bytes()
assert hashlib.sha256(source_manifest).hexdigest() == provenance["source_manifest_hash"]
assert hashlib.sha256(args.source.read_bytes()).hexdigest() == (
    "26ee30127519346a8b1e1530a5227e341ce3a395d8e4515492db7408d396d10c"
)
reference = load_sha_reference(
    args.reference_dir / "sha_identity_reference_v1.json",
    args.reference_dir / "manifest.json",
    args.source,
    expected_version="rxjava-sha-account-2026-12-06-v1",
    expected_manifest_sha256="7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852",
)
verify_sha_reference_csv(args.reference_dir / "sha_identity_reference_v1.csv", reference)
raw = read_raw_input(args.source)
canonical = build_canonical_identity_dictionary(raw, reference)
expected_identities, conflicts = build_technical_identities(reference, canonical)
assert expected_identities == identities and normalize_commit_files(raw) == events
assert all(row["available_at"] is None for row in identities)
assert provenance["identity_provenance"]["observed_until"] is None
result = consume_technical_inputs(events, identities, provenance, rules)
scope = {row["commit_sha"] for row in result.module_map if row.get("module_id") is not None}
linked = {row["commit_sha"] for row in result.contributions}
bad = [
    {
        "source_path": row["source_location"],
        "raw_path": row["raw_path"],
        "module_id": row["module_id"],
        "status": row["status"],
    }
    for row in result.module_map
    if (row.get("module_id") or "").startswith("module:core")
    and any(not segment for segment in row["module_id"].rsplit(":", 1)[-1].split("."))
]
summary = {
    "scope_commits": len(scope),
    "matched_scope_commits": len(linked),
    "scope_commits_without_contributions": len(scope - linked),
    "contributions": len(result.contributions),
    "module_map_status": result.quality["status_counts"],
    "module_map_reasons": result.quality["reason_counts"],
    "invalid_package_rows": bad,
}
expected_comments = [226, 736, 1489, 1887, 2409]
views = {}
final_graphs = []
for day, expected_comments_count in zip(
    ["2013-07-01", "2014-01-01", "2014-07-01", "2015-01-01", "2015-08-06"],
    expected_comments,
    strict=True,
):
    cutoff = datetime.fromisoformat(day + "T00:00:00+00:00")
    print("Checking cutoff", day, flush=True)
    technical = (
        result
        if day == "2015-08-06"
        else resolve_technical_events(
            events,
            tuple(
                r
                for r in identities
                if r["raw_author_key"] not in provenance["excluded_account_keys"]
            ),
            cutoff,
            rules,
        )
    )
    social = prepare_social_from_raw(raw, cutoff).social
    assert len(social.comments) == expected_comments_count
    comments = tuple(
        {
            "event_id": r.event_id,
            "created_at": r.created_at,
            "commenter_id": r.commenter_id,
            "author_id": r.author_id,
        }
        for r in social.comments
    )
    asof = AsOfEventBundle(
        metadata=technical.metadata,
        developers=(),
        comments=comments,
        contributions=technical.contributions,
        module_map=technical.module_map,
        quality=technical.quality,
    )
    current = {}
    purposes = [("H", None, "historical"), ("R12", 12, "technical_active"), ("F6", 6, "ml")]
    for name, months, purpose in purposes:
        start = subtract_calendar_months(cutoff, months) if months else None
        graph = build_snapshot(asof, start, cutoff, purpose)
        accepted = [
            r for r in technical.contributions if start is None or r["committed_at"] >= start
        ]
        counts = Counter((r["developer_id"], r["module_id"]) for r in accepted)
        assert counts == Counter(
            {(r["developer_id"], r["module_id"]): r["weight"] for r in graph.technical_edges}
        )
        window_comments = [r for r in comments if start is None or r["created_at"] >= start]
        endpoints = {x for r in window_comments for x in (r["commenter_id"], r["author_id"])}
        if purpose == "historical":
            assert set(graph.social_nodes) == endpoints
        if purpose == "technical_active":
            assert graph.social_nodes == graph.social_edges == ()
        if purpose == "ml":
            assert set(graph.social_nodes) == endpoints | set(graph.technical_developers)
        current[name] = {
            "social_nodes": len(graph.social_nodes),
            "social_edges": len(graph.social_edges),
            "technical_developers": len(graph.technical_developers),
            "modules": len(graph.modules),
            "technical_edges": len(graph.technical_edges),
        }
        if day == "2015-08-06":
            final_graphs.append(graph)
    views[day] = current
assert len({(r["commit_sha"], r["module_id"]) for r in result.contributions}) == len(
    result.contributions
)
assert all(r["committed_at"] < datetime(2015, 8, 6, tzinfo=UTC) for r in result.contributions)
summary.update(
    {
        "views": views,
        "identity_rows": len(identities),
        "file_events": len(events),
        "source_and_reference_records_equal": True,
        "identity_conflicts": len(conflicts),
        "identity_provenance": provenance["identity_provenance"],
        "consumer_source_sha256": {
            p: hashlib.sha256((args.repo / p).read_bytes()).hexdigest()
            for p in [
                "src/devrescue/data/technical.py",
                "src/devrescue/data/technical_paths.py",
                "src/devrescue/data/technical_modules.py",
                "config/modules/rules.json",
            ]
        },
        "warnings": list(result.metadata.warnings),
        "status": result.metadata.status,
        "ml_labels_generated": False,
        "rf_trained": False,
        "verification_limit": "Archive ZIP and saved Zenodo metadata files were not available for rehashing; primary JSON and SHA reference were independently checked.",
    }
)
args.output.mkdir(parents=True, exist_ok=False)
(args.output / "acceptance.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
export_technical_artifacts(
    result, args.output / "technical_exports", data_mode="real", snapshots=tuple(final_graphs)
)
print(
    json.dumps(
        {
            k: v
            for k, v in summary.items()
            if k
            in [
                "scope_commits",
                "matched_scope_commits",
                "scope_commits_without_contributions",
                "contributions",
                "module_map_status",
            ]
        },
        indent=2,
    )
)

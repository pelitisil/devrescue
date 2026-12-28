"""Read-only Adamic–Adar audit of the two unsampled training periods."""

import argparse
import hashlib
import json
import math
from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from statistics import fmean, median

import networkx as nx

from contracts.types import FEATURE_COLUMNS, GraphSnapshot
from devrescue.config import load_config
from devrescue.data.event_provider import prepare_ml_event_inputs
from devrescue.data.raw_io import load_events
from devrescue.ml.candidates import _validate_ml_snapshot
from devrescue.ml.coverage import LIMITATION, validate_proxy
from devrescue.ml.dataset import PreparedSplit, _assemble, _provider_quality
from devrescue.ml.splits import _EXPECTED_SPLITS, SplitPeriod

PERIODS = tuple(SplitPeriod(n, *_EXPECTED_SPLITS[n]) for n in ("train_a", "train_b"))
POLICY = "retrospective_sha_standardization"
OUTPUT = Path("artifacts/ml-adamic-adar")
TOL = 1e-12


def social_graph(snapshot: GraphSnapshot):
    developers, neighbors, _, _ = _validate_ml_snapshot(snapshot)
    return {u: neighbors.get(u, set()) for u in developers}


def adamic_adar(graph, u, v):
    if u == v:
        raise ValueError("Expected distinct developers.")
    common = graph[u] & graph[v]
    return math.fsum(1.0 / math.log(len(graph[w])) for w in sorted(common))


def close(a, b):
    return math.isclose(a, b, abs_tol=TOL, rel_tol=TOL)


def mixed_groups(observations):
    # Group identical vectors first. Connected components also merge near-equal
    # vectors across rounding boundaries, without choosing an arbitrary anchor.
    values = defaultdict(list)
    for row, aa in observations:
        values[tuple(row[k] for k in FEATURE_COLUMNS)].append((aa, row["y"]))
    links = nx.Graph()
    links.add_nodes_from(values)
    for a, b in combinations(values, 2):
        if all(close(x, y) for x, y in zip(a, b, strict=True)):
            links.add_edge(a, b)

    result = dict(
        mixed=0,
        fully_separated=0,
        partially_separated=0,
        unchanged=0,
        opposite_pairs_before=0,
        opposite_pairs_remaining=0,
    )
    for component in nx.connected_components(links):
        entries = sorted(item for vector in component for item in values[vector])
        positives = sum(label for _, label in entries)
        before = positives * (len(entries) - positives)
        if not before:
            continue
        # Sorted adjacent ties implement the same transitive tolerance for AA.
        remaining = 0
        counts = [0, 0]
        previous = None
        for aa, label in entries:
            if previous is not None and not close(previous, aa):
                counts = [0, 0]
            remaining += counts[1 - label]
            counts[label] += 1
            previous = aa
        result["mixed"] += 1
        result["opposite_pairs_before"] += before
        result["opposite_pairs_remaining"] += remaining
        if remaining == 0:
            result["fully_separated"] += 1
        elif remaining == before:
            result["unchanged"] += 1
        else:
            result["partially_separated"] += 1
    return result


def describe(values):
    if not values:
        return {"count": 0}
    return dict(
        count=len(values),
        zeros=values.count(0.0),
        minimum=min(values),
        median=median(values),
        mean=fmean(values),
        maximum=max(values),
    )


def summarize(observations):
    return {
        "positive": describe([aa for row, aa in observations if row["y"] == 1]),
        "negative": describe([aa for row, aa in observations if row["y"] == 0]),
        "six_feature_groups": mixed_groups(observations),
    }


def audit(clean, proxy):
    validate_proxy(proxy)
    identity = clean.quality["identity_provenance"]
    if identity["identity_policy"] != POLICY or identity["observed_until"] is not None:
        raise ValueError("Unexpected identity policy or coverage.")
    contexts, prepared = {}, {}
    for period in PERIODS:
        inputs = prepare_ml_event_inputs(clean, period)
        ctx = inputs.context
        if inputs.observed_until is not None or inputs.horizon_status != "INCOMPLETE_HORIZON":
            raise ValueError("Unexpected provider horizon.")
        for source in (clean.quality, ctx.quality, ctx.quality["technical"]):
            if source.get("label_horizon_status", inputs.horizon_status) != inputs.horizon_status:
                raise ValueError("Conflicting horizon status.")
            for record in (source, source.get("identity_provenance", {})):
                if record.get("observed_until") is not None or proxy.keys() & record.keys():
                    raise ValueError("Conflicting provider coverage.")
        contexts[period.name] = ctx
        prepared[period.name] = PreparedSplit(
            ctx.ml_snapshot, ctx.history_social_pairs, inputs.target_comments, inputs.observed_until
        )
    quality = _provider_quality(clean, contexts)
    dataset = _assemble(PERIODS, prepared, proxy)
    graphs = {name: social_graph(split.snapshot) for name, split in prepared.items()}
    observations = [
        (row, adamic_adar(graphs[row["split"]], row["u"], row["v"])) for row in dataset.rows
    ]
    return {
        "scope": "Descriptive training data only. No predictive performance measured.",
        "feature_columns": FEATURE_COLUMNS,
        "additional_statistic": "adamic_adar",
        "tolerance": {"absolute": TOL, "relative": TOL},
        "source_manifest_hash": clean.metadata.source_manifest_hash,
        "config_hash": clean.metadata.config_hash,
        "identity_provenance": identity,
        "warnings": quality["warnings"],
        "status": quality["status"],
        "coverage": dict(proxy, observed_until=None, label_horizon_status="INCOMPLETE_HORIZON"),
        "limitation": LIMITATION,
        "periods": {
            p.name: {
                "feature_start": p.feature_start.isoformat(),
                "cutoff": p.cutoff.isoformat(),
                "label_end": p.label_end.isoformat(),
                **summarize([item for item in observations if item[0]["split"] == p.name]),
            }
            for p in PERIODS
        },
        "pooled": summarize(observations),
    }


def protected_hashes():
    root = Path("artifacts")
    files = {
        root / "ml" / name
        for name in (
            "evaluation_model.joblib",
            "model_card.json",
            "evaluation.json",
            "feature_columns.json",
        )
    }
    files.update(root.rglob("*.zip"))
    hashes = {}
    for path in sorted(files):
        with path.open("rb") as stream:
            hashes[path.as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return hashes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha-reference-dir", type=Path, required=True)
    parser.add_argument("--assume-last-pr-coverage", action="store_true", required=True)
    args = parser.parse_args(argv)
    OUTPUT.mkdir(parents=True, exist_ok=False)
    before = protected_hashes()
    try:
        config = load_config("config/default.json")
        config = replace(
            config,
            values=config.values
            | {
                "identity_policy": POLICY,
                "sha_reference_dir": str(args.sha_reference_dir.expanduser().resolve()),
            },
        )
        ml = json.loads((config.root / "config/ml.json").read_text(encoding="utf-8"))
        report = audit(load_events(config), ml["assumed_coverage"])
    finally:
        after = protected_hashes()
        with (OUTPUT / "sha256.json").open("x", encoding="utf-8") as stream:
            json.dump(
                {"before": before, "after": after, "match": before == after}, stream, indent=2
            )
        if before != after:
            raise RuntimeError("Protected file hashes changed.")
    with (OUTPUT / "summary.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)


if __name__ == "__main__":
    main()

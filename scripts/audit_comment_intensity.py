"""Describe F6 comment participation on the two unsampled training periods."""

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from contracts.types import FEATURE_COLUMNS
from devrescue.config import load_config
from devrescue.data.asof import get_events_asof
from devrescue.data.event_provider import prepare_ml_event_inputs
from devrescue.data.raw_io import load_events
from devrescue.ml.coverage import LIMITATION, validate_proxy
from devrescue.ml.dataset import PreparedSplit, _assemble, _provider_quality
from devrescue.ml.splits import _EXPECTED_SPLITS, SplitPeriod
from scripts.audit_adamic_adar import TOL, protected_hashes, summarize

OUTPUT = Path("artifacts/ml-comment-intensity")
POLICY = "retrospective_sha_standardization"
PERIODS = tuple(SplitPeriod(n, *_EXPECTED_SPLITS[n]) for n in ("train_a", "train_b"))


def participation(comments, snapshot, period):
    """Count both roles per clean event and reconcile against the directed F6 graph."""
    developers = set(snapshot.social_nodes) | set(snapshot.technical_developers)
    counts = Counter(dict.fromkeys(developers, 0))
    directions = Counter()
    for event in comments:
        if period.feature_start <= event["created_at"] < period.cutoff:
            commenter, owner = event["commenter_id"], event["author_id"]
            counts[commenter] += 1
            counts[owner] += 1
            directions[commenter, owner] += 1

    weighted = Counter()
    edges = Counter()
    for edge in snapshot.social_edges:
        src, dst, weight = edge["src"], edge["dst"], edge["weight"]
        weighted[src] += weight
        weighted[dst] += weight
        edges[src, dst] += weight
    if set(counts) != developers or counts != weighted or directions != edges:
        raise ValueError(f"{period.name}: F6 comments and directed social weights disagree.")
    return counts


def pair_intensity(counts, u, v):
    return min(counts[u], counts[v])


def audit(clean, proxy):
    validate_proxy(proxy)
    identity = clean.quality["identity_provenance"]
    if identity["identity_policy"] != POLICY or identity["observed_until"] is not None:
        raise ValueError("Unexpected source identity or horizon.")

    contexts, prepared, counts = {}, {}, {}
    for period in PERIODS:
        inputs = prepare_ml_event_inputs(clean, period)
        ctx = inputs.context
        if inputs.observed_until is not None or inputs.horizon_status != "INCOMPLETE_HORIZON":
            raise ValueError("Unexpected provider horizon.")
        history = get_events_asof(clean, period.cutoff)
        if history.metadata.analysis_cutoff != period.cutoff:
            raise ValueError(f"{period.name}: unexpected event cutoff.")
        for source in (clean.quality, history.quality, ctx.quality, ctx.quality["technical"]):
            if source.get("label_horizon_status", inputs.horizon_status) != inputs.horizon_status:
                raise ValueError("Conflicting horizon status.")
            provenance = source.get("identity_provenance", identity)
            if provenance != identity:
                raise ValueError("Conflicting identity provenance.")
            if source.get("observed_until") is not None or proxy.keys() & (
                source.keys() | provenance.keys()
            ):
                raise ValueError("Conflicting provider coverage.")
        counts[period.name] = participation(history.comments, ctx.ml_snapshot, period)
        contexts[period.name] = ctx
        prepared[period.name] = PreparedSplit(
            ctx.ml_snapshot, ctx.history_social_pairs, inputs.target_comments, inputs.observed_until
        )

    quality = _provider_quality(clean, contexts)
    dataset = _assemble(PERIODS, prepared, proxy)
    observations = [
        (row, pair_intensity(counts[row["split"]], row["u"], row["v"])) for row in dataset.rows
    ]
    return {
        "scope": "Descriptive training data only. No predictive performance measured.",
        "feature_columns": FEATURE_COLUMNS,
        "additional_statistic": "min(S(u), S(v))",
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
                "comment_count": sum(counts[p.name].values()) // 2,
                "zero_participation": sum(v == 0 for v in counts[p.name].values()),
                "directed_weights_match": True,
                **summarize([item for item in observations if item[0]["split"] == p.name]),
            }
            for p in PERIODS
        },
        "pooled": summarize(observations),
    }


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
        validate_proxy(ml["assumed_coverage"])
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
        json.dump(report, stream, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()

"""Exploratory 5x/10x sampling comparison on three fixed historical periods."""

import argparse
import json
import random
from dataclasses import replace
from operator import itemgetter
from pathlib import Path

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

from contracts.types import FEATURE_COLUMNS
from devrescue.config import load_config
from devrescue.data.event_provider import prepare_ml_event_inputs
from devrescue.data.raw_io import load_events
from devrescue.ml.coverage import LIMITATION, validate_proxy
from devrescue.ml.dataset import PreparedSplit, _assemble, _provider_quality
from devrescue.ml.splits import _EXPECTED_SPLITS, SplitPeriod

OUTPUT = Path("artifacts/ml-negative-ratios")
POLICY = "retrospective_sha_standardization"
PERIODS = tuple(
    SplitPeriod(name, *_EXPECTED_SPLITS[name]) for name in ("train_a", "train_b", "validation")
)
EXPECTED = {"train_a": (261, 8), "train_b": (1072, 5), "validation": (2262, 14)}
BASELINE = {"threshold": 0.2, "TP": 6, "FP": 48, "FN": 8, "TN": 2200}
RF = dict(
    n_estimators=300,
    max_depth=8,
    min_samples_leaf=2,
    class_weight="balanced_subsample",
    random_state=42,
)
KEY = itemgetter("cutoff", "u", "v")


def prepare(reference: Path):
    config = load_config("config/default.json")
    config = replace(
        config,
        values=config.values
        | {
            "identity_policy": POLICY,
            "sha_reference_dir": str(reference.expanduser().resolve()),
        },
    )
    proxy = json.loads((config.root / "config/ml.json").read_text(encoding="utf-8"))[
        "assumed_coverage"
    ]
    validate_proxy(proxy)
    clean = load_events(config)
    provenance = clean.quality["identity_provenance"]
    if provenance["identity_policy"] != POLICY or provenance["observed_until"] is not None:
        raise ValueError("Unexpected source provenance.")
    prepared, contexts = {}, {}
    for period in PERIODS:
        events = prepare_ml_event_inputs(clean, period)
        context = events.context
        if events.horizon_status != "INCOMPLETE_HORIZON" or events.observed_until is not None:
            raise ValueError(f"{period.name}: unexpected source coverage.")
        for source in (clean.quality, context.quality, context.quality["technical"]):
            if source.get("label_horizon_status", events.horizon_status) != events.horizon_status:
                raise ValueError(f"{period.name}: conflicting horizon.")
            for record in (source, source.get("identity_provenance", {})):
                if record.get("observed_until") is not None or proxy.keys() & record.keys():
                    raise ValueError(f"{period.name}: conflicting coverage.")
        contexts[period.name] = context
        prepared[period.name] = PreparedSplit(
            context.ml_snapshot,
            context.history_social_pairs,
            events.target_comments,
            events.observed_until,
        )
    quality = _provider_quality(clean, contexts)
    # Only these three periods reach candidate generation, feature extraction and labeling.
    dataset = _assemble(PERIODS, prepared, proxy)
    source = {
        "identity_provenance": provenance,
        "source_manifest_hash": clean.metadata.source_manifest_hash,
        "config_hash": clean.metadata.config_hash,
        "status": quality["status"],
        "warnings": quality["warnings"],
        "observed_until": None,
        "label_horizon_status": "INCOMPLETE_HORIZON",
        **proxy,
    }
    return dataset.rows, source


def partition(rows):
    groups = {name: [] for name in EXPECTED}
    by_name = {p.name: p for p in PERIODS}
    for row in rows:
        if row["split"] not in by_name:
            raise ValueError("Unexpected split.")
        period = by_name[row["split"]]
        if (row["cutoff"], row["label_end"]) != (
            period.cutoff.strftime("%Y-%m-%dT%H:%M:%SZ"),
            period.label_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        ):
            raise ValueError("Unexpected period dates.")
        if type(row["y"]) is not int or row["y"] not in (0, 1) or row["u"] >= row["v"]:
            raise ValueError("Invalid candidate or label.")
        groups[period.name].append(row)
    for name, group in groups.items():
        if (len(group), sum(r["y"] for r in group)) != EXPECTED[name]:
            raise ValueError(f"{name}: unexpected row or class counts.")
        if len(set(map(KEY, group))) != len(group):
            raise ValueError(f"{name}: duplicate row.")
    return groups["train_a"] + groups["train_b"], groups["validation"]


def sample(training, ratio):
    if ratio not in (5, 10) or any(r["split"] not in ("train_a", "train_b") for r in training):
        raise ValueError("Only 5x/10x on training rows is allowed.")
    positives = [r for r in training if r["y"] == 1]
    negatives = sorted((r for r in training if r["y"] == 0), key=KEY)
    if len(positives) != 13 or len(negatives) != 1320:
        raise ValueError("Unexpected training population.")
    chosen = random.Random(42).sample(negatives, ratio * len(positives))
    # Canonical cutoffs sort train_a before train_b, as in production.
    return sorted(positives + chosen, key=KEY)


def validation_metrics(labels, scores):
    grid = []
    for step in range(1, 10):
        threshold = step / 10
        predicted = [int(score >= threshold) for score in scores]
        grid.append((float(f1_score(labels, predicted, zero_division=0)), threshold))
    # Tuple order chooses the higher threshold when F1 is tied.
    best_f1, threshold = max(grid)
    predicted = [int(score >= threshold) for score in scores]
    (tn, fp), (fn, tp) = confusion_matrix(labels, predicted, labels=[0, 1]).tolist()
    return {
        "threshold": threshold,
        "f1": best_f1,
        "precision": float(precision_score(labels, predicted, zero_division=0)),
        "recall": float(recall_score(labels, predicted, zero_division=0)),
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "threshold_scores": [{"threshold": t, "f1": f} for f, t in grid],
        "class_counts": {"positive": tp + fn, "negative": tn + fp, "total": len(labels)},
    }


def matrix(rows):
    return [[float(row[column]) for column in FEATURE_COLUMNS] for row in rows]


def compare(rows, source, directory):
    training, validation = partition(rows)
    for ratio in (5, 10):
        selected = sample(training, ratio)
        labels = [row["y"] for row in selected]
        model = RandomForestClassifier(**RF)
        model.fit(matrix(selected), labels)
        positive = list(model.classes_).index(1)
        scores = model.predict_proba(matrix(validation))[:, positive]
        metrics = validation_metrics([row["y"] for row in validation], scores)
        result = {
            "scope": "Exploratory metrics on the same validation rows used to select the threshold.",
            "limitations": [LIMITATION],
            "source": source,
            "feature_columns": FEATURE_COLUMNS,
            "rf": RF,
            "negative_sampling_ratio": ratio,
            "sampling_seed": 42,
            "training_counts": {
                "positive": sum(labels),
                "negative": len(labels) - sum(labels),
                "total": len(labels),
            },
            "validation": metrics,
        }
        if ratio == 5:
            result["baseline_expected"] = BASELINE
            result["baseline_matches"] = all(metrics[k] == v for k, v in BASELINE.items())
        with (directory / f"{ratio}x.json").open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
            stream.write("\n")
        if ratio == 5 and not result["baseline_matches"]:
            raise RuntimeError("5x baseline mismatch. Results saved. Stopping before 10x.")


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha-reference-dir", type=Path, required=True)
    parser.add_argument("--assume-last-pr-coverage", action="store_true", required=True)
    args = parser.parse_args(argv)
    OUTPUT.mkdir(parents=True, exist_ok=False)
    rows, source = prepare(args.sha_reference_dir)
    compare(rows, source, OUTPUT)


if __name__ == "__main__":
    main()

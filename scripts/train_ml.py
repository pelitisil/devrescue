"""Run the frozen temporal experiment once in a clean project checkout."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from devrescue.config import load_config
from devrescue.data.raw_io import load_events
from devrescue.ml.artifacts import assert_artifact_paths_available
from devrescue.ml.coverage import validate_proxy
from devrescue.ml.dataset import build_temporal_dataset
from devrescue.ml.training import train_and_evaluate


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha-reference-dir", required=True, type=Path)
    parser.add_argument("--assume-last-pr-coverage", action="store_true", required=True)
    args = parser.parse_args(argv)

    config = load_config("config/default.json")
    assert_artifact_paths_available(config.resolve("model_path"))
    config = replace(
        config,
        values=config.values | {
            "identity_policy": "retrospective_sha_standardization",
            "sha_reference_dir": str(args.sha_reference_dir.expanduser().resolve()),
        },
    )
    ml = json.loads((config.root / "config/ml.json").read_text(encoding="utf-8"))
    proxy = ml.get("assumed_coverage")
    validate_proxy(proxy)
    splits = json.loads(config.resolve("splits_path").read_text(encoding="utf-8"))
    dataset = build_temporal_dataset(load_events(config), splits, assumed_coverage=proxy)
    bundle = train_and_evaluate(dataset, config)
    print(bundle.model_id, config.resolve("model_path"))


if __name__ == "__main__":
    main()

import json
import runpy
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from contracts.types import FEATURE_COLUMNS, GraphSnapshot, Metadata, TemporalDataset
from devrescue.data.event_provider import MlEventInputs
from devrescue.ml.coverage import APPROVED_PROXY
from devrescue.ml.sampling import sample_training_negatives
from scripts import compare_ml_sampling as exp

ARGS = ["--sha-reference-dir", "synthetic", "--assume-last-pr-coverage"]


@pytest.fixture
def rows():
    result = []
    for period in exp.PERIODS:
        size, positives = exp.EXPECTED[period.name]
        for i in range(size):
            result.append(
                {
                    "split": period.name,
                    "cutoff": period.cutoff.isoformat().replace("+00:00", "Z"),
                    "label_end": period.label_end.isoformat().replace("+00:00", "Z"),
                    "u": "dev:a",
                    "v": f"dev:b{i:04}",
                    "y": int(i < positives),
                    **dict.fromkeys(FEATURE_COLUMNS, 0.0),
                    "common_neighbors": len(result),
                }
            )
    return result


@pytest.fixture
def forest(monkeypatch):
    factory = Mock()
    # Six true positives and 48 false positives at 0.2. At 0.1 add 100 false positives.
    scores = np.zeros(2262)
    scores[:6] = scores[14:62] = 0.2
    scores[62:162] = 0.1
    model = factory.return_value
    model.classes_ = [0, 1]
    model.predict_proba.return_value = np.column_stack([1 - scores, scores])
    monkeypatch.setattr(exp, "RandomForestClassifier", factory)
    return factory


@pytest.mark.parametrize("ratio", [5, 10])
def test_sampling_is_deterministic_and_independent_of_validation(rows, ratio):
    train, validation = exp.partition(rows)
    chosen = exp.sample(train, ratio)
    assert len(chosen) == 13 * (ratio + 1)
    assert {exp.KEY(r) for r in chosen if r["y"]} == {exp.KEY(r) for r in train if r["y"]}
    assert len(set(map(exp.KEY, chosen))) == len(chosen)
    assert exp.sample(train[::-1], ratio) == chosen
    if ratio == 5:
        reference = sample_training_negatives(TemporalDataset(rows=tuple(train)))
        assert tuple(chosen) == reference.rows
    validation[0]["y"], validation[-1]["y"] = 0, 1
    for row in validation:
        row["common_neighbors"] = -999
    assert exp.sample(exp.partition(rows)[0], ratio) == chosen
    with pytest.raises(ValueError):
        exp.sample(rows, ratio)


def test_only_two_training_fits_and_full_validation(rows, forest, tmp_path):
    exp.compare(rows, {}, tmp_path)
    model = forest.return_value
    assert forest.call_count == model.fit.call_count == model.predict_proba.call_count == 2
    training, validation = exp.partition(rows)
    for index, ratio in enumerate((5, 10)):
        assert forest.call_args_list[index].kwargs == dict(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=2,
            class_weight="balanced_subsample",
            random_state=42,
        )
        x, y = model.fit.call_args_list[index].args
        expected = exp.sample(training, ratio)
        assert x == exp.matrix(expected)
        assert all(len(row) == 6 and row[0] < 1333 for row in x)
        assert y == [r["y"] for r in expected]
        assert model.predict_proba.call_args_list[index].args[0] == exp.matrix(validation)
        report = json.loads((tmp_path / f"{ratio}x.json").read_text())
        assert report["training_counts"]["total"] == len(expected)
        metrics = report["validation"]
        assert metrics["class_counts"] == {"positive": 14, "negative": 2248, "total": 2262}
        assert metrics["precision"] == pytest.approx(6 / 54)
        assert metrics["recall"] == pytest.approx(6 / 14)
        assert metrics["f1"] == pytest.approx(12 / 68)
        assert all(metrics[k] == v for k, v in exp.BASELINE.items())


def test_bad_baseline_saved_then_stops(rows, forest, tmp_path):
    forest.return_value.predict_proba.return_value[:] = [1, 0]
    with pytest.raises(RuntimeError, match="baseline mismatch"):
        exp.compare(rows, {}, tmp_path)
    assert forest.call_count == forest.return_value.fit.call_count == 1
    assert not (tmp_path / "10x.json").exists()
    report = json.loads((tmp_path / "5x.json").read_text())
    assert report["baseline_matches"] is False
    assert report["validation"]["TP"] == 0


def test_higher_threshold_wins_nonzero_tie():
    metrics = exp.validation_metrics([1, 0], [0.7, 0.1])
    assert metrics["threshold"] == 0.7 and metrics["f1"] == 1
    assert [row["threshold"] for row in metrics["threshold_scores"]] == [
        0.1,
        0.2,
        0.3,
        0.4,
        0.5,
        0.6,
        0.7,
        0.8,
        0.9,
    ]


def test_reject_unplanned_ratio_or_split(rows):
    with pytest.raises(ValueError):
        exp.sample(exp.partition(rows)[0], 7)
    with pytest.raises(ValueError, match="Unexpected split"):
        exp.partition([*rows, dict(rows[0], split="forbidden")])


def test_weaker_second_condition_is_still_saved(rows, forest, tmp_path):
    predict = forest.return_value.predict_proba
    predict.side_effect = [predict.return_value, np.tile([1.0, 0.0], (2262, 1))]
    exp.compare(rows, {}, tmp_path)
    result = json.loads((tmp_path / "10x.json").read_text())
    assert result["validation"]["f1"] == 0.0
    assert result["validation"]["threshold"] == 0.9
    assert forest.call_count == 2


def test_synthetic_constant_features_with_sklearn_stop_at_baseline(rows, tmp_path):
    for row in rows:
        row["common_neighbors"] = 0
    with pytest.raises(RuntimeError, match="baseline mismatch"):
        exp.compare(rows, {}, tmp_path)
    metrics = json.loads((tmp_path / "5x.json").read_text())["validation"]
    assert metrics["TP"] in (0, 14)
    assert not (tmp_path / "10x.json").exists()


def test_import_and_existing_directory_do_not_start_experiment(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devrescue.data.raw_io.load_events", Mock(side_effect=AssertionError))
    runpy.run_path(exp.__file__, run_name="isolated_import")
    assert not exp.OUTPUT.exists()
    exp.OUTPUT.mkdir(parents=True)
    prior = exp.OUTPUT / "5x.json"
    prior.write_bytes(b"unchanged")
    monkeypatch.setattr(exp, "prepare", Mock(side_effect=AssertionError))
    with pytest.raises(FileExistsError):
        exp.main(ARGS)
    assert prior.read_bytes() == b"unchanged"


def test_three_period_provider_no_artifact_reads(monkeypatch, tmp_path, forest):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config"
    config.mkdir()
    default = Path(exp.__file__).resolve().parents[1] / "config/default.json"
    (config / "default.json").write_bytes(default.read_bytes())
    (config / "ml.json").write_text(json.dumps({"assumed_coverage": APPROVED_PROXY}))
    original_open = Path.open
    reads = []

    def guard(path, mode="r", *args, **kwargs):
        if "r" in mode:
            reads.append(path.name)
            assert path.resolve() in (config / "default.json", config / "ml.json")
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guard)
    monkeypatch.setattr(
        "devrescue.ml.dataset.build_temporal_dataset", Mock(side_effect=AssertionError)
    )
    monkeypatch.setattr(
        "devrescue.ml.artifacts.load_model_bundle", Mock(side_effect=AssertionError)
    )
    provenance = {"identity_policy": "retrospective_sha_standardization", "observed_until": None}

    def metadata(period):
        return Metadata(
            run_id="synthetic",
            source_manifest_hash="source",
            config_hash="config",
            analysis_cutoff=period.cutoff,
            purpose="ml",
            status="partial",
            window_start=period.feature_start,
            window_end=period.cutoff,
        )

    clean = SimpleNamespace(
        metadata=metadata(exp.PERIODS[0]), quality={"identity_provenance": provenance}
    )
    loader = Mock(return_value=clean)
    monkeypatch.setattr(exp, "load_events", loader)
    calls = []

    def synthetic_provider(source, period):
        assert source is clean
        calls.append(period.name)
        n, size, positives = {
            "train_a": (24, 261, 8),
            "train_b": (47, 1072, 5),
            "validation": (68, 2262, 14),
        }[period.name]
        nodes = tuple(f"dev:{i:03}" for i in range(n))
        pairs = list(combinations(nodes, 2))
        snapshot = GraphSnapshot(
            metadata=metadata(period),
            social_nodes=nodes,
            social_edges=(),
            technical_developers=(),
            technical_edges=(),
            modules=(),
        )
        context = SimpleNamespace(
            metadata=snapshot.metadata,
            ml_snapshot=snapshot,
            history_social_pairs=frozenset(pairs[size:]),
            quality={"identity_provenance": provenance, "technical": {}},
        )
        comments = tuple(
            dict(commenter_id=v, author_id=u, created_at=period.cutoff)
            for u, v in pairs[:positives]
        )
        return MlEventInputs(context, comments, None, "INCOMPLETE_HORIZON")

    monkeypatch.setattr(exp, "prepare_ml_event_inputs", synthetic_provider)
    exp.main(ARGS)
    assert calls == ["train_a", "train_b", "validation"]
    assert loader.call_args.args[0].values["identity_policy"] == provenance["identity_policy"]
    assert reads == ["default.json", "ml.json"]
    assert {p.name for p in exp.OUTPUT.iterdir()} == {"5x.json", "10x.json"}
    assert forest.call_count == 2

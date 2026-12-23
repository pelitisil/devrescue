import json
import shutil
from dataclasses import replace
from pathlib import PurePosixPath

import pytest
from sklearn.ensemble import RandomForestClassifier

from contracts.types import FEATURE_COLUMNS, SCHEMA_VERSION, ModelBundle
from devrescue.ml import artifacts


def make_bundle():
    model = RandomForestClassifier(n_estimators=5, random_state=42)
    model.fit(
        [
            [0.0, 0.1, 0.2, 0.3, 0.4, 0.5],
            [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
            [0.8, 0.7, 0.6, 0.5, 0.4, 0.3],
            [0.9, 0.8, 0.7, 0.6, 0.5, 0.4],
        ],
        [0, 0, 1, 1],
    )
    threshold = 0.4
    model_card = {
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_schema_version": SCHEMA_VERSION,
        "threshold": threshold,
    }
    evaluation = {
        split: {
            "threshold": threshold,
            "precision": 0.5,
            "recall": 1.0,
            "f1": 2 / 3,
            "confusion_matrix": [[0, 1], [0, 1]],
            "class_counts": {"negative": 1, "positive": 1},
            "row_count": 2,
        }
        for split in ("validation", "test")
    }
    return ModelBundle(
        model=model,
        model_id="devrescue-rf-synthetic",
        feature_columns=FEATURE_COLUMNS,
        feature_schema_version=SCHEMA_VERSION,
        model_card=model_card,
        evaluation=evaluation,
        artifact_paths={},
    )


def artifact_paths(model_path):
    return {
        "evaluation_model": model_path,
        "model_card": model_path.parent / "model_card.json",
        "evaluation": model_path.parent / "evaluation.json",
        "feature_columns": model_path.parent / "feature_columns.json",
    }


def test_save_and_load_preserve_scores_metadata_and_json_sidecars(tmp_path):
    source = make_bundle()
    before = replace(source, model_card=dict(source.model_card), evaluation=dict(source.evaluation))
    probe = [[0.25] * len(FEATURE_COLUMNS), [0.75] * len(FEATURE_COLUMNS)]
    expected_scores = source.model.predict_proba(probe)
    model_path = tmp_path / "evaluation_model.joblib"

    saved = artifacts.save_model_bundle(source, model_path)
    loaded = artifacts.load_model_bundle(model_path)

    assert source == before
    assert saved is not source
    assert saved.artifact_paths == artifact_paths(model_path)
    assert loaded.model_id == source.model_id
    assert loaded.model_card["threshold"] == source.model_card["threshold"]
    assert loaded.feature_columns == FEATURE_COLUMNS
    assert loaded.feature_schema_version == SCHEMA_VERSION
    assert loaded.artifact_paths == artifact_paths(model_path)
    assert loaded.model.predict_proba(probe) == pytest.approx(expected_scores)
    assert json.loads(loaded.artifact_paths["model_card"].read_text(encoding="utf-8")) == (
        source.model_card
    )
    assert json.loads(loaded.artifact_paths["evaluation"].read_text(encoding="utf-8")) == (
        source.evaluation
    )
    assert json.loads(
        loaded.artifact_paths["feature_columns"].read_text(encoding="utf-8")
    ) == {
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_schema_version": SCHEMA_VERSION,
    }


def test_load_uses_real_paths_after_output_folder_is_moved(tmp_path):
    source_dir = tmp_path / "initial"
    source_dir.mkdir()
    source_model = source_dir / "evaluation_model.joblib"
    artifacts.save_model_bundle(make_bundle(), source_model)

    moved_dir = tmp_path / "relocated"
    shutil.move(str(source_dir), str(moved_dir))
    moved_model = moved_dir / "evaluation_model.joblib"

    loaded = artifacts.load_model_bundle(moved_model)

    assert loaded.artifact_paths == artifact_paths(moved_model)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("feature_schema_version", SCHEMA_VERSION + 1, "feature_schema_version"),
        ("feature_columns", ("jaccard", *FEATURE_COLUMNS[1:]), "feature_columns"),
    ],
)
def test_load_rejects_bundle_with_wrong_feature_schema(tmp_path, field, value, message):
    model_path = tmp_path / "evaluation_model.joblib"
    artifacts.save_model_bundle(make_bundle(), model_path)
    stored = artifacts.joblib.load(model_path)
    artifacts.joblib.dump(replace(stored, **{field: value}), model_path, compress=3)

    with pytest.raises(ValueError, match=message):
        artifacts.load_model_bundle(model_path)


def test_load_rejects_sidecar_disagreement(tmp_path):
    model_path = tmp_path / "evaluation_model.joblib"
    artifacts.save_model_bundle(make_bundle(), model_path)
    feature_path = model_path.parent / "feature_columns.json"
    feature_data = json.loads(feature_path.read_text(encoding="utf-8"))
    feature_data["feature_columns"][0] = "jaccard"
    feature_path.write_text(json.dumps(feature_data), encoding="utf-8")

    with pytest.raises(ValueError, match="feature_columns.json"):
        artifacts.load_model_bundle(model_path)


@pytest.mark.parametrize("broken_file", ["missing", "corrupt"])
def test_load_rejects_missing_or_corrupt_sidecars(tmp_path, broken_file):
    model_path = tmp_path / "evaluation_model.joblib"
    artifacts.save_model_bundle(make_bundle(), model_path)
    sidecar = model_path.parent / "model_card.json"
    if broken_file == "missing":
        sidecar.unlink()
    else:
        sidecar.write_text("{", encoding="utf-8")

    with pytest.raises(ValueError, match="model_card.json"):
        artifacts.load_model_bundle(model_path)


def test_existing_artifacts_are_not_overwritten(tmp_path):
    model_path = tmp_path / "evaluation_model.joblib"
    existing = model_path.parent / "model_card.json"
    existing.write_text("existing output", encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exists"):
        artifacts.save_model_bundle(make_bundle(), model_path)

    assert existing.read_text(encoding="utf-8") == "existing output"
    assert not model_path.exists()


def test_failed_publish_removes_all_final_and_temporary_files(tmp_path, monkeypatch):
    model_path = tmp_path / "evaluation_model.joblib"
    original_link = artifacts.os.link
    calls = 0

    def fail_second_link(source, destination):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated filesystem failure")
        original_link(source, destination)

    monkeypatch.setattr(artifacts.os, "link", fail_second_link)

    with pytest.raises(OSError, match="Could not write ModelBundle artifacts"):
        artifacts.save_model_bundle(make_bundle(), model_path)

    assert not any(path.exists() for path in artifact_paths(model_path).values())
    assert list(tmp_path.iterdir()) == []


def test_load_does_not_fit_or_predict(tmp_path, monkeypatch):
    model_path = tmp_path / "evaluation_model.joblib"
    source = make_bundle()
    artifacts.save_model_bundle(source, model_path)
    predict_proba = RandomForestClassifier.predict_proba

    def unexpected_call(*args, **kwargs):
        raise AssertionError("loading must not fit or evaluate the model")

    monkeypatch.setattr(RandomForestClassifier, "fit", unexpected_call)
    monkeypatch.setattr(RandomForestClassifier, "predict_proba", unexpected_call)

    loaded = artifacts.load_model_bundle(model_path)

    assert predict_proba(loaded.model, [[0.25] * len(FEATURE_COLUMNS)]) == pytest.approx(
        predict_proba(source.model, [[0.25] * len(FEATURE_COLUMNS)])
    )


@pytest.mark.parametrize("unsupported", [object(), float("nan"), float("inf")])
def test_invalid_metadata_is_rejected_without_writing_final_files(tmp_path, unsupported):
    source = make_bundle()
    invalid_card = {**source.model_card, "unsupported": unsupported}
    model_path = tmp_path / "evaluation_model.joblib"

    with pytest.raises(ValueError, match="standard JSON"):
        artifacts.save_model_bundle(replace(source, model_card=invalid_card), model_path)

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("version", [3.0, "3", True, False, None, 2, 4])
def test_model_card_schema_version_requires_integer_three(tmp_path, version):
    bundle = make_bundle()
    card = {**bundle.model_card, "feature_schema_version": version}
    with pytest.raises(ValueError, match="model_card feature schema version"):
        artifacts.save_model_bundle(replace(bundle, model_card=card), tmp_path / "model.joblib")


@pytest.mark.parametrize("filename", ["model_card.json", "feature_columns.json"])
def test_sidecar_rejects_float_schema_version(tmp_path, filename):
    model = tmp_path / "model.joblib"
    artifacts.save_model_bundle(make_bundle(), model)
    path = tmp_path / filename
    data = json.loads(path.read_text(encoding="utf-8"))
    data["feature_schema_version"] = 3.0
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match=filename):
        artifacts.load_model_bundle(model)


@pytest.mark.parametrize("path", [r"\\server\share\model.joblib", "//server/share/model.joblib"])
def test_network_paths_rejected_before_io_on_posix(monkeypatch, path):
    class PosixPathWithoutIO(PurePosixPath):
        def expanduser(self):
            return self

        def resolve(self):
            pytest.fail("Network path reached filesystem resolution")

    monkeypatch.setattr(artifacts, "Path", PosixPathWithoutIO)
    with pytest.raises(ValueError, match="local filesystem"):
        artifacts.load_model_bundle(path)
    with pytest.raises(ValueError, match="local filesystem"):
        artifacts.save_model_bundle(make_bundle(), path)


def test_network_paths_are_not_loaded():
    with pytest.raises(ValueError, match="local filesystem"):
        artifacts.load_model_bundle(r"\\server\share\evaluation_model.joblib")

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import train_ml


@pytest.fixture
def run_inputs(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[2] / "config"
    target = tmp_path / "config"
    target.mkdir()
    for name in ("default.json", "ml.json", "splits.json"):
        (target / name).write_bytes((source / name).read_bytes())
    monkeypatch.chdir(tmp_path)
    for name in ("load_events", "build_temporal_dataset", "train_and_evaluate"):
        monkeypatch.setattr(train_ml, name, Mock())
    return ["--sha-reference-dir", "external", "--assume-last-pr-coverage"]


@pytest.mark.parametrize(
    "name", ["evaluation_model.joblib", "model_card.json", "feature_columns.json", "evaluation.json"]
)
def test_existing_output_blocks_even_data_loading(run_inputs, name):
    path = Path("artifacts/ml") / name
    path.parent.mkdir(parents=True)
    path.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        train_ml.main(run_inputs)
    train_ml.load_events.assert_not_called()
    train_ml.train_and_evaluate.assert_not_called()
    assert path.read_bytes() == b"existing"


def test_requires_explicit_assumption(run_inputs):
    with pytest.raises(SystemExit) as exc:
        train_ml.main(run_inputs[:-1])
    assert exc.value.code == 2
    train_ml.load_events.assert_not_called()


def test_wires_provider_and_frozen_configuration(run_inputs):
    train_ml.main(run_inputs)
    config = train_ml.load_events.call_args.args[0]
    assert config.resolve("sha_reference_dir") == Path("external").resolve()
    assert config.values["identity_policy"] == "retrospective_sha_standardization"
    ml = json.loads(Path("config/ml.json").read_text(encoding="utf-8"))
    train_ml.build_temporal_dataset.assert_called_once_with(
        train_ml.load_events.return_value,
        json.loads(Path("config/splits.json").read_text(encoding="utf-8")),
        assumed_coverage=ml["assumed_coverage"],
    )
    train_ml.train_and_evaluate.assert_called_once_with(
        train_ml.build_temporal_dataset.return_value, config
    )

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from devrescue.config import ConfigError, load_config

ROOT = Path(__file__).resolve().parents[2]
MODULES = (
    "contracts.types",
    "devrescue.data.raw_io",
    "devrescue.data.asof",
    "devrescue.data.technical",
    "devrescue.graphs.builders",
    "devrescue.graphs.similarity",
    "devrescue.ml.dataset",
    "devrescue.ml.training",
    "devrescue.ml.scoring",
    "devrescue.analysis.metrics",
    "devrescue.visuals.networks",
    "devrescue.risk.removal",
    "devrescue.recommendations.engine",
    "devrescue.context",
    "devrescue.orchestration",
)


def test_installed_contracts_and_modules_import_outside_repo(tmp_path):
    # contracts kökte: paketleme hatası repo cwd'siyle gizlenmesin.
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    command = "import importlib; " + "; ".join(f"importlib.import_module({m!r})" for m in MODULES)
    result = subprocess.run(
        [sys.executable, "-c", command], cwd=tmp_path, env=env, text=True, capture_output=True
    )
    assert result.returncode == 0, result.stderr


def test_check_is_cwd_independent_and_does_not_claim_analysis(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "devrescue.pipeline",
            "--config",
            str(ROOT / "config/default.json"),
            "--check",
        ],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["analysis_implemented"] is False
    assert Path(payload["raw_data_path"]) == ROOT / "data/raw/ReactiveX-RxJava.json"


def test_real_run_does_not_fake_success_or_create_artifacts(tmp_path):
    (tmp_path / "config").mkdir()
    config = json.loads((ROOT / "config/default.json").read_text())
    for name in ("bot_rules_path", "identity_rules_path", "module_rules_path", "splits_path"):
        config[name] = str(
            (ROOT / "config/default.json").parent / config[name].removeprefix("config/")
        )
    target = tmp_path / "config/default.json"
    target.write_text(json.dumps(config))
    base = [sys.executable, "-m", "devrescue.pipeline", "--config", str(target)]
    missing = subprocess.run(base, text=True, capture_output=True)
    assert missing.returncode == 2
    raw = tmp_path / "data/raw/ReactiveX-RxJava.json"
    raw.parent.mkdir(parents=True)
    raw.write_text("{}")
    pending = subprocess.run(base, text=True, capture_output=True)
    assert pending.returncode == 3
    assert "assemble_analysis" in pending.stderr
    assert not (tmp_path / "artifacts").exists()


@pytest.mark.parametrize(
    "key,value",
    [("schema_version", 2), ("feature_months", 12), ("analysis_cutoff", "2015-08-06T00:00:00")],
)
def test_invalid_prd_configuration_is_rejected(tmp_path, key, value):
    config = json.loads((ROOT / "config/default.json").read_text())
    config[key] = value
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ConfigError):
        load_config(path)


def test_ui_explicitly_shows_bootstrap_and_handles_missing_config():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    assert not at.exception
    assert any("henüz uygulanmadı" in str(x.value) for x in at.warning)
    at.text_input[0].set_value("no-such-config.json").run()
    assert not at.exception
    assert at.error

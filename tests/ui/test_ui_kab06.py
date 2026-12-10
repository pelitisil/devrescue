"""Kişi 5 — KAB06 Streamlit arayüz, cache anahtarı ve güvenli indirme kabul testleri."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from streamlit.testing.v1 import AppTest

from devrescue.ui.fixture_data import FIXTURE_CUTOFF, build_fixture_bundle
from devrescue.ui.state import (
    build_cache_key,
    export_bundle_json,
    export_recommendations_csv,
    export_risk_csv,
    sanitize_for_export,
)

ROOT = Path(__file__).resolve().parents[2]


def test_cache_key_changes_when_developer_cutoff_or_model_changes():
    base = build_cache_key(
        source_manifest_hash="m1",
        config_hash="c1",
        analysis_cutoff=FIXTURE_CUTOFF,
        developer_id="dev:a",
        model_id="rf-v1",
    )
    diff_dev = build_cache_key(
        source_manifest_hash="m1",
        config_hash="c1",
        analysis_cutoff=FIXTURE_CUTOFF,
        developer_id="dev:b",
        model_id="rf-v1",
    )
    diff_cutoff = build_cache_key(
        source_manifest_hash="m1",
        config_hash="c1",
        analysis_cutoff=datetime(2015, 7, 1, 0, 0, 0, tzinfo=UTC),
        developer_id="dev:a",
        model_id="rf-v1",
    )
    diff_model = build_cache_key(
        source_manifest_hash="m1",
        config_hash="c1",
        analysis_cutoff=FIXTURE_CUTOFF,
        developer_id="dev:a",
        model_id="rf-v2",
    )

    assert len({base, diff_dev, diff_cutoff, diff_model}) == 4


def test_exports_preserve_provenance_and_strip_nan_infinity_and_raw_emails():
    bundle, _, _ = build_fixture_bundle(developer_id="dev:d", include_model=False)

    # Kasıtlı olarak NaN, Infinity ve yasaklı raw email alanları enjekte edelim
    dirty_quality = {
        **bundle.quality,
        "author_email": "secret@example.com",
        "bad_float": float("nan"),
        "inf_float": float("inf"),
        "note": "contact dev@company.org for details",
    }
    dirty_bundle = replace(bundle, quality=dirty_quality)

    json_text = export_bundle_json(dirty_bundle)
    assert "NaN" not in json_text
    assert "Infinity" not in json_text
    assert "secret@example.com" not in json_text
    assert "dev@company.org" not in json_text
    assert "[redacted-email]" in json_text

    parsed = json.loads(json_text)
    assert parsed["provenance"]["run_id"] == "synthetic-fixture-run"
    assert parsed["provenance"]["analysis_cutoff"] == FIXTURE_CUTOFF.isoformat()
    assert "technical_active" in parsed["provenance"]["windows"]
    assert "ml" in parsed["provenance"]["windows"]

    # Risk CSV kontrolü
    risk_csv = export_risk_csv(dirty_bundle)
    risk_rows = list(csv.DictReader(io.StringIO(risk_csv)))
    assert len(risk_rows) == 1
    assert risk_rows[0]["run_id"] == "synthetic-fixture-run"
    assert risk_rows[0]["developer_id"] == "dev:d"
    assert risk_rows[0]["module_id"] == "module:rxjava-scala"
    assert risk_rows[0]["r12_window_start"] != ""

    # Öneri CSV kontrolü (gerçek vs varsayımsal ayrımı)
    rec_csv = export_recommendations_csv(dirty_bundle)
    rec_rows = list(csv.DictReader(io.StringIO(rec_csv)))
    assert len(rec_rows) == 1
    assert rec_rows[0]["real_a_after"] == "0"
    assert rec_rows[0]["hypothetical_a_potential"] == "1"
    assert rec_rows[0]["still_fragile_after_assumption"] == "True"

    # sanitize_for_export doğrudan NaN -> None yapmalı
    assert sanitize_for_export(float("nan")) is None
    assert sanitize_for_export(float("-inf")) is None


def test_ui_fixture_mode_updates_on_developer_switch_and_never_fakes_rf_success(tmp_path: Path):
    # Yerel makinede data/raw/ReactiveX-RxJava.json bulunsa bile test izole çalışsın
    cfg = json.loads((ROOT / "config/default.json").read_text(encoding="utf-8"))
    cfg["project_root"] = str(ROOT)
    cfg["raw_data_path"] = str(tmp_path / "missing_rxjava.json")
    isolated_cfg = tmp_path / "isolated_config.json"
    isolated_cfg.write_text(json.dumps(cfg), encoding="utf-8")

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    assert not at.exception

    # İzole (ham JSON olmayan) yapılandırma ile sessizce sentetik veriye geçilmediğini doğrula
    at.text_input[0].set_value(str(isolated_cfg)).run()
    assert not at.exception
    assert any("Sentetik veriye sessizce geçilmedi" in str(w.value) for w in at.warning)

    # Kullanıcı açıkça Sentetik Fixture modunu açsın
    at.sidebar.checkbox[0].set_value(True).run()
    assert not at.exception
    assert any("SENTETİK FİXTURE ÖNİZLEME MODU" in str(w.value) for w in at.warning)
    # Model yokken sahte RF başarısı gösterilmemeli
    assert any("MODEL_UNAVAILABLE" in str(w.value) for w in at.warning)

    # Elle seçim moduna geçip geliştiriciyi dev:d yapalım
    at.sidebar.radio[0].set_value("Elle Seçim").run()
    assert not at.exception
    at.sidebar.selectbox[0].set_value("dev:d").run()
    assert not at.exception
    assert any("`dev:d`" in str(m.value) for m in at.markdown)

    # Geliştiriciyi dev:tech_only olarak değiştir -> eski sonuç (dev:d) yeni başlık altında kalmamalı!
    at.sidebar.selectbox[0].set_value("dev:tech_only").run()
    assert not at.exception
    assert any("`dev:tech_only`" in str(m.value) for m in at.markdown)
    assert not any("Simüle Edilen Geliştirici:** `dev:d`" in str(m.value) for m in at.markdown)

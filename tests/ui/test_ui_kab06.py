"""Kişi 5 — KAB06 Streamlit arayüz, cache anahtarı ve güvenli indirme kabul testleri.

UI-01 (dinamik kesim pencereleri), UI-02 (gerçek akışta seçim + içerik tabanlı cache),
UI-03 (quality.identity_provenance okuma) ve UI-04 (genel JSON allowlist) regresyonlarını kapsar.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from contracts.types import GraphSnapshot, Metadata, VisualBundle
from devrescue.analysis.metrics import compute_metrics
from devrescue.config import load_config
from devrescue.ui.fixture_data import FIXTURE_CUTOFF, build_fixture_bundle
from devrescue.ui.home import _run_real_analysis
from devrescue.ui.state import (
    build_cache_key,
    compute_config_digest,
    export_bundle_json,
    export_recommendations_csv,
    export_risk_csv,
    extract_identity_provenance,
    sanitize_filename_token,
    sanitize_for_export,
)
from devrescue.visuals.networks import render_networks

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
    diff_mode = build_cache_key(
        source_manifest_hash="m1",
        config_hash="c1",
        analysis_cutoff=FIXTURE_CUTOFF,
        developer_id="dev:a",
        model_id="rf-v1",
        selection_mode="betweenness",
    )

    assert len({base, diff_dev, diff_cutoff, diff_model, diff_mode}) == 5


def test_ui01_fixture_windows_derive_dynamically_from_selected_cutoff():
    alt_cutoff = datetime(2015, 1, 1, 0, 0, 0, tzinfo=UTC)
    bundle, _, _ = build_fixture_bundle(analysis_cutoff=alt_cutoff, developer_id="dev:d")

    assert bundle.removal is not None
    assert bundle.removal.metadata.window_start == datetime(2014, 1, 1, 0, 0, 0, tzinfo=UTC)
    assert bundle.removal.metadata.window_end == alt_cutoff
    assert bundle.metadata.window_start == datetime(2014, 7, 1, 0, 0, 0, tzinfo=UTC)
    assert bundle.metadata.window_end == alt_cutoff

    parsed = json.loads(export_bundle_json(bundle))
    windows = parsed["provenance"]["windows"]
    assert windows["technical_active"]["start"] == "2014-01-01T00:00:00+00:00"
    assert windows["technical_active"]["end"] == "2015-01-01T00:00:00+00:00"
    assert windows["ml"]["start"] == "2014-07-01T00:00:00+00:00"
    assert windows["ml"]["end"] == "2015-01-01T00:00:00+00:00"


def test_ui02_real_analysis_forwards_selection_and_invalidates_cache_on_content_change(
    tmp_path: Path,
):
    raw_file = tmp_path / "rxjava.json"
    raw_file.write_text('{"commits": [], "prs": []}', encoding="utf-8")

    cfg_dict = json.loads((ROOT / "config/default.json").read_text(encoding="utf-8"))
    cfg_dict["project_root"] = str(ROOT)
    cfg_dict["raw_data_path"] = str(raw_file)
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg_dict), encoding="utf-8")

    calls: list[tuple[str, str | None]] = []

    def fake_assemble(
        config,
        *,
        developer_id=None,
        selection_mode="pagerank",
        visuals_output_dir=None,
    ):
        calls.append((selection_mode, developer_id))
        bundle, _, _ = build_fixture_bundle(
            analysis_cutoff=config.cutoff,
            developer_id=developer_id,
            selection_mode=selection_mode,
        )
        out = visuals_output_dir or (tmp_path / "visuals")
        out.mkdir(parents=True, exist_ok=True)
        img = out / "social_network.png"
        img.write_bytes(b"\x89PNG\r\n\x1a\n")
        visuals = VisualBundle(
            metadata=bundle.metadata,
            files=(img,),
            captions=("Sosyal ağ",),
        )
        return bundle, visuals

    fake_state: dict[str, object] = {}
    with (
        patch("devrescue.ui.home.assemble_analysis_with_visuals", side_effect=fake_assemble),
        patch("devrescue.ui.home.st.session_state", fake_state),
    ):
        cfg1 = load_config(cfg_path)
        _run_real_analysis(cfg1, selection_mode="pagerank", developer_id=None)
        # Aynı içerik + aynı seçim -> önbellekten dönmeli (çağrı sayısı 1 kalmalı)
        _run_real_analysis(cfg1, selection_mode="pagerank", developer_id=None)
        assert len(calls) == 1

        # Seçim modu değişince yeni çağrı ve doğru argüman iletilmeli
        _run_real_analysis(cfg1, selection_mode="betweenness", developer_id=None)
        assert len(calls) == 2
        assert calls[-1] == ("betweenness", None)

        # Elle geliştirici seçimi iletilmeli
        _run_real_analysis(cfg1, selection_mode="manual", developer_id="dev:d")
        assert len(calls) == 3
        assert calls[-1] == ("manual", "dev:d")

        # Aynı dosya yolunda içerik (identity_policy) değişince önbellek yenilenmeli!
        cfg_dict["identity_policy"] = "strict_historical"
        cfg_path.write_text(json.dumps(cfg_dict), encoding="utf-8")
        cfg2 = load_config(cfg_path)
        assert compute_config_digest(cfg1.values) != compute_config_digest(cfg2.values)
        _run_real_analysis(cfg2, selection_mode="manual", developer_id="dev:d")
        assert len(calls) == 4


def test_ui03_extract_identity_provenance_reads_nested_contract_fields():
    quality = {
        "identity_provenance": {
            "identity_policy": "retrospective_sha_standardization",
            "sha_reference_version": "rxjava-sha-account-2026-12-06-v1",
            "sha_reference_manifest_hash": "7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852",
            "observed_until": None,
            "assumed_observed_until": "2015-08-04T23:04:06Z",
            "coverage_status": "assumed",
            "coverage_basis": "last_pr_created_at_proxy",
        }
    }
    prov = extract_identity_provenance(quality)
    assert prov["identity_policy"] == "retrospective_sha_standardization"
    assert prov["sha_reference_version"] == "rxjava-sha-account-2026-12-06-v1"
    assert prov["sha_reference_manifest_hash"].startswith("7cb87a04")
    assert prov["observed_until"] is None
    assert prov["assumed_observed_until"] == "2015-08-04T23:04:06Z"


def test_ui04_exports_preserve_provenance_and_exclude_internal_quarantine_and_raw_emails():
    bundle, _, _ = build_fixture_bundle(developer_id="dev:d", include_model=False)

    # Kasıtlı olarak iç denetim/karantina satırları, NaN, Infinity ve yasaklı raw email enjekte edelim
    dirty_quality = {
        **bundle.quality,
        "author_email": "secret@example.com",
        "bad_float": float("nan"),
        "inf_float": float("inf"),
        "social_quarantine": [
            {
                "source_location": "$.prs[0].comments[1]",
                "github_user_id": 999888,
                "raw_author_key": "login:secretuser",
                "reason": "bot",
            }
        ],
        "technical": {
            "unresolved_records": [
                {
                    "commit_sha": "deadbeef1234567890abcdef1234567890abcdef",
                    "source_path": "$.commits[4]",
                    "reason_code": "identity_unresolved",
                }
            ]
        },
        "identity_map": [{"raw_author_key": "email:x@y.com", "developer_id": "dev:x"}],
    }
    dirty_bundle = replace(bundle, quality=dirty_quality)

    json_text = export_bundle_json(dirty_bundle)
    assert "NaN" not in json_text
    assert "Infinity" not in json_text
    assert "secret@example.com" not in json_text
    # UI-04: İç karantina ve denetim satırları genel JSON çıktısına ASLA sızmamalı
    assert "social_quarantine" not in json_text
    assert "unresolved_records" not in json_text
    assert "$.prs[0].comments[1]" not in json_text
    assert "999888" not in json_text
    assert "deadbeef1234567890abcdef1234567890abcdef" not in json_text
    assert "identity_map" not in json_text

    parsed = json.loads(json_text)
    assert parsed["provenance"]["run_id"] == "synthetic-fixture-run"
    assert parsed["provenance"]["analysis_cutoff"] == FIXTURE_CUTOFF.isoformat()
    assert "technical_active" in parsed["provenance"]["windows"]
    assert "ml" in parsed["provenance"]["windows"]
    assert parsed["provenance"]["identity_provenance"]["identity_policy"] == "synthetic_fixture"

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

    assert sanitize_for_export(float("nan")) is None
    assert sanitize_for_export(float("-inf")) is None


def test_ui_fixture_mode_updates_on_developer_switch_and_never_fakes_rf_success(tmp_path: Path):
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
    # Model yokken sahte RF başarısı gösterilmemeli ve INCOMPLETE_HORIZON uyarısı görünmeli
    assert any("MODEL_UNAVAILABLE" in str(w.value) for w in at.warning)
    assert any("INCOMPLETE_HORIZON" in str(w.value) for w in at.warning)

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


def test_ui_real_mode_renders_visual_bundle_images_and_nested_rf_evaluation(tmp_path: Path):
    raw_dummy = tmp_path / "rxjava_dummy.json"
    raw_dummy.write_text("{}", encoding="utf-8")

    cfg = json.loads((ROOT / "config/default.json").read_text(encoding="utf-8"))
    cfg["project_root"] = str(ROOT)
    cfg["raw_data_path"] = str(raw_dummy)
    cfg["artifact_dir"] = str(tmp_path / "artifacts")
    isolated_cfg = tmp_path / "real_visuals_config.json"
    isolated_cfg.write_text(json.dumps(cfg), encoding="utf-8")

    base_bundle, _, _ = build_fixture_bundle(developer_id="dev:a", include_model=True)
    nested_eval = {
        "validation": {
            "threshold": 0.2,
            "precision": 0.1111,
            "recall": 0.4286,
            "f1": 0.1765,
            "row_count": 2262,
            "class_counts": {"negative": 2248, "positive": 14},
            "observed_until": None,
            "coverage_status": "assumed",
            "assumed_observed_until": "2015-08-04T23:04:06Z",
        },
        "test": {
            "threshold": 0.2,
            "precision": 0.0270,
            "recall": 0.3000,
            "f1": 0.0496,
            "row_count": 1582,
            "class_counts": {"negative": 1572, "positive": 10},
            "observed_until": None,
            "coverage_status": "assumed",
            "assumed_observed_until": "2015-08-04T23:04:06Z",
        },
    }
    nested_bundle = replace(
        base_bundle,
        metadata=replace(base_bundle.metadata, warnings=()),
        evaluation=nested_eval,
        model_card={
            **base_bundle.model_card,
            "observed_until": None,
            "coverage_status": "assumed",
            "assumed_observed_until": "2015-08-04T23:04:06Z",
        },
    )

    snapshot = GraphSnapshot(
        metadata=Metadata(
            run_id="ui-visuals-test",
            source_manifest_hash="a" * 64,
            config_hash="b" * 64,
            analysis_cutoff=FIXTURE_CUTOFF,
            purpose="historical",
            status="ok",
        ),
        social_nodes=("dev:a", "dev:b"),
        social_edges=({"src": "dev:a", "dst": "dev:b", "weight": 3},),
        technical_developers=("dev:a",),
        modules=("module:rx.operators",),
        technical_edges=(
            {"developer_id": "dev:a", "module_id": "module:rx.operators", "weight": 5},
        ),
    )
    metrics = compute_metrics(snapshot)

    def fake_assemble_with_visuals(_config, *, visuals_output_dir=None, **_kwargs):
        out = visuals_output_dir or (tmp_path / "artifacts/visuals/test")
        visuals = render_networks(snapshot, metrics, out)
        return nested_bundle, visuals

    with patch(
        "devrescue.ui.home.assemble_analysis_with_visuals",
        side_effect=fake_assemble_with_visuals,
    ):
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
        at.text_input[0].set_value(str(isolated_cfg)).run()

    assert not at.exception
    assert not any("henüz bağlanmadı" in str(info.value) for info in at.info)
    rendered_images = list(at.get("image"))
    assert len(rendered_images) == 3
    captions = [img.proto.imgs[0].caption for img in rendered_images]
    assert any("Sosyal ağ" in c for c in captions)
    assert any("Teknik katkı ağı" in c for c in captions)
    assert any("Temsilî şema" in c for c in captions)

    # Nested RF test & validation metrikleri görünmeli (MODEL_UNAVAILABLE uyarısı olmamalı)
    assert not any("MODEL_UNAVAILABLE" in str(w.value) for w in at.warning)
    metric_labels = {m.label: m.value for m in at.metric}
    assert metric_labels.get("Test Precision") == "0.0270"
    assert metric_labels.get("Test Recall") == "0.3000"
    assert metric_labels.get("Test F1") == "0.0496"
    assert metric_labels.get("Val F1") == "0.1765"
    assert any("proxy" in str(w.value).lower() for w in at.warning)


def test_windows_safe_run_id_fixture_active_exclusion_and_multislot_cache(tmp_path: Path):
    # 1) Windows-safe filename token strips ':' from real asof:<hash> run_ids
    assert sanitize_filename_token("asof:abcdef123456") == "asof_abcdef123456"
    assert ":" not in sanitize_filename_token("asof:2015-08-06T00:00:00Z")

    # 2) Fixture recommendations never suggest an already-active contributor of that module
    bundle_c, _, _ = build_fixture_bundle(developer_id="dev:c", selection_mode="manual")
    for rec in bundle_c.recommendations:
        if rec.module_id == "module:rx.subjects":
            assert rec.candidate_id != "dev:a"

    # 3) Multi-slot cache avoids double-run thrashing between pagerank and manual modes
    raw_file = tmp_path / "rxjava.json"
    raw_file.write_text('{"commits": [], "prs": []}', encoding="utf-8")
    cfg_dict = json.loads((ROOT / "config/default.json").read_text(encoding="utf-8"))
    cfg_dict["project_root"] = str(ROOT)
    cfg_dict["raw_data_path"] = str(raw_file)
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg_dict), encoding="utf-8")
    cfg = load_config(cfg_path)

    calls: list[tuple[str, str | None]] = []

    def fake_assemble(
        config,
        *,
        developer_id=None,
        selection_mode="pagerank",
        visuals_output_dir=None,
    ):
        calls.append((selection_mode, developer_id))
        b, _, _ = build_fixture_bundle(
            analysis_cutoff=config.cutoff,
            developer_id=developer_id,
            selection_mode=selection_mode,
        )
        out = visuals_output_dir or (tmp_path / "visuals")
        out.mkdir(parents=True, exist_ok=True)
        img = out / "social_network.png"
        img.write_bytes(b"\x89PNG\r\n\x1a\n")
        return b, VisualBundle(metadata=b.metadata, files=(img,), captions=("Sosyal ağ",))

    fake_state: dict[str, object] = {}
    with (
        patch("devrescue.ui.home.assemble_analysis_with_visuals", side_effect=fake_assemble),
        patch("devrescue.ui.home.st.session_state", fake_state),
    ):
        _run_real_analysis(cfg, selection_mode="pagerank", developer_id=None)
        _run_real_analysis(cfg, selection_mode="manual", developer_id="dev:d")
        # Rerun in manual mode: both pagerank and manual must hit cache (still 2 calls total!)
        _run_real_analysis(cfg, selection_mode="pagerank", developer_id=None)
        _run_real_analysis(cfg, selection_mode="manual", developer_id="dev:d")
        assert len(calls) == 2

    # 4) Real-mode nested quality summaries survive JSON export while quarantine stays stripped
    real_like_quality = {
        **bundle_c.quality,
        "archive": {"pull_requests": 100, "commits": 3015},
        "cutoff": {"clean_comments": 2409},
        "technical": {
            "contribution_count": 340,
            "unresolved_records": [{"commit_sha": "deadbeef" * 5}],
        },
        "social_quarantine": [{"github_user_id": 12345}],
    }
    exported = export_bundle_json(replace(bundle_c, quality=real_like_quality))
    parsed = json.loads(exported)
    assert parsed["bundle"]["quality"]["archive"]["commits"] == 3015
    assert parsed["bundle"]["quality"]["cutoff"]["clean_comments"] == 2409
    assert parsed["bundle"]["quality"]["technical"]["contribution_count"] == 340
    assert "unresolved_records" not in exported
    assert "social_quarantine" not in exported

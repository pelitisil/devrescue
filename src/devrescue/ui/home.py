"""Kişi 5 — Ömer Faruk Bakırcı: DevRescue Streamlit Arayüzü (U2 / U4 / KAB06).

- Tek uygulama içinde 6 görünüm: Veri & Kalite, Ağlar & Metrikler, Ayrılma Simülasyonu,
  Önleyici İş Birliği Önerileri (0–3), RF Değerlendirme ve CSV/JSON İndirme.
- Gerçek veri veya bağımlı modüller eksikliğinde ASLA sessizce sentetik veriye geçmez;
  sentetik önizleme yalnızca kullanıcı açıkça seçtiğinde ve etiketli olarak çalışır.
- Kişi, seçim modu, C kesimi, config/kaynak/model/SHA içeriği değiştiğinde cache anahtarı
  yenilenir; eski sonuç yeni başlık altında kalmaz.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from contracts.types import SCHEMA_VERSION, AnalysisBundle, VisualBundle
from devrescue.config import ConfigError, ProjectConfig, load_config
from devrescue.errors import ModuleNotReady
from devrescue.orchestration import SelectionMode, assemble_analysis_with_visuals
from devrescue.ui.fixture_data import build_fixture_bundle
from devrescue.ui.state import (
    build_cache_key,
    build_public_quality_summary,
    compute_config_digest,
    compute_path_digest,
    export_bundle_json,
    export_recommendations_csv,
    export_risk_csv,
    extract_identity_provenance,
    sanitize_filename_token,
    sanitize_for_export,
    sanitize_text,
)


def main() -> None:
    st.set_page_config(page_title="DevRescue", layout="wide")
    st.title("DevRescue — Sosyal ve Teknik Ağ Analiziyle Bilgi Kaybı Riski ve İş Birliği Önerisi")
    st.caption(f"PRD 1.3 • veri sözleşmesi {SCHEMA_VERSION} • ReactiveX/RxJava (SNet)")

    # Yapılandırma yolu (ilk text_input olarak sabit — KAB06/bootstrap uyumlu)
    config_name = st.text_input("Yapılandırma dosyası", "config/default.json")
    try:
        config = load_config(Path(config_name))
    except ConfigError as exc:
        st.error(f"Yapılandırma hatası: {exc}")
        return

    raw_exists = config.resolve("raw_data_path").is_file()
    model_exists = config.resolve("model_path").is_file()

    # Sidebar: Çalışma modu ve geliştirici seçimi
    with st.sidebar:
        st.header("Çalıştırma ve Seçim")
        use_fixture = st.checkbox(
            "Örnek (Sentetik Fixture) Önizleme Modu",
            value=False,
            help="Gerçek veri veya bağımlı modüller hazır değilken arayüz akışını etiketli örnekle inceler.",
        )
        selection_mode_label = st.radio(
            "Kritik geliştirici seçimi",
            options=(
                "Varsayılan (En Yüksek PageRank)",
                "En Yüksek Arasındalık (Betweenness)",
                "Elle Seçim",
            ),
            index=0,
        )
        mode_map: dict[str, SelectionMode] = {
            "Varsayılan (En Yüksek PageRank)": "pagerank",
            "En Yüksek Arasındalık (Betweenness)": "betweenness",
            "Elle Seçim": "manual",
        }
        selection_mode: SelectionMode = mode_map[selection_mode_label]

    if use_fixture:
        st.warning(
            "SENTETİK FİXTURE ÖNİZLEME MODU — Ekrandaki veriler gerçek ReactiveX/RxJava "
            "sonuçları değildir; yalnızca arayüz akışını doğrulamak içindir."
        )
        _render_fixture_flow(config, selection_mode=selection_mode)
        return

    # Gerçek veri modu: dosya veya bağımlı modül eksikse sessizce sentetiğe GEÇMEZ
    if not raw_exists:
        st.warning(
            "Gerçek veri dosyası henüz eklenmedi veya bazı bağımlı analiz bileşenleri henüz "
            "uygulanmadı. Sentetik veriye sessizce geçilmedi; sol menüden isterseniz etiketli "
            "Sentetik Fixture Önizleme Modu'nu açabilirsiniz."
        )
        _render_readiness_panel(config, raw_exists=raw_exists, model_exists=model_exists)
        return

    try:
        manual_dev: str | None = None
        if selection_mode == "manual":
            # Önce mevcut önbellekteki veya varsayılan çalıştırmadan seçilebilir geliştiricileri al
            base_bundle, _ = _run_real_analysis(
                config, selection_mode="pagerank", developer_id=None
            )
            selectable = _extract_selectable_developers(base_bundle)
            if selectable:
                with st.sidebar:
                    manual_dev = st.selectbox(
                        "Geliştirici seçin (Sosyal ∪ Aktif Teknik)",
                        options=selectable,
                        index=0,
                    )
            else:
                st.info("Elle seçim için uygun geliştirici listesi bulunamadı.")
                manual_dev = None

        bundle, visuals = _run_real_analysis(
            config,
            selection_mode=selection_mode if manual_dev is not None else (
                "pagerank" if selection_mode == "manual" else selection_mode
            ),
            developer_id=manual_dev,
        )
    except ModuleNotReady as exc:
        st.warning(
            f"Bağımlı modül henüz uygulanmadı: {exc}. Sentetik veriye sessizce geçilmedi; "
            "sol menüden etiketli Sentetik Fixture Önizleme Modu'nu inceleyebilirsiniz."
        )
        _render_readiness_panel(config, raw_exists=raw_exists, model_exists=model_exists)
        return
    except Exception as exc:  # pragma: no cover - beklenmedik çalışma hatası koruması
        st.error(f"Analiz çalıştırılırken hata oluştu: {sanitize_text(exc)}")
        return

    _render_analysis_views(
        bundle=bundle,
        config=config,
        visuals=visuals,
        is_synthetic=False,
        active_tech_summary=None,
    )


def _extract_selectable_developers(bundle: AnalysisBundle) -> tuple[str, ...]:
    """Gerçek akışta H sosyal ve R12 aktif teknik geliştiricilerin birleşimini döndür."""
    listed = bundle.quality.get("selectable_developers")
    if isinstance(listed, (list, tuple)) and listed:
        return tuple(sorted(str(dev) for dev in listed))
    from_metrics = {
        str(row["developer_id"])
        for row in bundle.historical_metrics.developer_metrics
        if "developer_id" in row
    }
    if bundle.removal is not None:
        from_metrics.add(bundle.removal.developer_id)
    return tuple(sorted(from_metrics))


def _resolve_sha_ref_path(config: ProjectConfig) -> Path | None:
    raw_val = config.values.get("sha_reference_dir")
    if not isinstance(raw_val, str) or not raw_val.strip():
        return None
    candidate = Path(raw_val)
    return candidate.resolve() if candidate.is_absolute() else (config.root / candidate).resolve()


def _run_real_analysis(
    config: ProjectConfig,
    *,
    selection_mode: SelectionMode = "pagerank",
    developer_id: str | None = None,
) -> tuple[AnalysisBundle, VisualBundle]:
    """Gerçek veri akışını ve hazır ağ görsellerini içerik-özetli cache ile çalıştır (UI-02)."""
    cache_key = build_cache_key(
        source_manifest_hash=compute_path_digest(config.resolve("raw_data_path")),
        config_hash=compute_config_digest(config.values),
        analysis_cutoff=config.cutoff,
        developer_id=developer_id,
        model_id=compute_path_digest(config.resolve("model_path")),
        mode="real",
        selection_mode=selection_mode,
        sha_reference_hash=compute_path_digest(_resolve_sha_ref_path(config)),
    )
    cache_store = st.session_state.get("devrescue_real_cache")
    if not isinstance(cache_store, dict):
        cache_store = {}
        st.session_state["devrescue_real_cache"] = cache_store

    cached_entry = cache_store.get(cache_key)
    if (
        isinstance(cached_entry, tuple)
        and len(cached_entry) == 2
        and isinstance(cached_entry[0], AnalysisBundle)
        and isinstance(cached_entry[1], VisualBundle)
        and cached_entry[1].files
        and all(path.is_file() for path in cached_entry[1].files)
    ):
        return cached_entry[0], cached_entry[1]

    visuals_dir = config.resolve("artifact_dir") / "visuals" / cache_key[:12]
    bundle, visuals = assemble_analysis_with_visuals(
        config,
        developer_id=developer_id,
        selection_mode=selection_mode,
        visuals_output_dir=visuals_dir,
    )
    if len(cache_store) >= 16:
        cache_store.pop(next(iter(cache_store)))
    cache_store[cache_key] = (bundle, visuals)
    st.session_state["devrescue_cache_key"] = cache_key
    st.session_state["devrescue_bundle"] = bundle
    st.session_state["devrescue_visuals"] = visuals
    return bundle, visuals


def _render_fixture_flow(config: ProjectConfig, *, selection_mode: SelectionMode) -> None:
    """Açıkça etiketli sentetik fixture akışını kişi/kesim değişimine duyarlı cache ile sun."""
    base_bundle, selectable, _ = build_fixture_bundle(analysis_cutoff=config.cutoff)

    manual_dev: str | None = None
    if selection_mode == "manual":
        with st.sidebar:
            manual_dev = st.selectbox(
                "Geliştirici seçin (Sosyal ∪ Aktif Teknik)",
                options=selectable,
                index=0,
            )

    cache_key = build_cache_key(
        source_manifest_hash=base_bundle.metadata.source_manifest_hash,
        config_hash=compute_config_digest(config.values),
        analysis_cutoff=config.cutoff,
        developer_id=manual_dev,
        model_id=None,
        mode="synthetic_fixture",
        selection_mode=selection_mode,
    )

    if st.session_state.get("devrescue_fixture_key") != cache_key:
        bundle, _, active_tech = build_fixture_bundle(
            analysis_cutoff=config.cutoff,
            developer_id=manual_dev,
            selection_mode=selection_mode,
            include_model=False,
        )
        st.session_state["devrescue_fixture_key"] = cache_key
        st.session_state["devrescue_fixture_bundle"] = bundle
        st.session_state["devrescue_fixture_tech"] = active_tech

    bundle = st.session_state["devrescue_fixture_bundle"]
    active_tech = st.session_state["devrescue_fixture_tech"]
    _render_analysis_views(
        bundle=bundle,
        config=config,
        visuals=None,
        is_synthetic=True,
        active_tech_summary=active_tech,
    )


def _render_readiness_panel(
    config: ProjectConfig, *, raw_exists: bool, model_exists: bool
) -> None:
    col1, col2, col3 = st.columns(3)
    col1.metric("Analiz Kesimi (UTC)", config.cutoff.date().isoformat())
    col2.metric("Ham RxJava JSON", "Bulundu" if raw_exists else "Eksik")
    col3.metric("Eğitilmiş RF Modeli", "Bulundu" if model_exists else "Eksik (MODEL_UNAVAILABLE)")
    st.info("Kurulum doğrulama komutu: python -m devrescue.pipeline --config config/default.json --check")


def _render_analysis_views(
    *,
    bundle: AnalysisBundle,
    config: ProjectConfig,
    visuals: VisualBundle | None,
    is_synthetic: bool,
    active_tech_summary: Mapping[str, Any] | None,
) -> None:
    tabs = st.tabs(
        [
            "1. Veri & Kalite",
            "2. Ağlar & Metrikler",
            "3. Ayrılma Simülasyonu",
            "4. İş Birliği Önerileri (0–3)",
            "5. RF Değerlendirme",
            "6. İndirme (CSV/JSON)",
        ]
    )

    with tabs[0]:
        _render_data_quality_tab(bundle, is_synthetic=is_synthetic)
    with tabs[1]:
        _render_networks_metrics_tab(bundle, visuals=visuals, active_tech_summary=active_tech_summary)
    with tabs[2]:
        _render_removal_tab(bundle)
    with tabs[3]:
        _render_recommendations_tab(bundle)
    with tabs[4]:
        _render_rf_tab(bundle)
    with tabs[5]:
        _render_downloads_tab(bundle)


def _render_data_quality_tab(bundle: AnalysisBundle, *, is_synthetic: bool) -> None:
    """UI-03: Sözleşme konumundan (quality['identity_provenance']) politika, sürüm, hash ve kapsamı oku."""
    st.subheader("Veri Kaynağı, Kesim ve Kalite Durumu")
    q = bundle.quality
    prov = extract_identity_provenance(q)

    identity_policy = prov.get("identity_policy") or "belirtilmedi"
    sha_version = prov.get("sha_reference_version") or "-"
    manifest_hash = prov.get("sha_reference_manifest_hash") or "-"
    observed_until = prov.get("observed_until")
    assumed_until = prov.get("assumed_observed_until")
    coverage_status = prov.get("coverage_status")

    if observed_until is None:
        observed_label = "Bilinmeyen gözlem kapsamı (INCOMPLETE_HORIZON)"
        if assumed_until:
            observed_label += f" • Proxy: {assumed_until} ({coverage_status or 'assumed'})"
    else:
        observed_label = str(observed_until)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Durum", bundle.metadata.status)
    c2.metric("Kesim (C - UTC)", bundle.metadata.analysis_cutoff.date().isoformat())
    c3.metric("Veri Modu", "Sentetik Fixture" if is_synthetic else "Gerçek SNet Arşivi")
    c4.metric("Kimlik Politikası", sanitize_text(identity_policy, max_length=40))

    windows = q.get("windows", {})
    if isinstance(windows, Mapping) and windows:
        st.markdown("**Aktif Zaman Pencereleri (Ayrı Dönemler):**")
        w_rows = []
        for name, bounds in windows.items():
            if isinstance(bounds, Mapping):
                w_rows.append(
                    {
                        "Pencere": name,
                        "Başlangıç (UTC)": bounds.get("start") or "Arşiv başlangıcı",
                        "Bitiş (UTC, hariç)": bounds.get("end") or "",
                    }
                )
        if w_rows:
            st.dataframe(pd.DataFrame(w_rows), use_container_width=True, hide_index=True)

    st.markdown(
        "**Provenans (`quality.identity_provenance`):** "
        f"`run_id={bundle.metadata.run_id}` • "
        f"`schema_version={bundle.metadata.schema_version}` • "
        f"`identity_policy={identity_policy}` • "
        f"`sha_reference_version={sha_version}` • "
        f"`sha_reference_manifest_hash={sanitize_text(manifest_hash, max_length=72)}` • "
        f"`observed_until={observed_label}`"
    )
    if observed_until is None or "INCOMPLETE_HORIZON" in bundle.metadata.warnings:
        st.warning(
            "Gözlem kapsamı uyarısı (INCOMPLETE_HORIZON): Doğrulanmış `observed_until` alanı "
            "`null` olduğundan gözlenmeyen etkileşimler kesin negatif ilişki olarak yorumlanamaz."
        )
    if bundle.metadata.warnings:
        st.info("Uyarılar: " + ", ".join(bundle.metadata.warnings))

    ref = q.get("reference_report_counts")
    cur = q.get("current_run_counts")
    if isinstance(ref, Mapping) and isinstance(cur, Mapping):
        st.markdown("**Kaynak Rapor Referansı vs. Bu Çalıştırma (Ham ad/e-posta gösterilmez):**")
        st.json({"kaynak_rapor_referansi": dict(ref), "bu_calistirma": dict(cur)})
    else:
        public_q = build_public_quality_summary(q)
        real_sections = {
            k: public_q[k]
            for k in ("archive", "cutoff", "archive_comment_reconciliation", "technical")
            if k in public_q
        }
        if real_sections:
            st.markdown("**Gerçek Çalıştırma Temizlik ve Kapsam Özeti (Ham ad/e-posta içermez):**")
            st.json(real_sections)


def _render_networks_metrics_tab(
    bundle: AnalysisBundle,
    *,
    visuals: VisualBundle | None,
    active_tech_summary: Mapping[str, Any] | None,
) -> None:
    st.subheader("Tarihsel Sosyal Ağ Metrikleri — H(C)")
    summary = bundle.historical_metrics.graph_summary
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Düğüm (H)", summary.get("node_count", 0))
    c2.metric("Yönlü Kenar (H)", summary.get("edge_count", 0))
    c3.metric(
        "Zayıf Bileşen / LCC",
        f"{summary.get('weak_component_count', 0)} / {summary.get('largest_component_size', 0)}",
    )
    c4.metric("Louvain Topluluk", summary.get("community_count", 0))

    if bundle.historical_metrics.developer_metrics:
        df_metrics = pd.DataFrame(bundle.historical_metrics.developer_metrics)
        df_metrics["community_id"] = df_metrics["developer_id"].map(
            bundle.historical_metrics.community_id
        )
        df_metrics = df_metrics.sort_values(
            by=["pagerank", "developer_id"], ascending=[False, True]
        )
        st.dataframe(df_metrics, use_container_width=True, hide_index=True)
    else:
        st.info("Sosyal ağ metrik tablosu boş.")

    st.subheader("Ağ Görselleri (Kişi 4 VisualBundle — Tarihsel H(C))")
    if visuals is not None and visuals.files:
        rendered_any = False
        for path, caption in zip(visuals.files, visuals.captions, strict=False):
            if path.is_file():
                st.image(str(path), caption=sanitize_text(caption))
                rendered_any = True
        if not rendered_any:
            st.warning("Ağ görseli dosyaları diskte bulunamadı; analiz yeniden çalıştırılmalıdır.")
    else:
        st.info(
            "Hazır ağ görselleri (Kişi 4 VisualBundle) henüz bağlanmadı; sayısal tablolar gösterilmektedir."
        )

    effective_tech = active_tech_summary or (
        bundle.quality.get("active_technical_summary")
        if isinstance(bundle.quality.get("active_technical_summary"), Mapping)
        else None
    )
    if effective_tech and effective_tech.get("technical_edges"):
        st.subheader("Aktif Teknik Katkılar — R12(C) (Son 12 Ay)")
        st.dataframe(
            pd.DataFrame(effective_tech["technical_edges"]),
            use_container_width=True,
            hide_index=True,
        )


def _render_removal_tab(bundle: AnalysisBundle) -> None:
    st.subheader("Düğüm Çıkarma (Node Removal) Simülasyonu")
    removal = bundle.removal
    if removal is None:
        st.info("Seçili geliştirici veya ayrılma sonucu yok.")
        return

    st.markdown(f"**Simüle Edilen Geliştirici:** `{removal.developer_id}`")
    col_before, col_after = st.columns(2)
    with col_before:
        st.markdown("**Sosyal Ağ — Önce (`H(C)`):**")
        st.json(removal.before)
    with col_after:
        st.markdown("**Sosyal Ağ — Sonra (`H(C) \\ {d}`):**")
        st.json(removal.after)

    st.markdown("**Etkilenen Aktif Modüller — `R12(C)` (Commit Payı `R` Azalan Sırada):**")
    if removal.affected_modules:
        df_risk = pd.DataFrame(removal.affected_modules)
        st.dataframe(df_risk, use_container_width=True, hide_index=True)
    else:
        st.info("Seçilen geliştiricinin R12 penceresinde etkilediği aktif modül bulunmamaktadır.")

    if removal.coverage_warnings:
        for warning in removal.coverage_warnings:
            st.caption(f"Kapsam uyarısı: {sanitize_text(warning)}")


def _render_recommendations_tab(bundle: AnalysisBundle) -> None:
    st.subheader("Önleyici İş Birliği Önerileri (En Fazla 3)")
    if "MODEL_UNAVAILABLE" in bundle.metadata.warnings:
        st.warning(
            "Eğitilmiş RF modeli bulunamadı (MODEL_UNAVAILABLE): yeni bağlantılar için RF skoru "
            "kullanılamamıştır; bu görünüm RF tesliminin tamamlandığı anlamına gelmez."
        )

    if not bundle.recommendations:
        st.info(
            "Bu geliştirici ve kesim için üretilebilecek uygun önleyici iş birliği önerisi bulunamadı (0 öneri)."
        )
        return

    rows = []
    for rec in bundle.recommendations:
        pot = rec.potential_after
        still_fragile = bool(pot.get("still_fragile", False))
        fragile_label = (
            "0→1 (Hâlâ Kırılgan)"
            if still_fragile
            else f"{pot.get('a_after', '?')}→{pot.get('a_potential', '?')} (Eşik Dışı)"
        )
        rows.append(
            {
                "Sıra": rec.rank,
                "Aday": rec.candidate_id,
                "Modül": rec.module_id,
                "S": round(rec.S, 3),
                "T": round(rec.T, 3),
                "R": round(rec.R, 3),
                "Puan": round(rec.score, 3),
                "Dayanak": rec.social_basis,
                "Gerçek a_after": pot.get("a_after"),
                "Varsayımsal Etki (Yeterli Eğitim Varsayımı)": fragile_label,
                "Gerekçe": sanitize_text(rec.reason, max_length=320),
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.caption(
        "Not: Varsayımsal etki yalnızca adayın yeterli eğitimle bağımsız katkı sağlayabildiği "
        "varsayımı altında gösterilir; kanıtlanmış bilgi aktarımı veya yüzde kesin risk azalması değildir."
    )


def _format_metric(value: Any) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{float(value):.4f}"
    return "-" if value is None else str(value)


def _render_rf_tab(bundle: AnalysisBundle) -> None:
    st.subheader("Random Forest Bağlantı Tahmini Değerlendirmesi")
    st.caption(
        "Not: Değerlendirme metrikleri kilitli geçmiş test dönemine (2015 ilk 6 ay) aittir; "
        "analiz kesimi C'deki gelecek 6 ay arşivde gözlenmemiştir."
    )
    evaluation = bundle.evaluation
    has_nested = isinstance(evaluation.get("test"), Mapping) or isinstance(
        evaluation.get("validation"), Mapping
    )
    is_unavailable = (
        "MODEL_UNAVAILABLE" in bundle.metadata.warnings
        or evaluation.get("status") == "MODEL_UNAVAILABLE"
        or (not has_nested and not evaluation.get("available", False))
    )
    if is_unavailable:
        st.warning(
            "Eğitilmiş RF modeli henüz mevcut değil (MODEL_UNAVAILABLE). "
            "Eksik model gerçek 0 başarı olarak gösterilmez."
        )
        return

    test_metrics = evaluation.get("test") if isinstance(evaluation.get("test"), Mapping) else evaluation
    val_metrics = evaluation.get("validation") if isinstance(evaluation.get("validation"), Mapping) else None

    periods = bundle.model_card.get("periods") if isinstance(bundle.model_card, Mapping) else None
    test_period = periods.get("test") if isinstance(periods, Mapping) else None
    val_period = periods.get("validation") if isinstance(periods, Mapping) else None
    test_span = (
        f"{str(test_period.get('cutoff', ''))[:10]} → {str(test_period.get('label_end', ''))[:10]}"
        if isinstance(test_period, Mapping) and test_period.get("cutoff")
        else "2015-01-01 → 2015-07-01"
    )
    val_span = (
        f"{str(val_period.get('cutoff', ''))[:10]} → {str(val_period.get('label_end', ''))[:10]}"
        if isinstance(val_period, Mapping) and val_period.get("cutoff")
        else "2014-07-01 → 2015-01-01"
    )

    st.markdown(f"**Kilitli Test Dönemi ({test_span}):**")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Test Precision", _format_metric(test_metrics.get("precision")))
    c2.metric("Test Recall", _format_metric(test_metrics.get("recall")))
    c3.metric("Test F1", _format_metric(test_metrics.get("f1")))
    c4.metric("Eşik (Threshold)", _format_metric(test_metrics.get("threshold")))

    test_counts = test_metrics.get("class_counts")
    if isinstance(test_counts, Mapping):
        st.caption(
            f"Test sınıf dağılımı — Pozitif: {test_counts.get('positive', '-')}, "
            f"Negatif: {test_counts.get('negative', '-')}, "
            f"Toplam çift: {test_metrics.get('row_count', '-')}"
        )

    if val_metrics is not None:
        st.markdown(f"**Doğrulama (Validation) Dönemi ({val_span}):**")
        v1, v2, v3, v4 = st.columns(4)
        v1.metric("Val Precision", _format_metric(val_metrics.get("precision")))
        v2.metric("Val Recall", _format_metric(val_metrics.get("recall")))
        v3.metric("Val F1", _format_metric(val_metrics.get("f1")))
        v4.metric("Val Eşik", _format_metric(val_metrics.get("threshold")))

    card_prov = (
        bundle.model_card.get("identity_provenance")
        if isinstance(bundle.model_card.get("identity_provenance"), Mapping)
        else {}
    )
    coverage_status = (
        bundle.model_card.get("coverage_status")
        or card_prov.get("coverage_status")
        or test_metrics.get("coverage_status")
    )
    assumed_until = (
        bundle.model_card.get("assumed_observed_until")
        or card_prov.get("assumed_observed_until")
        or test_metrics.get("assumed_observed_until")
    )
    observed_until_val = (
        card_prov.get("observed_until")
        if "observed_until" in card_prov
        else test_metrics.get("observed_until")
    )
    if coverage_status == "assumed" or observed_until_val is None:
        st.warning(
            "Kapsam sınırlılığı: `observed_until=null` korunmuştur"
            + (
                f"; varsayımsal gözlem sınırı (proxy) `{assumed_until}` olarak raporlanmıştır."
                if assumed_until
                else "."
            )
            + " Negatif etiketler arşivde gözlenmeyen etkileşimleri temsil eder."
        )

    st.markdown("**Model Kartı ve Dönemler:**")
    st.json(sanitize_for_export(bundle.model_card))


def _render_downloads_tab(bundle: AnalysisBundle) -> None:
    st.subheader("Sonuçları Dışa Aktar (CSV & JSON)")
    st.caption(
        "Tüm indirmeler run_id, C kesimi, alt pencere tarihleri ve gerçek/varsayımsal ayrımını "
        "korur; NaN/Infinity, iç denetim/karantina satırları ve ham ad/e-posta içermez."
    )
    safe_run_id = sanitize_filename_token(bundle.metadata.run_id)
    col1, col2, col3 = st.columns(3)
    col1.download_button(
        "Modül Risk Tablosu (CSV)",
        data=export_risk_csv(bundle),
        file_name=f"devrescue_risk_{safe_run_id}.csv",
        mime="text/csv",
    )
    col2.download_button(
        "İş Birliği Önerileri (CSV)",
        data=export_recommendations_csv(bundle),
        file_name=f"devrescue_recommendations_{safe_run_id}.csv",
        mime="text/csv",
    )
    col3.download_button(
        "Tam AnalysisBundle (JSON)",
        data=export_bundle_json(bundle),
        file_name=f"devrescue_bundle_{safe_run_id}.json",
        mime="application/json",
    )

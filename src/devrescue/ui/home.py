"""Kişi 5 — Ömer Faruk Bakırcı: DevRescue Streamlit Arayüzü (U2 / U4 / KAB06).

- Tek uygulama içinde 6 görünüm: Veri & Kalite, Ağlar & Metrikler, Ayrılma Simülasyonu,
  Önleyici İş Birliği Önerileri (0–3), RF Değerlendirme ve CSV/JSON İndirme.
- Gerçek veri veya bağımlı modüller eksikliğinde ASLA sessizce sentetik veriye geçmez;
  sentetik önizleme yalnızca kullanıcı açıkça seçtiğinde ve etiketli olarak çalışır.
- Kişi veya kesim tarihi C değiştiğinde cache anahtarı yenilenir; eski sonuç kalmaz.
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
from devrescue.orchestration import assemble_analysis
from devrescue.ui.fixture_data import build_fixture_bundle
from devrescue.ui.state import (
    build_cache_key,
    export_bundle_json,
    export_recommendations_csv,
    export_risk_csv,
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
            options=("Varsayılan (En Yüksek PageRank)", "En Yüksek Arasındalık (Betweenness)", "Elle Seçim"),
            index=0,
        )
        mode_map = {
            "Varsayılan (En Yüksek PageRank)": "pagerank",
            "En Yüksek Arasındalık (Betweenness)": "betweenness",
            "Elle Seçim": "manual",
        }
        selection_mode = mode_map[selection_mode_label]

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
        bundle = _run_real_analysis(config)
    except ModuleNotReady as exc:
        st.warning(
            f"Bağımlı modül henüz uygulanmadı: {exc}. Gerçek sonuç yerine sahte veri "
            "üretilmedi; sol menüden etiketli Sentetik Fixture Önizleme Modu'nu inceleyebilirsiniz."
        )
        _render_readiness_panel(config, raw_exists=raw_exists, model_exists=model_exists)
        return
    except Exception as exc:  # pragma: no cover - beklenmedik çalışma hatası koruması
        st.error(f"Analiz çalıştırılırken hata oluştu: {sanitize_text(exc)}")
        return

    _render_analysis_views(
        bundle=bundle,
        config=config,
        visuals=None,
        is_synthetic=False,
        active_tech_summary=None,
    )


def _run_real_analysis(config: ProjectConfig) -> AnalysisBundle:
    """Gerçek veri akışını deterministik cache anahtarıyla çalıştır."""
    cache_key = build_cache_key(
        source_manifest_hash=str(config.resolve("raw_data_path")),
        config_hash=str(config.path),
        analysis_cutoff=config.cutoff,
        developer_id=None,
        model_id=str(config.resolve("model_path")),
        mode="real",
    )
    cached_key = st.session_state.get("devrescue_cache_key")
    cached_bundle = st.session_state.get("devrescue_bundle")
    if cached_key == cache_key and isinstance(cached_bundle, AnalysisBundle):
        return cached_bundle

    bundle = assemble_analysis(config)
    st.session_state["devrescue_cache_key"] = cache_key
    st.session_state["devrescue_bundle"] = bundle
    return bundle


def _render_fixture_flow(config: ProjectConfig, *, selection_mode: str) -> None:
    """Açıkça etiketli sentetik fixture akışını kişi değişimine duyarlı cache ile sun."""
    # Önce seçilebilir geliştiricileri almak için varsayılan fixture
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
        config_hash=base_bundle.metadata.config_hash,
        analysis_cutoff=config.cutoff,
        developer_id=manual_dev if selection_mode == "manual" else selection_mode,
        model_id=None,
        mode="synthetic_fixture",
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
    st.subheader("Veri Kaynağı, Kesim ve Kalite Durumu")
    q = bundle.quality
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Durum", bundle.metadata.status)
    c2.metric("Kesim (C - UTC)", bundle.metadata.analysis_cutoff.date().isoformat())
    c3.metric("Veri Modu", "Sentetik Fixture" if is_synthetic else "Gerçek SNet Arşivi")
    c4.metric("Kimlik Politikası", sanitize_text(q.get("identity_policy", "belirtilmedi"), max_length=40))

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
        "**Provenans:** "
        f"`run_id={bundle.metadata.run_id}` • "
        f"`schema_version={bundle.metadata.schema_version}` • "
        f"`sha_reference_version={q.get('sha_reference_version', '-')}` • "
        f"`observed_until={q.get('observed_until', '-')}`"
    )
    if bundle.metadata.warnings:
        st.info("Uyarılar: " + ", ".join(bundle.metadata.warnings))

    ref = q.get("reference_report_counts")
    cur = q.get("current_run_counts")
    if isinstance(ref, Mapping) and isinstance(cur, Mapping):
        st.markdown("**Kaynak Rapor Referansı vs. Bu Çalıştırma (Ham ad/e-posta gösterilmez):**")
        st.json({"kaynak_rapor_referansi": dict(ref), "bu_calistirma": dict(cur)})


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
    c3.metric("Zayıf Bileşen / LCC", f"{summary.get('weak_component_count', 0)} / {summary.get('largest_component_size', 0)}")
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

    st.subheader("Ağ Görselleri (Kişi 4 VisualBundle)")
    if visuals is not None and visuals.files:
        for path, caption in zip(visuals.files, visuals.captions, strict=False):
            if path.is_file():
                st.image(str(path), caption=sanitize_text(caption))
    else:
        st.info("Hazır ağ görselleri (Kişi 4 VisualBundle) henüz bağlanmadı; sayısal tablolar gösterilmektedir.")

    if active_tech_summary and active_tech_summary.get("technical_edges"):
        st.subheader("Aktif Teknik Katkılar — R12(C) (Son 12 Ay)")
        st.dataframe(
            pd.DataFrame(active_tech_summary["technical_edges"]),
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
        st.info("Bu geliştirici ve kesim için üretilebilecek uygun önleyici iş birliği önerisi bulunamadı (0 öneri).")
        return

    rows = []
    for rec in bundle.recommendations:
        pot = rec.potential_after
        still_fragile = bool(pot.get("still_fragile", False))
        fragile_label = "0→1 (Hâlâ Kırılgan)" if still_fragile else f"{pot.get('a_after', '?')}→{pot.get('a_potential', '?')} (Eşik Dışı)"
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


def _render_rf_tab(bundle: AnalysisBundle) -> None:
    st.subheader("Random Forest Bağlantı Tahmini Değerlendirmesi")
    st.caption(
        "Not: Değerlendirme metrikleri kilitli geçmiş test dönemine (2015 ilk 6 ay) aittir; "
        "analiz kesimi C'deki gelecek 6 ay arşivde gözlenmemiştir."
    )
    if not bundle.evaluation.get("available", False):
        st.warning(
            "Eğitilmiş RF modeli henüz mevcut değil (MODEL_UNAVAILABLE). "
            "Eksik model gerçek 0 başarı olarak gösterilmez."
        )
        return

    c1, c2, c3 = st.columns(3)
    c1.metric("Precision", bundle.evaluation.get("precision", "-"))
    c2.metric("Recall", bundle.evaluation.get("recall", "-"))
    c3.metric("F1", bundle.evaluation.get("f1", "-"))
    st.markdown("**Model Kartı ve Dönemler:**")
    st.json(bundle.model_card)


def _render_downloads_tab(bundle: AnalysisBundle) -> None:
    st.subheader("Sonuçları Dışa Aktar (CSV & JSON)")
    st.caption(
        "Tüm indirmeler run_id, C kesimi, alt pencere tarihleri ve gerçek/varsayımsal ayrımını "
        "korur; NaN/Infinity ve ham ad/e-posta içermez."
    )
    col1, col2, col3 = st.columns(3)
    col1.download_button(
        "Modül Risk Tablosu (CSV)",
        data=export_risk_csv(bundle),
        file_name=f"devrescue_risk_{bundle.metadata.run_id}.csv",
        mime="text/csv",
    )
    col2.download_button(
        "İş Birliği Önerileri (CSV)",
        data=export_recommendations_csv(bundle),
        file_name=f"devrescue_recommendations_{bundle.metadata.run_id}.csv",
        mime="text/csv",
    )
    col3.download_button(
        "Tam AnalysisBundle (JSON)",
        data=export_bundle_json(bundle),
        file_name=f"devrescue_bundle_{bundle.metadata.run_id}.json",
        mime="application/json",
    )

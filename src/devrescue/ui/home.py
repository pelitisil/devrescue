"""Kişi 5: başlangıç sayfası. Henüz gerçek analiz veya model sonucu yok."""

from pathlib import Path

import streamlit as st

from devrescue.config import ConfigError, load_config


def main() -> None:
    st.set_page_config(page_title="DevRescue", layout="wide")
    st.title("DevRescue")
    st.warning("Başlangıç iskeleti — gerçek veri analizi, model ve öneriler henüz uygulanmadı.")
    st.caption("PRD 1.3 • veri sözleşmesi 3 • geliştirme başlangıcı")
    config_name = st.text_input("Yapılandırma dosyası", "config/default.json")
    try:
        config = load_config(Path(config_name))
    except ConfigError as exc:
        st.error(str(exc))
        return
    st.write("Analiz kesimi (UTC):", config.cutoff.isoformat())
    st.write(
        "Gerçek veri dosyası:",
        "bulundu" if config.resolve("raw_data_path").is_file() else "henüz eklenmedi",
    )
    st.info("İlk kontrol: python -m devrescue.pipeline --config config/default.json --check")
    st.subheader("Bekleyen proje bileşenleri")
    st.markdown(
        "- Veri/kimlik ve teknik dönüşüm\n- H, R12 ve F6 görünümleri\n- RF eğitimi ve test raporu\n- Metrikler, ayrılma ve öneri motoru"
    )
    st.caption(
        "Kişi 5 bu başlangıcı gerçek AnalysisBundle ve hazır VisualBundle çıktılarıyla bağlayacak."
    )

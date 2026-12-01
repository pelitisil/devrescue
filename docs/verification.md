# Başlangıç paketi doğrulaması

1 Aralık 2026 — Linux, Python 3.12.14.

- `uv run --locked pytest -q`: 7 başlangıç testi geçti.
- `uv run --locked ruff check .`: başarılı.
- `uv lock --check`: başarılı.
- `uv build`: kaynak dağıtımı ve wheel üretildi.
- Testler: proje dışından import, yapılandırma yolları, geçersiz kuralların reddi, eksik veri/uygulanmamış analiz davranışı ve Streamlit başlangıç ekranı.
- ZIP dosyaları kaynak dosyalarla byte düzeyinde karşılaştırıldı; arşiv bütünlüğü kontrol edildi.

Gerçek veri temizleme, ağ analizi, model eğitimi ve öneri algoritmaları henüz uygulanmadı; bunların doğrulandığı iddia edilmez. Windows kurulum komutları README içinde sunulur; Windows ortamında çalıştırılmadı.

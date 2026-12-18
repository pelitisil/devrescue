# Başlangıç paketi doğrulaması

1 Aralık 2026 — Linux, Python 3.12.14.

- `uv run --locked pytest -q`: 7 başlangıç testi geçti.
- `uv run --locked ruff check .`: başarılı.
- `uv lock --check`: başarılı.
- `uv build`: kaynak dağıtımı ve wheel üretildi.
- Testler: proje dışından import, yapılandırma yolları, geçersiz kuralların reddi, eksik veri/uygulanmamış analiz davranışı ve Streamlit başlangıç ekranı.
- ZIP dosyaları kaynak dosyalarla byte düzeyinde karşılaştırıldı; arşiv bütünlüğü kontrol edildi.

Gerçek veri temizleme, ağ analizi, model eğitimi ve öneri algoritmaları henüz uygulanmadı; bunların doğrulandığı iddia edilmez. Windows kurulum komutları README içinde sunulur; Windows ortamında çalıştırılmadı.

## 18 Aralık 2026 — Kişi 1 doğrulama kaydı

Yukarıdaki sonuçlar 1 Aralık başlangıç paketine aittir. Birleşik kodun
önceki Windows koşusunda `b830e4c` için **900 passed, 8 skipped** kaydedildi.
Atlanan sekiz gerçek symlink senaryosu Windows ayrıcalık sınırına bağlıydı.
Junction testleri geçti. [Kabul kanıtları](person1-acceptance.md) gerçek
veri kesimlerini ve sentetik testleri ayırır. Temiz kurulum ve yeni fiziksel
paket denetimi V5-B kapsamında bekliyor.

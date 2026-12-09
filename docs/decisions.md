# Karar kaydı

| Tarih | Karar | Etkilenen roller | Durum |
|---|---|---|---|
| 2026-12-01 | PRD 1.3 ve schema 3 başlangıç alındı | Tümü | Kaynak kararı |
| 2026-12-01 | Repo başlangıcı Kişi 2, uygulama entegrasyonu Kişi 5 | 2,5 | Kaynak kararı |
| 2026-12-01 | contracts kökte paketlenir; alanlar G0 taslağıdır | Tümü | Ekip onayı bekliyor |
| 2026-12-09 | Teknik commit kimlikleri için sabit SHA v1 referansıyla `retrospective_sha_standardization` politikası kabul edildi; arka planda `github_user_id` ile doğrulama yapılıp ortak anahtar `dev:<login>` olarak korunur (`schema_version=3` değişmez) | Tümü | Onaylandı |

## 2026-12-09 — SHA Bazlı Geriye Dönük Kimlik Standardizasyonu (PRD 1.4 Sözleşme Eki)

- **Neden:** `ReactiveX-RxJava.json` içinde doğrudan profil e-posta eşleşmesi 308/3.015 commit ile sınırlı kalmış, tek yazarlı PR çıkarımında ise kritik geliştiricilerde e-posta çakışmaları gözlenmiştir. Mevcut 3.015 commit'in kendi SHA'ları üzerinden sabit GitHub referansıyla (v1) sorgulanması 2.718 commit'te (2.298 uygun kaynak commit'in 2.058'inde) çakışmasız hesap bağlantısı sağlamıştır.
- **Eski / Yeni Davranış:**
  - *Eski:* Commit yazarlığı için yalnızca arşiv içi PR/e-posta çıkarımı.
  - *Yeni:* Sabit SHA v1 referansı (`sha_reference.py`) üzerinden birebir `commit_sha` eşlemesi yapılır. Aynı ad/e-posta üzerinden diğer commit'lere otomatik yayma yapılmaz; boş veya çakışan kayıtlar karantinada ve kalite raporunda kalır. Sosyal ağ kullanıcıları teknik eşleme eksik diye silinmez.
- **Ortak Anahtar ve Sayısal ID Kuralı:**
  - Sosyal okuyucu (`raw_io.py`) PR sahibi ve yorum yazarlarının sayısal GitHub `id` (`created_by.id`, `comments[].author.id`) alanlarını kaynak konumuyla taşır.
  - Eşleştirme arka planda `github_user_id` üzerinden doğrulanır; kullanıcı adı sonradan değişmiş aynı `github_user_id`'li kayıtlar tek bir kanonik `dev:<login>` anahtarında birleştirilir. Tüm grafik, ML, risk ve öneri katmanlarında `dev:<login>` anahtarı korunur (`github_user_id` ek kanıt alanı olarak taşınır).
- **Politika Ayrımı ve Provenans:**
  - `strict_historical` (kesim öncesi tarihsel olay kanıtı) ile `retrospective_sha_standardization` (gözlem tarihinde sabitlenmiş SHA referansı) ayrı politika etiketiyle kaydedilir; yapay `available_at` üretilmez.
  - Olay, aktivite ve rename zaman sınırları (`cutoff`) ile RF modeli, 6 özellik ve 6 aylık dönemler değişmez.
  - `identity_policy`, `sha_reference_version`, `sha_reference_manifest_hash` ve `observed_until` bilgileri `quality` / `metadata` üzerinden ML ve Streamlit arayüzüne kadar taşınır.
- **Etkilenen Roller / Dosyalar:** Kişi 1 (`raw_io.py`, `identity.py`, `asof.py`), Kişi 2 (`technical.py`), Kişi 3 (`ml/` model kartı & raporlama), Kişi 4 (`risk/` kapsam uyarıları), Kişi 5 (`contracts.md`, `context.py`, `ui/`).

Yeni karar: tarih, neden, eski/yeni davranış, etkilenen roller/dosyalar,
sürüm ve doğrulama kanıtıyla eklenir. Test başarısına bakarak dönemler kaydırılmaz.

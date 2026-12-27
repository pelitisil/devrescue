# Karar kaydı

> **18 Aralık 2026 · Uygulama güncellemesi.** Aşağıdaki durum sütunu ve
> 13 Aralık metni karar tarihindeki uygulamayı kaydeder. O tarihte bekleyen
> ML değişikliklerinin güncel durumu belgenin sonundaki uygulama notundadır.

| Tarih | Karar | Etkilenen roller | Durum |
|---|---|---|---|
| 2026-12-01 | PRD 1.3 ve schema 3 başlangıç alındı | Tümü | Kaynak kararı |
| 2026-12-01 | Repo başlangıcı Kişi 2, uygulama entegrasyonu Kişi 5 | 2,5 | Kaynak kararı |
| 2026-12-01 | contracts kökte paketlenir; alanlar G0 taslağıdır | Tümü | Ekip onayı bekliyor |
| 2026-12-09 | Teknik commit kimlikleri için sabit SHA v1 referansıyla `retrospective_sha_standardization` politikası kabul edildi; arka planda `github_user_id` ile doğrulama yapılıp ortak anahtar `dev:<login>` olarak korunur (`schema_version=3` değişmez) | Tümü | Onaylandı |
| 2026-12-13 | Geçmiş ML aday, özellik ve skorlama girdilerinde kontrollü `partial` kabulü | Tümü | Onaylandı, ML uygulaması bekliyor |
| 2026-12-13 | Tam SHA referans sürümü ve sabit manifest hash'i birlikte doğrulanır ve taşınır | Tümü | Onaylandı, ML ve model kartı uyarlaması bekliyor |
| 2026-12-13 | RxJava PR yorum kapsamı doğrulanana kadar `observed_until=null` ve `INCOMPLETE_HORIZON` korunur | Tümü | Onaylandı, sağlayıcıda uygulanıyor |
| 2026-12-13 | Son PR açılışının yorum kapsamı proxy'si olarak değerlendirilmesi | Tümü | Bekleyen Yöntem Kararı |
| 2026-12-23 | Son PR açılışının açık seçimle ML kapsam varsayımı olarak kullanılması | Tümü | Onaylandı |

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

## 2026-12-13 — Ortak ML ve veri provenansı

`schema_version=3`, PRD 1.4 kimlik standardizasyonu eki, altı özellik, Random
Forest modeli ve mevcut dört ML dönemi korunur.

1. **Geçmiş özellik uygunluğu.** `generate_candidates`, `compute_pair_features`
   ve `score_pairs` için `ok` ve doğrulamaları geçen `partial` girdiler kabul
   edilir. `error` ve `unsupported` reddedilir. Şema, UTC, pencere ve cutoff,
   grafik yapısı, geçmiş sosyal bağ ve aday kümesi kontrolleri korunur.
   Skorlama model geçerliliği ve provenans uyumunu da denetler. Özellikler
   gözlenen ve çözülebilen katkılardan hesaplanır. Teknik kapsam uyarıları,
   çözülemeyen kimlikler ve modül eksiklikleri aktarılır. Eksik katkı ve
   kenarlardan gerçek dünyada sıfır katkı veya ilişkisizlik çıkarılamaz.
   Geçmiş F6 uygunluğu, gelecekteki hedef dönemin tamlığını kanıtlamaz.
   Kişi 3 uygulayana kadar mevcut ML tüketicilerindeki `ok` koşulu geçerlidir.
2. **SHA referans provenansı.** Tam sürüm `rxjava-sha-account-2026-12-06-v1` ve
   sabit manifest SHA256 değeri
   `7cb87a044563055b5c51541379778c1fe4d13d412af184c773486e0b9ed09852` birlikte
   doğrulanır ve model kartına aktarılır. Sürüm adı kısaltılmaz.
   `strict_historical` ve `retrospective_sha_standardization` ayrımı ve
   mevcut `evidence_id` biçimi korunur. SHA gözlem tarihi tarihsel
   `available_at` olarak kullanılmaz.
3. **Gözlem kapsamı.** Sağlayıcı `observed_until=null`,
   `rxjava_pr_comment_coverage_unverified` ve `INCOMPLETE_HORIZON` taşır.
   Arşivdeki son PR açılışı `2015-08-04T23:04:06Z`, son PR yorumu
   `2016-04-14T06:22:44Z` tarihindedir. C anında ve sonrasında 105 ham PR
   yorumu vardır. Bu tarihler eksiksiz yorum kapsamının kanıtı sayılmaz.
   Kapsam doğrulanana kadar kesin negatif etiket ve doğrulanmış tam ufuklu
   RF değerlendirmesi üretilemez.

### Bekleyen Yöntem Kararı — Son PR açılışı proxy'si (13 Aralık tarihsel kaydı)

Son PR açılışının kapsam varsayımı olarak kullanılması ve bu varsayımla
eğitime başlanması onay bekler. Olası provenans alanları ve değerleri
taslaktır:

```json
{
  "observed_until": null,
  "assumed_observed_until": "2015-08-04T23:04:06Z",
  "coverage_status": "assumed",
  "coverage_basis": "last_pr_created_at_proxy"
}
```

Proxy kabul edilirse doğrulanmış `observed_until` null kalır. Varsayılan sınır
ve dayanağı ayrı provenans alanlarında taşınır. Negatif etiket, ilişkinin
ilgili hedef aralığında arşivde gözlenmediği anlamına gelir. Model kartı,
kalite raporu, yöntem belgesi ve UI bu sınırlılığı belirtir. Dört ML dönemi
korunur. Deney, varsayılan kapsamla yürütülen bir deney olarak raporlanır.

### Sahiplik ve teknik doğrulama

| Sorumlu | Görev |
|---|---|
| Kişi 1 — Beyza | Birleşik sağlayıcı, kaynak kapsamı, kimlik ve veri provenansı |
| Kişi 2 — Zeynep | Teknik tüketici, grafikler ve nihai teknik entegrasyon kontrolü |
| Kişi 3 — Nisanur | Kontrollü `partial` kabulü, tam SHA sürümü ve manifest hash doğrulaması, temporal dataset entegrasyonu ve model kartı |
| Kişi 4 — Elif | Risk ve analiz çıktılarında kapsam sınırlılıklarının korunması |
| Kişi 5 — Ömer | Ortak entegrasyon, context, orchestration ve UI üzerinden kalite ve provenans aktarımı |

PR #24 sonrası C kesiminde 2.267 teknik kapsam commit'i, 2.029 katkı üreten
commit, 238 kapsamda katkısız commit ve 3.464 tekil SHA–modül katkısı
doğrulandı. Tarihsel teknik grafikte 72 geliştirici, 56 modül ve 340 kenar
vardır. PR #23 kalite raporu kendi tüketici sürümünün tarihsel çıktısıdır.
Fiziksel paket, ZIP ve manifest hash'leri korunur. Güncel türetilmiş
sonuçlar ve yeniden doğrulama yolu [sağlayıcı belgesinde](event-provider.md)
yer alır.

Yeni karar: tarih, neden, eski/yeni davranış, etkilenen roller/dosyalar,
sürüm ve doğrulama kanıtıyla eklenir. Test başarısına bakarak dönemler kaydırılmaz.

## 2026-12-18 — 13 Aralık kararlarının uygulama durumu

13 Aralık kaydında bekleyen SHA uyarlaması ve kontrollü `partial` kabulü
`b830e4c` üzerinde doğrulandı.

- PR #22 ile tam SHA sürümü ve sabit referans manifestinin SHA256 değeri
  model kartı metadata denetimine bağlandı. PR #26 ile skorlama, model
  kartındaki ve bağlamdaki kimlik politikasını ve referansı karşılaştırır.
- PR #26 sonrasında doğrulamaları geçen `partial` girdilerle geçmiş aday ve
  özellik üretimi çalışır. [Birleşik kabul kaydı](person1-acceptance.md)
  `b830e4c` üzerindeki gerçek beş kesimi ve sentetik skorlama testlerini ayırır.
- `observed_until=null` ve `INCOMPLETE_HORIZON` korunuyor. Son PR tarihine
  dayanan kapsam önerisi hâlen karar bekliyor. `build_temporal_dataset`
  bağlantısı hazır değil ve doğrulanmamış gözlem kapsamıyla gerçek eğitim
  başlayamıyor. Yeni bir yöntem veya şema değişikliği yapılmadı.

### 23 Aralık 2026 · Onaylanan kapsam varsayımı

Ekip, 13 Aralık taslağındaki dört alanı ve değerlerini onayladı. Önceki
bekleme durumu sona erdi. Yeni gözlem kanıtı bulunmadı. Sağlayıcıda
`observed_until=null`, `INCOMPLETE_HORIZON` ve kapsam uyarısı korunur.
ML, [açık seçimle](contracts.md) son PR açılışını
(`2015-08-04T23:04:06Z`) yalnızca varsayımsal sınır olarak kullanabilir.
Negatif etiket, hedef aralıkta ilişkinin arşivde gözlenmediği anlamına
gelir. Deney ve sonuçlar bu sınırlılıkla raporlanır. RF, altı özellik,
dört dönem ve örnekleme değişmez.

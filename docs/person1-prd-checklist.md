# Kişi 1 · PRD gereksinimlerinin teslim kontrolü

**23 Aralık 2026 · Beyza Ayan · İlk inceleme `7a3461f9809f560edd175c5a7efca4771a3107b5`**

Satır 55'in kapanışı `30c9d52` tabanındaki yerel düzeltmeyle doğrulandı.

Satır numaraları [Kişi 1 PRD 1.3](prd/01_Kisi_1_Veri_Kimlik.md) ile
[9 Aralık 2026 tarihli PRD 1.4 sözleşme ekinin](decisions.md#L18) depodaki
metinlerine aittir. 1.4 eki kimlik standardizasyonunu değiştirir. Ortak
şema 3 kalır. Diğer 1.3 hükümlerinin yerine yeni bir PRD varsayılmadı.
Başlık, kaynak künyesi ve tablo ayraçları bağımsız teslim maddesi sayılmadı.
Bir satırda sahipleri farklı birden çok iş varsa ayrı değerlendirildi.

| Kod | Sınıf |
| --- | --- |
| T | Tamamlandı ve doğrulandı |
| E | Ekip bağımlılığı nedeniyle açık |
| K | Eksik ve Kişi 1 tarafından tamamlanabilir |

Kanıtların ayrıntısı [yöntem](person1-data-methodology.md),
[kabul ve test bağlantıları](person1-acceptance.md), [temiz kurulum](verification.md)
ve [KAB06 incelemesinde](person1-kab06-review.md) bulunur.
T yalnız ilgili satırın kapsamını belirtir.

## 1.3 metni ve 1.4 ekinin etkisi

| 1.3 satırı | Gereksinim ve 1.4 etkisi | Sınıf | Kanıt veya açık iş |
| --- | --- | :---: | --- |
| 7–13 | Veri, kimlik, alan sözlüğü, manifest, kalite ve şema koordinasyonu | T | Ortak şema 3. Veri yüzeyi ve sorumluluklar [sözleşmede](contracts.md) kayıtlı. Teknik kurallar Kişi 2'de. |
| 17 | V1, ham çıkarım ve sözlük | T | [Alan sözlüğü](raw-field-dictionary.md), doğrulanmış iki ZIP üyesi ve ham profil. |
| 18 | V2, kimlik ve zaman kanıtı | T | Katı ve retrospektif politikalar ayrı çalıştırıldı. 1.4 ayrıntıları aşağıda. |
| 19 | V3, tek kesim sağlayıcısı | T | Beş kesim ve 15 grafik görünümü, olay ve kenar karşılaştırması. |
| 20 | V4, sosyal temizlik ve kalite | T | Gerçek arşivde 5.645 yorum kararı, iki kalite raporu ve ortak manifest. Farklı kaynakların destek durumu için satır 55'e bakın. |
| 21 | V5, yöntem, test kanıtları ve Kişi 5'i inceleme | T | Yöntem metni, iki temiz üretim, Windows koşusu ve bulgulu UI incelemesi mevcut. Karşı tarafın düzeltmeleri açık. |
| 23 | 24 göreli puan, G1 iş yükü kontrolü ve gerekirse devir | E | 4 + 8 + 3 + 5 + 4 planı doğrulanıyor. G1 ekip iş yükü değerlendirmesinin sonucunu gösteren ayrı kayıt saptanmadı. Yeni bir görev devri varsayılmadı. |
| 27 | RxJava arşivi ve depo referansı, yeni toplama yok | T | 1.4'ün önceden sabitlenmiş SHA girdisi aynı 3.015 commit için kullanıldı. Yeni depo, tarama veya API toplaması yok. |
| 29 | Tek okuma ve kesim yüzeyi, ayrı ML temizliği yok | T | [Sağlayıcı](event-provider.md) üzerinden gerçek kesimler üretildi. Geçmiş aday ve özellikler için teslimat CSV'leri okunmadı. |
| 31 | CleanEventBundle, ham köken, kalite, kural ve metadata | T | 12.716 dosya olayı, 5.645 ham yorum, teknik kimlikler ve kaynak konumları. Sosyal gözlemler iç sağlayıcı durumunda. |
| 33 | AsOfEventBundle ve teknik bağlantı | T | [Tüketici](../src/devrescue/data/technical_input.py#L150) Kişi 2'nin `resolve_technical_events` fonksiyonunu çağırır. Eşleme ve rename tekrarlanmaz. |
| 35 | Üç temel CSV, iki teknik CSV, birleşik kalite ve manifest | T | Her kopyada 12 dosya. İki teknik CSV ve teknik kalite Kişi 2 üreticisinden. |
| 39 | Alanlar, tarihler ve kaynak sayılarıyla fark tablosu | T | `source_comparison.csv` 11 ölçüm içerir. Kaynak sayıları Ortak PRD aktarımıdır. 2.480/2.487 ile 2.029/2.267 farklı kapsamlardır. |
| 41 | Tür ve ID, yorum zamanı, self, bot, ghost, sınır, eksik PR sahibi | T | [Tekrar](../tests/data/test_social.py#L96), [karantina](../tests/data/test_raw_io.py#L189), gerçek C yorumlarının ham kimlik ve zaman eşitliği. |
| 43 | Doğrudan kanıt, PR sahipliğinden yazar türetmeme, çatışma | T | [Kimlik testleri](../tests/data/test_identity.py). Katı politikada tarih ve kanıt şartı korunur. 1.4 yalnız sabit SHA için ayrı bir yöntem tanımlar. |
| 45 | Teknik kuralları yeniden yazmadan olay ve kimlik sağlama | T | 9.798 eşlenen dosya satırından katkı anahtarları tekrar çıkarıldı. 3.464 katkıyla eşleşti. |
| 47 | Kimlik, olay ve rename zaman sınırları | T | [Katı politika](../tests/data/test_technical_sha_identities.py#L157), [rename sınırı](../tests/data/test_technical_modules.py#L164), ayrıca 15 pencerenin kenarları. 1.4'te sabit kimliğin geçmiş erişilebilirliği iddia edilmiyor. |
| 51 | KAB01 veri testleri ve KAB03 kimlik tarafı | T | Ham JSON, tekrar, self, bot/ghost, PR sahibi, çakışma ve UTC testleri geçti. [Kabul §2–4](person1-acceptance.md) işlev bağlantılarını içerir. |
| 51 | KAB01 ortak incelemesi ve KAB03'ün kalan ML kapsamı | E | Zeynep'in yeni fiziksel paket incelemesi ile Kişi 3 ve 4'ün dönemsel etiket ve ML kabulü bekleniyor. |
| 53 | Kesim anı, gelecek kanıtının dışlanması, geçerli sıfır ve kusur ayrımı | T | [Sonraki kimlik](../tests/data/test_event_provider.py#L205), [gelecek rename](../tests/data/test_technical_modules.py#L164), [boş kaynak](../tests/data/test_event_exports.py#L292). Toptan teknik eksiklik ayrı satırda. |
| 55 | Tek bozuk kayıt için karantina ve bozuk ana dosya için hata | T | [Geçerli kardeş kayıtlar](../tests/data/test_raw_io.py#L139), [ana belge hatası](../tests/data/test_raw_io.py#L124). Sağlayıcı ana kaynak hatasını `RawInputError` ile bildirir. |
| 55 | Kullanılabilir teknik dosya listesi bulunmadığında `unsupported` | T | [Sekiz regresyon senaryosu](../tests/data/test_event_provider.py#L365) arşiv ve kesim durumunu, sosyal kayıtları ve karantinayı doğruluyor. |
| 59 | G0 ortak şema ve fixture, G1 profil ve sayımlar, G2 kesim ve üretim | T | [Ortak fixture](../tests/fixtures/normalized_events.json), alan profili, kimlik kapsamı ve V5-B komutları. Yalnız Kişi 1 kanıtları. |
| 59 | G3 tüm tüketiciler ve G4 ekip teslimi | E | Veri sağlayıcısının kurulumu geçti. Gerçek risk, UI, ML değerlendirmesi, ürün kabulü ve ekip provası açık. |
| 61 | Tek fixture ve koordinasyonsuz imza değişikliği yapmama | T | Mevcut şema ve imzalar korundu. 1.4 alanları `quality.identity_provenance` içinde. |
| 63 | Beyza'nın UI ve çalıştırma paketi incelemesi | T | [KAB06](person1-kab06-review.md) incelendi. Sonuç CHANGES REQUIRED. |
| 63 | Kişi 2'nin güncel veri çıktısını incelemesi | E | 15 Aralık kabulü ve birleşmiş sürümün teknik testleri V5 dosyalarının akran kabulünü kapsamıyor. |
| 67 | Yeniden üretim, açıklanabilir dışlama, aynı sağlayıcı, yöntem ve sınırlılıklar | T | [Kabul §8–9](person1-acceptance.md), iki bağımsız süreç, 12/12 bayt eşitliği, gerçek satır denetimi, kaynak farkları ve kalite sınırları. |

## 1.4 sözleşme eki · decisions.md

| Ek satırı | 1.3 ile ilişki ve kontrol | Sınıf | Kanıt veya sınır |
| --- | --- | :---: | --- |
| 18–20 | Değişiklik gerekçesi ve geçmiş profil | T | 308/3.015 ile 2.058/2.298 karar tarihindeki ölçümlerdir. V5-B'de yeniden hesaplanan SHA eşleşmesi 2.718/3.015. Eski kapsam güncel teknik katkı sayısı olarak kullanılmadı. |
| 21–23 | §3'teki arşiv içi kanıta ek olarak SHA başına sabit hesap | T | [Sabit okuyucu](../src/devrescue/data/sha_reference.py) ve iki dosya doğrulandı. Ad veya e-posta yayılımı yok. 297 eşleşmeyen, 0 çakışma. 101 yalnız sosyal geliştirici korunuyor. |
| 24–25 | Sosyal sahibi ve yorumcuyu sayısal kimlik ve konumla taşıma | T | [Ham hesap testi](../tests/data/test_raw_io.py#L332) ve 7.009 sosyal kanıt. |
| 26 | Aynı hesabın adlarını kanonik anahtara bağlama | T | [Alias testi](../tests/data/test_event_exports.py#L401), [çakışma](../tests/data/test_event_provider.py#L221). `dev:<login>` hem sosyal hem teknik uçlarda korunuyor. |
| 26 | Aynı anahtarın gerçek risk ve öneride sonuna kadar korunması | E | Kişi 4'ün gerçek ayrılma hesabı ve Kişi 5'in gerçek UI akışı bekleniyor. |
| 27–28 | Ayrı politikalar ve yapay `available_at` yasağı | T | Katı kontrolde 0 teknik eşleme. 3.013 tarihsel ve 2 arşiv SHA satırında `available_at` boş. 2026 gözlemi ayrı. |
| 29 | Olay, aktivite, rename ve altı aylık özellik sınırları | T | 15 grafik, altı özellik, dört geçmiş dönem ve C. RF yöntemi değiştirilmedi. |
| 30 | Kimlik politikası, tam sürüm, SHA manifest özeti ve `observed_until` | T | Kesimden bağlama ve fiziksel rapora kadar aynı köken doğrulandı. Kontrollü `partial` kabulü korundu. |
| 30 | Model kartı ve Streamlit'e kadar gerçek aktarım | E | Eğitimli gerçek model yok. UI-03'te ekranın düz alanları okuduğu gösterildi. |
| 31 | Etkilenen roller ve kalan ortak entegrasyon | E | Kişi 1 veri yüzeyi hazır. Grafik girişinde INT-01 düzeldi. Diğer katmanlar, gerçek ML, risk ve UI için sahipleriyle yeniden kabul gerekiyor. |

## Kapatılan bulgu · PRD 1.3 satır 55

**Düzeltme öncesi.** [Mevcut iki commit'li yerel fixture](../tests/data/test_event_provider.py#L98)
ayrı geçici dizinlerde kuruldu. Her denemede sırasıyla 0, 1 ve 2 commit'ten
`changes` alanı kaldırıldı. Fixture'ın `write_archive` işleviyle sentetik
kaynak ve manifest yeniden yazıldı. `load_events(config)` ardından
`get_events_asof(clean, config.cutoff)` çalıştırıldı. Gerçek arşiv kullanılmadı.

| Eksik liste | Kalan dosya olayı | Katkı | Clean / AsOf durumu |
| ---: | ---: | ---: | --- |
| 0 | 2 | 2 | partial / partial |
| 1 | 1 | 1 | partial / partial |
| 2 | 0 | 0 | partial / partial |

**Düzeltme sonrası.** [Okuyucu](../src/devrescue/data/raw_io.py#L395)
geçerli boş listeyi karantina sırasında dönen boş listeden ayırır.
[Arşiv](../src/devrescue/data/event_provider.py#L177) ve
[kesim](../src/devrescue/data/event_provider.py#L429) aynı durumu bildirir.

| Kaynak | Clean / AsOf |
| --- | --- |
| Commit koleksiyonu boş veya tüm listeler geçerli ve boş | partial / partial |
| Eksik listenin yanında geçerli boş liste veya kullanılabilir dosya olayı var | partial / partial |
| Commit var ancak listelerin tamamı eksik, geçersiz veya yalnız bozuk satırlar içeriyor | unsupported / unsupported |

Ham karantina nedenleri ve sosyal yorumlar korunur. Son durumda
`technical_changes_unavailable` uyarısı verilir ve analiz bağlamı
desteklenmeyen girdiyi reddeder. [Kabul §10](person1-acceptance.md)
test ve gerçek veri sonuçlarını kaydeder.

## Karar

31 madde doğrulandı, 7 ekip bağımlılığı açık. Kişi 1'in bağımsız teknik
bulgusu kalmadı. Yeni paketler kod commit'inden sonra üretilip Zeynep'in
incelemesine sunulacak.
Kapsam proxy'si, gerçek etiketler ve eğitim için ekip kararı bekleniyor.
G3 ve G4 açık.

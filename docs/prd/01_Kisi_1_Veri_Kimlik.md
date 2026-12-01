> PRD 1.3 metin kopyası • 1 Aralık 2026
> Kaynak: https://docs.google.com/document/d/1u7Y9Jr_I4niIePRy7JwVP4UyBDVnrvH2gUlo0eqXAuw/edit
> Ekipçe G0'da okunup güncellenecek kaynak belgedir; kodun tamamlandığını göstermez.

# DevRescue Kişi 1 Veri PRD

Beyza Ayan için önerilen rol | Sürüm 1.3 | 1 Aralık 2026

Bu belge kaynak proje raporuna ve Ortak PRD 1.3’e bağlıdır. Önceki 1.0 sürümü kullanılmaz. Bu rolün ürünü, diğer kişilerin aynı kimlik ve tarih kurallarıyla tüketebileceği denetlenebilir olay verisidir.

## 1 Sahiplik ve iş yükü

src/devrescue/data içindeki raw_io.py, identity.py, social.py ve asof.py; config/identity; ham alan sözlüğü, manifest ve birleşik kalite raporu bu role aittir. data/technical.py, config/modules ve teknik katkı dönüşümü Kişi 2’nindir. contracts/types.py şeması bu rolün koordinasyonundadır.

| Paket | İş | Puan |
| --- | --- | --- |
| V1 | Ham alan sözlüğü ve ham olay çıkarımı | 4 |
| V2 | Kimlik kanıtları ve zamanlı eşleme | 8 |
| V3 | As of birleştirme ve teknik sağlayıcı bağlantısı | 3 |
| V4 | Sosyal temizlik ve birleşik kalite raporu | 5 |
| V5 | Test yöntem metni ve akran incelemesi | 4 |

Toplam 24 göreli puandır. Gerçek iş yükü G1’de kontrol edilir. Alanlar veya kimlik kanıtları beklenenden zor çıkarsa bağımsız test/rapor işi devredilebilir; eşleme algoritmasının tek sahibi korunur.

## 2 Girdiler ve kesin çıktılar

Girdi yalnız hazır arşivdeki ReactiveX-RxJava.json ve varsa truck_factors.json’dır. Yeni API çağrısı, scraping veya başka depo eklenmez.

load_events(config) → CleanEventBundle, get_events_asof(clean_events,cutoff) → AsOfEventBundle fonksiyonları bu rolün tek veri yüzeyidir. Kişi 3 kendi kimlik eşlemesini veya CSV’den ayrı temizleme yolunu yazmaz.

CleanEventBundle raw_comments, raw_commit_files, identity_map, module_rules, quality ve metadata’yı korur. Dosya yolu kökeni silinmez. module_rules içeriği Kişi 2 tarafından sağlanır; Kişi 1 bunu modül eşleme algoritmasına dönüştürmez.

get_events_asof içinde cutoff öncesi kimlik ve sosyal olaylar Kişi 1 tarafından çözülür. Ardından Kişi 2’nin resolve_technical_events(raw_commit_files,identity_snapshot,cutoff,module_rules) yardımcısı çağrılır. Dönen contributions,module_map,quality birleştirilir; teknik filtre/rename/tekilleştirme kodu burada tekrar yazılmaz. Sonuç AsOfEventBundle alanları Ortak PRD 1.3 bölüm 11–12’ye uyar.

Kişi 1 developers.csv, comments.csv, identity_map.csv ve ham/kimlik kalite çıktılarını üretir; Kişi 2 contributions.csv, module_map.csv ve teknik kaliteyi üretir. Kişi 1 bunları tek manifest/kalite raporuna bağlar. CSV dışa aktarma tarihsel çalışma çıktısıdır; geçmiş eğitimde get_events_asof yerine kullanılmaz.

## 3 Temizlik ve eşleme kuralları

Önce gerçek JSON alan yollarını ve tarih alanlarını doğrula. Kaynak raporun ham/temiz sayılarıyla fark tablosu üret. Sayıları tutturmak için kayıt ekleme veya sessiz filtre değiştirme.

Yorum event_id’si tür/id ile tekilleştirilir. Kendi PR’ına yorum, doğrulanmış bot/ghost ve kesim dışı olay çıkarılır. PR açılış zamanı yorum zamanı yerine kullanılmaz. PR yazarı eksik kayıt karantinadır.

Doğrudan login ve kanıtlı commit–PR ilişkisini kullan. PR sahibini bütün commitlerin yazarı sayma. available_at ve evidence_id olmayan çıkarımı geçmiş ML eşlemesine alma. Çelişkili raw_author_key otomatik birleştirilmez.

Teknik paket/alt proje, ana/test, kaynak filtreleri, rename ve commit-modül tekilleştirmesinin uygulayıcısı Kişi 2’dir. Kişi 1 ham dosya olayını ve cutoff’ta bilinen kimlik haritasını eksiksiz teslim eder; bu teknik hesapları yalnız sözleşme açısından inceler.

Tarihsel ve ML görünümlerinde kimlik kanıtının available_at sınırını Kişi 1 uygular. Teknik rename zaman kuralını Kişi 2’nin yardımcısı uygular. Kişi 1 yalnız birleşik as-of çıktının cutoff’ı aşmadığını entegrasyon testiyle kontrol eder.

## 4 Test ve kabul kanıtları

Bu rolün testleri raw JSON alanları, tekrar yorum, self-loop, bot/ghost, PR sahibi≠commit yazarı, kimlik çakışması ve UTC/as-of sınırıdır. Modül/rename/çok dosyalı commit testlerini Kişi 2 yazar. KAB01 birlikte, KAB03’ün kimlik tarafı bu rolce karşılanır.

cutoff anındaki olay geçmişe girmez. cutoff sonrası kimlik veya rename kanıtı eklendiğinde geçmiş AsOfEventBundle değişmez. Sıfır kayıt ile bozuk/eksik veri ayrı durum üretir.

Eksik dosya listesi teknik ağı desteklemiyorsa unsupported; tek bozuk kayıt karantina/partial; bozuk ana dosya error olur. Bu durumlar nihai rapor bileşenini sessizce kaldırma izni değildir.

## 5 Takvim ve bağımlılık

G0’da şema ve tek ortak olay fixture’ı; G1’de gerçek alan profili, eşleme kapsaması ve sayım farkları; G2’de gerçek as-of veriler ve yeniden üretim komutu; G3’te tüm tüketicilerle uyum; G4’te temiz kurulum kontrolü tamamlanır.

Kişi 2 ve 3 fixture ile hemen başlayabilir. Gerçek veriye geçişte şema sessizce değiştirilemez. Ortak imza değişikliği Kişi 5 koordinasyonunda tüm tüketicilerle aynı PR’da yapılır.

Bağımsız inceleme görevi Kişi 5’in UI/çalıştırma paketidir. Kendi veri çıktılarının bağımsız inceleyeni Kişi 2’dir.

## 6 Tamamlandı ölçütü

Kaynak manifestiyle aynı sonuç yeniden üretilmeli, her dışlama açıklanmalı, tüm geçmiş kesimler aynı fonksiyonla kurulmalı ve kaynak sayılardan farklar belgelenmelidir. Veri kaynağı/temizlik rapor bölümü ve kalite sınırlılıkları yazılmalıdır. Gerçek veri doğrulaması yapılmadan referans sayılar yeniden doğrulanmış diye sunulmaz.


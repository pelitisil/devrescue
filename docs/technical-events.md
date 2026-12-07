# Teknik katkı dönüşümü — A2

PRD 1.3, Kişi 2 bölümler 2/4/5; ortak PRD bölümler 4/11/12 ve KAB01/KAB03.

## Mevcut yüzey

`resolve_technical_events(raw_commit_files, identity_snapshot, cutoff, module_rules)`
mevcut `TechnicalEventBundle` döndürür; imza ve ortak tipler değiştirilmez.
`technical_modules` ve `deduplicate_contributions` tek uygulama olarak kullanılır.
Yardımcı ağ isteği yapmaz; ham JSON okuyucuyu veya `asof` katmanını çağırmaz.

Tarihler girişte UTC `datetime` olmalıdır. JSON metinlerini çözmek Kişi 1'in işidir.
Cutoff anındaki/sonrasındaki olaylar ve kimlik kanıtları kullanılmaz. Dosya yolunda
belirsiz rename ifadesi diğer dosyaların işlenmesini durdurmaz; kaliteye gider.

Kimlik oluşturulmaz, ad/e-posta veya PR yazarı üzerinden çıkarım yapılmaz.
Yalnız sağlanan `raw_author_key` eşitliğiyle `verified` kayıt tüketilir. Eksik,
çakışan veya doğrulanmamış eşlemelerde katkı üretilmez. `available_at` bilinmiyorsa
snapshot geçerli sayılmaz; zaman tahmin edilmez. Aynı committe yazar veya zaman
çelişkisi varsa tüm eşlenebilir kaynak katkıları karantinaya alınır. Çelişkili
commitin rename kanıtı başka commitlerin güvenilir katkısını da üretemez.
Bot/ghost tespiti bu yardımcıda tekrar yazılmaz; Kişi 1'in onaylı filtrelemesi ve
snapshot aktarımı gerçek entegrasyonun bağımlılığıdır.

## Katkılar ve harita

Katkı anahtarı `(commit_sha, module_id)`; `has_main`/`has_test` OR ile birleşir.
Merge için ek katkı üretilmez. Çok modül birer katkı; çok dosya aynı modülde tektir.
`contributions` PRD CSV alanlarını taşır. İç `module_map` her dosya olayını ayrı
saklar; aynı path için farklı dönem kayıtları tek sözlüğe ezilmez.

`module_map` içinde `raw_path,module_id,rule_id,valid_from,valid_to,evidence_id`
ve olay SHA/zamanı, rename ve kimlik kanıt kimlikleri bulunur. Bu harita genel bir
yol geçerlilik kuralı değil, olayın cutoff görünümüdür. `valid_from` olay ve
uygulanan rename zamanlarının en büyüğü; `valid_to=null` bilinmiyor demektir.
Gelecekteki kanıt geçerlilik bitişi çıkarmak için bile okunmaz.

Özgün kayıt kopyalanır. `source_path` verilmişse korunur; yoksa
`raw_commit_files[i]` giriş konumu ve `source_location_kind=input_row` yazılır.
Bu konum ham JSON yolu olarak sunulmaz. İç kalite/kimlik kayıtları ham
ad/e-posta içerebilir; UI/genel indirmeye doğrudan verilmemelidir.

## Silme sınırı

Üst katman açıkça `change_type=deleted` veya `removed` sağlarsa olay tarihindeki
yol kullanılır; sonraki rename uygulanmaz. `renamed` ve ayrı `previous_path`
verilmişse tam yol kanıtı alınır. Display rename ifadeleri mevcut parser ile
çözülür; ayrı previous_path ile çelişki kaliteye gider.

`change_type=null` veya tanınmayan durum, satır ekleme/silme sayılarına bakılarak
tahmin edilmez. `deletion_validation_complete=false` uyarısı korunur.
Gerçek arşivde silme durumu bulunmadığından gerçek silme kabulü hâlâ açıktır;
bu sürümdeki doğrulama sentetik açık silme örneğidir.

## Kalite ve metadata

Dosya satırı, katkı, tekil commit ve teknik kenar sayıları ayrıdır.
`unmatched_by_module` yalnız modülü bilinen çözülemeyen commitleri tekilleştirir.
`unknown_module_commit_shas` belirli bir modüle tahminle dağıtılmaz; global
kapsama uyarısı taşır. Eksik dosyalar `unresolved_records` içinde kanıtlarıyla durur.

Dört parametreli imza çağıranın kaynak manifestini taşımıyor. Bu yüzden
`source_manifest_hash` uydurulmaz: boş string ve açık uyarı verilir; metadata
`partial` kalır. `config_hash` yalnız `module_rules` hash'idir; kalite çıktısında
bu kapsam belirtilir. `run_id` aynı girişte tekrar üretilebilir yerel teknik
çalışma kimliğidir. `purpose=historical`, arşiv başlangıcından cutoff öncesine
kadar teknik katkıları ifade eder; R12/F6 pencerelerini grafik tüketicisi seçer.
Çağıranın manifest/bot durumu aktarımı Kişi 1/5 ile ayrıca bağlanmalıdır;
bu eksik için ortak imza veya tip tek taraflı değiştirilmedi.

Bu parça dosya dışa aktarımı, ortak pipeline, sosyal temizlik, risk veya ML
uygulamaz. Nihai gerçek katkılar, kimlik kanıtları sağlanmadan tamamlandı sayılmaz.
